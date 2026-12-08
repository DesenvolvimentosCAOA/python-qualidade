"""Regras de negocio de usuarios > index: editar, excluir e redefinir senha de usuário, decidir pedido de senha,
perfil e cadastro/registro (sem HTTP).

Usado pelas rotas em app/routes/usuarios/index.py; pode ser testado sem Flask.
Permissões (403) ficam na rota. `db_path`, `get_conn`, `ator_admin`, `is_admin_account` e os acessos ao banco
`core` vêm da rota (os testes trocam esses nomes lá). As funções JSON devolvem (corpo, status); as de formulário
devolvem (mensagem, categoria, redirecionar)."""
from __future__ import annotations

import secrets
import sqlite3
from datetime import timedelta

from werkzeug.security import generate_password_hash

from app.auth_security import default_reset_password, password_error
from app.common import estacoes as _estacoes
from app.services.email_envio import mascarar, normalizar_email
from app.services.usuarios.bd_usuarios import _normalize_estacoes, _normalize_turno
from app.services.usuarios.index import _normalize_cargo, _normalize_setor

PASSWORD_RESET_LINK_TTL_HOURS = 48
# E-mail do cadastro nesse domínio recebe o link de redefinição na hora, sem aprovação da liderança.
DOMINIO_ENVIO_DIRETO = '@caoamontadora.com.br'
PENDING_STATION = _estacoes.PENDENTE


def atualizar_usuario(matricula: str, payload: dict, *, db_path, ator_admin, is_admin_account):
    nome = (payload.get('Nome') or '').strip()
    setor = _normalize_setor(payload.get('Setor'))
    cargo = _normalize_cargo(payload.get('Cargo'))
    extra_sets: list[str] = []
    extra_params: list[str] = []
    estacoes = ''
    try:
        if 'Turno' in payload:
            extra_sets.append('Turno = ?')
            extra_params.append(_normalize_turno(payload.get('Turno')))
        if 'Estacao' in payload:
            estacoes = _normalize_estacoes(payload.get('Estacao'))
            extra_sets.append('Estacao = ?')
            extra_params.append(estacoes)
        if 'Email' in payload:
            extra_sets.append('Email = ?')
            extra_params.append(normalizar_email(payload.get('Email')))
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400

    try:
        mat_int = int(matricula)
    except Exception:
        return {'ok': False, 'error': 'Matrícula inválida.'}, 400

    if not nome:
        return {'ok': False, 'error': 'Nome é obrigatório.'}, 400

    # Somente administrador concede a estação ADMINISTRADOR ou altera conta de administrador.
    if not ator_admin() and (_estacoes.ADMINISTRADOR in _estacoes.separar(estacoes) or is_admin_account(mat_int)):
        return {'ok': False, 'error': 'Somente administrador pode conceder ou alterar contas de administrador.'}, 403

    try:
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        set_clause = ', '.join(['Nome = ?', 'Setor = ?', 'Cargo = ?'] + extra_sets)
        cur.execute(
            f"UPDATE usuarios SET {set_clause} WHERE Matricula = ?",
            (nome, setor, cargo, *extra_params, mat_int)
        )
        conn.commit()
        conn.close()
        if cur.rowcount == 0:
            return {'ok': False, 'error': 'Usuário não encontrado.'}, 404
        return {'ok': True}, 200
    except Exception as e:
        try:
            conn.close()
        except Exception:
            pass
        return {'ok': False, 'error': str(e)}, 500


def excluir_usuario(matricula: str, *, db_path, ator_admin, is_admin_account, revogar_login):
    try:
        mat_int = int(matricula)
    except Exception:
        return {'ok': False, 'error': 'Matrícula inválida.'}, 400

    if mat_int == 0:
        return {'ok': False, 'error': 'Administrador não pode ser excluído.'}, 400
    if not ator_admin() and is_admin_account(mat_int):
        return {'ok': False, 'error': 'Somente administrador pode excluir contas de administrador.'}, 403

    try:
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("DELETE FROM usuario_acessos WHERE matricula = ?", (mat_int,))
        cur.execute("DELETE FROM user_sessions WHERE matricula = ?", (mat_int,))
        cur.execute("DELETE FROM usuarios WHERE Matricula = ?", (mat_int,))
        deleted = cur.rowcount
        conn.commit()
        conn.close()
        if deleted == 0:
            return {'ok': False, 'error': 'Usuário não encontrado.'}, 404
        # Antes o login em users sobrevivia à exclusão: a pessoa ainda autenticava e a matrícula
        # ficava "indisponível" para um novo registro.
        revogar_login(f"{mat_int:07d}")
        return {'ok': True}, 200
    except Exception as e:
        try:
            conn.close()
        except Exception:
            pass
        return {'ok': False, 'error': str(e)}, 500


