import os
import sqlite3
from datetime import datetime
import json
import unicodedata
from flask import render_template, jsonify, request
from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp
from .id import DB_PATH as SQE_DB_PATH, _get_logged_user_colaborador, _get_logged_username, ensure_id_ckd_tables, ensure_id_subpartes_tables

# Usa a mesma base de dados dos demais módulos
DB_PATH = SQE_DB_PATH


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


ALLOWED_MANAGE_ALL_LEVELS = {
    'administrativo',
    'assistencia',
    'avancado',
    'lideranca',
    'altalideranca',
    'administrador',
}

PENDENCIA_TYPE_EVIDENCIA = 'FALTA_EVIDENCIA'
PENDENCIA_TYPE_INFO = 'INFO_INCORRETA'

PENDENCIA_TYPE_LABELS = {
    PENDENCIA_TYPE_EVIDENCIA: 'Falta Evidência',
    PENDENCIA_TYPE_INFO: 'Informações Incoerentes/Erradas',
}

PENDENCIA_EVIDENCE_ITEMS = {
    'pecaok': 'Peça OK',
    'pecang': 'Peça NG',
    'lote': 'Lote',
    'etiquetas': 'Etiqueta',
    'evidencias': 'Evidências',
}

PENDENCIA_FIELD_ITEMS = {
    # Part Number: corrigido em Pendências pelo fluxo Marca › Carro › Versão › Peça (app/bqr_corrections.py).
    'part_number': 'Part Number',
    'qtde': 'Quantidade',
    'lote': 'Lote',
    'lote_case': 'Case',
    'origem': 'Origem',
    'descricao_problema': 'Descrição',
    'diferenca_okng': 'DIF OK NG',
    'teste_aba_resultado': 'Teste e Resultado ABA',
}

PENDENCIA_TYPE_ORDER = [
    PENDENCIA_TYPE_EVIDENCIA,
    PENDENCIA_TYPE_INFO,
]


def _normalize_token(value: str) -> str:
    normalized = unicodedata.normalize('NFD', str(value or ''))
    normalized = normalized.encode('ascii', 'ignore').decode('ascii')
    return ''.join(ch for ch in normalized.lower().strip() if ch.isalnum())


def _normalize_pendencia_type(value: str) -> str:
    token = _normalize_token(value)
    if token in {'faltaevidencia', 'evidenciafaltante'}:
        return PENDENCIA_TYPE_EVIDENCIA
    if token in {'infoincorreta', 'informacaoincorreta', 'informacoesincoerentes', 'informacoesincoerenteserradas'}:
        return PENDENCIA_TYPE_INFO
    return ''


PENDENCIA_EVIDENCE_TOKEN_MAP = {
    _normalize_token(key): key for key in PENDENCIA_EVIDENCE_ITEMS.keys()
}

PENDENCIA_FIELD_TOKEN_MAP = {
    _normalize_token(key): key for key in PENDENCIA_FIELD_ITEMS.keys()
}

DATE_PARSE_FORMATS = (
    '%Y-%m-%d',
    '%Y-%m-%d %H:%M',
    '%Y-%m-%d %H:%M:%S',
    '%d/%m/%Y',
    '%d/%m/%Y %H:%M',
    '%d/%m/%Y %H:%M:%S',
)


def _item_options_for_type(tipo_pendencia: str) -> dict[str, str]:
    tipo = _normalize_pendencia_type(tipo_pendencia)
    if tipo == PENDENCIA_TYPE_EVIDENCIA:
        return PENDENCIA_EVIDENCE_ITEMS
    if tipo == PENDENCIA_TYPE_INFO:
        return PENDENCIA_FIELD_ITEMS
    return {}


def _normalize_pendencia_item_for_type(item_pendencia: str, tipo_pendencia: str) -> str:
    item = _normalize_token(item_pendencia)
    if _normalize_pendencia_type(tipo_pendencia) == PENDENCIA_TYPE_EVIDENCIA:
        return PENDENCIA_EVIDENCE_TOKEN_MAP.get(item, '')
    if _normalize_pendencia_type(tipo_pendencia) == PENDENCIA_TYPE_INFO:
        return PENDENCIA_FIELD_TOKEN_MAP.get(item, '')
    return ''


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


