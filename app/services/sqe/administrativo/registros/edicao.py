"""Regras de negocio de sqe > administrativo > registros > edicao (sem HTTP).

Usado pelas rotas em app/routes/sqe/administrativo/registros/edicao.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.common.dates import normalize_display_date as _normalize_display_date
from app.common.sql import table_exists as _table_exists
import sqlite3


def _normalize_edit_payload(payload: dict, *, EDITABLE_BQR_FIELDS, EDITABLE_BQR_INTEGER_FIELDS, _coerce_int) -> dict:
    data = payload.get('fields') if isinstance(payload.get('fields'), dict) else payload
    normalized = {}
    for key in EDITABLE_BQR_FIELDS:
        if key not in data:
            continue
        if key in EDITABLE_BQR_INTEGER_FIELDS:
            normalized[key] = _coerce_int(data.get(key), 0)
        elif key == 'data':
            normalized[key] = _normalize_display_date(data.get(key))
        else:
            normalized[key] = str(data.get(key) or '').strip()
    return normalized


def _source_bqr_for_record(cur: sqlite3.Cursor, source: str, rid: int, archived: bool = False) -> str:
    source = str(source or '').strip().lower()
    if source in {'id_ckd', 'id_ckd_arquivo'}:
        table_name = 'id_ckd_arquivo' if archived else 'id_ckd'
        if source != table_name:
            raise ValueError('Origem invalida para esta aba.')
        cur.execute(f'SELECT COALESCE(bqr, "") AS bqr FROM {table_name} WHERE id=?', (rid,))
    elif source in {'id_subpartes', 'id_subpartes_arquivo'}:
        table_name = 'id_subpartes_arquivo' if archived else 'id_subpartes'
        if source != table_name:
            raise ValueError('Origem invalida para esta aba.')
        if not _table_exists(cur, table_name):
            raise ValueError('Tabela de Sub-Partes nao disponivel.')
        cur.execute(f'SELECT COALESCE("BQR", "") AS bqr FROM {table_name} WHERE id=?', (rid,))
    else:
        raise ValueError('Origem invalida para edicao.')
    row = cur.fetchone()
    if not row:
        raise LookupError('BQR nao encontrado.')
    return str(row['bqr'] if isinstance(row, sqlite3.Row) else row[0] or '').strip()


def _update_by_bqr(cur: sqlite3.Cursor, table_name: str, bqr_column: str, column_map: dict[str, str], updates: dict, where_column_expr: str | None = None, *, _quote_identifier, _table_columns) -> int:
    columns = _table_columns(cur, table_name)
    if not columns:
        return 0

    assignments = []
    params = []
    for key, column_name in column_map.items():
        if key not in updates or column_name not in columns:
            continue
        assignments.append(f'{_quote_identifier(column_name)}=?')
        params.append(updates[key])
    if not assignments:
        return 0

    where_expr = where_column_expr or _quote_identifier(bqr_column)
    params.append(updates['_bqr'])
    cur.execute(
        f'''
        UPDATE {_quote_identifier(table_name)}
           SET {", ".join(assignments)}
         WHERE UPPER(TRIM(COALESCE({where_expr}, ''))) = UPPER(TRIM(?))
        ''',
        params,
    )
    return int(cur.rowcount or 0)


def _refresh_ckd_titles(cur: sqlite3.Cursor, table_name: str, bqr: str, *, _quote_identifier, _table_columns) -> None:
    columns = _table_columns(cur, table_name)
    if not {'titulo_concatenado', 'bqr', 'part_number', 'part_name'}.issubset(columns):
        return
    cur.execute(
        f'''
        UPDATE {_quote_identifier(table_name)}
           SET titulo_concatenado = TRIM(COALESCE(bqr, '') || ' ' || COALESCE(part_number, '') || ' ' || COALESCE(part_name, ''))
         WHERE UPPER(TRIM(COALESCE(bqr, ''))) = UPPER(TRIM(?))
        ''',
        (bqr,),
    )


def _update_galpao_for_bqr(cur: sqlite3.Cursor, bqr: str, updates: dict, *, GALPAO_EDIT_TABLES, _update_by_bqr) -> int:
    changed = 0
    payload = {**updates, '_bqr': bqr}
    for table_name, column_map in GALPAO_EDIT_TABLES.items():
        bqr_column = 'bqrmov' if table_name == 'bd_galpao_idmov' else 'bqr'
        changed += _update_by_bqr(cur, table_name, bqr_column, column_map, payload)
    return changed