def resetar_senha(matricula: str, *, db_path, get_conn):
    """Redefine a senha para o padrão CaoaYYYY@ (a pedido do usuário em 27/10/2026) e marca a conta para trocar no próximo login.

    A Solicitação de Senha (reset_default) continua aleatória. Devolve (corpo, status); o corpo de sucesso traz a senha temporária."""
    try:
        mat_int = int(matricula)
    except Exception:
        return {'ok': False, 'error': 'Matrícula inválida.'}, 400

    if mat_int == 0:
        return {'ok': False, 'error': 'Não é possível resetar a senha do administrador.'}, 400

    new_password = default_reset_password()
    senha_val = generate_password_hash(new_password)

    try:
        # Atualiza senha na tabela local de usuarios
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("UPDATE usuarios SET Senha = ? WHERE Matricula = ?", (senha_val, mat_int))
        conn.commit()
        affected = cur.rowcount
        conn.close()
        if affected == 0:
            return {'ok': False, 'error': 'Usuário não encontrado.'}, 404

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
            return {'ok': False, 'error': 'Falha ao atualizar a credencial de login.'}, 500

        return {'ok': True, 'temporary_password': new_password}, 200
    except Exception as e:
        try:
            conn.close()
        except Exception:
            pass
        return {'ok': False, 'error': str(e)}, 500


def decidir_solicitacao_senha(request_id: int, payload: dict, *, usuario: str, agora, montar_url, buscar_solicitacao,
                              buscar_login, registrar_decisao, atualizar_senha_core, criar_reset, sincronizar_senha,
                              buscar_email=None, enviar_link=None):
    """Nega, redefine (senha aleatória) ou gera link para uma solicitação de senha pendente. Devolve (corpo, status)."""
    action = (payload.get('action') or '').strip().lower()
    notes = (payload.get('notes') or '').strip()
    if action not in {'deny', 'reset_default', 'generate_link'}:
        return {'ok': False, 'error': 'Ação inválida.'}, 400

    req = buscar_solicitacao(request_id)
    if not req:
        return {'ok': False, 'error': 'Solicitação não encontrada.'}, 404
    if (req.get('status') or '').upper() != 'PENDENTE':
        return {'ok': False, 'error': 'Esta solicitação já foi tratada.'}, 400

    approver_username = (usuario or '').strip()
    approver_user = buscar_login(approver_username) if approver_username else None
    approver_user_id = approver_user.get('id') if approver_user else None

    try:
        if action == 'deny':
            registrar_decisao(
                request_id,
                status='NEGADO',
                decision_type='NEGADO',
                approver_user_id=approver_user_id,
                approver_username=approver_username,
                notes=notes,
            )
            return {'ok': True, 'status': 'NEGADO'}, 200

        if action == 'reset_default':
            temporary_password = secrets.token_urlsafe(18)
            password_hash = generate_password_hash(temporary_password)
            atualizar_senha_core(int(req['requester_user_id']), password_hash, temporary=True)
            sincronizar_senha(req.get('requester_username') or '', password_hash)
            registrar_decisao(
                request_id,
                status='RESETADO_PADRAO',
                decision_type='PADRAO',
                approver_user_id=approver_user_id,
                approver_username=approver_username,
                notes=notes,
            )
            return {'ok': True, 'status': 'RESETADO_PADRAO', 'temporary_password': temporary_password}, 200

        token = secrets.token_urlsafe(32)
        expires_at = (agora() + timedelta(hours=PASSWORD_RESET_LINK_TTL_HOURS)).isoformat()
        criar_reset(int(req['requester_user_id']), token, expires_at)
        registrar_decisao(
            request_id,
            status='LINK_GERADO',
            decision_type='LINK',
            approver_user_id=approver_user_id,
            approver_username=approver_username,
            notes=notes,
            reset_token=token,
            reset_expires_at=expires_at,
        )
        url = montar_url(token)
        corpo = {'ok': True, 'status': 'LINK_GERADO', 'reset_url': url, 'expires_at': expires_at}
        corpo.update(_avisar_por_email(req, url, agora() + timedelta(hours=PASSWORD_RESET_LINK_TTL_HOURS), buscar_email, enviar_link))
        return corpo, 200
    except Exception as e:
        return {'ok': False, 'error': str(e)}, 500


