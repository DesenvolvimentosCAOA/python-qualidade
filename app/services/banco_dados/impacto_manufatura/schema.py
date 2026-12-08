"""Regras de negocio de banco_dados > impacto_manufatura > schema (sem HTTP).

Usado pelas rotas em app/routes/banco_dados/impacto_manufatura/schema.py; pode ser testado sem Flask."""
from __future__ import annotations

import sqlite3

from app.services.banco_dados.impacto_manufatura.base import _normalize_header
from typing import Any
from app.common.sql import coluna_db
from app.schema import schema_banco_dados as _schema_banco_dados
import hashlib
import re
from app.turnos import turno_from_datetime_text
import unicodedata


def _master_ckd_value(source: dict, row: dict[str, str]) -> str:
    normalized_column = 'resp' if str(source.get('label') or '').strip().lower() == 'paint' else 'estacao'
    for key, value in row.items():
        if _normalize_header(key) == normalized_column:
            return str(value or '').strip()
    return ''


def _source_row_identity(source: dict, row: sqlite3.Row) -> str:
    if 'ID' in source['columns']:
        return str(row['ID'] or '')
    return f'ROW:{int(row["rowid"])}'


def _column_by_normalized(columns: list[str], normalized: str, fallback: str = '') -> str:
    return next((column for column in columns if _normalize_header(column) == normalized), fallback)


def _row_value(row: dict[str, str], normalized_column: str) -> str:
    column = _column_by_normalized(list(row.keys()), normalized_column)
    return str(row.get(column, '') or '') if column else ''


def _row_value_first(row: dict[str, str], *normalized_columns: str) -> str:
    for normalized_column in normalized_columns:
        value = _row_value(row, normalized_column)
        if value:
            return value
    return ''


def _source_identity_columns(source: dict) -> list[str]:
    return [
        column for column in source.get('columns', [])
        if _normalize_header(column) != 'id'
    ]


def _create_source_table(cur: sqlite3.Cursor, table_name: str, columns: list[str], *, SOURCE_DEDUPE_COLUMN, _quote) -> None:
    definitions = []
    for column in columns:
        definition = f'{_quote(column)} TEXT'
        if column == 'ID':
            definition += ' PRIMARY KEY'
        definitions.append(definition)
    definitions.append(f'{_quote(SOURCE_DEDUPE_COLUMN)} TEXT')
    _schema_banco_dados.create_table(cur, _quote(table_name), ", ".join(definitions))


def _ensure_master_table(cur: sqlite3.Cursor, *, MASTER_COLUMNS, MASTER_TABLE, _quote) -> None:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (MASTER_TABLE,))
    if cur.fetchone() is None:
        _schema_banco_dados.create_table(cur, _quote(MASTER_TABLE), ", ".join(f"{_quote(column)} TEXT" for column in MASTER_COLUMNS))
        return

    cur.execute(f'PRAGMA table_info({_quote(MASTER_TABLE)})')
    existing_columns = [row[1] for row in cur.fetchall()]
    if existing_columns == [coluna_db(column) for column in MASTER_COLUMNS]:
        return

    temporary_table = f'{MASTER_TABLE}__schema_new'
    cur.execute(f'DROP TABLE IF EXISTS {_quote(temporary_table)}')
    _schema_banco_dados.create_table(cur, _quote(temporary_table), ", ".join(f"{_quote(column)} TEXT" for column in MASTER_COLUMNS))
    shared_columns = [column for column in MASTER_COLUMNS if coluna_db(column) in existing_columns]
    if shared_columns:
        quoted = ', '.join(_quote(column) for column in shared_columns)
        cur.execute(
            f'INSERT INTO {_quote(temporary_table)} (rowid, {quoted}) '
            f'SELECT rowid, {quoted} FROM {_quote(MASTER_TABLE)}'
        )
    cur.execute(f'DROP TABLE {_quote(MASTER_TABLE)}')
    cur.execute(f'ALTER TABLE {_quote(temporary_table)} RENAME TO {_quote(MASTER_TABLE)}')


