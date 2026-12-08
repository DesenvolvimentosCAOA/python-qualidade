from __future__ import annotations

import threading
import time

from flask import abort, jsonify, render_template, request, session

from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_conn, get_schema_lock
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp
from app.web import responder
from app.schema import schema_banco_dados as _schema_banco_dados
from app.services.banco_dados import controle_sistema as _servico
from app.services.banco_dados.controle_sistema import (
    PAGE_MODES,
    _catalog_pages,
    _page_payload,
)


TABLE_NAME = 'controle_sistema_paginas'
MENU_NAME = 'Sistema'
PAGE_NAME = 'Controle-Sistema'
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
            _schema_banco_dados.create_controle_sistema(conn, TABLE_NAME)
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_modo ON {TABLE_NAME}(modo)'
            )
            conn.commit()
            _SCHEMA_READY = True
        finally:
            conn.close()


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
    return _servico.get_controlled_page_mode(endpoint, _refresh_cache=_refresh_cache)


def _is_admin() -> bool:
    profile, _permissions = get_profile_and_permissions()
    username = str(profile.get('username') or session.get('username') or '').strip().casefold()
    return bool(profile.get('is_admin')) or username in {'0000000', 'admin'}


def _admin_guard():
    if _is_admin():
        return None
    return jsonify({'ok': False, 'error': 'Apenas Administradores podem alterar o modo das páginas.'}), 403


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
    return responder(*_servico.atualizar_modo(
        request.get_json(silent=True) or {},
        tabela=TABLE_NAME,
        usuario=str(session.get('username') or session.get('user_id') or '').strip(),
        agora=brasilia_timestamp(),
        garantir_schema=_ensure_schema, get_conn=get_conn, atualizar_cache=_refresh_cache))
