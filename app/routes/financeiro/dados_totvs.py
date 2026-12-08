from __future__ import annotations

from typing import Any

from flask import jsonify, render_template, request, send_file

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.web import responder
from app.common.text import clean_cell as _clean_text
from app.services.financeiro.dados_totvs import TABLES, _table_config
from app.services.financeiro import dados_totvs as _servico


SYSTEM_KEY = 'financeiro'
MENU_NAME = 'Dados'
PAGE_NAME = 'Dados Totvs'
def _access_guard(*, interact: bool = False):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, interact):
        return None
    message = 'Você não possui permissão para importar dados TOTVS.' if interact else 'Acesso não autorizado.'
    return jsonify({'ok': False, 'error': message}), 403


def _ensure_schema() -> None:
    _servico._ensure_schema(get_conn=get_conn)


def _import_workbook(file_storage, config: dict[str, Any]) -> dict[str, int]:
    return _servico._import_workbook(file_storage, config, get_conn=get_conn)


@bp.get('/financeiro/dados/totvs')
@login_required
def financeiro_dados_totvs():
    _ensure_schema()
    profile, permissions = get_profile_and_permissions()
    can_import = user_can_access(
        profile,
        permissions,
        SYSTEM_KEY,
        MENU_NAME,
        PAGE_NAME,
        True,
    )
    return render_template(
        'financeiro/dados_totvs.html',
        system_name=SYSTEM_KEY,
        can_import=can_import,
    )


@bp.get('/financeiro/dados/totvs/<string:table_key>/rows')
@login_required
def financeiro_dados_totvs_rows(table_key: str):
    guard = _access_guard()
    if guard is not None:
        return guard
    return responder(*_servico.listar_linhas(table_key, request.args, get_conn=get_conn))


@bp.post('/financeiro/dados/totvs/<string:table_key>/import')
@login_required
def financeiro_dados_totvs_import(table_key: str):
    guard = _access_guard(interact=True)
    if guard is not None:
        return guard
    try:
        config = _table_config(table_key)
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    file_storage = request.files.get('file')
    if not file_storage or not _clean_text(file_storage.filename):
        return jsonify({'ok': False, 'error': 'Selecione um arquivo XLSX.'}), 400
    if not file_storage.filename.lower().endswith(('.xlsx', '.xlsm')):
        return jsonify({'ok': False, 'error': 'Use um arquivo XLSX ou XLSM.'}), 400
    _ensure_schema()
    try:
        result = _import_workbook(file_storage, config)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception:
        return jsonify({'ok': False, 'error': 'Falha ao importar os dados TOTVS.'}), 500
    return jsonify({
        'ok': True,
        **result,
        'message': (
            f'Importação concluída: {result["inserted"]} novo(s), '
            f'{result["updated"]} atualizado(s) e {result["unchanged"]} idêntico(s).'
        ),
    })


@bp.get('/financeiro/dados/totvs/<string:table_key>/export')
@login_required
def financeiro_dados_totvs_export(table_key: str):
    guard = _access_guard()
    if guard is not None:
        return guard
    corpo, status = _servico.exportar(table_key, get_conn=get_conn)
    return send_file(**corpo) if status == 200 else responder(corpo, status)
