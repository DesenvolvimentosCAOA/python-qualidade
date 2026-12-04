from __future__ import annotations

import os
import sqlite3
import unicodedata

from flask import jsonify, session, url_for

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.routes.usuarios.bd_usuarios import DB_PATH as USERS_DB_PATH, ensure_schema as ensure_users_schema
from app.timezone_utils import brasilia_now


SQE_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../dbfiles/sqe/app.db"))
LOGISTICA_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../dbfiles/logistica/app.db"))

ALLOWED_MANAGE_ALL_LEVELS = {
    "administrativo",
    "assistencia",
    "avancado",
    "lideranca",
    "altalideranca",
    "administrador",
}


def _normalize_token(value: str) -> str:
    normalized = unicodedata.normalize("NFD", str(value or ""))
    normalized = normalized.encode("ascii", "ignore").decode("ascii")
    return "".join(ch for ch in normalized.lower().strip() if ch.isalnum())


def _table_exists(cur: sqlite3.Cursor, table_name: str) -> bool:
    cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (table_name,),
    )
    return cur.fetchone() is not None


def _get_logged_user_colaborador(username: str) -> str:
    colaborador = ""
    try:
        uname = str(username or "").strip()
        if uname.isdigit():
            ensure_users_schema()
            conn = sqlite3.connect(USERS_DB_PATH)
            try:
                cur = conn.cursor()
                cur.execute("SELECT Colaborador FROM usuarios WHERE Matricula = ? LIMIT 1", (int(uname),))
                row = cur.fetchone()
                colaborador = ((row[0] if row else "") or "").strip()
            finally:
                conn.close()
        if not colaborador:
            colaborador = uname
    except Exception:
        colaborador = str(username or "").strip()
    return colaborador


def _can_manage_all_open_pendencias(profile: dict) -> bool:
    if profile.get("is_admin"):
        return True
    return _normalize_token(profile.get("nivel") or "") in ALLOWED_MANAGE_ALL_LEVELS


