from __future__ import annotations

from typing import Any

from flask import jsonify, render_template, request, session

from app.db_sqlite import get_conn, init_fqe
from app.routes import bp, login_required
from app.timezone_utils import brasilia_date, brasilia_now, brasilia_timestamp
from app.common.text import cell_text as _text
from app.services.fqe.estoque_cbu import _vehicle_image  # noqa: F401 (usado por fqe/campanhas)
from app.services.fqe import estoque_cbu as _servico
from app.services.fqe import estoque_cbu_acoes as _acoes
from app.services.fqe.estoque_cbu_acoes import EXIT_REASONS
from app.web import responder


def _query_catalog(args) -> dict[str, Any]:
    return _servico._query_catalog(args, get_conn=get_conn)


def _query_stock(args) -> dict[str, Any]:
    return _servico._query_stock(args, get_conn=get_conn)


def _query_movements(args) -> dict[str, Any]:
    return _servico._query_movements(args, get_conn=get_conn)


@bp.get('/fqe/estoque-cbu')
@login_required
def fqe_estoque_cbu():
    init_fqe()
    return render_template('fqe/estoque_cbu/estoque.html', system_name='fqe')


@bp.get('/fqe/estoque-cbu/data')
@login_required
def fqe_estoque_cbu_data():
    try:
        return jsonify({'ok': True, **_query_stock(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/estoque-cbu/catalogo')
@login_required
def fqe_estoque_cbu_catalogo():
    try:
        return jsonify({'ok': True, **_query_catalog(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/estoque-cbu/movimentacoes')
@login_required
def fqe_estoque_cbu_movimentacoes():
    try:
        return jsonify({'ok': True, **_query_movements(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/estoque-cbu/historico/<id_cbu>')
@login_required
def fqe_estoque_cbu_historico(id_cbu: str):
    return responder(*_acoes.historico(id_cbu, get_conn=get_conn, garantir_schema=init_fqe))


@bp.get('/fqe/estoque-cbu/entrada')
@login_required
def fqe_estoque_cbu_entrada():
    init_fqe()
    return render_template('fqe/estoque_cbu/entrada.html', system_name='fqe')


@bp.post('/fqe/estoque-cbu/entrada')
@login_required
def fqe_estoque_cbu_entrada_salvar():
    return responder(*_acoes.registrar_entrada(
        request.get_json(silent=True) or request.form,
        get_conn=get_conn, garantir_schema=init_fqe, agora=brasilia_now, hoje=brasilia_date,
        timestamp=brasilia_timestamp, usuario=_text(session.get('username'))))


@bp.get('/fqe/estoque-cbu/saida')
@login_required
def fqe_estoque_cbu_saida():
    init_fqe()
    return render_template(
        'fqe/estoque_cbu/saida.html',
        system_name='fqe',
        exit_reasons=sorted(EXIT_REASONS),
    )


@bp.post('/fqe/estoque-cbu/saida')
@login_required
def fqe_estoque_cbu_saida_salvar():
    return responder(*_acoes.registrar_saida(
        request.get_json(silent=True) or request.form,
        get_conn=get_conn, garantir_schema=init_fqe,
        timestamp=brasilia_timestamp, usuario=_text(session.get('username'))))


@bp.get('/fqe/estoque-cbu/movimentacao')
@login_required
def fqe_estoque_cbu_movimentacao():
    init_fqe()
    return render_template('fqe/estoque_cbu/movimentacao.html', system_name='fqe')


@bp.post('/fqe/estoque-cbu/movimentar')
@login_required
def fqe_estoque_cbu_movimentar():
    return responder(*_acoes.movimentar(
        request.get_json(silent=True) or request.form,
        get_conn=get_conn, garantir_schema=init_fqe,
        timestamp=brasilia_timestamp, usuario=_text(session.get('username'))))


@bp.post('/fqe/estoque-cbu/reenderecar')
@login_required
def fqe_estoque_cbu_reenderecar():
    return responder(*_acoes.reenderecar(
        request.get_json(silent=True) or request.form,
        get_conn=get_conn, garantir_schema=init_fqe,
        timestamp=brasilia_timestamp, usuario=_text(session.get('username'))))
