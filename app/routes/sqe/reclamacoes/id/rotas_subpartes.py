"""SQE > Reclamações > ID: rotas_subpartes.

Parte do pacote app.routes.sqe.reclamacoes.id (dividido do antigo id.py; URLs e nomes de endpoint inalterados).
"""
from app.routes import bp, login_required
from app.services.sqe.reclamacoes.id import consulta_subpartes, registro_subparte
from flask import jsonify, request
from .base import _get_conn, _get_logged_user_colaborador, _get_logged_username
from .schema import _brand_code_from_text, _brand_key_from_text, _brand_label_from_key, _extract_seq_from_bqr, _next_subparte_bqr, ensure_id_subpartes_tables
from app.web import json_error


@bp.get('/sqe/reclamacoes/id/subpartes/list')
@login_required
def reclamacoes_id_subpartes_list():
    try:
        ensure_id_subpartes_tables()
        part_number = (request.args.get('part_number') or '').strip()
        brand_key = _brand_key_from_text(request.args.get('marca') or '')
        limit, offset = consulta_subpartes.limite_e_inicio(request.args.get('limit'), request.args.get('offset'))
        items, total = [], 0
        if part_number:
            items, total = consulta_subpartes.listar(
                part_number, marca=_brand_label_from_key(brand_key) if brand_key else '',
                busca=(request.args.get('q') or '').strip(), limite=limit, inicio=offset,
                connect=_get_conn, chave_da_marca=_brand_key_from_text)
        return jsonify({'ok': True, 'items': items, 'total': total, 'limit': limit, 'offset': offset})
    except Exception as e:
        return json_error(e, 500)


@bp.post('/sqe/reclamacoes/id/subpartes/submit')
@login_required
def reclamacoes_id_subpartes_submit():
    """Recebe a solicitação de sub-parte (regra em app/services/sqe/reclamacoes/id/registro_subparte.py)."""
    try:
        ensure_id_subpartes_tables()
        registro = registro_subparte.normalizar(request.get_json(silent=True) or {},
                                                codigo_da_marca=_brand_code_from_text)
        created_by = _get_logged_username()
        criado = registro_subparte.gravar(
            registro, created_by=created_by, colaborador=_get_logged_user_colaborador(created_by),
            connect=_get_conn, proximo_bqr=_next_subparte_bqr, sequencia_do_bqr=_extract_seq_from_bqr)
        return jsonify({'ok': True, **criado})
    except registro_subparte.SubparteInvalida as e:
        return json_error(e)
    except Exception as e:
        return json_error(e, 500)
