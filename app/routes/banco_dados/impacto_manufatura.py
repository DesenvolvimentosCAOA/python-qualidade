from __future__ import annotations

import os
import re
import sqlite3
import unicodedata
import hashlib
from datetime import date, datetime, timedelta
from io import BytesIO
from typing import Any

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook, load_workbook

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import get_conn, get_schema_lock
from app.routes import bp, login_required
from app.turnos import turno_from_datetime_text


DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../dbfiles/banco_dados/app.db'))
MENU_NAME = 'Impacto Manuftura'
PAGE_NAME = 'Dados SGQ'
PARADAS_PAGE_NAME = 'Paradas de Linha'

SOURCE_DEFS = {
    'body': {
        'label': 'Body',
        'table': 'BD_Impacto_Body',
        'columns': ['ID', 'Data', 'Inspetor', 'Barcode', 'Modelo', 'Barreira', 'Peça', 'Posição', 'Problema', 'Estação', 'Reparo Realizado', 'Intervalo', 'Criticidade'],
    },
    'fa': {
        'label': 'FA',
        'table': 'BD_Impacto_FA',
        'columns': [
            'Data', 'Inspetor', 'VIN/BARCODE', 'Modelo', 'Barreira', 'Peça',
            'Posição', 'Problema', 'Estação', 'Reparador', 'Reparo Realizado',
            'Descrição do Reparo', 'Status', 'Criticidade',
        ],
    },
    'fai': {
        'label': 'FAI',
        'table': 'BD_Impacto_FAI',
        'columns': ['ID', 'Data', 'Inspetor', 'VIN/Barcode', 'Modelo', 'Barreira', 'Peça', 'Posição', 'Problema', 'Estação', 'Reparo Realizado', 'Intervalo', 'Criticidade'],
    },
    'paint': {
        'label': 'Paint',
        'table': 'BD_Impacto_Paint',
        'columns': ['Inspetor', 'Barreira', 'Barcode', 'Modelo', 'Data', 'Peça', 'Posição', 'Problema', 'Resp', 'Criticidade'],
    },
    'pdi': {
        'label': 'PDI',
        'table': 'BD_Impacto_PDI',
        'columns': ['Data', 'Inspetor', 'VIN/Barcode', 'Modelo', 'Barreira', 'Peça', 'Posição', 'Problema', 'Estação', 'Reparo Realizado', 'Criticidade', 'Status', 'Data Liberação', 'Bateria', 'Serial'],
    },
}

MASTER_TABLE = 'BD_Impacto_Master'
MASTER_MAP_TABLE = 'BD_Impacto_Master_Map'
PARADAS_TABLE = 'bd_impacto_paradas_linha'
SOURCE_DEDUPE_COLUMN = '__dedupe_key'
MASTER_COLUMNS = [
    'Origem', 'Data', 'Turno', 'Inspetor', 'Barreira', 'Barcode', 'Modelo', 'Peça',
    'Problema', 'Posição', 'Estação', 'Criticidade', 'Status', 'Versão', 'Part Number', 'Part Name', 'BQR',
    'Status Melhoria', 'BP',
]
MASTER_SYNC_COLUMNS = ['Origem', 'Data', 'Turno', 'Inspetor', 'Barreira', 'Barcode', 'Modelo', 'Peça', 'Problema', 'Posição', 'Estação', 'Criticidade', 'Status', 'Versão']
MASTER_EDITABLE_COLUMNS = ['Part Number', 'Part Name', 'BQR', 'Status Melhoria', 'BP']
PARADAS_COLUMNS = [
    'Tipo',
    'Data',
    'Turno',
    'Horário',
    'Estacao',
    'Linha',
    'Tempo',
    'Responsável',
    'Líder',
    'Descricao',
    'Status',
    'Categoria',
    'Modelo',
    'Part_Number',
    'Part_Name',
    'BQR',
    'Status_Melhoria',
    'BP',
]
PARADAS_VALIDATION_COLUMNS = (
    'Modelo',
    'Part_Number',
    'Part_Name',
    'BQR',
    'Status_Melhoria',
    'BP',
)
PARADAS_IDENTITY_COLUMNS = [
    column for column in PARADAS_COLUMNS
    if column not in PARADAS_VALIDATION_COLUMNS and column != 'Turno'
]
MASTER_DISPOSITIONS = {
    'melhoria', 'improcedente', 'outro_responsavel', 'falha_pontual', 'liberacao_qa',
}
MASTER_RESPONSIBLE_BUILDINGS = {
    'FAI', 'Paint', 'Trim', 'Body', 'Logistica', 'PCP', 'Engenharia', 'CBU', 'QA', 'SMALL',
}
MASTER_FILTER_COLUMNS = {
    'origem': 'Origem',
    'modelo': 'Modelo',
    'barreira': 'Barreira',
    'criticidade': 'Criticidade',
    'status': 'Status',
    'status_melhoria': 'Status Melhoria',
}
MASTER_UNEVALUATED_LABEL = 'Não Avaliado'
SOURCE_FILTER_COLUMNS = {
    'modelo': 'Modelo',
    'barreira': 'Barreira',
    'criticidade': 'Criticidade',
}
IMPACTO_JOB_VERSIONS = ('T19', 'T1E', 'T18', 'S202', 'C928', 'C655')
IMPACTO_JOB_TABLE_PREFIXES = {
    'T19': 'job_chery_tiggo5_t19_',
    'T1E': 'job_chery_tiggo7_t1e_',
    'T18': 'job_chery_tiggo8_t18_',
    'S202': 'job_changan_s202_',
    'C928': 'job_changan_c928_',
    'C655': 'job_changan_c655_',
}
IMPACTO_NC_JOB_SOURCES = {
    'T19': ('job_nc_chery', 'tiggo5'),
    'T1E': ('job_nc_chery', 'tiggo7'),
    'T18': ('job_nc_chery', 'tiggo8'),
    'S202': ('job_nc_changan', 's202'),
    'C928': ('job_nc_changan', 'c928'),
    'C655': ('job_nc_changan', 'c655'),
}
_IMPACTO_INIT_LOCK = get_schema_lock('banco_dados')
_IMPACTO_TABLES_READY = False


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 30000')
    conn.execute('PRAGMA journal_mode = PERSIST')
    conn.row_factory = sqlite3.Row
    return conn


def _quote(value: str) -> str:
    return '"' + str(value or '').replace('"', '""') + '"'


def _normalize_header(value: Any) -> str:
    text = unicodedata.normalize('NFKD', str(value or '')).encode('ascii', 'ignore').decode('ascii').lower()
    return re.sub(r'[^a-z0-9]+', '', text)


def _cell_value(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, date):
        return value.strftime('%Y-%m-%d')
    return str(value).strip()


def _normalize_impacto_date_value(value: Any) -> str:
    raw = _cell_value(value)
    match = re.match(
        r'^(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})(?P<suffix>.*)$',
        raw,
    )
    if not match:
        return raw
    try:
        parsed = date(
            int(match.group('year')),
            int(match.group('month')),
            int(match.group('day')),
        )
        swapped = date(parsed.year, parsed.day, parsed.month)
    except ValueError:
        return raw
    today = date.today()
    if parsed > today and swapped <= today and parsed.month != parsed.day:
        return f'{swapped.isoformat()}{match.group("suffix")}'
    return raw


def _impacto_version_from_model(value: Any) -> str:
    model = _normalize_header(value)
    if 'tiggo5x' in model or 'tiggo5' in model:
        return 'T19'
    if 'tiggo7' in model:
        return 'T1E'
    if 'tiggo83' in model or 'tiggo8' in model:
        return 'T18'
    if 'unit' in model:
        return 'S202'
    if 'cs75' in model:
        return 'C928'
    if 'cs55' in model:
        return 'C655'
    return ''


def _format_impacto_datetime(value: Any) -> str:
    raw = _normalize_impacto_date_value(value)
    if not raw:
        return ''

    if re.fullmatch(r'\d{4,5}(?:[.,]\d+)?', raw):
        try:
            excel_datetime = datetime(1899, 12, 30) + timedelta(days=float(raw.replace(',', '.')))
            return excel_datetime.strftime('%d/%m/%Y %H:%M:%S')
        except (ValueError, OverflowError):
            pass

    date_match = re.search(
        r'(?P<date>\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})'
        r'(?:[T\s]+(?P<time>\d{2}:\d{2}(?::\d{2})?))?',
        raw,
    )
    if not date_match:
        return raw
    date_text = date_match.group('date')
    time_text = date_match.group('time') or '00:00:00'
    if len(time_text) == 5:
        time_text += ':00'
    for date_format in ('%d/%m/%Y', '%Y-%m-%d'):
        try:
            parsed = datetime.strptime(f'{date_text} {time_text}', f'{date_format} %H:%M:%S')
            return parsed.strftime('%d/%m/%Y %H:%M:%S')
        except ValueError:
            continue
    return raw


def _source_def(source_key: str) -> dict:
    key = str(source_key or '').strip().lower()
    if key not in SOURCE_DEFS:
        raise KeyError('Origem SGQ inválida.')
    return SOURCE_DEFS[key]


def _has_access(require_interact: bool = False, page_name: str = PAGE_NAME) -> bool:
    profile, perms = get_profile_and_permissions()
    return user_can_access(profile, perms, 'banco-dados', MENU_NAME, page_name, require_interact)


def _guard_json(require_interact: bool = False, page_name: str = PAGE_NAME):
    if _has_access(require_interact, page_name):
        return None
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


def _can_delete_paradas() -> bool:
    profile, perms = get_profile_and_permissions()
    if user_can_access(profile, perms, 'banco-dados', MENU_NAME, PARADAS_PAGE_NAME, True):
        return True
    return (
        _normalize_header(profile.get('nivel')) == 'avancado'
        and user_can_access(profile, perms, 'banco-dados', MENU_NAME, PARADAS_PAGE_NAME, False)
    )


