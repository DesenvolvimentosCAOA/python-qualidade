from flask import render_template, session, request, redirect, url_for, flash, jsonify, abort
from app.routes import bp, login_required
from app import nav
from .bd_usuarios import (
    ensure_schema,
    DB_PATH,
    list_all_users,
    list_users_page,
    list_user_filters,
    get_user_access,
    save_user_access,
    get_estacao_access,
    save_estacao_access,
    get_global_access,
    save_global_access,
    get_scope_access,
    save_scope_access,
    get_cargo_access,
    touch_online_user,
    list_online_users,
    get_user_by_matricula,
    TURNO_OPTIONS,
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
from app.auth_security import PASSWORD_MIN_LENGTH, password_error
from app.common import catalogo_usuarios as _catalogo
from app.common import estacoes as _estacoes
from app.services.usuarios.index import (
    _normalize_cargo,
    _normalize_setor,
    _sanitize_access_items,
)
from app.services import email_envio
from app.services.usuarios import index as _servico
from app.services.usuarios import index_acoes as _acoes
from app.services.usuarios.index_acoes import PASSWORD_RESET_LINK_TTL_HOURS, PENDING_STATION  # noqa: F401 (PENDING_STATION: testes)
from app.web import responder


def _revoke_core_login(mat_str: str) -> None:
    return _servico._revoke_core_login(mat_str, get_conn=get_conn)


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
        'setores': _catalogo.setores(),
        'cargos': _catalogo.cargos(),
        'turnos': TURNO_OPTIONS,
        'password_min_length': PASSWORD_MIN_LENGTH,
        'estacoes_por_setor': _estacoes.ESTACOES_POR_SETOR,
        'pode_atribuir_admin': bool(session.get('username')) and _actor_is_admin(),
        'registration_mode': 'internal',
        'page_title': 'Cadastro de Usuários',
        'page_subtitle': 'O novo usuário recebe somente os acessos liberados em Acessos para o seu setor, cargo, estações e liberações individuais.',
        'submit_label': 'Salvar',
        'back_href': url_for('main.usuarios_index') if session.get('username') else url_for('main.login'),
        'back_label': 'Voltar',
    }
    context.update(extra_context)
    return render_template('usuarios/cadastro.html', **context)


def _can_manage_password_reset_requests(require_interact: bool = False) -> bool:
    return _servico._can_manage_password_reset_requests(
        require_interact,
        get_profile_and_permissions=get_profile_and_permissions,
        user_can_access=user_can_access)


def _can_manage_access_policies(require_interact: bool = False) -> bool:
    return _servico._can_manage_access_policies(
        require_interact,
        get_profile_and_permissions=get_profile_and_permissions,
        user_can_access=user_can_access)


def _actor_is_admin() -> bool:
    profile, _perms = get_profile_and_permissions()
    return bool(profile.get('is_admin'))


def _is_admin_account(mat_int: int) -> bool:
    if mat_int == 0:
        return True
    user = get_user_by_matricula(mat_int) or {}
    return _estacoes.tem(user.get('Estacao'), _estacoes.ADMINISTRADOR)


def _sync_usuario_password(username: str, password_hash: str) -> None:
    return _servico._sync_usuario_password(username, password_hash, DB_PATH=DB_PATH)


