import mimetypes
import os
import sqlite3
import unicodedata
import io
import zipfile
from datetime import datetime

from flask import abort, jsonify, render_template, request, send_file, send_from_directory, url_for

from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required

from .id import (
    _get_conn,
    _bqr_slug_for_filename,
    _get_logged_user_colaborador,
    _get_logged_username,
    _infer_upload_extension,
    _is_video_upload,
    _next_available_file_path,
    _resolve_evidence_target_dir,
    _sanitize_windows_folder_name,
    _save_uploaded_media_file,
    ensure_id_ckd_tables,
    ensure_id_subpartes_tables,
)
from .pendencias import (
    PENDENCIA_EVIDENCE_ITEMS,
    PENDENCIA_FIELD_ITEMS,
    PENDENCIA_TYPE_EVIDENCIA,
    PENDENCIA_TYPE_INFO,
    PENDENCIA_TYPE_LABELS,
    _can_manage_all_current_ids,
    _load_pendencia_entries_from_row,
    _normalize_pendencia_item_for_type,
    _pendencia_entries_summary,
    ensure_pendencias_table,
)


ALLOWED_VIEW_ALL_LEVELS = {
    'lideranca',
    'administrativo',
    'altalideranca',
    'avancado',
    'administrador',
}

ASSISTANT_VIEW_BASIC_LEVELS = {
    'assistente',
    'assistencia',
}

BASIC_USER_LEVELS = {
    'basico',
}

SOURCE_TABLES = {
    'atual': 'id_ckd',
    'subparte': 'id_subpartes',
}

EVIDENCE_GROUP_META = [
    ('lote', 'Lote'),
    ('etiquetas', 'Etiquetas'),
    ('pecaok', 'Peça OK'),
    ('pecang', 'Peça NG'),
    ('evidencias', 'Evidências'),
]

SUBPARTE_EVIDENCE_GROUP_META = [
    ('lote', 'Lote'),
    ('pecaok', 'Peça OK'),
    ('pecang', 'Peça NG'),
    ('evidencias', 'Foto Subparte'),
]

EVIDENCE_PREFIX_TO_GROUP = {
    'lote': 'lote',
    'lt': 'lote',
    'label': 'etiquetas',
    'lbl': 'etiquetas',
    'pecaok': 'pecaok',
    'pcok': 'pecaok',
    'pecang': 'pecang',
    'pcng': 'pecang',
    'evidence': 'evidencias',
    'evd': 'evidencias',
    'sp': 'evidencias',
}

EVIDENCE_GROUP_TO_PREFIX = {
    'lote': 'lote',
    'etiquetas': 'label',
    'pecaok': 'pecaok',
    'pecang': 'pecang',
    'evidencias': 'evidence',
}

SUBPARTE_EVIDENCE_GROUP_TO_PREFIX = {
    'lote': 'lote',
    'pecaok': 'pecaok',
    'pecang': 'pecang',
    'evidencias': 'sp',
}

PENDING_EVIDENCE_FORM_FIELDS = {
    'lote_files': 'lote',
    'etiquetas_files': 'etiquetas',
    'pecaok_files': 'pecaok',
    'pecang_files': 'pecang',
    'evidencias_files': 'evidencias',
}

ORIGEM_OPTIONS = {
    'Falha do processo do Fornecedor',
    'Falha proveniente da Embalagem',
}

ABA_OPTIONS = {'SIM', 'NAO'}

PENDENCIA_EVIDENCE_TOKEN_MAP = {''.join(ch for ch in str(k).lower() if ch.isalnum()): k for k in PENDENCIA_EVIDENCE_ITEMS.keys()}
PENDENCIA_FIELD_TOKEN_MAP = {''.join(ch for ch in str(k).lower() if ch.isalnum()): k for k in PENDENCIA_FIELD_ITEMS.keys()}

DATE_PARSE_FORMATS = (
    '%Y-%m-%d',
    '%Y-%m-%d %H:%M',
    '%Y-%m-%d %H:%M:%S',
    '%d/%m/%Y',
    '%d/%m/%Y %H:%M',
    '%d/%m/%Y %H:%M:%S',
)


def _is_subparte_tipo(tipo_id: object) -> bool:
    return 'SUB' in str(tipo_id or '').strip().upper()


def _normalize_token(value: str) -> str:
    normalized = unicodedata.normalize('NFD', str(value or ''))
    normalized = normalized.encode('ascii', 'ignore').decode('ascii')
    return ''.join(ch for ch in normalized.lower().strip() if ch.isalnum())


def _download_filename_token(value: object) -> str:
    normalized = unicodedata.normalize('NFD', str(value or '').strip())
    normalized = normalized.encode('ascii', 'ignore').decode('ascii')
    safe = _sanitize_windows_folder_name(normalized)
    safe = '_'.join(part for part in safe.split())
    return safe.strip('._- ')