def _create_source_table(cur: sqlite3.Cursor, table_name: str, columns: list[str]) -> None:
    definitions = []
    for column in columns:
        definition = f'{_quote(column)} TEXT'
        if column == 'ID':
            definition += ' PRIMARY KEY'
        definitions.append(definition)
    definitions.append(f'{_quote(SOURCE_DEDUPE_COLUMN)} TEXT')
    cur.execute(f'CREATE TABLE {_quote(table_name)} ({", ".join(definitions)})')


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
    if existing_columns == physical_columns:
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
        shared_columns = [column for column in physical_columns if column in existing_columns]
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
                f'SET "Source ID" = ? || SUBSTR("Source ID", 5) '
                f'WHERE "Origem"=? AND "Source ID" LIKE ?',
                ('LEGACY-', source['label'], 'ROW:%'),
            )
    return True


def _ensure_master_table(cur: sqlite3.Cursor) -> None:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (MASTER_TABLE,))
    if cur.fetchone() is None:
        cur.execute(
            f'CREATE TABLE {_quote(MASTER_TABLE)} '
            f'({", ".join(f"{_quote(column)} TEXT" for column in MASTER_COLUMNS)})'
        )
        return

    cur.execute(f'PRAGMA table_info({_quote(MASTER_TABLE)})')
    existing_columns = [row[1] for row in cur.fetchall()]
    if existing_columns == MASTER_COLUMNS:
        return

    temporary_table = f'{MASTER_TABLE}__schema_new'
    cur.execute(f'DROP TABLE IF EXISTS {_quote(temporary_table)}')
    cur.execute(
        f'CREATE TABLE {_quote(temporary_table)} '
        f'({", ".join(f"{_quote(column)} TEXT" for column in MASTER_COLUMNS)})'
    )
    shared_columns = [column for column in MASTER_COLUMNS if column in existing_columns]
    if shared_columns:
        quoted = ', '.join(_quote(column) for column in shared_columns)
        cur.execute(
            f'INSERT INTO {_quote(temporary_table)} (rowid, {quoted}) '
            f'SELECT rowid, {quoted} FROM {_quote(MASTER_TABLE)}'
        )
    cur.execute(f'DROP TABLE {_quote(MASTER_TABLE)}')
    cur.execute(f'ALTER TABLE {_quote(temporary_table)} RENAME TO {_quote(MASTER_TABLE)}')


def _ensure_paradas_table(cur: sqlite3.Cursor) -> None:
    cur.execute(
        f'CREATE TABLE IF NOT EXISTS {_quote(PARADAS_TABLE)} '
        f'({", ".join(f"{_quote(column)} TEXT" for column in PARADAS_COLUMNS)}, '
        f'{_quote(SOURCE_DEDUPE_COLUMN)} TEXT)'
    )
    cur.execute(f'PRAGMA table_info({_quote(PARADAS_TABLE)})')
    existing_columns = {str(row[1] or '') for row in cur.fetchall()}
    for column in PARADAS_COLUMNS:
        if column not in existing_columns:
            cur.execute(f'ALTER TABLE {_quote(PARADAS_TABLE)} ADD COLUMN {_quote(column)} TEXT')
    if SOURCE_DEDUPE_COLUMN not in existing_columns:
        cur.execute(
            f'ALTER TABLE {_quote(PARADAS_TABLE)} '
            f'ADD COLUMN {_quote(SOURCE_DEDUPE_COLUMN)} TEXT'
        )


def _backfill_master_problem(cur: sqlite3.Cursor) -> None:
    sources_by_label = {source['label']: source for source in SOURCE_DEFS.values()}
    cur.execute(
        f'SELECT map."Origem", map."Source ID", map."Master RowID", '
        f'master.{_quote("Problema")} AS "Master Problem" '
        f'FROM {_quote(MASTER_MAP_TABLE)} AS map '
        f'LEFT JOIN {_quote(MASTER_TABLE)} AS master ON master.rowid = map."Master RowID"'
    )
    mappings = cur.fetchall()
    for mapping in mappings:
        source = sources_by_label.get(mapping['Origem'])
        if not source:
            continue

        source_id = str(mapping['Source ID'] or '')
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
                (source_problem, mapping['Master RowID']),
            )


def _backfill_master_turno(cur: sqlite3.Cursor) -> None:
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


def _backfill_master_version(cur: sqlite3.Cursor) -> None:
    cur.execute(
        f'SELECT rowid, {_quote("Modelo")}, {_quote("Versão")} FROM {_quote(MASTER_TABLE)}'
    )
    updates = []
    for row in cur.fetchall():
        version = _impacto_version_from_model(row['Modelo'])
        if version != (row['Versão'] or ''):
            updates.append((version, row['rowid']))
    if updates:
        cur.executemany(
            f'UPDATE {_quote(MASTER_TABLE)} SET {_quote("Versão")}=? WHERE rowid=?',
            updates,
        )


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


def _resync_master_from_sources(cur: sqlite3.Cursor, labels: set[str] | None = None) -> None:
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


def _ensure_impacto_tables() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = _connect()
    try:
        cur = conn.cursor()
        changed_source_labels: set[str] = set()
        for source in SOURCE_DEFS.values():
            if _ensure_source_table(cur, source):
                changed_source_labels.add(str(source.get('label') or ''))

        _ensure_master_table(cur)
        _ensure_paradas_table(cur)
        cur.execute(
            f'''
            CREATE TABLE IF NOT EXISTS {_quote(MASTER_MAP_TABLE)} (
                "Origem" TEXT NOT NULL,
                "Source ID" TEXT NOT NULL,
                "Master RowID" INTEGER NOT NULL,
                PRIMARY KEY ("Origem", "Source ID"),
                UNIQUE ("Master RowID")
            )
            '''
        )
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
            f'WHERE UPPER(TRIM(COALESCE("Estação", ""))) <> ?',
            ('CKD',),
        )
        stale_master_ids = [int(row[0]) for row in cur.fetchall()]
        if stale_master_ids:
            for start in range(0, len(stale_master_ids), 500):
                batch = stale_master_ids[start:start + 500]
                placeholders = ', '.join('?' for _ in batch)
                cur.execute(f'DELETE FROM {_quote(MASTER_MAP_TABLE)} WHERE "Master RowID" IN ({placeholders})', batch)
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


def _normalize_source_identity_value(column: str, value: Any) -> str:
    raw = _cell_value(value)
    normalized_column = _normalize_header(column)
    if normalized_column.startswith('data') or normalized_column in {'userdata', 'ultimoregistro'}:
        raw = _format_impacto_datetime(raw)
    normalized = unicodedata.normalize('NFKD', raw)
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    return ' '.join(normalized.casefold().split())


def _source_identity_values(source: dict, row: dict[str, str]) -> tuple[str, ...]:
    return tuple(
        _normalize_source_identity_value(column, row.get(column))
        for column in _source_identity_columns(source)
    )


def _source_dedupe_key(source: dict, row: dict[str, str]) -> str:
    identity = '\x1f'.join(_source_identity_values(source, row))
    return hashlib.sha256(identity.encode('utf-8')).hexdigest()


def _normalize_paradas_identity_value(column: str, value: Any) -> str:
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


def _paradas_dedupe_key(row: dict[str, str]) -> str:
    identity = '\x1f'.join(
        _normalize_paradas_identity_value(column, row.get(column))
        for column in PARADAS_IDENTITY_COLUMNS
    )
    return hashlib.sha256(identity.encode('utf-8')).hexdigest()


