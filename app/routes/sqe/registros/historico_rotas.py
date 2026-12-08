"""SQE › Registros › Histórico - Registro de Rotas: execuções de rotas (bd_rotas_atividades_sqe).

Antes era a aba "Registros de Rotas" do Cadastro - Rotas; a permissão agora é a desta página.
Consultar exige acesso à página; excluir um registro exige Interagir na página e perfil Administrador.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from flask import abort, jsonify, render_template, request

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import SQE_ROTAS_ATIVIDADES_TABLE, get_conn, init_sqe_rotas
from app.routes import bp, login_required
from app.routes.sqe.registros.cadastro_rotas import PREDIOS, _display_datetime, _iso_date_arg, _text
from app.routes.sqe.registros.rotas_atividades import AUTO_CLOSE_HOURS, close_expired_activities
from app.timezone_utils import brasilia_now
from app.services.sqe.registros import historico_rotas as _servico
from app.services.sqe.registros.historico_rotas import (
    MENU_NAME,
    PAGE_NAME,
    SYSTEM_KEY,
)
from app.services.sqe.registros import historico_rotas as _servico_historico_rotas
from app.web import responder


DEFAULT_DAYS = 30


def _access_guard(*, interact: bool = False):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, interact):
        return None
    if request.method == 'GET' and request.path.endswith('/historico-rotas'):
        abort(403)
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


def _permissions() -> dict[str, bool]:
    return _servico._permissions(
        get_profile_and_permissions=get_profile_and_permissions,
        user_can_access=user_can_access)


@bp.get('/sqe/registros/historico-rotas')
@login_required
def sq_registros_historico_rotas():
    guard = _access_guard()
    if guard:
        return guard
    init_sqe_rotas()
    return render_template(
        'sqe/registros/historico_rotas.html',
        system_name='sqe',
        predios=PREDIOS,
        auto_close_hours=AUTO_CLOSE_HOURS,
        default_days=DEFAULT_DAYS,
    )


@bp.get('/sqe/registros/historico-rotas/data')
@login_required
def sq_registros_historico_rotas_data():
    guard = _access_guard()
    if guard:
        return guard
    corpo, status = _servico_historico_rotas.historico_rotas_data(
        args=request.args,
        DEFAULT_DAYS=DEFAULT_DAYS,
        SQE_ROTAS_ATIVIDADES_TABLE=SQE_ROTAS_ATIVIDADES_TABLE,
        _display_datetime=_display_datetime,
        _iso_date_arg=_iso_date_arg,
        _permissions=_permissions,
        _text=_text,
        brasilia_now=brasilia_now,
        close_expired_activities=close_expired_activities,
        get_conn=get_conn,
        init_sqe_rotas=init_sqe_rotas)
    return responder(corpo, status)


@bp.delete('/sqe/registros/historico-rotas/<int:activity_id>')
@login_required
def sq_registros_historico_rotas_delete(activity_id: int):
    guard = _access_guard(interact=True)
    if guard:
        return guard
    corpo, status = _servico_historico_rotas.historico_rotas_delete(
        activity_id,
        SQE_ROTAS_ATIVIDADES_TABLE=SQE_ROTAS_ATIVIDADES_TABLE,
        _permissions=_permissions,
        get_conn=get_conn,
        init_sqe_rotas=init_sqe_rotas)
    return responder(corpo, status)