def _extract_iso_date(value: object) -> str:
    raw = str(value or '').strip()
    if not raw:
        return ''

    normalized = raw.replace('T', ' ').replace('Z', '').strip()
    normalized = normalized.split('.', 1)[0].strip()

    for fmt in DATE_PARSE_FORMATS:
        try:
            return datetime.strptime(normalized, fmt).date().isoformat()
        except ValueError:
            continue

    head = normalized[:10]
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(head, fmt).date().isoformat()
        except ValueError:
            continue

    return ''


def _normalize_filter_date(value: object) -> str:
    return _extract_iso_date(value)


def _parse_int_arg(value: object, default: int, *, minimum: int = 1, maximum: int = 200) -> int:
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def _apply_reclamacao_filters(items: list[dict], tipo_filter: str = '', marca_filter: str = '', date_filter: str = '',
                              pendencia_filter: str = '') -> tuple[list[dict], dict]:
    tipo_query = str(tipo_filter or '').strip().casefold()
    marca_query = str(marca_filter or '').strip().casefold()
    date_query = _normalize_filter_date(date_filter)
    pendencia_query = str(pendencia_filter or '').strip().upper()

    tipo_options: set[str] = set()
    marca_options: set[str] = set()
    # Contagem por situação da pendência com os demais filtros aplicados (barra de status da tela).
    pendencia_counts = {'ABERTA': 0, 'FECHADA': 0, 'SEM': 0}
    filtered: list[dict] = []

    for item in items:
        tipo_value = str(item.get('tipo_id') or '').strip()
        marca_value = str(item.get('marca') or '').strip()
        if tipo_value:
            tipo_options.add(tipo_value)
        if marca_value:
            marca_options.add(marca_value)

        if tipo_query and tipo_query not in tipo_value.casefold():
            continue
        if marca_query and marca_query not in marca_value.casefold():
            continue
        if date_query:
            item_date = _extract_iso_date(item.get('data'))
            if item_date != date_query:
                continue
        pendencia_value = str(item.get('pendencia_status') or '').strip().upper()
        pendencia_key = pendencia_value if pendencia_value in {'ABERTA', 'FECHADA'} else 'SEM'
        pendencia_counts[pendencia_key] += 1
        if pendencia_query in pendencia_counts and pendencia_key != pendencia_query:
            continue

        filtered.append(item)

    return filtered, {
        'tipos': sorted(tipo_options, key=str.casefold),
        'marcas': sorted(marca_options, key=str.casefold),
        'pendencia_counts': {**pendencia_counts, 'TODOS': sum(pendencia_counts.values())},
    }