def _merge_paradas_validation(
    cur: sqlite3.Cursor,
    survivor_row_id: int,
    survivor: dict[str, str],
    duplicate: dict[str, str],
) -> None:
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
        f'SELECT "Master RowID" AS master_row_id FROM {_quote(MASTER_MAP_TABLE)} '
        f'WHERE "Origem"=? AND "Source ID"=?',
        (label, survivor_source_id),
    )
    survivor_mapping = cur.fetchone()
    cur.execute(
        f'SELECT "Master RowID" AS master_row_id FROM {_quote(MASTER_MAP_TABLE)} '
        f'WHERE "Origem"=? AND "Source ID"=?',
        (label, duplicate_source_id),
    )
    duplicate_mapping = cur.fetchone()
    if duplicate_mapping is None:
        return

    duplicate_master_id = int(duplicate_mapping['master_row_id'] or 0)
    if survivor_mapping is None:
        cur.execute(
            f'UPDATE {_quote(MASTER_MAP_TABLE)} SET "Source ID"=? '
            f'WHERE "Origem"=? AND "Source ID"=?',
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
        f'DELETE FROM {_quote(MASTER_MAP_TABLE)} WHERE "Origem"=? AND "Source ID"=?',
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


def _master_fai_paint_key(row: dict | sqlite3.Row) -> tuple[str, ...] | None:
    def normalized(column: str) -> str:
        raw = _cell_value(row[column]).replace('\u2800', ' ').replace('\u200b', '')
        return _normalize_source_identity_value(column, raw)

    # Sparse records must not be joined merely because their blank fields match.
    if any(not normalized(column) for column in ('Data', 'Barcode', 'Peça', 'Problema')):
        return None
    return tuple(normalized(column) for column in MASTER_SYNC_COLUMNS if column != 'Origem')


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
    cur.execute(f'DELETE FROM {_quote(MASTER_MAP_TABLE)} WHERE "Master RowID"=?', (int(paint_row['rowid']),))
    cur.execute(f'DELETE FROM {_quote(MASTER_TABLE)} WHERE rowid=?', (int(paint_row['rowid']),))
    return True


def _reconcile_fai_paint_master(cur: sqlite3.Cursor) -> int:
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


def _matching_fai_master(cur: sqlite3.Cursor, payload: dict[str, str]) -> sqlite3.Row | None:
    key = _master_fai_paint_key(payload)
    if key is None:
        return None
    cur.execute(
        f'SELECT rowid, * FROM {_quote(MASTER_TABLE)} WHERE "Origem"=? AND "Barcode"=?',
        ('FAI', payload['Barcode']),
    )
    matches = [row for row in cur.fetchall() if _master_fai_paint_key(row) == key]
    return matches[0] if len(matches) == 1 else None


def _backfill_unmapped_paint_master(cur: sqlite3.Cursor) -> None:
    source = SOURCE_DEFS['paint']
    columns = ', '.join(f'p.{_quote(column)}' for column in source['columns'])
    cur.execute(
        f'SELECT p.rowid, {columns} FROM {_quote(source["table"])} p '
        f'WHERE UPPER(TRIM(COALESCE(p.{_quote("Resp")}, "")))="CKD" '
        f'AND NOT EXISTS (SELECT 1 FROM {_quote(MASTER_MAP_TABLE)} m '
        f'WHERE m."Origem"=? AND m."Source ID"="ROW:" || p.rowid)',
        ('Paint',),
    )
    for row in cur.fetchall():
        _sync_master_row(cur, source, f'ROW:{row["rowid"]}', {column: _cell_value(row[column]) for column in source['columns']})


def _sync_master_row(cur: sqlite3.Cursor, source: dict, source_id: str, row: dict[str, str]) -> tuple[int, bool]:
    payload = _master_payload(source, row)
    cur.execute(
        f'SELECT "Master RowID" FROM {_quote(MASTER_MAP_TABLE)} WHERE "Origem"=? AND "Source ID"=?',
        (source['label'], source_id),
    )
    mapping = cur.fetchone()
    master_row_id = int(mapping['Master RowID']) if mapping else 0

    if _master_ckd_value(source, row).upper() != 'CKD':
        if master_row_id:
            cur.execute(
                f'DELETE FROM {_quote(MASTER_MAP_TABLE)} WHERE "Origem"=? AND "Source ID"=?',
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
                        f'DELETE FROM {_quote(MASTER_MAP_TABLE)} WHERE "Origem"=? AND "Source ID"=?',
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
        f'INSERT INTO {_quote(MASTER_MAP_TABLE)} ("Origem", "Source ID", "Master RowID") VALUES (?, ?, ?) '
        f'ON CONFLICT("Origem", "Source ID") DO UPDATE SET "Master RowID"=excluded."Master RowID"',
        (source['label'], source_id, master_row_id),
    )
    return master_row_id, True


def _find_source_header(workbook, source: dict):
    expected = {_normalize_header(column) for column in source['columns']}
    worksheets = list(workbook.worksheets)
    if workbook.active in worksheets:
        worksheets.remove(workbook.active)
        worksheets.insert(0, workbook.active)
    matches = []
    closest = None
    for worksheet in worksheets:
        # Some exporters declare only A1 despite writing a complete table.
        # Read actual cells so incorrect dimensions cannot truncate the import.
        worksheet.reset_dimensions()
        for row_number, values in enumerate(
            worksheet.iter_rows(min_row=1, max_row=50, values_only=True), start=1
        ):
            headers = [_normalize_header(value) for value in values]
            header_map = {value: index for index, value in enumerate(headers) if value}
            score = len(expected.intersection(header_map))
            if closest is None or score > closest[0]:
                closest = (score, worksheet.title, row_number, header_map)
            if expected.issubset(header_map):
                if any(headers.count(name) > 1 for name in expected):
                    raise ValueError(f'Cabeçalhos duplicados na aba "{worksheet.title}", linha {row_number}.')
                match = (worksheet, row_number, header_map)
                if worksheet == workbook.active:
                    return match
                matches.append(match)
                break
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ValueError('Mais de uma aba possui as colunas esperadas. Selecione a aba desejada no Excel, salve e envie novamente.')
    if closest is None or closest[0] == 0:
        raise ValueError('Cabeçalho não encontrado nas primeiras 50 linhas das abas. Colunas esperadas: ' + ', '.join(source['columns']))
    _, title, row_number, header_map = closest
    missing = [column for column in source['columns'] if _normalize_header(column) not in header_map]
    raise ValueError(f'Aba "{title}", linha {row_number}. Colunas ausentes: ' + ', '.join(missing))


def _load_workbook_rows(file_storage, source: dict) -> list[dict[str, str]]:
    filename = str(getattr(file_storage, 'filename', '') or '').lower()
    if not filename.endswith(('.xlsx', '.xlsm')):
        raise ValueError('Envie um arquivo Excel .xlsx ou .xlsm.')
    workbook = load_workbook(file_storage, data_only=True, read_only=True)
    try:
        worksheet, header_row, header_map = _find_source_header(workbook, source)
        rows = worksheet.iter_rows(min_row=header_row + 1, values_only=True)
        parsed_rows = []
        for row_number, values in enumerate(rows, start=header_row + 1):
            if not any(value not in (None, '') for value in values):
                continue
            payload = {}
            for column in source['columns']:
                index = header_map[_normalize_header(column)]
                value = _cell_value(values[index] if index < len(values) else None)
                payload[column] = (
                    _normalize_impacto_date_value(value)
                    if _normalize_header(column) in {'data', 'userdata', 'datareparo', 'ultimoregistro'}
                    else value
                )
            if 'ID' in source['columns'] and not payload.get('ID'):
                raise ValueError(f'A linha {row_number} não possui ID.')
            parsed_rows.append(payload)
        if not parsed_rows:
            raise ValueError('A planilha não possui linhas de dados.')
        return parsed_rows
    finally:
        workbook.close()


def _import_source(source_key: str, file_storage) -> dict[str, int]:
    source = _source_def(source_key)
    rows = _load_workbook_rows(file_storage, source)
    conn = _connect()
    inserted = 0
    updated = 0
    skipped = 0
    master_created = 0
    try:
        cur = conn.cursor()
        table_name = source['table']
        columns = source['columns']
        seen_dedupe_keys: set[str] = set()
        for payload in rows:
            dedupe_key = _source_dedupe_key(source, payload)
            if dedupe_key in seen_dedupe_keys:
                skipped += 1
                continue
            seen_dedupe_keys.add(dedupe_key)
            if 'ID' in columns:
                source_id = payload['ID']
                cur.execute(
                    f'SELECT rowid, {_quote("ID")} FROM {_quote(table_name)} '
                    f'WHERE {_quote(SOURCE_DEDUPE_COLUMN)}=? LIMIT 1',
                    (dedupe_key,),
                )
                duplicate_row = cur.fetchone()
                if duplicate_row and str(duplicate_row['ID'] or '') != str(source_id or ''):
                    skipped += 1
                    continue
                cur.execute(f'SELECT * FROM {_quote(table_name)} WHERE "ID"=?', (source_id,))
                existing_row = cur.fetchone()
                if existing_row:
                    unchanged = all(_cell_value(existing_row[column]) == payload[column] for column in columns)
                    if unchanged:
                        skipped += 1
                    else:
                        update_columns = [column for column in columns if column != 'ID']
                        cur.execute(
                            f'UPDATE {_quote(table_name)} SET '
                            f'{", ".join(f"{_quote(column)}=?" for column in update_columns)}, '
                            f'{_quote(SOURCE_DEDUPE_COLUMN)}=? WHERE "ID"=?',
                            [payload[column] for column in update_columns] + [dedupe_key, source_id],
                        )
                        updated += 1
                else:
                    insert_columns = [*columns, SOURCE_DEDUPE_COLUMN]
                    cur.execute(
                        f'INSERT INTO {_quote(table_name)} ({", ".join(_quote(column) for column in insert_columns)}) '
                        f'VALUES ({", ".join("?" for _ in insert_columns)})',
                        [payload[column] for column in columns] + [dedupe_key],
                    )
                    inserted += 1
            else:
                cur.execute(
                    f'SELECT rowid FROM {_quote(table_name)} '
                    f'WHERE {_quote(SOURCE_DEDUPE_COLUMN)}=? LIMIT 1',
                    (dedupe_key,),
                )
                existing_row = cur.fetchone()
                if existing_row:
                    source_row_id = int(existing_row[0])
                    skipped += 1
                else:
                    insert_columns = [*columns, SOURCE_DEDUPE_COLUMN]
                    cur.execute(
                        f'INSERT INTO {_quote(table_name)} ({", ".join(_quote(column) for column in insert_columns)}) '
                        f'VALUES ({", ".join("?" for _ in insert_columns)})',
                        [payload[column] for column in columns] + [dedupe_key],
                    )
                    source_row_id = int(cur.lastrowid)
                    inserted += 1
                source_id = f'ROW:{source_row_id}'
            _master_row_id, created = _sync_master_row(cur, source, source_id, payload)
            master_created += int(created)
        if source['label'] in {'FAI', 'Paint'}:
            _reconcile_fai_paint_master(cur)
            if source['label'] == 'FAI':
                _backfill_unmapped_paint_master(cur)
        conn.commit()
        return {
            'inserted': inserted,
            'updated': updated,
            'skipped': skipped,
            'processed': len(rows),
            'master_created': master_created,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _table_counts() -> dict[str, int]:
    conn = _connect()
    try:
        cur = conn.cursor()
        result = {}
        for key, source in SOURCE_DEFS.items():
            cur.execute(f'SELECT COUNT(1) FROM {_quote(source["table"])}')
            result[key] = int(cur.fetchone()[0] or 0)
        cur.execute(f'SELECT COUNT(1) FROM {_quote(MASTER_TABLE)}')
        result['master'] = int(cur.fetchone()[0] or 0)
        return result
    finally:
        conn.close()


def _resolve_table(table_key: str) -> tuple[str, list[str], list[str]]:
    key = str(table_key or '').strip().lower()
    if key == 'master':
        return MASTER_TABLE, MASTER_COLUMNS, MASTER_EDITABLE_COLUMNS
    source = _source_def(key)
    return source['table'], source['columns'], []


def _paradas_payload(payload: dict | None) -> dict[str, str]:
    source = payload or {}
    values = {column: _cell_value(source.get(column)) for column in PARADAS_COLUMNS}
    if values.get('Data'):
        values['Data'] = _normalize_impacto_date_value(values['Data'])
    if not values.get('Turno'):
        datetime_text = ' '.join(
            token for token in (values.get('Data', ''), values.get('Horário', '')) if token
        )
        values['Turno'] = turno_from_datetime_text(datetime_text)
    return values


def _apply_improvement_classification(
    updates: dict[str, str],
    payload: dict | None,
    *,
    part_column: str,
    part_name_column: str,
    status_column: str,
    current_bqr: str = '',
) -> tuple[dict[str, str], str | None]:
    classification = _normalize_header((payload or {}).get('classification'))
    if not classification:
        return updates, None

    classification = {
        'melhoria': 'melhoria',
        'improcedente': 'improcedente',
        'outroresponsavel': 'outro_responsavel',
        'falhapontual': 'falha_pontual',
        'liberacaoqa': 'liberacao_qa',
    }.get(classification, '')
    if classification not in MASTER_DISPOSITIONS:
        return updates, 'Classifica\u00e7\u00e3o inv\u00e1lida.'

    if classification == 'improcedente':
        updates['BQR'] = 'Improcedente'
        updates[status_column] = 'Improcedente'
        updates['BP'] = ''
    elif classification == 'falha_pontual':
        updates['BQR'] = 'Falha Pontual'
        updates[status_column] = 'Sem Tratativa'
        updates['BP'] = ''
    elif classification == 'liberacao_qa':
        updates['BQR'] = 'Liberação (QA)'
        updates[status_column] = 'Liberação c/ Critério'
        updates['BP'] = ''
    elif classification == 'outro_responsavel':
        building_token = _normalize_header((payload or {}).get('responsible_building'))
        building = next(
            (item for item in MASTER_RESPONSIBLE_BUILDINGS if _normalize_header(item) == building_token),
            '',
        )
        if not building:
            return updates, 'Selecione um pr\u00e9dio respons\u00e1vel v\u00e1lido.'
        updates['BQR'] = 'Outro Respons\u00e1vel'
        updates[status_column] = 'Problema Processo'
        updates['BP'] = building
    elif not updates.get('BQR'):
        return updates, 'Selecione o BQR de melhoria.'

    if 'BQR' in updates and classification not in {
        'improcedente', 'outro_responsavel', 'falha_pontual', 'liberacao_qa',
    }:
        if not updates['BQR']:
            updates[status_column] = ''
            updates['BP'] = ''
        else:
            manual = _truthy((payload or {}).get('manual_bqr'))
            selected_bqr, is_manual = _resolve_improvement_bqr(
                updates['BQR'], updates.get(part_column, ''), manual=manual, current_bqr=current_bqr,
            )
            if not selected_bqr:
                if manual:
                    return updates, 'O BQR selecionado n\u00e3o est\u00e1 nas listas de melhoria.'
                return updates, 'O BQR selecionado n\u00e3o corresponde ao Part Number informado.'
            if is_manual:
                # Melhoria escolhida manualmente: mantém o Part Number do registro; só preenche se vazio.
                updates[part_column] = updates.get(part_column) or selected_bqr.get('part_number', '')
                updates[part_name_column] = updates.get(part_name_column) or selected_bqr.get('part_name', '')
            else:
                updates[part_column] = selected_bqr.get('part_number') or updates.get(part_column, '')
                updates[part_name_column] = selected_bqr.get('part_name') or updates.get(part_name_column, '')
            updates['BQR'] = selected_bqr['bqr']
            updates[status_column] = selected_bqr['status_melhoria']
            updates['BP'] = selected_bqr['bp']
    return updates, None


def _truthy(value) -> bool:
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'sim', 'on'}


def _stored_bqr(table_name: str, row_id: int) -> str:
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT {_quote("BQR")} FROM {_quote(table_name)} WHERE rowid=?', (row_id,))
        row = cur.fetchone()
        return str(row[0] or '').strip() if row else ''
    finally:
        conn.close()


def _load_paradas_workbook_rows(file_storage) -> list[dict[str, str]]:
    filename = str(getattr(file_storage, 'filename', '') or '').lower()
    if not filename.endswith(('.xlsx', '.xlsm')):
        raise ValueError('Envie um arquivo Excel .xlsx ou .xlsm.')
    workbook = load_workbook(file_storage, data_only=True, read_only=True)
    worksheet = workbook.active
    rows = worksheet.iter_rows(values_only=True)
    try:
        raw_headers = next(rows)
    except StopIteration as exc:
        raise ValueError('A planilha est\u00e1 vazia.') from exc

    header_map = {_normalize_header(value): index for index, value in enumerate(raw_headers) if _normalize_header(value)}
    missing = [
        column for column in PARADAS_COLUMNS
        if column not in PARADAS_VALIDATION_COLUMNS
        and _normalize_header(column) not in header_map
    ]
    if missing:
        raise ValueError('Colunas ausentes: ' + ', '.join(missing))

    parsed_rows = []
    for values in rows:
        if not any(value not in (None, '') for value in values):
            continue
        payload = {}
        for column in PARADAS_COLUMNS:
            index = header_map.get(_normalize_header(column))
            payload[column] = _cell_value(values[index] if index is not None and index < len(values) else None)
        parsed_rows.append(_paradas_payload(payload))
    if not parsed_rows:
        raise ValueError('A planilha n\u00e3o possui linhas de dados.')
    return parsed_rows


def _import_paradas(file_storage) -> dict[str, int]:
    rows = _load_paradas_workbook_rows(file_storage)
    conn = _connect()
    inserted = 0
    skipped = 0
    try:
        cur = conn.cursor()
        _ensure_paradas_dedupe(cur)
        seen_dedupe_keys: set[str] = set()
        for payload in rows:
            dedupe_key = _paradas_dedupe_key(payload)
            if dedupe_key in seen_dedupe_keys:
                skipped += 1
                continue
            seen_dedupe_keys.add(dedupe_key)
            cur.execute(
                f'SELECT rowid FROM {_quote(PARADAS_TABLE)} '
                f'WHERE {_quote(SOURCE_DEDUPE_COLUMN)}=? LIMIT 1',
                (dedupe_key,),
            )
            if cur.fetchone():
                skipped += 1
                continue
            cur.execute(
                f'INSERT INTO {_quote(PARADAS_TABLE)} '
                f'({", ".join(_quote(column) for column in PARADAS_COLUMNS)}, {_quote(SOURCE_DEDUPE_COLUMN)}) '
                f'VALUES ({", ".join("?" for _ in PARADAS_COLUMNS)}, ?)',
                [payload[column] for column in PARADAS_COLUMNS] + [dedupe_key],
            )
            inserted += 1
        conn.commit()
        return {'inserted': inserted, 'skipped': skipped, 'processed': len(rows)}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def sync_impacto_paradas_improvements() -> int:
    ensure_impacto_tables()
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT rowid, {_quote("BQR")}, {_quote("Status_Melhoria")}, {_quote("BP")}
            FROM {_quote(PARADAS_TABLE)}
            '''
        )
        rows = cur.fetchall()
        status_map = _improvement_status_map([row['BQR'] for row in rows])
        updates = []
        for row in rows:
            if _normalize_header(row['BQR']) in {
                'improcedente', 'outroresponsavel', 'falhapontual', 'liberacaoqa',
            }:
                continue
            dynamic = status_map.get(str(row['BQR'] or '').strip().upper(), {})
            status = str(dynamic.get('status_melhoria') or '')
            bp = str(dynamic.get('bp') or '')
            if status == str(row['Status_Melhoria'] or '') and bp == str(row['BP'] or ''):
                continue
            updates.append((status, bp, int(row['rowid'])))
        if updates:
            cur.executemany(
                f'''
                UPDATE {_quote(PARADAS_TABLE)}
                SET {_quote("Status_Melhoria")}=?, {_quote("BP")}=?
                WHERE rowid=?
                ''',
                updates,
            )
            conn.commit()
        return len(updates)
    finally:
        conn.close()


def _parse_duration_seconds(value: Any) -> int:
    text = str(value or '').strip()
    if not text:
        return 0
    compact = text.replace(',', '.')
    if re.fullmatch(r'\d+(?:\.\d+)?', compact):
        return int(round(float(compact) * 3600))
    parts = [part.strip() for part in text.split(':')]
    if len(parts) in {2, 3} and all(re.fullmatch(r'\d+(?:[.,]\d+)?', part or '') for part in parts):
        hours = int(float(parts[0].replace(',', '.')))
        minutes = int(float(parts[1].replace(',', '.')))
        seconds = int(float(parts[2].replace(',', '.'))) if len(parts) == 3 else 0
        return max(0, hours * 3600 + minutes * 60 + seconds)
    hours_match = re.search(r'(\d+(?:[.,]\d+)?)\s*h', text, flags=re.IGNORECASE)
    minutes_match = re.search(r'(\d+(?:[.,]\d+)?)\s*m', text, flags=re.IGNORECASE)
    total = 0
    if hours_match:
        total += int(round(float(hours_match.group(1).replace(',', '.')) * 3600))
    if minutes_match:
        total += int(round(float(minutes_match.group(1).replace(',', '.')) * 60))
    return total


def _format_duration_hhhmmss(total_seconds: int) -> str:
    seconds = max(0, int(total_seconds or 0))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f'{hours:03d}:{minutes:02d}:{seconds:02d}'


def _query_paradas(args) -> dict:
    ensure_impacto_tables()
    sync_impacto_paradas_improvements()
    try:
        page = max(1, int(args.get('page', 1) or 1))
        per_page = max(10, min(100, int(args.get('per_page', 25) or 25)))
    except ValueError:
        page = 1
        per_page = 25

    query = str(args.get('q') or '').strip()
    clauses: list[str] = []
    params: list[Any] = []
    if query:
        clauses.append('(' + ' OR '.join(f'CAST({_quote(column)} AS TEXT) LIKE ?' for column in PARADAS_COLUMNS) + ')')
        params.extend([f'%{query}%'] * len(PARADAS_COLUMNS))

    for parameter, column in (
        ('tipo', 'Tipo'),
        ('turno', 'Turno'),
        ('status', 'Status'),
        ('status_melhoria', 'Status_Melhoria'),
        ('categoria', 'Categoria'),
        ('linha', 'Linha'),
    ):
        value = str(args.get(parameter) or '').strip()
        if not value:
            continue
        if parameter == 'status_melhoria' and _normalize_header(value) == 'naotratado':
            clauses.append(f'TRIM(COALESCE({_quote(column)}, ""))=""')
        else:
            clauses.append(f'COALESCE({_quote(column)}, "")=?')
            params.append(value)

    for parameter, operator in (('date_start', '>='), ('date_end', '<=')):
        value = str(args.get(parameter) or '').strip()
        if not value:
            continue
        try:
            parsed_date = datetime.strptime(value, '%Y-%m-%d').strftime('%Y-%m-%d')
        except ValueError:
            continue
        date_expression = (
            f'CASE '
            f'WHEN SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 5, 1) = "-" '
            f'THEN SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 1, 10) '
            f'WHEN SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 3, 1) = "/" '
            f'THEN SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 7, 4) || "-" || '
            f'SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 4, 2) || "-" || '
            f'SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 1, 2) '
            f'ELSE "" END'
        )
        clauses.append(f'({date_expression}) {operator} ?')
        params.append(parsed_date)

    where_sql = 'WHERE ' + ' AND '.join(clauses) if clauses else ''
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {_quote(PARADAS_TABLE)} {where_sql}', params)
        total = int(cur.fetchone()[0] or 0)
        cur.execute(
            f'''
            SELECT {_quote("Tempo")} AS tempo, {_quote("Status_Melhoria")} AS status_melhoria
            FROM {_quote(PARADAS_TABLE)}
            {where_sql}
            ''',
            params,
        )
        summary_rows = cur.fetchall()
        validated_total = sum(
            1
            for row in summary_rows
            if str(row['status_melhoria'] or '').strip()
        )
        total_seconds = sum(_parse_duration_seconds(row['tempo']) for row in summary_rows)
        treated_percent = round((validated_total / total) * 100, 1) if total else 0
        summary = {
            'quantity': total,
            'validated': validated_total,
            'treated_percent': treated_percent,
            'seconds': total_seconds,
            'hours': _format_duration_hhhmmss(total_seconds),
        }
        pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, pages)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT rowid AS "_row_id", {", ".join(_quote(column) for column in PARADAS_COLUMNS)}
            FROM {_quote(PARADAS_TABLE)}
            {where_sql}
            ORDER BY rowid DESC
            LIMIT ? OFFSET ?
            ''',
            params + [per_page, offset],
        )
        items = [dict(row) for row in cur.fetchall()]
        for item in items:
            item['Data'] = _format_impacto_datetime(item.get('Data'))

        filters = {}
        for key, column in (
            ('tipo', 'Tipo'),
            ('turno', 'Turno'),
            ('status', 'Status'),
            ('status_melhoria', 'Status_Melhoria'),
            ('categoria', 'Categoria'),
            ('linha', 'Linha'),
        ):
            cur.execute(
                f'SELECT DISTINCT {_quote(column)} FROM {_quote(PARADAS_TABLE)} '
                f'WHERE TRIM(COALESCE({_quote(column)}, "")) <> "" ORDER BY {_quote(column)} ASC'
            )
            values = [str(row[0]) for row in cur.fetchall()]
            if key == 'status_melhoria':
                values = ['Não tratado', *[
                    value for value in values
                    if _normalize_header(value) != 'naotratado'
                ]]
            filters[key] = values

        cur.execute(f'SELECT COUNT(1) FROM {_quote(PARADAS_TABLE)}')
        grand_total = int(cur.fetchone()[0] or 0)
    finally:
        conn.close()

    return {
        'items': items,
        'total': total,
        'grand_total': grand_total,
        'page': page,
        'pages': pages,
        'per_page': per_page,
        'columns': PARADAS_COLUMNS,
        'summary': summary,
        'filters': filters,
    }


