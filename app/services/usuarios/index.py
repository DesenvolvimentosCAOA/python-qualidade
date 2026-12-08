"""Regras de negocio de usuarios > index (sem HTTP).

Usado pelas rotas em app/routes/usuarios/index.py; pode ser testado sem Flask."""
from __future__ import annotations

from app import nav
from app.common import capacidades as _capacidades
from app.common import estacoes as _estacoes
from app.timezone_utils import brasilia_now
import secrets
import sqlite3


SETOR_VALUE_ALIASES = {
    'QUALIDADE': 'QUALIDADE QA',
    'QUALIDADE QA': 'QUALIDADE QA',
    'FAI': 'FAI/PDI',
    'PDI': 'FAI/PDI',
    'FAI/PDI': 'FAI/PDI',
    'MANUTENÇÃO': 'MANUTENCAO',
}

CARGO_VALUE_ALIASES = {
    'TEMPORÁRIO': 'TEMPORARIO',
}


def _normalize_setor(value: str | None) -> str:
    normalized = str(value or '').strip().upper()
    return SETOR_VALUE_ALIASES.get(normalized, normalized)


def _normalize_cargo(value: str | None) -> str:
    normalized = str(value or '').strip().upper()
    return CARGO_VALUE_ALIASES.get(normalized, normalized)


def _sanitize_access_items(itens: list[dict]) -> list[dict]:
    sanitized = []
    for i in itens or []:
        try:
            sistema = (i.get('sistema') or '').strip()
            menu = (i.get('menu') or '').strip()
            pagina = (i.get('pagina') or '').strip()
            ver = bool(i.get('visualizar'))
            interagir = bool(i.get('interagir'))
        except Exception:
            continue
        if not (sistema and menu and pagina):
            continue
        sanitized.append({
            'sistema': sistema,
            'menu': menu,
            'pagina': pagina,
            'visualizar': True if interagir else ver,
            'interagir': interagir,
        })
    return sanitized


def nav_para_acessos() -> tuple[dict, dict]:
    """Menus + "Regras especiais" (capacidades) e os títulos dos sistemas, para a tela Usuários › Acessos."""
    titulos = {**nav.SYSTEM_TITLES, _capacidades.SISTEMA: _capacidades.SISTEMA_TITULO}
    return {**(nav.NAV_CONFIG or {}), **_capacidades.nav_acessos()}, titulos


def _all_nav_pages() -> list[dict]:
    items = []
    for sistema, sections in nav_para_acessos()[0].items():
        for section in sections or []:
            menu = section.get('title') or ''
            for page in section.get('items') or []:
                pagina = page.get('text') or ''
                if sistema and menu and pagina:
                    items.append({
                        'sistema': sistema,
                        'menu': menu,
                        'pagina': pagina,
                        'sistema_label': nav_para_acessos()[1].get(sistema, sistema),
                    })
    return items


def _revoke_core_login(mat_str: str, *, get_conn) -> None:
    """Excluir o usuário também bloqueia o login dele.

    A linha em users é mantida (histórico de solicitações de senha aponta para ela); a senha vira um
    hash inutilizável e os links de redefinição abertos são invalidados. Um novo registro com a mesma
    matrícula reaproveita essa linha (ver usuarios_registro).
    """
    core = get_conn('core')
    try:
        row = core.execute('SELECT id FROM users WHERE username = ?', (mat_str,)).fetchone()
        if not row:
            return
        user_id = row[0]
        locked = f'!revogado${secrets.token_hex(16)}'  # check_password_hash sempre falha neste formato
        core.execute(
            'UPDATE users SET password_hash = ?, password_reset_required = 0, password_reviewed_hash = ? WHERE id = ?',
            (locked, locked, user_id),
        )
        core.execute(
            'UPDATE password_resets SET used_at = ? WHERE user_id = ? AND used_at IS NULL',
            (brasilia_now().strftime('%Y-%m-%d %H:%M:%S'), user_id),
        )
        core.commit()
    finally:
        core.close()


def _can_manage_password_reset_requests(require_interact: bool = False, *, get_profile_and_permissions, user_can_access) -> bool:
    profile, perms = get_profile_and_permissions()
    return user_can_access(
        profile,
        perms,
        'usuarios',
        'Gestão',
        'Solicitações de Senha',
        require_interact,
    )


def _can_manage_access_policies(require_interact: bool = False, *, get_profile_and_permissions, user_can_access) -> bool:
    profile, perms = get_profile_and_permissions()
    return user_can_access(
        profile,
        perms,
        'usuarios',
        'Gestão',
        'Acessos',
        require_interact,
    )


def _sync_usuario_password(username: str, password_hash: str, *, DB_PATH) -> None:
    if not str(username or '').isdigit():
        return
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        cur.execute("UPDATE usuarios SET Senha = ? WHERE Matricula = ?", (password_hash, int(username)))
        conn.commit()
    finally:
        conn.close()