def _ensure_paradas_table(cur: sqlite3.Cursor, *, PARADAS_COLUMNS, PARADAS_TABLE, SOURCE_DEDUPE_COLUMN, _quote) -> None:
    _schema_banco_dados.create_table(cur, _quote(PARADAS_TABLE), ", ".join(f"{_quote(column)} TEXT" for column in PARADAS_COLUMNS) + f", {_quote(SOURCE_DEDUPE_COLUMN)} TEXT", if_not_exists=True)
    cur.execute(f'PRAGMA table_info({_quote(PARADAS_TABLE)})')
    existing_columns = {str(row[1] or '') for row in cur.fetchall()}
    for column in PARADAS_COLUMNS:
        if coluna_db(column) not in existing_columns:
            cur.execute(f'ALTER TABLE {_quote(PARADAS_TABLE)} ADD COLUMN {_quote(column)} TEXT')
    if SOURCE_DEDUPE_COLUMN not in existing_columns:
        cur.execute(
            f'ALTER TABLE {_quote(PARADAS_TABLE)} '
            f'ADD COLUMN {_quote(SOURCE_DEDUPE_COLUMN)} TEXT'
        )


def _backfill_master_problem(cur: sqlite3.Cursor, *, MASTER_MAP_TABLE, MASTER_TABLE, SOURCE_DEFS, _quote) -> None:
    sources_by_label = {source['label']: source for source in SOURCE_DEFS.values()}
    cur.execute(
        f'SELECT map."Origem", map."source_id", map."master_rowid", '
        f'master.{_quote("Problema")} AS "Master Problem" '
        f'FROM {_quote(MASTER_MAP_TABLE)} AS map '
        f'LEFT JOIN {_quote(MASTER_TABLE)} AS master ON master.rowid = map."master_rowid"'
    )
    mappings = cur.fetchall()
    for mapping in mappings:
        source = sources_by_label.get(mapping['Origem'])
        if not source:
            continue

        source_id = str(mapping['source_id'] or '')
        if source_id.startswith('ROW:'):
            try:
                source_row_id = int(source_id[4:])
            except ValueError:
                continue
            cur.execute(
                f'SELECT {_quote("Problema")} FROM {_quote(source["table"])} WHERE rowid=?',
                (source_row_id,),
            )
        elif 'ID' in source['columns']:
            cur.execute(
                f'SELECT {_quote("Problema")} FROM {_quote(source["table"])} WHERE {_quote("ID") }=?',
                (source_id,),
            )
        else:
            continue

        source_row = cur.fetchone()
        source_problem = (source_row['Problema'] or '') if source_row is not None else ''
        if source_row is not None and source_problem != (mapping['Master Problem'] or ''):
            cur.execute(
                f'UPDATE {_quote(MASTER_TABLE)} SET {_quote("Problema")}=? WHERE rowid=?',
                (source_problem, mapping['master_rowid']),
            )


def _backfill_master_turno(cur: sqlite3.Cursor, *, MASTER_TABLE, _quote) -> None:
    cur.execute(
        f'SELECT rowid, {_quote("Data")}, {_quote("Turno")} FROM {_quote(MASTER_TABLE)}'
    )
    for row in cur.fetchall():
        turno = turno_from_datetime_text(row['Data'])
        if turno != (row['Turno'] or ''):
            cur.execute(
                f'UPDATE {_quote(MASTER_TABLE)} SET {_quote("Turno")}=? WHERE rowid=?',
                (turno, row['rowid']),
            )


def _backfill_master_version(cur: sqlite3.Cursor, *, MASTER_TABLE, _impacto_version_from_model, _quote) -> None:
    cur.execute(
        f'SELECT rowid, {_quote("Modelo")}, {_quote("versao")} FROM {_quote(MASTER_TABLE)}'
    )
    updates = []
    for row in cur.fetchall():
        version = _impacto_version_from_model(row['Modelo'])
        if version != (row['Versão'] or ''):
            updates.append((version, row['rowid']))
    if updates:
        cur.executemany(
            f'UPDATE {_quote(MASTER_TABLE)} SET {_quote("versao")}=? WHERE rowid=?',
            updates,
        )