def _job_catalog_cte(
    cur: sqlite3.Cursor,
    selected_versions: list[str],
    include_nc: bool = False,
) -> tuple[str, list[str]]:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    available_tables = [str(row[0] or '') for row in cur.fetchall()]
    selects = []
    params = []
    for version in selected_versions:
        prefix = IMPACTO_JOB_TABLE_PREFIXES[version]
        matching_tables = sorted(
            table_name
            for table_name in available_tables
            if table_name.lower().startswith(prefix)
        )
        for table_name in matching_tables:
            selects.append(
                f'''
                SELECT
                    ? AS family_version,
                    TRIM(COALESCE(part_number, '')) AS part_number,
                    TRIM(COALESCE(part_name, '')) AS part_name,
                    TRIM(COALESCE(part_name_eng, '')) AS part_name_eng,
                    TRIM(COALESCE(versao, '')) AS job_version,
                    CASE
                        WHEN LOWER(TRIM(COALESCE(imagem_url, ''))) IN ('', '-', 'none', 'null')
                        THEN ''
                        ELSE TRIM(imagem_url)
                    END AS image_url
                FROM {_quote(table_name)}
                '''
            )
            params.append(version)

        nc_table, nc_car = IMPACTO_NC_JOB_SOURCES.get(version, ('', ''))
        if include_nc and nc_table in available_tables:
            selects.append(
                f'''
                SELECT
                    ? AS family_version,
                    TRIM(COALESCE(part_number, '')) AS part_number,
                    TRIM(COALESCE(part_name, '')) AS part_name,
                    TRIM(COALESCE(part_name_eng, '')) AS part_name_eng,
                    TRIM(COALESCE(versao, '')) AS job_version,
                    CASE
                        WHEN LOWER(TRIM(COALESCE(imagem_url, ''))) IN ('', '-', 'none', 'null')
                        THEN ''
                        ELSE TRIM(imagem_url)
                    END AS image_url
                FROM {_quote(nc_table)}
                WHERE LOWER(TRIM(COALESCE(carro, ''))) = ?
                   OR UPPER(TRIM(COALESCE(versao, ''))) LIKE ?
                '''
            )
            params.extend([version, nc_car, f'{version}%'])

    if not selects:
        selects.append(
            """
            SELECT '' AS family_version, '' AS part_number, '' AS part_name,
                   '' AS part_name_eng, '' AS job_version, '' AS image_url
            WHERE 0
            """
        )

    cte = (
        'WITH job_rows AS (' + ' UNION ALL '.join(selects) + '''),
        job_parts AS (
            SELECT
                family_version AS version,
                MAX(part_number) AS part_number,
                COALESCE(
                    MAX(NULLIF(part_name, '')),
                    MAX(NULLIF(part_name_eng, '')),
                    ''
                ) AS part_name,
                MAX(NULLIF(part_name_eng, '')) AS part_name_eng,
                COALESCE(MAX(NULLIF(image_url, '')), '') AS image_url,
                COALESCE(GROUP_CONCAT(DISTINCT NULLIF(job_version, '')), '') AS job_versions
            FROM job_rows
            WHERE part_number <> ''
            GROUP BY family_version, UPPER(part_number)
        )
        '''
    )
    return cte, params