def _build_access_summary_for_user(user: dict | None) -> dict:
    return _servico._build_access_summary_for_user(
        user,
        get_global_access=get_global_access,
        get_estacao_access=get_estacao_access, get_scope_access=get_scope_access,
        get_user_access=get_user_access, get_cargo_access=get_cargo_access)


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
    nav_config, system_titles = _servico.nav_para_acessos()
    return render_template('usuarios/acessos.html', system_name='usuarios', nav_config=nav_config, system_titles=system_titles,
                           pode_atribuir_admin=_actor_is_admin())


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
        cargo = (request.args.get('cargo') or '').strip()
        turno = (request.args.get('turno') or '').strip()
        estacao = (request.args.get('estacao') or '').strip()
        data = list_users_page(page=page, per_page=per_page, q=q, setor=setor, cargo=cargo,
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


@bp.get('/usuarios/api/access-estacao/<estacao>')
@login_required
def usuarios_api_get_access_estacao(estacao: str):
    ensure_schema()
    chave = (estacao or '').strip().upper()
    if chave == _estacoes.ADMINISTRADOR:
        return jsonify({'ok': True, 'admin': True, 'items': []})
    try:
        return jsonify({'ok': True, 'admin': False, 'items': get_estacao_access(chave)})
    except ValueError as e:
        return jsonify({'ok': False, 'error': str(e)}), 400
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/usuarios/api/access-estacao/<estacao>')
@login_required
def usuarios_api_save_access_estacao(estacao: str):
    ensure_schema()
    chave = (estacao or '').strip().upper()
    if chave == _estacoes.ADMINISTRADOR:
        return jsonify({'ok': False, 'error': 'Administrador possui acesso total e não pode ser alterado.'}), 400
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    payload = request.get_json(silent=True) or {}
    try:
        save_estacao_access(chave, _sanitize_access_items(payload.get('items') or []))
        return jsonify({'ok': True})
    except ValueError as e:
        return jsonify({'ok': False, 'error': str(e)}), 400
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
    cargo = _normalize_cargo(request.args.get('cargo'))
    if not setor:
        return jsonify({'ok': False, 'error': 'Setor é obrigatório (o cargo é opcional).'}), 400
    try:
        items = get_scope_access(setor, cargo)
        return jsonify({'ok': True, 'items': items, 'scope': {'setor': setor, 'cargo': cargo}})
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
    cargo = _normalize_cargo(payload.get('cargo'))
    if not setor:
        return jsonify({'ok': False, 'error': 'Setor é obrigatório (o cargo é opcional).'}), 400
    try:
        save_scope_access(setor, cargo, _sanitize_access_items(payload.get('items') or []))
        return jsonify({'ok': True, 'scope': {'setor': setor, 'cargo': cargo}})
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
    corpo, status = _acoes.decidir_solicitacao_senha(
        request_id, request.get_json(silent=True) or {},
        usuario=session.get('username') or '', agora=brasilia_now,
        montar_url=lambda token: email_envio.url_acessivel(url_for('main.reset_password', token=token, _external=True)),
        buscar_solicitacao=get_password_reset_request, buscar_login=core_get_user_by_username,
        registrar_decisao=update_password_reset_request_decision,
        atualizar_senha_core=core_update_user_password, criar_reset=create_password_reset,
        sincronizar_senha=_sync_usuario_password,
        buscar_email=lambda mat: (get_user_by_matricula(int(mat)) or {}).get('Email') if str(mat).isdigit() else '',
        enviar_link=lambda email, url, expira, nome: email_envio.enviar_link_redefinicao(email, url, expira, nome=nome))
    response = responder(corpo, status)
    if status == 200 and corpo.get('status') in ('RESETADO_PADRAO', 'LINK_GERADO'):
        response.headers['Cache-Control'] = 'no-store'
    return response


@bp.put('/usuarios/api/<matricula>')
@login_required
def usuarios_api_update(matricula: str):
    ensure_schema()
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    return responder(*_acoes.atualizar_usuario(
        matricula, request.get_json(silent=True) or {},
        db_path=DB_PATH, ator_admin=_actor_is_admin, is_admin_account=_is_admin_account))


@bp.delete('/usuarios/api/<matricula>')
@login_required
def usuarios_api_delete(matricula: str):
    ensure_schema()
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    return responder(*_acoes.excluir_usuario(
        matricula, db_path=DB_PATH, ator_admin=_actor_is_admin,
        is_admin_account=_is_admin_account, revogar_login=_revoke_core_login))


@bp.post('/usuarios/api/reset-password/<matricula>')
@login_required
def usuarios_api_reset_password(matricula: str):
    """Redefine a senha do usuario para o padrao CaoaYYYY@ (ano atual), a pedido do usuario em 27/10/2026.

    A conta fica marcada com password_reset_required; a Solicitacao de Senha (reset_default) continua aleatoria.
    """
    if not _can_manage_access_policies(require_interact=True):
        return jsonify({'ok': False, 'error': 'Acesso negado.'}), 403
    ensure_schema()
    corpo, status = _acoes.resetar_senha(matricula, db_path=DB_PATH, get_conn=get_conn)
    response = responder(corpo, status)
    if status == 200:
        response.headers['Cache-Control'] = 'no-store'
    return response


@bp.route('/user/perfil')
@login_required
def user_perfil():
    from . import bd_usuarios
    user, summary = _acoes.carregar_perfil(
        (session.get('username') or '').strip(), (session.get('perfil') or '').strip(), session.get('email') or '',
        ensure_usuarios=bd_usuarios.ensure_schema, db_path=bd_usuarios.DB_PATH,
        montar_resumo=_build_access_summary_for_user)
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
        mensagem, categoria, redirecionar = _acoes.cadastrar_usuario(request.form, db_path=DB_PATH, get_conn=get_conn, ator_admin=_actor_is_admin)
        flash(mensagem, categoria)
        if redirecionar:
            return redirect(url_for('main.usuarios_cadastro'))
    return _render_user_form_template(registration_mode='internal')


@bp.route('/usuarios/registro', methods=['GET', 'POST'])
def usuarios_registro():
    """Registro público: cria usuário com matrícula como login. Admin define as estações ao aprovar."""
    ensure_schema()
    if request.method == 'POST':
        mensagem, categoria, redirecionar = _acoes.registrar_publico(
            request.form, db_path=DB_PATH, get_conn=get_conn, buscar_login=core_get_user_by_username,
            atualizar_senha_core=core_update_user_password, buscar_usuario=get_user_by_matricula)
        flash(mensagem, categoria)
        if redirecionar:
            return redirect(url_for('main.login'))
    return _render_public_registration_form()
