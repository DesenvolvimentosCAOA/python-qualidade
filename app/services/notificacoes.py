"""Regras de negocio de notificacoes (sem HTTP).

Usado pelas rotas em app/routes/notificacoes.py; pode ser testado sem Flask."""
from __future__ import annotations

import sqlite3
import unicodedata

from app.common.capacidades import PENDENCIAS_GERIR, pode
from app.db_sqlite import get_conn
from app.services.sqe.subpartes.base import _can_manage_pedidos
from app.timezone_utils import brasilia_now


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


def _can_manage_all_open_pendencias(profile: dict) -> bool:
    return pode(profile, PENDENCIAS_GERIR)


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


def _get_logged_user_colaborador(username: str, *, USERS_DB_PATH, ensure_users_schema) -> str:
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


def _count_open_pendencias_sqe(*, username: str, colaborador: str, can_manage_all: bool, SQE_DB_PATH) -> int:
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


def _count_open_pendencias_logistica(*, username: str, colaborador: str, can_manage_all: bool, LOGISTICA_DB_PATH) -> int:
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


def _contar(bind: str, sql: str) -> int:
    """COUNT de uma fila; qualquer falha (tabela ainda inexistente, banco ocupado) vira 0 para não derrubar o sino."""
    conn = None
    try:
        conn = get_conn(bind)
        row = conn.execute(sql).fetchone()
        return int((row[0] if row else 0) or 0)
    except Exception:
        return 0
    finally:
        try:
            if conn is not None:
                conn.close()
        except Exception:
            pass


def _count_cadastros_pendentes(*, USERS_DB_PATH, ensure_users_schema) -> int:
    """Registros públicos aguardando aprovação (estação PENDENTE)."""
    conn = None
    try:
        ensure_users_schema()
        conn = sqlite3.connect(USERS_DB_PATH)
        row = conn.execute("SELECT COUNT(1) FROM usuarios WHERE (',' || REPLACE(UPPER(COALESCE(Estacao, '')), ' ', '') || ',') LIKE '%,PENDENTE,%'").fetchone()
        return int((row[0] if row else 0) or 0)
    except Exception:
        return 0
    finally:
        try:
            if conn is not None:
                conn.close()
        except Exception:
            pass


def _count_salvage_validacao() -> int:
    """IDs do Salvage ativos que ainda não concluíram a validação final (fila de Salvage > Registros > Validação)."""
    return _contar(
        'salvage',
        "SELECT COUNT(1) FROM bd_svg_registros "
        "WHERE TRIM(COALESCE(validacao2_em, '')) = '' AND TRIM(COALESCE(validacao_final, '')) = ''",
    )


def _count_subpartes_pedidos_abertos() -> int:
    """Pedidos de Sub-Partes que esperam atendimento (PENDENTE, inclusive sem status, e AGUARDANDO_ESTOQUE)."""
    return _contar(
        'sqe',
        "SELECT COUNT(1) FROM bd_subpartes_pedidos "
        "WHERE UPPER(COALESCE(NULLIF(TRIM(status), ''), 'PENDENTE')) IN ('PENDENTE', 'AGUARDANDO_ESTOQUE')",
    )


def _count_fqe_pedidos_solicitados() -> int:
    """Solicitações de peças CBU ainda em 'Solicitado' (aguardando emissão do pedido)."""
    return _contar(
        'fqe',
        "SELECT COUNT(1) FROM solicitacao_pecas_cbu "
        "WHERE LOWER(COALESCE(NULLIF(TRIM(status_pedido), ''), 'Solicitado')) = 'solicitado'",
    )