def _safe_job_image_url(value: Any) -> str:
    url = str(value or '').strip()
    if url.lower() in {'', '-', 'none', 'null'}:
        return ''
    if url.startswith(('https://', 'http://', '/static/')):
        return url
    return ''


MANUAL_IMPROVEMENT_LIMIT = 60
_IMPROVEMENT_LIST_TABLES = ('bd_sqe_lm_melhoria', 'bd_sqe_lm_melhoria_arquivo')


def _list_improvement_bqrs(part_number: str, query: str = '') -> list[dict[str, str]]:
    normalized_part_number = str(part_number or '').strip()
    if not normalized_part_number:
        return []
    return _collect_improvement_bqrs(
        "UPPER(TRIM(COALESCE([Part Number], ''))) = UPPER(TRIM(?))",
        [normalized_part_number],
        query,
    )


def _list_any_improvement_bqrs(query: str = '', limit: int = MANUAL_IMPROVEMENT_LIMIT) -> list[dict[str, str]]:
    """Seleção manual: qualquer melhoria das listas mestras SQE (ativa e arquivo), sem filtro de Part Number."""
    token = str(query or '').strip()
    if not token:
        return _collect_improvement_bqrs('1=1', [], '', limit)
    like = f'%{token}%'
    return _collect_improvement_bqrs(
        "(BQR LIKE ? OR [Part Number] LIKE ? OR [Part Name] LIKE ? OR BreakPoint LIKE ? "
        "OR [Status Melhoria] LIKE ? OR Observacoes LIKE ? OR [Causa Raiz] LIKE ?)",
        [like] * 7,
        '',
        limit,
    )


def _find_improvement_bqr(bqr: str) -> dict[str, str] | None:
    token = str(bqr or '').strip()
    if not token:
        return None
    items = _collect_improvement_bqrs("UPPER(TRIM(COALESCE(BQR, ''))) = UPPER(TRIM(?))", [token], '', 1)
    return items[0] if items else None


def _resolve_improvement_bqr(
    bqr: str,
    part_number: str,
    *,
    manual: bool = False,
    current_bqr: str = '',
) -> tuple[dict[str, str] | None, bool]:
    """BQR do Part Number (fluxo normal) ou, na seleção manual, qualquer BQR das listas de melhoria.

    Um BQR manual já gravado no registro continua válido ao salvar outros campos (current_bqr).
    Retorna (melhoria, veio_da_selecao_manual).
    """
    key = str(bqr or '').strip().upper()
    if not key:
        return None, False
    match = next((item for item in _list_improvement_bqrs(part_number) if item['bqr'].strip().upper() == key), None)
    if match:
        return match, False
    if manual or str(current_bqr or '').strip().upper() == key:
        found = _find_improvement_bqr(key)
        if found:
            return found, True
    return None, False


