"""Regras de negocio de sqe > administrativo > lista_mestra (sem HTTP).

Usado pelas rotas em app/routes/sqe/administrativo/lista_mestra.py; pode ser testado sem Flask."""
from __future__ import annotations

import sqlite3
import threading
import time

from app.services.logistica.administrativo.lista_mestra import _quote_identifier
from app.common.text import coerce_int as _coerce_int
from app.schema import schema_listas as _schema_listas
from app.common.master_list import date_aware_text as _normalize_text
from app.common.paging import chunked as _chunked
from app.common.master_list import format_display_date as _format_display_date
from app.common.sql import table_exists as _table_exists


ALLOWED_BRANDS = ('Chery', 'Changan', 'Hyundai')

VISIBLE_SHARED_FIELDS = [
    {'key': 'lote', 'label': 'Lote', 'type': 'text'},
    {'key': 'data', 'label': 'Data', 'type': 'date'},
]

VISIBLE_IMPROVEMENT_EXTRA_FIELDS = [
    {'key': 'fonte_registro', 'label': 'Origem', 'type': 'text', 'hidden': True},
]

VISIBLE_REPOSICAO_EXTRA_FIELDS = [
    {'key': 'descricao_problema', 'label': 'Descricao do Problema', 'type': 'textarea'},
    {'key': 'modo_falha', 'label': 'Modo Falha', 'type': 'text'},
]

MASTER_LIST_DEFS = {
    'reposicao': {
        'page_title': 'Lista Mestra - Reposicao',
        'endpoint': 'main.sq_lista_mestra_reposicao',
        'base_path': '/sqe/administrativo/lista_reposicao',
        'table_name': 'bd_sqe_lm_reposicao',
        'archive_table_name': 'bd_sqe_lm_reposicao_arquivo',
        'fields': [
            {'key': 'row_id', 'label': 'row_ID', 'db': 'row_ID', 'type': 'integer', 'readonly': True},
            {'key': 'bqr', 'label': 'BQR', 'db': 'BQR', 'type': 'text', 'edit_existing': False},
            {'key': 'marca', 'label': 'Marca', 'db': 'Marca', 'type': 'text', 'readonly': True, 'edit_existing': False},
            {'key': 'tipo', 'label': 'Tipo', 'db': 'Tipo', 'type': 'text', 'edit_existing': False},
            {'key': 'part_number', 'label': 'Part Number', 'db': 'part_number', 'type': 'text', 'edit_existing': False},
            {'key': 'part_name', 'label': 'Part Name', 'db': 'part_name', 'type': 'text', 'edit_existing': False},
            {'key': 'qtde', 'label': 'Qtde', 'db': 'Qtde', 'type': 'integer', 'edit_existing': False},
            {'key': 'dms', 'label': 'DMS', 'db': 'DMS', 'type': 'text', 'edit_existing': True},
            {'key': 'status_dms', 'label': 'Status DMS', 'db': 'status_dms', 'type': 'text', 'edit_existing': False},
            {'key': 'feedback', 'label': 'Feedback', 'db': 'Feedback', 'type': 'textarea', 'edit_existing': False},
        ],
    },
    'melhoria': {
        'page_title': 'Lista Mestra - Melhoria',
        'endpoint': 'main.sq_lista_mestra_melhoria',
        'base_path': '/sqe/administrativo/lista_melhoria',
        'table_name': 'bd_sqe_lm_melhoria',
        'archive_table_name': 'bd_sqe_lm_melhoria_arquivo',
        'fields': [
            {'key': 'row_id', 'label': 'row_ID', 'db': 'row_ID', 'type': 'integer', 'readonly': True},
            {'key': 'bqr', 'label': 'BQR', 'db': 'BQR', 'type': 'text', 'edit_existing': False},
            {'key': 'status_melhoria', 'label': 'Status', 'db': 'status_melhoria', 'type': 'select', 'edit_existing': True, 'options': ['Enviado', 'Validação BP', 'Concluido', 'Improcedente']},
            {'key': 'marca', 'label': 'Marca', 'db': 'Marca', 'type': 'text', 'readonly': True, 'edit_existing': False, 'hidden': True},
            {'key': 'tipo', 'label': 'Tipo', 'db': 'Tipo', 'type': 'text', 'edit_existing': False},
            {'key': 'part_number', 'label': 'Part Number', 'db': 'part_number', 'type': 'text', 'edit_existing': False},
            {'key': 'part_name', 'label': 'Part Name', 'db': 'part_name', 'type': 'text', 'edit_existing': False},
            {'key': 'qtde', 'label': 'Qtde', 'db': 'Qtde', 'type': 'integer', 'edit_existing': False},
            {'key': 'data_email', 'label': 'Data Email', 'db': 'data_email', 'type': 'date', 'edit_existing': True},
            {'key': 'resposta_email', 'label': 'Resposta Email', 'db': 'resposta_email', 'type': 'date', 'edit_existing': True},
            {'key': 'causa_raiz', 'label': 'Causa Raiz', 'db': 'causa_raiz', 'type': 'textarea', 'edit_existing': True},
            {'key': 'acoes_contencao', 'label': 'Acoes Contencao', 'db': 'acoes_contencao', 'type': 'textarea', 'edit_existing': True},
            {'key': 'acoes_definitivas', 'label': 'Acoes Definitivas', 'db': 'acoes_definitivas', 'type': 'textarea', 'edit_existing': True},
            {'key': 'observacoes', 'label': 'Observacoes', 'db': 'Observacoes', 'type': 'textarea', 'edit_existing': True},
            {'key': 'breakpoint', 'label': 'BreakPoint', 'db': 'BreakPoint', 'type': 'textarea', 'edit_existing': True},
        ],
    },
}