def _apply_reclamacao_filters(
    items: list[dict],
    tipo_filter: str = '',
    marca_filter: str = '',
    date_filter: str = '',
    status_filter: str = '',
) -> tuple[list[dict], dict]:
    tipo_query = str(tipo_filter or '').strip().casefold()
    marca_query = str(marca_filter or '').strip().casefold()
    date_query = _normalize_filter_date(date_filter)
    status_query = str(status_filter or '').strip().upper()

    tipo_options: set[str] = set()
    marca_options: set[str] = set()
    status_options: set[str] = {'ABERTA', 'FECHADA'}
    # Contagem por status com os demais filtros aplicados (barra de status da tela).
    status_counts = {'ABERTA': 0, 'FECHADA': 0, 'SEM': 0}
    filtered: list[dict] = []

    for item in items:
        tipo_value = str(item.get('tipo_id') or '').strip()
        marca_value = str(item.get('marca') or '').strip()
        status_value = str(item.get('pendencia_status') or '').strip().upper()
        if tipo_value:
            tipo_options.add(tipo_value)
        if marca_value:
            marca_options.add(marca_value)
        if status_value in {'ABERTA', 'FECHADA'}:
            status_options.add(status_value)

        if tipo_query and tipo_query not in tipo_value.casefold():
            continue
        if marca_query and marca_query not in marca_value.casefold():
            continue
        if date_query:
            item_date = _extract_iso_date(item.get('data'))
            if item_date != date_query:
                continue
        status_key = status_value if status_value in {'ABERTA', 'FECHADA'} else 'SEM'
        status_counts[status_key] += 1
        if status_query in {'ABERTA', 'FECHADA'} and status_value != status_query:
            continue
        if status_query == 'SEM' and status_key != 'SEM':
            continue

        filtered.append(item)

    return filtered, {
        'tipos': sorted(tipo_options, key=str.casefold),
        'marcas': sorted(marca_options, key=str.casefold),
        'statuses': [status for status in ('ABERTA', 'FECHADA') if status in status_options],
        'status_counts': {**status_counts, 'TODOS': sum(status_counts.values())},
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


def _pendencia_item_label(tipo_pendencia: str, item_pendencia: str) -> str:
    t = _normalize_pendencia_type(tipo_pendencia)
    key = _normalize_token(item_pendencia)
    if t == PENDENCIA_TYPE_EVIDENCIA:
        return PENDENCIA_EVIDENCE_ITEMS.get(key, item_pendencia or '')
    if t == PENDENCIA_TYPE_INFO:
        return PENDENCIA_FIELD_ITEMS.get(key, item_pendencia or '')
    return item_pendencia or ''


def _normalize_pendencias_payload(raw_pendencias, fallback_tipo: str = '', fallback_item: str = '') -> list[dict]:
    pendencias_in = raw_pendencias if isinstance(raw_pendencias, list) else []
    if not pendencias_in and (fallback_tipo or fallback_item):
        pendencias_in = [{
            'tipo_pendencia': fallback_tipo,
            'item_pendencia': fallback_item,
        }]

    grouped_items: dict[str, list[str]] = {}
    for entry in pendencias_in:
        if not isinstance(entry, dict):
            continue

        tipo = _normalize_pendencia_type(entry.get('tipo_pendencia') or entry.get('tipo') or '')
        if not tipo:
            continue

        raw_items = entry.get('itens_pendencia')
        if raw_items is None:
            raw_items = entry.get('items')
        if raw_items is None:
            raw_item = entry.get('item_pendencia') or entry.get('item') or ''
            raw_items = [raw_item] if raw_item else []
        elif isinstance(raw_items, str):
            raw_items = [part.strip() for part in raw_items.split(',') if part.strip()]
        elif not isinstance(raw_items, list):
            raw_items = [raw_items]

        normalized_items: list[str] = []
        for raw_item in raw_items:
            item = _normalize_pendencia_item_for_type(raw_item, tipo)
            if item and item not in normalized_items:
                normalized_items.append(item)

        if not normalized_items:
            raise ValueError(f'Selecione ao menos um item para {PENDENCIA_TYPE_LABELS.get(tipo, tipo)}.')

        grouped_items.setdefault(tipo, [])
        for item in normalized_items:
            if item not in grouped_items[tipo]:
                grouped_items[tipo].append(item)

    ordered_entries = [
        {
            'tipo_pendencia': tipo,
            'itens_pendencia': grouped_items[tipo],
        }
        for tipo in PENDENCIA_TYPE_ORDER
        if grouped_items.get(tipo)
    ]

    if not ordered_entries:
        raise ValueError('Selecione ao menos um tipo de pendência e um ou mais itens para cada tipo selecionado.')

    return ordered_entries


def _apply_source_pendencia_constraints(entries: list[dict], source_table: str) -> list[dict]:
    source = str(source_table or '').strip().lower()
    if source != 'id_subpartes':
        return entries

    constrained: list[dict] = []
    for entry in entries or []:
        tipo = _normalize_pendencia_type(entry.get('tipo_pendencia') or '')
        itens = list(entry.get('itens_pendencia') or [])
        if tipo == PENDENCIA_TYPE_EVIDENCIA:
            itens = [item for item in itens if _normalize_token(item) != 'etiquetas']
            if not itens:
                raise ValueError('Pendência de Subparte não aceita o item Etiqueta. Selecione ao menos um item válido.')
        constrained.append({'tipo_pendencia': tipo, 'itens_pendencia': itens})
    return constrained


def _serialize_pendencia_entries(entries: list[dict]) -> list[dict]:
    serialized: list[dict] = []
    for entry in entries:
        tipo = _normalize_pendencia_type(entry.get('tipo_pendencia') or '')
        if not tipo:
            continue
        option_map = _item_options_for_type(tipo)
        itens = []
        for item in entry.get('itens_pendencia') or []:
            normalized = _normalize_pendencia_item_for_type(item, tipo)
            if normalized and normalized not in itens:
                itens.append(normalized)
        if not itens:
            continue
        serialized.append({
            'tipo_pendencia': tipo,
            'tipo_pendencia_label': PENDENCIA_TYPE_LABELS.get(tipo, tipo),
            'itens_pendencia': itens,
            'itens_pendencia_labels': [option_map.get(item, item) for item in itens],
        })
    return serialized


def _load_pendencia_entries_from_row(row: sqlite3.Row | dict | None) -> list[dict]:
    if not row:
        return []

    keys = row.keys() if hasattr(row, 'keys') else row.keys()
    raw_json = row['pendencias_json'] if 'pendencias_json' in keys else ''
    if raw_json:
        try:
            loaded = json.loads(raw_json)
            return _normalize_pendencias_payload(loaded)
        except Exception:
            pass

    fallback_tipo = row['tipo_pendencia'] if 'tipo_pendencia' in keys else ''
    fallback_item = row['item_pendencia'] if 'item_pendencia' in keys else ''
    try:
        return _normalize_pendencias_payload([], fallback_tipo, fallback_item)
    except ValueError:
        return []


def _pendencia_entries_summary(entries: list[dict]) -> dict:
    serialized = _serialize_pendencia_entries(entries)
    if not serialized:
        return {
            'pendencias': [],
            'tipo_pendencia': '',
            'tipo_pendencia_label': '',
            'item_pendencia': '',
            'item_pendencia_label': '',
            'tipos_pendencia': [],
            'tipos_pendencia_labels': [],
            'itens_pendencia': [],
            'itens_pendencia_labels': [],
        }

    tipos = [entry['tipo_pendencia'] for entry in serialized]
    tipos_labels = [entry['tipo_pendencia_label'] for entry in serialized]
    itens: list[str] = []
    itens_labels: list[str] = []
    resumo_itens: list[str] = []
    for entry in serialized:
        itens.extend(entry['itens_pendencia'])
        itens_labels.extend(entry['itens_pendencia_labels'])
        resumo_itens.append(f"{entry['tipo_pendencia_label']}: {', '.join(entry['itens_pendencia_labels'])}")

    first_entry = serialized[0]
    first_item = first_entry['itens_pendencia'][0] if first_entry['itens_pendencia'] else ''

    return {
        'pendencias': serialized,
        'tipo_pendencia': first_entry['tipo_pendencia'],
        'tipo_pendencia_label': ' + '.join(tipos_labels),
        'item_pendencia': first_item,
        'item_pendencia_label': ' | '.join(resumo_itens),
        'tipos_pendencia': tipos,
        'tipos_pendencia_labels': tipos_labels,
        'itens_pendencia': itens,
        'itens_pendencia_labels': itens_labels,
    }


def _pendencia_status_payload_from_row(row: sqlite3.Row | dict | None) -> dict:
    if not row:
        return {
            'bqr': '',
            'status': '',
            'has_open': False,
            'pendencias': [],
            'resumo': '',
        }

    summary = _pendencia_entries_summary(_load_pendencia_entries_from_row(row))
    serialized_entries = summary['pendencias']
    resumo = ' | '.join(
        f"{entry['tipo_pendencia_label']}: {', '.join(entry['itens_pendencia_labels'])}"
        for entry in serialized_entries
        if entry.get('itens_pendencia_labels')
    )
    status = str(row['status'] or '').strip().upper() if hasattr(row, '__getitem__') else ''
    return {
        'bqr': row['bqr'] if hasattr(row, '__getitem__') else '',
        'status': status,
        'has_open': status == 'ABERTA',
        'pendencias': serialized_entries,
        'resumo': resumo,
    }


def _can_manage_all_current_ids() -> bool:
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return True
    return _normalize_token(profile.get('nivel') or '') in ALLOWED_MANAGE_ALL_LEVELS


def _record_belongs_to_user(row: sqlite3.Row, username: str, colaborador: str) -> bool:
    created_by = str(row['created_by'] or '').strip()
    owner_name = str(row['colaborador'] or '').strip()
    if username and created_by and created_by.casefold() == username.casefold():
        return True
    if colaborador and owner_name and owner_name.casefold() == colaborador.casefold():
        return True
    return False


def _load_current_record(*, rid=None, bqr=None, source=None):
    ensure_id_ckd_tables()
    ensure_id_subpartes_tables()
    source_name = str(source or '').strip().lower()
    if source_name not in {'', 'id_ckd', 'id_subpartes'}:
        return None

    conn = _get_conn()
    try:
        cur = conn.cursor()
        if source_name in {'', 'id_ckd'}:
            if rid is not None:
                cur.execute("SELECT *, 'id_ckd' AS source_table FROM id_ckd WHERE id=?", (rid,))
            else:
                cur.execute("SELECT *, 'id_ckd' AS source_table FROM id_ckd WHERE bqr=?", (bqr,))
            row = cur.fetchone()
            if row:
                return row
            if source_name == 'id_ckd':
                return None

        if rid is not None:
            cur.execute(
                '''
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
                       COALESCE(status_registro, 'ATIVO') AS status_registro,
                       'id_subpartes' AS source_table
                  FROM id_subpartes
                 WHERE id=?
                ''',
                (rid,),
            )
        else:
            cur.execute(
                '''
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
                       COALESCE(status_registro, 'ATIVO') AS status_registro,
                       'id_subpartes' AS source_table
                  FROM id_subpartes
                 WHERE "BQR"=?
                ''',
                (bqr,),
            )
        return cur.fetchone()
    finally:
        conn.close()


def _assert_record_access(row: sqlite3.Row):
    if not row:
        return False, (jsonify({'ok': False, 'error': 'ID não encontrado no Atual.'}), 404)

    status_registro = (row['status_registro'] or 'ATIVO').strip().upper()
    if status_registro == 'CANCELADO':
        return False, (jsonify({'ok': False, 'error': 'IDs cancelados não podem receber pendência.'}), 400)

    if _can_manage_all_current_ids():
        return True, None

    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    if _record_belongs_to_user(row, username, colaborador):
        return True, None
    return False, (jsonify({'ok': False, 'error': 'Você não tem permissão para abrir ou editar pendência neste ID.'}), 403)


def _fetch_visible_current_records(search_term: str = '') -> tuple[list[dict], bool]:
    ensure_id_ckd_tables()
    ensure_id_subpartes_tables()
    ensure_pendencias_table()
    can_manage_all = _can_manage_all_current_ids()
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    query = (search_term or '').strip().lower()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
                 SELECT i.id,
                       i.bqr,
                       i.tipo_id,
                       i.data,
                       i.colaborador,
                       i.created_by,
                       i.marca,
                       i.modelo,
                       i.part_number,
                       i.part_name,
                       COALESCE(i.status_registro, 'ATIVO') AS status_registro,
                       i.source_table,
                       p.tipo_pendencia,
                       p.item_pendencia,
                       p.pendencias_json,
                       p.comentario,
                       p.status AS pendencia_status,
                       p.data_abertura,
                       p.data_fechamento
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
                             COALESCE(status_registro, 'ATIVO') AS status_registro,
                             'id_ckd' AS source_table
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
                             COALESCE(status_registro, 'ATIVO') AS status_registro,
                             'id_subpartes' AS source_table
                         FROM id_subpartes
                   ) i
                   LEFT JOIN pendencias_sqe p ON p.bqr = i.bqr
                  WHERE COALESCE(i.status_registro, 'ATIVO') <> 'CANCELADO'
                  ORDER BY i.id DESC
            """
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = []
    for row in rows:
        if not can_manage_all and not _record_belongs_to_user(row, username, colaborador):
            continue
        pendencia_summary = _pendencia_entries_summary(_load_pendencia_entries_from_row(row))
        haystack = ' '.join([
            str(row['bqr'] or ''),
            str(row['tipo_id'] or ''),
            str(row['colaborador'] or ''),
            str(row['marca'] or ''),
            str(row['modelo'] or ''),
            str(row['part_number'] or ''),
            str(row['part_name'] or ''),
            str(pendencia_summary['tipo_pendencia_label'] or ''),
            str(pendencia_summary['item_pendencia_label'] or ''),
        ]).lower()
        if query and query not in haystack:
            continue
        items.append({
            'id': row['id'],
            'bqr': row['bqr'] or '',
            'tipo_id': row['tipo_id'] or '',
            'data': row['data'] or '',
            'colaborador': row['colaborador'] or '',
            'marca': row['marca'] or '',
            'modelo': row['modelo'] or '',
            'part_number': row['part_number'] or '',
            'part_name': row['part_name'] or '',
            'pendencia_status': row['pendencia_status'] or '',
            'tipo_pendencia': pendencia_summary['tipo_pendencia'],
            'tipo_pendencia_label': pendencia_summary['tipo_pendencia_label'],
            'item_pendencia': pendencia_summary['item_pendencia'],
            'item_pendencia_label': pendencia_summary['item_pendencia_label'],
            'tipos_pendencia': pendencia_summary['tipos_pendencia'],
            'tipos_pendencia_labels': pendencia_summary['tipos_pendencia_labels'],
            'itens_pendencia': pendencia_summary['itens_pendencia'],
            'itens_pendencia_labels': pendencia_summary['itens_pendencia_labels'],
            'pendencias': pendencia_summary['pendencias'],
            'comentario': row['comentario'] or '',
            'data_abertura': row['data_abertura'] or '',
            'data_fechamento': row['data_fechamento'] or '',
            'source_table': row['source_table'] or 'id_ckd',
        })
    return items, can_manage_all


def ensure_pendencias_table():
    """Garante o schema final de pendências com suporte a múltiplos tipos e itens."""
    conn = _get_conn()
    try:
        cur = conn.cursor()
        # Se existir tabela com coluna antiga 'id', descarta para recriar no formato final
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='pendencias_sqe'")
        if cur.fetchone():
            cur.execute("PRAGMA table_info(pendencias_sqe)")
            cols = [r[1] for r in cur.fetchall()]
            if 'id' in cols:
                cur.execute("DROP TABLE pendencias_sqe")
        # Cria com o schema final
        cur.execute(
            "CREATE TABLE IF NOT EXISTS pendencias_sqe (\n"
            "  bqr TEXT PRIMARY KEY,\n"
            "  tipo_pendencia TEXT,\n"
            "  item_pendencia TEXT,\n"
            "  comentario TEXT,\n"
            "  colaborador TEXT,\n"
            "  status TEXT,\n"
            "  data_abertura TEXT,\n"
            "  data_fechamento TEXT\n"
            ")"
        )
        cur.execute("PRAGMA table_info(pendencias_sqe)")
        cols = {r[1] for r in cur.fetchall()}
        if 'item_pendencia' not in cols:
            cur.execute("ALTER TABLE pendencias_sqe ADD COLUMN item_pendencia TEXT")
        if 'pendencias_json' not in cols:
            cur.execute("ALTER TABLE pendencias_sqe ADD COLUMN pendencias_json TEXT")
        # Se porventura restou uma tabela temporária antiga, elimina
        cur.execute("DROP TABLE IF EXISTS pendencias_sqe_old")
        conn.commit()
    finally:
        conn.close()


@bp.route('/sqe/reclamacoes/pendencias')
@login_required
def sq_reclamacoes_pendencias():
    return render_template(
        'sqe/reclamacoes/pendencias.html',
        system_name='sqe',
        can_manage_all=_can_manage_all_current_ids(),
    )


@bp.get('/sqe/reclamacoes/pendencias/data')
@login_required
def sq_reclamacoes_pendencias_data():
    try:
        args = request.args
        page = _parse_int_arg(args.get('page'), 1, minimum=1, maximum=10_000)
        per_page = _parse_int_arg(args.get('per_page'), 20, minimum=5, maximum=200)

        items, can_manage_all = _fetch_visible_current_records(args.get('q') or '')
        filtered, filter_options = _apply_reclamacao_filters(
            items,
            tipo_filter=args.get('tipo') or '',
            marca_filter=args.get('marca') or '',
            date_filter=args.get('data') or '',
            status_filter=args.get('status') or '',
        )
        pagination = _paginate_items(filtered, page, per_page)

        return jsonify({
            'ok': True,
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
            'can_manage_all': can_manage_all,
            'filters': filter_options,
        })
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/sqe/reclamacoes/pendencias/open')
@login_required
def sq_reclamacoes_pendencias_open():
    """Abre uma nova pendência para um BQR existente no Atual (CKD ou Subparte).

    Body JSON esperado:
    {
      // uma das duas chaves para localizar o registro atual
      "id": 123,                // ID numérico em id_ckd (preferencial) ou
      "bqr": "BQRC 123/25S",   // BQR existente em id_ckd

      "tipo_pendencia": "...",
      "comentario": "...",
      "colaborador": "..."      // opcional; pode ser obtido da sessão em evolução
    }
    """
    try:
        ensure_pendencias_table()
        payload = request.get_json(silent=True) or {}

        rid = payload.get('id')
        rbqr = (payload.get('bqr') or '').strip()
        source = (payload.get('source') or payload.get('source_table') or '').strip()
        tipo_pendencia = (payload.get('tipo_pendencia') or '').strip()
        item_pendencia = (payload.get('item_pendencia') or '').strip()
        raw_pendencias = payload.get('pendencias')
        comentario = (payload.get('comentario') or '').strip()
        colaborador = (payload.get('colaborador') or '').strip()

        try:
            normalized_entries = _normalize_pendencias_payload(raw_pendencias, tipo_pendencia, item_pendencia)
        except ValueError as val_err:
            return jsonify({'ok': False, 'error': str(val_err)}), 400

        if not rid and not rbqr:
            return jsonify({'ok': False, 'error': 'Informe id ou bqr para localizar o registro atual.'}), 400

        row = _load_current_record(rid=rid if rid else None, bqr=rbqr if not rid else None, source=source)
        allowed, error_response = _assert_record_access(row)
        if not allowed:
            return error_response

        try:
            normalized_entries = _apply_source_pendencia_constraints(normalized_entries, row['source_table'] if isinstance(row, sqlite3.Row) else '')
        except ValueError as val_err:
            return jsonify({'ok': False, 'error': str(val_err)}), 400
        pendencia_summary = _pendencia_entries_summary(normalized_entries)
        tipo_pendencia = pendencia_summary['tipo_pendencia']
        item_pendencia = pendencia_summary['item_pendencia']
        pendencias_json = json.dumps(normalized_entries, ensure_ascii=True)

        bqr_val = row['bqr'] if isinstance(row, sqlite3.Row) else row[0]

        conn = _get_conn()
        try:
            cur = conn.cursor()
            # Inserir pendência (ABERTA)
            now_iso = brasilia_timestamp()
            status = 'ABERTA'
            cur.execute(
                "INSERT INTO pendencias_sqe (bqr, tipo_pendencia, item_pendencia, pendencias_json, comentario, colaborador, status, data_abertura, data_fechamento)\n"
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)",
                (bqr_val, tipo_pendencia, item_pendencia, pendencias_json, comentario, colaborador, status, now_iso)
            )
            conn.commit()
        finally:
            conn.close()

        return jsonify({'ok': True, 'bqr': bqr_val, 'status': 'ABERTA', 'pendencias': pendencia_summary['pendencias']})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


def _record_snapshot(row) -> dict:
    """Dados atuais do registro mostrados na correção (Sub-partes guardam a quantidade em Qtd_Subparte)."""
    if not row:
        return {}
    source = str(row['source_table'] or 'id_ckd')
    qtde = row['qtde'] if 'qtde' in row.keys() else None
    if source == 'id_subpartes':
        conn = _get_conn()
        try:
            found = conn.execute('SELECT "Qtd_Subparte" FROM id_subpartes WHERE id=?', (row['id'],)).fetchone()
            qtde = found[0] if found else None
        finally:
            conn.close()
    return {
        'source_table': source,
        'tipo_id': row['tipo_id'] or '',
        'marca': row['marca'] or '',
        'modelo': row['modelo'] or '',
        'part_number': row['part_number'] or '',
        'part_name': row['part_name'] or '',
        'qtde': qtde,
    }


@bp.get('/sqe/reclamacoes/pendencias/get')
@login_required
def sq_reclamacoes_pendencias_get():
    """Obtém a pendência por BQR, se existir."""
    try:
        ensure_pendencias_table()
        ensure_id_ckd_tables()
        bqr = (request.args.get('bqr') or '').strip()
        if not bqr:
            return jsonify({'ok': False, 'error': 'Parâmetro bqr é obrigatório'}), 400

        record_row = _load_current_record(bqr=bqr)
        allowed, error_response = _assert_record_access(record_row)
        if not allowed:
            return error_response

        conn = _get_conn()
        try:
            cur = conn.cursor()
            cur.execute("SELECT * FROM pendencias_sqe WHERE bqr=?", (bqr,))
            row = cur.fetchone()
            record = _record_snapshot(record_row)
            if not row:
                return jsonify({'ok': True, 'item': None, 'record': record})
            item = dict(row)
            item.update(_pendencia_entries_summary(_load_pendencia_entries_from_row(row)))
            return jsonify({'ok': True, 'item': item, 'record': record})
        finally:
            conn.close()
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/reclamacoes/pendencias/status')
@login_required
def sq_reclamacoes_pendencias_status():
    try:
        ensure_pendencias_table()
        raw_bqrs = (request.args.get('bqrs') or '').strip()
        bqrs = []
        for value in raw_bqrs.split(','):
            item = value.strip()
            if item and item not in bqrs:
                bqrs.append(item)

        if not bqrs:
            return jsonify({'ok': True, 'statuses': {}})

        placeholders = ','.join(['?'] * len(bqrs))
        conn = _get_conn()
        try:
            cur = conn.cursor()
            cur.execute(
                f"SELECT bqr, tipo_pendencia, item_pendencia, pendencias_json, status FROM pendencias_sqe WHERE bqr IN ({placeholders})",
                tuple(bqrs),
            )
            rows = cur.fetchall()
        finally:
            conn.close()

        statuses = {bqr: {'bqr': bqr, 'status': '', 'has_open': False, 'pendencias': [], 'resumo': ''} for bqr in bqrs}
        for row in rows:
            statuses[row['bqr']] = _pendencia_status_payload_from_row(row)
        return jsonify({'ok': True, 'statuses': statuses})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/sqe/reclamacoes/pendencias/save')
@login_required
def sq_reclamacoes_pendencias_save():
    """Cria/atualiza a pendência de um BQR (BQR como chave lógica).

    - Valida que o BQR exista na tabela Atual (id_ckd ou id_subpartes), não aceita BQRs somente no arquivo.
    - Se não existir pendência: insere com data_abertura=agora; data_fechamento NULL (exceto status FECHADA → data_fechamento=agora)
    - Se existir: atualiza campos; ajusta data_fechamento conforme status (FECHADA => agora, caso contrário NULL)
    """
    try:
        ensure_pendencias_table()
        payload = request.get_json(silent=True) or {}
        bqr = (payload.get('bqr') or '').strip()
        tipo_pendencia = (payload.get('tipo_pendencia') or '').strip()
        item_pendencia = (payload.get('item_pendencia') or '').strip()
        raw_pendencias = payload.get('pendencias')
        comentario = (payload.get('comentario') or '').strip()
        colaborador = (payload.get('colaborador') or '').strip()
        status = (payload.get('status') or 'ABERTA').strip().upper()
        if not bqr:
            return jsonify({'ok': False, 'error': 'BQR é obrigatório'}), 400

        try:
            normalized_entries = _normalize_pendencias_payload(raw_pendencias, tipo_pendencia, item_pendencia)
        except ValueError as val_err:
            return jsonify({'ok': False, 'error': str(val_err)}), 400

        record_row = _load_current_record(bqr=bqr)
        allowed, error_response = _assert_record_access(record_row)
        if not allowed:
            return error_response

        try:
            normalized_entries = _apply_source_pendencia_constraints(normalized_entries, record_row['source_table'] if isinstance(record_row, sqlite3.Row) else '')
        except ValueError as val_err:
            return jsonify({'ok': False, 'error': str(val_err)}), 400
        pendencia_summary = _pendencia_entries_summary(normalized_entries)
        tipo_pendencia = pendencia_summary['tipo_pendencia']
        item_pendencia = pendencia_summary['item_pendencia']
        pendencias_json = json.dumps(normalized_entries, ensure_ascii=True)

        conn = _get_conn()
        try:
            cur = conn.cursor()
            # existe pendência?
            cur.execute("SELECT status FROM pendencias_sqe WHERE bqr=?", (bqr,))
            row = cur.fetchone()
            now_iso = brasilia_timestamp()
            if not row:
                # insert
                data_fech = now_iso if status == 'FECHADA' else None
                cur.execute(
                    "INSERT INTO pendencias_sqe (bqr, tipo_pendencia, item_pendencia, pendencias_json, comentario, colaborador, status, data_abertura, data_fechamento)\n"
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (bqr, tipo_pendencia, item_pendencia, pendencias_json, comentario, colaborador, status, now_iso, data_fech)
                )
            else:
                # update
                if status == 'FECHADA':
                    cur.execute(
                        "UPDATE pendencias_sqe SET tipo_pendencia=?, item_pendencia=?, pendencias_json=?, comentario=?, colaborador=?, status=?, data_fechamento=? WHERE bqr=?",
                        (tipo_pendencia, item_pendencia, pendencias_json, comentario, colaborador, status, now_iso, bqr)
                    )
                else:
                    cur.execute(
                        "UPDATE pendencias_sqe SET tipo_pendencia=?, item_pendencia=?, pendencias_json=?, comentario=?, colaborador=?, status=?, data_fechamento=NULL WHERE bqr=?",
                        (tipo_pendencia, item_pendencia, pendencias_json, comentario, colaborador, status, bqr)
                    )
            conn.commit()
        finally:
            conn.close()
        return jsonify({'ok': True, 'pendencias': pendencia_summary['pendencias']})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/sqe/reclamacoes/pendencias/corrigir')
@login_required
def sq_reclamacoes_pendencias_corrigir():
    """Corrige Part Number (fluxo de seleção) e/ou Quantidade pedidos na pendência aberta do BQR.

    A correção reflete em Registros, Listas Mestras e Galpão (app/bqr_corrections.py).
    """
    from app.bqr_corrections import CorrectionError, apply_sqe, build_updates

    payload = request.get_json(silent=True) or {}
    bqr = str(payload.get('bqr') or '').strip()
    if not bqr:
        return jsonify({'ok': False, 'error': 'BQR é obrigatório.'}), 400
    try:
        ensure_pendencias_table()
        record_row = _load_current_record(bqr=bqr)
        allowed, error_response = _assert_record_access(record_row)
        if not allowed:
            return error_response
        conn = _get_conn()
        try:
            pend_row = conn.execute('SELECT * FROM pendencias_sqe WHERE bqr=?', (bqr,)).fetchone()
        finally:
            conn.close()
        if not pend_row or str(pend_row['status'] or '').strip().upper() != 'ABERTA':
            return jsonify({'ok': False, 'error': 'Não existe pendência aberta para este ID.'}), 400
        pending_fields = {
            item
            for entry in _load_pendencia_entries_from_row(pend_row)
            if entry.get('tipo_pendencia') == PENDENCIA_TYPE_INFO
            for item in entry.get('itens_pendencia') or []
        }
        updates = build_updates(payload, {'bqr': bqr, 'marca': record_row['marca']}, pending_fields)
        totals = apply_sqe(bqr, updates)
        return jsonify({'ok': True, 'bqr': bqr, 'updated': totals, 'record': _record_snapshot(_load_current_record(bqr=bqr))})
    except CorrectionError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500