def _collect_improvement_bqrs(
    where_sql: str,
    where_params: list[str],
    query: str = '',
    limit: int | None = None,
) -> list[dict[str, str]]:
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        existing_tables = {str(row[0] or '') for row in cur.fetchall()}
        items_by_bqr: dict[str, dict[str, str]] = {}
        sql_limit = f' LIMIT {int(limit) * 3}' if limit else ''
        for table_name in _IMPROVEMENT_LIST_TABLES:
            if table_name not in existing_tables:
                continue
            cur.execute(
                f'''
                SELECT
                    TRIM(COALESCE(BQR, '')) AS bqr,
                    TRIM(COALESCE([Part Number], '')) AS part_number,
                    TRIM(COALESCE([Part Name], '')) AS part_name,
                    TRIM(COALESCE([Status Melhoria], '')) AS status_melhoria,
                    TRIM(COALESCE(BreakPoint, '')) AS bp,
                    TRIM(COALESCE(Observacoes, '')) AS observacoes,
                    TRIM(COALESCE([Causa Raiz], '')) AS causa_raiz
                FROM {_quote(table_name)}
                WHERE {where_sql}
                  AND TRIM(COALESCE(BQR, '')) <> ''
                ORDER BY row_ID DESC{sql_limit}
                ''',
                list(where_params),
            )
            for row in cur.fetchall():
                bqr = str(row['bqr'] or '').strip()
                key = bqr.upper()
                if not key or key in items_by_bqr:
                    continue
                items_by_bqr[key] = {
                    'bqr': bqr,
                    'part_number': str(row['part_number'] or '').strip(),
                    'part_name': str(row['part_name'] or '').strip(),
                    'status_melhoria': str(row['status_melhoria'] or '').strip(),
                    'bp': str(row['bp'] or '').strip(),
                    'descricao_problema': '',
                    '_fallback_description': (
                        str(row['observacoes'] or '').strip()
                        or str(row['causa_raiz'] or '').strip()
                    ),
                }

        if items_by_bqr:
            bqr_keys = list(items_by_bqr)
            for table_name in ('id_ckd', 'id_ckd_arquivo'):
                if table_name not in existing_tables:
                    continue
                for start in range(0, len(bqr_keys), 500):
                    batch = bqr_keys[start:start + 500]
                    placeholders = ', '.join('?' for _ in batch)
                    cur.execute(
                        f'''
                        SELECT
                            UPPER(TRIM(COALESCE(bqr, ''))) AS bqr_key,
                            TRIM(COALESCE(part_name, '')) AS part_name,
                            TRIM(COALESCE(descricao_problema, '')) AS descricao_problema
                        FROM {_quote(table_name)}
                        WHERE UPPER(TRIM(COALESCE(bqr, ''))) IN ({placeholders})
                        ''',
                        batch,
                    )
                    for detail in cur.fetchall():
                        item = items_by_bqr.get(str(detail['bqr_key'] or '').strip().upper())
                        if not item:
                            continue
                        if not item['part_name']:
                            item['part_name'] = str(detail['part_name'] or '').strip()
                        if not item['descricao_problema']:
                            item['descricao_problema'] = str(detail['descricao_problema'] or '').strip()

        items = []
        query_token = str(query or '').strip().casefold()
        for item in items_by_bqr.values():
            fallback_description = item.pop('_fallback_description', '')
            item['descricao_problema'] = item['descricao_problema'] or fallback_description
            searchable = ' '.join([
                item['bqr'],
                item['part_number'],
                item['part_name'],
                item['descricao_problema'],
                item['status_melhoria'],
                item['bp'],
            ]).casefold()
            if query_token and query_token not in searchable:
                continue
            items.append(item)
        items.sort(key=lambda item: item['bqr'].casefold(), reverse=True)
        return items[:limit] if limit else items
    finally:
        conn.close()


def _improvement_status_map(bqr_keys: list[str]) -> dict[str, dict[str, str]]:
    normalized_keys = sorted({str(value or '').strip().upper() for value in bqr_keys if str(value or '').strip()})
    if not normalized_keys:
        return {}

    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        existing_tables = {str(row[0] or '') for row in cur.fetchall()}
        result: dict[str, dict[str, str]] = {}
        for table_name in ('bd_sqe_lm_melhoria', 'bd_sqe_lm_melhoria_arquivo'):
            if table_name not in existing_tables:
                continue
            for start in range(0, len(normalized_keys), 500):
                batch = normalized_keys[start:start + 500]
                placeholders = ', '.join('?' for _ in batch)
                cur.execute(
                    f'''
                    SELECT
                        UPPER(TRIM(COALESCE(BQR, ''))) AS bqr_key,
                        TRIM(COALESCE([Status Melhoria], '')) AS status_melhoria,
                        TRIM(COALESCE(BreakPoint, '')) AS bp
                    FROM {_quote(table_name)}
                    WHERE UPPER(TRIM(COALESCE(BQR, ''))) IN ({placeholders})
                    ORDER BY row_ID DESC
                    ''',
                    batch,
                )
                for row in cur.fetchall():
                    key = str(row['bqr_key'] or '').strip().upper()
                    if not key or key in result:
                        continue
                    result[key] = {
                        'status_melhoria': str(row['status_melhoria'] or '').strip(),
                        'bp': str(row['bp'] or '').strip(),
                    }
        return result
    finally:
        conn.close()


