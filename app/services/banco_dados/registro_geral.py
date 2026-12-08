"""Regras de negocio de banco_dados > registro_geral (sem HTTP).

Usado pelas rotas em app/routes/banco_dados/registro_geral.py; pode ser testado sem Flask."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, time
from openpyxl import load_workbook
from typing import Any

from app.access_control import get_profile_and_permissions, user_can_access
from app.dms_status import normalize_dms_status
import os
from app.common.sql import coluna_db, quote_identifier as _quote_identifier


# Credenciais, tokens e permissões nunca passam pelo editor genérico (auditoria 16/11/2026):
# antes qualquer conta lia hashes/tokens e editava Estacao/password_hash por aqui.
# Usuários e acessos são geridos somente em Usuários › Gestão.
SENSITIVE_TABLES = {
    'core': frozenset({
        '_usuarios_meta', 'cargo_acessos', 'capacidades_semeadas','estacao_acessos', 'global_acessos', 'legado_nivel_acessos', 'legado_setor_nivel_acessos', 'password_reset_requests', 'password_resets',
        'setor_cargo_acessos', 'user', 'user_access_daily', 'user_sessions', 'users', 'usuario_acessos',
        'usuario_notificacoes_desativadas', 'usuarios',
    }),
}


def _is_sensitive_table(system_key: str, table_name: str) -> bool:
    return str(table_name or '').casefold() in {
        name.casefold() for name in SENSITIVE_TABLES.get(str(system_key or ''), ())
    }


def _safe_identifier(value: str) -> str:
    text = str(value or '').strip()
    if not text:
        raise ValueError('Identificador vazio.')
    if not all(ch.isalnum() or ch == '_' for ch in text):
        raise ValueError('Identificador inválido.')
    return text


def _table_columns(cur: sqlite3.Cursor, table_name: str) -> list[str]:
    cur.execute(f'PRAGMA table_info("{table_name}")')
    return [row[1] for row in cur.fetchall()]


def _exportable_columns(columns: list[str]) -> list[str]:
    return [column for column in columns if column != 'row_id']


def _normalize_dms_output_row(
    item: dict[str, Any],
    status_column: str = 'Process result',
) -> dict[str, Any]:
    normalized = dict(item)
    if status_column in normalized:
        normalized[status_column] = normalize_dms_status(normalized.get(status_column))
    return normalized


def _can_manage_registro_geral_tools(profile: dict[str, Any] | None = None) -> bool:
    if profile is None:
        profile, _perms = get_profile_and_permissions()
    username = str(profile.get('username') or '').strip().casefold()
    return bool(profile.get('is_admin')) or username in {'0000000', 'admin'}


def _can_use_registro_geral_page(require_interact: bool = False) -> bool:
    profile, permissions = get_profile_and_permissions()
    return user_can_access(profile, permissions, 'banco-dados', 'Banco', 'Registro_Geral', require_interact)


def _can_access_dms_import() -> bool:
    profile, permissions = get_profile_and_permissions()
    if profile.get('is_admin'):
        return True
    return user_can_access(
        profile,
        permissions,
        'banco-dados',
        'Banco',
        'DMS Fornecedores',
        False,
    )


def _normalize_import_value(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.isoformat(sep=' ', timespec='seconds')
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.isoformat(timespec='seconds')
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _load_xlsx_rows(file_storage) -> tuple[list[str], list[list[Any]]]:
    filename = str(getattr(file_storage, 'filename', '') or '').lower()
    if not filename.endswith(('.xlsx', '.xlsm')):
        raise ValueError('Envie um arquivo Excel .xlsx ou .xlsm.')
    workbook = load_workbook(file_storage, data_only=True)
    worksheet = workbook.active
    rows = list(worksheet.iter_rows(values_only=True))
    if not rows:
        raise ValueError('Arquivo vazio.')
    headers = [str(value).strip() if value is not None else '' for value in rows[0]]
    data_rows = [list(row) for row in rows[1:] if any(cell not in (None, '') for cell in row)]
    return headers, data_rows


def _normalize_header(value: Any) -> str:
    return str(value or '').strip().casefold()


def _import_generic_table(conn: sqlite3.Connection, table_name: str, file_storage) -> dict[str, Any]:
    headers, data_rows = _load_xlsx_rows(file_storage)
    cur = conn.cursor()
    columns = _exportable_columns(_table_columns(cur, table_name))
    if not columns:
        raise ValueError('Tabela sem colunas importáveis.')

    exact_header_indexes = {header: index for index, header in enumerate(headers) if header}
    normalized_header_indexes: dict[str, int] = {}
    for index, header in enumerate(headers):
        key = _normalize_header(header)
        if key and key not in normalized_header_indexes:
            normalized_header_indexes[key] = index
        legado = coluna_db(header)  # planilha antiga com cabeçalho 'Part Number' -> coluna part_number
        if header and legado != str(header) and legado not in normalized_header_indexes:
            normalized_header_indexes[legado] = index

    column_indexes: dict[str, int] = {}
    for column in columns:
        if column in exact_header_indexes:
            column_indexes[column] = exact_header_indexes[column]
            continue
        normalized = _normalize_header(column)
        if normalized in normalized_header_indexes:
            column_indexes[column] = normalized_header_indexes[normalized]

    if not column_indexes:
        raise ValueError('Nenhuma coluna da planilha corresponde às colunas da tabela selecionada.')

    insert_columns = [column for column in columns if column in column_indexes]
    placeholders = ', '.join(['?'] * len(insert_columns))
    columns_sql = ', '.join(_quote_identifier(column) for column in insert_columns)
    inserted = 0
    skipped = 0

    for row in data_rows:
        values = []
        has_value = False
        for column in insert_columns:
            index = column_indexes[column]
            value = row[index] if index < len(row) else None
            if value not in (None, ''):
                has_value = True
            values.append(value)
        if not has_value:
            skipped += 1
            continue
        cur.execute(
            f'INSERT INTO {_quote_identifier(table_name)} ({columns_sql}) VALUES ({placeholders})',
            values,
        )
        inserted += 1

    conn.commit()
    return {
        'ok': True,
        'created': inserted,
        'skipped': skipped,
        'matched_columns': insert_columns,
    }

EXCLUDED_TABLE_PREFIXES = ('sqlite_',)


def _system_db_paths(*, DBFILES_DIR) -> dict[str, str]:
    result: dict[str, str] = {}
    if not os.path.isdir(DBFILES_DIR):
        return result
    for entry in os.scandir(DBFILES_DIR):
        if not entry.is_dir():
            continue
        db_path = os.path.join(entry.path, 'app.db')
        if os.path.isfile(db_path):
            result[entry.name] = db_path
    return result


def _connect_system_db(system_key: str, *, _system_db_paths) -> sqlite3.Connection:
    db_map = _system_db_paths()
    if system_key not in db_map:
        raise KeyError('Sistema não encontrado.')
    conn = sqlite3.connect(db_map[system_key])
    conn.row_factory = sqlite3.Row
    return conn


def _list_tables(system_key: str, *, LEGACY_AUDIT_IDMS_TABLE, _connect_system_db) -> list[dict[str, Any]]:
    conn = _connect_system_db(system_key)
    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name ASC")
        tables = []
        for row in cur.fetchall():
            table_name = row['name'] if isinstance(row, sqlite3.Row) else row[0]
            if any(table_name.startswith(prefix) for prefix in EXCLUDED_TABLE_PREFIXES):
                continue
            if system_key == 'banco_dados' and table_name == LEGACY_AUDIT_IDMS_TABLE:
                continue
            if _is_sensitive_table(system_key, table_name):
                continue
            try:
                cur.execute(f'SELECT COUNT(1) FROM "{table_name}"')
                total = int(cur.fetchone()[0] or 0)
            except Exception:
                total = 0
            tables.append({'name': table_name, 'count': total})
        return tables
    finally:
        conn.close()


def _validate_table(system_key: str, table_name: str, *, _list_tables) -> str:
    safe_system = _safe_identifier(system_key)
    safe_table = _safe_identifier(table_name)
    valid_tables = {item['name'] for item in _list_tables(safe_system)}
    if safe_table not in valid_tables:
        raise KeyError('Tabela não encontrada.')
    return safe_table


def _can_read_registro_geral_table(system_key: str, table_name: str, *, _is_audit_idms_supplier, get_profile_and_permissions, user_can_access) -> bool:
    if _can_use_registro_geral_page():
        return True
    # A página DMS Fornecedores lista suas tabelas pela mesma API.
    if _is_audit_idms_supplier(system_key, table_name):
        profile, permissions = get_profile_and_permissions()
        return user_can_access(profile, permissions, 'banco-dados', 'Banco', 'DMS Fornecedores', False)
    return False


def _import_audit_idms_supplier(conn: sqlite3.Connection, table_name: str, file_storage, *, DMS_SUPPLIER_TABLES) -> dict[str, Any]:
    config = DMS_SUPPLIER_TABLES.get(table_name)
    if not config:
        raise ValueError('Tabela DMS de fornecedor inválida.')
    headers, data_rows = _load_xlsx_rows(file_storage)
    cur = conn.cursor()
    columns = _exportable_columns(_table_columns(cur, table_name))
    valid_columns = [column for column in columns if column in config['columns']]
    labels = config.get('labels') or {}
    columns_by_header = {_normalize_header(column): column for column in valid_columns}
    # cabeçalho da planilha IDMS (rótulo) -> coluna real; o texto exato cobre os cabeçalhos em chinês
    columns_by_header.update({_normalize_header(labels[column]): column for column in valid_columns if column in labels})
    columns_by_label = {labels[column].strip(): column for column in valid_columns if column in labels}
    unique_column = config['unique_column']
    header_indexes: dict[str, int] = {}
    for index, header in enumerate(headers):
        column = columns_by_label.get(str(header or '').strip()) or columns_by_header.get(_normalize_header(header))
        if column and column not in header_indexes:
            header_indexes[column] = index
    if unique_column not in header_indexes:
        raise ValueError(f'A planilha precisa conter a coluna {labels.get(unique_column, unique_column)}.')

    incoming_by_key: dict[str, dict[str, str]] = {}
    skipped = 0
    for row in data_rows:
        key_index = header_indexes[unique_column]
        unique_value = _normalize_import_value(row[key_index] if key_index < len(row) else None)
        if not unique_value:
            skipped += 1
            continue
        payload = {
            column: _normalize_import_value(row[index] if index < len(row) else None)
            for column, index in header_indexes.items()
        }
        if unique_value in incoming_by_key:
            skipped += 1
        incoming_by_key[unique_value] = payload

    conn.execute('BEGIN IMMEDIATE')
    selected_columns_sql = ', '.join(_quote_identifier(column) for column in valid_columns)
    cur.execute(
        f'SELECT rowid AS "_row_id", {selected_columns_sql} '
        f'FROM {_quote_identifier(table_name)} '
        f'WHERE TRIM(COALESCE({_quote_identifier(unique_column)}, "")) <> ""'
    )
    existing_by_key: dict[str, dict[str, Any]] = {}
    for existing_row in cur.fetchall():
        key = _normalize_import_value(existing_row[unique_column])
        if key:
            existing_by_key[key] = dict(existing_row)

    inserted = 0
    updated = 0
    unchanged = 0
    import_columns = [column for column in valid_columns if column in header_indexes]
    for unique_value, payload in incoming_by_key.items():
        existing = existing_by_key.get(unique_value)
        if existing is None:
            placeholders = ', '.join(['?'] * len(import_columns))
            cur.execute(
                f'INSERT INTO {_quote_identifier(table_name)} '
                f'({", ".join(_quote_identifier(column) for column in import_columns)}) '
                f'VALUES ({placeholders})',
                [payload[column] for column in import_columns],
            )
            inserted += 1
            continue

        changed_columns = [
            column
            for column in import_columns
            if _normalize_import_value(existing.get(column)) != payload[column]
        ]
        if not changed_columns:
            unchanged += 1
            continue
        assignments = ', '.join(f'{_quote_identifier(column)} = ?' for column in changed_columns)
        cur.execute(
            f'UPDATE {_quote_identifier(table_name)} SET {assignments} WHERE rowid = ?',
            [payload[column] for column in changed_columns] + [int(existing['_row_id'])],
        )
        updated += 1

    conn.commit()
    return {
        'ok': True,
        'received': len(data_rows),
        'created': inserted,
        'updated': updated,
        'unchanged': unchanged,
        'skipped': skipped,
        'matched_by': unique_column,
        'matched_columns': import_columns,
    }
