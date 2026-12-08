"""Usuários: permissões por cargo e preferências de notificação (banco core, sem HTTP).

As funções recebem a conexão e o `ensure_schema` do módulo de rota (app/routes/usuarios/bd_usuarios.py)."""
from __future__ import annotations

from app.services.usuarios.bd_usuarios import _canonical_access_items, _normalize_cargo


def get_cargo_access(cargo: str, *, _get_conn, ensure_schema) -> list[dict]:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT sistema, menu, pagina, visualizar, interagir
              FROM cargo_acessos
             WHERE cargo = ?
             ORDER BY sistema, menu, pagina
            """,
            (_normalize_cargo(cargo),),
        )
        return _canonical_access_items([
            {
                'sistema': r['sistema'],
                'menu': r['menu'],
                'pagina': r['pagina'],
                'visualizar': int(r['visualizar'] or 0),
                'interagir': int(r['interagir'] or 0),
            }
            for r in cur.fetchall()
        ])
    finally:
        conn.close()


def save_cargo_access(cargo: str, itens: list[dict], *, _get_conn, ensure_schema) -> None:
    ensure_schema()
    cargo_norm = _normalize_cargo(cargo)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM cargo_acessos WHERE cargo = ?", (cargo_norm,))
        if itens:
            cur.executemany(
                """
                INSERT INTO cargo_acessos (cargo, sistema, menu, pagina, visualizar, interagir)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        cargo_norm,
                        i['sistema'],
                        i['menu'],
                        i['pagina'],
                        1 if i.get('visualizar') else 0,
                        1 if i.get('interagir') else 0,
                    )
                    for i in itens
                ],
            )
        conn.commit()
    finally:
        conn.close()


def get_disabled_notifications(matricula: int, *, _get_conn, ensure_schema) -> set[str]:
    """Chaves de notificação que o usuário desligou no próprio perfil."""
    ensure_schema()
    conn = _get_conn()
    try:
        rows = conn.execute(
            "SELECT chave FROM usuario_notificacoes_desativadas WHERE matricula = ?", (int(matricula),)
        ).fetchall()
        return {str(r['chave']) for r in rows}
    finally:
        conn.close()


def set_notification_enabled(matricula: int, chave: str, ativa: bool, *, _get_conn, ensure_schema) -> None:
    ensure_schema()
    conn = _get_conn()
    try:
        if ativa:
            conn.execute(
                "DELETE FROM usuario_notificacoes_desativadas WHERE matricula = ? AND chave = ?",
                (int(matricula), chave),
            )
        else:
            conn.execute(
                "INSERT OR IGNORE INTO usuario_notificacoes_desativadas (matricula, chave) VALUES (?, ?)",
                (int(matricula), chave),
            )
        conn.commit()
    finally:
        conn.close()