def _normalize_ascii(value: str) -> str:
    return str(value or '').strip().encode('ascii', 'ignore').decode('ascii') if isinstance(value, bytes) else str(value or '').strip()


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


def _status_field_key(kind: str) -> str:
    return 'status_dms' if _normalize_kind(kind) == 'reposicao' else 'status_melhoria'


def _default_pending_status(kind: str) -> str:
    return 'PARA ENVIAR'


def _kind_from_tipo_id(tipo_id: str) -> str | None:
    tipo_id_key = _normalize_text(tipo_id).upper()
    if 'REPOS' in tipo_id_key:
        return 'reposicao'
    if 'MELH' in tipo_id_key:
        return 'melhoria'
    return None


_LAST_BACKFILL_AT: dict[str, float] = {}

_BACKFILL_STATE_LOCK = threading.Lock()


def _backfill_due(kind: str, min_interval: float) -> bool:
    if min_interval <= 0:
        return True
    with _BACKFILL_STATE_LOCK:
        last = _LAST_BACKFILL_AT.get(_normalize_kind(kind))
    return last is None or (time.monotonic() - last) >= min_interval


def _ensure_table_with_fields(cur: sqlite3.Cursor, table_name: str, fields: list[dict]) -> None:
    # DDL em app/schema/schema_listas.py
    _schema_listas.ensure_table_with_fields(cur, table_name, fields)


def _table_name_for_kind(kind: str, archived: bool = False) -> str:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    if archived:
        archive_table_name = str(config.get('archive_table_name') or '').strip()
        if not archive_table_name:
            raise ValueError('Tabela de arquivo nao configurada.')
        return archive_table_name
    return config['table_name']


