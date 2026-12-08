"""SQE > Sub-Partes: sc.

Parte do pacote app.routes.sqe.subpartes (dividido do antigo subpartes.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
import re
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp
from flask import redirect, request, url_for
from .base import PEDIDO_STATUS_RESERVA, TABELA_SUBPARTES, TABELA_SUBPARTES_ESTOQUE, TABELA_SUBPARTES_MOVIMENTACAO, TABELA_SUBPARTES_PEDIDOS, _component_photo_url, _context, _get_conn, _insert_movimentacao, _is_basic_user, _key_sql, _normalize_text, _pedido_history_append, _pedido_status_sql, _quote_identifier, _safe_int, _status_list_sql, ensure_bd_subpartes_tables
from .movimentacoes import _movimentacao_date_expr
from app.services.sqe.subpartes import sc as _servico_sc
from app.web import responder

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


@bp.get('/sqe/sub-partes/movimentacoes')
@login_required
def sq_subpartes_movimentacoes():
    """Endereço antigo (página única com abas): redireciona para a página SC equivalente."""
    targets = {
        'saida': 'main.sq_subpartes_sc_saida',
        'historico': 'main.sq_subpartes_sc_historico',
        'gestao': 'main.sq_subpartes_sc_gestao',
    }
    return redirect(url_for(targets.get(_normalize_text(request.args.get('aba')).lower(), 'main.sq_subpartes_sc_entradas')))


def _sc_page(mode: str, title: str, blocked_for_basic: bool):
    context = _context(title)
    blocked = blocked_for_basic and context.get('is_basic_user')
    return _pkg.render_template(
        'sqe/subpartes/sc_movimentacao.html', **context, sc_mode=mode, sc_title=title,
        sc_blocked=bool(blocked),
    )


@bp.get('/sqe/sub-partes/sc/entradas')
@login_required
def sq_subpartes_sc_entradas():
    return _sc_page('entrada', 'SC - Entradas', blocked_for_basic=False)


@bp.get('/sqe/sub-partes/sc/saida')
@login_required
def sq_subpartes_sc_saida():
    return _sc_page('saida', 'SC - Saída', blocked_for_basic=True)


@bp.get('/sqe/sub-partes/sc/historico')
@login_required
def sq_subpartes_sc_historico():
    return _sc_page('historico', 'SC - Histórico de Movimentação', blocked_for_basic=True)


@bp.get('/sqe/sub-partes/sc/gestao')
@login_required
def sq_subpartes_sc_gestao():
    return _sc_page('gestao', 'SC - Gestão de Movimentação', blocked_for_basic=True)


def _iso_date(value: object, default: str) -> str:
    text = _normalize_text(value)
    return text if re.fullmatch(r'\d{4}-\d{2}-\d{2}', text) else default


@bp.get('/sqe/sub-partes/sc/gestao/data')
@login_required
def sq_subpartes_sc_gestao_data():
    """Saldo x movimentos por sub-parte: reserva, período, conciliação e alertas (parado / crítico)."""
    corpo, status = _servico_sc.sc_gestao_data(
        args=request.args,
        _component_photo_url=_component_photo_url,
        _get_conn=_get_conn,
        _is_basic_user=_is_basic_user,
        _iso_date=_iso_date,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


@bp.get('/sqe/sub-partes/sc/gestao/pedidos')
@login_required
def sq_subpartes_sc_gestao_pedidos():
    """Pedidos aprovados com quantidade a entregar e os endereços com saldo da sub-parte."""
    corpo, status = _servico_sc.sc_gestao_pedidos(
        _component_photo_url=_component_photo_url,
        _get_conn=_get_conn,
        _is_basic_user=_is_basic_user,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


@bp.post('/sqe/sub-partes/sc/gestao/pedidos/<int:pedido_id>/atender')
@login_required
def sq_subpartes_sc_gestao_atender(pedido_id: int):
    """Saída vinculada ao pedido aprovado: baixa o endereço, registra a entrega e libera a reserva."""
    corpo, status = _servico_sc.sc_gestao_atender(
        pedido_id,
        corpo_json=request.get_json(silent=True),
        _get_conn=_get_conn,
        _is_basic_user=_is_basic_user,
        _session_colaborador_label=_pkg._session_colaborador_label,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)