def enviar_link_direto(pedido: dict | None, *, agora, montar_url, buscar_email, criar_reset, registrar_decisao,
                       enviar_link) -> bool:
    """Pedido de quem tem e-mail corporativo: gera o link e envia já, sem aprovação. Devolve True quando enviou.

    O pedido só é fechado (LINK_GERADO) se o e-mail saiu; outro domínio, sem e-mail ou falha no envio deixam o pedido
    PENDENTE na fila de Usuários › Solicitações de senha, como antes."""
    if not pedido or (pedido.get('status') or '').upper() != 'PENDENTE':
        return False
    try:
        email = normalizar_email(buscar_email(pedido.get('requester_username') or '') or '')
    except ValueError:
        return False
    if not email.endswith(DOMINIO_ENVIO_DIRETO):
        return False
    token = secrets.token_urlsafe(32)
    expira = agora() + timedelta(hours=PASSWORD_RESET_LINK_TTL_HOURS)
    criar_reset(int(pedido['requester_user_id']), token, expira.isoformat())
    enviado, _aviso = enviar_link(email, montar_url(token), expira.strftime('%d/%m/%Y %H:%M'), pedido.get('requester_name') or '')
    if not enviado:
        return False
    registrar_decisao(
        int(pedido['id']), status='LINK_GERADO', decision_type='LINK', approver_user_id=None,
        approver_username='Envio automático', notes=f'Link enviado direto para {mascarar(email)} (e-mail corporativo).',
        reset_token=token, reset_expires_at=expira.isoformat())
    return True


def _avisar_por_email(req: dict, url: str, expira, buscar_email, enviar_link) -> dict:
    """Manda o link ao e-mail do cadastro. Nunca derruba a decisão: o link continua na tela para entrega manual."""
    if not buscar_email or not enviar_link:
        return {}
    try:
        email = buscar_email(req.get('requester_username') or '')
        enviado, aviso = enviar_link(email or '', url, expira.strftime('%d/%m/%Y %H:%M'), req.get('requester_name') or '')
    except Exception:
        return {'email_enviado': False, 'email_aviso': 'Não foi possível enviar o e-mail; entregue o link manualmente.'}
    return {'email_enviado': enviado, 'email_destino': mascarar(email) if enviado else '', 'email_aviso': aviso}


def carregar_perfil(username: str, perfil: str, email: str, *, ensure_usuarios, db_path, montar_resumo):
    """Dados do perfil do usuário logado e o resumo de acessos. Devolve (user, summary)."""
    matricula = None
    try:
        if username.isdigit():
            matricula = int(username)
    except Exception:
        matricula = None

    user = {
        'username': username,
        'matricula': username,
        'nome': username,
        'email': email or '',
        'perfil': perfil,
        'setor': '',
        'cargo': '',
        'estacoes': [],
        'colaborador': '',
    }

    try:
        ensure_usuarios()
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        if matricula is not None:
            cur.execute(
                "SELECT Nome, Setor, Cargo, Estacao, Colaborador FROM usuarios WHERE Matricula = ? LIMIT 1",
                (matricula,)
            )
            row = cur.fetchone()
            if row:
                user.update({
                    'matricula': f"{matricula:07d}",
                    'nome': row[0] or user['nome'],
                    'setor': row[1] or '',
                    'cargo': row[2] or '',
                    'estacoes': _estacoes.separar(row[3]),
                    'colaborador': row[4] or '',
                })
        conn.close()
    except Exception:
        try:
            conn.close()
        except Exception:
            pass

    summary = montar_resumo({
        'Matricula': matricula or 0,
        'Estacao': _estacoes.juntar(user.get('estacoes')),
        'Setor': user.get('setor') or '',
        'Cargo': user.get('cargo') or '',
    }) if matricula is not None else montar_resumo(None)
    return user, summary


