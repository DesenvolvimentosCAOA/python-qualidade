from flask import render_template, request, redirect, url_for, session, flash
from . import bp
from ..db_sqlite import (
    get_user_by_username,
    get_user_by_id,
    get_reset_by_token,
    create_password_reset_request,
    mark_password_reset_request_token_used,
    update_user_password,
)
from app.auth_security import LOGIN_THROTTLE
from app.services import auth as _servico


def _buscar_matricula(matricula: int):
    from .usuarios.bd_usuarios import get_user_by_matricula
    return get_user_by_matricula(matricula)


def _enviar_link_direto(pedido) -> None:
    """E-mail @caoamontadora.com.br recebe o link já; senão o pedido segue para aprovação (app/services/usuarios/index_acoes.py)."""
    from app.db_sqlite import create_password_reset, update_password_reset_request_decision
    from app.services import email_envio
    from app.services.usuarios.index_acoes import enviar_link_direto
    from app.timezone_utils import brasilia_now
    try:
        enviar_link_direto(
            pedido, agora=brasilia_now,
            montar_url=lambda token: email_envio.url_acessivel(url_for('main.reset_password', token=token, _external=True)),
            buscar_email=lambda mat: (_buscar_matricula(int(mat)) or {}).get('Email') if str(mat).isdigit() else '',
            criar_reset=create_password_reset, registrar_decisao=update_password_reset_request_decision,
            enviar_link=lambda email, url, expira, nome: email_envio.enviar_link_redefinicao(email, url, expira, nome=nome))
    except Exception:  # noqa: BLE001 - o pedido continua PENDENTE e a resposta, genérica
        import logging
        logging.getLogger(__name__).exception('Falha no envio direto do link de redefinição.')


def _is_pending_account(username: str) -> bool:
    """Registro público aguardando aprovação (estação PENDENTE)."""
    return _servico.conta_pendente(username, buscar_matricula=_buscar_matricula)


def _sync_usuarios_password(username: str, password_hash: str) -> None:
    try:
        from .usuarios.bd_usuarios import ensure_schema as ensure_user_schema, DB_PATH as USERS_DB_PATH
    except Exception:
        return
    _servico.sincronizar_senha_usuarios(
        username, password_hash, garantir_schema=ensure_user_schema, db_path=USERS_DB_PATH)


@bp.route('/')
def root():
    if session.get('user_id'):
        return redirect(url_for('main.select_system'))
    return redirect(url_for('main.login'))


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        # Matrícula numérica com menos de 7 dígitos é completada com zeros à esquerda
        username = _servico.normalizar_matricula(request.form.get('username'))
        password = request.form.get('password') or ''
        resultado, dado, user = _servico.avaliar_login(
            username, password, request.remote_addr or '-',
            throttle=LOGIN_THROTTLE, buscar_usuario=get_user_by_username,
            buscar_matricula=_buscar_matricula, atualizar_senha=update_user_password)
        if resultado == 'bloqueado':
            flash(f'Muitas tentativas de login. Tente novamente em {dado} min.', 'danger')
            return render_template('login.html'), 429
        if resultado == 'pendente':
            flash('Conta aguardando aprovação de um administrador.', 'warning')
            return render_template('login.html'), 403
        if resultado == 'ok':
            must_change = dado
            session.clear()
            session['user_id'] = user['id']
            session['username'] = user['username']
            if must_change:
                # Senha padrão/reset: só acessa o Perfil até trocar (enforce_password_change).
                session['password_change_required'] = True
            if user['username'] == '0000000':
                session['perfil'] = 'Administrador'
            if str(user['username'] or '').isdigit():
                try:
                    from .usuarios.bd_usuarios import record_login
                    record_login(int(user['username']))
                except Exception:
                    pass  # contagem de acessos nunca bloqueia o login
            if must_change:
                flash('Defina uma nova senha pessoal para continuar.', 'warning')
                return redirect(url_for('main.user_perfil'))
            flash('Login realizado com sucesso.', 'success')
            return redirect(url_for('main.select_system'))
        flash('Matrícula ou senha inválida.', 'danger')
    return render_template('login.html')


@bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('main.login'))


@bp.route('/forgot', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        username = _servico.normalizar_matricula(request.form.get('username'))
        reason = (request.form.get('reason') or '').strip()
        from .usuarios.bd_usuarios import ensure_schema as ensure_user_schema
        pedido = _servico.solicitar_redefinicao(
            username, reason, buscar_usuario=get_user_by_username, buscar_matricula=_buscar_matricula,
            garantir_usuarios=ensure_user_schema, criar_pedido=create_password_reset_request)
        if pedido:
            _enviar_link_direto(pedido)
        flash('Se a matrícula existir, o link chega ao e-mail corporativo cadastrado; nos demais casos a solicitação '
              'segue para aprovação da liderança responsável.', 'info')
        return redirect(url_for('main.forgot_password'))
    return render_template('forgot.html')


@bp.route('/reset/<token>', methods=['GET', 'POST'])
def reset_password(token: str):
    user_id = _servico.usuario_do_token(get_reset_by_token(token))
    if user_id is None:
        flash('Link de redefinição inválido ou expirado.', 'danger')
        return redirect(url_for('main.forgot_password'))

    if request.method == 'POST':
        from ..db_sqlite import mark_reset_used
        ok, mensagem, categoria = _servico.redefinir_senha(
            token, user_id, request.form.get('password'), request.form.get('confirm'),
            atualizar_senha=update_user_password, buscar_usuario_id=get_user_by_id,
            sincronizar_usuarios=_sync_usuarios_password, marcar_token_usado=mark_reset_used,
            marcar_pedido_usado=mark_password_reset_request_token_used)
        flash(mensagem, categoria)
        if ok:
            return redirect(url_for('main.login'))
        return render_template('reset_password.html')

    return render_template('reset_password.html')
