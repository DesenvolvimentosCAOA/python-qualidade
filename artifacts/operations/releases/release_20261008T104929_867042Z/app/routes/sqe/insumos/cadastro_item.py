from flask import redirect, url_for
from app.routes import bp, login_required


@bp.route('/sqe/insumos/cadastro-item')
@login_required
def sq_insumos_cadastro_item():
    return redirect(url_for('main.administrativo_insumos_cadastro_item'))
