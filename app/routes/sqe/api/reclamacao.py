from flask import request
from app.routes import bp, login_required
from app.db_sqlite import get_conn, init_sqe
from app.common.bancos import uma_vez_por_banco
from app.services.sqe import api_reclamacao as _servico
from app.web import responder


def _conn():
    uma_vez_por_banco('api_reclamacao', 'sqe', init_sqe)
    return get_conn('sqe')


@bp.route('/api/sqe/reclamacao/<string:external_id>')
@login_required
def api_get_reclamacao_by_external_id(external_id):
    return responder(*_servico.buscar_por_external_id(external_id, get_conn=_conn))


@bp.route('/api/sqe/reclamacao/int/<int:rid>')
@login_required
def api_get_reclamacao_by_id(rid):
    return responder(*_servico.buscar_por_id(rid, get_conn=_conn))


@bp.route('/api/sqe/reclamacoes')
@login_required
def api_list_reclamacoes():
    args = request.args
    return responder(*_servico.listar(args.get('q', ''), args.get('page'), args.get('per_page'), get_conn=_conn))


@bp.route('/api/sqe/reclamacao', methods=['POST'])
@login_required
def api_create_reclamacao():
    return responder(*_servico.criar(request.get_json(silent=True) or {}, get_conn=_conn))


@bp.route('/api/sqe/reclamacao/<int:rid>', methods=['PUT'])
@login_required
def api_update_reclamacao(rid):
    return responder(*_servico.atualizar(rid, request.get_json(silent=True) or {}, get_conn=_conn))


@bp.route('/api/sqe/reclamacao/<int:rid>', methods=['DELETE'])
@login_required
def api_delete_reclamacao(rid):
    return responder(*_servico.excluir(rid, get_conn=_conn))
