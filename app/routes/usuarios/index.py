from flask import render_template, session, request, redirect, url_for, flash, jsonify, abort
from app.routes import bp, login_required
from app import nav
import sqlite3
import secrets
from datetime import datetime, timedelta, timezone
from .bd_usuarios import (
    ensure_schema,
    DB_PATH,
    list_all_users,
    list_users_page,
    list_user_filters,
    get_user_access,
    save_user_access,
    get_level_access,
    save_level_access,
    get_global_access,
    save_global_access,
    get_scope_access,
    save_scope_access,
    touch_online_user,
    list_online_users,
    get_user_by_matricula,
    TURNO_OPTIONS,
    _normalize_turno,
    _normalize_estacao,
)
from app.db_sqlite import get_conn
from app.db_sqlite import (
    get_user_by_username as core_get_user_by_username,
    create_password_reset,
    page_password_reset_requests,
    get_password_reset_request,
    update_password_reset_request_decision,
    update_user_password as core_update_user_password,
)
from app.access_control import (
    get_profile_and_permissions,
    user_can_access,
)
from app.timezone_utils import brasilia_now
from werkzeug.security import generate_password_hash, check_password_hash
from app.auth_security import PASSWORD_MIN_LENGTH, default_reset_password, password_error
import sqlite3


PASSWORD_RESET_LINK_TTL_HOURS = 48
PENDING_LEVEL = 'pendente'

SETOR_VALUE_ALIASES = {
    'QUALIDADE': 'QUALIDADE QA',
    'QUALIDADE QA': 'QUALIDADE QA',
    'FAI': 'FAI/PDI',
    'PDI': 'FAI/PDI',
    'FAI/PDI': 'FAI/PDI',
    'MANUTENÇÃO': 'MANUTENCAO',
}

CARGO_VALUE_ALIASES = {
    'TEMPORÁRIO': 'TEMPORARIO',
}


USER_FORM_SETORES = [
    ('QUALIDADE QA', 'Qualidade QA'),
    ('ENGENHARIA', 'Engenharia'),
    ('MANUTENCAO', 'Manutenção'),
    ('QUALIDADE QC', 'Qualidade QC'),
    ('LIMPEZA', 'Limpeza'),
    ('QUALIDADE SVG', 'Qualidade SVG'),
    ('FORNECEDOR', 'Fornecedor'),
    ('LOGISTICA', 'Logística'),
    ('BODY SHOP', 'Body Shop'),
    ('PAINT SHOP', 'Paint Shop'),
    ('TRIM SHOP', 'Trim Shop'),
    ('LOG. INTERNACIONAL', 'Log. Internacional'),
    ('SMALL PARTS', 'Small Parts'),
    ('FAI/PDI', 'FAI/PDI'),
]
USER_FORM_CARGOS = [
    ('APRENDIZ', 'Aprendiz'),
    ('EXTERNO', 'Externo'),
    ('TEMPORARIO', 'Temporario'),
    ('ESTAGIARIO', 'Estagiário'),
    ('ASSISTENTE', 'Assistente'),
    ('OPERADOR', 'Operador'),
    ('INSPETOR', 'Inspetor'),
    ('RECUPERADOR', 'Recuperador'),
    ('TEAM LIDER', 'Team Lider'),
    ('LIDER', 'Lider'),
    ('TECNICO', 'Tecnico'),
    ('ANALISTA', 'Analista'),
    ('SUPERVISOR', 'Supervisor'),
    ('ENGENHEIRO', 'Engenheiro'),
    ('GERENTE', 'Gerente'),
    ('DIRETOR', 'Diretor'),
]

def _normalize_setor(value: str | None) -> str:
    normalized = str(value or '').strip().upper()
    return SETOR_VALUE_ALIASES.get(normalized, normalized)


def _normalize_cargo(value: str | None) -> str:
    normalized = str(value or '').strip().upper()
    return CARGO_VALUE_ALIASES.get(normalized, normalized)


def _normalize_nivel(value: str | None) -> str:
    return str(value or '').strip().lower()


def _revoke_core_login(mat_str: str) -> None:
    """Excluir o usuário também bloqueia o login dele.

    A linha em users é mantida (histórico de solicitações de senha aponta para ela); a senha vira um
    hash inutilizável e os links de redefinição abertos são invalidados. Um novo registro com a mesma
    matrícula reaproveita essa linha (ver usuarios_registro).
    """
    core = get_conn('core')
    try:
        row = core.execute('SELECT id FROM users WHERE username = ?', (mat_str,)).fetchone()
        if not row:
            return
        user_id = row[0]
        locked = f'!revogado${secrets.token_hex(16)}'  # check_password_hash sempre falha neste formato
        core.execute(
            'UPDATE users SET password_hash = ?, password_reset_required = 0, password_reviewed_hash = ? WHERE id = ?',
            (locked, locked, user_id),
        )
        core.execute(
            'UPDATE password_resets SET used_at = ? WHERE user_id = ? AND used_at IS NULL',
            (brasilia_now().strftime('%Y-%m-%d %H:%M:%S'), user_id),
        )
        core.commit()
    finally:
        core.close()


