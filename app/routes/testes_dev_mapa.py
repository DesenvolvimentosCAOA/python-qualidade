"""Testes (DEV) › Mapas: desenho vetorial editável da CAOA Montadora (base para seletor de prédios).

O desenho é próprio do QAPP: não depende de serviço de mapas/satélite em tempo de execução.
Coordenadas em metros a partir do ponto de referência (x para leste, y para o sul).
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

from flask import jsonify, render_template, request

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import get_conn, get_schema_lock
from app.routes import bp, login_required
from app.web import responder
from app.routes.sqe.registros.lancamento import _current_colaborador
from app.timezone_utils import brasilia_now
from app.schema import schema_testes_dev as _schema_testes_dev
from app.services.testes_dev_mapa import CATEGORIES, TABLE_NAME
from app import paths
from app.services import testes_dev_mapa as _servico
from app.services.testes_dev_mapa import BIND, CATEGORY_COLORS, META_TABLE


BASE_FILE = paths.MAPA_BASE_JSON
@lru_cache(maxsize=1)
def load_base() -> dict:
    return json.loads(BASE_FILE.read_text(encoding='utf-8'))


def _limits() -> tuple[float, float, float, float]:
    x, y, width, height = load_base()['viewbox']
    margin = 300
    return x - margin, y - margin, x + width + margin, y + height + margin


def ensure_schema() -> None:
    return _servico.ensure_schema(_insert_base_elements=_insert_base_elements, get_conn=get_conn)


def _insert_base_elements(conn, *, author: str) -> int:
    return _servico._insert_base_elements(conn, author=author, load_base=load_base)


def _permissions() -> dict[str, bool]:
    return _servico._permissions(
        get_profile_and_permissions=get_profile_and_permissions,
        user_can_access=user_can_access)


def _access_guard(*, admin: bool = False):
    permissions = _permissions()
    if permissions['is_admin'] or (permissions['can_edit'] and not admin):
        return None
    message = 'Apenas administradores podem restaurar o desenho.' if admin else 'Você não possui permissão para editar o mapa.'
    return jsonify({'ok': False, 'error': message}), 403


def _point(raw: Any) -> list[float]:
    return _servico._point(raw, _limits=_limits)


def _validated_geometry(raw: Any) -> dict:
    return _servico._validated_geometry(raw, _point=_point)


@bp.get('/testes-dev/mapa-caoa')
@login_required
def testes_dev_mapa_caoa():
    ensure_schema()
    base = load_base()
    return render_template(
        'testes_dev/mapa_caoa.html',
        system_name='testes-dev',
        base=base,
        categories=CATEGORIES,
        category_colors=CATEGORY_COLORS,
        permissions=_permissions(),
    )


@bp.get('/testes-dev/mapa-caoa/api/elementos')
@login_required
def testes_dev_mapa_caoa_list():
    ensure_schema()
    return responder(*_servico.listar(get_conn=get_conn))


@bp.post('/testes-dev/mapa-caoa/api/elementos')
@login_required
def testes_dev_mapa_caoa_create():
    guard = _access_guard()
    if guard:
        return guard
    return responder(*_servico.criar(
        request.get_json(silent=True) or {}, get_conn=get_conn, ensure_schema=ensure_schema,
        agora=brasilia_now, autor=_current_colaborador, validar_geometria=_validated_geometry))


@bp.put('/testes-dev/mapa-caoa/api/elementos/<int:element_id>')
@login_required
def testes_dev_mapa_caoa_update(element_id: int):
    guard = _access_guard()
    if guard:
        return guard
    return responder(*_servico.atualizar(
        element_id, request.get_json(silent=True) or {}, get_conn=get_conn, ensure_schema=ensure_schema,
        agora=brasilia_now, autor=_current_colaborador, validar_geometria=_validated_geometry))


@bp.delete('/testes-dev/mapa-caoa/api/elementos/<int:element_id>')
@login_required
def testes_dev_mapa_caoa_delete(element_id: int):
    guard = _access_guard()
    if guard:
        return guard
    return responder(*_servico.excluir(element_id, get_conn=get_conn, ensure_schema=ensure_schema))


@bp.post('/testes-dev/mapa-caoa/api/restaurar')
@login_required
def testes_dev_mapa_caoa_reset():
    guard = _access_guard(admin=True)
    if guard:
        return guard
    return responder(*_servico.restaurar(
        get_conn=get_conn, ensure_schema=ensure_schema, autor=_current_colaborador,
        inserir_base=_insert_base_elements))
