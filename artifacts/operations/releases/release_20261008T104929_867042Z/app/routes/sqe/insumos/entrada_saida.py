from flask import redirect, url_for
from app.routes import bp, login_required


@bp.route('/sqe/insumos/entrada-saida')
@login_required
def sq_insumos_entrada_saida():
    return redirect(url_for('main.administrativo_insumos_entrada_saida'))