def _resync_master_from_sources(cur: sqlite3.Cursor, labels: set[str] | None = None, *, SOURCE_DEFS, _cell_value, _quote, _sync_master_row) -> None:
    for source in SOURCE_DEFS.values():
        if labels and str(source.get('label') or '') not in labels:
            continue
        select_columns = ', '.join(_quote(column) for column in source['columns'])
        cur.execute(f'SELECT rowid, {select_columns} FROM {_quote(source["table"])}')
        for row in cur.fetchall() or []:
            payload = {column: _cell_value(row[column]) for column in source['columns']}
            source_id = _source_row_identity(source, row)
            if source_id:
                _sync_master_row(cur, source, source_id, payload)


def _normalize_source_identity_value(column: str, value: Any, *, _cell_value, _format_impacto_datetime, _normalize_header) -> str:
    raw = _cell_value(value)
    normalized_column = _normalize_header(column)
    if normalized_column.startswith('data') or normalized_column in {'userdata', 'ultimoregistro'}:
        raw = _format_impacto_datetime(raw)
    normalized = unicodedata.normalize('NFKD', raw)
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    return ' '.join(normalized.casefold().split())


def _normalize_paradas_identity_value(column: str, value: Any, *, _cell_value, _format_impacto_datetime, _normalize_header, _parse_duration_seconds) -> str:
    raw = _cell_value(value)
    normalized_column = _normalize_header(column)
    if normalized_column == 'data':
        raw = _format_impacto_datetime(raw)
    elif normalized_column == 'horario':
        time_match = re.search(r'(?<!\d)(\d{1,2}):(\d{2})(?::(\d{2}))?', raw)
        if time_match:
            raw = (
                f'{int(time_match.group(1)):02d}:'
                f'{int(time_match.group(2)):02d}:'
                f'{int(time_match.group(3) or 0):02d}'
            )
    elif normalized_column == 'tempo':
        raw = str(_parse_duration_seconds(raw))

    raw = raw.replace('\u2800', ' ').replace('\u200b', '')
    normalized = unicodedata.normalize('NFKD', raw)
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    return ' '.join(normalized.casefold().split())


def _paradas_dedupe_key(row: dict[str, str], *, PARADAS_IDENTITY_COLUMNS, _normalize_paradas_identity_value) -> str:
    identity = '\x1f'.join(
        _normalize_paradas_identity_value(column, row.get(column))
        for column in PARADAS_IDENTITY_COLUMNS
    )
    return hashlib.sha256(identity.encode('utf-8')).hexdigest()


def _merge_paradas_validation(
    cur: sqlite3.Cursor,
    survivor_row_id: int,
    survivor: dict[str, str],
    duplicate: dict[str, str], *, PARADAS_TABLE, PARADAS_VALIDATION_COLUMNS, _cell_value, _quote) -> None:
    survivor_score = sum(bool(_cell_value(survivor.get(column))) for column in PARADAS_VALIDATION_COLUMNS)
    duplicate_score = sum(bool(_cell_value(duplicate.get(column))) for column in PARADAS_VALIDATION_COLUMNS)
    if duplicate_score > survivor_score:
        merged = {column: _cell_value(duplicate.get(column)) for column in PARADAS_VALIDATION_COLUMNS}
    else:
        merged = {
            column: _cell_value(survivor.get(column)) or _cell_value(duplicate.get(column))
            for column in PARADAS_VALIDATION_COLUMNS
        }
    cur.execute(
        f'UPDATE {_quote(PARADAS_TABLE)} SET '
        f'{", ".join(f"{_quote(column)}=?" for column in PARADAS_VALIDATION_COLUMNS)} '
        f'WHERE rowid=?',
        [merged[column] for column in PARADAS_VALIDATION_COLUMNS] + [survivor_row_id],
    )


