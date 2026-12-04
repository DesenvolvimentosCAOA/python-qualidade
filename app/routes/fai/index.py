from flask import render_template
from app.routes import bp, login_required
from app.nav import SYSTEM_TITLES


@bp.route('/fai')
@login_required
def fai_index():
    return render_template('system/index.html', system_name='fai', system_title=SYSTEM_TITLES.get('fai'))