def _render_public_registration_form():
    return _render_user_form_template(
        registration_mode='public',
        page_title='Criar Conta',
        page_subtitle='Preencha seus dados para solicitar acesso. A conta fica pendente até um administrador aprovar.',
        submit_label='Criar conta',
        back_href=url_for('main.login'),
        back_label='Ir para login',
    )


def _render_user_form_template(**extra_context):
    context = {
        'setores': USER_FORM_SETORES,
        'cargos': USER_FORM_CARGOS,
        'turnos': TURNO_OPTIONS,
        'password_min_length': PASSWORD_MIN_LENGTH,
        'initial_scope_nivel': 'basico',
        'registration_mode': 'internal',
        'page_title': 'Cadastro de Usuários',
        'page_subtitle': 'Todo novo usuário nasce com nível básico e recebe somente os acessos liberados em Acessos para o seu setor, nível e liberações individuais.',
        'submit_label': 'Salvar',
        'back_href': url_for('main.usuarios_index') if session.get('username') else url_for('main.login'),
        'back_label': 'Voltar',
    }
    context.update(extra_context)
    return render_template('usuarios/cadastro.html', **context)


def _can_manage_password_reset_requests(require_interact: bool = False) -> bool:
    profile, perms = get_profile_and_permissions()
    return user_can_access(
        profile,
        perms,
        'usuarios',
        'Gestão',
        'Solicitações de Senha',
        require_interact,
    )


def _can_manage_access_policies(require_interact: bool = False) -> bool:
    profile, perms = get_profile_and_permissions()
    return user_can_access(
        profile,
        perms,
        'usuarios',
        'Gestão',
        'Acessos',
        require_interact,
    )


def _actor_is_admin() -> bool:
    profile, _perms = get_profile_and_permissions()
    return bool(profile.get('is_admin'))


def _is_admin_account(mat_int: int) -> bool:
    if mat_int == 0:
        return True
    user = get_user_by_matricula(mat_int) or {}
    return str(user.get('Nivel_User') or '').strip().lower() == 'administrador'


def _sync_usuario_password(username: str, password_hash: str) -> None:
    if not str(username or '').isdigit():
        return
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        cur.execute("UPDATE usuarios SET Senha = ? WHERE Matricula = ?", (password_hash, int(username)))
        conn.commit()
    finally:
        conn.close()


def _sanitize_access_items(itens: list[dict]) -> list[dict]:
    sanitized = []
    for i in itens or []:
        try:
            sistema = (i.get('sistema') or '').strip()
            menu = (i.get('menu') or '').strip()
            pagina = (i.get('pagina') or '').strip()
            ver = bool(i.get('visualizar'))
            interagir = bool(i.get('interagir'))
        except Exception:
            continue
        if not (sistema and menu and pagina):
            continue
        sanitized.append({
            'sistema': sistema,
            'menu': menu,
            'pagina': pagina,
            'visualizar': True if interagir else ver,
            'interagir': interagir,
        })
    return sanitized


def _all_nav_pages() -> list[dict]:
    items = []
    for sistema, sections in (nav.NAV_CONFIG or {}).items():
        for section in sections or []:
            menu = section.get('title') or ''
            for page in section.get('items') or []:
                pagina = page.get('text') or ''
                if sistema and menu and pagina:
                    items.append({
                        'sistema': sistema,
                        'menu': menu,
                        'pagina': pagina,
                        'sistema_label': nav.SYSTEM_TITLES.get(sistema, sistema),
                    })
    return items


