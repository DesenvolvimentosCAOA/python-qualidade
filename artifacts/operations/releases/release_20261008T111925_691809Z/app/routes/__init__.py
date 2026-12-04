from flask import Blueprint, redirect, url_for, session, request, abort
from functools import wraps

from app import nav
from app.access_control import get_profile_and_permissions, user_can_access

bp = Blueprint('main', __name__)


def login_required(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        if not session.get('user_id'):
            return redirect(url_for('main.login'))
        return f(*args, **kwargs)
    return wrapped


_ACCESS_ALLOWLIST = {
    'main.login',
    'main.logout',
    'main.forgot_password',
    'main.reset_password',
    'main.root',
    'main.user_perfil',
    'main.user_perfil_change_password',
    'static',
}


@bp.before_app_request
def mark_user_online():
    # Atualiza presença online para o usuário autenticado
    if request.blueprint == 'operations':
        return
    if request.endpoint in {
        'main.sq_reclamacoes_enviadas_evidence_file',
        'main.log_reclamacoes_enviadas_evidence_file',
        'main.nacionais_controle_reclamacoes_enviadas_evidence_file',
    }:
        return
    if not session.get('user_id'):
        return
    username = (session.get('username') or '').strip()
    ip = request.headers.get('X-Forwarded-For', '').split(',')[0].strip() or request.remote_addr or '-'
    try:
        if username.isdigit():
            matricula = int(username)
        else:
            return
    except Exception:
        return

    try:
        from .usuarios.bd_usuarios import get_user_by_matricula, touch_online_user  # imported here to avoid cycle
        user = get_user_by_matricula(matricula)
        if user:
            route_meta = nav.ENDPOINT_ACCESS.get(request.endpoint or '', {})
            system_key = str(route_meta.get('sistema') or '').strip()
            system_label = nav.SYSTEM_TITLES.get(system_key, system_key)
            page_label = str(route_meta.get('pagina') or '').strip()
            if not page_label and request.endpoint and request.endpoint.endswith('_index'):
                page_label = 'Início'
            touch_online_user(
                matricula,
                user,
                ip,
                sistema=system_label,
                pagina=page_label,
                caminho=request.path if route_meta else '',
            )
    except Exception:
        # Falha em presença não deve bloquear a navegação
        return


@bp.before_app_request
def enforce_page_access():
    if request.endpoint in _ACCESS_ALLOWLIST or request.endpoint is None:
        return
    # Skip if not our blueprint
    if request.blueprint and request.blueprint != 'main':
        return

    rule = nav.ENDPOINT_ACCESS.get(request.endpoint)
    if not rule:
        return

    profile, perms = get_profile_and_permissions()
    need_interact = request.method not in ('GET', 'HEAD', 'OPTIONS')
    allowed = user_can_access(
        profile,
        perms,
        rule['sistema'],
        rule['menu'],
        rule['pagina'],
        need_interact,
    )
    if not allowed:
        abort(403)


@bp.before_app_request
def enforce_controlled_page_mode():
    """Replace only cataloged navigation pages with an operational notice."""
    if request.method not in ('GET', 'HEAD') or request.endpoint is None:
        return
    if request.endpoint not in nav.ENDPOINT_ACCESS:
        return

    try:
        from flask import render_template
        from .banco_dados.controle_sistema import get_controlled_page_mode

        setting = get_controlled_page_mode(request.endpoint)
    except Exception:
        # This control must fail open so a database issue cannot stop all QAPP pages.
        return

    if not setting:
        return

    template_by_mode = {
        'maintenance': ('avisos/Maintenance.html', 503),
        'broken': ('avisos/404.html', 404),
        'forbidden': ('avisos/Forbidden.html', 403),
    }
    target = template_by_mode.get(str(setting.get('mode') or '').strip())
    if not target:
        return

    route_meta = nav.ENDPOINT_ACCESS.get(request.endpoint, {})
    template_name, status_code = target
    return render_template(
        template_name,
        controlled_page=True,
        control_message=str(setting.get('message') or '').strip(),
        controlled_page_name=str(route_meta.get('pagina') or '').strip(),
        system_name=str(route_meta.get('sistema') or '').strip(),
    ), status_code

# Import submodules to attach routes to the shared blueprint
from . import auth  # noqa: E402,F401
from . import system  # noqa: E402,F401
from . import sqe  # noqa: E402,F401
from . import logistica  # noqa: E402,F401
from . import salvage  # noqa: E402,F401
from . import dashboards  # noqa: E402,F401
from . import banco_dados  # noqa: E402,F401
from . import usuarios  # noqa: E402,F401
from . import nacionais  # noqa: E402,F401
from . import financeiro  # noqa: E402,F401
from . import administrativo  # noqa: E402,F401
from . import body_shop  # noqa: E402,F401
from . import paint_shop  # noqa: E402,F401
from . import trim_shop  # noqa: E402,F401
from . import fai  # noqa: E402,F401
from . import fqe  # noqa: E402,F401
from . import testes_dev  # noqa: E402,F401
from . import notificacoes  # noqa: E402,F401
from . import api  # noqa: E402,F401
