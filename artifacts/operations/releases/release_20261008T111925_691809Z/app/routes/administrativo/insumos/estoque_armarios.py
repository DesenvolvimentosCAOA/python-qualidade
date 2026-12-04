from flask import render_template
from app.routes import bp, login_required


@bp.route('/administrativo/insumos/estoque-armarios')
@login_required
def administrativo_insumos_estoque_armarios():
    return render_template(
        'administrativo/insumos/estoque_armarios.html',
        system_name='administrativo',
    )
