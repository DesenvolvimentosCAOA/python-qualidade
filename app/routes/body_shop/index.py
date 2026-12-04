from flask import render_template
from app.routes import bp, login_required
from app.nav import SYSTEM_TITLES


@bp.route('/body-shop')
@login_required
def body_shop_index():
    return render_template('system/index.html', system_name='body-shop', system_title=SYSTEM_TITLES.get('body-shop'))