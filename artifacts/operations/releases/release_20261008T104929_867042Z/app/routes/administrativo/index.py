from flask import render_template
from app.routes import bp, login_required
from app.nav import SYSTEM_TITLES


@bp.route('/administrativo')
@login_required
def administrativo_index():
    return render_template('system/index.html', system_name='administrativo', system_title=SYSTEM_TITLES.get('administrativo'))
