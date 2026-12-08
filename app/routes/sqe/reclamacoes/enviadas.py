import mimetypes
import os
import sqlite3
import unicodedata
import io
import zipfile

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
from app.common.paging import paginate_items as _paginate_items, parse_int_arg as _parse_int_arg, page_payload
from app.common.sql import record_belongs_to_user as _record_belongs_to_user
from app.common.text import format_file_size as _format_file_size
from app.common.reclamacoes import normalize_pendencia_type as _normalize_pendencia_type, PENDENCIA_TYPE_EVIDENCIA, PENDENCIA_TYPE_INFO
from app.services.sqe.reclamacoes.enviadas import (
    _apply_reclamacao_filters,
    _can_view_all_records,
    _can_view_basic_user_records,
    _detect_evidence_group,
    _is_subparte_tipo,
    _normalize_identity_token,
    _normalize_matricula_token,
    _record_belongs_to_basic_user,
    _serialize_record,
)
from app.services.sqe.reclamacoes import correcao_campo
from app.services.sqe.reclamacoes import enviadas as _servico
from app.services.sqe.reclamacoes.enviadas import (
    SOURCE_TABLES,
)
from app.web import json_error
from app.services import midia
from app.services.sqe.reclamacoes import evidencias_pendentes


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


def _download_filename_token(value: object) -> str:
    return _servico._download_filename_token(
        value,
        _sanitize_windows_folder_name=_sanitize_windows_folder_name)


def _normalize_pendencia_item(value: str, expected_type: str) -> str:
    return _servico._normalize_pendencia_item(
        value,
        expected_type,
        PENDENCIA_EVIDENCE_TOKEN_MAP=PENDENCIA_EVIDENCE_TOKEN_MAP,
        PENDENCIA_FIELD_TOKEN_MAP=PENDENCIA_FIELD_TOKEN_MAP)


def _can_edit_corrections_for_row(row: sqlite3.Row) -> bool:
    return _servico._can_edit_corrections_for_row(
        row,
        _can_manage_all_current_ids=_can_manage_all_current_ids,
        _get_logged_user_colaborador=_get_logged_user_colaborador,
        _get_logged_username=_get_logged_username)


def _can_edit_info_fields_for_row(row: sqlite3.Row, source: str) -> bool:
    return _servico._can_edit_info_fields_for_row(
        row,
        source,
        _get_logged_user_colaborador=_get_logged_user_colaborador,
        _get_logged_username=_get_logged_username)


def _assert_owner_access(row: sqlite3.Row) -> None:
    if _can_edit_corrections_for_row(row):
        return
    abort(403)