def _build_access_summary_for_user(user: dict | None) -> dict:
    if not user:
        return {
            'cards': {
                'total_pages': 0,
                'active_pages': 0,
                'interact_pages': 0,
                'view_only_pages': 0,
                'blocked_pages': 0,
                'systems_with_access': 0,
                'global_rules': 0,
                'scope_rules': 0,
                'level_rules': 0,
                'user_rules': 0,
            },
            'groups': [],
            'highlights': [],
        }

    level = _normalize_nivel(user.get('Nivel_User'))
    setor = _normalize_setor(user.get('Setor'))
    matricula = int(user.get('Matricula') or 0)
    global_items = get_global_access()
    level_items = get_level_access(level) if level else []
    scope_items = get_scope_access(setor, level) if setor and level else []
    user_items = get_user_access(matricula) if matricula != 0 else []
    all_pages = _all_nav_pages()
    state = {
        (item['sistema'], item['menu'], item['pagina']): {
            'visualizar': False,
            'interagir': False,
            'source': '',
            'sistema_label': item['sistema_label'],
        }
        for item in all_pages
    }

    def apply_items(items: list[dict], source: str) -> None:
        for item in items or []:
            key = (
                item.get('sistema') or '',
                item.get('menu') or '',
                item.get('pagina') or '',
            )
            if key not in state:
                continue
            grants_view = bool(item.get('visualizar')) or bool(item.get('interagir'))
            grants_interact = bool(item.get('interagir'))
            if not (grants_view or grants_interact):
                continue
            state[key]['visualizar'] = bool(state[key]['visualizar'] or grants_view)
            state[key]['interagir'] = bool(state[key]['interagir'] or grants_interact)
            sources = [value for value in state[key]['source'].split(' + ') if value]
            if source not in sources:
                sources.append(source)
            state[key]['source'] = ' + '.join(sources)

    apply_items(global_items, 'global')
    if setor and level:
        apply_items(scope_items, 'setor_nivel')
    elif level:
        apply_items(level_items, 'nivel')
    if matricula == 0:
        apply_items([
            {'sistema': item['sistema'], 'menu': item['menu'], 'pagina': item['pagina'], 'visualizar': True, 'interagir': True}
            for item in all_pages
        ], 'administrador')
    else:
        apply_items(user_items, 'usuario')

    active_rows = []
    groups_map: dict[str, dict] = {}
    for item in all_pages:
        key = (item['sistema'], item['menu'], item['pagina'])
        entry = state[key]
        if entry['visualizar'] or entry['interagir']:
            active_rows.append({
                'sistema': item['sistema'],
                'sistema_label': item['sistema_label'],
                'menu': item['menu'],
                'pagina': item['pagina'],
                'visualizar': entry['visualizar'],
                'interagir': entry['interagir'],
                'source': entry['source'] or 'explicito',
            })
            grp = groups_map.setdefault(item['sistema'], {
                'sistema': item['sistema'],
                'sistema_label': item['sistema_label'],
                'total_pages': 0,
                'active_pages': 0,
                'interact_pages': 0,
            })
            grp['active_pages'] += 1
            if entry['interagir']:
                grp['interact_pages'] += 1
        grp = groups_map.setdefault(item['sistema'], {
            'sistema': item['sistema'],
            'sistema_label': item['sistema_label'],
            'total_pages': 0,
            'active_pages': 0,
            'interact_pages': 0,
        })
        grp['total_pages'] += 1

    interact_pages = sum(1 for row in active_rows if row['interagir'])
    active_pages = len(active_rows)
    cards = {
        'total_pages': len(all_pages),
        'active_pages': active_pages,
        'interact_pages': interact_pages,
        'view_only_pages': active_pages - interact_pages,
        'blocked_pages': max(0, len(all_pages) - active_pages),
        'systems_with_access': sum(1 for grp in groups_map.values() if grp['active_pages'] > 0),
        'global_rules': len(global_items),
        'scope_rules': len(scope_items),
        'level_rules': len(level_items),
        'user_rules': len(user_items),
    }
    groups = sorted(groups_map.values(), key=lambda item: item['sistema_label'])
    highlights = sorted(active_rows, key=lambda item: (item['sistema_label'], item['menu'], item['pagina']))[:18]
    return {
        'cards': cards,
        'groups': groups,
        'highlights': highlights,
        'scope': {'setor': setor, 'nivel': level},
    }


@bp.route('/usuarios')
@login_required
def usuarios_index():
    ensure_schema()
    return render_template('usuarios/index.html', system_name='usuarios')


@bp.route('/usuarios/status')
@login_required
def usuarios_status():
    ensure_schema()
    online = list_online_users()
    return render_template('usuarios/status.html', system_name='usuarios', online_users=online)


@bp.route('/usuarios/acessos')
@login_required
def usuarios_acessos():
    ensure_schema()
    return render_template(
        'usuarios/acessos.html',
        system_name='usuarios',
        nav_config=nav.NAV_CONFIG,
        system_titles=nav.SYSTEM_TITLES,
    )


@bp.route('/usuarios/solicitacoes-senha')
@login_required
def usuarios_password_reset_requests():
    ensure_schema()
    if not _can_manage_password_reset_requests():
        abort(403)
    return render_template('usuarios/password_reset_requests.html', system_name='usuarios',
                           can_manage_requests=_can_manage_password_reset_requests(require_interact=True))


@bp.get('/usuarios/api/online')
@login_required
def usuarios_api_online():
    ensure_schema()
    username = (session.get('username') or '').strip()
    ip = request.headers.get('X-Forwarded-For', '').split(',')[0].strip() or request.remote_addr or '-'
    mat = None
    try:
        if username.isdigit():
            mat = int(username)
    except Exception:
        mat = None

    if mat is not None:
        user = get_user_by_matricula(mat)
        if user:
            try:
                touch_online_user(mat, user, ip)
            except Exception:
                pass

    try:
        online = list_online_users()
        return jsonify({'ok': True, 'items': online})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/usuarios/api/presence')
@login_required
def usuarios_api_presence():
    ensure_schema()
    payload = request.get_json(silent=True) or {}
    username = (session.get('username') or '').strip()
    if username.isdigit():
        user = get_user_by_matricula(int(username))
        if user:
            system_key = str(payload.get('system') or '').strip()
            system_label = nav.SYSTEM_TITLES.get(system_key, system_key)
            page_label = str(payload.get('page') or '').strip()
            path = str(payload.get('path') or '').strip()
            if path and not path.startswith('/'):
                path = ''
            try:
                touch_online_user(
                    int(username),
                    user,
                    request.headers.get('X-Forwarded-For', '').split(',')[0].strip()
                    or request.remote_addr
                    or '-',
                    sistema=system_label,
                    pagina=page_label,
                    caminho=path,
                )
            except Exception:
                pass
    return jsonify({
        'ok': True,
        'server_time': brasilia_now().isoformat(),
        'heartbeat_interval_seconds': 45,
        'online_window_seconds': 180,
        'active_window_seconds': 90,
    })


