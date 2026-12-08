import threading
import time
from functools import wraps

from flask import Blueprint, redirect, url_for, session, request, abort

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


@bp.before_app_request
def audit_capture_user():
    """Guarda o usuário do início da requisição (o logout limpa a sessão antes do registro)."""
    from flask import g
    g.audit_user_before = (session.get('username') or '').strip() if session.get('user_id') else ''


@bp.after_app_request
def audit_record(response):
    from flask import current_app, g
    from app import audit_log

    user_after = (session.get('username') or '').strip() if session.get('user_id') else ''
    before = getattr(g, 'audit_user_before', None)
    if before is None:
        before = user_after
    audit_log.record_request(request, response, before, user_after,
                             current_app.extensions.get('qapp_operations_logger'))
    return response


_UNSAFE_METHODS = frozenset({'POST', 'PUT', 'PATCH', 'DELETE'})


def _trusted_origin_hosts() -> set:
    import os
    extra = os.environ.get('QAPP_TRUSTED_ORIGINS', '')
    return {item.strip().lower() for item in extra.split(',') if item.strip()}


@bp.before_app_request
def enforce_same_origin():
    """Proteção CSRF por cabeçalho (OWASP "verify origin"): escrita vinda de outro site é recusada.

    Navegadores enviam Origin em POST/PUT/PATCH/DELETE (fetch e formulário); sem Origin, usa Referer.
    Sem nenhum dos dois (cliente não navegador) passa — a sessão SameSite=Lax cobre o resto.
    Hosts extras (ex.: proxy reverso com outro nome) em QAPP_TRUSTED_ORIGINS=host:porta,...
    """
    if request.method not in _UNSAFE_METHODS:
        return
    from urllib.parse import urlsplit

    source = request.headers.get('Origin') or request.headers.get('Referer')
    if not source:
        return
    if source == 'null':
        source_host = 'null'
    else:
        source_host = (urlsplit(source).netloc or '').lower()
    allowed = {(request.host or '').lower()} | _trusted_origin_hosts()
    if source_host in allowed:
        return
    from flask import jsonify
    return jsonify({'ok': False, 'error': 'Origem da requisição não permitida.'}), 403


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


@bp.app_context_processor
def inject_shell_meta():
    from app.timezone_utils import brasilia_now
    from app.turnos import turno_from_datetime_text

    now = brasilia_now()
    return {
        'SYSTEM_META': nav.SYSTEM_META,
        'SYSTEM_GROUPS': nav.SYSTEM_GROUPS,
        'system_meta': nav.system_meta,
        'available_systems': nav.available_systems,
        'QAPP_TODAY': now.strftime('%d/%m/%Y'),
        'QAPP_SHIFT': turno_from_datetime_text(now.strftime('%H:%M')).replace('o Turno', 'º turno'),
    }


# Presença: grava só na navegação de páginas (documento HTML), no máximo uma vez a cada
# PRESENCE_MIN_INTERVAL_SECONDS por usuário e caminho. O heartbeat do base.js (45 s) mantém
# o status "ativo". Antes, cada arquivo estático e cada chamada de API gravava no banco core,
# ocupando as threads do Waitress e travando o SQLite em horários de pico.
PRESENCE_MIN_INTERVAL_SECONDS = 30
_presence_last_write: dict = {}
_presence_lock = threading.Lock()


def _presence_write_due(matricula: int, caminho: str) -> bool:
    now = time.monotonic()
    with _presence_lock:
        last = _presence_last_write.get(matricula)
        if last and last[1] == caminho and now - last[0] < PRESENCE_MIN_INTERVAL_SECONDS:
            return False
        _presence_last_write[matricula] = (now, caminho)
        if len(_presence_last_write) > 5000:  # proteção de memória; recria com o tempo
            _presence_last_write.clear()
        return True


def _is_page_navigation() -> bool:
    if request.method != 'GET' or request.endpoint in (None, 'static'):
        return False
    # Navegação do navegador pede text/html explicitamente; fetch/XHR usam */* ou JSON.
    return 'text/html' in (request.headers.get('Accept') or '')