def sync_impacto_master_improvements() -> int:
    ensure_impacto_tables()
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT rowid, {_quote("BQR")}, {_quote("Status Melhoria")}, {_quote("BP")}
            FROM {_quote(MASTER_TABLE)}
            '''
        )
        rows = cur.fetchall()
        status_map = _improvement_status_map([row['BQR'] for row in rows])
        updates = []
        for row in rows:
            bqr_key = str(row['BQR'] or '').strip().upper()
            normalized_bqr = _normalize_header(row['BQR'])
            if normalized_bqr == 'liberacaoqa':
                expected_status = 'Liberação c/ Critério'
                current_status = str(row['Status Melhoria'] or '').strip()
                current_bp = str(row['BP'] or '').strip()
                if current_status != expected_status or current_bp:
                    updates.append((expected_status, '', int(row['rowid'])))
                continue
            if normalized_bqr in {'improcedente', 'outroresponsavel', 'falhapontual'}:
                continue
            dynamic = status_map.get(bqr_key, {})
            status = str(dynamic.get('status_melhoria') or '')
            bp = str(dynamic.get('bp') or '')
            if status == str(row['Status Melhoria'] or '') and bp == str(row['BP'] or ''):
                continue
            updates.append((status, bp, int(row['rowid'])))
        if updates:
            cur.executemany(
                f'''
                UPDATE {_quote(MASTER_TABLE)}
                SET {_quote("Status Melhoria")}=?, {_quote("BP")}=?
                WHERE rowid=?
                ''',
                updates,
            )
            conn.commit()
        return len(updates)
    finally:
        conn.close()


@bp.get('/banco-dados/impacto-manufatura/dados-sgq')
@login_required
def bd_impacto_dados_sgq():
    ensure_impacto_tables()
    return render_template(
        'banco_dados/impacto_dados_sgq.html',
        system_name='banco-dados',
        sources=SOURCE_DEFS,
        master_columns=MASTER_COLUMNS,
    )


@bp.get('/banco-dados/impacto-manufatura/paradas-linha')
@login_required
def bd_impacto_paradas_linha():
    ensure_impacto_tables()
    return render_template(
        'banco_dados/impacto_paradas_linha.html',
        system_name='banco-dados',
        table_name=PARADAS_TABLE,
        columns=PARADAS_COLUMNS,
        can_delete=_can_delete_paradas(),
    )


@bp.get('/banco-dados/impacto-manufatura/paradas-linha/data')
@login_required
def bd_impacto_paradas_linha_data():
    guard = _guard_json(False, PARADAS_PAGE_NAME)
    if guard is not None:
        return guard
    return jsonify({'ok': True, **_query_paradas(request.args)})


@bp.post('/banco-dados/impacto-manufatura/paradas-linha/upload')
@login_required
def bd_impacto_paradas_linha_upload():
    guard = _guard_json(True, PARADAS_PAGE_NAME)
    if guard is not None:
        return guard
    ensure_impacto_tables()
    file_storage = request.files.get('file')
    if not file_storage:
        return jsonify({'ok': False, 'error': 'Arquivo n\u00e3o enviado.'}), 400
    try:
        result = _import_paradas(file_storage)
        return jsonify({'ok': True, **result, 'message': 'Planilha de paradas importada com sucesso.'})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/banco-dados/impacto-manufatura/paradas-linha/template')
@login_required
def bd_impacto_paradas_linha_template():
    guard = _guard_json(False, PARADAS_PAGE_NAME)
    if guard is not None:
        return guard
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Paradas de Linha'
    worksheet.append(PARADAS_COLUMNS)
    worksheet.freeze_panes = 'A2'
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name=f'{PARADAS_TABLE}_modelo.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@bp.post('/banco-dados/impacto-manufatura/paradas-linha/data')
@login_required
def bd_impacto_paradas_linha_create():
    guard = _guard_json(True, PARADAS_PAGE_NAME)
    if guard is not None:
        return guard
    ensure_impacto_tables()
    values = _paradas_payload(request.get_json(silent=True) or {})
    values, error = _apply_improvement_classification(
        values,
        request.get_json(silent=True) or {},
        part_column='Part_Number',
        part_name_column='Part_Name',
        status_column='Status_Melhoria',
    )
    if error:
        return jsonify({'ok': False, 'error': error}), 400
    conn = _connect()
    try:
        cur = conn.cursor()
        dedupe_key = _paradas_dedupe_key(values)
        cur.execute(
            f'INSERT INTO {_quote(PARADAS_TABLE)} '
            f'({", ".join(_quote(column) for column in PARADAS_COLUMNS)}, {_quote(SOURCE_DEDUPE_COLUMN)}) '
            f'VALUES ({", ".join("?" for _ in PARADAS_COLUMNS)}, ?)',
            [values[column] for column in PARADAS_COLUMNS] + [dedupe_key],
        )
        row_id = int(cur.lastrowid)
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        return jsonify({'ok': False, 'error': 'Esta parada de linha já está cadastrada.'}), 409
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({'ok': True, 'row_id': row_id, 'message': 'Parada de linha cadastrada com sucesso.'})


@bp.patch('/banco-dados/impacto-manufatura/paradas-linha/<int:row_id>')
@login_required
def bd_impacto_paradas_linha_update(row_id: int):
    guard = _guard_json(True, PARADAS_PAGE_NAME)
    if guard is not None:
        return guard
    if row_id < 1:
        return jsonify({'ok': False, 'error': 'Linha invÃ¡lida.'}), 400
    ensure_impacto_tables()
    payload = request.get_json(silent=True) or {}
    values = _paradas_payload(payload)
    values, error = _apply_improvement_classification(
        values,
        payload,
        part_column='Part_Number',
        part_name_column='Part_Name',
        status_column='Status_Melhoria',
        current_bqr=_stored_bqr(PARADAS_TABLE, row_id),
    )
    if error:
        return jsonify({'ok': False, 'error': error}), 400
    conn = _connect()
    try:
        cur = conn.cursor()
        dedupe_key = _paradas_dedupe_key(values)
        cur.execute(
            f'UPDATE {_quote(PARADAS_TABLE)} '
            f'SET {", ".join(f"{_quote(column)}=?" for column in PARADAS_COLUMNS)}, '
            f'{_quote(SOURCE_DEDUPE_COLUMN)}=? '
            f'WHERE rowid=?',
            [values[column] for column in PARADAS_COLUMNS] + [dedupe_key, row_id],
        )
        if int(cur.rowcount or 0) != 1:
            conn.rollback()
            return jsonify({'ok': False, 'error': 'Registro nÃ£o encontrado.'}), 404
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        return jsonify({'ok': False, 'error': 'A alteração criaria uma parada de linha duplicada.'}), 409
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({'ok': True, 'row_id': row_id, 'message': 'Parada de linha atualizada com sucesso.'})


@bp.delete('/banco-dados/impacto-manufatura/paradas-linha/<int:row_id>')
@login_required
def bd_impacto_paradas_linha_delete(row_id: int):
    if not _can_delete_paradas():
        return jsonify({'ok': False, 'error': 'Você não possui permissão para excluir registros.'}), 403
    if row_id < 1:
        return jsonify({'ok': False, 'error': 'Linha invÃ¡lida.'}), 400
    ensure_impacto_tables()
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute(f'DELETE FROM {_quote(PARADAS_TABLE)} WHERE rowid=?', (row_id,))
        if int(cur.rowcount or 0) != 1:
            conn.rollback()
            return jsonify({'ok': False, 'error': 'Registro nÃ£o encontrado.'}), 404
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({'ok': True, 'message': 'Parada de linha removida com sucesso.'})


@bp.get('/banco-dados/impacto-manufatura/dados-sgq/schema')
@login_required
def bd_impacto_schema():
    guard = _guard_json(False)
    if guard is not None:
        return guard
    ensure_impacto_tables()
    return jsonify({
        'ok': True,
        'sources': SOURCE_DEFS,
        'master': {'table': MASTER_TABLE, 'columns': MASTER_COLUMNS, 'editable': MASTER_EDITABLE_COLUMNS},
        'counts': _table_counts(),
    })


@bp.post('/banco-dados/impacto-manufatura/dados-sgq/upload/<source_key>')
@login_required
def bd_impacto_upload(source_key: str):
    guard = _guard_json(True)
    if guard is not None:
        return guard
    ensure_impacto_tables()
    file_storage = request.files.get('file')
    if not file_storage:
        return jsonify({'ok': False, 'error': 'Arquivo não enviado.'}), 400
    try:
        result = _import_source(source_key, file_storage)
        return jsonify({'ok': True, **result, 'counts': _table_counts()})
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/banco-dados/impacto-manufatura/dados-sgq/template/<source_key>')
@login_required
def bd_impacto_template(source_key: str):
    guard = _guard_json(False)
    if guard is not None:
        return guard
    try:
        source = _source_def(source_key)
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = source['label']
    worksheet.append(source['columns'])
    worksheet.freeze_panes = 'A2'
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name=f'{source["table"]}_modelo.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@bp.get('/banco-dados/impacto-manufatura/dados-sgq/rows/<table_key>')
@login_required
def bd_impacto_rows(table_key: str):
    guard = _guard_json(False)
    if guard is not None:
        return guard
    ensure_impacto_tables()
    try:
        table_name, columns, editable = _resolve_table(table_key)
        page = max(1, int(request.args.get('page', 1) or 1))
        per_page = max(10, min(100, int(request.args.get('per_page', 25) or 25)))
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError:
        return jsonify({'ok': False, 'error': 'Parâmetros inválidos.'}), 400

    is_master = str(table_key or '').strip().lower() == 'master'
    date_column = next(
        (column for column in columns if _normalize_header(column) in {'data', 'userdata'}),
        None,
    )
    sort_by = str(request.args.get('sort_by') or 'rowid').strip().lower()
    sort_dir = str(request.args.get('sort_dir') or 'desc').strip().lower()
    if sort_by not in {'rowid', 'data'} or sort_dir not in {'asc', 'desc'}:
        return jsonify({'ok': False, 'error': 'Ordenação inválida.'}), 400
    if sort_by == 'data' and not date_column:
        sort_by = 'rowid'

    include_filters = str(request.args.get('include_filters', '1') or '1').strip().lower() not in {
        '0', 'false', 'nao', 'não',
    }
    if is_master:
        sync_impacto_master_improvements()
    query = str(request.args.get('q') or '').strip()
    clauses: list[str] = []
    params: list[Any] = []
    if query:
        clauses.append('(' + ' OR '.join(f'CAST({_quote(column)} AS TEXT) LIKE ?' for column in columns) + ')')
        params = [f'%{query}%'] * len(columns)
    if is_master and 'Data' in columns:
        date_filter = str(request.args.get('date') or '').strip()
        if date_filter:
            try:
                parsed_date = datetime.strptime(date_filter, '%Y-%m-%d')
            except ValueError:
                return jsonify({'ok': False, 'error': 'Data de filtro inválida.'}), 400
            clauses.append(
                f'(SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 1, 10)=? OR '
                f'SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 1, 10)=?)'
            )
            params.extend([parsed_date.strftime('%Y-%m-%d'), parsed_date.strftime('%d/%m/%Y')])
    if is_master:
        for parameter, column in MASTER_FILTER_COLUMNS.items():
            value = str(request.args.get(parameter) or '').strip()
            if not value:
                continue
            if parameter == 'status_melhoria' and _normalize_header(value) == 'naoavaliado':
                clauses.append(f'TRIM(COALESCE({_quote(column)}, ""))=""')
            else:
                clauses.append(f'COALESCE({_quote(column)}, "")=?')
                params.append(value)
    else:
        if date_column:
            date_expression = (
                f'CASE '
                f'WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 5, 1) = "-" '
                f'THEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 1, 10) '
                f'WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 3, 1) = "/" '
                f'THEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 7, 4) || "-" || '
                f'SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 4, 2) || "-" || '
                f'SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 1, 2) '
                f'ELSE "" END'
            )
            for parameter, operator in (('date_start', '>='), ('date_end', '<=')):
                value = str(request.args.get(parameter) or '').strip()
                if not value:
                    continue
                try:
                    parsed_date = datetime.strptime(value, '%Y-%m-%d').strftime('%Y-%m-%d')
                except ValueError:
                    return jsonify({'ok': False, 'error': 'Período de filtro inválido.'}), 400
                clauses.append(f'({date_expression}) {operator} ?')
                params.append(parsed_date)
        for parameter, column in SOURCE_FILTER_COLUMNS.items():
            actual_column = _column_by_normalized(columns, _normalize_header(column))
            if not actual_column:
                continue
            value = str(request.args.get(parameter) or '').strip()
            if not value:
                continue
            clauses.append(f'COALESCE({_quote(actual_column)}, "")=?')
            params.append(value)
    where_sql = 'WHERE ' + ' AND '.join(clauses) if clauses else ''
    sort_direction_sql = 'ASC' if sort_dir == 'asc' else 'DESC'
    if sort_by == 'data' and date_column:
        normalized_date_sql = (
            f'CASE '
            f'WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 5, 1) = "-" '
            f'THEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 1, 10) || '
            f'CASE WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 11, 1) IN (" ", "T") '
            f'THEN " " || SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 12, 8) ELSE "" END '
            f'WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 3, 1) = "/" '
            f'THEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 7, 4) || "-" || '
            f'SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 4, 2) || "-" || '
            f'SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 1, 2) || '
            f'CASE WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 11, 1) IN (" ", "T") '
            f'THEN " " || SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 12, 8) ELSE "" END '
            f'ELSE "" END'
        )
        order_sql = (
            f'CASE WHEN TRIM(COALESCE({_quote(date_column)}, "")) = "" THEN 1 ELSE 0 END ASC, '
            f'{normalized_date_sql} {sort_direction_sql}, rowid {sort_direction_sql}'
        )
    else:
        order_sql = f'rowid {sort_direction_sql}'

    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {_quote(table_name)} {where_sql}', params)
        total = int(cur.fetchone()[0] or 0)
        evaluation_summary = {}
        if is_master:
            status_expression = f'TRIM(COALESCE({_quote("Status Melhoria")}, ""))'
            cur.execute(
                f'''
                SELECT
                    COUNT(1) AS total,
                    SUM(CASE WHEN {status_expression} <> '' THEN 1 ELSE 0 END) AS evaluated,
                    SUM(CASE
                        WHEN {status_expression} <> ''
                         AND LOWER({status_expression}) <> 'sem tratativa'
                        THEN 1 ELSE 0
                    END) AS treated
                FROM {_quote(table_name)}
                {where_sql}
                ''',
                params,
            )
            summary_row = cur.fetchone()
            evaluation_summary = {
                'total': int(summary_row['total'] or 0) if summary_row else 0,
                'evaluated': int(summary_row['evaluated'] or 0) if summary_row else 0,
                'treated': int(summary_row['treated'] or 0) if summary_row else 0,
            }
        pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, pages)
        offset = (page - 1) * per_page
        cur.execute(
            f'SELECT rowid AS "_row_id", * FROM {_quote(table_name)} {where_sql} '
            f'ORDER BY {order_sql} LIMIT ? OFFSET ?',
            params + [per_page, offset],
        )
        items = [dict(row) for row in cur.fetchall()]
        display_date_column = next(
            (column for column in columns if _normalize_header(column) in {'data', 'userdata'}),
            None,
        )
        if display_date_column:
            for item in items:
                item[display_date_column] = _format_impacto_datetime(item.get(display_date_column))
        filter_options = {}
        if include_filters and is_master:
            for parameter, column in MASTER_FILTER_COLUMNS.items():
                cur.execute(
                    f'SELECT DISTINCT {_quote(column)} FROM {_quote(MASTER_TABLE)} '
                    f'WHERE TRIM(COALESCE({_quote(column)}, "")) <> "" ORDER BY {_quote(column)} ASC'
                )
                filter_options[parameter] = [str(row[0]) for row in cur.fetchall()]
                if parameter == 'status_melhoria':
                    filter_options[parameter].insert(0, MASTER_UNEVALUATED_LABEL)
        elif include_filters:
            for parameter, column in SOURCE_FILTER_COLUMNS.items():
                actual_column = _column_by_normalized(columns, _normalize_header(column))
                if not actual_column:
                    continue
                cur.execute(
                    f'SELECT DISTINCT {_quote(actual_column)} FROM {_quote(table_name)} '
                    f'WHERE TRIM(COALESCE({_quote(actual_column)}, "")) <> "" '
                    f'ORDER BY {_quote(actual_column)} ASC'
                )
                filter_options[parameter] = [str(row[0]) for row in cur.fetchall()]
    finally:
        conn.close()

    return jsonify({
        'ok': True,
        'table': table_name,
        'columns': columns,
        'editable': editable,
        'items': items,
        'total': total,
        'page': min(page, pages),
        'pages': pages,
        'per_page': per_page,
        'sort_by': sort_by,
        'sort_dir': sort_dir,
        'counts': {},
        'evaluation_summary': evaluation_summary,
        'filters': filter_options,
        'filters_included': include_filters,
        'filter_columns': list(MASTER_FILTER_COLUMNS if is_master else SOURCE_FILTER_COLUMNS),
    })


@bp.get('/banco-dados/impacto-manufatura/dados-sgq/job-parts')
@login_required
def bd_impacto_job_parts():
    guard = _guard_json(False)
    if guard is not None:
        return guard

    version = str(request.args.get('version') or '').strip().upper()
    if version and version not in IMPACTO_JOB_VERSIONS:
        return jsonify({'ok': False, 'error': 'Versão de JOB inválida.'}), 400
    try:
        page = max(1, int(request.args.get('page', 1) or 1))
        per_page = max(12, min(60, int(request.args.get('per_page', 24) or 24)))
    except ValueError:
        return jsonify({'ok': False, 'error': 'Paginação inválida.'}), 400

    selected_versions = [version] if version else list(IMPACTO_JOB_VERSIONS)
    include_nc = str(request.args.get('include_nc') or '').strip().lower() in {
        '1', 'true', 'yes', 'sim',
    }
    query = str(request.args.get('q') or '').strip()
    search_sql = ''
    search_params: list[str] = []
    if query:
        search_sql = (
            'WHERE part_number LIKE ? OR part_name LIKE ? OR '
            'part_name_eng LIKE ? OR job_versions LIKE ?'
        )
        search_params = [f'%{query}%'] * 4

    conn = _connect()
    try:
        cur = conn.cursor()
        cte, cte_params = _job_catalog_cte(cur, selected_versions, include_nc=include_nc)
        cur.execute(
            f'{cte} SELECT COUNT(1) FROM job_parts {search_sql}',
            cte_params + search_params,
        )
        total = int(cur.fetchone()[0] or 0)
        pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, pages)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            {cte}
            SELECT version, part_number, part_name, part_name_eng, image_url, job_versions
            FROM job_parts
            {search_sql}
            ORDER BY version, part_number COLLATE NOCASE
            LIMIT ? OFFSET ?
            ''',
            cte_params + search_params + [per_page, offset],
        )
        items = []
        for row in cur.fetchall():
            item = dict(row)
            item['image_url'] = _safe_job_image_url(item.get('image_url'))
            item['job_versions'] = [
                token.strip()
                for token in str(item.get('job_versions') or '').split(',')
                if token.strip()
            ]
            items.append(item)
    finally:
        conn.close()

    return jsonify({
        'ok': True,
        'items': items,
        'versions': list(IMPACTO_JOB_VERSIONS),
        'selected_version': version,
        'include_nc': include_nc,
        'total': total,
        'page': page,
        'pages': pages,
        'per_page': per_page,
    })