@bp.get('/usuarios/api/list')
@login_required
def usuarios_api_list():
    ensure_schema()
    if not _can_manage_access_policies():
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    try:
        page = max(1, int(request.args.get('page') or 1))
        per_page = int(request.args.get('per_page') or 10)
        q = (request.args.get('q') or '').strip()
        setor = (request.args.get('setor') or '').strip()
        nivel = (request.args.get('nivel') or '').strip()
        cargo = (request.args.get('cargo') or '').strip()
        turno = (request.args.get('turno') or '').strip()
        estacao = (request.args.get('estacao') or '').strip()
        data = list_users_page(page=page, per_page=per_page, q=q, setor=setor, nivel=nivel, cargo=cargo,
                               turno=turno, estacao=estacao)
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500
    return jsonify({'ok': True, **data})


@bp.get('/usuarios/api/catalog')
@login_required
def usuarios_api_catalog():
    ensure_schema()
    if not _can_manage_access_policies():
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    try:
        return jsonify({
            'ok': True,
            'items': list_all_users(),
            'filters': list_user_filters(),
        })
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/usuarios/api/access/<matricula>')
@login_required
def usuarios_api_get_access(matricula: str):
    ensure_schema()
    if not _can_manage_access_policies():
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    try:
        mat_int = int(matricula)
    except Exception:
        return jsonify({'ok': False, 'error': 'Matrícula inválida.'}), 400

    # usuário 0000000 é administrador com acesso total
    if mat_int == 0:
        return jsonify({'ok': True, 'admin': True, 'items': []})

    try:
        items = get_user_access(mat_int)
        return jsonify({'ok': True, 'admin': False, 'items': items})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/usuarios/api/access/<matricula>')
@login_required
def usuarios_api_save_access(matricula: str):
    ensure_schema()
    try:
        mat_int = int(matricula)
    except Exception:
        return jsonify({'ok': False, 'error': 'Matrícula inválida.'}), 400

    if mat_int == 0:
        return jsonify({'ok': False, 'error': 'Administrador possui acesso total e não pode ser alterado.'}), 400
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403

    payload = request.get_json(silent=True) or {}
    sanitized = _sanitize_access_items(payload.get('items') or [])

    try:
        save_user_access(mat_int, sanitized)
        return jsonify({'ok': True})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/usuarios/api/access-level/<nivel>')
@login_required
def usuarios_api_get_access_level(nivel: str):
    ensure_schema()
    lvl = (nivel or '').strip().lower()
    if not lvl:
        return jsonify({'ok': False, 'error': 'Nível inválido.'}), 400

    if lvl == 'administrador':
        return jsonify({'ok': True, 'admin': True, 'items': []})

    try:
        items = get_level_access(lvl)
        return jsonify({'ok': True, 'admin': False, 'items': items})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/usuarios/api/access-level/<nivel>')
@login_required
def usuarios_api_save_access_level(nivel: str):
    ensure_schema()
    lvl = (nivel or '').strip().lower()
    if not lvl:
        return jsonify({'ok': False, 'error': 'Nível inválido.'}), 400
    if lvl == 'administrador':
        return jsonify({'ok': False, 'error': 'Administrador possui acesso total e não pode ser alterado.'}), 400
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403

    payload = request.get_json(silent=True) or {}
    sanitized = _sanitize_access_items(payload.get('items') or [])

    try:
        save_level_access(lvl, sanitized)
        return jsonify({'ok': True})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/usuarios/api/access-global')
@login_required
def usuarios_api_get_access_global():
    ensure_schema()
    if not _can_manage_access_policies():
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    try:
        return jsonify({'ok': True, 'items': get_global_access()})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/usuarios/api/access-global')
@login_required
def usuarios_api_save_access_global():
    ensure_schema()
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    payload = request.get_json(silent=True) or {}
    try:
        save_global_access(_sanitize_access_items(payload.get('items') or []))
        return jsonify({'ok': True})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/usuarios/api/access-scope')
@login_required
def usuarios_api_get_access_scope():
    ensure_schema()
    setor = _normalize_setor(request.args.get('setor'))
    nivel = _normalize_nivel(request.args.get('nivel'))
    if not setor or not nivel:
        return jsonify({'ok': False, 'error': 'Setor e nível são obrigatórios.'}), 400
    try:
        items = get_scope_access(setor, nivel)
        return jsonify({'ok': True, 'items': items, 'scope': {'setor': setor, 'nivel': nivel}})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/usuarios/api/access-scope')