@bp.before_app_request
def mark_user_online():
    # Atualiza presença online para o usuário autenticado
    if request.blueprint == 'operations':
        return
    if not _is_page_navigation():
        return
    if request.endpoint in {
        'main.sq_reclamacoes_enviadas_evidence_file',
        'main.log_reclamacoes_enviadas_evidence_file',
        'main.navigation_pages',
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

    route_meta = nav.ENDPOINT_ACCESS.get(request.endpoint or '', {})
    if not _presence_write_due(matricula, request.path if route_meta else request.endpoint or ''):
        return

    try:
        from .usuarios.bd_usuarios import get_user_by_matricula, touch_online_user  # imported here to avoid cycle
        user = get_user_by_matricula(matricula)
        if user:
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


_PASSWORD_CHANGE_ALLOWED = {
    'main.user_perfil',
    'main.user_perfil_change_password',
    'main.logout',
    'main.login',
    'main.usuarios_api_presence',
    'main.navbar_notifications_data',  # sino do topo do Perfil; só lê notificações do próprio usuário
    'static',
}


@bp.before_app_request
def enforce_password_change():
    """Conta com senha padrão/reset (password_reset_required) só usa o Perfil até trocar a senha.

    Afeta apenas essas contas; não é aviso global (decisão do usuário, 16/11/2026).
    """
    if not session.get('password_change_required') or not session.get('user_id'):
        return
    if request.endpoint in _PASSWORD_CHANGE_ALLOWED or request.blueprint == 'operations':
        return
    if request.method == 'GET' and 'text/html' in (request.headers.get('Accept') or ''):
        return redirect(url_for('main.user_perfil'))
    from flask import jsonify
    return jsonify({'ok': False, 'error': 'Troque a senha no Perfil para continuar.'}), 403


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
    need_interact = request.method not in ('GET', 'HEAD', 'OPTIONS') and request.endpoint not in nav.WRITE_DECIDED_BY_ROUTE
    if rule.get('admin_only'):
        allowed = bool(profile.get('is_admin'))
    else:
        allowed = any(
            user_can_access(profile, perms, item['sistema'], item['menu'], item['pagina'], need_interact)
            for item in (rule.get('any_of') or [rule])
        )
    if not allowed:
        # fetch/XHR (sem text/html no Accept) recebe JSON para o front mostrar o erro em toast.
        if request.is_json or 'text/html' not in (request.headers.get('Accept') or ''):
            from flask import jsonify
            return jsonify({'ok': False, 'error': 'Acesso negado: sem permissão para esta ação.'}), 403
        abort(403)


@bp.before_app_request
def enforce_admin_delete():
    """Exclusões (nav.ADMIN_ONLY_DELETE_ENDPOINTS) só para Administrador, além da permissão da página."""
    importando = request.endpoint in nav.ADMIN_ONLY_IMPORT_ENDPOINTS
    if not (importando or request.endpoint in nav.ADMIN_ONLY_DELETE_ENDPOINTS) or request.method in ('GET', 'HEAD', 'OPTIONS'):
        return
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return
    if request.is_json or 'text/html' not in (request.headers.get('Accept') or ''):
        from flask import jsonify
        return jsonify({'ok': False, 'error': 'Apenas Administrador pode importar dados.' if importando else 'Apenas Administrador pode excluir registros.'}), 403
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
from . import audit_veicular  # noqa: E402,F401
from . import fai  # noqa: E402,F401
from . import fqe  # noqa: E402,F401
from . import testes_dev  # noqa: E402,F401
from . import testes_dev_mapa  # noqa: E402,F401
from . import testes_dev_deteccao  # noqa: E402,F401
from . import testes_dev_previsao  # noqa: E402,F401
from . import testes_dev_fornecedor  # noqa: E402,F401
from . import notificacoes  # noqa: E402,F401
from . import configuracoes  # noqa: E402,F401
from . import api  # noqa: E402,F401