@bp.get('/banco-dados/impacto-manufatura/dados-sgq/improvement-bqrs')
@login_required
def bd_impacto_improvement_bqrs():
    guard = _guard_json(False)
    if guard is not None:
        return guard
    query = str(request.args.get('q') or '').strip()[:120]
    if str(request.args.get('scope') or '').strip().lower() == 'all':
        items = _list_any_improvement_bqrs(query)
        return jsonify({
            'ok': True,
            'scope': 'all',
            'items': items,
            'total': len(items),
            'limit': MANUAL_IMPROVEMENT_LIMIT,
        })
    part_number = str(request.args.get('part_number') or '').strip()
    if not part_number:
        return jsonify({'ok': False, 'error': 'Selecione um Part Number antes do BQR.'}), 400
    items = _list_improvement_bqrs(part_number, query)
    return jsonify({
        'ok': True,
        'part_number': part_number,
        'items': items,
        'total': len(items),
    })


@bp.patch('/banco-dados/impacto-manufatura/dados-sgq/master/<int:row_id>')
@login_required
def bd_impacto_update_master(row_id: int):
    guard = _guard_json(True)
    if guard is not None:
        return guard
    ensure_impacto_tables()
    payload = request.get_json(silent=True) or {}
    updates = {column: _cell_value(payload.get(column)) for column in MASTER_EDITABLE_COLUMNS if column in payload}
    classification = _normalize_header(payload.get('classification'))
    if classification:
        classification = {
            'melhoria': 'melhoria',
            'improcedente': 'improcedente',
            'outroresponsavel': 'outro_responsavel',
            'falhapontual': 'falha_pontual',
            'liberacaoqa': 'liberacao_qa',
        }.get(classification, '')
        if classification not in MASTER_DISPOSITIONS:
            return jsonify({'ok': False, 'error': 'Classifica\u00e7\u00e3o inv\u00e1lida.'}), 400

        if classification == 'improcedente':
            updates['BQR'] = 'Improcedente'
            updates['Status Melhoria'] = 'Improcedente'
            updates['BP'] = ''
        elif classification == 'falha_pontual':
            updates['BQR'] = 'Falha Pontual'
            updates['Status Melhoria'] = 'Sem Tratativa'
            updates['BP'] = ''
        elif classification == 'liberacao_qa':
            updates['BQR'] = 'Liberação (QA)'
            updates['Status Melhoria'] = 'Liberação c/ Critério'
            updates['BP'] = ''
        elif classification == 'outro_responsavel':
            building_token = _normalize_header(payload.get('responsible_building'))
            building = next(
                (item for item in MASTER_RESPONSIBLE_BUILDINGS if _normalize_header(item) == building_token),
                '',
            )
            if not building:
                return jsonify({
                    'ok': False,
                    'error': 'Selecione um pr\u00e9dio respons\u00e1vel v\u00e1lido.',
                }), 400
            updates['BQR'] = 'Outro Respons\u00e1vel'
            updates['Status Melhoria'] = 'Problema Processo'
            updates['BP'] = building
        elif not updates.get('BQR'):
            return jsonify({'ok': False, 'error': 'Selecione o BQR de melhoria.'}), 400
    if not updates:
        return jsonify({'ok': False, 'error': 'Nenhum campo editável foi informado.'}), 400
    if 'BQR' in updates and classification not in {
        'improcedente', 'outro_responsavel', 'falha_pontual', 'liberacao_qa',
    }:
        if not updates['BQR']:
            updates['Status Melhoria'] = ''
            updates['BP'] = ''
        else:
            part_number = updates.get('Part Number', '')
            stored_bqr = ''
            lookup_conn = _connect()
            try:
                lookup_cur = lookup_conn.cursor()
                lookup_cur.execute(
                    f'SELECT {_quote("Part Number")}, {_quote("BQR")} FROM {_quote(MASTER_TABLE)} WHERE rowid=?',
                    (row_id,),
                )
                lookup_row = lookup_cur.fetchone()
                if lookup_row:
                    stored_bqr = str(lookup_row['BQR'] or '').strip()
                    if not part_number:
                        part_number = str(lookup_row['Part Number'] or '').strip()
            finally:
                lookup_conn.close()
            manual = _truthy(payload.get('manual_bqr'))
            selected_bqr, is_manual = _resolve_improvement_bqr(
                updates['BQR'], part_number, manual=manual, current_bqr=stored_bqr,
            )
            if not selected_bqr:
                return jsonify({
                    'ok': False,
                    'error': (
                        'O BQR selecionado não está nas listas de melhoria.' if manual
                        else 'O BQR selecionado não corresponde ao Part Number informado.'
                    ),
                }), 400
            if is_manual and 'Part Number' in updates and not updates['Part Number']:
                updates['Part Number'] = selected_bqr.get('part_number', '')
            updates['BQR'] = selected_bqr['bqr']
            updates['Status Melhoria'] = selected_bqr['status_melhoria']
            updates['BP'] = selected_bqr['bp']
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f'UPDATE {_quote(MASTER_TABLE)} SET {", ".join(f"{_quote(column)}=?" for column in updates)} WHERE rowid=?',
            list(updates.values()) + [row_id],
        )
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({'ok': False, 'error': 'Registro Master não encontrado.'}), 404
        return jsonify({'ok': True, 'row_id': row_id, 'updated': updates})
    finally:
        conn.close()
