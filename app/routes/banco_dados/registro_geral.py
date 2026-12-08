from __future__ import annotations

import sqlite3
from typing import Any

from flask import jsonify, render_template, request, send_file

from app.access_control import get_profile_and_permissions, user_can_access
from app.nav import SYSTEM_TITLES
from app.routes import bp, login_required
from .tabelas import (
    AUDIT_IDMS_TABLE,
    DMS_SUPPLIER_TABLES,
    LEGACY_AUDIT_IDMS_TABLE,
    ensure_audit_idms_table,
)
from app.services.banco_dados.registro_geral import (
    _can_access_dms_import,
    _can_manage_registro_geral_tools,
    _can_use_registro_geral_page,
    _import_generic_table,
    _normalize_dms_output_row,  # noqa: F401 (usado pelos testes)
)
from app import paths
from app.services.banco_dados import registro_geral as _servico
from app.services.banco_dados import registro_geral_linhas as _linhas
from app.web import responder


DBFILES_DIR = paths.DBFILES_DIR
def _system_db_paths() -> dict[str, str]:
    return _servico._system_db_paths(DBFILES_DIR=DBFILES_DIR)


def _connect_system_db(system_key: str) -> sqlite3.Connection:
    return _servico._connect_system_db(system_key, _system_db_paths=_system_db_paths)


def _list_tables(system_key: str) -> list[dict[str, Any]]:
    return _servico._list_tables(
        system_key,
        LEGACY_AUDIT_IDMS_TABLE=LEGACY_AUDIT_IDMS_TABLE,
        _connect_system_db=_connect_system_db)


def _validate_table(system_key: str, table_name: str) -> str:
    return _servico._validate_table(system_key, table_name, _list_tables=_list_tables)


def _is_audit_idms_chery(system_key: str, table_name: str) -> bool:
    return system_key == 'banco_dados' and table_name == AUDIT_IDMS_TABLE


def _is_audit_idms_supplier(system_key: str, table_name: str) -> bool:
    return system_key == 'banco_dados' and table_name in DMS_SUPPLIER_TABLES


def _require_registro_geral_tools_json():
    profile, _perms = get_profile_and_permissions()
    if _can_manage_registro_geral_tools(profile):
        return None
    return jsonify({'ok': False, 'error': 'Apenas usuários Administradores podem usar esta ação.'}), 403


def _can_read_registro_geral_table(system_key: str, table_name: str) -> bool:
    return _servico._can_read_registro_geral_table(
        system_key,
        table_name,
        _is_audit_idms_supplier=_is_audit_idms_supplier,
        get_profile_and_permissions=get_profile_and_permissions,
        user_can_access=user_can_access)


def _import_audit_idms_supplier(conn: sqlite3.Connection, table_name: str, file_storage) -> dict[str, Any]:
    return _servico._import_audit_idms_supplier(
        conn,
        table_name,
        file_storage,
        DMS_SUPPLIER_TABLES=DMS_SUPPLIER_TABLES)


def _import_audit_idms_chery(conn: sqlite3.Connection, table_name: str, file_storage) -> dict[str, Any]:
    return _import_audit_idms_supplier(conn, table_name, file_storage)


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
        unique_label=supplier_config['labels'].get(supplier_config['unique_column'], supplier_config['unique_column']),
        column_labels=supplier_config['labels'],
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
    corpo, status = _linhas.exportar(
        system_key, table_name,
        validar_tabela=_validate_table, conectar=_connect_system_db,
        eh_fornecedor_dms=_is_audit_idms_supplier, DMS_SUPPLIER_TABLES=DMS_SUPPLIER_TABLES)
    return send_file(**corpo) if status == 200 else responder(corpo, status)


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
    return responder(*_linhas.listar(
        system_key, table_name, request.args,
        validar_tabela=_validate_table, conectar=_connect_system_db,
        eh_fornecedor_dms=_is_audit_idms_supplier, DMS_SUPPLIER_TABLES=DMS_SUPPLIER_TABLES))


@bp.patch('/banco-dados/api/registro-geral/<string:system_key>/<string:table_name>/rows/<int:row_id>')
@login_required
def bd_registro_geral_update_row(system_key: str, table_name: str, row_id: int):
    if not _can_use_registro_geral_page(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    return responder(*_linhas.atualizar(
        system_key, table_name, row_id, request.get_json(silent=True) or {},
        validar_tabela=_validate_table, conectar=_connect_system_db))


@bp.delete('/banco-dados/api/registro-geral/<string:system_key>/<string:table_name>/rows/<int:row_id>')
@login_required
def bd_registro_geral_delete_row(system_key: str, table_name: str, row_id: int):
    guard = _require_registro_geral_tools_json()
    if guard is not None:
        return guard
    return responder(*_linhas.excluir(
        system_key, table_name, row_id,
        validar_tabela=_validate_table, conectar=_connect_system_db))


@bp.post('/banco-dados/api/registro-geral/<string:system_key>/<string:table_name>/rows/delete-bulk')
@login_required
def bd_registro_geral_delete_bulk(system_key: str, table_name: str):
    guard = _require_registro_geral_tools_json()
    if guard is not None:
        return guard
    return responder(*_linhas.excluir_em_lote(
        system_key, table_name, request.get_json(silent=True) or {},
        validar_tabela=_validate_table, conectar=_connect_system_db))


@bp.post('/banco-dados/api/registro-geral/<string:system_key>/<string:table_name>/rows/clear')
@login_required
def bd_registro_geral_clear_table(system_key: str, table_name: str):
    guard = _require_registro_geral_tools_json()
    if guard is not None:
        return guard
    return responder(*_linhas.limpar(
        system_key, table_name,
        validar_tabela=_validate_table, conectar=_connect_system_db))