def _paginate_items(items: list[dict], page: int, per_page: int) -> dict:
    total = len(items)
    pages = max((total + per_page - 1) // per_page, 1)
    current_page = min(max(page, 1), pages)
    start_idx = (current_page - 1) * per_page
    end_idx = start_idx + per_page
    page_items = items[start_idx:end_idx]
    start = (start_idx + 1) if total else 0
    end = start_idx + len(page_items)

    return {
        'items': page_items,
        'total': total,
        'page': current_page,
        'per_page': per_page,
        'pages': pages,
        'page_count': len(page_items),
        'start': start,
        'end': end,
        'has_prev': current_page > 1,
        'has_next': current_page < pages,
    }


def _normalize_pendencia_type(value: str) -> str:
    token = _normalize_token(value)
    if token in {'faltaevidencia', 'evidenciafaltante'}:
        return PENDENCIA_TYPE_EVIDENCIA
    if token in {'infoincorreta', 'informacaoincorreta', 'informacoesincoerentes', 'informacoesincoerenteserradas'}:
        return PENDENCIA_TYPE_INFO
    return ''


def _normalize_pendencia_item(value: str, expected_type: str) -> str:
    token = _normalize_token(value)
    if expected_type == PENDENCIA_TYPE_EVIDENCIA:
        return PENDENCIA_EVIDENCE_TOKEN_MAP.get(token, '')
    if expected_type == PENDENCIA_TYPE_INFO:
        return PENDENCIA_FIELD_TOKEN_MAP.get(token, '')
    return ''


def _can_edit_corrections_for_row(row: sqlite3.Row) -> bool:
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    if _record_belongs_to_user(row, username, colaborador):
        return True
    return _can_manage_all_current_ids()


def _can_edit_info_fields_for_row(row: sqlite3.Row, source: str) -> bool:
    source_key = (source or '').strip().lower()
    if source_key != 'atual':
        return False
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    return _record_belongs_to_user(row, username, colaborador)


def _assert_owner_access(row: sqlite3.Row) -> None:
    if _can_edit_corrections_for_row(row):
        return
    abort(403)


def _get_pending_items_for_type(pendencia: dict | None, target_type: str) -> list[str]:
    items: list[str] = []
    if not pendencia:
        return items
    for entry in pendencia.get('pendencias') or []:
        if _normalize_pendencia_type(entry.get('tipo_pendencia') or '') != target_type:
            continue
        for item in entry.get('itens_pendencia') or []:
            normalized = _normalize_pendencia_item_for_type(item, target_type)
            if normalized and normalized not in items:
                items.append(normalized)
    return items


def _fetch_pendencia_by_bqr(bqr: str) -> dict | None:
    ensure_pendencias_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT bqr, tipo_pendencia, item_pendencia, pendencias_json, comentario, status, data_abertura, data_fechamento
              FROM pendencias_sqe
             WHERE bqr=?
            """,
            (bqr,),
        )
        row = cur.fetchone()
    finally:
        conn.close()

    if not row:
        return None

    summary = _pendencia_entries_summary(_load_pendencia_entries_from_row(row))

    return {
        'bqr': row['bqr'] or '',
        'tipo_pendencia': summary['tipo_pendencia'] or (row['tipo_pendencia'] or ''),
        'tipo_pendencia_label': summary['tipo_pendencia_label'] or PENDENCIA_TYPE_LABELS.get(_normalize_pendencia_type(row['tipo_pendencia'] or ''), row['tipo_pendencia'] or ''),
        'item_pendencia': summary['item_pendencia'] or (row['item_pendencia'] or ''),
        'item_pendencia_label': summary['item_pendencia_label'],
        'tipos_pendencia': summary['tipos_pendencia'],
        'tipos_pendencia_labels': summary['tipos_pendencia_labels'],
        'itens_pendencia': summary['itens_pendencia'],
        'itens_pendencia_labels': summary['itens_pendencia_labels'],
        'pendencias': summary['pendencias'],
        'comentario': row['comentario'] or '',
        'status': row['status'] or '',
        'data_abertura': row['data_abertura'] or '',
        'data_fechamento': row['data_fechamento'] or '',
    }


def _can_view_all_records(profile: dict) -> bool:
    if profile.get('is_admin'):
        return True
    nivel = _normalize_token(profile.get('nivel') or '')
    return nivel in ALLOWED_VIEW_ALL_LEVELS


def _can_view_basic_user_records(profile: dict) -> bool:
    if _can_view_all_records(profile):
        return False
    nivel = _normalize_token(profile.get('nivel') or '')
    return nivel in ASSISTANT_VIEW_BASIC_LEVELS


def _record_belongs_to_user(row: sqlite3.Row, username: str, colaborador: str) -> bool:
    created_by = str(row['created_by'] or '').strip()
    owner_name = str(row['colaborador'] or '').strip()
    if username and created_by and created_by.casefold() == username.casefold():
        return True
    if colaborador and owner_name and owner_name.casefold() == colaborador.casefold():
        return True
    return False


def _normalize_matricula_token(value: object) -> str:
    raw = str(value or '').strip()
    if not raw:
        return ''
    digits = ''.join(ch for ch in raw if ch.isdigit())
    if not digits:
        return ''
    try:
        return f'{int(digits):07d}'
    except Exception:
        return digits.zfill(7)


def _normalize_identity_token(value: object) -> str:
    return ' '.join(str(value or '').strip().casefold().split())


def _load_basic_user_identity_sets() -> dict[str, set[str]]:
    identities = {
        'matriculas': set(),
        'colaboradores': set(),
        'nomes': set(),
    }
    try:
        from app.routes.usuarios import bd_usuarios

        bd_usuarios.ensure_schema()
        conn = sqlite3.connect(bd_usuarios.DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT Matricula, Nome, Colaborador, Nivel_User
                  FROM usuarios
                """
            )
            for row in cur.fetchall() or []:
                if _normalize_token(row['Nivel_User'] or '') not in BASIC_USER_LEVELS:
                    continue
                matricula = _normalize_matricula_token(row['Matricula'])
                colaborador = _normalize_identity_token(row['Colaborador'])
                nome = _normalize_identity_token(row['Nome'])
                if matricula:
                    identities['matriculas'].add(matricula)
                if colaborador:
                    identities['colaboradores'].add(colaborador)
                if nome:
                    identities['nomes'].add(nome)
        finally:
            conn.close()
    except Exception:
        return identities
    return identities


def _record_belongs_to_basic_user(row: sqlite3.Row, basic_identities: dict[str, set[str]]) -> bool:
    created_by = _normalize_matricula_token(row['created_by'] if 'created_by' in row.keys() else '')
    if created_by and created_by in basic_identities.get('matriculas', set()):
        return True

    owner_name = _normalize_identity_token(row['colaborador'] if 'colaborador' in row.keys() else '')
    if owner_name and owner_name in basic_identities.get('colaboradores', set()):
        return True
    if owner_name and owner_name in basic_identities.get('nomes', set()):
        return True
    return False


def _record_visible_for_profile(
    row: sqlite3.Row,
    profile: dict,
    username: str,
    colaborador: str,
    can_view_all: bool | None = None,
    basic_identities: dict[str, set[str]] | None = None,
) -> bool:
    resolved_can_view_all = _can_view_all_records(profile) if can_view_all is None else can_view_all
    if resolved_can_view_all:
        return True
    if _record_belongs_to_user(row, username, colaborador):
        return True
    if _can_view_basic_user_records(profile):
        identities = basic_identities if basic_identities is not None else _load_basic_user_identity_sets()
        return _record_belongs_to_basic_user(row, identities)
    return False


def _is_readonly_db_error(exc: Exception) -> bool:
    return isinstance(exc, sqlite3.OperationalError) and 'readonly' in str(exc).lower()


