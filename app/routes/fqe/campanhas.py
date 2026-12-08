"""FQE > Campanhas: cadastro (modelo/versão + lista de VINs + problema), lançamento por VIN e histórico.

Substitui a página única SQE > Registros > Campanhas. A tabela antiga (`bd_campanhas_reparo_inspecao`, banco SQE)
é preservada sem alterações; seus IDs continuam reservados na numeração CAM-XXX-YY.
"""
from __future__ import annotations

from typing import Any

from flask import jsonify, render_template, request, session

from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.routes.fqe.estoque_cbu import _query_catalog, _vehicle_image
from app.timezone_utils import brasilia_now


from app.schema.schema_fqe import CAMPAIGNS_TABLE, LAUNCHES_TABLE, VINS_TABLE  # noqa: F401 (usados pelos testes)
from app.services.fqe.campanhas import (
    LEGACY_TABLE,  # noqa: F401 (usado pelos testes)
    parse_vins,  # noqa: F401 (usado pelos testes)
    _display_datetime,
    _match_vin,
    _text,
    _valid_campaign_id,
    ensure_schema,
)
from app.services.fqe import campanhas as _servico
from app.services.fqe import campanhas_acoes as _acoes
from app.services.fqe.campanhas_acoes import PENDING
from app.web import responder


def _error(message: str, status: int = 400, **extra):
    return jsonify({'ok': False, 'error': message, **extra}), status


def _catalog_versions(carro: str) -> list[str]:
    return [item['nome'] for item in _query_catalog({'carro': carro}).get('modelos', [])]


def _campaign_summaries(conn, campaign_id: str | None = None) -> list[dict[str, Any]]:
    return _servico._campaign_summaries(conn, campaign_id, _vehicle_image=_vehicle_image)


# ----- Páginas -----

def _page(template: str, page_title: str):
    ensure_schema()
    return render_template(f'fqe/campanhas/{template}', system_name='fqe', page_title=page_title)


@bp.get('/fqe/campanhas/cadastrar')
@login_required
def fqe_campanhas_cadastrar():
    return _page('cadastrar.html', 'Cadastrar Campanhas')


@bp.get('/fqe/campanhas/lancar')
@login_required
def fqe_campanhas_lancar():
    return _page('lancar.html', 'Lançar Dados')


@bp.get('/fqe/campanhas/historico')
@login_required
def fqe_campanhas_historico():
    return _page('historico.html', 'Verificar Campanhas/Histórico')


# ----- API -----

@bp.get('/fqe/campanhas/catalogo')
@login_required
def fqe_campanhas_catalogo():
    catalog = _query_catalog({'carro': _text(request.args.get('carro'))})
    return jsonify({'ok': True, 'veiculos': catalog.get('veiculos', []), 'modelos': catalog.get('modelos', [])})


@bp.post('/fqe/campanhas')
@login_required
def fqe_campanhas_criar():
    return responder(*_acoes.criar(
        request.get_json(silent=True) or {},
        get_conn=get_conn, ensure_schema=ensure_schema, agora=brasilia_now,
        usuario=session.get('username', ''), catalogo_versoes=_catalog_versions))


@bp.get('/fqe/campanhas/lista')
@login_required
def fqe_campanhas_lista():
    ensure_schema()
    conn = get_conn('fqe')
    try:
        campaigns = _campaign_summaries(conn)
    finally:
        conn.close()
    return jsonify({'ok': True, 'campaigns': campaigns})


@bp.get('/fqe/campanhas/<campaign_id>/vins')
@login_required
def fqe_campanhas_vins(campaign_id: str):
    return responder(*_acoes.listar_vins(
        campaign_id, request.args,
        get_conn=get_conn, ensure_schema=ensure_schema, resumos=_campaign_summaries))


@bp.get('/fqe/campanhas/<campaign_id>/consultar')
@login_required
def fqe_campanhas_consultar(campaign_id: str):
    """Confere se o VIN pertence à campanha e mostra o resultado já lançado (sem gravar)."""
    if not _valid_campaign_id(campaign_id):
        return _error('Campanha não encontrada.', 404)
    ensure_schema()
    conn = get_conn('fqe')
    try:
        if not _campaign_summaries(conn, campaign_id):
            return _error('Campanha não encontrada.', 404)
        row, message = _match_vin(conn, campaign_id, _text(request.args.get('vin')))
    finally:
        conn.close()
    if not row:
        return _error(message, 404, in_campaign=False)
    return jsonify({
        'ok': True, 'in_campaign': True, 'vin': row['vin'],
        'resultado': row['resultado'] or PENDING, 'observacao': row['observacao'] or '',
        'lancado_em_display': _display_datetime(row['lancado_em']) if row['lancado_em'] else '-',
        'lancado_por': row['lancado_por'] or '',
    })


@bp.post('/fqe/campanhas/<campaign_id>/lancamentos')
@login_required
def fqe_campanhas_lancar_vin(campaign_id: str):
    return responder(*_acoes.lancar_vin(
        campaign_id, request.get_json(silent=True) or {},
        get_conn=get_conn, ensure_schema=ensure_schema, agora=brasilia_now,
        usuario=session.get('username', ''), resumos=_campaign_summaries))