@login_required
def usuarios_api_save_access_scope():
    ensure_schema()
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    payload = request.get_json(silent=True) or {}
    setor = _normalize_setor(payload.get('setor'))
    nivel = _normalize_nivel(payload.get('nivel'))
    if not setor or not nivel:
        return jsonify({'ok': False, 'error': 'Setor e nível são obrigatórios.'}), 400
    if nivel == 'administrador':
        return jsonify({'ok': False, 'error': 'Administrador possui acesso total e não pode ser restringido por escopo.'}), 400
    try:
        save_scope_access(setor, nivel, _sanitize_access_items(payload.get('items') or []))
        return jsonify({'ok': True, 'scope': {'setor': setor, 'nivel': nivel}})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/usuarios/api/access-summary/<matricula>')
@login_required
def usuarios_api_access_summary(matricula: str):
    ensure_schema()
    if not _can_manage_access_policies():
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    try:
        mat_int = int(matricula)
    except Exception:
        return jsonify({'ok': False, 'error': 'Matrícula inválida.'}), 400

    user = get_user_by_matricula(mat_int)
    if not user:
        return jsonify({'ok': False, 'error': 'Usuário não encontrado.'}), 404
    try:
        summary = _build_access_summary_for_user(user)
        return jsonify({'ok': True, 'user': user, **summary})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/usuarios/api/password-reset-requests')