def _find_existing_master_row_id(cur: sqlite3.Cursor, kind: str, normalized: dict, archived: bool = False) -> int | None:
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
            f'SELECT row_ID FROM {table_name} WHERE UPPER(COALESCE({_quote_identifier("BQR")}, "")) = UPPER(?) AND UPPER(COALESCE({_quote_identifier("Marca")}, "")) = UPPER(?) AND UPPER(COALESCE({_quote_identifier("part_number")}, "")) = UPPER(?) LIMIT 1',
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
            _ensure_table_with_fields(cur, raw_table_name, MASTER_LIST_DEFS[kind]['fields'])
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
                   {_quote_identifier('status_dms')}=?
             WHERE UPPER(TRIM(COALESCE({_quote_identifier('BQR')}, ''))) = UPPER(TRIM(?))
            """,
            ('Cancelado', 'CANCELADO', target_bqr),
        )


def _visible_master_fields(config_fields: list[dict], kind: str) -> list[dict]:
    visible_fields: list[dict] = []
    added_keys: set[str] = set()

    def push_field(field: dict | None) -> None:
        if not field:
            return
        if field.get('hidden'):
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
            if _normalize_kind(kind) == 'melhoria':
                for extra_field in VISIBLE_IMPROVEMENT_EXTRA_FIELDS:
                    push_field(extra_field)
        if _normalize_kind(kind) == 'reposicao' and field.get('key') == 'dms':
            for extra_field in VISIBLE_REPOSICAO_EXTRA_FIELDS:
                push_field(extra_field)

    return visible_fields


def _editable_keys_for_request(config: dict, row_id: int | None, is_admin: bool) -> set[str]:
    if not row_id:
        return {field['key'] for field in config['fields'] if field['key'] != 'row_id'} if is_admin else set()
    if config['table_name'] == 'bd_sqe_lm_reposicao':
        return {'dms'}
    editable = set()
    for field in config['fields']:
        if field['key'] == 'row_id':
            continue
        if field.get('edit_existing'):
            editable.add(field['key'])
    return editable


def _backfill_master_rows_on_cursor(cur: sqlite3.Cursor, kind: str, *, sync_master_list_for_sqe_record) -> None:
    normalized_kind = _normalize_kind(kind)
    like_token = '%REPOS%' if normalized_kind == 'reposicao' else '%MELH%'
    cur.execute(
        'SELECT * FROM id_ckd WHERE UPPER(COALESCE(tipo_id, "")) LIKE ? ORDER BY id ASC',
        (like_token,),
    )
    for row in cur.fetchall() or []:
        record = dict(row)
        if _kind_from_tipo_id(record.get('tipo_id')) != normalized_kind:
            continue
        sync_master_list_for_sqe_record(cur, record)


def _master_tables_exist(kind: str, *, _get_conn) -> bool:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    required_tables = ['id_ckd', 'id_ckd_arquivo', str(config.get('table_name') or '').strip()]
    archive_table_name = str(config.get('archive_table_name') or '').strip()
    if archive_table_name:
        required_tables.append(archive_table_name)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        return all(_table_exists(cur, table_name) for table_name in required_tables if table_name)
    finally:
        conn.close()


def _ensure_archive_table_on_cursor(cur: sqlite3.Cursor, kind: str, table_name: str, *, _quote_identifier) -> None:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    _ensure_table_with_fields(cur, table_name, config['fields'])
    if _normalize_kind(kind) == 'melhoria':
        cur.execute(f'PRAGMA table_info({_quote_identifier(table_name)})')
        existing_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall() or []}
        for field in VISIBLE_SHARED_FIELDS:
            column_name = field['label']
            if column_name.lower() not in existing_columns:
                cur.execute(
                    f'ALTER TABLE {_quote_identifier(table_name)} '
                    f'ADD COLUMN {_quote_identifier(column_name)} TEXT'
                )


def _apply_reposicao_dynamic_fields(items: list[dict], *, _lookup_audit_map, _resolve_reposicao_dynamic_values) -> list[dict]:
    audit_map = _lookup_audit_map([item.get('dms') for item in items])
    for item in items:
        dynamic_values = _resolve_reposicao_dynamic_values(item.get('dms'), audit_map)
        item['status_dms'] = dynamic_values['status_dms']
        item['feedback'] = dynamic_values['feedback']
    return items


def _load_master_detail_map(bqrs: list[object], *, _get_conn) -> dict[str, dict[str, str]]:
    keys = sorted({str(_normalize_text(bqr)).upper() for bqr in (bqrs or []) if _normalize_text(bqr)})
    if not keys:
        return {}

    conn = _get_conn()
    try:
        cur = conn.cursor()
        detail_map: dict[str, dict[str, str]] = {}
        for table_name in ('id_ckd', 'id_ckd_arquivo'):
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
                        'descricao_problema': _normalize_text(row['descricao_problema']),
                        'modo_falha': _normalize_text(row['modo_falha']),
                    }
        return detail_map
    finally:
        conn.close()


def _list_master_rows(kind: str, brand: str, archived: bool = False, *, _apply_reposicao_dynamic_fields, _get_conn, _load_master_detail_map, _quote_identifier) -> list[dict]:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    normalized_kind = _normalize_kind(kind)
    normalized_brand = _normalize_brand(brand)
    select_fields = []
    for field in config['fields']:
        db_name = field['db']
        if field['key'] == 'row_id':
            select_fields.append(f'{_quote_identifier(db_name)} AS row_id')
        else:
            select_fields.append(f'{_quote_identifier(db_name)} AS {field["key"]}')

    table_specs = [
        (_table_name_for_kind(kind, archived), bool(archived), 'Legado' if archived else 'Atual'),
    ]
    if normalized_kind == 'melhoria' and not archived:
        table_specs.append((_table_name_for_kind(kind, True), True, 'Legado'))

    conn = _get_conn()
    try:
        cur = conn.cursor()
        items = []
        seen: set[tuple[str, str]] = set()
        for raw_table_name, is_archived, source_label in table_specs:
            table_name = _quote_identifier(raw_table_name)
            table_select_fields = list(select_fields)
            if normalized_kind == 'melhoria' and is_archived:
                table_select_fields.extend(
                    f'{_quote_identifier(field["label"])} AS {field["key"]}'
                    for field in VISIBLE_SHARED_FIELDS
                )
            cur.execute(
                f'SELECT {", ".join(table_select_fields)} FROM {table_name} '
                f'WHERE UPPER(COALESCE({_quote_identifier("Marca")}, "")) = UPPER(?) '
                f'ORDER BY row_ID DESC',
                (normalized_brand,),
            )
            for row in cur.fetchall() or []:
                item = dict(row)
                dedupe_key = (
                    _normalize_text(item.get('bqr')).upper(),
                    _normalize_text(item.get('part_number')).upper(),
                )
                if dedupe_key[0] and dedupe_key in seen:
                    continue
                if dedupe_key[0]:
                    seen.add(dedupe_key)
                item['is_archived'] = is_archived
                item['fonte_registro'] = source_label
                item['_row_key'] = f'{"arquivo" if is_archived else "atual"}:{item.get("row_id")}'
                items.append(item)

        detail_map = _load_master_detail_map([item.get('bqr') for item in items])
        for item in items:
            detail = detail_map.get(_normalize_text(item.get('bqr')).upper(), {})
            item['lote'] = _normalize_text(item.get('lote')) or detail.get('lote', '')
            item['data'] = _format_display_date(item.get('data')) or detail.get('data', '')
        if normalized_kind == 'reposicao':
            for item in items:
                detail = detail_map.get(_normalize_text(item.get('bqr')).upper(), {})
                item['descricao_problema'] = detail.get('descricao_problema', '')
                item['modo_falha'] = detail.get('modo_falha', '')
            items = _apply_reposicao_dynamic_fields(items)
        return items
    finally:
        conn.close()


def _find_bqr_detail(bqr: str, *, _get_conn) -> dict | None:
    target_bqr = str(bqr or '').strip()
    if not target_bqr:
        return None
    conn = _get_conn()
    try:
        cur = conn.cursor()
        for table_name, source in (('id_ckd', 'Atual'), ('id_ckd_arquivo', 'Arquivo')):
            cur.execute(f'SELECT * FROM {table_name} WHERE bqr=? LIMIT 1', (target_bqr,))
            row = cur.fetchone()
            if not row:
                continue
            item = dict(row)
            item['fonte_banco'] = source
            item['source_key'] = 'atual' if table_name == 'id_ckd' else 'arquivo'
            return item
        return None
    finally:
        conn.close()


def _find_master_improvement_detail(bqr: str, *, _get_conn, _quote_identifier) -> tuple[dict, dict] | None:
    target_bqr = _normalize_text(bqr)
    if not target_bqr:
        return None
    config = MASTER_LIST_DEFS['melhoria']
    select_fields = [
        (
            f'{_quote_identifier(field["db"])} AS row_id'
            if field['key'] == 'row_id'
            else f'{_quote_identifier(field["db"])} AS {field["key"]}'
        )
        for field in config['fields']
    ]
    conn = _get_conn()
    try:
        cur = conn.cursor()
        for table_name, is_archived, source_label in (
            ('bd_sqe_lm_melhoria', False, 'Atual'),
            ('bd_sqe_lm_melhoria_arquivo', True, 'Legado'),
        ):
            table_select_fields = list(select_fields)
            if is_archived:
                table_select_fields.extend(
                    f'{_quote_identifier(field["label"])} AS {field["key"]}'
                    for field in VISIBLE_SHARED_FIELDS
                )
            cur.execute(
                f'''
                SELECT {", ".join(table_select_fields)}
                  FROM {_quote_identifier(table_name)}
                 WHERE UPPER(TRIM(COALESCE(BQR, ''))) = UPPER(TRIM(?))
                 ORDER BY row_ID DESC
                 LIMIT 1
                ''',
                (target_bqr,),
            )
            row = cur.fetchone()
            if not row:
                continue
            master_item = dict(row)
            master_item['is_archived'] = is_archived
            master_item['fonte_registro'] = source_label
            master_item['_row_key'] = f'{"arquivo" if is_archived else "atual"}:{master_item.get("row_id")}'
            detail_item = {
                'bqr': master_item.get('bqr') or target_bqr,
                'tipo_id': master_item.get('tipo') or 'MELHORIA',
                'marca': master_item.get('marca') or '',
                'part_number': master_item.get('part_number') or '',
                'part_name': master_item.get('part_name') or '',
                'qtde': master_item.get('qtde') or '',
                'lote': master_item.get('lote') or '',
                'data': _format_display_date(master_item.get('data')),
                'descricao_problema': (
                    master_item.get('observacoes')
                    or master_item.get('causa_raiz')
                    or ''
                ),
                'status_registro': master_item.get('status_melhoria') or '',
                'fonte_banco': source_label,
                'source_key': 'arquivo' if is_archived else 'atual',
            }
            return detail_item, master_item
        return None
    finally:
        conn.close()


def _build_master_detail_response(item: dict, master_item: dict | None = None, include_evidence: bool = True, *, _build_archived_evidence_payload, _build_evidence_payload) -> dict:
    evidence = None
    if include_evidence:
        try:
            if item.get('source_key') == 'atual':
                evidence = _build_evidence_payload('atual', item)
            else:
                evidence = _build_archived_evidence_payload(item)
        except Exception:
            evidence = {'available': False, 'total': 0, 'message': 'Nao foi possivel carregar evidencias.', 'groups': []}

    return {
        'ok': True,
        'item': item,
        'evidence': evidence,
        'master_item': master_item or {},
    }


def sync_master_list_for_sqe_record(cur: sqlite3.Cursor, record: dict, *, _ensure_master_table_on_cursor, _quote_identifier) -> None:
    tipo_id_raw = _normalize_text(record.get('tipo_id'))
    kind = _kind_from_tipo_id(tipo_id_raw)
    if not kind:
        return

    brand = _resolve_master_brand(record.get('marca') or '')
    if not brand:
        return

    config = MASTER_LIST_DEFS[kind]
    _ensure_master_table_on_cursor(cur, kind)
    normalized = {
        'bqr': _normalize_text(record.get('bqr')),
        'marca': brand,
        'tipo': tipo_id_raw or ('REPOSIÇÃO' if kind == 'reposicao' else 'MELHORIA'),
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


def _import_master_rows(kind: str, brand: str, file_storage, archived: bool = False, *, _ensure_archive_table_on_cursor, _get_conn, _load_import_rows, _quote_identifier) -> dict:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    normalized_kind = _normalize_kind(kind)
    import_fields = list(config['fields'])
    if normalized_kind == 'melhoria' and archived:
        import_fields.extend({
            'key': field['key'],
            'label': field['label'],
            'db': field['label'],
            'type': field['type'],
        } for field in VISIBLE_SHARED_FIELDS)
    headers, data_rows = _load_import_rows(file_storage)
    header_map = {}
    for field in import_fields:
        header_map[field['label'].strip().lower()] = field['key']
        for nome in (field['db'], field['db'].replace('_', ' ')): header_map[nome.strip().lower()] = field['key']
    normalized_brand = _normalize_brand(brand)
    conn = _get_conn()
    inserted = 0
    updated = 0
    skipped = 0
    try:
        cur = conn.cursor()
        table_name = _quote_identifier(_table_name_for_kind(kind, archived))
        if archived:
            _ensure_archive_table_on_cursor(cur, kind, _table_name_for_kind(kind, archived))
        else:
            _ensure_table_with_fields(cur, _table_name_for_kind(kind, archived), config['fields'])
        for row in data_rows:
            normalized = {'marca': normalized_brand}
            meaningful = False
            for index, value in enumerate(row):
                header = headers[index] if index < len(headers) else ''
                key = header_map.get(header.strip().lower())
                if not key:
                    continue
                field = next((item for item in import_fields if item['key'] == key), None)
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
            for field in import_fields:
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


def _delete_master_row(kind: str, row_id: int, *, _get_conn, _quote_identifier) -> dict:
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
