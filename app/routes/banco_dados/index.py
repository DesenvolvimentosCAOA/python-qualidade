from flask import render_template
from app.routes import bp, login_required
from app.nav import SYSTEM_TITLES


@bp.route('/banco-dados')
@login_required
def banco_dados_index():
    return render_template('banco_dados/index.html',system_name='banco-dados', system_title=SYSTEM_TITLES.get('banco-dados'))