def _build_access_summary_for_user(user: dict | None, *, get_global_access, get_estacao_access, get_scope_access, get_user_access,
                                   get_cargo_access=lambda cargo: []) -> dict:
    if not user:
        return {
            'cards': {
                'total_pages': 0,
                'active_pages': 0,
                'interact_pages': 0,
                'view_only_pages': 0,
                'blocked_pages': 0,
                'systems_with_access': 0,
                'global_rules': 0,
                'scope_rules': 0,
                'estacao_rules': 0,
                'cargo_rules': 0,
                'user_rules': 0,
            },
            'groups': [],
            'highlights': [],
        }

    estacoes = _estacoes.separar(user.get('Estacao'))
    setor = _normalize_setor(user.get('Setor'))
    matricula = int(user.get('Matricula') or 0)
    global_items = get_global_access()
    cargo = _normalize_cargo(user.get('Cargo'))
    estacao_items = [item for estacao in estacoes for item in get_estacao_access(estacao)]
    scope_items = (get_scope_access(setor, '') + (get_scope_access(setor, cargo) if cargo else [])) if setor else []
    cargo_items = get_cargo_access(cargo) if cargo else []
    user_items = get_user_access(matricula) if matricula != 0 else []
    all_pages = _all_nav_pages()
    state = {
        (item['sistema'], item['menu'], item['pagina']): {
            'visualizar': False,
            'interagir': False,
            'source': '',
            'sistema_label': item['sistema_label'],
        }
        for item in all_pages
    }

    def apply_items(items: list[dict], source: str) -> None:
        for item in items or []:
            key = (
                item.get('sistema') or '',
                item.get('menu') or '',
                item.get('pagina') or '',
            )
            if key not in state:
                continue
            grants_view = bool(item.get('visualizar')) or bool(item.get('interagir'))
            grants_interact = bool(item.get('interagir'))
            if not (grants_view or grants_interact):
                continue
            state[key]['visualizar'] = bool(state[key]['visualizar'] or grants_view)
            state[key]['interagir'] = bool(state[key]['interagir'] or grants_interact)
            sources = [value for value in state[key]['source'].split(' + ') if value]
            if source not in sources:
                sources.append(source)
            state[key]['source'] = ' + '.join(sources)

    apply_items(global_items, 'global')
    apply_items(scope_items, 'setor_cargo')
    apply_items(cargo_items, 'cargo')
    apply_items(estacao_items, 'estacao')
    if matricula == 0 or _estacoes.ADMINISTRADOR in estacoes:
        apply_items([
            {'sistema': item['sistema'], 'menu': item['menu'], 'pagina': item['pagina'], 'visualizar': True, 'interagir': True}
            for item in all_pages
        ], 'administrador')
    else:
        apply_items(user_items, 'usuario')

    active_rows = []
    groups_map: dict[str, dict] = {}
    for item in all_pages:
        key = (item['sistema'], item['menu'], item['pagina'])
        entry = state[key]
        if entry['visualizar'] or entry['interagir']:
            active_rows.append({
                'sistema': item['sistema'],
                'sistema_label': item['sistema_label'],
                'menu': item['menu'],
                'pagina': item['pagina'],
                'visualizar': entry['visualizar'],
                'interagir': entry['interagir'],
                'source': entry['source'] or 'explicito',
            })
            grp = groups_map.setdefault(item['sistema'], {
                'sistema': item['sistema'],
                'sistema_label': item['sistema_label'],
                'total_pages': 0,
                'active_pages': 0,
                'interact_pages': 0,
            })
            grp['active_pages'] += 1
            if entry['interagir']:
                grp['interact_pages'] += 1
        grp = groups_map.setdefault(item['sistema'], {
            'sistema': item['sistema'],
            'sistema_label': item['sistema_label'],
            'total_pages': 0,
            'active_pages': 0,
            'interact_pages': 0,
        })
        grp['total_pages'] += 1

    interact_pages = sum(1 for row in active_rows if row['interagir'])
    active_pages = len(active_rows)
    cards = {
        'total_pages': len(all_pages),
        'active_pages': active_pages,
        'interact_pages': interact_pages,
        'view_only_pages': active_pages - interact_pages,
        'blocked_pages': max(0, len(all_pages) - active_pages),
        'systems_with_access': sum(1 for grp in groups_map.values() if grp['active_pages'] > 0),
        'global_rules': len(global_items),
        'scope_rules': len(scope_items),
        'estacao_rules': len(estacao_items),
        'cargo_rules': len(cargo_items),
        'user_rules': len(user_items),
    }
    groups = sorted(groups_map.values(), key=lambda item: item['sistema_label'])
    highlights = sorted(active_rows, key=lambda item: (item['sistema_label'], item['menu'], item['pagina']))[:18]
    return {
        'cards': cards,
        'groups': groups,
        'highlights': highlights,
        'scope': {'setor': setor, 'cargo': cargo, 'estacoes': estacoes},
    }