# Catálogo único das notificações do sino. O acesso a cada uma segue a permissão da página indicada em `paginas`
# (qualquer uma basta), que já é definida por global, setor+nível, nível, cargo e usuário. Chamados é por participação.
# Cada usuário pode desligar as que não quer receber (tabela usuario_notificacoes_desativadas).
CATALOGO = (
    {"key": "pendencias", "label": "Pendências", "detail": "Pendências abertas de SQE e Logística.",
     "paginas": (("sqe", "Reclamações", "Pendências"), ("logistica", "Reclamações", "Pendências"))},
    {"key": "password_reset_requests", "label": "Solicitações de Senha",
     "detail": "Pedidos de redefinição aguardando decisão.",
     "paginas": (("usuarios", "Gestão", "Solicitações de Senha"),), "endpoint": "main.usuarios_password_reset_requests"},
    {"key": "cadastros_pendentes", "label": "Cadastros Pendentes", "detail": "Novos cadastros aguardando aprovação.",
     "paginas": (("usuarios", "Gestão", "Acessos"),), "endpoint": "main.usuarios_acessos"},
    {"key": "salvage_validacao", "label": "Validação Salvage", "detail": "IDs aguardando validação.",
     "paginas": (("salvage", "Registros", "Validação"),), "endpoint": "main.salvage_registros_validacao"},
    {"key": "subpartes_pedidos", "label": "Pedidos de Sub-Partes", "detail": "Pedidos abertos aguardando atendimento.",
     "paginas": (("sqe", "Sub-Partes", "Pedidos"),), "endpoint": "main.sq_subpartes_pedidos", "atende": True},
    {"key": "fqe_pedidos", "label": "Pedidos CBU", "detail": "Solicitações aguardando a emissão do pedido.",
     "paginas": (("fqe", "Importados", "Controle de Pedidos"),), "endpoint": "main.fqe_importados_controle_pedidos"},
    {"key": "auditoria_acoes", "label": "Ações da Auditoria",
     "detail": "Ações abertas do seu setor, da sua estação ou com o seu nome.",
     "paginas": (("auditoria", "Auditoria", "Plano de Ação"),), "endpoint": "main.auditoria_acoes"},
    {"key": "chamados", "label": "Chamados", "detail": "Chamados com novas mensagens ou atualizações.",
     "paginas": ()},
)
CHAVES_CATALOGO = frozenset(entrada["key"] for entrada in CATALOGO)


def permissoes_notificacoes(profile: dict, perms, *, user_can_access) -> dict[str, bool]:
    """Para cada notificação do catálogo: este usuário pode recebê-la (permissão de página; Chamados sempre)?"""
    resultado: dict[str, bool] = {}
    for entrada in CATALOGO:
        if not entrada["paginas"]:
            resultado[entrada["key"]] = True
            continue
        permitido = any(user_can_access(profile, perms, sistema, menu, pagina, False)
                        for sistema, menu, pagina in entrada["paginas"])
        if permitido and entrada.get("atende"):
            permitido = _can_manage_pedidos(profile)   # só quem atende os pedidos
        resultado[entrada["key"]] = bool(permitido)
    return resultado


def preferencias_do_usuario(profile: dict, perms, desativadas, *, user_can_access) -> list[dict]:
    """Notificações que o usuário pode receber, com a escolha dele (ativa = ainda não desligou)."""
    permitidas = permissoes_notificacoes(profile, perms, user_can_access=user_can_access)
    desativadas = set(desativadas or ())
    return [
        {"key": e["key"], "label": e["label"], "detail": e["detail"], "ativa": e["key"] not in desativadas}
        for e in CATALOGO if permitidas[e["key"]]
    ]


