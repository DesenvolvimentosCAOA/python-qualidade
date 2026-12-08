"""Lançamento › Atendimento a Linha e página Histórico - Atendimento a Linha (bd_atendimento_linha)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from flask import jsonify, render_template, request, session

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import SQE_ATENDIMENTO_LINHA_TABLE as TABLE_NAME, get_conn, init_sqe_atendimento_linha
from app.routes import bp, login_required
from app.routes.sqe.registros.lancamento import _current_colaborador
from app.timezone_utils import brasilia_now
from app.services.sqe.registros.atendimento_linha import (
    DATETIME_FORMAT,
    PREDIOS,
    RESULTADOS,
    _choice,
    _display_datetime,
    _parse_day,
    _text,
    validate_payload,
)
from app.services.sqe.registros import atendimento_linha as _servico
from app.services.sqe.registros.atendimento_linha import (
    HISTORY_DEFAULT_DAYS,
    HISTORY_ROW_LIMIT,
    COOLDOWN_SECONDS,
    DUPLICATE_WINDOW_MINUTES,
    _duplicate_guard,
)
from app.services.sqe.registros import atendimento_linha as _servico_atendimento_linha
from app.web import responder


SYSTEM_KEY = 'sqe'
MENU_NAME = 'Registros'
LAUNCH_PAGE = 'Lançamento'
HISTORY_PAGE = 'Histórico - Atendimento a Linha'


def _guard(page: str, *, interact: bool = False):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, page, interact):
        return None
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


@bp.get('/sqe/registros/lancamento/atendimento-linha')
@login_required
def sq_registros_atendimento_linha_form_data():
    guard = _guard(LAUNCH_PAGE)
    if guard:
        return guard
    now = brasilia_now()
    return jsonify({
        'ok': True,
        'colaborador': _current_colaborador(),
        'data': now.strftime(DATETIME_FORMAT),
        'data_display': now.strftime('%d/%m/%Y %H:%M'),
        'predios': list(PREDIOS),
        'resultados': list(RESULTADOS),
        'cooldown_segundos': COOLDOWN_SECONDS,
    })


@bp.post('/sqe/registros/lancamento/atendimento-linha')
@login_required
def sq_registros_atendimento_linha_create():
    guard = _guard(LAUNCH_PAGE, interact=True)
    if guard:
        return guard
    corpo, status = _servico_atendimento_linha.atendimento_linha_create(
        corpo_json=request.get_json(silent=True),
        DATETIME_FORMAT=DATETIME_FORMAT,
        TABLE_NAME=TABLE_NAME,
        _current_colaborador=_current_colaborador,
        _display_datetime=_display_datetime,
        _duplicate_guard=_duplicate_guard,
        _text=_text,
        brasilia_now=brasilia_now,
        get_conn=get_conn,
        init_sqe_atendimento_linha=init_sqe_atendimento_linha,
        session=session,
        validate_payload=validate_payload)
    return responder(corpo, status)


@bp.route('/sqe/registros/atendimento-linha/historico')
@login_required
def sq_registros_atendimento_linha_historico():
    return render_template(
        'sqe/registros/atendimento_linha_historico.html', system_name='sqe',
        predios=PREDIOS, resultados=RESULTADOS, default_days=HISTORY_DEFAULT_DAYS,
    )


def query_history(args) -> dict[str, Any]:
    return _servico.query_history(args, brasilia_now=brasilia_now, get_conn=get_conn)


@bp.get('/sqe/registros/atendimento-linha/historico/data')
@login_required
def sq_registros_atendimento_linha_historico_data():
    guard = _guard(HISTORY_PAGE)
    if guard:
        return guard
    return jsonify({'ok': True, **query_history(request.args)})
