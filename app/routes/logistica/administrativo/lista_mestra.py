import sqlite3
from datetime import date, datetime
from io import BytesIO

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook, load_workbook

from app.access_control import get_profile_and_permissions
from app.dms_status import normalize_dms_status
from app.routes import bp, login_required
from app.routes.banco_dados.tabelas import (
    AUDIT_IDMS_CHANGAN_TABLE,
    AUDIT_IDMS_TABLE,
    DB_PATH as BANCO_DADOS_DB_PATH,
    ensure_audit_idms_table,
)
from app.routes.logistica.reclamacoes.id import _get_conn


ALLOWED_BRANDS = ('Chery', 'Changan')
VISIBLE_SHARED_FIELDS = [
    {'key': 'grupo_falha', 'label': 'Grupo de Falha', 'type': 'text'},
    {'key': 'lote', 'label': 'Lote', 'type': 'text'},
    {'key': 'data', 'label': 'Data', 'type': 'date'},
]
VISIBLE_REPOSICAO_EXTRA_FIELDS = [
    {'key': 'descricao_problema', 'label': 'Descricao do Problema', 'type': 'textarea'},
    {'key': 'modo_falha', 'label': 'Modo Falha', 'type': 'text'},
]
MASTER_LIST_DEFS = {
    'reposicao': {
        'page_title': 'Lista Mestra - Reposicao',
        'endpoint': 'main.log_lista_mestra_reposicao',
        'base_path': '/logistica/administrativo/lista_reposicao',
        'table_name': 'bd_log_lm_reposicao',
        'archive_table_name': 'bd_log_lm_reposicao_arquivo',
        'fields': [
            {'key': 'row_id', 'label': 'row_ID', 'db': 'row_ID', 'type': 'integer', 'readonly': True},
            {'key': 'bqr', 'label': 'BQR', 'db': 'BQR', 'type': 'text', 'edit_existing': False},
            {'key': 'marca', 'label': 'Marca', 'db': 'Marca', 'type': 'text', 'readonly': True, 'edit_existing': False},
            {'key': 'tipo', 'label': 'Tipo', 'db': 'Tipo', 'type': 'text', 'edit_existing': False},
            {'key': 'part_number', 'label': 'Part Number', 'db': 'Part Number', 'type': 'text', 'edit_existing': False},
            {'key': 'part_name', 'label': 'Part Name', 'db': 'Part Name', 'type': 'text', 'edit_existing': False},
            {'key': 'qtde', 'label': 'Qtde', 'db': 'Qtde', 'type': 'integer', 'edit_existing': False},
            {'key': 'dms', 'label': 'DMS', 'db': 'DMS', 'type': 'text', 'edit_existing': True},
            {'key': 'status_dms', 'label': 'Status DMS', 'db': 'Status DMS', 'type': 'text', 'edit_existing': False},
            {'key': 'feedback', 'label': 'Feedback', 'db': 'Feedback', 'type': 'textarea', 'edit_existing': False},
        ],
    },
    'melhoria': {
        'page_title': 'Lista Mestra - Melhoria',
        'endpoint': 'main.log_lista_mestra_melhoria',
        'base_path': '/logistica/administrativo/lista_melhoria',
        'table_name': 'bd_log_lm_melhoria',
        'archive_table_name': 'bd_log_lm_melhoria_arquivo',
        'fields': [
            {'key': 'row_id', 'label': 'row_ID', 'db': 'row_ID', 'type': 'integer', 'readonly': True},
            {'key': 'bqr', 'label': 'BQR', 'db': 'BQR', 'type': 'text', 'edit_existing': False},
            {'key': 'marca', 'label': 'Marca', 'db': 'Marca', 'type': 'text', 'readonly': True, 'edit_existing': False},
            {'key': 'tipo', 'label': 'Tipo', 'db': 'Tipo', 'type': 'text', 'edit_existing': False},
            {'key': 'part_number', 'label': 'Part Number', 'db': 'Part Number', 'type': 'text', 'edit_existing': False},
            {'key': 'part_name', 'label': 'Part Name', 'db': 'Part Name', 'type': 'text', 'edit_existing': False},
            {'key': 'qtde', 'label': 'Qtde', 'db': 'Qtde', 'type': 'integer', 'edit_existing': False},
            {'key': 'causa_raiz', 'label': 'Causa Raiz', 'db': 'Causa Raiz', 'type': 'textarea', 'edit_existing': True},
            {'key': 'data_email', 'label': 'Data Email', 'db': 'Data Email', 'type': 'date', 'edit_existing': True},
            {'key': 'status_melhoria', 'label': 'Status Melhoria', 'db': 'Status Melhoria', 'type': 'select', 'edit_existing': True, 'options': ['Enviado', 'Validação BP', 'Concluido', 'Improcedente']},
            {'key': 'resposta_email', 'label': 'Resposta Email', 'db': 'Resposta Email', 'type': 'date', 'edit_existing': True},
            {'key': 'acoes_contencao', 'label': 'Acoes Contencao', 'db': 'Acoes Contencao', 'type': 'textarea', 'edit_existing': True},
            {'key': 'acoes_definitivas', 'label': 'Acoes Definitivas', 'db': 'Acoes Definitivas', 'type': 'textarea', 'edit_existing': True},
            {'key': 'observacoes', 'label': 'Observacoes', 'db': 'Observacoes', 'type': 'textarea', 'edit_existing': True},
            {'key': 'breakpoint', 'label': 'BreakPoint', 'db': 'BreakPoint', 'type': 'textarea', 'edit_existing': True},
        ],
    },
}


