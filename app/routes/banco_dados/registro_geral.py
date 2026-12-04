from __future__ import annotations

import os
import sqlite3
from datetime import date, datetime, time
from io import BytesIO
from typing import Any

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook, load_workbook

from app.access_control import get_profile_and_permissions, user_can_access
from app.dms_status import (
    DMS_AGREED_SOURCE_STATUSES,
    DMS_CHANGAN_AGREED_SOURCE_STATUSES,
    DMS_SENT_SOURCE_STATUSES,
    is_dms_agreed_status,
    is_dms_sent_status,
    normalize_dms_status,
)
from app.nav import SYSTEM_TITLES
from app.routes import bp, login_required
from .tabelas import (
    AUDIT_IDMS_TABLE,
    DMS_SUPPLIER_TABLES,
    LEGACY_AUDIT_IDMS_TABLE,
    ensure_audit_idms_table,
)


DBFILES_DIR = os.path.join(os.path.dirname(__file__), '../../../dbfiles')
EXCLUDED_TABLE_PREFIXES = ('sqlite_',)
# Credenciais, tokens e permissões nunca passam pelo editor genérico (auditoria 16/11/2026):
# antes qualquer conta lia hashes/tokens e editava Nivel_User/password_hash por aqui.
# Usuários e acessos são geridos somente em Usuários › Gestão.
SENSITIVE_TABLES = {
    'core': frozenset({
        '_usuarios_meta', 'global_acessos', 'nivel_acessos', 'password_reset_requests', 'password_resets',
        'setor_nivel_acessos', 'user', 'user_access_daily', 'user_sessions', 'users', 'usuario_acessos',
        'usuarios',
    }),
}


def _is_sensitive_table(system_key: str, table_name: str) -> bool:
    return str(table_name or '').casefold() in {
        name.casefold() for name in SENSITIVE_TABLES.get(str(system_key or ''), ())
    }


def _quote_identifier(value: str) -> str:
    return '"' + str(value or '').replace('"', '""') + '"'


def _system_db_paths() -> dict[str, str]:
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


def _connect_system_db(system_key: str) -> sqlite3.Connection:
    db_map = _system_db_paths()
    if system_key not in db_map:
        raise KeyError('Sistema não encontrado.')
    conn = sqlite3.connect(db_map[system_key])
    conn.row_factory = sqlite3.Row
    return conn


def _safe_identifier(value: str) -> str:
    text = str(value or '').strip()
    if not text:
        raise ValueError('Identificador vazio.')
    if not all(ch.isalnum() or ch == '_' for ch in text):
        raise ValueError('Identificador inválido.')
    return text


def _list_tables(system_key: str) -> list[dict[str, Any]]:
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


def _table_columns(cur: sqlite3.Cursor, table_name: str) -> list[str]:
    cur.execute(f'PRAGMA table_info("{table_name}")')
    return [row[1] for row in cur.fetchall()]


def _validate_table(system_key: str, table_name: str) -> str:
    safe_system = _safe_identifier(system_key)
    safe_table = _safe_identifier(table_name)
    valid_tables = {item['name'] for item in _list_tables(safe_system)}
    if safe_table not in valid_tables:
        raise KeyError('Tabela não encontrada.')
    return safe_table


def _exportable_columns(columns: list[str]) -> list[str]:
    return [column for column in columns if column != 'row_id']


def _is_audit_idms_chery(system_key: str, table_name: str) -> bool:
    return system_key == 'banco_dados' and table_name == AUDIT_IDMS_TABLE


def _is_audit_idms_supplier(system_key: str, table_name: str) -> bool:
    return system_key == 'banco_dados' and table_name in DMS_SUPPLIER_TABLES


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
    nivel = str(profile.get('nivel') or '').strip().casefold()
    username = str(profile.get('username') or '').strip().casefold()
    return bool(profile.get('is_admin')) or nivel == 'administrador' or username in {'0000000', 'admin'}


def _require_registro_geral_tools_json():
    profile, _perms = get_profile_and_permissions()
    if _can_manage_registro_geral_tools(profile):
        return None
    return jsonify({'ok': False, 'error': 'Apenas usuários Administradores podem usar esta ação.'}), 403


def _can_use_registro_geral_page(require_interact: bool = False) -> bool:
    profile, permissions = get_profile_and_permissions()
    return user_can_access(profile, permissions, 'banco-dados', 'Banco', 'Registro_Geral', require_interact)