def _ler_formulario(form, com_estacoes=True):
    """(dados, None) ou (None, (mensagem, 'warning')) na mesma ordem de validações do cadastro e do registro."""
    nome = (form.get('nome') or '').strip()
    matricula = (form.get('matricula') or '').strip()
    senha = (form.get('senha') or '').strip()
    setor = _normalize_setor(form.get('setor'))
    cargo = _normalize_cargo(form.get('cargo'))
    try:
        turno = _normalize_turno(form.get('turno'))
        # O registro público não escolhe estação (nasce PENDENTE; quem aprova define).
        estacoes = _normalize_estacoes(form.getlist('estacao') if hasattr(form, 'getlist') else form.get('estacao')) if com_estacoes else ''
        email = normalizar_email(form.get('email'))
    except ValueError as exc:
        return None, (str(exc), 'warning')

    if not nome or not matricula or not senha or not setor or not cargo or not email:
        return None, ('Preencha Nome, Matrícula, Senha, Setor, Cargo e E-mail.', 'warning')
    try:
        mat_int = int(matricula)
    except ValueError:
        return None, ('Matrícula deve ser numérica.', 'warning')
    if mat_int < 0 or mat_int > 9999999:
        return None, ('Matrícula deve ter no máximo 7 dígitos.', 'warning')
    if password_error(senha):
        return None, (password_error(senha), 'warning')
    return {
        'nome': nome, 'senha': senha, 'setor': setor, 'cargo': cargo, 'turno': turno, 'estacao': estacoes, 'email': email,
        'mat_int': mat_int, 'mat_str': f"{mat_int:07d}",
    }, None


def _inserir_usuario(db_path, dados: dict, senha_val: str, estacao: str) -> str:
    """Grava em usuarios e devolve o Colaborador calculado."""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO usuarios (Nome, Matricula, Senha, Setor, Cargo, Turno, Estacao, Email)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (dados['nome'], dados['mat_int'], senha_val, dados['setor'], dados['cargo'], dados['turno'], estacao, dados['email'])
        )
        conn.commit()
        rid = cur.lastrowid
        cur.execute("SELECT Colaborador FROM usuarios WHERE rowid = ?", (rid,))
        row = cur.fetchone()
        return row[0] if row else ''
    finally:
        conn.close()


def cadastrar_usuario(form, *, db_path, get_conn, ator_admin=lambda: False):
    """Cadastro interno. Devolve (mensagem, categoria, redirecionar)."""
    dados, erro = _ler_formulario(form)
    if erro:
        return erro[0], erro[1], False
    escolhidas = _estacoes.separar(dados['estacao'])
    if _estacoes.PENDENTE in escolhidas:
        return 'Estação inválida.', 'warning', False
    if _estacoes.ADMINISTRADOR in escolhidas and not ator_admin():
        return 'Somente administrador pode cadastrar outro administrador.', 'warning', False
    senha_val = generate_password_hash(dados['senha'])
    mat_str = dados['mat_str']
    try:
        colaborador = _inserir_usuario(db_path, dados, senha_val, dados['estacao'])
        # Criar/atualizar credencial no core.users usando a matrícula como username (7 dígitos)
        try:
            core = get_conn('core')
            c = core.cursor()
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
        return f'Usuário cadastrado: {colaborador}', 'success', True
    except sqlite3.IntegrityError:
        return 'Matrícula já cadastrada.', 'danger', False
    except Exception as e:
        return f'Erro ao salvar: {e}', 'danger', False


def registrar_publico(form, *, db_path, get_conn, buscar_login, atualizar_senha_core, buscar_usuario):
    """Registro público: nasce pendente e só loga após aprovação. Devolve (mensagem, categoria, redirecionar)."""
    dados, erro = _ler_formulario(form, com_estacoes=False)
    if erro:
        return erro[0], erro[1], False
    mat_int, mat_str = dados['mat_int'], dados['mat_str']
    # Login sem cadastro em usuarios = conta excluída: a matrícula pode ser registrada de novo
    # (a conta volta pendente de aprovação). Conta ativa nunca tem a senha trocada pelo registro.
    existing_login = buscar_login(mat_str)
    if mat_int == 0 or buscar_usuario(mat_int):
        return 'Matrícula indisponível. Utilize a recuperação de senha.', 'warning', False
    senha_val = generate_password_hash(dados['senha'])

    try:
        colaborador = _inserir_usuario(db_path, dados, senha_val, PENDING_STATION)  # a estação só vem depois da aprovação
        # O cadastro pendente já existe, então o login (novo ou reaproveitado) só entra após aprovação.
        if existing_login:
            atualizar_senha_core(int(existing_login['id']), senha_val)
        else:
            core = get_conn('core')
            try:
                core.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", (mat_str, senha_val))
                core.commit()
            except sqlite3.IntegrityError:
                core.rollback()
                return 'Matrícula indisponível. Utilize a recuperação de senha.', 'warning', True
            finally:
                core.close()
        return f'Registro criado: {colaborador}. Aguarde a aprovação de um administrador para acessar.', 'success', True
    except sqlite3.IntegrityError:
        return 'Matrícula já cadastrada.', 'danger', False
    except Exception as e:
        return f'Erro ao salvar: {e}', 'danger', False