def _quote_identifier(identifier: str) -> str:
    return '"' + str(identifier or '').replace('"', '""') + '"'


def _normalize_kind(kind: str) -> str:
    normalized = str(kind or '').strip().lower()
    if normalized not in MASTER_LIST_DEFS:
        raise ValueError('Lista mestra invalida.')
    return normalized


def _normalize_brand(brand: str) -> str:
    raw = str(brand or '').strip().lower()
    for option in ALLOWED_BRANDS:
        if option.lower() == raw:
            return option
    return ALLOWED_BRANDS[0]


def _resolve_master_brand(brand: str) -> str:
    raw = str(brand or '').strip().lower()
    for option in ALLOWED_BRANDS:
        if option.lower() == raw:
            return option
    return ''


def _coerce_int(value):
    if value in (None, ''):
        return None
    try:
        return int(float(str(value).strip().replace(',', '.')))
    except Exception:
        return None


def _normalize_text(value) -> str:
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d')
    if isinstance(value, date):
        return value.strftime('%Y-%m-%d')
    return str(value or '').strip()


def _format_display_date(value) -> str:
    if isinstance(value, datetime):
        return value.strftime('%d/%m/%Y')
    if isinstance(value, date):
        return value.strftime('%d/%m/%Y')

    raw = _normalize_text(value)
    if not raw:
        return ''

    candidate = raw.replace('.', '/')
    if 'T' in candidate:
        candidate = candidate.split('T', 1)[0]
    if ' ' in candidate and ':' in candidate:
        candidate = candidate.split(' ', 1)[0]

    for fmt in ('%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d', '%Y/%m/%d'):
        try:
            return datetime.strptime(candidate, fmt).strftime('%d/%m/%Y')
        except ValueError:
            continue
    return raw


def _require_admin_json():
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return jsonify({'ok': False, 'error': 'Apenas administrador pode usar esta acao.'}), 403


def _editable_keys_for_request(config: dict, row_id: int | None, is_admin: bool) -> set[str]:
    if not row_id:
        return {field['key'] for field in config['fields'] if field['key'] != 'row_id'} if is_admin else set()
    if config['table_name'] == 'bd_log_lm_reposicao':
        return {'dms'}
    editable = set()
    for field in config['fields']:
        if field['key'] == 'row_id':
            continue
        if field.get('edit_existing'):
            editable.add(field['key'])
    return editable


def _status_field_key(kind: str) -> str:
    return 'status_dms' if _normalize_kind(kind) == 'reposicao' else 'status_melhoria'


def _default_pending_status(kind: str) -> str:
    return 'PARA ENVIAR'


def _dynamic_status_dms(item: dict) -> str:
    return 'ENVIADO' if _normalize_text(item.get('dms') or '') else _default_pending_status('reposicao')


def _dynamic_feedback_dms(item: dict) -> str:
    return ''


