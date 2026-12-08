"""Lançamento › Rotas: início e encerramento das atividades em bd_rotas_atividades_sqe."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from flask import jsonify, request, session

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import (
    SQE_ROTAS_ATIVIDADES_TABLE,
    SQE_ROTAS_REGISTRO_TABLE,
    get_conn,
    init_sqe_rotas,
)
from app.routes import bp, login_required
from app.routes.sqe.registros.lancamento import _current_colaborador
from app.timezone_utils import brasilia_now
from app.turnos import turno_from_datetime_text
from app.services.sqe.registros.rotas_atividades import (
    DATETIME_FORMAT,
    _hours_between,
    _in_progress,
    _quantity,
    _text,
)
from app.services.sqe.registros import rotas_atividades as _servico
from app.services.sqe.registros.rotas_atividades import (
    AUTO_CLOSE_HOURS,
    AUTO_CLOSE_STATUS,
)
from app.services.sqe.registros import rotas_atividades as _servico_rotas_atividades
from app.web import responder


SYSTEM_KEY = 'sqe'
MENU_NAME = 'Registros'
PAGE_NAME = 'Lançamento'
STATUS_OPTIONS = ('OK', 'NG')
OBSERVACAO_MAX_LENGTH = 2000
# Rota esquecida aberta: encerrada sozinha com data_fim = início + AUTO_CLOSE_HOURS.
AUTO_CLOSE_NOTE = f'Encerrada automaticamente após {AUTO_CLOSE_HOURS} horas em aberto.'


def close_expired_activities(conn, now: datetime | None = None) -> list[dict[str, Any]]:
    return _servico.close_expired_activities(
        conn,
        now,
        AUTO_CLOSE_NOTE=AUTO_CLOSE_NOTE,
        brasilia_now=brasilia_now)


def _access_guard(*, interact: bool = False):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, interact):
        return None
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


def _current_user() -> str:
    return _text(session.get('username'))


@bp.get('/sqe/registros/lancamento/rotas')
@login_required
def sq_registros_lancamento_rotas_data():
    guard = _access_guard()
    if guard:
        return guard
    corpo, status = _servico_rotas_atividades.lancamento_rotas_data(
        DATETIME_FORMAT=DATETIME_FORMAT,
        SQE_ROTAS_REGISTRO_TABLE=SQE_ROTAS_REGISTRO_TABLE,
        STATUS_OPTIONS=STATUS_OPTIONS,
        _current_user=_current_user,
        _in_progress=_in_progress,
        brasilia_now=brasilia_now,
        close_expired_activities=close_expired_activities,
        get_conn=get_conn,
        init_sqe_rotas=init_sqe_rotas)
    return responder(corpo, status)


@bp.post('/sqe/registros/lancamento/rotas/iniciar')
@login_required
def sq_registros_lancamento_rotas_start():
    guard = _access_guard(interact=True)
    if guard:
        return guard
    corpo, status = _servico_rotas_atividades.lancamento_rotas_start(
        corpo_json=request.get_json(silent=True),
        DATETIME_FORMAT=DATETIME_FORMAT,
        SQE_ROTAS_ATIVIDADES_TABLE=SQE_ROTAS_ATIVIDADES_TABLE,
        SQE_ROTAS_REGISTRO_TABLE=SQE_ROTAS_REGISTRO_TABLE,
        _current_colaborador=_current_colaborador,
        _current_user=_current_user,
        _text=_text,
        brasilia_now=brasilia_now,
        close_expired_activities=close_expired_activities,
        get_conn=get_conn,
        init_sqe_rotas=init_sqe_rotas,
        turno_from_datetime_text=turno_from_datetime_text)
    return responder(corpo, status)


@bp.post('/sqe/registros/lancamento/rotas/<int:activity_id>/encerrar')
@login_required
def sq_registros_lancamento_rotas_finish(activity_id: int):
    guard = _access_guard(interact=True)
    if guard:
        return guard
    corpo, status = _servico_rotas_atividades.lancamento_rotas_finish(
        activity_id,
        corpo_json=request.get_json(silent=True),
        AUTO_CLOSE_HOURS=AUTO_CLOSE_HOURS,
        AUTO_CLOSE_STATUS=AUTO_CLOSE_STATUS,
        DATETIME_FORMAT=DATETIME_FORMAT,
        OBSERVACAO_MAX_LENGTH=OBSERVACAO_MAX_LENGTH,
        SQE_ROTAS_ATIVIDADES_TABLE=SQE_ROTAS_ATIVIDADES_TABLE,
        STATUS_OPTIONS=STATUS_OPTIONS,
        _current_user=_current_user,
        _hours_between=_hours_between,
        _quantity=_quantity,
        _text=_text,
        brasilia_now=brasilia_now,
        close_expired_activities=close_expired_activities,
        get_conn=get_conn,
        init_sqe_rotas=init_sqe_rotas)
    return responder(corpo, status)