@login_required
def usuarios_api_password_reset_requests():
    if not _can_manage_password_reset_requests():
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    scope = (request.args.get('scope') or 'open').strip().lower()
    try:
        data = page_password_reset_requests(scope=scope if scope in {'open', 'closed'} else None,
            q=(request.args.get('q') or '').strip(), status=(request.args.get('status') or '').strip(),
            page=request.args.get('page') or 1, per_page=request.args.get('per_page') or 20)
        response = jsonify({'ok': True, **data, 'scope': scope,
            'can_manage': _can_manage_password_reset_requests(require_interact=True)})
        response.headers['Cache-Control'] = 'no-store'
        return response
    except ValueError:
        return jsonify({'ok': False, 'error': 'Paginação inválida.'}), 400
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/usuarios/api/password-reset-requests/<int:request_id>/decision')
@login_required
def usuarios_api_password_reset_request_decision(request_id: int):
    if not _can_manage_password_reset_requests(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    payload = request.get_json(silent=True) or {}
    action = (payload.get('action') or '').strip().lower()
    notes = (payload.get('notes') or '').strip()
    if action not in {'deny', 'reset_default', 'generate_link'}:
        return jsonify({'ok': False, 'error': 'Ação inválida.'}), 400

    req = get_password_reset_request(request_id)
    if not req:
        return jsonify({'ok': False, 'error': 'Solicitação não encontrada.'}), 404
    if (req.get('status') or '').upper() != 'PENDENTE':
        return jsonify({'ok': False, 'error': 'Esta solicitação já foi tratada.'}), 400

    approver_username = (session.get('username') or '').strip()
    approver_user = core_get_user_by_username(approver_username) if approver_username else None
    approver_user_id = approver_user.get('id') if approver_user else None

    try:
        if action == 'deny':
            update_password_reset_request_decision(
                request_id,
                status='NEGADO',
                decision_type='NEGADO',
                approver_user_id=approver_user_id,
                approver_username=approver_username,
                notes=notes,
            )
            return jsonify({'ok': True, 'status': 'NEGADO'})

        if action == 'reset_default':
            temporary_password = secrets.token_urlsafe(18)
            password_hash = generate_password_hash(temporary_password)
            core_update_user_password(int(req['requester_user_id']), password_hash, temporary=True)
            _sync_usuario_password(req.get('requester_username') or '', password_hash)
            update_password_reset_request_decision(
                request_id,
                status='RESETADO_PADRAO',
                decision_type='PADRAO',
                approver_user_id=approver_user_id,
                approver_username=approver_username,
                notes=notes,
            )
            response = jsonify({'ok': True, 'status': 'RESETADO_PADRAO', 'temporary_password': temporary_password})
            response.headers['Cache-Control'] = 'no-store'
            return response

        token = secrets.token_urlsafe(32)
        expires_at = (brasilia_now() + timedelta(hours=PASSWORD_RESET_LINK_TTL_HOURS)).isoformat()
        create_password_reset(int(req['requester_user_id']), token, expires_at)
        update_password_reset_request_decision(
            request_id,
            status='LINK_GERADO',
            decision_type='LINK',
            approver_user_id=approver_user_id,
            approver_username=approver_username,
            notes=notes,
            reset_token=token,
            reset_expires_at=expires_at,
        )
        response = jsonify({
            'ok': True,
            'status': 'LINK_GERADO',
            'reset_url': url_for('main.reset_password', token=token, _external=True),
            'expires_at': expires_at,
        })
        response.headers['Cache-Control'] = 'no-store'
        return response
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.put('/usuarios/api/<matricula>')
@login_required
def usuarios_api_update(matricula: str):
    ensure_schema()
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    payload = request.get_json(silent=True) or {}
    nome = (payload.get('Nome') or '').strip()
    setor = _normalize_setor(payload.get('Setor'))
    cargo = _normalize_cargo(payload.get('Cargo'))
    nivel = _normalize_nivel(payload.get('Nivel_User') or 'basico') or 'basico'
    extra_sets: list[str] = []
    extra_params: list[str] = []
    try:
        if 'Turno' in payload:
            extra_sets.append('Turno = ?')
            extra_params.append(_normalize_turno(payload.get('Turno')))
        if 'Estacao' in payload:
            extra_sets.append('Estacao = ?')
            extra_params.append(_normalize_estacao(payload.get('Estacao')))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    try:
        mat_int = int(matricula)
    except Exception:
        return jsonify({'ok': False, 'error': 'Matrícula inválida.'}), 400

    if not nome:
        return jsonify({'ok': False, 'error': 'Nome é obrigatório.'}), 400

    # Somente administrador concede ou altera nível/conta de administrador.
    if not _actor_is_admin() and (nivel == 'administrador' or _is_admin_account(mat_int)):
        return jsonify({'ok': False, 'error': 'Somente administrador pode conceder ou alterar contas de administrador.'}), 403

    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        set_clause = ', '.join(['Nome = ?', 'Setor = ?', 'Cargo = ?', 'Nivel_User = ?'] + extra_sets)
        cur.execute(
            f"UPDATE usuarios SET {set_clause} WHERE Matricula = ?",
            (nome, setor, cargo, nivel, *extra_params, mat_int)
        )
        conn.commit()
        conn.close()
        if cur.rowcount == 0:
            return jsonify({'ok': False, 'error': 'Usuário não encontrado.'}), 404
        return jsonify({'ok': True})
    except Exception as e:
        try:
            conn.close()
        except Exception:
            pass
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.delete('/usuarios/api/<matricula>')
@login_required
def usuarios_api_delete(matricula: str):
    ensure_schema()
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    try:
        mat_int = int(matricula)
    except Exception:
        return jsonify({'ok': False, 'error': 'Matrícula inválida.'}), 400

    if mat_int == 0:
        return jsonify({'ok': False, 'error': 'Administrador não pode ser excluído.'}), 400
    if not _actor_is_admin() and _is_admin_account(mat_int):
        return jsonify({'ok': False, 'error': 'Somente administrador pode excluir contas de administrador.'}), 403

    try:
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("DELETE FROM usuario_acessos WHERE matricula = ?", (mat_int,))
        cur.execute("DELETE FROM user_sessions WHERE matricula = ?", (mat_int,))
        cur.execute("DELETE FROM usuarios WHERE Matricula = ?", (mat_int,))
        deleted = cur.rowcount
        conn.commit()
        conn.close()
        if deleted == 0:
            return jsonify({'ok': False, 'error': 'Usuário não encontrado.'}), 404
        # Antes o login em users sobrevivia à exclusão: a pessoa ainda autenticava e a matrícula
        # ficava "indisponível" para um novo registro.
        _revoke_core_login(f"{mat_int:07d}")
        return jsonify({'ok': True})
    except Exception as e:
        try:
            conn.close()
        except Exception:
            pass
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/usuarios/api/reset-password/<matricula>')
@login_required
def usuarios_api_reset_password(matricula: str):
    """Redefine a senha do usuario para o padrao CaoaYYYY@ (ano atual), a pedido do usuario em 27/10/2026.

    A conta fica marcada com password_reset_required; a Solicitacao de Senha (reset_default) continua aleatoria.
    """
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    ensure_schema()
    try:
        mat_int = int(matricula)
    except Exception:
        return jsonify({'ok': False, 'error': 'Matrícula inválida.'}), 400

    if mat_int == 0:
        return jsonify({'ok': False, 'error': 'Não é possível resetar a senha do administrador.'}), 400

    new_password = default_reset_password()
    senha_val = generate_password_hash(new_password)

    try:
        # Atualiza senha na tabela local de usuarios
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("UPDATE usuarios SET Senha = ? WHERE Matricula = ?", (senha_val, mat_int))
        conn.commit()
        affected = cur.rowcount
        conn.close()
        if affected == 0:
            return jsonify({'ok': False, 'error': 'Usuário não encontrado.'}), 404

        # Atualiza também no core.users (credenciais de login)
        try:
            mat_str = f"{mat_int:07d}"
            core = get_conn('core')
            c = core.cursor()
            try:
                c.execute("INSERT INTO users (username, password_hash, password_reset_required, password_reviewed_hash) VALUES (?, ?, 1, ?)", (mat_str, senha_val, senha_val))
            except sqlite3.IntegrityError:
                c.execute("UPDATE users SET password_hash = ?, password_reset_required = 1, password_reviewed_hash = ? WHERE username = ?", (senha_val, senha_val, mat_str))
            core.commit()
            core.close()
        except Exception:
            return jsonify({'ok': False, 'error': 'Falha ao atualizar a credencial de login.'}), 500

        response = jsonify({'ok': True, 'temporary_password': new_password})
        response.headers['Cache-Control'] = 'no-store'
        return response
    except Exception as e:
        try:
            conn.close()
        except Exception:
            pass
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.route('/user/perfil')
@login_required
def user_perfil():
    username = (session.get('username') or '').strip()
    matricula = None
    try:
        if username.isdigit():
            matricula = int(username)
    except Exception:
        matricula = None

    perfil = (session.get('perfil') or '').strip()
    user = {
        'username': username,
        'matricula': username,
        'nome': username,
        'email': session.get('email') or '',
        'perfil': perfil,
        'setor': '',
        'cargo': '',
        'nivel': '',
        'colaborador': '',
    }

    try:
        from . import bd_usuarios
        bd_usuarios.ensure_schema()
        conn = sqlite3.connect(bd_usuarios.DB_PATH)
        cur = conn.cursor()
        if matricula is not None:
            cur.execute(
                "SELECT Nome, Setor, Cargo, Nivel_User, Colaborador FROM usuarios WHERE Matricula = ? LIMIT 1",
                (matricula,)
            )
            row = cur.fetchone()
            if row:
                user.update({
                    'matricula': f"{matricula:07d}",
                    'nome': row[0] or user['nome'],
                    'setor': row[1] or '',
                    'cargo': row[2] or '',
                    'nivel': (row[3] or '').lower(),
                    'colaborador': row[4] or '',
                })
        conn.close()
    except Exception:
        try:
            conn.close()
        except Exception:
            pass

    summary = _build_access_summary_for_user({
        'Matricula': matricula or 0,
        'Nivel_User': user.get('nivel') or '',
        'Setor': user.get('setor') or '',
    }) if matricula is not None else _build_access_summary_for_user(None)

    return render_template('user/perfil.html', user=user, summary=summary, system_name='usuarios')


@bp.post('/user/perfil/change-password')
@login_required
def user_perfil_change_password():
    username = (session.get('username') or '').strip()
    current_password = (request.form.get('current_password') or '').strip()
    new_password = (request.form.get('new_password') or '').strip()
    confirm_password = (request.form.get('confirm_password') or '').strip()

    if not username:
        flash('Sessão inválida. Faça login novamente.', 'warning')
        return redirect(url_for('main.login'))
    if not current_password or not new_password or not confirm_password:
        flash('Preencha todos os campos de senha.', 'warning')
        return redirect(url_for('main.user_perfil'))
    if new_password != confirm_password:
        flash('A nova senha e a confirmação não coincidem.', 'warning')
        return redirect(url_for('main.user_perfil'))
    if password_error(new_password):
        flash(password_error(new_password), 'warning')
        return redirect(url_for('main.user_perfil'))
    if new_password == current_password:
        flash('Escolha uma senha diferente da senha atual.', 'warning')
        return redirect(url_for('main.user_perfil'))

    core_user = core_get_user_by_username(username)
    if not core_user or not check_password_hash(core_user.get('password_hash') or '', current_password):
        flash('Senha atual inválida.', 'danger')
        return redirect(url_for('main.user_perfil'))

    try:
        password_hash = generate_password_hash(new_password)
        core_update_user_password(int(core_user['id']), password_hash)
        _sync_usuario_password(username, password_hash)
        if session.pop('password_change_required', None):
            flash('Senha atualizada com sucesso. Acesso liberado.', 'success')
            return redirect(url_for('main.select_system'))
        flash('Senha atualizada com sucesso.', 'success')
    except Exception:
        flash('Falha ao atualizar a senha.', 'danger')
    return redirect(url_for('main.user_perfil'))


@bp.route('/usuarios/cadastro', methods=['GET', 'POST'])
@login_required
def usuarios_cadastro():
    ensure_schema()
    if request.method == 'POST':
        nome = (request.form.get('nome') or '').strip()
        matricula = (request.form.get('matricula') or '').strip()
        senha = (request.form.get('senha') or '').strip()
        setor = _normalize_setor(request.form.get('setor'))
        cargo = _normalize_cargo(request.form.get('cargo'))
        # Nível padrão para novos usuários
        nivel = 'basico'
        try:
            turno = _normalize_turno(request.form.get('turno'))
            estacao = _normalize_estacao(request.form.get('estacao'))
        except ValueError as exc:
            flash(str(exc), 'warning')
            return _render_user_form_template(registration_mode='internal')

        if not nome or not matricula or not senha or not setor or not cargo:
            flash('Preencha Nome, Matrícula, Senha, Setor e Cargo.', 'warning')
            return _render_user_form_template(registration_mode='internal')
        # validar matrícula numérica e com até 7 dígitos
        try:
            mat_int = int(matricula)
        except ValueError:
            flash('Matrícula deve ser numérica.', 'warning')
            return _render_user_form_template(registration_mode='internal')
        if mat_int < 0 or mat_int > 9999999:
            flash('Matrícula deve ter no máximo 7 dígitos.', 'warning')
            return _render_user_form_template(registration_mode='internal')
        mat_str = f"{mat_int:07d}"

        if password_error(senha):
            flash(password_error(senha), 'warning')
            return _render_user_form_template(registration_mode='internal')
        senha_val = generate_password_hash(senha)

        try:
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO usuarios (Nome, Matricula, Senha, Setor, Cargo, Nivel_User, Turno, Estacao)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (nome, mat_int, senha_val, setor, cargo, nivel, turno, estacao)
            )
            conn.commit()
            # obter colaborador calculado
            rid = cur.lastrowid
            cur.execute("SELECT Colaborador FROM usuarios WHERE rowid = ?", (rid,))
            row = cur.fetchone()
            colaborador = row[0] if row else ''
            conn.close()

            # Criar/atualizar credencial no core.users usando a matrícula como username (7 dígitos)
            try:
                core = get_conn('core')
                c = core.cursor()
                # tenta inserir
                c.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", (mat_str, senha_val))
                core.commit()
                core.close()
            except sqlite3.IntegrityError:
                # usuário já existe: atualizar a senha
                try:
                    core = get_conn('core')
                    c = core.cursor()
                    c.execute("UPDATE users SET password_hash = ? WHERE username = ?", (senha_val, mat_str))
                    core.commit()
                    core.close()
                except Exception:
                    pass
            flash(f'Usuário cadastrado: {colaborador}', 'success')
            return redirect(url_for('main.usuarios_cadastro'))
        except sqlite3.IntegrityError:
            flash('Matrícula já cadastrada.', 'danger')
        except Exception as e:
            try:
                conn.close()
            except Exception:
                pass
            flash(f'Erro ao salvar: {e}', 'danger')
        return _render_user_form_template(registration_mode='internal')

    return _render_user_form_template(registration_mode='internal')