def _lookup_audit_map(dms_values: list[str]) -> dict[str, dict]:
    normalized_values = [str(value or '').strip() for value in (dms_values or []) if str(value or '').strip()]
    if not normalized_values:
        return {}
    ensure_audit_idms_table()
    placeholders = ','.join(['?'] * len(normalized_values))
    conn = sqlite3.connect(BANCO_DADOS_DB_PATH, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 30000')
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        result = {}
        cur.execute(
            f'''SELECT {_quote_identifier("Requisition No.")} AS issue_no,
                       {_quote_identifier("Process result")} AS process_status,
                       {_quote_identifier("英文审核意见")} AS audit_opinion
                FROM {_quote_identifier(AUDIT_IDMS_TABLE)}
                WHERE TRIM(COALESCE({_quote_identifier("Requisition No.")}, "")) IN ({placeholders})''',
            normalized_values,
        )
        for row in cur.fetchall() or []:
            key = _normalize_text(row['issue_no'])
            if not key or key in result:
                continue
            result[key] = {
                'status_dms': normalize_dms_status(row['process_status']),
                'feedback': _normalize_text(row['audit_opinion']),
            }

        cur.execute(
            f'''SELECT {_quote_identifier("Issue No.")} AS issue_no,
                       {_quote_identifier("Process Status")} AS process_status,
                       {_quote_identifier("Audit Opinion")} AS audit_opinion
                FROM {_quote_identifier(AUDIT_IDMS_CHANGAN_TABLE)}
                WHERE TRIM(COALESCE({_quote_identifier("Issue No.")}, "")) IN ({placeholders})''',
            normalized_values,
        )
        for row in cur.fetchall() or []:
            key = _normalize_text(row['issue_no'])
            if not key:
                continue
            raw_status = _normalize_text(row['process_status'])
            result[key] = {
                'status_dms': normalize_dms_status(raw_status),
                'feedback': _normalize_text(row['audit_opinion']),
            }
        return result
    finally:
        conn.close()


def _resolve_reposicao_dynamic_values(dms_value: str, audit_map: dict[str, dict] | None = None) -> dict[str, str]:
    normalized_dms = _normalize_text(dms_value)
    if not normalized_dms:
        return {
            'status_dms': _default_pending_status('reposicao'),
            'feedback': '',
        }
    if normalized_dms.casefold() == 'cancelado':
        return {
            'status_dms': 'CANCELADO',
            'feedback': '',
        }
    manual_status = {
        'pago por email': 'Agreed',
        'rejeitado mas reposto': 'Agreed',
        'reparado': 'Reparado',
        'retorno prd': 'PRD',
        'sem lote': 'Erro IDMS',
        'pn n\u00e3o cadastrado': 'Erro IDMS',
    }.get(' '.join(normalized_dms.casefold().split()))
    if manual_status:
        return {'status_dms': manual_status, 'feedback': ''}
    local_audit_map = audit_map if audit_map is not None else _lookup_audit_map([normalized_dms])
    audit_item = local_audit_map.get(normalized_dms) or {}
    if not audit_item:
        return {
            'status_dms': 'ENVIADO',
            'feedback': '',
        }
    return {
        'status_dms': normalize_dms_status(audit_item.get('status_dms')) or 'ENVIADO',
        'feedback': _normalize_text(audit_item.get('feedback')),
    }


def _apply_reposicao_dynamic_fields(items: list[dict], brand: str) -> list[dict]:
    audit_map = _lookup_audit_map([item.get('dms') for item in items])

    for item in items:
        dynamic_values = _resolve_reposicao_dynamic_values(item.get('dms'), audit_map)
        item['status_dms'] = dynamic_values['status_dms']
        item['feedback'] = dynamic_values['feedback']
    return items


def _table_exists(cur: sqlite3.Cursor, table_name: str) -> bool:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1", (table_name,))
    return cur.fetchone() is not None


def _chunked(values: list[str], size: int = 800):
    for index in range(0, len(values), size):
        yield values[index:index + size]


def _load_master_detail_map(bqrs: list[object]) -> dict[str, dict[str, str]]:
    keys = sorted({str(_normalize_text(bqr)).upper() for bqr in (bqrs or []) if _normalize_text(bqr)})
    if not keys:
        return {}

    conn = _get_conn()
    try:
        cur = conn.cursor()
        detail_map: dict[str, dict[str, str]] = {}
        for table_name in ('id_logistica', 'id_logistica_arquivo'):
            if not _table_exists(cur, table_name):
                continue
            for chunk in _chunked(keys):
                placeholders = ','.join('?' for _ in chunk)
                cur.execute(
                    f'''
                    SELECT
                        UPPER(TRIM(COALESCE(bqr, ''))) AS bqr_key,
                        COALESCE(data, '') AS data,
                        COALESCE(lote, '') AS lote,
                        COALESCE(grupo_falha, '') AS grupo_falha,
                        COALESCE(descricao_problema, '') AS descricao_problema,
                        COALESCE(modo_falha, '') AS modo_falha
                    FROM {table_name}
                    WHERE UPPER(TRIM(COALESCE(bqr, ''))) IN ({placeholders})
                    ''',
                    chunk,
                )
                for row in cur.fetchall() or []:
                    bqr_key = _normalize_text(row['bqr_key']).upper()
                    if not bqr_key or bqr_key in detail_map:
                        continue
                    detail_map[bqr_key] = {
                        'data': _format_display_date(row['data']),
                        'lote': _normalize_text(row['lote']),
                        'grupo_falha': _normalize_text(row['grupo_falha']),
                        'descricao_problema': _normalize_text(row['descricao_problema']),
                        'modo_falha': _normalize_text(row['modo_falha']),
                    }
        return detail_map
    finally:
        conn.close()


def _ensure_master_table(kind: str) -> None:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    conn = _get_conn()
    try:
        cur = conn.cursor()
        _ensure_master_table_on_cursor(cur, kind)
        archive_table_name = str(config.get('archive_table_name') or '').strip()
        if archive_table_name:
            _ensure_archive_table_on_cursor(cur, kind, archive_table_name)
        conn.commit()
    finally:
        conn.close()


def _ensure_master_table_on_cursor(cur: sqlite3.Cursor, kind: str) -> None:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    table_name = config['table_name']
    _ensure_table_with_fields(cur, table_name, config['fields'])


def _ensure_archive_table_on_cursor(cur: sqlite3.Cursor, kind: str, table_name: str) -> None:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    _ensure_table_with_fields(cur, table_name, config['fields'])


def _ensure_table_with_fields(cur: sqlite3.Cursor, table_name: str, fields: list[dict]) -> None:
    column_defs = ['row_ID INTEGER PRIMARY KEY AUTOINCREMENT']
    for field in fields:
        if field['key'] == 'row_id':
            continue
        field_type = 'INTEGER' if field['type'] == 'integer' else 'TEXT'
        column_defs.append(f'{_quote_identifier(field["db"])} {field_type}')
    cur.execute(f'CREATE TABLE IF NOT EXISTS {_quote_identifier(table_name)} ({", ".join(column_defs)})')


def _table_name_for_kind(kind: str, archived: bool = False) -> str:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    if archived:
        archive_table_name = str(config.get('archive_table_name') or '').strip()
        if not archive_table_name:
            raise ValueError('Tabela de arquivo nao configurada.')
        return archive_table_name
    return config['table_name']


def _list_master_rows(kind: str, brand: str, archived: bool = False) -> list[dict]:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    normalized_brand = _normalize_brand(brand)
    table_name = _quote_identifier(_table_name_for_kind(kind, archived))
    select_fields = []
    for field in config['fields']:
        db_name = field['db']
        if field['key'] == 'row_id':
            select_fields.append(f'{_quote_identifier(db_name)} AS row_id')
        else:
            select_fields.append(f'{_quote_identifier(db_name)} AS {field["key"]}')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'SELECT {", ".join(select_fields)} FROM {table_name} WHERE UPPER(COALESCE({_quote_identifier("Marca")}, "")) = UPPER(?) ORDER BY row_ID DESC',
            (normalized_brand,),
        )
        rows = cur.fetchall() or []
        items = [dict(row) for row in rows]
        detail_map = _load_master_detail_map([item.get('bqr') for item in items])
        for item in items:
            detail = detail_map.get(_normalize_text(item.get('bqr')).upper(), {})
            item['grupo_falha'] = detail.get('grupo_falha', '')
            item['lote'] = detail.get('lote', '')
            item['data'] = detail.get('data', '')
        if _normalize_kind(kind) == 'reposicao':
            for item in items:
                detail = detail_map.get(_normalize_text(item.get('bqr')).upper(), {})
                item['descricao_problema'] = detail.get('descricao_problema', '')
                item['modo_falha'] = detail.get('modo_falha', '')
            items = _apply_reposicao_dynamic_fields(items, normalized_brand)
        return items
    finally:
        conn.close()


