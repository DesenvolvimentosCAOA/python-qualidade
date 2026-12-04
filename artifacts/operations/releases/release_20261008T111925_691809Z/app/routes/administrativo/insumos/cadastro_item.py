from flask import render_template
from app.routes import bp, login_required


@bp.route('/administrativo/insumos/cadastro-item')
@login_required
def administrativo_insumos_cadastro_item():
    return render_template(
        'administrativo/insumos/cadastro_item.html',
        system_name='administrativo',
    )