def montar_navbar(profile: dict, perms, username: str, colaborador: str, *, user_can_access, count_sqe, count_logistica,
                  count_chamados, link, count_cadastros=lambda: 0, count_auditoria=lambda: 0,
                  desativadas=frozenset()) -> dict:
    """Corpo do sino do navbar. Cada item aparece conforme a permissão da página e some se o usuário o desligou."""
    desativadas = set(desativadas or ())
    permitidas = permissoes_notificacoes(profile, perms, user_can_access=user_can_access)
    can_manage_all = _can_manage_all_open_pendencias(profile)

    can_view_sqe_pendencias = bool(user_can_access(profile, perms, "sqe", "Reclamações", "Pendências", False))
    can_view_log_pendencias = bool(user_can_access(profile, perms, "logistica", "Reclamações", "Pendências", False))
    show_pendencias = permitidas["pendencias"] and "pendencias" not in desativadas
    show_senhas = permitidas["password_reset_requests"] and "password_reset_requests" not in desativadas

    sqe_count = 0
    logistica_count = 0
    pendencias_total = 0
    if show_pendencias and can_view_sqe_pendencias:
        sqe_count = count_sqe(username=username, colaborador=colaborador, can_manage_all=can_manage_all)
        pendencias_total += sqe_count
    if show_pendencias and can_view_log_pendencias:
        logistica_count = count_logistica(username=username, colaborador=colaborador, can_manage_all=can_manage_all)
        pendencias_total += logistica_count

    password_reset_pending = _count_pending_password_reset_requests() if show_senhas else 0

    items: list[dict] = []

    if show_pendencias:
        if can_view_sqe_pendencias and can_view_log_pendencias:
            pendencias_detail = f"SQE: {sqe_count} | Logística: {logistica_count}"
        elif can_view_sqe_pendencias:
            pendencias_detail = f"SQE: {sqe_count}"
        else:
            pendencias_detail = f"Logística: {logistica_count}"

        pendencias_scope = "total" if can_manage_all else "usuario"
        pendencias_prefix = "Total" if can_manage_all else "Minhas"
        pendencias_href = link("main.sq_reclamacoes_pendencias") if can_view_sqe_pendencias else link("main.log_reclamacoes_pendencias")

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

    if show_senhas:
        items.append(
            {
                "key": "password_reset_requests",
                "label": "Solicitações de Senha",
                "count": password_reset_pending,
                "href": link("main.usuarios_password_reset_requests"),
                "scope": "total",
                "detail": "Pedidos de redefinição aguardando decisão.",
            }
        )

    # Filas de trabalho: o clique leva à própria fila.
    contadores = {
        "cadastros_pendentes": count_cadastros,
        "salvage_validacao": _count_salvage_validacao,
        "subpartes_pedidos": _count_subpartes_pedidos_abertos,
        "fqe_pedidos": _count_fqe_pedidos_solicitados,
        "auditoria_acoes": count_auditoria,
    }
    queue_counts: dict[str, int] = {}
    for entrada in CATALOGO:
        key = entrada["key"]
        if key not in contadores:
            continue
        queue_counts[key] = 0
        if permitidas[key] and key not in desativadas:
            queue_counts[key] = contadores[key]()
            items.append(
                {
                    "key": key,
                    "label": entrada["label"],
                    "count": queue_counts[key],
                    "href": link(entrada["endpoint"]),
                    "scope": "total",
                    "detail": entrada["detail"],
                }
            )

    chamados_unread = 0
    if permitidas["chamados"] and "chamados" not in desativadas:
        try:
            chamados_unread = count_chamados(username, bool(profile.get("is_admin")))
        except Exception:
            chamados_unread = 0
    if chamados_unread:
        is_admin_user = bool(profile.get("is_admin"))
        items.append(
            {
                "key": "chamados",
                "label": "Chamados",
                "count": chamados_unread,
                "href": link("main.usuarios_chamados_gestao" if is_admin_user else "main.usuarios_chamados"),
                "scope": "total" if is_admin_user else "usuario",
                "detail": "Chamados com novas mensagens ou atualizações.",
            }
        )

    total_notifications = sum(max(int(item.get("count") or 0), 0) for item in items)

    return {
        "ok": True,
        "items": items,
        "summary": {
            "total": total_notifications,
            "pendencias": pendencias_total,
            "pendencias_sqe": sqe_count,
            "pendencias_logistica": logistica_count,
            "password_reset_pending": password_reset_pending,
            **{f"{key}_pending": count for key, count in queue_counts.items()},
        },
        "permissions": {
            **permitidas,
            "pendencias": bool(can_view_sqe_pendencias or can_view_log_pendencias),
            "password_reset_requests": bool(permitidas["password_reset_requests"]),
        },
        "updated_at_label": brasilia_now().strftime("%d/%m/%Y %H:%M"),
    }
