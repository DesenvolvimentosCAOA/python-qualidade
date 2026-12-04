from flask import render_template
from app.routes import bp, login_required


@bp.route('/dashboards')
@login_required
def dashboards_index():
    return render_template('dashboards/index.html', system_name='dashboards')
