from __future__ import annotations


from flask import jsonify, request, session, url_for

from app.access_control import get_profile_and_permissions, user_can_access
from app.routes import bp, login_required
from app.routes.usuarios.bd_usuarios import (
    DB_PATH as USERS_DB_PATH,
    ensure_schema as ensure_users_schema,
    get_disabled_notifications,
    set_notification_enabled,
)
from app import paths
from app.services import notificacoes as _servico
from app.web import json_error


SQE_DB_PATH = paths.SQE_DB
LOGISTICA_DB_PATH = paths.LOGISTICA_DB

def _get_logged_user_colaborador(username: str) -> str:
    return _servico._get_logged_user_colaborador(
        username,
        USERS_DB_PATH=USERS_DB_PATH,
        ensure_users_schema=ensure_users_schema)


def _count_open_pendencias_sqe(*, username: str, colaborador: str, can_manage_all: bool) -> int:
    return _servico._count_open_pendencias_sqe(
        username=username,
        colaborador=colaborador,
        can_manage_all=can_manage_all,
        SQE_DB_PATH=SQE_DB_PATH)


def _count_open_pendencias_logistica(*, username: str, colaborador: str, can_manage_all: bool) -> int:
    return _servico._count_open_pendencias_logistica(
        username=username,
        colaborador=colaborador,
        can_manage_all=can_manage_all,
        LOGISTICA_DB_PATH=LOGISTICA_DB_PATH)


def _matricula(username: str) -> int | None:
    return int(username) if str(username or "").isdigit() else None


def _desativadas(username: str) -> set[str]:
    """Notificações que o usuário desligou; sem matrícula (ex.: conta técnica 'admin') recebe todas."""
    matricula = _matricula(username)
    if matricula is None:
        return set()
    try:
        return get_disabled_notifications(matricula)
    except Exception:
        return set()


def _count_cadastros_pendentes() -> int:
    return _servico._count_cadastros_pendentes(USERS_DB_PATH=USERS_DB_PATH, ensure_users_schema=ensure_users_schema)


def _count_chamados_unread(username: str, is_admin: bool) -> int:
    from app.routes.usuarios import chamados as chamados_module

    return chamados_module.count_unread(username, is_admin)


def _count_acoes_auditoria() -> int:
    from app.common.bancos import uma_vez_por_banco
    from app.db_sqlite import get_conn
    from app.schema.schema_audit_veicular import BIND, ensure_audit_veicular
    from app.services.audit_veicular import responsaveis

    conn = None
    try:
        uma_vez_por_banco('audit_veicular', BIND, ensure_audit_veicular)
        conn = get_conn(BIND)
        return responsaveis.contar_do_usuario(conn, get_profile_and_permissions()[0])
    except Exception:
        return 0
    finally:
        if conn is not None:
            conn.close()


@bp.get("/api/notificacoes/navbar")
@login_required
def navbar_notifications_data():
    try:
        profile, perms = get_profile_and_permissions()
        username = (session.get("username") or "").strip()
        colaborador = _get_logged_user_colaborador(username)

        return jsonify(_servico.montar_navbar(
            profile, perms, username, colaborador,
            user_can_access=user_can_access,
            count_sqe=_count_open_pendencias_sqe, count_logistica=_count_open_pendencias_logistica,
            count_chamados=_count_chamados_unread, link=url_for,
            count_cadastros=_count_cadastros_pendentes, count_auditoria=_count_acoes_auditoria,
            desativadas=_desativadas(username)))
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


@bp.get("/api/notificacoes/preferencias")
@login_required
def notification_preferences():
    """Notificações que o usuário pode receber (pela permissão das páginas) e se cada uma está ligada."""
    profile, perms = get_profile_and_permissions()
    username = (session.get("username") or "").strip()
    items = _servico.preferencias_do_usuario(
        profile, perms, _desativadas(username), user_can_access=user_can_access)
    return jsonify({"ok": True, "items": items, "can_save": _matricula(username) is not None})


@bp.put("/api/notificacoes/preferencias/<chave>")
@login_required
def notification_preference_update(chave: str):
    """Liga ou desliga uma notificação só para o usuário logado (nunca para outras pessoas)."""
    profile, perms = get_profile_and_permissions()
    username = (session.get("username") or "").strip()
    matricula = _matricula(username)
    if matricula is None:
        return json_error("Preferências de notificação exigem um usuário com matrícula.", 400)
    permitidas = _servico.permissoes_notificacoes(profile, perms, user_can_access=user_can_access)
    if chave not in _servico.CHAVES_CATALOGO or not permitidas.get(chave):
        return json_error("Notificação não encontrada.", 404)
    payload = request.get_json(silent=True) or {}
    if "ativa" not in payload:
        return json_error("Informe se a notificação deve ficar ligada.", 400)
    set_notification_enabled(matricula, chave, bool(payload.get("ativa")))
    return jsonify({"ok": True, "key": chave, "ativa": bool(payload.get("ativa"))})
