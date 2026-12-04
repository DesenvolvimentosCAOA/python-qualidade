from flask import render_template
from app.routes import bp, login_required


@bp.route('/salvage')
@login_required
def salvage_index():
    return render_template('salvage/index.html', system_name='salvage')
