from flask import render_template, request, redirect, url_for, session, flash
from . import bp
import sqlite3
from ..db_sqlite import (
    get_user_by_username,
    get_user_by_id,
    get_reset_by_token,
    create_password_reset_request,
    mark_password_reset_request_token_used,
    update_user_password,
)
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import datetime, timedelta, timezone
from app.auth_security import LEGACY_PASSWORDS, LOGIN_THROTTLE, password_error


def _is_pending_account(username: str) -> bool:
    """Registro público aguardando aprovação (Nivel_User = 'pendente')."""
    if not str(username or '').isdigit():
        return False
    try:
        from .usuarios.bd_usuarios import get_user_by_matricula
        user = get_user_by_matricula(int(username)) or {}
    except Exception:
        return False  # falha de leitura não deve impedir login de contas existentes
    return str(user.get('Nivel_User') or '').strip().lower() == 'pendente'


def _sync_usuarios_password(username: str, password_hash: str) -> None:
    try:
        if not str(username or '').isdigit():
            return
        from .usuarios.bd_usuarios import ensure_schema as ensure_user_schema, DB_PATH as USERS_DB_PATH
        ensure_user_schema()
        conn = sqlite3.connect(USERS_DB_PATH)
        try:
            cur = conn.cursor()
            cur.execute("UPDATE usuarios SET Senha = ? WHERE Matricula = ?", (password_hash, int(username)))
            conn.commit()
        finally:
            conn.close()
    except Exception:
        return


@bp.route('/')
def root():
    if session.get('user_id'):
        return redirect(url_for('main.select_system'))
    return redirect(url_for('main.login'))


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        # Normalize username: if numeric and shorter than 7, left-pad with zeros to 7 digits
        try:
            if username.isdigit():
                n = int(username)
                if 0 <= n <= 9999999:
                    username = f"{n:07d}"
        except Exception:
            pass
        password = request.form.get('password') or ''
        client_ip = request.remote_addr or '-'
        retry_after = LOGIN_THROTTLE.retry_after(client_ip, username)
        if retry_after:
            minutes = max(1, -(-retry_after // 60))
            flash(f'Muitas tentativas de login. Tente novamente em {minutes} min.', 'danger')
            return render_template('login.html'), 429
        user = get_user_by_username(username)
        if user and check_password_hash(user['password_hash'], password):
            LOGIN_THROTTLE.success(client_ip, username)
            if _is_pending_account(user['username']):
                flash('Conta aguardando aprovação de um administrador.', 'warning')
                return render_template('login.html'), 403
            session.clear()
            must_change = password in LEGACY_PASSWORDS or bool(user.get('password_reset_required'))
            if password in LEGACY_PASSWORDS:
                update_user_password(user['id'], user['password_hash'], temporary=True)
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
        LOGIN_THROTTLE.fail(client_ip, username)
        flash('Matrícula ou senha inválida.', 'danger')
    return render_template('login.html')


@bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('main.login'))


@bp.route('/forgot', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        reason = (request.form.get('reason') or '').strip()
        # normalize to 7-digit if numeric
        try:
            if username.isdigit():
                n = int(username)
                if 0 <= n <= 9999999:
                    username = f"{n:07d}"
        except Exception:
            pass
        user = get_user_by_username(username)
        # Always behave as if successful to avoid user enumeration.
        if user:
            try:
                requester_name = ''
                requester_setor = ''
                requester_nivel = ''
                if username.isdigit():
                    from .usuarios.bd_usuarios import get_user_by_matricula, ensure_schema as ensure_user_schema
                    ensure_user_schema()
                    requester = get_user_by_matricula(int(username))
                    if requester:
                        requester_name = requester.get('Nome') or ''
                        requester_setor = requester.get('Setor') or ''
                        requester_nivel = requester.get('Nivel_User') or ''
                create_password_reset_request(
                    user['id'],
                    username,
                    requester_name=requester_name,
                    requester_setor=requester_setor,
                    requester_nivel=requester_nivel,
                    reason=reason,
                )
            except Exception:
                # If DB issue occurs, keep the response generic.
                pass
        flash('Se a matrícula existir, a solicitação será enviada para aprovação da liderança responsável.', 'info')
        return redirect(url_for('main.forgot_password'))
    return render_template('forgot.html')


@bp.route('/reset/<token>', methods=['GET', 'POST'])
def reset_password(token: str):
    rec = get_reset_by_token(token)
    # Validate token
    valid = False
    user_id = None
    if rec and rec.get('used_at') is None:
        try:
            exp = datetime.fromisoformat(rec['expires_at'])
            now = datetime.now(exp.tzinfo or timezone.utc)
            if now <= exp:
                valid = True
                user_id = rec['user_id']
        except Exception:
            valid = False
    if not valid:
        flash('Link de redefinição inválido ou expirado.', 'danger')
        return redirect(url_for('main.forgot_password'))

    if request.method == 'POST':
        p1 = (request.form.get('password') or '').strip()
        p2 = (request.form.get('confirm') or '').strip()
        if password_error(p1):
            flash(password_error(p1), 'warning')
            return render_template('reset_password.html')
        if p1 != p2:
            flash('As senhas não coincidem.', 'warning')
            return render_template('reset_password.html')
        # update password and mark token used
        try:
            password_hash = generate_password_hash(p1)
            update_user_password(user_id, password_hash)
            user = get_user_by_id(user_id)
            if user:
                _sync_usuarios_password(user.get('username') or '', password_hash)
            # mark token used via direct SQL helper to avoid import cycle
            from ..db_sqlite import mark_reset_used
            mark_reset_used(token)
            mark_password_reset_request_token_used(token)
            flash('Senha redefinida com sucesso. Faça login.', 'success')
            return redirect(url_for('main.login'))
        except Exception:
            flash('Falha ao redefinir senha. Tente novamente.', 'danger')
            return render_template('reset_password.html')

    return render_template('reset_password.html')
