from flask import render_template, abort
from . import bp, login_required
from ..nav import SYSTEM_TITLES, NAV_CONFIG
from ..access_control import get_profile_and_permissions, filter_nav_config


@bp.route('/avisos/maintenance')
@login_required
def aviso_maintenance():
    return render_template('avisos/Maintenance.html')


@bp.route('/select_system')
@login_required
def select_system():
    profile, perms = get_profile_and_permissions()
    nav_filtered = filter_nav_config(NAV_CONFIG, profile, perms)
    systems = [name for name, sections in nav_filtered.items() if sections]
    # Administradores enxergam todos os sistemas
    if profile.get('is_admin'):
        systems = list(NAV_CONFIG.keys())
    return render_template('system_selector.html', systems=systems)


@bp.route('/system/<name>')
@login_required
def system_home(name):
    name = name.lower()
    if name in ('log', 'logistica'):
        name = 'logistica'
    if name in SYSTEM_TITLES:
        profile, perms = get_profile_and_permissions()
        nav_filtered = filter_nav_config(NAV_CONFIG, profile, perms)
        if not profile.get('is_admin') and not (nav_filtered.get(name) or []):
            abort(403)
        return render_template('system/index.html', system_name=name, system_title=SYSTEM_TITLES.get(name))
    return "Unknown system", 404
