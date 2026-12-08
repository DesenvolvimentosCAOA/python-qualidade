"""Banco de Dados > Impacto Manufatura: schema.

Parte do pacote app.routes.banco_dados.impacto_manufatura (dividido do antigo impacto_manufatura.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
import hashlib
import os
import re
import sqlite3
import unicodedata
from app.db_sqlite import get_schema_lock
from app.common.sql import coluna_db
from app.turnos import turno_from_datetime_text
from typing import Any
from .base import MASTER_COLUMNS, MASTER_EDITABLE_COLUMNS, MASTER_MAP_TABLE, MASTER_SYNC_COLUMNS, MASTER_TABLE, PARADAS_COLUMNS, PARADAS_IDENTITY_COLUMNS, PARADAS_TABLE, PARADAS_VALIDATION_COLUMNS, SOURCE_DEDUPE_COLUMN, SOURCE_DEFS, _cell_value, _format_impacto_datetime, _impacto_version_from_model, _normalize_header, _normalize_impacto_date_value, _quote
from .consultas import _parse_duration_seconds
from app.schema import schema_banco_dados as _schema_banco_dados
from app.services.banco_dados.impacto_manufatura.schema import (
    _column_by_normalized,
    _master_ckd_value,
    _row_value,
    _row_value_first,
    _source_identity_columns,
    _source_row_identity,
)
from app.services.banco_dados.impacto_manufatura import schema as _servico

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


_IMPACTO_INIT_LOCK = get_schema_lock('banco_dados')


_IMPACTO_TABLES_READY = False


def _create_source_table(cur: sqlite3.Cursor, table_name: str, columns: list[str]) -> None:
    _servico._create_source_table(
        cur,
        table_name,
        columns,
        SOURCE_DEDUPE_COLUMN=SOURCE_DEDUPE_COLUMN,
        _quote=_quote)


def _ensure_source_table(cur: sqlite3.Cursor, source: dict) -> bool:
    table_name = source['table']
    desired_columns = source['columns']
    physical_columns = [*desired_columns, SOURCE_DEDUPE_COLUMN]
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    if cur.fetchone() is None:
        _create_source_table(cur, table_name, desired_columns)
        return False

    cur.execute(f'PRAGMA table_info({_quote(table_name)})')
    existing_columns = [row[1] for row in cur.fetchall()]
    if existing_columns == [coluna_db(column) for column in physical_columns]:
        return False

    temporary_table = f'{table_name}__schema_new'
    cur.execute(f'DROP TABLE IF EXISTS {_quote(temporary_table)}')
    _create_source_table(cur, temporary_table, desired_columns)
    legacy_aliases = source.get('legacy_aliases') or {}
    existing_by_normalized = {_normalize_header(column): column for column in existing_columns}
    had_existing_id = 'id' in existing_by_normalized
    if legacy_aliases:
        select_expressions = []
        for column in desired_columns:
            existing_column = existing_by_normalized.get(_normalize_header(column))
            if not existing_column:
                for alias in legacy_aliases.get(column, []):
                    existing_column = existing_by_normalized.get(_normalize_header(alias))
                    if existing_column:
                        break
            if existing_column:
                select_expressions.append(_quote(existing_column))
            elif column == 'ID':
                select_expressions.append("'LEGACY-' || CAST(rowid AS TEXT)")
            else:
                select_expressions.append("''")
        insert_columns = [*desired_columns, SOURCE_DEDUPE_COLUMN]
        cur.execute(
            f'INSERT INTO {_quote(temporary_table)} '
            f'(rowid, {", ".join(_quote(column) for column in insert_columns)}) '
            f"SELECT rowid, {', '.join(select_expressions)}, '' FROM {_quote(table_name)}"
        )
    else:
        shared_columns = [column for column in physical_columns if coluna_db(column) in existing_columns]
        if shared_columns:
            quoted = ', '.join(_quote(column) for column in shared_columns)
            cur.execute(
                f'INSERT INTO {_quote(temporary_table)} (rowid, {quoted}) '
                f'SELECT rowid, {quoted} FROM {_quote(table_name)}'
            )
    cur.execute(f'DROP TABLE {_quote(table_name)}')
    cur.execute(f'ALTER TABLE {_quote(temporary_table)} RENAME TO {_quote(table_name)}')
    if legacy_aliases and not had_existing_id:
        cur.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
            (MASTER_MAP_TABLE,),
        )
        if cur.fetchone() is not None:
            cur.execute(
                f'UPDATE {_quote(MASTER_MAP_TABLE)} '
                f'SET "source_id" = ? || SUBSTR("source_id", 5) '
                f'WHERE "Origem"=? AND "source_id" LIKE ?',
                ('LEGACY-', source['label'], 'ROW:%'),
            )
    return True


def _ensure_master_table(cur: sqlite3.Cursor) -> None:
    return _servico._ensure_master_table(
        cur,
        MASTER_COLUMNS=MASTER_COLUMNS,
        MASTER_TABLE=MASTER_TABLE,
        _quote=_quote)


def _ensure_paradas_table(cur: sqlite3.Cursor) -> None:
    _servico._ensure_paradas_table(
        cur,
        PARADAS_COLUMNS=PARADAS_COLUMNS,
        PARADAS_TABLE=PARADAS_TABLE,
        SOURCE_DEDUPE_COLUMN=SOURCE_DEDUPE_COLUMN,
        _quote=_quote)


def _backfill_master_problem(cur: sqlite3.Cursor) -> None:
    _servico._backfill_master_problem(
        cur,
        MASTER_MAP_TABLE=MASTER_MAP_TABLE,
        MASTER_TABLE=MASTER_TABLE,
        SOURCE_DEFS=SOURCE_DEFS,
        _quote=_quote)


def _backfill_master_turno(cur: sqlite3.Cursor) -> None:
    _servico._backfill_master_turno(cur, MASTER_TABLE=MASTER_TABLE, _quote=_quote)


def _backfill_master_version(cur: sqlite3.Cursor) -> None:
    _servico._backfill_master_version(
        cur,
        MASTER_TABLE=MASTER_TABLE,
        _impacto_version_from_model=_impacto_version_from_model,
        _quote=_quote)


def _resync_master_from_sources(cur: sqlite3.Cursor, labels: set[str] | None = None) -> None:
    _servico._resync_master_from_sources(
        cur,
        labels,
        SOURCE_DEFS=SOURCE_DEFS,
        _cell_value=_cell_value,
        _quote=_quote,
        _sync_master_row=_sync_master_row)


def _ensure_impacto_tables() -> None:
    os.makedirs(os.path.dirname(_pkg.DB_PATH), exist_ok=True)
    conn = _pkg._connect()
    try:
        cur = conn.cursor()
        changed_source_labels: set[str] = set()
        for source in SOURCE_DEFS.values():
            if _ensure_source_table(cur, source):
                changed_source_labels.add(str(source.get('label') or ''))

        _ensure_master_table(cur)
        _ensure_paradas_table(cur)
        _schema_banco_dados.create_impacto_master_map(cur, _quote(MASTER_MAP_TABLE))
        for source in SOURCE_DEFS.values():
            _ensure_source_dedupe(cur, source)
        _ensure_paradas_dedupe(cur)
        if changed_source_labels:
            _resync_master_from_sources(cur, changed_source_labels)
        _backfill_master_turno(cur)
        _backfill_master_version(cur)
        _backfill_master_problem(cur)
        cur.execute(
            f'SELECT 1 FROM {_quote(MASTER_MAP_TABLE)} WHERE "Origem"=? LIMIT 1',
            ('Paint',),
        )
        paint_is_mapped = cur.fetchone() is not None
        if not paint_is_mapped:
            cur.execute(
                f'''
                SELECT 1
                  FROM {_quote(SOURCE_DEFS["paint"]["table"])}
                 WHERE UPPER(TRIM(COALESCE({_quote("Resp")}, ""))) = 'CKD'
                 LIMIT 1
                '''
            )
            if cur.fetchone() is not None:
                try:
                    _resync_master_from_sources(cur, {'Paint'})
                except sqlite3.OperationalError as exc:
                    if 'locked' not in str(exc).lower():
                        raise
        cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_impacto_master_origem" ON {_quote(MASTER_TABLE)} ("Origem")')
        cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_impacto_master_barcode" ON {_quote(MASTER_TABLE)} ("Barcode")')
        cur.execute(f'CREATE INDEX IF NOT EXISTS "idx_impacto_master_bqr" ON {_quote(MASTER_TABLE)} ("BQR")')
        cur.execute(
            f'SELECT rowid FROM {_quote(MASTER_TABLE)} '
            f'WHERE UPPER(TRIM(COALESCE("estacao", ""))) <> ?',
            ('CKD',),
        )
        stale_master_ids = [int(row[0]) for row in cur.fetchall()]
        if stale_master_ids:
            for start in range(0, len(stale_master_ids), 500):
                batch = stale_master_ids[start:start + 500]
                placeholders = ', '.join('?' for _ in batch)
                cur.execute(f'DELETE FROM {_quote(MASTER_MAP_TABLE)} WHERE "master_rowid" IN ({placeholders})', batch)
                cur.execute(f'DELETE FROM {_quote(MASTER_TABLE)} WHERE rowid IN ({placeholders})', batch)
        _reconcile_fai_paint_master(cur)
        _backfill_unmapped_paint_master(cur)
        conn.commit()
    finally:
        conn.close()


def ensure_impacto_tables() -> None:
    global _IMPACTO_TABLES_READY
    if _IMPACTO_TABLES_READY:
        return
    with _IMPACTO_INIT_LOCK:
        if _IMPACTO_TABLES_READY:
            return
        _ensure_impacto_tables()
        _IMPACTO_TABLES_READY = True


def _normalize_source_identity_value(column: str, value: Any) -> str:
    return _servico._normalize_source_identity_value(
        column,
        value,
        _cell_value=_cell_value,
        _format_impacto_datetime=_format_impacto_datetime,
        _normalize_header=_normalize_header)


def _source_identity_values(source: dict, row: dict[str, str]) -> tuple[str, ...]:
    return tuple(
        _normalize_source_identity_value(column, row.get(column))
        for column in _source_identity_columns(source)
    )


def _source_dedupe_key(source: dict, row: dict[str, str]) -> str:
    identity = '\x1f'.join(_source_identity_values(source, row))
    return hashlib.sha256(identity.encode('utf-8')).hexdigest()


def _normalize_paradas_identity_value(column: str, value: Any) -> str:
    return _servico._normalize_paradas_identity_value(
        column,
        value,
        _cell_value=_cell_value,
        _format_impacto_datetime=_format_impacto_datetime,
        _normalize_header=_normalize_header,
        _parse_duration_seconds=_parse_duration_seconds)


def _paradas_dedupe_key(row: dict[str, str]) -> str:
    return _servico._paradas_dedupe_key(
        row,
        PARADAS_IDENTITY_COLUMNS=PARADAS_IDENTITY_COLUMNS,
        _normalize_paradas_identity_value=_normalize_paradas_identity_value)


def _merge_paradas_validation(
    cur: sqlite3.Cursor,
    survivor_row_id: int,
    survivor: dict[str, str],
    duplicate: dict[str, str],
) -> None:
    _servico._merge_paradas_validation(
        cur,
        survivor_row_id,
        survivor,
        duplicate,
        PARADAS_TABLE=PARADAS_TABLE,
        PARADAS_VALIDATION_COLUMNS=PARADAS_VALIDATION_COLUMNS,
        _cell_value=_cell_value,
        _quote=_quote)


def _ensure_paradas_dedupe(cur: sqlite3.Cursor) -> int:
    index_name = 'idx_impacto_paradas_linha_dedupe'
    cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type='index' AND name=?",
        (index_name,),
    )
    index_exists = cur.fetchone() is not None
    cur.execute(
        f'SELECT COUNT(1) FROM {_quote(PARADAS_TABLE)} '
        f'WHERE COALESCE(TRIM({_quote(SOURCE_DEDUPE_COLUMN)}), "")=""'
    )
    missing_keys = int(cur.fetchone()[0] or 0)
    if index_exists and missing_keys == 0:
        return 0
    if index_exists:
        cur.execute(f'DROP INDEX IF EXISTS {_quote(index_name)}')

    selected_columns = ', '.join(_quote(column) for column in PARADAS_COLUMNS)
    cur.execute(
        f'SELECT rowid, {selected_columns}, {_quote(SOURCE_DEDUPE_COLUMN)} '
        f'FROM {_quote(PARADAS_TABLE)} ORDER BY rowid'
    )
    seen: dict[str, tuple[int, dict[str, str]]] = {}
    removed = 0
    for sqlite_row in cur.fetchall():
        row_id = int(sqlite_row['rowid'])
        payload = {column: _cell_value(sqlite_row[column]) for column in PARADAS_COLUMNS}
        dedupe_key = _paradas_dedupe_key(payload)
        survivor = seen.get(dedupe_key)
        if survivor is not None:
            _merge_paradas_validation(cur, survivor[0], survivor[1], payload)
            cur.execute(f'DELETE FROM {_quote(PARADAS_TABLE)} WHERE rowid=?', (row_id,))
            removed += 1
            continue
        seen[dedupe_key] = (row_id, payload)
        if _cell_value(sqlite_row[SOURCE_DEDUPE_COLUMN]) != dedupe_key:
            cur.execute(
                f'UPDATE {_quote(PARADAS_TABLE)} '
                f'SET {_quote(SOURCE_DEDUPE_COLUMN)}=? WHERE rowid=?',
                (dedupe_key, row_id),
            )

    cur.execute(
        f'CREATE UNIQUE INDEX {_quote(index_name)} '
        f'ON {_quote(PARADAS_TABLE)} ({_quote(SOURCE_DEDUPE_COLUMN)})'
    )
    return removed


def _source_row_identity_from_values(source: dict, row_id: int, row: dict[str, str]) -> str:
    if 'ID' in source['columns']:
        return _cell_value(row.get('ID'))
    return f'ROW:{int(row_id)}'


def _merge_duplicate_master_mapping(
    cur: sqlite3.Cursor,
    source: dict,
    survivor_source_id: str,
    duplicate_source_id: str,
) -> None:
    if not duplicate_source_id or duplicate_source_id == survivor_source_id:
        return

    label = source['label']
    cur.execute(
        f'SELECT "master_rowid" AS master_row_id FROM {_quote(MASTER_MAP_TABLE)} '
        f'WHERE "Origem"=? AND "source_id"=?',
        (label, survivor_source_id),
    )
    survivor_mapping = cur.fetchone()
    cur.execute(
        f'SELECT "master_rowid" AS master_row_id FROM {_quote(MASTER_MAP_TABLE)} '
        f'WHERE "Origem"=? AND "source_id"=?',
        (label, duplicate_source_id),
    )
    duplicate_mapping = cur.fetchone()
    if duplicate_mapping is None:
        return

    duplicate_master_id = int(duplicate_mapping['master_row_id'] or 0)
    if survivor_mapping is None:
        cur.execute(
            f'UPDATE {_quote(MASTER_MAP_TABLE)} SET "source_id"=? '
            f'WHERE "Origem"=? AND "source_id"=?',
            (survivor_source_id, label, duplicate_source_id),
        )
        return

    survivor_master_id = int(survivor_mapping['master_row_id'] or 0)
    if survivor_master_id and duplicate_master_id and survivor_master_id != duplicate_master_id:
        selected = ', '.join(_quote(column) for column in MASTER_EDITABLE_COLUMNS)
        cur.execute(
            f'SELECT {selected} FROM {_quote(MASTER_TABLE)} WHERE rowid=?',
            (survivor_master_id,),
        )
        survivor_master = cur.fetchone()
        cur.execute(
            f'SELECT {selected} FROM {_quote(MASTER_TABLE)} WHERE rowid=?',
            (duplicate_master_id,),
        )
        duplicate_master = cur.fetchone()
        if survivor_master is not None and duplicate_master is not None:
            merged_values = {
                column: _cell_value(survivor_master[column]) or _cell_value(duplicate_master[column])
                for column in MASTER_EDITABLE_COLUMNS
            }
            cur.execute(
                f'UPDATE {_quote(MASTER_TABLE)} SET '
                f'{", ".join(f"{_quote(column)}=?" for column in MASTER_EDITABLE_COLUMNS)} '
                f'WHERE rowid=?',
                [merged_values[column] for column in MASTER_EDITABLE_COLUMNS] + [survivor_master_id],
            )

    cur.execute(
        f'DELETE FROM {_quote(MASTER_MAP_TABLE)} WHERE "Origem"=? AND "source_id"=?',
        (label, duplicate_source_id),
    )
    if duplicate_master_id and duplicate_master_id != survivor_master_id:
        cur.execute(f'DELETE FROM {_quote(MASTER_TABLE)} WHERE rowid=?', (duplicate_master_id,))


def _ensure_source_dedupe(cur: sqlite3.Cursor, source: dict) -> int:
    table_name = source['table']
    index_name = f'idx_{_normalize_header(table_name)}_dedupe'
    cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type='index' AND name=?",
        (index_name,),
    )
    index_exists = cur.fetchone() is not None
    cur.execute(
        f'SELECT COUNT(1) FROM {_quote(table_name)} '
        f'WHERE COALESCE(TRIM({_quote(SOURCE_DEDUPE_COLUMN)}), "")=""'
    )
    missing_keys = int(cur.fetchone()[0] or 0)
    if index_exists and missing_keys == 0:
        return 0

    if index_exists:
        cur.execute(f'DROP INDEX IF EXISTS {_quote(index_name)}')

    selected_columns = ', '.join(_quote(column) for column in source['columns'])
    seen: dict[str, tuple[int, str]] = {}
    removed = 0
    last_row_id = 0
    while True:
        cur.execute(
            f'SELECT rowid, {selected_columns}, {_quote(SOURCE_DEDUPE_COLUMN)} '
            f'FROM {_quote(table_name)} WHERE rowid>? ORDER BY rowid LIMIT 5000',
            (last_row_id,),
        )
        rows = cur.fetchall()
        if not rows:
            break
        last_row_id = int(rows[-1]['rowid'])
        for sqlite_row in rows:
            row_id = int(sqlite_row['rowid'])
            payload = {column: _cell_value(sqlite_row[column]) for column in source['columns']}
            dedupe_key = _source_dedupe_key(source, payload)
            source_id = _source_row_identity_from_values(source, row_id, payload)
            survivor = seen.get(dedupe_key)
            if survivor is not None:
                _merge_duplicate_master_mapping(cur, source, survivor[1], source_id)
                cur.execute(f'DELETE FROM {_quote(table_name)} WHERE rowid=?', (row_id,))
                removed += 1
                continue
            seen[dedupe_key] = (row_id, source_id)
            if _cell_value(sqlite_row[SOURCE_DEDUPE_COLUMN]) != dedupe_key:
                cur.execute(
                    f'UPDATE {_quote(table_name)} SET {_quote(SOURCE_DEDUPE_COLUMN)}=? WHERE rowid=?',
                    (dedupe_key, row_id),
                )

    cur.execute(
        f'CREATE UNIQUE INDEX {_quote(index_name)} ON {_quote(table_name)} '
        f'(COALESCE({_quote(SOURCE_DEDUPE_COLUMN)}, ""))'
    )
    return removed


def _master_payload(source: dict, row: dict[str, str]) -> dict[str, str]:
    return _servico._master_payload(
        source,
        row,
        MASTER_SYNC_COLUMNS=MASTER_SYNC_COLUMNS,
        _impacto_version_from_model=_impacto_version_from_model,
        _normalize_impacto_date_value=_normalize_impacto_date_value)


def _master_fai_paint_key(row: dict | sqlite3.Row) -> tuple[str, ...] | None:
    return _servico._master_fai_paint_key(
        row,
        MASTER_SYNC_COLUMNS=MASTER_SYNC_COLUMNS,
        _cell_value=_cell_value,
        _normalize_source_identity_value=_normalize_source_identity_value)


def _merge_fai_paint_master(cur: sqlite3.Cursor, fai_row: sqlite3.Row, paint_row: sqlite3.Row) -> bool:
    merged = {}
    for column in MASTER_EDITABLE_COLUMNS:
        fai_value = _cell_value(fai_row[column])
        paint_value = _cell_value(paint_row[column])
        if fai_value and paint_value and _normalize_source_identity_value(column, fai_value) != _normalize_source_identity_value(column, paint_value):
            return False
        merged[column] = fai_value or paint_value
    cur.execute(
        f'UPDATE {_quote(MASTER_TABLE)} SET '
        f'{", ".join(f"{_quote(column)}=?" for column in MASTER_EDITABLE_COLUMNS)} WHERE rowid=?',
        [merged[column] for column in MASTER_EDITABLE_COLUMNS] + [int(fai_row['rowid'])],
    )
    cur.execute(f'DELETE FROM {_quote(MASTER_MAP_TABLE)} WHERE "master_rowid"=?', (int(paint_row['rowid']),))
    cur.execute(f'DELETE FROM {_quote(MASTER_TABLE)} WHERE rowid=?', (int(paint_row['rowid']),))
    return True


def _reconcile_fai_paint_master(cur: sqlite3.Cursor) -> int:
    return _servico._reconcile_fai_paint_master(
        cur,
        MASTER_TABLE=MASTER_TABLE,
        _master_fai_paint_key=_master_fai_paint_key,
        _merge_fai_paint_master=_merge_fai_paint_master,
        _quote=_quote)


def _matching_fai_master(cur: sqlite3.Cursor, payload: dict[str, str]) -> sqlite3.Row | None:
    return _servico._matching_fai_master(
        cur,
        payload,
        MASTER_TABLE=MASTER_TABLE,
        _master_fai_paint_key=_master_fai_paint_key,
        _quote=_quote)


def _backfill_unmapped_paint_master(cur: sqlite3.Cursor) -> None:
    source = SOURCE_DEFS['paint']
    columns = ', '.join(f'p.{_quote(column)}' for column in source['columns'])
    cur.execute(
        f'SELECT p.rowid, {columns} FROM {_quote(source["table"])} p '
        f'WHERE UPPER(TRIM(COALESCE(p.{_quote("Resp")}, "")))="CKD" '
        f'AND NOT EXISTS (SELECT 1 FROM {_quote(MASTER_MAP_TABLE)} m '
        f'WHERE m."Origem"=? AND m."source_id"="ROW:" || p.rowid)',
        ('Paint',),
    )
    for row in cur.fetchall():
        _sync_master_row(cur, source, f'ROW:{row["rowid"]}', {column: _cell_value(row[column]) for column in source['columns']})


def _sync_master_row(cur: sqlite3.Cursor, source: dict, source_id: str, row: dict[str, str]) -> tuple[int, bool]:
    payload = _master_payload(source, row)
    cur.execute(
        f'SELECT "master_rowid" FROM {_quote(MASTER_MAP_TABLE)} WHERE "Origem"=? AND "source_id"=?',
        (source['label'], source_id),
    )
    mapping = cur.fetchone()
    master_row_id = int(mapping['Master RowID']) if mapping else 0

    if _master_ckd_value(source, row).upper() != 'CKD':
        if master_row_id:
            cur.execute(
                f'DELETE FROM {_quote(MASTER_MAP_TABLE)} WHERE "Origem"=? AND "source_id"=?',
                (source['label'], source_id),
            )
            cur.execute(f'DELETE FROM {_quote(MASTER_TABLE)} WHERE rowid=?', (master_row_id,))
        return 0, False

    if source['label'] == 'Paint':
        fai_row = _matching_fai_master(cur, payload)
        if fai_row:
            if master_row_id:
                cur.execute(f'SELECT rowid, * FROM {_quote(MASTER_TABLE)} WHERE rowid=?', (master_row_id,))
                paint_row = cur.fetchone()
                if paint_row and not _merge_fai_paint_master(cur, fai_row, paint_row):
                    fai_row = None
                elif not paint_row:
                    cur.execute(
                        f'DELETE FROM {_quote(MASTER_MAP_TABLE)} WHERE "Origem"=? AND "source_id"=?',
                        (source['label'], source_id),
                    )
            if fai_row:
                return int(fai_row['rowid']), False

    if master_row_id:
        cur.execute(f'SELECT rowid FROM {_quote(MASTER_TABLE)} WHERE rowid=?', (master_row_id,))
        if cur.fetchone():
            assignments = ', '.join(f'{_quote(column)}=?' for column in MASTER_SYNC_COLUMNS)
            cur.execute(
                f'UPDATE {_quote(MASTER_TABLE)} SET {assignments} WHERE rowid=?',
                [payload.get(column, '') for column in MASTER_SYNC_COLUMNS] + [master_row_id],
            )
            return master_row_id, False

    columns = MASTER_SYNC_COLUMNS + MASTER_EDITABLE_COLUMNS
    values = [payload.get(column, '') for column in MASTER_SYNC_COLUMNS] + [''] * len(MASTER_EDITABLE_COLUMNS)
    cur.execute(
        f'INSERT INTO {_quote(MASTER_TABLE)} ({", ".join(_quote(column) for column in columns)}) '
        f'VALUES ({", ".join("?" for _ in columns)})',
        values,
    )
    master_row_id = int(cur.lastrowid)
    cur.execute(
        f'INSERT INTO {_quote(MASTER_MAP_TABLE)} ("Origem", "source_id", "master_rowid") VALUES (?, ?, ?) '
        f'ON CONFLICT("Origem", "source_id") DO UPDATE SET "master_rowid"=excluded."master_rowid"',
        (source['label'], source_id, master_row_id),
    )
    return master_row_id, True
