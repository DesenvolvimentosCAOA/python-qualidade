from flask import render_template
from app.routes import bp, login_required
from app.nav import SYSTEM_TITLES


@bp.route('/financeiro')
@login_required
def financeiro_index():
    return render_template('system/index.html', system_name='financeiro', system_title=SYSTEM_TITLES.get('financeiro'))