@bp.route('/usuarios/registro', methods=['GET', 'POST'])
def usuarios_registro():
    """Registro público: cria usuário com matrícula como login. Admin define nível depois."""
    ensure_schema()
    if request.method == 'POST':
        nome = (request.form.get('nome') or '').strip()
        matricula = (request.form.get('matricula') or '').strip()
        senha = (request.form.get('senha') or '').strip()
        setor = _normalize_setor(request.form.get('setor'))
        cargo = _normalize_cargo(request.form.get('cargo'))
        # Registro público nasce pendente: não loga até alguém com Usuários › Acessos definir o nível.
        nivel = PENDING_LEVEL
        try:
            turno = _normalize_turno(request.form.get('turno'))
            estacao = _normalize_estacao(request.form.get('estacao'))
        except ValueError as exc:
            flash(str(exc), 'warning')
            return _render_public_registration_form()

        if not nome or not matricula or not senha or not setor or not cargo:
            flash('Preencha Nome, Matrícula, Senha, Setor e Cargo.', 'warning')
            return _render_public_registration_form()
        try:
            mat_int = int(matricula)
        except ValueError:
            flash('Matrícula deve ser numérica.', 'warning')
            return _render_public_registration_form()
        if mat_int < 0 or mat_int > 9999999:
            flash('Matrícula deve ter no máximo 7 dígitos.', 'warning')
            return _render_public_registration_form()
        mat_str = f"{mat_int:07d}"

        if password_error(senha):
            flash(password_error(senha), 'warning')
            return _render_public_registration_form()
        # Login sem cadastro em usuarios = conta excluída: a matrícula pode ser registrada de novo
        # (a conta volta pendente de aprovação). Conta ativa nunca tem a senha trocada pelo registro.
        existing_login = core_get_user_by_username(mat_str)
        if mat_int == 0 or get_user_by_matricula(mat_int):
            flash('Matrícula indisponível. Utilize a recuperação de senha.', 'warning')
            return _render_public_registration_form()
        senha_val = generate_password_hash(senha)

        try:
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO usuarios (Nome, Matricula, Senha, Setor, Cargo, Nivel_User, Turno, Estacao)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (nome, mat_int, senha_val, setor, cargo, nivel, turno, estacao)
            )
            conn.commit()
            rid = cur.lastrowid
            cur.execute("SELECT Colaborador FROM usuarios WHERE rowid = ?", (rid,))
            row = cur.fetchone()
            colaborador = row[0] if row else ''
            conn.close()

            # O cadastro pendente já existe, então o login (novo ou reaproveitado) só entra após aprovação.
            if existing_login:
                core_update_user_password(int(existing_login['id']), senha_val)
            else:
                core = get_conn('core')
                try:
                    core.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", (mat_str, senha_val))
                    core.commit()
                except sqlite3.IntegrityError:
                    core.rollback()
                    flash('Matrícula indisponível. Utilize a recuperação de senha.', 'warning')
                    return redirect(url_for('main.login'))
                finally:
                    core.close()
            flash(f'Registro criado: {colaborador}. Aguarde a aprovação de um administrador para acessar.', 'success')
            return redirect(url_for('main.login'))
        except sqlite3.IntegrityError:
            flash('Matrícula já cadastrada.', 'danger')
        except Exception as e:
            try:
                conn.close()
            except Exception:
                pass
            flash(f'Erro ao salvar: {e}', 'danger')
        return _render_public_registration_form()

    return _render_public_registration_form()