def _can_read_registro_geral_table(system_key: str, table_name: str) -> bool:
    if _can_use_registro_geral_page():
        return True
    # A página DMS Fornecedores lista suas tabelas pela mesma API.
    if _is_audit_idms_supplier(system_key, table_name):
        profile, permissions = get_profile_and_permissions()
        return user_can_access(profile, permissions, 'banco-dados', 'Banco', 'DMS Fornecedores', False)
    return False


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


def _import_audit_idms_supplier(conn: sqlite3.Connection, table_name: str, file_storage) -> dict[str, Any]:
    config = DMS_SUPPLIER_TABLES.get(table_name)
    if not config:
        raise ValueError('Tabela DMS de fornecedor inválida.')
    headers, data_rows = _load_xlsx_rows(file_storage)
    cur = conn.cursor()
    columns = _exportable_columns(_table_columns(cur, table_name))
    valid_columns = [column for column in columns if column in config['columns']]
    columns_by_header = {_normalize_header(column): column for column in valid_columns}
    unique_column = config['unique_column']
    header_indexes: dict[str, int] = {}
    for index, header in enumerate(headers):
        column = columns_by_header.get(_normalize_header(header))
        if column and column not in header_indexes:
            header_indexes[column] = index
    if unique_column not in header_indexes:
        raise ValueError(f'A planilha precisa conter a coluna {unique_column}.')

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


def _import_audit_idms_chery(conn: sqlite3.Connection, table_name: str, file_storage) -> dict[str, Any]:
    return _import_audit_idms_supplier(conn, table_name, file_storage)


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


@bp.route('/banco-dados/registro-geral')
@login_required
def bd_registro_geral():
    ensure_audit_idms_table()
    profile, _perms = get_profile_and_permissions()
    return render_template(
        'banco_dados/registro_geral.html',
        system_name='banco-dados',
        is_admin=bool(profile.get('is_admin')),
        can_manage_tools=_can_manage_registro_geral_tools(profile),
    )


@bp.route('/banco-dados/dms-fornecedores')
@login_required
def bd_dms_fornecedores():
    ensure_audit_idms_table()
    profile, _perms = get_profile_and_permissions()
    supplier_key = str(request.args.get('supplier') or 'chery').strip().casefold()
    supplier_tables = {
        config['supplier']: (table_name, config)
        for table_name, config in DMS_SUPPLIER_TABLES.items()
    }
    table_name, supplier_config = supplier_tables.get(
        supplier_key,
        supplier_tables['chery'],
    )
    return render_template(
        'banco_dados/dms_fornecedores.html',
        system_name='banco-dados',
        table_name=table_name,
        system_key='banco_dados',
        supplier=supplier_config['supplier'],
        supplier_label=supplier_config['label'],
        unique_column=supplier_config['unique_column'],
        supplier_options=[
            {
                'key': config['supplier'],
                'label': config['label'],
                'active': table == table_name,
            }
            for table, config in DMS_SUPPLIER_TABLES.items()
        ],
        is_admin=bool(profile.get('is_admin')),
        can_import=_can_access_dms_import(),
    )


@bp.get('/banco-dados/api/registro-geral/catalog')
@login_required
def bd_registro_geral_catalog():
    if not _can_use_registro_geral_page():
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    ensure_audit_idms_table()
    db_map = _system_db_paths()
    systems = []
    for system_key in sorted(db_map.keys()):
        label = SYSTEM_TITLES.get(system_key, SYSTEM_TITLES.get(system_key.replace('_', '-'), system_key.replace('_', ' ').title()))
        systems.append({
            'system': system_key,
            'label': label,
            'tables': _list_tables(system_key),
        })
    return jsonify({'ok': True, 'systems': systems})


