from flask import render_template
from app.routes import bp, login_required
from app.nav import SYSTEM_TITLES


@bp.route('/sqe')
@login_required
def sq_index():
    return render_template('sqe/index.html', system_name='sqe', system_title=SYSTEM_TITLES.get('sqe'))