def _find_bqr_detail(bqr: str) -> dict | None:
    target_bqr = str(bqr or '').strip()
    if not target_bqr:
        return None
    conn = _get_conn()
    try:
        cur = conn.cursor()
        for table_name, source in (('id_logistica', 'Atual'), ('id_logistica_arquivo', 'Arquivo')):
            cur.execute(f'SELECT * FROM {table_name} WHERE bqr=? LIMIT 1', (target_bqr,))
            row = cur.fetchone()
            if not row:
                continue
            item = dict(row)
            item['fonte_banco'] = source
            return item
        return None
    finally:
        conn.close()


def _load_import_rows(file_storage) -> tuple[list[str], list[list]]:
    file_name = str(getattr(file_storage, 'filename', '') or '').lower()
    if not file_name.endswith(('.xlsx', '.xlsm')):
        raise ValueError('Envie um arquivo Excel .xlsx ou .xlsm.')
    workbook = load_workbook(file_storage, data_only=True)
    worksheet = workbook.active
    rows = list(worksheet.iter_rows(values_only=True))
    if not rows:
        raise ValueError('Arquivo vazio.')
    headers = [_normalize_text(value) for value in rows[0]]
    data_rows = [list(row) for row in rows[1:] if any(_normalize_text(cell) for cell in row)]
    return headers, data_rows


def _find_existing_master_row_id(cur: sqlite3.Cursor, kind: str, normalized: dict, archived: bool = False) -> int | None:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    table_name = _quote_identifier(_table_name_for_kind(kind, archived))
    row_id = _coerce_int(normalized.get('row_id'))
    if row_id:
        cur.execute(f'SELECT row_ID FROM {table_name} WHERE row_ID=?', (row_id,))
        row = cur.fetchone()
        if row:
            return int(row[0])
    bqr = _normalize_text(normalized.get('bqr'))
    marca = _normalize_text(normalized.get('marca'))
    part_number = _normalize_text(normalized.get('part_number'))
    if bqr and marca:
        cur.execute(
            f'SELECT row_ID FROM {table_name} WHERE UPPER(COALESCE({_quote_identifier("BQR")}, "")) = UPPER(?) AND UPPER(COALESCE({_quote_identifier("Marca")}, "")) = UPPER(?) AND UPPER(COALESCE({_quote_identifier("Part Number")}, "")) = UPPER(?) LIMIT 1',
            (bqr, marca, part_number),
        )
        row = cur.fetchone()
        if row:
            return int(row[0])
    return None


