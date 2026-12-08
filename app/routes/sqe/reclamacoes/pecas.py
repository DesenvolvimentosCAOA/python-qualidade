from __future__ import annotations

import os
import sqlite3
import threading
import time
from typing import Any

from flask import jsonify, render_template, redirect, url_for

from app.routes import bp, login_required
from app.db_sqlite import get_conn, get_db_path
from app.services.sqe.reclamacoes.pecas import (
    _append_unique,
    _clean_image_url,
    _clean_text,
    _clean_upper,
    _resolve_catalog_brand,
    _safe_int,
)
from app.services.sqe.reclamacoes import pecas as _servico
from app.services.sqe.reclamacoes.pecas import (
    _CATALOG_CACHE_SECONDS,
    _PAYLOAD_FIELDS,
    _catalog_cache,
)
from app.web import json_error


def _nacionais_db_path() -> str:
    # Mesma fonte do Job Allotment Nacional (bind 'nacionais' em app/db_sqlite.py).
    from app.routes.nacionais import banco_dados as nacionais_db
    return os.path.abspath(nacionais_db.DB_PATH)


def _get_nacionais_part_numbers(part_numbers: list[str]) -> set[str]:
    return _servico._get_nacionais_part_numbers(part_numbers, _nacionais_db_path=_nacionais_db_path)


def _annotate_nacionais_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return _servico._annotate_nacionais_items(items, _get_nacionais_part_numbers=_get_nacionais_part_numbers)


def _aggregate_master_items() -> list[dict[str, Any]]:
    return _servico._aggregate_master_items(
        _annotate_nacionais_items=_annotate_nacionais_items,
        get_conn=get_conn)


# Campos usados pela tela de consulta (o restante só aumentava o JSON de ~5 mil peças).
_catalog_lock = threading.Lock()


def _catalog_version() -> tuple:
    return _servico._catalog_version(_nacionais_db_path=_nacionais_db_path, get_db_path=get_db_path)


def _catalog_items() -> list[dict[str, Any]]:
    # Cache curto por processo: a Master muda por importação (o mtime do banco muda junto).
    return _servico._catalog_items(
        _aggregate_master_items=_aggregate_master_items,
        _catalog_lock=_catalog_lock,
        _catalog_version=_catalog_version)


@bp.route('/sqe/reclamacoes/pecas')
@login_required
def sq_reclamacoes_pecas():
    return redirect(url_for('main.sq_consultas_pecas'))


@bp.route('/sqe/consultas/pecas')
@login_required
def sq_consultas_pecas():
    return render_template('sqe/reclamacoes/pecas.html', system_name='sqe')


@bp.get('/sqe/consultas/pecas/data')
@login_required
def sq_consultas_pecas_data():
    try:
        items = _catalog_items()
        response = jsonify({'ok': True, 'items': items, 'total': len(items)})
        response.headers['Cache-Control'] = 'private, max-age=120'
        return response
    except Exception as exc:
        return json_error(exc, 500)
