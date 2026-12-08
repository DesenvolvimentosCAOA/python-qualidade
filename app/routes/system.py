from flask import render_template, abort, jsonify, redirect, url_for
from werkzeug.routing import BuildError
from . import bp, login_required
from ..nav import SYSTEM_TITLES, NAV_CONFIG, available_systems, system_meta
from ..access_control import get_profile_and_permissions, filter_nav_config


def build_navigation_pages(nav_config: dict, systems: list) -> list:
    """Flatten the permission-filtered navigation into searchable page entries."""
    items = []
    for system in systems:
        for section in nav_config.get(system) or []:
            for item in section.get('items') or []:
                params = item.get('params') or {}
                try:
                    if params.get('name'):
                        url = url_for(item['endpoint'], name=params['name'])
                    else:
                        url = url_for(item['endpoint'])
                except (BuildError, KeyError):
                    continue
                items.append({
                    'system': system,
                    'system_label': SYSTEM_TITLES.get(system, system),
                    'icon': system_meta(system)['icon'],
                    'section': section.get('title') or '',
                    'page': item.get('text') or '',
                    'url': url,
                })
    return items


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


@bp.get('/api/navegacao/paginas')
@login_required
def navigation_pages():
    # Only pages the user may view are returned; page access is still enforced per route.
    profile, perms = get_profile_and_permissions()
    nav_filtered = filter_nav_config(NAV_CONFIG, profile, perms)
    systems = available_systems(nav_filtered, bool(profile.get('is_admin')))
    response = jsonify(ok=True, items=build_navigation_pages(nav_filtered, systems))
    response.headers['Cache-Control'] = 'private, no-store'
    return response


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
        if name == 'auditoria':        # o início da Auditoria é o painel do dia
            return redirect(url_for('main.auditoria_index'))
        return render_template('system/index.html', system_name=name, system_title=SYSTEM_TITLES.get(name))
    return "Unknown system", 404