def delete_master_rows_by_bqrs(cur: sqlite3.Cursor, bqrs: list[str]) -> None:
    normalized_bqrs = [str(value or '').strip() for value in (bqrs or []) if str(value or '').strip()]
    if not normalized_bqrs:
        return
    unique_bqrs = list(dict.fromkeys(normalized_bqrs))
    placeholders = ','.join(['?'] * len(unique_bqrs))
    for kind in MASTER_LIST_DEFS:
        for table_key in ('table_name', 'archive_table_name'):
            raw_table_name = str(MASTER_LIST_DEFS[kind].get(table_key) or '').strip()
            if not raw_table_name:
                continue
            table_name = _quote_identifier(raw_table_name)
            cur.execute(f'DELETE FROM {table_name} WHERE {_quote_identifier("BQR")} IN ({placeholders})', unique_bqrs)
            cur.execute(f'SELECT COUNT(*) FROM {table_name}')
            total = int((cur.fetchone() or [0])[0] or 0)
            if total == 0:
                cur.execute('DELETE FROM sqlite_sequence WHERE name=?', (raw_table_name,))


def mark_master_reposicao_cancelado_by_bqr(cur: sqlite3.Cursor, bqr: str) -> None:
    target_bqr = str(bqr or '').strip()
    if not target_bqr:
        return

    config = MASTER_LIST_DEFS['reposicao']
    table_names = [str(config.get('table_name') or '').strip(), str(config.get('archive_table_name') or '').strip()]
    for raw_table_name in table_names:
        if not raw_table_name:
            continue
        _ensure_table_with_fields(cur, raw_table_name, config['fields'])
        table_name = _quote_identifier(raw_table_name)
        cur.execute(
            f"""
            UPDATE {table_name}
               SET {_quote_identifier('DMS')}=?,
                   {_quote_identifier('Status DMS')}=?
             WHERE UPPER(TRIM(COALESCE({_quote_identifier('BQR')}, ''))) = UPPER(TRIM(?))
            """,
            ('Cancelado', 'CANCELADO', target_bqr),
        )


def sync_master_list_for_logistica_record(cur: sqlite3.Cursor, record: dict) -> None:
    tipo_id = str(record.get('tipo_id') or '').strip().upper()
    if tipo_id == 'LOG C':
        kind = 'reposicao'
    elif tipo_id == 'LOG I':
        kind = 'melhoria'
    else:
        return

    brand = _resolve_master_brand(record.get('marca') or '')
    if not brand:
        return

    config = MASTER_LIST_DEFS[kind]
    _ensure_master_table_on_cursor(cur, kind)
    normalized = {
        'bqr': _normalize_text(record.get('bqr')),
        'marca': brand,
        'tipo': tipo_id,
        'part_number': _normalize_text(record.get('part_number')),
        'part_name': _normalize_text(record.get('part_name')),
        'qtde': _coerce_int(record.get('qtde')),
    }
    normalized[_status_field_key(kind)] = _default_pending_status(kind)
    if not normalized['bqr']:
        return

    existing_id = _find_existing_master_row_id(cur, kind, normalized)
    table_name = _quote_identifier(config['table_name'])

    core_fields = [field for field in config['fields'] if field['key'] in {'bqr', 'marca', 'tipo', 'part_number', 'part_name', 'qtde'}]
    if existing_id:
        cur.execute(f'SELECT * FROM {table_name} WHERE row_ID=?', (existing_id,))
        existing_row = dict(cur.fetchone() or {})
        assignments = []
        params = []
        for field in core_fields:
            assignments.append(f'{_quote_identifier(field["db"])}=?')
            value = normalized.get(field['key'], '')
            if field['type'] == 'integer' and value is None:
                value = ''
            params.append(value)
        status_field = next((field for field in config['fields'] if field['key'] == _status_field_key(kind)), None)
        if status_field and not _normalize_text(existing_row.get(status_field['db'], '')):
            assignments.append(f'{_quote_identifier(status_field["db"])}=?')
            params.append(_default_pending_status(kind))
        params.append(existing_id)
        cur.execute(f'UPDATE {table_name} SET {", ".join(assignments)} WHERE row_ID=?', params)
        return

    columns = []
    params = []
    placeholders = []
    for field in config['fields']:
        if field['key'] == 'row_id':
            continue
        columns.append(_quote_identifier(field['db']))
        value = normalized.get(field['key'], '')
        if field['type'] == 'integer' and value is None:
            value = ''
        params.append(value)
        placeholders.append('?')
    cur.execute(f'INSERT INTO {table_name} ({", ".join(columns)}) VALUES ({", ".join(placeholders)})', params)


