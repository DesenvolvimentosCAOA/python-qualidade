"""Regras de negocio de login e recuperação de senha (sem HTTP).

Usado pelas rotas em app/routes/auth.py; pode ser testado sem Flask. Sessão, flash e redirecionamentos ficam na rota;
os acessos ao banco (`buscar_usuario`, `atualizar_senha` etc.) vêm da rota, onde os testes trocam esses nomes."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from app.auth_security import LEGACY_PASSWORDS, password_error
from app.common import estacoes as _estacoes


def normalizar_matricula(username: str) -> str:
    """Matrícula numérica com até 7 dígitos vira 7 dígitos com zeros à esquerda; outros textos ficam como estão."""
    username = (username or '').strip()
    try:
        if username.isdigit():
            n = int(username)
            if 0 <= n <= 9999999:
                username = f"{n:07d}"
    except Exception:
        pass
    return username


def conta_pendente(username: str, *, buscar_matricula) -> bool:
    """Registro público aguardando aprovação (estação PENDENTE)."""
    if not str(username or '').isdigit():
        return False
    try:
        user = buscar_matricula(int(username)) or {}
    except Exception:
        return False  # falha de leitura não deve impedir login de contas existentes
    return _estacoes.tem(user.get('Estacao'), _estacoes.PENDENTE)


def sincronizar_senha_usuarios(username: str, password_hash: str, *, garantir_schema, db_path) -> None:
    """Espelha a nova senha na tabela usuarios (somente matrículas numéricas); falhas não interrompem."""
    try:
        if not str(username or '').isdigit():
            return
        garantir_schema()
        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("UPDATE usuarios SET Senha = ? WHERE Matricula = ?", (password_hash, int(username)))
            conn.commit()
        finally:
            conn.close()
    except Exception:
        return


def avaliar_login(username: str, password: str, ip: str, *, throttle, buscar_usuario, buscar_matricula, atualizar_senha):
    """Confere o login. Devolve (resultado, dado, usuario):
    ('bloqueado', minutos, None) · ('pendente', None, usuario) · ('invalido', None, None) · ('ok', trocar_senha, usuario)."""
    retry_after = throttle.retry_after(ip, username)
    if retry_after:
        return 'bloqueado', max(1, -(-retry_after // 60)), None
    user = buscar_usuario(username)
    if user and check_password_hash(user['password_hash'], password):
        throttle.success(ip, username)
        if conta_pendente(user['username'], buscar_matricula=buscar_matricula):
            return 'pendente', None, user
        must_change = password in LEGACY_PASSWORDS or bool(user.get('password_reset_required'))
        if password in LEGACY_PASSWORDS:
            atualizar_senha(user['id'], user['password_hash'], temporary=True)
        return 'ok', must_change, user
    throttle.fail(ip, username)
    return 'invalido', None, None


def solicitar_redefinicao(username: str, reason: str, *, buscar_usuario, buscar_matricula, garantir_usuarios, criar_pedido):
    """Registra o pedido de redefinição e o devolve (None se não houve). Silencioso para não revelar se a matrícula existe."""
    user = buscar_usuario(username)
    if not user:
        return None
    try:
        requester_name = ''
        requester_setor = ''
        requester_cargo = ''
        if username.isdigit():
            garantir_usuarios()
            requester = buscar_matricula(int(username))
            if requester:
                requester_name = requester.get('Nome') or ''
                requester_setor = requester.get('Setor') or ''
                requester_cargo = requester.get('Cargo') or ''
        return criar_pedido(
            user['id'],
            username,
            requester_name=requester_name,
            requester_setor=requester_setor,
            requester_cargo=requester_cargo,
            reason=reason,
        )
    except Exception:
        # Falha de banco mantém a resposta genérica.
        return None


def usuario_do_token(rec: dict | None):
    """user_id do link de redefinição se ele existe, não foi usado e não expirou; senão None."""
    if rec and rec.get('used_at') is None:
        try:
            exp = datetime.fromisoformat(rec['expires_at'])
            now = datetime.now(exp.tzinfo or timezone.utc)
            if now <= exp:
                return rec['user_id']
        except Exception:
            return None
    return None


def redefinir_senha(token: str, user_id, password: str, confirm: str, *, atualizar_senha, buscar_usuario_id,
                    sincronizar_usuarios, marcar_token_usado, marcar_pedido_usado):
    """Troca a senha pelo link. Devolve (ok, mensagem, categoria); mensagem vazia quando ok é 'Senha redefinida...'."""
    p1 = (password or '').strip()
    p2 = (confirm or '').strip()
    if password_error(p1):
        return False, password_error(p1), 'warning'
    if p1 != p2:
        return False, 'As senhas não coincidem.', 'warning'
    try:
        password_hash = generate_password_hash(p1)
        atualizar_senha(user_id, password_hash)
        user = buscar_usuario_id(user_id)
        if user:
            sincronizar_usuarios(user.get('username') or '', password_hash)
        marcar_token_usado(token)
        marcar_pedido_usado(token)
        return True, 'Senha redefinida com sucesso. Faça login.', 'success'
    except Exception:
        return False, 'Falha ao redefinir senha. Tente novamente.', 'danger'
