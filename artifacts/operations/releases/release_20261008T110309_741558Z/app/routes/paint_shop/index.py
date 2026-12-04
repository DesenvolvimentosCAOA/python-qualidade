from flask import render_template
from app.routes import bp, login_required
from app.nav import SYSTEM_TITLES


@bp.route('/paint-shop')
@login_required
def paint_shop_index():
    return render_template('system/index.html', system_name='paint-shop', system_title=SYSTEM_TITLES.get('paint-shop'))