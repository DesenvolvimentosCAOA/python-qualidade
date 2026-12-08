"""Regras de negocio de banco_dados > controle_sistema (sem HTTP).

Usado pelas rotas em app/routes/banco_dados/controle_sistema.py; pode ser testado sem Flask."""
from __future__ import annotations
from typing import Any
from app import nav

PAGE_MODES = {
    'original': {'label': 'HTML original', 'http_status': 200},
    'maintenance': {'label': 'Em manutenção', 'http_status': 503},
    'broken': {'label': 'Página quebrada (404)', 'http_status': 404},
    'forbidden': {'label': 'Acesso bloqueado (403)', 'http_status': 403},
}

PROTECTED_ENDPOINTS = {
    'main.bd_controle_sistema',
    'main.bd_controle_sistema_data',
    'main.bd_controle_sistema_update',
}


def _catalog_pages() -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []
    seen: set[str] = set()
    for system_key, sections in nav.NAV_CONFIG.items():
        system_label = nav.SYSTEM_TITLES.get(system_key, system_key)
        for section in sections or []:
            menu = str(section.get('title') or '').strip()
            for item in section.get('items') or []:
                endpoint = str(item.get('endpoint') or '').strip()
                if not endpoint or endpoint in seen:
                    continue
                seen.add(endpoint)
                pages.append({
                    'endpoint': endpoint,
                    'system_key': system_key,
                    'system': system_label,
                    'menu': menu,
                    'page': str(item.get('text') or '').strip(),
                    'protected': endpoint in PROTECTED_ENDPOINTS,
                })
    return pages


def get_controlled_page_mode(endpoint: str | None, *, _refresh_cache) -> dict[str, str] | None:
    key = str(endpoint or '').strip()
    if not key or key in PROTECTED_ENDPOINTS:
        return None
    setting = _refresh_cache().get(key)
    if not setting or setting.get('mode') == 'original':
        return None
    return setting


def _page_payload(page: dict[str, Any], settings: dict[str, dict[str, str]]) -> dict[str, Any]:
    current = settings.get(page['endpoint'], {})
    mode = str(current.get('mode') or 'original')
    if mode not in PAGE_MODES:
        mode = 'original'
    return {
        **page,
        'mode': mode,
        'mode_label': PAGE_MODES[mode]['label'],
        'message': str(current.get('message') or ''),
        'updated_by': str(current.get('updated_by') or ''),
        'updated_at': str(current.get('updated_at') or ''),
    }


def atualizar_modo(payload: dict, *, tabela: str, usuario: str, agora: str, garantir_schema, get_conn, atualizar_cache):
    """Grava o modo de exibição de uma página do catálogo. Devolve (corpo, status)."""
    endpoint = str(payload.get('endpoint') or '').strip()
    mode = str(payload.get('mode') or '').strip().lower()
    message = str(payload.get('message') or '').strip()[:500]
    catalog = {page['endpoint']: page for page in _catalog_pages()}
    if endpoint not in catalog:
        return {'ok': False, 'error': 'Página não encontrada no catálogo do QAPP.'}, 404
    if endpoint in PROTECTED_ENDPOINTS and mode != 'original':
        return {'ok': False, 'error': 'A página de controle é protegida e deve permanecer no modo original.'}, 400
    if mode not in PAGE_MODES:
        return {'ok': False, 'error': 'Modo de exibição inválido.'}, 400

    garantir_schema()
    conn = get_conn('banco_dados')
    try:
        conn.execute(
            f'''
            INSERT INTO {tabela} (endpoint, modo, mensagem, atualizado_por, atualizado_em)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(endpoint) DO UPDATE SET
                modo=excluded.modo,
                mensagem=excluded.mensagem,
                atualizado_por=excluded.atualizado_por,
                atualizado_em=excluded.atualizado_em
            ''',
            (endpoint, mode, message, usuario, agora),
        )
        conn.commit()
    finally:
        conn.close()
    settings = atualizar_cache(force=True)
    return {
        'ok': True,
        'message': f'Exibição de {catalog[endpoint]["page"]} atualizada.',
        'item': _page_payload(catalog[endpoint], settings),
    }, 200
