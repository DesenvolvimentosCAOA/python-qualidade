from __future__ import annotations


from flask import render_template, request, session

from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.services.financeiro import custos_nao_qualidade as _servico
from app.web import responder


from app.services.financeiro.custos_nao_qualidade import _clean_text, _ensure_schema
@bp.get('/financeiro/custos-nao-qualidade/retrabalho-inspecao')
@login_required
def financeiro_custos_retrabalho_inspecao():
    _ensure_schema()
    return render_template(
        'financeiro/custos_retrabalho_inspecao.html',
        system_name='financeiro',
    )


@bp.get('/financeiro/custos-nao-qualidade/retrabalho-inspecao/data')
@login_required
def financeiro_custos_retrabalho_inspecao_data():
    return responder(*_servico.dados_retrabalho(request.args, get_conn=get_conn))


@bp.put('/financeiro/custos-nao-qualidade/retrabalho-inspecao/dollar-rate')
@login_required
def financeiro_custos_retrabalho_inspecao_dollar_rate():
    return responder(*_servico.salvar_cotacao(
        request.get_json(silent=True) or {}, _clean_text(session.get('username') or session.get('user_id')),
        get_conn=get_conn))


@bp.put('/financeiro/custos-nao-qualidade/retrabalho-inspecao/standard-cost')
@login_required
def financeiro_custos_retrabalho_inspecao_standard_cost():
    return responder(*_servico.salvar_custo_padrao(
        request.get_json(silent=True) or {}, _clean_text(session.get('username') or session.get('user_id')),
        get_conn=get_conn))
