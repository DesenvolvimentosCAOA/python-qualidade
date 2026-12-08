"""SQE > Sub-Partes: movimentacoes.

Parte do pacote app.routes.sqe.subpartes (dividido do antigo subpartes.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp
from flask import jsonify, request, send_file
from io import BytesIO
from .base import (
    TABELA_SUBPARTES,
    TABELA_SUBPARTES_ESTOQUE,
    TABELA_SUBPARTES_MOVIMENTACAO,
    _brand_label,
    _component_photo_url,
    _get_conn,
    _insert_movimentacao,
    _is_basic_user,
    _key_sql,
    _normalize_brand_key,
    _normalize_text,
    _quote_identifier,
    _reserva_join,
    _reserved_qty,
    _safe_int,
    _stock_qty,
    ensure_bd_subpartes_tables,
)
from .estoque import _xlsx_datetime, _xlsx_text
from app.services.sqe.subpartes.movimentacoes import (
    _movimentacao_date_expr,
    _movimentacao_item,
    _movimentacao_select_columns,
    _movimentacao_where,
)
from app.common.excel import XLSX_MIMETYPE
from app.services.sqe.subpartes import movimentacoes as _servico_movimentacoes
from app.web import responder

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


@bp.get('/sqe/sub-partes/movimentacoes/subpartes')
@login_required
def sq_subpartes_movimentacoes_subpartes():
    corpo, status = _servico_movimentacoes.movimentacoes_subpartes(
        args=request.args,
        _component_photo_url=_component_photo_url,
        _get_conn=_get_conn,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


@bp.get('/sqe/sub-partes/movimentacoes/estoque')
@login_required
def sq_subpartes_movimentacoes_estoque_data():
    corpo, status = _servico_movimentacoes.movimentacoes_estoque_data(
        args=request.args,
        _component_photo_url=_component_photo_url,
        _get_conn=_get_conn,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


@bp.post('/sqe/sub-partes/movimentacoes/entrada')
@login_required
def sq_subpartes_movimentacoes_entrada():
    corpo, status = _servico_movimentacoes.movimentacoes_entrada(
        corpo_json=request.get_json(silent=True),
        _get_conn=_get_conn,
        _session_colaborador_label=_pkg._session_colaborador_label,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


@bp.post('/sqe/sub-partes/movimentacoes/saida')
@login_required
def sq_subpartes_movimentacoes_saida():
    if _is_basic_user():
        return jsonify({'ok': False, 'error': 'Usuário de nível básico não pode registrar saída.'}), 403
    corpo, status = _servico_movimentacoes.movimentacoes_saida(
        corpo_json=request.get_json(silent=True),
        _get_conn=_get_conn,
        _session_colaborador_label=_pkg._session_colaborador_label,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


@bp.get('/sqe/sub-partes/movimentacoes/historico')
@login_required
def sq_subpartes_movimentacoes_historico():
    if _is_basic_user():
        return jsonify({'ok': False, 'error': 'Usuário de nível básico não pode acessar histórico.'}), 403
    corpo, status = _servico_movimentacoes.movimentacoes_historico(
        args=request.args,
        _colaborador_labels=_colaborador_labels,
        _get_conn=_get_conn,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


def _colaborador_labels(values) -> dict[str, str]:
    """Matrícula -> 'matrícula - nome' para exibição; sem cadastro, a tela mostra o valor gravado."""
    originals = {_normalize_text(value) for value in values if _normalize_text(value).isdigit()}
    try:
        from app.routes.usuarios.bd_usuarios import get_colaborador_labels

        labels = get_colaborador_labels(originals)
    except Exception:
        return {}
    # A matrícula pode estar gravada com zeros à esquerda ('0118892'); o cadastro guarda o número.
    return {value: labels[str(int(value))] for value in originals if str(int(value)) in labels}


@bp.get('/sqe/sub-partes/movimentacoes/historico/exportar')
@login_required
def sq_subpartes_movimentacoes_historico_exportar():
    """Histórico completo do filtro atual (sem paginação), para nível acima de básico."""
    if _is_basic_user():
        return jsonify({'ok': False, 'error': 'Usuário de nível básico não pode acessar histórico.'}), 403
    corpo, status = _servico_movimentacoes.movimentacoes_historico_exportar(
        args=request.args,
        _colaborador_labels=_colaborador_labels,
        _get_conn=_get_conn,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return send_file(**corpo) if status == 200 else responder(corpo, status)
