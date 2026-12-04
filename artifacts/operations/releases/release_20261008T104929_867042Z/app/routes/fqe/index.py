from flask import render_template
from app.routes import bp, login_required
from app.nav import SYSTEM_TITLES


@bp.route('/fqe')
@login_required
def fqe_index():
    return render_template('system/index.html', system_name='fqe', system_title=SYSTEM_TITLES.get('fqe'))