def _table_exists_for_read(table_name: str) -> bool:
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1", (table_name,))
        return cur.fetchone() is not None
    finally:
        conn.close()


def _ensure_record_tables_for_read(source_key: str = '') -> None:
    try:
        ensure_id_ckd_tables()
        ensure_id_subpartes_tables()
    except sqlite3.OperationalError as exc:
        if not _is_readonly_db_error(exc):
            raise
        source_table = SOURCE_TABLES.get((source_key or '').strip().lower())
        required_tables = [source_table] if source_table else ['id_ckd', 'id_subpartes']
        if not all(_table_exists_for_read(table_name) for table_name in required_tables if table_name):
            raise


def _fetch_visible_records(search_term: str = '') -> tuple[list[dict], bool]:
    _ensure_record_tables_for_read()
    ensure_pendencias_table()
    profile, _perms = get_profile_and_permissions()
    can_view_all = _can_view_all_records(profile)
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    basic_identities = _load_basic_user_identity_sets() if _can_view_basic_user_records(profile) else None
    query = (search_term or '').strip().lower()

    items: list[dict] = []
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
             SELECT src.id,
                 src.bqr,
                 src.tipo_id,
                 src.data,
                 src.colaborador,
                 src.created_by,
                 src.marca,
                 src.modelo,
                 src.part_number,
                 src.part_name,
                 src.qtde,
                 src.ano,
                 src.id_ano,
                 src.source,
                 p.tipo_pendencia AS tipo_pendencia,
                 p.item_pendencia AS item_pendencia,
                 p.status AS pendencia_status
            FROM (
                  SELECT id,
                      COALESCE(bqr, '') AS bqr,
                      COALESCE(tipo_id, '') AS tipo_id,
                      COALESCE(data, '') AS data,
                      COALESCE(colaborador, '') AS colaborador,
                      COALESCE(created_by, '') AS created_by,
                      COALESCE(marca, '') AS marca,
                      COALESCE(modelo, '') AS modelo,
                      COALESCE(part_number, '') AS part_number,
                      COALESCE(part_name, '') AS part_name,
                      COALESCE(qtde, 0) AS qtde,
                      COALESCE(ano, 0) AS ano,
                      COALESCE(id_ano, 0) AS id_ano,
                      'atual' AS source
                 FROM id_ckd

                  UNION ALL

                  SELECT id,
                      COALESCE("BQR", '') AS bqr,
                      'SUB-PARTES' AS tipo_id,
                      COALESCE("Data", '') AS data,
                      COALESCE("Colaborador", '') AS colaborador,
                      COALESCE(created_by, '') AS created_by,
                      COALESCE("Marca", '') AS marca,
                      COALESCE("Modelo", '') AS modelo,
                      COALESCE("Part number", '') AS part_number,
                      COALESCE("Part Name", '') AS part_name,
                      COALESCE("Qtd_Subparte", 0) AS qtde,
                      COALESCE(ano, 0) AS ano,
                      COALESCE(id_ano, id) AS id_ano,
                      'subparte' AS source
                 FROM id_subpartes
                WHERE UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
            ) src
            LEFT JOIN pendencias_sqe p ON p.bqr = src.bqr
            """
        )
        rows = cur.fetchall()
        for row in rows:
            if not _record_visible_for_profile(row, profile, username, colaborador, can_view_all, basic_identities):
                continue

            haystack = ' '.join([
                str(row['bqr'] or ''),
                str(row['tipo_id'] or ''),
                str(row['colaborador'] or ''),
                str(row['marca'] or ''),
                str(row['modelo'] or ''),
                str(row['part_number'] or ''),
                str(row['part_name'] or ''),
            ]).lower()
            if query and query not in haystack:
                continue

            items.append({
                'source': row['source'] or 'atual',
                'id': row['id'],
                'bqr': row['bqr'] or '',
                'can_view_evidence': True,
                'tipo_id': row['tipo_id'] or '',
                'data': row['data'] or '',
                'colaborador': row['colaborador'] or '',
                'marca': row['marca'] or '',
                'modelo': row['modelo'] or '',
                'part_number': row['part_number'] or '',
                'part_name': row['part_name'] or '',
                'qtde': row['qtde'] or 0,
                'ano': row['ano'] or 0,
                'id_ano': row['id_ano'] or 0,
                'pendencia_status': row['pendencia_status'] or '',
                'tipo_pendencia': row['tipo_pendencia'] or '',
                'item_pendencia': row['item_pendencia'] or '',
            })
    finally:
        conn.close()

    items.sort(
        key=lambda item: (
            int(item.get('ano') or 0),
            int(item.get('id_ano') or 0),
            int(item.get('id') or 0),
        ),
        reverse=True,
    )
    return items, can_view_all


def _get_record_or_404(source: str, rid: int, *, initialize: bool = True) -> sqlite3.Row:
    source_key = (source or '').strip().lower()
    table_name = SOURCE_TABLES.get(source_key)
    if not table_name:
        abort(404)
    if initialize:
        _ensure_record_tables_for_read(source_key)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        if table_name == 'id_subpartes':
            cur.execute(
                '''
                SELECT id,
                       COALESCE("BQR", '') AS bqr,
                       'SUB-PARTES' AS tipo_id,
                       COALESCE(id_ano, id) AS id_ano,
                       COALESCE(ano, 0) AS ano,
                       COALESCE("Data", '') AS data,
                       COALESCE("Colaborador", '') AS colaborador,
                       COALESCE(created_by, '') AS created_by,
                       COALESCE("Marca", '') AS marca,
                       COALESCE("Modelo", '') AS modelo,
                       COALESCE("Part number", '') AS part_number,
                       COALESCE("Part Name", '') AS part_name,
                       COALESCE("Qtd_Subparte", 0) AS qtde,
                       COALESCE("Lote", '') AS lote,
                       '' AS lote_case,
                       '' AS origem,
                       '' AS grupo_falha,
                       '' AS modo_falha,
                       '' AS local_problema,
                       '' AS predio,
                       COALESCE("Motivo", '') AS descricao_problema,
                       '' AS diferenca_okng,
                       '' AS impacto,
                       '' AS teste_aba,
                       '' AS resultado_aba,
                       '' AS contencao,
                       '' AS reparo,
                       (COALESCE("BQR", '') || ' ' || COALESCE("Part number", '') || ' ' || COALESCE("Part Name", '')) AS titulo_concatenado
                  FROM id_subpartes
                 WHERE id = ?
                ''',
                (rid,),
            )
        else:
            cur.execute(f"SELECT * FROM {table_name} WHERE id = ?", (rid,))
        row = cur.fetchone()
    finally:
        conn.close()

    if not row:
        abort(404)

    profile, _perms = get_profile_and_permissions()
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    if not _record_visible_for_profile(row, profile, username, colaborador):
        abort(403)
    return row


def _format_file_size(size_bytes: int) -> str:
    size = float(size_bytes or 0)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024 or unit == 'GB':
            if unit == 'B':
                return f'{int(size)} {unit}'
            return f'{size:.1f} {unit}'
        size /= 1024
    return '0 B'


def _detect_evidence_group(file_name: str) -> str:
    stem = os.path.splitext(file_name or '')[0]
    prefix = stem.split('-', 1)[0].strip().lower()
    return EVIDENCE_PREFIX_TO_GROUP.get(prefix, 'evidencias')


def _build_evidence_payload(source: str, row: sqlite3.Row) -> dict:
    folder_path, tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    group_meta = SUBPARTE_EVIDENCE_GROUP_META if _is_subparte_tipo(row['tipo_id'] or '') else EVIDENCE_GROUP_META
    groups = {
        key: {
            'key': key,
            'label': label,
            'items': [],
        }
        for key, label in group_meta
    }
    total = 0

    if os.path.isdir(folder_path):
        for file_name in sorted(os.listdir(folder_path), key=str.lower):
            file_path = os.path.join(folder_path, file_name)
            if not os.path.isfile(file_path):
                continue
            group_key = _detect_evidence_group(file_name)
            if group_key not in groups:
                group_key = 'evidencias'
            mime_type, _enc = mimetypes.guess_type(file_name)
            media_kind = 'file'
            if (mime_type or '').startswith('image/'):
                media_kind = 'image'
            elif (mime_type or '').startswith('video/'):
                media_kind = 'video'
            groups[group_key]['items'].append({
                'name': file_name,
                'size': _format_file_size(os.path.getsize(file_path)),
                'kind': media_kind,
                'url': url_for('main.sq_reclamacoes_enviadas_evidence_file', source=source, rid=row['id'], filename=file_name),
            })
            total += 1

    return {
        'folder': folder_path,
        'tipo_dir': tipo_dir,
        'total': total,
        'available': True,
        'message': '',
        'groups': [
            {
                'key': group['key'],
                'label': group['label'],
                'count': len(group['items']),
                'items': group['items'],
            }
            for group in groups.values()
        ],
    }


def _serialize_record(row: sqlite3.Row) -> dict:
    fields = [
        'id', 'bqr', 'tipo_id', 'id_ano', 'ano', 'data', 'colaborador', 'created_by',
        'marca', 'modelo', 'part_number', 'part_name', 'qtde', 'lote', 'lote_case',
        'origem', 'grupo_falha', 'modo_falha', 'local_problema', 'predio',
        'descricao_problema', 'diferenca_okng', 'impacto', 'teste_aba', 'resultado_aba',
        'contencao', 'reparo', 'titulo_concatenado',
    ]
    return {field: row[field] if field in row.keys() else '' for field in fields}


@bp.route('/sqe/reclamacoes/enviadas')
@login_required
def sq_reclamacoes_enviadas():
    _items, can_view_all = _fetch_visible_records()
    return render_template(
        'sqe/reclamacoes/enviadas.html',
        system_name='sqe',
        can_view_all=can_view_all,
    )


@bp.get('/sqe/reclamacoes/enviadas/data')
@login_required
def sq_reclamacoes_enviadas_data():
    args = request.args
    page = _parse_int_arg(args.get('page'), 1, minimum=1, maximum=10_000)
    per_page = _parse_int_arg(args.get('per_page'), 20, minimum=5, maximum=200)

    items, can_view_all = _fetch_visible_records(args.get('q') or '')
    filtered, filter_options = _apply_reclamacao_filters(
        items,
        tipo_filter=args.get('tipo') or '',
        marca_filter=args.get('marca') or '',
        date_filter=args.get('data') or '',
        pendencia_filter=args.get('pendencia') or '',
    )
    pagination = _paginate_items(filtered, page, per_page)

    return jsonify({
        'ok': True,
        'can_view_all': can_view_all,
        'items': pagination['items'],
        'count': pagination['total'],
        'total': pagination['total'],
        'page': pagination['page'],
        'per_page': pagination['per_page'],
        'pages': pagination['pages'],
        'page_count': pagination['page_count'],
        'start': pagination['start'],
        'end': pagination['end'],
        'has_prev': pagination['has_prev'],
        'has_next': pagination['has_next'],
        'filters': filter_options,
    })


@bp.get('/sqe/reclamacoes/enviadas/<source>/<int:rid>/detail')
@login_required
def sq_reclamacoes_enviadas_detail(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    can_edit_corrections = _can_edit_corrections_for_row(row)
    can_edit_info_fields = _can_edit_info_fields_for_row(row, source)
    return jsonify({
        'ok': True,
        'record': _serialize_record(row),
        'evidence': _build_evidence_payload(source, row),
        'pendencia': _fetch_pendencia_by_bqr(row['bqr'] or ''),
        'can_edit_corrections': can_edit_corrections,
        'can_edit_info_fields': can_edit_info_fields,
    })


@bp.get('/sqe/reclamacoes/enviadas/<source>/<int:rid>/evidencias/<path:filename>')
@login_required
def sq_reclamacoes_enviadas_evidence_file(source: str, rid: int, filename: str):
    row = _get_record_or_404(source, rid, initialize=False)
    safe_name = os.path.basename(filename or '')
    if safe_name != filename:
        abort(404)
    folder_path, _tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    file_path = os.path.join(folder_path, safe_name)
    if not os.path.isfile(file_path):
        abort(404)
    from app.evidence_media import send_evidence
    return send_evidence(folder_path, safe_name)


@bp.get('/sqe/reclamacoes/enviadas/<source>/<int:rid>/download-evidence-zip')
@login_required
def sq_reclamacoes_enviadas_download_evidence_zip(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    folder_path, _tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    if not os.path.isdir(folder_path):
        return jsonify({'ok': False, 'error': 'Pasta de evidências não encontrada para este ID.'}), 404

    files_to_zip: list[tuple[str, str]] = []
    for file_name in sorted(os.listdir(folder_path), key=str.lower):
        safe_name = os.path.basename(file_name or '')
        if safe_name != file_name:
            continue
        file_path = os.path.join(folder_path, safe_name)
        if os.path.isfile(file_path):
            files_to_zip.append((safe_name, file_path))

    if not files_to_zip:
        return jsonify({'ok': False, 'error': 'Nenhuma evidência foi encontrada para download.'}), 404

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, mode='w', compression=zipfile.ZIP_DEFLATED) as archive:
        for safe_name, file_path in files_to_zip:
            archive.write(file_path, arcname=safe_name)
    zip_buffer.seek(0)

    bqr_token = _download_filename_token(row['bqr'] or '') or str(row['id'] or rid)
    part_number_token = _download_filename_token(row['part_number'] or '') or 'sem-partnumber'
    part_name_token = _download_filename_token(row['part_name'] or '') or 'sem-partname'
    download_name = f'{bqr_token}_{part_number_token}_{part_name_token}.zip'
    return send_file(
        zip_buffer,
        mimetype='application/zip',
        as_attachment=True,
        download_name=download_name,
    )


@bp.post('/sqe/reclamacoes/enviadas/<source>/<int:rid>/create-folder')
@login_required
def sq_reclamacoes_enviadas_create_folder(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    _assert_owner_access(row)

    folder_path, tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    existed = os.path.isdir(folder_path)
    os.makedirs(folder_path, exist_ok=True)

    return jsonify({
        'ok': True,
        'exists': existed,
        'folder': folder_path,
        'tipo_dir': tipo_dir,
    })


@bp.post('/sqe/reclamacoes/enviadas/<source>/<int:rid>/upload-evidence')
@login_required
def sq_reclamacoes_enviadas_upload_evidence(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    _assert_owner_access(row)

    folder_path, tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    os.makedirs(folder_path, exist_ok=True)
    is_subparte = _is_subparte_tipo(row['tipo_id'] or '')
    group_to_prefix = SUBPARTE_EVIDENCE_GROUP_TO_PREFIX if is_subparte else EVIDENCE_GROUP_TO_PREFIX
    if is_subparte and any(f and (f.filename or '').strip() for f in request.files.getlist('etiquetas_files')):
        return jsonify({'ok': False, 'error': 'IDs de Subparte não aceitam upload na categoria Etiquetas.'}), 400

    bqr_slug = _bqr_slug_for_filename(row['bqr'] or '')
    if not bqr_slug:
        return jsonify({'ok': False, 'error': 'BQR inválido para nome de arquivo.'}), 400

    saved = []
    total_saved = 0
    for field_name, item_key in PENDING_EVIDENCE_FORM_FIELDS.items():
        prefix = group_to_prefix.get(item_key)
        if not prefix:
            continue
        files = [f for f in request.files.getlist(field_name) if f and (f.filename or '').strip()]
        if not files:
            continue
        for file_item in files:
            mime = (file_item.mimetype or '').lower()
            if mime and not (mime.startswith('image/') or mime.startswith('video/')):
                return jsonify({'ok': False, 'error': 'Apenas arquivos de imagem ou vídeo são permitidos.'}), 400
            is_video = _is_video_upload(file_item.filename or '', mime)
            ext = '.mp4' if is_video else _infer_upload_extension(file_item.filename or '', mime)
            stem = f'{prefix}-{bqr_slug}'
            out_path = _next_available_file_path(folder_path, stem, ext)
            saved_path = _save_uploaded_media_file(file_item, out_path, mime)
            saved.append({
                'item_pendencia': item_key,
                'file_name': os.path.basename(saved_path),
            })
            total_saved += 1

    if total_saved == 0:
        return jsonify({'ok': False, 'error': 'Selecione ao menos um arquivo para upload.'}), 400

    return jsonify({
        'ok': True,
        'folder': folder_path,
        'tipo_dir': tipo_dir,
        'count': total_saved,
        'saved': saved,
    })


@bp.post('/sqe/reclamacoes/enviadas/<source>/<int:rid>/update-field')
@login_required
def sq_reclamacoes_enviadas_update_field(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    if not _can_edit_info_fields_for_row(row, source):
        return jsonify({'ok': False, 'error': 'Somente o emissor pode corrigir campos da origem Atual.'}), 403
    if (source or '').strip().lower() != 'atual':
        return jsonify({'ok': False, 'error': 'Correção de campos não está disponível para IDs de Subparte.'}), 400

    payload = request.get_json(silent=True) or {}
    field_raw = str(payload.get('field') or '').strip()
    value_raw = payload.get('value')

    pendencia = _fetch_pendencia_by_bqr(row['bqr'] or '')
    if not pendencia or str(pendencia.get('status') or '').strip().upper() != 'ABERTA':
        return jsonify({'ok': False, 'error': 'Não existe pendência aberta para este ID.'}), 400

    pending_fields = _get_pending_items_for_type(pendencia, PENDENCIA_TYPE_INFO)
    if not pending_fields:
        return jsonify({'ok': False, 'error': 'A pendência aberta deste ID não é de correção de informação.'}), 400

    field_name = _normalize_pendencia_item(field_raw, PENDENCIA_TYPE_INFO)
    if not field_name or field_name not in PENDENCIA_FIELD_ITEMS:
        return jsonify({'ok': False, 'error': 'Campo inválido para correção.'}), 400

    if field_name == 'part_number':
        return jsonify({'ok': False, 'error': 'O Part Number é corrigido em Reclamações › Pendências, pelo fluxo Marca › Carro › Versão › Peça.'}), 400

    if pending_fields and field_name not in pending_fields:
        allowed_labels = ', '.join(PENDENCIA_FIELD_ITEMS.get(item, item) for item in pending_fields)
        return jsonify({'ok': False, 'error': f'Esta pendência solicita correção apenas dos campos: {allowed_labels}.'}), 400

    update_columns: dict[str, object] = {}
    if field_name == 'qtde':
        try:
            value = int(value_raw)
        except Exception:
            return jsonify({'ok': False, 'error': 'Quantidade inválida.'}), 400
        if value <= 0:
            return jsonify({'ok': False, 'error': 'Quantidade deve ser maior que zero.'}), 400
        update_columns['qtde'] = value
    elif field_name == 'origem':
        value = str(value_raw or '').strip()
        if value not in ORIGEM_OPTIONS:
            return jsonify({'ok': False, 'error': 'Origem inválida para correção.'}), 400
        update_columns['origem'] = value
    elif field_name == 'teste_aba_resultado':
        value_payload = value_raw if isinstance(value_raw, dict) else {}
        teste_aba = str(value_payload.get('teste_aba') or '').strip().upper()
        resultado_aba = str(value_payload.get('resultado_aba') or '').strip()
        if teste_aba not in ABA_OPTIONS:
            return jsonify({'ok': False, 'error': 'Selecione uma opção válida para o Teste ABA.'}), 400
        if teste_aba == 'SIM' and not resultado_aba:
            return jsonify({'ok': False, 'error': 'Informe o resultado do Teste ABA quando a resposta for SIM.'}), 400
        if teste_aba == 'NAO':
            resultado_aba = ''
        update_columns['teste_aba'] = teste_aba
        update_columns['resultado_aba'] = resultado_aba
        value = {
            'teste_aba': teste_aba,
            'resultado_aba': resultado_aba,
        }
    else:
        value = str(value_raw or '').strip()
        if not value:
            return jsonify({'ok': False, 'error': 'Informe o novo valor do campo.'}), 400
        update_columns[field_name] = value

    if field_name == 'qtde':
        # Quantidade reflete em Registros, Listas Mestras e Galpão (mesma rotina da tela de Pendências).
        from app.bqr_corrections import apply_sqe
        apply_sqe(row['bqr'] or '', {'qtde': update_columns['qtde']})
    else:
        conn = _get_conn()
        try:
            cur = conn.cursor()
            set_clause = ', '.join(f"{column}=?" for column in update_columns.keys())
            cur.execute(f"UPDATE id_ckd SET {set_clause} WHERE id=?", (*update_columns.values(), row['id']))
            conn.commit()
        finally:
            conn.close()

    return jsonify({
        'ok': True,
        'field': field_name,
        'field_label': PENDENCIA_FIELD_ITEMS.get(field_name, field_name),
        'value': value,
    })


@bp.post('/sqe/reclamacoes/enviadas/<source>/<int:rid>/upload-pending-evidence')
@login_required
def sq_reclamacoes_enviadas_upload_pending_evidence(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    _assert_owner_access(row)
    is_subparte = _is_subparte_tipo(row['tipo_id'] or '')
    group_to_prefix = SUBPARTE_EVIDENCE_GROUP_TO_PREFIX if is_subparte else EVIDENCE_GROUP_TO_PREFIX

    pendencia = _fetch_pendencia_by_bqr(row['bqr'] or '')
    if not pendencia or str(pendencia.get('status') or '').strip().upper() != 'ABERTA':
        return jsonify({'ok': False, 'error': 'Não existe pendência aberta para este ID.'}), 400

    pending_items = _get_pending_items_for_type(pendencia, PENDENCIA_TYPE_EVIDENCIA)
    if not pending_items:
        return jsonify({'ok': False, 'error': 'A pendência aberta deste ID não solicita envio de evidência.'}), 400

    selected_items = []
    for raw_item in request.form.getlist('item_pendencia'):
        item_key = _normalize_pendencia_item_for_type(raw_item, PENDENCIA_TYPE_EVIDENCIA)
        if item_key and item_key not in selected_items:
            selected_items.append(item_key)

    if not selected_items and len(pending_items) == 1:
        selected_items = [pending_items[0]]

    if not selected_items:
        return jsonify({'ok': False, 'error': 'Selecione ao menos um tipo de evidência pendente para o envio.'}), 400

    invalid_items = [item for item in selected_items if item not in pending_items or item not in group_to_prefix]
    if invalid_items:
        return jsonify({'ok': False, 'error': 'Há itens de evidência selecionados que não pertencem à pendência aberta.'}), 400
    if is_subparte and 'etiquetas' in selected_items:
        return jsonify({'ok': False, 'error': 'Pendência inválida para Subparte: etiqueta não é uma categoria aceita.'}), 400

    files_by_item: dict[str, list] = {item: [] for item in selected_items}
    for field_name, item_key in PENDING_EVIDENCE_FORM_FIELDS.items():
        if item_key not in selected_items:
            continue
        files_by_item[item_key].extend([f for f in request.files.getlist(field_name) if f and (f.filename or '').strip()])

    fallback_files = [f for f in request.files.getlist('files') if f and (f.filename or '').strip()]
    if fallback_files and not any(files_by_item.values()):
        for item_key in selected_items:
            files_by_item[item_key].extend(fallback_files)

    if not any(files_by_item.values()):
        return jsonify({'ok': False, 'error': 'Selecione ao menos um arquivo para upload.'}), 400

    folder_path, tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    os.makedirs(folder_path, exist_ok=True)

    bqr_slug = _bqr_slug_for_filename(row['bqr'] or '')
    if not bqr_slug:
        return jsonify({'ok': False, 'error': 'BQR inválido para nome de arquivo.'}), 400

    saved = []
    for item_key in selected_items:
        for file_item in files_by_item.get(item_key) or []:
            mime = (file_item.mimetype or '').lower()
            if mime and not (mime.startswith('image/') or mime.startswith('video/')):
                return jsonify({'ok': False, 'error': 'Apenas arquivos de imagem ou vídeo são permitidos.'}), 400
            is_video = _is_video_upload(file_item.filename or '', mime)
            ext = '.mp4' if is_video else _infer_upload_extension(file_item.filename or '', mime)
            prefix = group_to_prefix[item_key]
            stem = f'{prefix}-{bqr_slug}'
            out_path = _next_available_file_path(folder_path, stem, ext)
            saved_path = _save_uploaded_media_file(file_item, out_path, mime)
            saved.append({
                'item_pendencia': item_key,
                'file_name': os.path.basename(saved_path),
            })

    return jsonify({
        'ok': True,
        'folder': folder_path,
        'tipo_dir': tipo_dir,
        'item_pendencia': selected_items[0] if len(selected_items) == 1 else '',
        'itens_pendencia': selected_items,
        'count': len(saved),
        'saved': saved,
    })
