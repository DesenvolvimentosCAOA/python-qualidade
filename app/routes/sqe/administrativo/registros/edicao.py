"""SQE > Administrativo > Registros: edicao.

Parte do pacote app.routes.sqe.administrativo.registros (dividido do antigo registros.py; URLs e nomes de endpoint inalterados).
"""
import sys
import sqlite3
from app.common.dates import normalize_display_date as _normalize_display_date
from app.common.sql import table_exists as _table_exists
from .base import EDITABLE_BQR_FIELDS, EDITABLE_BQR_INTEGER_FIELDS, GALPAO_EDIT_TABLES, SUBPARTES_EDIT_FIELD_MAP
from .normalizacao import _coerce_int
from app.services.sqe.administrativo.registros import edicao as _servico
from app.services.sqe.administrativo.registros.edicao import (
    _source_bqr_for_record,
)
from app.common.sql import quote_identifier as _quote_identifier

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


def _table_columns(cur: sqlite3.Cursor, table_name: str) -> set[str]:
    if not _table_exists(cur, table_name):
        return set()
    cur.execute(f'PRAGMA table_info({_quote_identifier(table_name)})')
    return {str(row[1]) for row in cur.fetchall() or []}


def _normalize_edit_payload(payload: dict) -> dict:
    return _servico._normalize_edit_payload(
        payload,
        EDITABLE_BQR_FIELDS=EDITABLE_BQR_FIELDS,
        EDITABLE_BQR_INTEGER_FIELDS=EDITABLE_BQR_INTEGER_FIELDS,
        _coerce_int=_coerce_int)


def _update_by_bqr(cur: sqlite3.Cursor, table_name: str, bqr_column: str, column_map: dict[str, str], updates: dict, where_column_expr: str | None = None) -> int:
    return _servico._update_by_bqr(
        cur,
        table_name,
        bqr_column,
        column_map,
        updates,
        where_column_expr,
        _quote_identifier=_quote_identifier,
        _table_columns=_table_columns)


def _refresh_ckd_titles(cur: sqlite3.Cursor, table_name: str, bqr: str) -> None:
    return _servico._refresh_ckd_titles(
        cur,
        table_name,
        bqr,
        _quote_identifier=_quote_identifier,
        _table_columns=_table_columns)


def _update_master_lists_for_bqr(cur: sqlite3.Cursor, bqr: str, updates: dict) -> int:
    master_updates = {
        'marca': 'Marca',
        'part_number': 'part_number',
        'part_name': 'part_name',
        'qtde': 'Qtde',
    }
    changed = 0
    try:
        from app.routes.sqe.administrativo.lista_mestra import MASTER_LIST_DEFS, _ensure_table_with_fields
    except Exception:
        return 0

    payload = {**updates, '_bqr': bqr}
    for config in MASTER_LIST_DEFS.values():
        for table_key in ('table_name', 'archive_table_name'):
            table_name = str(config.get(table_key) or '').strip()
            if not table_name:
                continue
            try:
                _ensure_table_with_fields(cur, table_name, config['fields'])
                changed += _update_by_bqr(cur, table_name, 'BQR', master_updates, payload)
            except Exception:
                continue
    return changed


def _update_galpao_for_bqr(cur: sqlite3.Cursor, bqr: str, updates: dict) -> int:
    return _servico._update_galpao_for_bqr(
        cur,
        bqr,
        updates,
        GALPAO_EDIT_TABLES=GALPAO_EDIT_TABLES,
        _update_by_bqr=_update_by_bqr)


def _update_bqr_information(cur: sqlite3.Cursor, bqr: str, updates: dict) -> dict:
    target_bqr = str(bqr or '').strip()
    if not target_bqr:
        raise ValueError('BQR invalido para edicao.')
    if not updates:
        raise ValueError('Nenhuma informacao editavel enviada.')

    payload = {**updates, '_bqr': target_bqr}
    totals = {
        'id_ckd': 0,
        'id_ckd_arquivo': 0,
        'id_subpartes': 0,
        'id_subpartes_arquivo': 0,
        'listas_mestras': 0,
        'galpao': 0,
    }
    ckd_map = {key: key for key in EDITABLE_BQR_FIELDS}
    for table_name in ('id_ckd', 'id_ckd_arquivo'):
        totals[table_name] += _update_by_bqr(cur, table_name, 'bqr', ckd_map, payload)
        if any(key in updates for key in ('part_number', 'part_name')):
            _refresh_ckd_titles(cur, table_name, target_bqr)

    for table_name in ('id_subpartes', 'id_subpartes_arquivo'):
        totals[table_name] += _update_by_bqr(cur, table_name, 'BQR', SUBPARTES_EDIT_FIELD_MAP, payload)

    totals['listas_mestras'] = _update_master_lists_for_bqr(cur, target_bqr, updates)
    totals['galpao'] = _pkg._update_galpao_for_bqr(cur, target_bqr, updates)
    totals['total'] = sum(int(value or 0) for value in totals.values())
    return totals
