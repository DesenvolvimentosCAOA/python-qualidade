from __future__ import annotations

from datetime import datetime
from typing import Any

from flask import abort, jsonify, render_template, request

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import SQE_ROTAS_ATIVIDADES_TABLE, get_conn, init_sqe_rotas
from app.routes import bp, login_required
from app.job_carros_model import (
    get_job_process_availability,
    list_version_tables,
)
from app.routes.sqe.registros.amostrais import _job_identity_key, _matching_nc_job_rows
from app.routes.sqe.registros.lancamento import _current_colaborador
from app.routes.sqe.registros.rotas_atividades import DATETIME_FORMAT
from app.timezone_utils import brasilia_now
from app.services.sqe.registros.cadastro_rotas import (
    DESCRIPTION_MAX_LENGTH,
    PREDIOS,
    TABLE_NAME,
    _iso_date_arg,
    _modelo_label,
    _route_id_on_cursor,
    _table_parts,
    _text,
    _validated_details,
)
from app.services.sqe.registros import cadastro_rotas as _servico
from app.services.sqe.registros.cadastro_rotas import (
    MENU_NAME,
    PAGE_NAME,
    SYSTEM_KEY,
)
from app.services.sqe.registros import cadastro_rotas as _servico_cadastro_rotas
from app.web import responder


def _access_guard(*, interact: bool = False):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, interact):
        return None
    if request.method == 'GET' and request.path.endswith('/cadastro-rotas'):
        abort(403)
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


def _permissions() -> dict[str, bool]:
    return _servico._permissions(
        get_profile_and_permissions=get_profile_and_permissions,
        user_can_access=user_can_access)


def _display_datetime(value: Any) -> str:
    return _servico._display_datetime(value, DATETIME_FORMAT=DATETIME_FORMAT)


def _catalog() -> list[dict[str, Any]]:
    return _servico._catalog(
        get_job_process_availability=get_job_process_availability,
        list_version_tables=list_version_tables)


def _version_entry(table_name: str) -> dict[str, Any] | None:
    return _servico._version_entry(table_name, _catalog=_catalog)


def _version_parts(table_name: str) -> list[dict[str, Any]]:
    return _servico._version_parts(
        table_name,
        _job_identity_key=_job_identity_key,
        _matching_nc_job_rows=_matching_nc_job_rows,
        get_conn=get_conn,
        list_version_tables=list_version_tables)


def _routes() -> list[dict[str, Any]]:
    return _servico._routes(_display_datetime=_display_datetime, get_conn=get_conn)


@bp.get('/sqe/registros/cadastro-rotas')
@login_required
def sq_registros_cadastro_rotas():
    guard = _access_guard()
    if guard:
        return guard
    init_sqe_rotas()
    profile, permissions = get_profile_and_permissions()
    return render_template(
        'sqe/registros/cadastro_rotas.html',
        system_name='sqe',
        predios=PREDIOS,
        can_view_history=user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, 'Histórico - Registro de Rotas', False),
    )


@bp.get('/sqe/registros/cadastro-rotas/data')
@login_required
def sq_registros_cadastro_rotas_data():
    guard = _access_guard()
    if guard:
        return guard
    return jsonify({
        'ok': True,
        'routes': _routes(),
        'models': _catalog(),
        'predios': list(PREDIOS),
        'permissions': _permissions(),
    })


@bp.get('/sqe/registros/cadastro-rotas/pecas')
@login_required
def sq_registros_cadastro_rotas_pecas():
    guard = _access_guard()
    if guard:
        return guard
    table_name = _text(request.args.get('tabela'))
    if not _version_entry(table_name):
        return jsonify({'ok': False, 'error': 'Versão não encontrada ou indisponível.'}), 404
    return jsonify({'ok': True, 'items': _version_parts(table_name)})


@bp.post('/sqe/registros/cadastro-rotas')
@login_required
def sq_registros_cadastro_rotas_create():
    guard = _access_guard(interact=True)
    if guard:
        return guard
    corpo, status = _servico_cadastro_rotas.cadastro_rotas_create(
        corpo_json=request.get_json(silent=True),
        TABLE_NAME=TABLE_NAME,
        _job_identity_key=_job_identity_key,
        _route_id_on_cursor=_route_id_on_cursor,
        _text=_text,
        _validated_details=_validated_details,
        _version_entry=_version_entry,
        _version_parts=_version_parts,
        brasilia_now=brasilia_now,
        get_conn=get_conn,
        init_sqe_rotas=init_sqe_rotas)
    return responder(corpo, status)


@bp.put('/sqe/registros/cadastro-rotas/<string:route_id>')
@login_required
def sq_registros_cadastro_rotas_update(route_id: str):
    guard = _access_guard(interact=True)
    if guard:
        return guard
    corpo, status = _servico_cadastro_rotas.cadastro_rotas_update(
        route_id,
        corpo_json=request.get_json(silent=True),
        TABLE_NAME=TABLE_NAME,
        _text=_text,
        _validated_details=_validated_details,
        get_conn=get_conn,
        init_sqe_rotas=init_sqe_rotas)
    return responder(corpo, status)


@bp.post('/sqe/registros/cadastro-rotas/<string:route_id>/arquivar')
@login_required
def sq_registros_cadastro_rotas_archive(route_id: str):
    guard = _access_guard(interact=True)
    if guard:
        return guard
    corpo, status = _servico_cadastro_rotas.cadastro_rotas_archive(
        route_id,
        corpo_json=request.get_json(silent=True),
        DATETIME_FORMAT=DATETIME_FORMAT,
        TABLE_NAME=TABLE_NAME,
        _current_colaborador=_current_colaborador,
        _text=_text,
        brasilia_now=brasilia_now,
        get_conn=get_conn,
        init_sqe_rotas=init_sqe_rotas)
    return responder(corpo, status)


@bp.delete('/sqe/registros/cadastro-rotas/<string:route_id>')
@login_required
def sq_registros_cadastro_rotas_delete(route_id: str):
    guard = _access_guard(interact=True)
    if guard:
        return guard
    corpo, status = _servico_cadastro_rotas.cadastro_rotas_delete(
        route_id,
        TABLE_NAME=TABLE_NAME,
        _text=_text,
        get_conn=get_conn,
        init_sqe_rotas=init_sqe_rotas)
    return responder(corpo, status)