@bp.get('/banco-dados/api/registro-geral/<string:system_key>/<string:table_name>/export')
@login_required
def bd_registro_geral_export(system_key: str, table_name: str):
    guard = _require_registro_geral_tools_json()
    if guard is not None:
        return guard
    try:
        safe_table = _validate_table(system_key, table_name)
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError:
        return jsonify({'ok': False, 'error': 'Tabela inválida.'}), 400

    conn = _connect_system_db(system_key)
    try:
        cur = conn.cursor()
        columns = _exportable_columns(_table_columns(cur, safe_table))
        quoted_columns = ', '.join(_quote_identifier(column) for column in columns)
        cur.execute(f'SELECT {quoted_columns} FROM {_quote_identifier(safe_table)} ORDER BY rowid ASC')
        rows = cur.fetchall()
    finally:
        conn.close()

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = safe_table[:31] or 'Sheet1'
    worksheet.append(columns)
    for row in rows:
        worksheet.append([
            normalize_dms_status(row[column])
            if (
                _is_audit_idms_supplier(system_key, safe_table)
                and column == DMS_SUPPLIER_TABLES[safe_table]['status_column']
            )
            else row[column]
            for column in columns
        ])
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name=f'{safe_table}.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@bp.post('/banco-dados/api/registro-geral/<string:system_key>/<string:table_name>/import')
@login_required
def bd_registro_geral_import(system_key: str, table_name: str):
    is_dms_import = _is_audit_idms_supplier(system_key, table_name)
    if is_dms_import:
        ensure_audit_idms_table()
        if not _can_access_dms_import():
            return jsonify({'ok': False, 'error': 'Você não possui acesso ao upload de DMS Fornecedores.'}), 403
    else:
        guard = _require_registro_geral_tools_json()
        if guard is not None:
            return guard
    try:
        safe_table = _validate_table(system_key, table_name)
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError:
        return jsonify({'ok': False, 'error': 'Tabela inválida.'}), 400

    file_storage = request.files.get('file')
    if not file_storage:
        return jsonify({'ok': False, 'error': 'Arquivo nao enviado.'}), 400

    conn = _connect_system_db(system_key)
    try:
        if _is_audit_idms_supplier(system_key, safe_table):
            result = _import_audit_idms_supplier(conn, safe_table, file_storage)
        else:
            result = _import_generic_table(conn, safe_table, file_storage)
        return jsonify(result)
    except ValueError as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()


@bp.get('/banco-dados/api/registro-geral/<string:system_key>/<string:table_name>/rows')
@login_required
def bd_registro_geral_rows(system_key: str, table_name: str):
    if not _can_read_registro_geral_table(system_key, table_name):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    try:
        safe_table = _validate_table(system_key, table_name)
        limit = max(1, min(int(request.args.get('limit', 50) or 50), 200))
        offset = max(int(request.args.get('offset', 0) or 0), 0)
        query = (request.args.get('q') or '').strip()
    except ValueError:
        return jsonify({'ok': False, 'error': 'Parâmetros inválidos.'}), 400
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404

    conn = _connect_system_db(system_key)
    try:
        cur = conn.cursor()
        columns = _table_columns(cur, safe_table)
        where_sql = ''
        params: list[Any] = []
        if query:
            like = f'%{query}%'
            searchable = [f'CAST("{column}" AS TEXT) LIKE ?' for column in columns]
            if searchable:
                conditions = list(searchable)
                params = [like] * len(searchable)
                is_supplier_table = _is_audit_idms_supplier(system_key, safe_table)
                aliases = []
                if is_supplier_table and is_dms_agreed_status(query):
                    aliases = [
                        *DMS_AGREED_SOURCE_STATUSES,
                        *DMS_CHANGAN_AGREED_SOURCE_STATUSES,
                        'Agreed',
                    ]
                elif is_supplier_table and is_dms_sent_status(query):
                    aliases = [*DMS_SENT_SOURCE_STATUSES, 'Enviado']
                if aliases:
                    alias_placeholders = ', '.join('?' for _ in aliases)
                    status_column = DMS_SUPPLIER_TABLES[safe_table]['status_column']
                    conditions.append(
                        f'LOWER(TRIM(COALESCE({_quote_identifier(status_column)}, ""))) IN ({alias_placeholders})'
                    )
                    params.extend(value.casefold() for value in aliases)
                where_sql = 'WHERE ' + ' OR '.join(conditions)
        cur.execute(f'SELECT COUNT(1) FROM "{safe_table}" {where_sql}', params)
        total = int(cur.fetchone()[0] or 0)
        cur.execute(
            f'SELECT rowid AS _row_id, * FROM "{safe_table}" {where_sql} ORDER BY rowid DESC LIMIT ? OFFSET ?',
            params + [limit, offset],
        )
        items = [dict(row) for row in cur.fetchall()]
        if _is_audit_idms_supplier(system_key, safe_table):
            status_column = DMS_SUPPLIER_TABLES[safe_table]['status_column']
            items = [_normalize_dms_output_row(item, status_column) for item in items]
        return jsonify({
            'ok': True,
            'system': system_key,
            'table': safe_table,
            'columns': columns,
            'items': items,
            'total': total,
            'limit': limit,
            'offset': offset,
        })
    finally:
        conn.close()


