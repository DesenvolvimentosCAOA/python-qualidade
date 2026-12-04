from flask import render_template
from app.routes import bp, login_required
from app.nav import SYSTEM_TITLES


@bp.route('/trim-shop')
@login_required
def trim_shop_index():
    return render_template('system/index.html', system_name='trim-shop', system_title=SYSTEM_TITLES.get('trim-shop'))