from flask import render_template
from app.routes import bp, login_required


@bp.route('/administrativo/insumos/entrada-saida')
@login_required
def administrativo_insumos_entrada_saida():
    return render_template(
        'administrativo/insumos/entrada_saida.html',
        system_name='administrativo',
    )