@bp.patch('/banco-dados/api/registro-geral/<string:system_key>/<string:table_name>/rows/<int:row_id>')
@login_required
def bd_registro_geral_update_row(system_key: str, table_name: str, row_id: int):
    if not _can_use_registro_geral_page(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    try:
        safe_table = _validate_table(system_key, table_name)
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError:
        return jsonify({'ok': False, 'error': 'Tabela inválida.'}), 400

    data = request.get_json(silent=True) or {}
    conn = _connect_system_db(system_key)
    try:
        cur = conn.cursor()
        columns = _table_columns(cur, safe_table)
        fields = []
        params: list[Any] = []
        for key, value in data.items():
            if key in columns:
                fields.append(f'"{key}" = ?')
                params.append(value)
        if not fields:
            return jsonify({'ok': False, 'error': 'Nenhum campo válido para atualizar.'}), 400
        params.append(row_id)
        cur.execute(f'UPDATE "{safe_table}" SET {", ".join(fields)} WHERE rowid = ?', params)
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({'ok': False, 'error': 'Linha não encontrada.'}), 404
        return jsonify({'ok': True})
    finally:
        conn.close()


@bp.delete('/banco-dados/api/registro-geral/<string:system_key>/<string:table_name>/rows/<int:row_id>')
@login_required
def bd_registro_geral_delete_row(system_key: str, table_name: str, row_id: int):
    guard = _require_registro_geral_tools_json()
    if guard is not None:
        return guard
    try:
        safe_table = _validate_table(system_key, table_name)
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError:
        return jsonify({'ok': False, 'error': 'Tabela inválida.'}), 400

    conn = _connect_system_db(system_key)
    try:
        cur = conn.cursor()
        cur.execute(f'DELETE FROM "{safe_table}" WHERE rowid = ?', (row_id,))
        conn.commit()
        if cur.rowcount == 0:
            return jsonify({'ok': False, 'error': 'Linha não encontrada.'}), 404
        return jsonify({'ok': True})
    finally:
        conn.close()


@bp.post('/banco-dados/api/registro-geral/<string:system_key>/<string:table_name>/rows/delete-bulk')
@login_required
def bd_registro_geral_delete_bulk(system_key: str, table_name: str):
    guard = _require_registro_geral_tools_json()
    if guard is not None:
        return guard
    try:
        safe_table = _validate_table(system_key, table_name)
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError:
        return jsonify({'ok': False, 'error': 'Tabela inválida.'}), 400

    payload = request.get_json(silent=True) or {}
    raw_ids = payload.get('row_ids') or []
    row_ids = []
    for item in raw_ids:
        try:
            parsed = int(item)
        except Exception:
            continue
        if parsed > 0 and parsed not in row_ids:
            row_ids.append(parsed)
    if not row_ids:
        return jsonify({'ok': False, 'error': 'Nenhuma linha válida foi informada.'}), 400

    conn = _connect_system_db(system_key)
    try:
        cur = conn.cursor()
        placeholders = ','.join(['?'] * len(row_ids))
        cur.execute(f'DELETE FROM "{safe_table}" WHERE rowid IN ({placeholders})', row_ids)
        deleted = cur.rowcount
        conn.commit()
        return jsonify({'ok': True, 'deleted': deleted})
    finally:
        conn.close()


@bp.post('/banco-dados/api/registro-geral/<string:system_key>/<string:table_name>/rows/clear')
@login_required
def bd_registro_geral_clear_table(system_key: str, table_name: str):
    guard = _require_registro_geral_tools_json()
    if guard is not None:
        return guard
    try:
        safe_table = _validate_table(system_key, table_name)
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError:
        return jsonify({'ok': False, 'error': 'Tabela inválida.'}), 400

    conn = _connect_system_db(system_key)
    try:
        cur = conn.cursor()
        cur.execute(f'DELETE FROM {_quote_identifier(safe_table)}')
        deleted = cur.rowcount
        cur.execute('DELETE FROM sqlite_sequence WHERE name=?', (safe_table,))
        conn.commit()
        return jsonify({'ok': True, 'deleted': deleted})
    finally:
        conn.close()