def _import_master_rows(kind: str, brand: str, file_storage, archived: bool = False) -> dict:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    headers, data_rows = _load_import_rows(file_storage)
    header_map = {}
    for field in config['fields']:
        header_map[field['label'].strip().lower()] = field['key']
        header_map[field['db'].strip().lower()] = field['key']
    normalized_brand = _normalize_brand(brand)
    conn = _get_conn()
    inserted = 0
    updated = 0
    skipped = 0
    try:
        cur = conn.cursor()
        table_name = _quote_identifier(_table_name_for_kind(kind, archived))
        for row in data_rows:
            normalized = {'marca': normalized_brand}
            meaningful = False
            for index, value in enumerate(row):
                header = headers[index] if index < len(headers) else ''
                key = header_map.get(header.strip().lower())
                if not key:
                    continue
                field = next((item for item in config['fields'] if item['key'] == key), None)
                if not field:
                    continue
                if field['type'] == 'integer':
                    normalized[key] = _coerce_int(value)
                    if normalized[key] is not None:
                        meaningful = True
                else:
                    normalized[key] = _normalize_text(value)
                    if normalized[key]:
                        meaningful = True
            if not meaningful:
                skipped += 1
                continue
            normalized['marca'] = _normalize_brand(normalized.get('marca') or normalized_brand)

            existing_id = _find_existing_master_row_id(cur, kind, normalized, archived=archived)
            columns = []
            params = []
            for field in config['fields']:
                if field['key'] == 'row_id':
                    continue
                value = normalized.get(field['key'], '')
                if field['key'] == 'marca':
                    value = normalized['marca']
                if field['type'] == 'integer' and value is None:
                    value = ''
                columns.append(_quote_identifier(field['db']))
                params.append(value)
            if existing_id:
                assignments = [f'{column}=?' for column in columns]
                cur.execute(f'UPDATE {table_name} SET {", ".join(assignments)} WHERE row_ID=?', params + [existing_id])
                updated += 1
            else:
                placeholders = ','.join(['?'] * len(columns))
                cur.execute(f'INSERT INTO {table_name} ({", ".join(columns)}) VALUES ({placeholders})', params)
                inserted += 1
        conn.commit()
        return {'ok': True, 'inserted': inserted, 'updated': updated, 'skipped': skipped, 'brand': normalized_brand}
    finally:
        conn.close()


