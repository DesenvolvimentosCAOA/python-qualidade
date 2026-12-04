from flask import render_template
from app.routes import bp, login_required


@bp.route('/logistica')
@login_required
def logistica_index():
    return render_template('logistica/index.html', system_name='logistica')
