from __future__ import annotations

import threading
import time
from typing import Any

from flask import abort, jsonify, render_template, request, session

from app import nav
from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_conn, get_schema_lock
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp


TABLE_NAME = 'controle_sistema_paginas'
MENU_NAME = 'Sistema'
PAGE_NAME = 'Controle-Sistema'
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

_SCHEMA_READY = False
_SCHEMA_LOCK = get_schema_lock('banco_dados')
_CACHE_LOCK = threading.RLock()
_MODE_CACHE: dict[str, dict[str, str]] = {}
_MODE_CACHE_AT = 0.0
_CACHE_TTL_SECONDS = 3.0


def _ensure_schema() -> None:
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    with _SCHEMA_LOCK:
        if _SCHEMA_READY:
            return
        conn = get_conn('banco_dados')
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                    endpoint TEXT PRIMARY KEY,
                    modo TEXT NOT NULL DEFAULT 'original',
                    mensagem TEXT NOT NULL DEFAULT '',
                    atualizado_por TEXT NOT NULL DEFAULT '',
                    atualizado_em TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_modo ON {TABLE_NAME}(modo)'
            )
            conn.commit()
            _SCHEMA_READY = True
        finally:
            conn.close()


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


def _refresh_cache(force: bool = False) -> dict[str, dict[str, str]]:
    global _MODE_CACHE, _MODE_CACHE_AT
    now = time.monotonic()
    with _CACHE_LOCK:
        if not force and now - _MODE_CACHE_AT < _CACHE_TTL_SECONDS:
            return _MODE_CACHE
        _ensure_schema()
        conn = get_conn('banco_dados')
        try:
            rows = conn.execute(
                f'SELECT endpoint, modo, mensagem, atualizado_por, atualizado_em FROM {TABLE_NAME}'
            ).fetchall()
            _MODE_CACHE = {
                str(row['endpoint']): {
                    'mode': str(row['modo'] or 'original'),
                    'message': str(row['mensagem'] or ''),
                    'updated_by': str(row['atualizado_por'] or ''),
                    'updated_at': str(row['atualizado_em'] or ''),
                }
                for row in rows
            }
            _MODE_CACHE_AT = now
            return _MODE_CACHE
        finally:
            conn.close()


def get_controlled_page_mode(endpoint: str | None) -> dict[str, str] | None:
    key = str(endpoint or '').strip()
    if not key or key in PROTECTED_ENDPOINTS:
        return None
    setting = _refresh_cache().get(key)
    if not setting or setting.get('mode') == 'original':
        return None
    return setting


def _is_admin() -> bool:
    profile, _permissions = get_profile_and_permissions()
    level = str(profile.get('nivel') or '').strip().casefold()
    username = str(profile.get('username') or session.get('username') or '').strip().casefold()
    return bool(profile.get('is_admin')) or level == 'administrador' or username in {'0000000', 'admin'}


def _admin_guard():
    if _is_admin():
        return None
    return jsonify({'ok': False, 'error': 'Apenas Administradores podem alterar o modo das páginas.'}), 403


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


@bp.get('/banco-dados/controle-sistema')
@login_required
def bd_controle_sistema():
    if not _is_admin():
        abort(403)
    _ensure_schema()
    return render_template(
        'banco_dados/controle_sistema.html',
        system_name='banco-dados',
        page_title=PAGE_NAME,
    )


@bp.get('/banco-dados/controle-sistema/data')
@login_required
def bd_controle_sistema_data():
    guard = _admin_guard()
    if guard is not None:
        return guard
    settings = _refresh_cache(force=True)
    pages = [_page_payload(page, settings) for page in _catalog_pages()]
    return jsonify({
        'ok': True,
        'items': pages,
        'modes': [{'value': key, **value} for key, value in PAGE_MODES.items()],
        'summary': {
            'total': len(pages),
            'original': sum(1 for page in pages if page['mode'] == 'original'),
            'controlled': sum(1 for page in pages if page['mode'] != 'original'),
        },
    })


@bp.put('/banco-dados/controle-sistema/mode')
@login_required
def bd_controle_sistema_update():
    guard = _admin_guard()
    if guard is not None:
        return guard
    payload = request.get_json(silent=True) or {}
    endpoint = str(payload.get('endpoint') or '').strip()
    mode = str(payload.get('mode') or '').strip().lower()
    message = str(payload.get('message') or '').strip()[:500]
    catalog = {page['endpoint']: page for page in _catalog_pages()}
    if endpoint not in catalog:
        return jsonify({'ok': False, 'error': 'Página não encontrada no catálogo do QAPP.'}), 404
    if endpoint in PROTECTED_ENDPOINTS and mode != 'original':
        return jsonify({'ok': False, 'error': 'A página de controle é protegida e deve permanecer no modo original.'}), 400
    if mode not in PAGE_MODES:
        return jsonify({'ok': False, 'error': 'Modo de exibição inválido.'}), 400

    updated_by = str(session.get('username') or session.get('user_id') or '').strip()
    updated_at = brasilia_timestamp()
    _ensure_schema()
    conn = get_conn('banco_dados')
    try:
        conn.execute(
            f'''
            INSERT INTO {TABLE_NAME} (endpoint, modo, mensagem, atualizado_por, atualizado_em)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(endpoint) DO UPDATE SET
                modo=excluded.modo,
                mensagem=excluded.mensagem,
                atualizado_por=excluded.atualizado_por,
                atualizado_em=excluded.atualizado_em
            ''',
            (endpoint, mode, message, updated_by, updated_at),
        )
        conn.commit()
    finally:
        conn.close()
    settings = _refresh_cache(force=True)
    return jsonify({
        'ok': True,
        'message': f'Exibição de {catalog[endpoint]["page"]} atualizada.',
        'item': _page_payload(catalog[endpoint], settings),
    })
