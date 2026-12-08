from __future__ import annotations

import sqlite3
from typing import Dict, Tuple

from flask import session, g

from app.common import capacidades as _capacidades
from app.common import estacoes as _estacoes

AccessKey = Tuple[str, str, str]
AccessEntry = Dict[str, bool]

# Páginas novas que herdam a permissão da página que substituíram enquanto não tiverem
# permissão própria cadastrada (nada é gravado no banco de usuários).
PAGE_PERMISSION_FALLBACK: Dict[AccessKey, AccessKey] = {
    ("sqe", "Sub-Partes", pagina): ("sqe", "Sub-Partes", "Movimentações")
    for pagina in (
        "SC - Entradas",
        "SC - Saída",
        "SC - Histórico de Movimentação",
        "SC - Gestão de Movimentação",
    )
}
# Campanhas saiu de SQE > Registros para FQE > Campanhas (três páginas): mesmo nível de quem já tinha acesso.
PAGE_PERMISSION_FALLBACK.update({
    ("fqe", "Campanhas", pagina): ("sqe", "Registros", "Campanhas")
    for pagina in ("Cadastrar Campanhas", "Lançar Dados", "Verificar Campanhas/Histórico")
})
# Salvage: a página única "ID's" virou quatro páginas; quem tinha acesso a ela mantém o mesmo nível.
PAGE_PERMISSION_FALLBACK.update({
    ("salvage", "Registros", pagina): ("salvage", "Registros", "ID's")
    for pagina in ("Gerar ID", "Validação", "Histórico", "Cancelar ID")
})


def _get_user_profile() -> dict:
    """Return cached user profile with identity (setor, cargo, estações) and admin flag."""
    if hasattr(g, "access_profile"):
        return g.access_profile  # type: ignore[attr-defined]

    username = (session.get("username") or "").strip()
    is_admin = username in {"0000000", "admin"} or session.get("perfil") == "Administrador"
    matricula = None
    try:
        if username.isdigit():
            matricula = int(username)
    except Exception:
        matricula = None

    nome = ""
    estacoes: list[str] = []
    setor = None
    cargo = None
    has_user_record = False
    try:
        if matricula is not None:
            from .routes.usuarios import bd_usuarios

            bd_usuarios.ensure_schema()
            conn = sqlite3.connect(bd_usuarios.DB_PATH)
            cur = conn.cursor()
            cur.execute("SELECT Nome, Estacao, Setor, Cargo FROM usuarios WHERE Matricula = ? LIMIT 1", (matricula,))
            row = cur.fetchone()
            conn.close()
            if row:
                has_user_record = True
                nome = (row[0] or "").strip()
                estacoes = _estacoes.separar(row[1])
                setor_raw = (row[2] or "").strip().upper()
                setor = setor_raw if setor_raw else None
                cargo_raw = (row[3] or "").strip().upper()
                cargo = cargo_raw if cargo_raw else None
    except Exception:
        nome = ""
        estacoes = []
        setor = None
        cargo = None
        has_user_record = False

    if _estacoes.ADMINISTRADOR in estacoes:
        is_admin = True

    profile = {
        "username": username,
        "nome": nome or username,
        "matricula": matricula,
        "estacoes": tuple(estacoes),
        "setor": setor or "",
        "cargo": cargo or "",
        "has_user_record": has_user_record,
        "is_admin": is_admin,
    }
    g.access_profile = profile  # type: ignore[attr-defined]
    return profile


def _build_permissions(profile: dict) -> Dict[AccessKey, AccessEntry]:
    if hasattr(g, "access_permissions"):
        return g.access_permissions  # type: ignore[attr-defined]

    from .routes.usuarios import bd_usuarios

    bd_usuarios.ensure_schema()
    if profile.get("is_admin"):
        g.access_permissions = {"__admin__": True}  # type: ignore[attr-defined]
        return g.access_permissions  # type: ignore[attr-defined]

    perms: Dict[AccessKey, AccessEntry] = {}

    def apply_items(items):
        for it in items or []:
            key = (it.get("sistema") or "", it.get("menu") or "", it.get("pagina") or "")
            entry = perms.setdefault(key, {"visualizar": False, "interagir": False})
            entry["interagir"] = bool(entry["interagir"] or it.get("interagir"))
            entry["visualizar"] = bool(
                entry["visualizar"] or it.get("visualizar") or entry["interagir"]
            )

    matricula = profile.get("matricula")
    setor = (profile.get("setor") or "").strip().upper()
    cargo = (profile.get("cargo") or "").strip().upper()
    apply_items(bd_usuarios.get_global_access())
    if matricula is not None and profile.get("has_user_record"):
        if setor:
            apply_items(bd_usuarios.get_scope_access(setor, ""))        # regra do setor inteiro (todos os cargos)
            if cargo:
                apply_items(bd_usuarios.get_scope_access(setor, cargo))
        if cargo:
            apply_items(bd_usuarios.get_cargo_access(cargo))
        for estacao in profile.get("estacoes") or ():
            apply_items(bd_usuarios.get_estacao_access(estacao))
        apply_items(bd_usuarios.get_user_access(matricula))

    g.access_permissions = perms  # type: ignore[attr-defined]
    return perms


def get_profile_and_permissions():
    profile = _get_user_profile()
    perms = _build_permissions(profile)
    if "capacidades" not in profile:
        # Regras especiais (ver app/common/capacidades.py) resolvidas uma vez por requisição.
        profile["capacidades"] = _capacidades.capacidades_de(perms, profile, user_can_access)
    return profile, perms


def user_can_access(profile: dict, perms: Dict[AccessKey, AccessEntry], sistema: str, menu: str, pagina: str, require_interact: bool) -> bool:
    if profile.get("is_admin"):
        return True
    if perms == {"__admin__": True}:  # admin cache marker
        return True

    key = (sistema or "", menu or "", pagina or "")
    entry = perms.get(key)
    if not entry and key in PAGE_PERMISSION_FALLBACK:
        # Página que substituiu outra: sem permissão própria configurada, herda a da página antiga.
        entry = perms.get(PAGE_PERMISSION_FALLBACK[key])
    if not entry:
        return False
    if require_interact:
        return bool(entry.get("interagir"))
    return bool(entry.get("visualizar") or entry.get("interagir"))


ADMIN_ONLY_SYSTEMS = frozenset({'configuracoes'})   # sistemas inteiros só de administrador (rotas: admin_only em nav)


def filter_nav_config(nav_config: dict, profile: dict, perms: Dict[AccessKey, AccessEntry]) -> dict:
    """Return a nav config filtered by Visualizar permission for each página."""
    if profile.get("is_admin"):
        return nav_config

    filtered = {}
    for sistema, sections in (nav_config or {}).items():
        if sistema in ADMIN_ONLY_SYSTEMS:      # nem aparece para quem não é administrador
            filtered[sistema] = []
            continue
        keep_sections = []
        for sec in sections or []:
            items = []
            for it in sec.get("items") or []:
                if user_can_access(profile, perms, sistema, sec.get("title") or "", it.get("text") or "", False):
                    items.append(it)
            if items:
                keep_sections.append({"title": sec.get("title"), "items": items})
        filtered[sistema] = keep_sections
    return filtered
