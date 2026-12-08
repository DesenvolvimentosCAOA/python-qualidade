"""SQE > Sub-Partes: solicitacoes.

Parte do pacote app.routes.sqe.subpartes (dividido do antigo subpartes.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
import re
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp
from flask import flash, jsonify, redirect, request, session, url_for
from .base import PEDIDO_STATUS_ALLOWED, PEDIDO_STATUS_MANUAL, PEDIDO_STATUS_OPEN, TABELA_SUBPARTES_ESTOQUE, TABELA_SUBPARTES_PEDIDOS, _can_manage_pedidos, _can_view_all_pedidos, _component_photo_url, _context, _get_conn, _normalize_text, _pedido_history_append, _quote_identifier, _reserva_join, _reserved_qty, _safe_int, _status_list_sql, _stock_qty, _wants_json, ensure_bd_subpartes_tables
from .estoque import ESTOQUE_GROUP_COLUMNS, _subpartes_estoque_where
from .subcomponentes import _subpartes_facets
from app.services.sqe.subpartes import solicitacoes as _servico_solicitacoes
from app.web import responder

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


@bp.get('/sqe/sub-partes/solicitar')
@login_required
def sq_subpartes_solicitar():
    profile, _perms = _pkg.get_profile_and_permissions()
    initial_view = 'pedidos' if _normalize_text(request.args.get('view')) == 'pedidos' else 'solicitar'
    return _pkg.render_template(
        'sqe/subpartes/solicitar.html',
        **_context('Solicitar'),
        initial_view=initial_view,
        initial_q=_normalize_text(request.args.get('q_stock') or request.args.get('q')),
        pedidos_status_allowed=sorted(PEDIDO_STATUS_ALLOWED),
        can_open_pedidos_page=_can_view_all_pedidos(profile),
    )


@bp.get('/sqe/sub-partes/solicitar/estoque')
@login_required
def sq_subpartes_solicitar_estoque():
    """Estoque disponível para solicitação, por sub-parte, com o volume já pedido e ainda em aberto."""
    corpo, status = _servico_solicitacoes.solicitar_estoque(
        args=request.args,
        ESTOQUE_GROUP_COLUMNS=ESTOQUE_GROUP_COLUMNS,
        _alias_estoque_where=_alias_estoque_where,
        _component_photo_url=_component_photo_url,
        _get_conn=_get_conn,
        _subpartes_facets=_subpartes_facets,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


def _alias_estoque_where(where_sql: str) -> str:
    """Prefixa as colunas do filtro de estoque com o alias 'e' (consultas com JOIN)."""
    for column in ('part_number', 'part_name', 'sub_number', 'sub_name', 'modelo', 'marca', 'endereco', 'qtd'):
        where_sql = re.sub(rf'(?<![\w.]){column}(?!\w)', f'e.{column}', where_sql)
    return where_sql


@bp.post('/sqe/sub-partes/solicitar/pedido')
@login_required
def sq_subpartes_solicitar_pedido():
    """Abre um pedido. Responde JSON para a tela atual e redirect + flash para formulários antigos."""
    ensure_bd_subpartes_tables()
    payload = request.get_json(silent=True) if request.is_json else None
    payload = payload or request.form or {}
    def respond(ok: bool, message: str, status: int = 200, view: str = 'solicitar', **extra):
        if _wants_json():
            return jsonify({'ok': ok, ('message' if ok else 'error'): message, **extra}), status
        flash(message, 'success' if ok else 'warning')
        return redirect(url_for('main.sq_subpartes_solicitar', view=view))
    return _servico_solicitacoes.solicitar_pedido(
        _get_conn=_get_conn,
        _session_colaborador_label=_pkg._session_colaborador_label,
        payload=payload,
        respond=respond,
        session=session)


@bp.get('/sqe/sub-partes/pedidos')
@login_required
def sq_subpartes_pedidos():
    profile, _perms = _pkg.get_profile_and_permissions()
    initial_status = _normalize_text(request.args.get('status')).upper()
    return _pkg.render_template(
        'sqe/subpartes/pedidos.html',
        **_context('Pedidos'),
        initial_q=_normalize_text(request.args.get('q')),
        initial_status=initial_status if initial_status in PEDIDO_STATUS_ALLOWED else '',
    )


@bp.get('/sqe/sub-partes/pedidos/data')
@login_required
def sq_subpartes_pedidos_data():
    """Pedidos com paginação e contagem por status. 'escopo=todos' só para quem pode ver todos."""
    profile, _perms = _pkg.get_profile_and_permissions()
    corpo, status = _servico_solicitacoes.pedidos_data(
        args=request.args,
        PEDIDO_STATUS_ALLOWED=PEDIDO_STATUS_ALLOWED,
        PEDIDO_STATUS_OPEN=PEDIDO_STATUS_OPEN,
        _get_conn=_get_conn,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables,
        can_view_all=_can_view_all_pedidos(profile),
        can_manage=_can_manage_pedidos(profile),
        session=session)
    return responder(corpo, status)


@bp.post('/sqe/sub-partes/pedidos/<int:pedido_id>/status')
@login_required
def sq_subpartes_pedidos_status(pedido_id: int):
    payload = (request.get_json(silent=True) if request.is_json else None) or request.form or {}
    def respond(ok: bool, message: str, status: int = 200, **extra):
        if _wants_json():
            return jsonify({'ok': ok, ('message' if ok else 'error'): message, **extra}), status
        flash(message, 'success' if ok else ('danger' if status == 403 else 'warning'))
        return redirect(url_for('main.sq_subpartes_pedidos'))
    profile, _perms = _pkg.get_profile_and_permissions()
    if not _can_manage_pedidos(profile):
        return respond(False, 'Você não tem permissão para atualizar o status dos pedidos.', 403)
    return _servico_solicitacoes.pedidos_status(
        pedido_id,
        PEDIDO_STATUS_MANUAL=PEDIDO_STATUS_MANUAL,
        PEDIDO_STATUS_OPEN=PEDIDO_STATUS_OPEN,
        _get_conn=_get_conn,
        _session_colaborador_label=_pkg._session_colaborador_label,
        payload=payload,
        respond=respond)