def _export_master_rows(kind: str, brand: str, archived: bool = False):
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    rows = _list_master_rows(kind, brand, archived=archived)
    export_fields = _visible_master_fields(config['fields'], kind)
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = f'{kind}_{"arquivo_" if archived else ""}{_normalize_brand(brand)}'
    worksheet.append([field['label'] for field in export_fields])
    for item in rows:
        worksheet.append([_format_export_field_value(field, item) for field in export_fields])
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    file_name = f'{_table_name_for_kind(kind, archived)}_{_normalize_brand(brand).lower()}.xlsx'
    return send_file(output, as_attachment=True, download_name=file_name, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


def _visible_master_fields(config_fields: list[dict], kind: str) -> list[dict]:
    visible_fields: list[dict] = []
    added_keys: set[str] = set()

    def push_field(field: dict | None) -> None:
        if not field:
            return
        key = str(field.get('key') or '').strip()
        if not key or key == 'row_id' or key in added_keys:
            return
        added_keys.add(key)
        visible_fields.append(field)

    for field in config_fields:
        push_field(field)
        if field.get('key') == 'part_name':
            for extra_field in VISIBLE_SHARED_FIELDS:
                push_field(extra_field)
        if _normalize_kind(kind) == 'reposicao' and field.get('key') == 'dms':
            for extra_field in VISIBLE_REPOSICAO_EXTRA_FIELDS:
                push_field(extra_field)

    return visible_fields


def _format_export_field_value(field: dict, item: dict):
    value = item.get(field.get('key', ''), '')
    if value in (None, ''):
        return ''
    if field.get('type') == 'date':
        return _format_display_date(value)
    return value


def _save_master_row(kind: str, payload: dict) -> dict:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    profile, _perms = get_profile_and_permissions()
    is_admin = bool(profile.get('is_admin'))
    brand = _normalize_brand(payload.get('marca') or '')
    row_id = _coerce_int(payload.get('row_id'))
    if not row_id:
        raise ValueError('Novos registros sao criados automaticamente a partir dos IDs emitidos ou por importacao.')
    allowed_keys = _editable_keys_for_request(config, row_id, is_admin)
    if not allowed_keys:
        raise ValueError('Voce nao tem permissao para editar este registro.')
    values = {'marca': brand}
    meaningful = False

    for field in config['fields']:
        key = field['key']
        if key in {'row_id', 'marca'}:
            continue
        if key not in allowed_keys:
            continue
        raw_value = payload.get(key)
        if field['type'] == 'integer':
            parsed = _coerce_int(raw_value)
            values[key] = parsed if parsed is not None else ''
            if parsed is not None:
                meaningful = True
        else:
            text = str(raw_value or '').strip()
            values[key] = text
            if text:
                meaningful = True

    if config['table_name'] == 'bd_log_lm_reposicao' and row_id:
        meaningful = True

    if not meaningful:
        raise ValueError('Preencha ao menos um campo antes de salvar.')

    table_name = _quote_identifier(config['table_name'])
    conn = _get_conn()
    try:
        cur = conn.cursor()
        if row_id:
            cur.execute(f'SELECT row_ID FROM {table_name} WHERE row_ID=?', (row_id,))
            if cur.fetchone() is None:
                raise ValueError('Registro nao encontrado para atualizacao.')
            cur.execute(f'SELECT * FROM {table_name} WHERE row_ID=?', (row_id,))
            existing_row = dict(cur.fetchone() or {})
            assignments = []
            params = []
            for field in config['fields']:
                key = field['key']
                if key == 'row_id':
                    continue
                if key not in allowed_keys:
                    values[key] = existing_row.get(field['db'], existing_row.get(key, ''))
                assignments.append(f'{_quote_identifier(field["db"])}=?')
                params.append(values[key])
            params.append(row_id)
            cur.execute(f'UPDATE {table_name} SET {", ".join(assignments)} WHERE row_ID=?', params)
            saved_row_id = row_id
        else:
            db_fields = []
            params = []
            placeholders = []
            for field in config['fields']:
                key = field['key']
                if key == 'row_id':
                    continue
                db_fields.append(_quote_identifier(field['db']))
                params.append(values[key])
                placeholders.append('?')
            cur.execute(f'INSERT INTO {table_name} ({", ".join(db_fields)}) VALUES ({", ".join(placeholders)})', params)
            saved_row_id = int(cur.lastrowid or 0)
        conn.commit()
    finally:
        conn.close()

    rows = _list_master_rows(kind, brand)
    item = next((row for row in rows if int(row.get('row_id') or 0) == int(saved_row_id)), None)
    return {'ok': True, 'item': item, 'brand': brand, 'row_id': saved_row_id}


def _delete_master_row(kind: str, row_id: int) -> dict:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    table_name = _quote_identifier(config['table_name'])
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT row_ID FROM {table_name} WHERE row_ID=?', (row_id,))
        if cur.fetchone() is None:
            return {'ok': False, 'error': 'Registro nao encontrado.'}
        cur.execute(f'DELETE FROM {table_name} WHERE row_ID=?', (row_id,))
        cur.execute(f'SELECT COUNT(*) FROM {table_name}')
        total = int((cur.fetchone() or [0])[0] or 0)
        if total == 0:
            cur.execute('DELETE FROM sqlite_sequence WHERE name=?', (config['table_name'],))
        conn.commit()
        return {'ok': True, 'deleted': row_id}
    finally:
        conn.close()


def _render_master_page(kind: str, archived: bool = False):
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    _ensure_master_table(kind)
    profile, _perms = get_profile_and_permissions()
    base_path = config['base_path']
    archive_enabled = kind == 'reposicao'
    is_archive_view = archive_enabled and archived
    scope_path = f'{base_path}/arquivo' if is_archive_view else base_path
    return render_template(
        'logistica/administrativo/lista_mestra.html',
        system_name='logistica',
        section_label='Logistica · Administrativo',
        brand_description='Gestao por marca para Chery e Changan.',
        page_title=f"{config['page_title']} - Arquivo" if is_archive_view else config['page_title'],
        kind=kind,
        brands=ALLOWED_BRANDS,
        fields=config['fields'],
        is_admin=bool(profile.get('is_admin')),
        read_only=is_archive_view,
        switch_view_url=(base_path if is_archive_view else f'{base_path}/arquivo') if archive_enabled else '',
        switch_view_label='Ver Atual' if is_archive_view else 'Ver Arquivo',
        data_url=f'{scope_path}/data',
        save_url='' if is_archive_view else f'{base_path}/save',
        delete_url_template='' if is_archive_view else f'{base_path}/__ROW_ID__/delete',
        export_url=f'{scope_path}/export',
        import_url=f'{scope_path}/import',
        detail_url=f'{base_path}/bqr-detail',
        dms_preview_url=f'{base_path}/dms-preview' if kind == 'reposicao' and not is_archive_view else '',
        script_filename='js/logistica/administrativo/lista_mestra.js',
    )


@bp.route('/logistica/administrativo/lista_reposicao')
@login_required
def log_lista_mestra_reposicao():
    return _render_master_page('reposicao')


@bp.route('/logistica/administrativo/lista_reposicao/arquivo')
@login_required
def log_lista_mestra_reposicao_arquivo():
    return _render_master_page('reposicao', archived=True)


@bp.route('/logistica/administrativo/lista_melhoria')
@login_required
def log_lista_mestra_melhoria():
    return _render_master_page('melhoria')


@bp.get('/logistica/administrativo/lista_reposicao/data')
@login_required
def log_lista_mestra_reposicao_data():
    try:
        _ensure_master_table('reposicao')
        brand = request.args.get('marca') or ALLOWED_BRANDS[0]
        return jsonify({'ok': True, 'items': _list_master_rows('reposicao', brand), 'brand': _normalize_brand(brand)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_reposicao/dms-preview')
@login_required
def log_lista_mestra_reposicao_dms_preview():
    try:
        dms_value = request.args.get('dms') or ''
        return jsonify({'ok': True, **_resolve_reposicao_dynamic_values(dms_value)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_reposicao/export')
@login_required
def log_lista_mestra_reposicao_export():
    _ensure_master_table('reposicao')
    brand = request.args.get('marca') or ALLOWED_BRANDS[0]
    return _export_master_rows('reposicao', brand)


@bp.get('/logistica/administrativo/lista_reposicao/arquivo/data')
@login_required
def log_lista_mestra_reposicao_arquivo_data():
    try:
        _ensure_master_table('reposicao')
        brand = request.args.get('marca') or ALLOWED_BRANDS[0]
        return jsonify({'ok': True, 'items': _list_master_rows('reposicao', brand, archived=True), 'brand': _normalize_brand(brand)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_reposicao/arquivo/export')
@login_required
def log_lista_mestra_reposicao_arquivo_export():
    _ensure_master_table('reposicao')
    brand = request.args.get('marca') or ALLOWED_BRANDS[0]
    return _export_master_rows('reposicao', brand, archived=True)


@bp.post('/logistica/administrativo/lista_reposicao/save')
@login_required
def log_lista_mestra_reposicao_save():
    try:
        _ensure_master_table('reposicao')
        payload = request.get_json(silent=True) or {}
        return jsonify(_save_master_row('reposicao', payload))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/logistica/administrativo/lista_reposicao/import')
@login_required
def log_lista_mestra_reposicao_import():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('reposicao')
        brand = request.form.get('marca') or ALLOWED_BRANDS[0]
        file_storage = request.files.get('file')
        if not file_storage:
            return jsonify({'ok': False, 'error': 'Arquivo nao enviado.'}), 400
        return jsonify(_import_master_rows('reposicao', brand, file_storage))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/logistica/administrativo/lista_reposicao/arquivo/import')
@login_required
def log_lista_mestra_reposicao_arquivo_import():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('reposicao')
        brand = request.form.get('marca') or ALLOWED_BRANDS[0]
        file_storage = request.files.get('file')
        if not file_storage:
            return jsonify({'ok': False, 'error': 'Arquivo nao enviado.'}), 400
        return jsonify(_import_master_rows('reposicao', brand, file_storage, archived=True))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/logistica/administrativo/lista_reposicao/<int:row_id>/delete')
@login_required
def log_lista_mestra_reposicao_delete(row_id: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('reposicao')
        result = _delete_master_row('reposicao', row_id)
        return jsonify(result), (200 if result.get('ok') else 404)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_reposicao/bqr-detail')
@login_required
def log_lista_mestra_reposicao_bqr_detail():
    try:
        item = _find_bqr_detail(request.args.get('bqr') or '')
        if not item:
            return jsonify({'ok': False, 'error': 'BQR nao encontrado.'}), 404
        return jsonify({'ok': True, 'item': item})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_melhoria/data')
@login_required
def log_lista_mestra_melhoria_data():
    try:
        _ensure_master_table('melhoria')
        brand = request.args.get('marca') or ALLOWED_BRANDS[0]
        return jsonify({'ok': True, 'items': _list_master_rows('melhoria', brand), 'brand': _normalize_brand(brand)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_melhoria/export')
@login_required
def log_lista_mestra_melhoria_export():
    _ensure_master_table('melhoria')
    brand = request.args.get('marca') or ALLOWED_BRANDS[0]
    return _export_master_rows('melhoria', brand)


@bp.post('/logistica/administrativo/lista_melhoria/save')
@login_required
def log_lista_mestra_melhoria_save():
    try:
        _ensure_master_table('melhoria')
        payload = request.get_json(silent=True) or {}
        return jsonify(_save_master_row('melhoria', payload))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/logistica/administrativo/lista_melhoria/import')
@login_required
def log_lista_mestra_melhoria_import():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('melhoria')
        brand = request.form.get('marca') or ALLOWED_BRANDS[0]
        file_storage = request.files.get('file')
        if not file_storage:
            return jsonify({'ok': False, 'error': 'Arquivo nao enviado.'}), 400
        return jsonify(_import_master_rows('melhoria', brand, file_storage))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/logistica/administrativo/lista_melhoria/<int:row_id>/delete')
@login_required
def log_lista_mestra_melhoria_delete(row_id: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('melhoria')
        result = _delete_master_row('melhoria', row_id)
        return jsonify(result), (200 if result.get('ok') else 404)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_melhoria/bqr-detail')
@login_required
def log_lista_mestra_melhoria_bqr_detail():
    try:
        item = _find_bqr_detail(request.args.get('bqr') or '')
        if not item:
            return jsonify({'ok': False, 'error': 'BQR nao encontrado.'}), 404
        return jsonify({'ok': True, 'item': item})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500