def _get_pending_items_for_type(pendencia: dict | None, target_type: str) -> list[str]:
    return _servico._get_pending_items_for_type(
        pendencia,
        target_type,
        _normalize_pendencia_item_for_type=_normalize_pendencia_item_for_type)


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
                SELECT Matricula, Nome, Colaborador
                  FROM usuarios
                 WHERE TRIM(COALESCE(Estacao, '')) = ''   -- usuário básico = sem estação definida
                """
            )
            for row in cur.fetchall() or []:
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


def _record_visible_for_profile(
    row: sqlite3.Row,
    profile: dict,
    username: str,
    colaborador: str,
    can_view_all: bool | None = None,
    basic_identities: dict[str, set[str]] | None = None,
) -> bool:
    return _servico._record_visible_for_profile(
        row,
        profile,
        username,
        colaborador,
        can_view_all,
        basic_identities,
        _load_basic_user_identity_sets=_load_basic_user_identity_sets)


def _is_readonly_db_error(exc: Exception) -> bool:
    return isinstance(exc, sqlite3.OperationalError) and 'readonly' in str(exc).lower()


def _table_exists_for_read(table_name: str) -> bool:
    return _servico._table_exists_for_read(table_name, _get_conn=_get_conn)


def _ensure_record_tables_for_read(source_key: str = '') -> None:
    _servico._ensure_record_tables_for_read(
        source_key,
        _is_readonly_db_error=_is_readonly_db_error,
        _table_exists_for_read=_table_exists_for_read,
        ensure_id_ckd_tables=ensure_id_ckd_tables,
        ensure_id_subpartes_tables=ensure_id_subpartes_tables)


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
                      COALESCE("part_number", '') AS part_number,
                      COALESCE("part_name", '') AS part_name,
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
                       COALESCE("part_number", '') AS part_number,
                       COALESCE("part_name", '') AS part_name,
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
                       (COALESCE("BQR", '') || ' ' || COALESCE("part_number", '') || ' ' || COALESCE("part_name", '')) AS titulo_concatenado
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

    return jsonify(page_payload(pagination, can_view_all=can_view_all, filters=filter_options))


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
        return json_error('Pasta de evidências não encontrada para este ID.', 404)

    files_to_zip: list[tuple[str, str]] = []
    for file_name in sorted(os.listdir(folder_path), key=str.lower):
        safe_name = os.path.basename(file_name or '')
        if safe_name != file_name:
            continue
        file_path = os.path.join(folder_path, safe_name)
        if os.path.isfile(file_path):
            files_to_zip.append((safe_name, file_path))

    if not files_to_zip:
        return json_error('Nenhuma evidência foi encontrada para download.', 404)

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


def _evidence_prefixes(row) -> tuple[bool, dict]:
    is_subparte = _is_subparte_tipo(row['tipo_id'] or '')
    return is_subparte, SUBPARTE_EVIDENCE_GROUP_TO_PREFIX if is_subparte else EVIDENCE_GROUP_TO_PREFIX


def _save_evidence(file_item, folder_path: str, stem: str) -> str:
    return midia.salvar_midia(file_item, folder_path, stem, eh_video=_is_video_upload,
                              extensao=_infer_upload_extension, proximo_caminho=_next_available_file_path,
                              gravar=_save_uploaded_media_file)


@bp.post('/sqe/reclamacoes/enviadas/<source>/<int:rid>/upload-evidence')
@login_required
def sq_reclamacoes_enviadas_upload_evidence(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    _assert_owner_access(row)

    folder_path, tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    os.makedirs(folder_path, exist_ok=True)
    is_subparte, group_to_prefix = _evidence_prefixes(row)
    if is_subparte and midia.arquivos_enviados(request.files.getlist('etiquetas_files')):
        return json_error('IDs de Subparte não aceitam upload na categoria Etiquetas.')
    bqr_slug = _bqr_slug_for_filename(row['bqr'] or '')
    if not bqr_slug:
        return json_error('BQR inválido para nome de arquivo.')

    saved = []
    for field_name, item_key in PENDING_EVIDENCE_FORM_FIELDS.items():
        prefix = group_to_prefix.get(item_key)
        if not prefix:
            continue
        for file_item in midia.arquivos_enviados(request.files.getlist(field_name)):
            if not midia.tipo_aceito(file_item):
                return json_error('Apenas arquivos de imagem ou vídeo são permitidos.')
            name = _save_evidence(file_item, folder_path, f'{prefix}-{bqr_slug}')
            saved.append({'item_pendencia': item_key, 'file_name': name})
    if not saved:
        return json_error('Selecione ao menos um arquivo para upload.')
    return jsonify({'ok': True, 'folder': folder_path, 'tipo_dir': tipo_dir, 'count': len(saved), 'saved': saved})


def _is_open_pendencia(pendencia: dict | None) -> bool:
    return bool(pendencia) and str(pendencia.get('status') or '').strip().upper() == 'ABERTA'


@bp.post('/sqe/reclamacoes/enviadas/<source>/<int:rid>/update-field')
@login_required
def sq_reclamacoes_enviadas_update_field(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    if not _can_edit_info_fields_for_row(row, source):
        return json_error('Somente o emissor pode corrigir campos da origem Atual.', 403)
    if (source or '').strip().lower() != 'atual':
        return json_error('Correção de campos não está disponível para IDs de Subparte.')

    payload = request.get_json(silent=True) or {}
    pendencia = _fetch_pendencia_by_bqr(row['bqr'] or '')
    if not _is_open_pendencia(pendencia):
        return json_error('Não existe pendência aberta para este ID.')
    pending_fields = _get_pending_items_for_type(pendencia, PENDENCIA_TYPE_INFO)
    if not pending_fields:
        return json_error('A pendência aberta deste ID não é de correção de informação.')

    field_name = _normalize_pendencia_item(str(payload.get('field') or '').strip(), PENDENCIA_TYPE_INFO)
    try:
        correcao_campo.conferir_campo(field_name, pending_fields, PENDENCIA_FIELD_ITEMS)
        columns, value = correcao_campo.validar_valor(field_name, payload.get('value'), origens=ORIGEM_OPTIONS,
                                                      opcoes_aba=ABA_OPTIONS)
    except correcao_campo.CorrecaoInvalida as exc:
        return json_error(exc)

    if field_name == 'qtde':
        # Quantidade reflete em Registros, Listas Mestras e Galpão (mesma rotina da tela de Pendências).
        from app.bqr_corrections import apply_sqe
        apply_sqe(row['bqr'] or '', {'qtde': columns['qtde']})
    else:
        correcao_campo.gravar_no_registro(row['id'], columns, connect=_get_conn)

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
    is_subparte, group_to_prefix = _evidence_prefixes(row)

    pendencia = _fetch_pendencia_by_bqr(row['bqr'] or '')
    if not _is_open_pendencia(pendencia):
        return json_error('Não existe pendência aberta para este ID.')
    pending_items = _get_pending_items_for_type(pendencia, PENDENCIA_TYPE_EVIDENCIA)
    if not pending_items:
        return json_error('A pendência aberta deste ID não solicita envio de evidência.')
    try:
        selected_items = evidencias_pendentes.itens_selecionados(
            request.form.getlist('item_pendencia'), pending_items, group_to_prefix, subparte=is_subparte,
            normalizar=lambda raw: _normalize_pendencia_item_for_type(raw, PENDENCIA_TYPE_EVIDENCIA))
        files_by_item = evidencias_pendentes.distribuir_arquivos(
            selected_items, PENDING_EVIDENCE_FORM_FIELDS, request.files.getlist)
    except evidencias_pendentes.EnvioInvalido as exc:
        return json_error(exc)

    folder_path, tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    os.makedirs(folder_path, exist_ok=True)
    bqr_slug = _bqr_slug_for_filename(row['bqr'] or '')
    if not bqr_slug:
        return json_error('BQR inválido para nome de arquivo.')

    saved = []
    for item_key in selected_items:
        for file_item in files_by_item[item_key]:
            if not midia.tipo_aceito(file_item):
                return json_error('Apenas arquivos de imagem ou vídeo são permitidos.')
            name = _save_evidence(file_item, folder_path, f'{group_to_prefix[item_key]}-{bqr_slug}')
            saved.append({'item_pendencia': item_key, 'file_name': name})
    return jsonify({
        'ok': True, 'folder': folder_path, 'tipo_dir': tipo_dir,
        'item_pendencia': selected_items[0] if len(selected_items) == 1 else '',
        'itens_pendencia': selected_items, 'count': len(saved), 'saved': saved,
    })
