from flask import redirect, url_for
from app.routes import bp, login_required


@bp.route('/sqe/insumos/estoque-armarios')
@login_required
def sq_insumos_estoque_armarios():
    return redirect(url_for('main.administrativo_insumos_estoque_armarios'))
