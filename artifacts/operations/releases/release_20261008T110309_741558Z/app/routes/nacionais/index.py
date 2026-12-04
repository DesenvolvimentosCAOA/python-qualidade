from flask import render_template
from app.routes import bp, login_required


@bp.route('/nacionais')
@login_required
def nacionais_index():
    return render_template('nacionais/index.html', system_name='nacionais')
