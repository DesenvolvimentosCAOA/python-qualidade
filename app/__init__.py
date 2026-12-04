import os
from urllib.parse import urlsplit

from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from .db_sqlite import ensure_dirs, init_core, init_fqe, init_salvage, init_sqe, init_sqe_atendimento_linha, init_sqe_rotas


def create_app():
    # templates and static folders live at project root `../templates` and `../static`
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    template_dir = os.path.join(root_dir, 'templates')
    static_dir = os.path.join(root_dir, 'static')

    def _sqlite_uri(path: str) -> str:
        # Ensure absolute path and forward slashes for SQLAlchemy on Windows
        return 'sqlite:///' + os.path.abspath(path).replace('\\', '/')

    # Ensure db folder structure exists
    db_root = os.path.join(root_dir, 'dbfiles')
    db_dirs = {
        'sqe': os.path.join(db_root, 'sqe'),
        'fqe': os.path.join(db_root, 'fqe'),
        'financeiro': os.path.join(db_root, 'financeiro'),
        'administrativo': os.path.join(db_root, 'administrativo'),
        'salvage': os.path.join(db_root, 'salvage'),
        'logistica': os.path.join(db_root, 'logistica'),
        'body_shop': os.path.join(db_root, 'body_shop'),
        'core': os.path.join(db_root, 'core'),  # optional core DB for auth or shared data
        'banco_dados': os.path.join(db_root, 'banco_dados'),  # universal repository
        'nacionais': os.path.join(db_root, 'nacionais'),  # módulo Nacionais
    }
    for d in db_dirs.values():
        os.makedirs(d, exist_ok=True)

    app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)
    app.config.update(SECRET_KEY='dev-change-me', SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax')
    app.config['SESSION_COOKIE_SECURE'] = os.environ.get('QAPP_COOKIE_SECURE', '').lower() in ('1', 'true')

    from .operations import configure, register
    from .db_sqlite import _BINDS
    configure(app, root_dir)
    register(app, tuple(_BINDS.values()))

    # register routes
    from .routes import bp as main_bp
    app.register_blueprint(main_bp)

    # Global handler for 403 Forbidden -> custom Forbidden page
    @app.errorhandler(403)
    def _forbidden(error):
        return render_template('avisos/Forbidden.html'), 403

    @app.errorhandler(413)
    def _too_large(error):
        limit = app.config.get('QAPP_MAX_UPLOAD_MB')
        message = f'Arquivo(s) acima do limite de {limit} MB por envio. Envie em partes menores.'
        if 'text/html' in (request.headers.get('Accept') or '') and not request.is_json:
            flash(message, 'danger')
            back = request.referrer or ''
            same_host = urlsplit(back).netloc.lower() == (request.host or '').lower()
            return redirect(back if back and same_host else url_for('main.root'))
        return jsonify({'ok': False, 'error': message}), 413

    # context processors
    from .nav import NAV_CONFIG, SYSTEM_TITLES, ENDPOINT_ACCESS
    from .access_control import get_profile_and_permissions, filter_nav_config

    @app.context_processor
    def inject_nav_config():
        profile, perms = get_profile_and_permissions()
        nav_filtered = filter_nav_config(NAV_CONFIG, profile, perms)
        route_meta = ENDPOINT_ACCESS.get(request.endpoint or '', {})
        return {
            'NAV_CONFIG': nav_filtered,
            'SYSTEM_TITLES': SYSTEM_TITLES,
            'USER_PROFILE': profile,
            'USER_PERMISSIONS': perms,
            'CURRENT_ROUTE_META': {
                'system_name': route_meta.get('sistema'),
                'system_title': SYSTEM_TITLES.get(route_meta.get('sistema') or ''),
                'section_title': route_meta.get('menu'),
                'page_title': route_meta.get('pagina'),
            },
        }

    # initialize sqlite databases (ensure directories and core tables)
    ensure_dirs()
    init_core()
    init_fqe()
    init_sqe()
    init_sqe_rotas()
    init_sqe_atendimento_linha()
    init_salvage()

    # Ensure usuarios schema and seed Administrator user 0000000
    try:
        from .routes.usuarios.bd_usuarios import ensure_schema as ensure_user_schema, ensure_admin_user
        ensure_user_schema()
        ensure_admin_user()
    except Exception:
        # Non-fatal if usuarios module fails at startup; routes will ensure on-demand
        app.extensions['qapp_operations_logger'].warning('', exc_info=True,
            extra={'event': 'startup_warning', 'code': 'user_schema_initialization_failed'})

    return app