def _count_open_pendencias_sqe(*, username: str, colaborador: str, can_manage_all: bool) -> int:
    conn = sqlite3.connect(SQE_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        if not (_table_exists(cur, "id_ckd") and _table_exists(cur, "id_subpartes") and _table_exists(cur, "pendencias_sqe")):
            return 0

        params: list[str] = []
        owner_filter_sql = ""

        if not can_manage_all:
            username_norm = str(username or "").strip().casefold()
            colaborador_norm = str(colaborador or "").strip().casefold()
            owner_clauses: list[str] = []

            if username_norm:
                owner_clauses.append(
                    "(TRIM(COALESCE(i.created_by, '')) <> '' AND LOWER(TRIM(i.created_by)) = ?)"
                )
                params.append(username_norm)
            if colaborador_norm:
                owner_clauses.append(
                    "(TRIM(COALESCE(i.colaborador, '')) <> '' AND LOWER(TRIM(i.colaborador)) = ?)"
                )
                params.append(colaborador_norm)

            if not owner_clauses:
                return 0

            owner_filter_sql = " AND (" + " OR ".join(owner_clauses) + ")"

        cur.execute(
            f"""
            SELECT COUNT(DISTINCT p.bqr) AS total
              FROM (
                    SELECT
                        COALESCE(bqr, '') AS bqr,
                        COALESCE(colaborador, '') AS colaborador,
                        COALESCE(created_by, '') AS created_by,
                        UPPER(COALESCE(status_registro, 'ATIVO')) AS status_registro
                      FROM id_ckd

                    UNION ALL

                    SELECT
                        COALESCE("BQR", '') AS bqr,
                        COALESCE("Colaborador", '') AS colaborador,
                        COALESCE(created_by, '') AS created_by,
                        UPPER(COALESCE(status_registro, 'ATIVO')) AS status_registro
                      FROM id_subpartes
              ) i
              JOIN pendencias_sqe p ON p.bqr = i.bqr
             WHERE i.status_registro <> 'CANCELADO'
               AND UPPER(COALESCE(p.status, '')) = 'ABERTA'
               {owner_filter_sql}
            """,
            tuple(params),
        )
        row = cur.fetchone()
        return int((row["total"] if row else 0) or 0)
    except Exception:
        return 0
    finally:
        conn.close()


def _count_open_pendencias_logistica(*, username: str, colaborador: str, can_manage_all: bool) -> int:
    conn = sqlite3.connect(LOGISTICA_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        if not (_table_exists(cur, "id_logistica") and _table_exists(cur, "pendencias_logistica")):
            return 0

        params: list[str] = []
        owner_filter_sql = ""

        if not can_manage_all:
            username_norm = str(username or "").strip().casefold()
            colaborador_norm = str(colaborador or "").strip().casefold()
            owner_clauses: list[str] = []

            if username_norm:
                owner_clauses.append(
                    "(TRIM(COALESCE(i.created_by, '')) <> '' AND LOWER(TRIM(i.created_by)) = ?)"
                )
                params.append(username_norm)
            if colaborador_norm:
                owner_clauses.append(
                    "(TRIM(COALESCE(i.colaborador, '')) <> '' AND LOWER(TRIM(i.colaborador)) = ?)"
                )
                params.append(colaborador_norm)

            if not owner_clauses:
                return 0

            owner_filter_sql = " AND (" + " OR ".join(owner_clauses) + ")"

        cur.execute(
            f"""
            SELECT COUNT(DISTINCT p.bqr) AS total
              FROM id_logistica i
              JOIN pendencias_logistica p ON p.bqr = i.bqr
             WHERE UPPER(COALESCE(i.status_registro, 'ATIVO')) <> 'CANCELADO'
               AND UPPER(COALESCE(p.status, '')) = 'ABERTA'
               {owner_filter_sql}
            """,
            tuple(params),
        )
        row = cur.fetchone()
        return int((row["total"] if row else 0) or 0)
    except Exception:
        return 0
    finally:
        conn.close()


def _count_pending_password_reset_requests() -> int:
    conn = None
    try:
        conn = get_conn("core")
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(1) AS total
              FROM password_reset_requests
             WHERE UPPER(COALESCE(status, '')) = 'PENDENTE'
            """
        )
        row = cur.fetchone()
        return int((row["total"] if row else 0) or 0)
    except Exception:
        return 0
    finally:
        try:
            if conn is not None:
                conn.close()
        except Exception:
            pass


@bp.get("/api/notificacoes/navbar")
@login_required
def navbar_notifications_data():
    try:
        profile, perms = get_profile_and_permissions()
        username = (session.get("username") or "").strip()
        colaborador = _get_logged_user_colaborador(username)

        can_manage_all = _can_manage_all_open_pendencias(profile)

        can_view_sqe_pendencias = user_can_access(
            profile,
            perms,
            "sqe",
            "Reclamações",
            "Pendências",
            False,
        )
        can_view_log_pendencias = user_can_access(
            profile,
            perms,
            "logistica",
            "Reclamações",
            "Pendências",
            False,
        )
        can_view_password_reset_requests = user_can_access(
            profile,
            perms,
            "usuarios",
            "Gestão",
            "Solicitações de Senha",
            False,
        )

        sqe_count = 0
        logistica_count = 0
        pendencias_total = 0

        if can_view_sqe_pendencias:
            sqe_count = _count_open_pendencias_sqe(
                username=username,
                colaborador=colaborador,
                can_manage_all=can_manage_all,
            )
            pendencias_total += sqe_count

        if can_view_log_pendencias:
            logistica_count = _count_open_pendencias_logistica(
                username=username,
                colaborador=colaborador,
                can_manage_all=can_manage_all,
            )
            pendencias_total += logistica_count

        password_reset_pending = _count_pending_password_reset_requests() if can_view_password_reset_requests else 0

        items: list[dict] = []

        if can_view_sqe_pendencias or can_view_log_pendencias:
            if can_view_sqe_pendencias and can_view_log_pendencias:
                pendencias_detail = f"SQE: {sqe_count} | Logística: {logistica_count}"
            elif can_view_sqe_pendencias:
                pendencias_detail = f"SQE: {sqe_count}"
            else:
                pendencias_detail = f"Logística: {logistica_count}"

            pendencias_scope = "total" if can_manage_all else "usuario"
            pendencias_prefix = "Total" if can_manage_all else "Minhas"
            pendencias_href = (
                url_for("main.sq_reclamacoes_pendencias")
                if can_view_sqe_pendencias
                else url_for("main.log_reclamacoes_pendencias")
            )

            items.append(
                {
                    "key": "pendencias",
                    "label": "Pendências",
                    "count": pendencias_total,
                    "href": pendencias_href,
                    "scope": pendencias_scope,
                    "detail": f"{pendencias_prefix}: {pendencias_detail}",
                }
            )

        if can_view_password_reset_requests:
            items.append(
                {
                    "key": "password_reset_requests",
                    "label": "Solicitações de Senha",
                    "count": password_reset_pending,
                    "href": url_for("main.usuarios_password_reset_requests"),
                    "scope": "total",
                    "detail": "Pedidos de redefinição aguardando decisão.",
                }
            )

        total_notifications = sum(max(int(item.get("count") or 0), 0) for item in items)

        return jsonify(
            {
                "ok": True,
                "items": items,
                "summary": {
                    "total": total_notifications,
                    "pendencias": pendencias_total,
                    "pendencias_sqe": sqe_count,
                    "pendencias_logistica": logistica_count,
                    "password_reset_pending": password_reset_pending,
                },
                "permissions": {
                    "pendencias": bool(can_view_sqe_pendencias or can_view_log_pendencias),
                    "password_reset_requests": bool(can_view_password_reset_requests),
                },
                "updated_at_label": brasilia_now().strftime("%d/%m/%Y %H:%M"),
            }
        )
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500