def _master_payload(source: dict, row: dict[str, str], *, MASTER_SYNC_COLUMNS, _impacto_version_from_model, _normalize_impacto_date_value) -> dict[str, str]:
    peca_column = _column_by_normalized(MASTER_SYNC_COLUMNS, 'peca')
    posicao_column = _column_by_normalized(MASTER_SYNC_COLUMNS, 'posicao')
    estacao_column = _column_by_normalized(MASTER_SYNC_COLUMNS, 'estacao')
    versao_column = _column_by_normalized(MASTER_SYNC_COLUMNS, 'versao')
    data_value = _normalize_impacto_date_value(_row_value_first(row, 'data', 'userdata'))
    modelo_value = _row_value(row, 'modelo')
    payload = {
        'Origem': source['label'],
        'Data': data_value,
        'Turno': turno_from_datetime_text(data_value),
        'Inspetor': _row_value_first(row, 'inspetor', 'usercolaborador'),
        'Barreira': _row_value(row, 'barreira'),
        'Barcode': _row_value_first(row, 'vinbarcode', 'vin', 'barcode'),
        'Modelo': modelo_value,
        'Problema': _row_value(row, 'problema'),
        'Criticidade': _row_value(row, 'criticidade'),
        'Status': _row_value(row, 'status'),
    }
    if peca_column:
        payload[peca_column] = _row_value(row, 'peca')
    if posicao_column:
        payload[posicao_column] = _row_value(row, 'posicao')
    if estacao_column:
        payload[estacao_column] = _master_ckd_value(source, row)
    if versao_column:
        payload[versao_column] = _impacto_version_from_model(modelo_value)
    return payload


def _master_fai_paint_key(row: dict | sqlite3.Row, *, MASTER_SYNC_COLUMNS, _cell_value, _normalize_source_identity_value) -> tuple[str, ...] | None:
    def normalized(column: str) -> str:
        raw = _cell_value(row[column] if column in row.keys() else row[coluna_db(column)]).replace('\u2800', ' ').replace('\u200b', '')
        return _normalize_source_identity_value(column, raw)

    # Sparse records must not be joined merely because their blank fields match.
    if any(not normalized(column) for column in ('Data', 'Barcode', 'Peça', 'Problema')):
        return None
    return tuple(normalized(column) for column in MASTER_SYNC_COLUMNS if column != 'Origem')


def _reconcile_fai_paint_master(cur: sqlite3.Cursor, *, MASTER_TABLE, _master_fai_paint_key, _merge_fai_paint_master, _quote) -> int:
    cur.execute(
        f'SELECT rowid, * FROM {_quote(MASTER_TABLE)} WHERE "Origem" IN (?, ?)',
        ('FAI', 'Paint'),
    )
    groups = {}
    for row in cur.fetchall():
        key = _master_fai_paint_key(row)
        if key is not None:
            groups.setdefault(key, {}).setdefault(row['Origem'], []).append(row)
    removed = 0
    for group in groups.values():
        if len(group.get('FAI', [])) == len(group.get('Paint', [])) == 1:
            removed += int(_merge_fai_paint_master(cur, group['FAI'][0], group['Paint'][0]))
    return removed


def _matching_fai_master(cur: sqlite3.Cursor, payload: dict[str, str], *, MASTER_TABLE, _master_fai_paint_key, _quote) -> sqlite3.Row | None:
    key = _master_fai_paint_key(payload)
    if key is None:
        return None
    cur.execute(
        f'SELECT rowid, * FROM {_quote(MASTER_TABLE)} WHERE "Origem"=? AND "Barcode"=?',
        ('FAI', payload['Barcode']),
    )
    matches = [row for row in cur.fetchall() if _master_fai_paint_key(row) == key]
    return matches[0] if len(matches) == 1 else None
