from flask import jsonify, render_template, request

from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.services.body_shop import retrabalho as _servico
from app.web import responder


from app.services.body_shop.retrabalho import (
    _activity_summary,
    _ensure_body_retrabalho_table,
    _list_retrabalho_items,
    _operational_brand_options,
)

ACTIVITY_OPTIONS = [
    'Retrabalho de solda',
    'Ajuste dimensional',
    'Acabamento',
    'Alinhamento',
    'Reparo de ponto',
    'Inspeção pós-retrabalho',
    'Outros',
]


@bp.route('/body-shop/retrabalho-linha')
@login_required
def body_shop_retrabalho_linha():
    _ensure_body_retrabalho_table()
    return render_template(
        'body_shop/retrabalho_linha.html',
        system_name='body-shop',
        brand_options=_operational_brand_options(),
    )


@bp.get('/body-shop/retrabalho-linha/atividades')
@login_required
def body_shop_retrabalho_linha_atividades():
    items = _list_retrabalho_items(
        marca=request.args.get('marca') or '',
        atividade=request.args.get('atividade') or '',
        q=request.args.get('q') or '',
    )
    return jsonify({'items': items, 'activities': _activity_summary(items)})


@bp.route('/body-shop/cadastro-retrabalho')
@login_required
def body_shop_cadastro_retrabalho():
    _ensure_body_retrabalho_table()
    return render_template(
        'body_shop/cadastro_retrabalho.html',
        system_name='body-shop',
        brand_options=_operational_brand_options(),
        activity_options=ACTIVITY_OPTIONS,
    )


@bp.get('/body-shop/cadastro-retrabalho/data')
@login_required
def body_shop_cadastro_retrabalho_data():
    items = _list_retrabalho_items(
        marca=request.args.get('marca') or '',
        q=request.args.get('q') or '',
    )
    return jsonify({'items': items})


@bp.get('/body-shop/cadastro-retrabalho/job-master')
@login_required
def body_shop_cadastro_retrabalho_job_master():
    return responder(*_servico.buscar_job_master(request.args))


@bp.post('/body-shop/cadastro-retrabalho/save')
@login_required
def body_shop_cadastro_retrabalho_save():
    _ensure_body_retrabalho_table()
    return responder(*_servico.salvar(request.get_json(silent=True) or request.form.to_dict() or {}, get_conn=get_conn))


@bp.post('/body-shop/cadastro-retrabalho/<int:record_id>/delete')
@login_required
def body_shop_cadastro_retrabalho_delete(record_id: int):
    _ensure_body_retrabalho_table()
    return responder(*_servico.excluir(record_id, get_conn=get_conn))
