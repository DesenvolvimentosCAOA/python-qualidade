"""Testes (DEV) › Mapas: desenho vetorial editável da CAOA Montadora (base para seletor de prédios).

O desenho é próprio do QAPP: não depende de serviço de mapas/satélite em tempo de execução.
Coordenadas em metros a partir do ponto de referência (x para leste, y para o sul).
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from flask import jsonify, render_template, request

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import get_conn, get_schema_lock
from app.routes import bp, login_required
from app.routes.sqe.registros.lancamento import _current_colaborador
from app.timezone_utils import brasilia_now


BIND = 'banco_dados'
TABLE_NAME = 'bd_testes_dev_mapa_elementos'
META_TABLE = 'bd_testes_dev_mapa_meta'
SEED_KEY = 'seed_base_v1'
BASE_FILE = Path(__file__).with_name('testes_dev_mapa_base.json')
PAGE_ACCESS = ('testes-dev', 'Mapas', 'Mapa CAOA Montadora')
CATEGORIES = ('Prédio', 'Apoio', 'Pátio', 'Área', 'Portaria', 'Ponto', 'Outro')
CATEGORY_COLORS = {
    'Prédio': '#5b7fb8', 'Apoio': '#8fa3bb', 'Pátio': '#e2d3a6', 'Área': '#9fcf7f',
    'Portaria': '#f59e0b', 'Ponto': '#e11d48', 'Outro': '#a78bfa',
}
NAME_MAX = 120
CODE_MAX = 20
DESCRIPTION_MAX = 1000
MAX_VERTICES = 500
COLOR_PATTERN = re.compile(r'^#[0-9a-fA-F]{6}$')
DATETIME_FORMAT = '%Y-%m-%d %H:%M:%S'


def _text(value: Any) -> str:
    return str(value or '').strip()


@lru_cache(maxsize=1)
def load_base() -> dict:
    return json.loads(BASE_FILE.read_text(encoding='utf-8'))


def _limits() -> tuple[float, float, float, float]:
    x, y, width, height = load_base()['viewbox']
    margin = 300
    return x - margin, y - margin, x + width + margin, y + height + margin


def ensure_schema() -> None:
    with get_schema_lock(BIND):
        conn = get_conn(BIND)
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    codigo TEXT,
                    nome TEXT NOT NULL,
                    categoria TEXT NOT NULL,
                    cor TEXT NOT NULL,
                    descricao TEXT,
                    geometria TEXT NOT NULL,
                    criado_em TEXT,
                    criado_por TEXT,
                    atualizado_em TEXT,
                    atualizado_por TEXT
                )
                '''
            )
            columns = {row[1] for row in conn.execute(f'PRAGMA table_info({TABLE_NAME})')}
            if 'codigo' not in columns:
                conn.execute(f'ALTER TABLE {TABLE_NAME} ADD COLUMN codigo TEXT')
            conn.execute(f'CREATE TABLE IF NOT EXISTS {META_TABLE} (chave TEXT PRIMARY KEY, valor TEXT)')
            seed_sql = f'SELECT 1 FROM {META_TABLE} WHERE chave = ?'
            if conn.execute(seed_sql, (SEED_KEY,)).fetchone():
                return
            # Carga inicial única do desenho base (refeita somente pelo "restaurar" do administrador).
            conn.execute('BEGIN IMMEDIATE')
            if not conn.execute(seed_sql, (SEED_KEY,)).fetchone():
                _insert_base_elements(conn, author='Desenho base')
                conn.execute(
                    f'INSERT INTO {META_TABLE} (chave, valor) VALUES (?, ?)',
                    (SEED_KEY, brasilia_now().strftime(DATETIME_FORMAT)),
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def _insert_base_elements(conn, *, author: str) -> int:
    now = brasilia_now().strftime(DATETIME_FORMAT)
    rows = []
    for item in load_base()['elementos']:
        geometry = {'type': 'Polygon', 'coordinates': item['pts']}
        descricao = item.get('descricao') or f"Área aproximada: {item['area_m2']:,} m².".replace(',', '.')
        rows.append((
            item['codigo'], item['nome'], item['categoria'], item.get('cor') or CATEGORY_COLORS[item['categoria']],
            descricao, json.dumps(geometry), now, author, now, author,
        ))
    conn.executemany(
        f'''INSERT INTO {TABLE_NAME}
            (codigo, nome, categoria, cor, descricao, geometria, criado_em, criado_por, atualizado_em, atualizado_por)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        rows,
    )
    return len(rows)


def _permissions() -> dict[str, bool]:
    profile, permissions = get_profile_and_permissions()
    return {
        'can_edit': user_can_access(profile, permissions, *PAGE_ACCESS, True),
        'is_admin': bool(profile.get('is_admin')),
    }


def _access_guard(*, admin: bool = False):
    permissions = _permissions()
    if permissions['is_admin'] or (permissions['can_edit'] and not admin):
        return None
    message = 'Apenas administradores podem restaurar o desenho.' if admin else 'Você não possui permissão para editar o mapa.'
    return jsonify({'ok': False, 'error': message}), 403


def _point(raw: Any) -> list[float]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError('Coordenada inválida.')
    try:
        x, y = float(raw[0]), float(raw[1])
    except (TypeError, ValueError):
        raise ValueError('Coordenada inválida.') from None
    min_x, min_y, max_x, max_y = _limits()
    if not (math.isfinite(x) and math.isfinite(y)) or not (min_x <= x <= max_x and min_y <= y <= max_y):
        raise ValueError('O elemento precisa ficar dentro da área do desenho.')
    return [round(x, 1), round(y, 1)]


def _validated_geometry(raw: Any) -> dict:
    if not isinstance(raw, dict) or raw.get('type') not in ('Polygon', 'Point'):
        raise ValueError('Geometria inválida: use polígono ou ponto.')
    if raw['type'] == 'Point':
        return {'type': 'Point', 'coordinates': _point(raw.get('coordinates'))}
    coordinates = raw.get('coordinates')
    if not isinstance(coordinates, list):
        raise ValueError('Polígono inválido.')
    points = [_point(item) for item in coordinates]
    if len(points) > 1 and points[0] == points[-1]:
        points.pop()
    if len(points) < 3:
        raise ValueError('O polígono precisa de pelo menos 3 vértices.')
    if len(points) > MAX_VERTICES:
        raise ValueError(f'O polígono pode ter no máximo {MAX_VERTICES} vértices.')
    return {'type': 'Polygon', 'coordinates': points}


def _validated_properties(payload: dict, *, partial: bool = False) -> dict[str, str]:
    values: dict[str, str] = {}
    if not partial or 'nome' in payload:
        nome = _text(payload.get('nome'))
        if not nome:
            raise ValueError('Informe o nome do elemento.')
        if len(nome) > NAME_MAX:
            raise ValueError(f'O nome deve ter no máximo {NAME_MAX} caracteres.')
        values['nome'] = nome
    if not partial or 'codigo' in payload:
        codigo = _text(payload.get('codigo')).upper()
        if len(codigo) > CODE_MAX:
            raise ValueError(f'O código deve ter no máximo {CODE_MAX} caracteres.')
        values['codigo'] = codigo
    if not partial or 'categoria' in payload:
        key = _text(payload.get('categoria')).casefold()
        categoria = next((item for item in CATEGORIES if item.casefold() == key), '')
        if not categoria:
            raise ValueError('Selecione uma categoria válida.')
        values['categoria'] = categoria
    if not partial or 'cor' in payload:
        cor = _text(payload.get('cor'))
        if not COLOR_PATTERN.match(cor):
            raise ValueError('Cor inválida.')
        values['cor'] = cor.lower()
    if not partial or 'descricao' in payload:
        descricao = _text(payload.get('descricao'))
        if len(descricao) > DESCRIPTION_MAX:
            raise ValueError(f'A descrição deve ter no máximo {DESCRIPTION_MAX} caracteres.')
        values['descricao'] = descricao
    return values


def _element(row: Any) -> dict:
    item = dict(row)
    return {
        'id': item['id'],
        'codigo': item.get('codigo') or '',
        'nome': item['nome'],
        'categoria': item['categoria'],
        'cor': item['cor'],
        'descricao': item.get('descricao') or '',
        'geometria': json.loads(item['geometria']),
        'atualizado_em': item.get('atualizado_em') or '',
        'atualizado_por': item.get('atualizado_por') or '',
    }


def _load_element(conn, element_id: int) -> dict | None:
    row = conn.execute(f'SELECT * FROM {TABLE_NAME} WHERE id = ?', (element_id,)).fetchone()
    return _element(row) if row else None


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
    conn = get_conn(BIND)
    try:
        rows = conn.execute(
            f'''SELECT * FROM {TABLE_NAME}
                 ORDER BY CASE categoria WHEN 'Pátio' THEN 0 WHEN 'Área' THEN 1 ELSE 2 END, codigo, id'''
        ).fetchall()
    finally:
        conn.close()
    return jsonify({'ok': True, 'elementos': [_element(row) for row in rows]})


@bp.post('/testes-dev/mapa-caoa/api/elementos')
@login_required
def testes_dev_mapa_caoa_create():
    guard = _access_guard()
    if guard:
        return guard
    payload = request.get_json(silent=True) or {}
    try:
        values = _validated_properties(payload)
        geometry = _validated_geometry(payload.get('geometria'))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    ensure_schema()
    now = brasilia_now().strftime(DATETIME_FORMAT)
    author = _current_colaborador()
    conn = get_conn(BIND)
    try:
        cursor = conn.execute(
            f'''INSERT INTO {TABLE_NAME}
                (codigo, nome, categoria, cor, descricao, geometria, criado_em, criado_por, atualizado_em, atualizado_por)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (values['codigo'], values['nome'], values['categoria'], values['cor'], values['descricao'],
             json.dumps(geometry), now, author, now, author),
        )
        conn.commit()
        element = _load_element(conn, int(cursor.lastrowid))
    finally:
        conn.close()
    return jsonify({'ok': True, 'elemento': element, 'message': f"\"{values['nome']}\" adicionado ao mapa."}), 201


@bp.put('/testes-dev/mapa-caoa/api/elementos/<int:element_id>')
@login_required
def testes_dev_mapa_caoa_update(element_id: int):
    guard = _access_guard()
    if guard:
        return guard
    payload = request.get_json(silent=True) or {}
    try:
        values: dict[str, str] = _validated_properties(payload, partial=True)
        if 'geometria' in payload:
            values['geometria'] = json.dumps(_validated_geometry(payload.get('geometria')))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    if not values:
        return jsonify({'ok': False, 'error': 'Nada para atualizar.'}), 400
    ensure_schema()
    values['atualizado_em'] = brasilia_now().strftime(DATETIME_FORMAT)
    values['atualizado_por'] = _current_colaborador()
    conn = get_conn(BIND)
    try:
        assignments = ', '.join(f'{column} = ?' for column in values)
        cursor = conn.execute(f'UPDATE {TABLE_NAME} SET {assignments} WHERE id = ?', [*values.values(), element_id])
        if cursor.rowcount == 0:
            return jsonify({'ok': False, 'error': 'Elemento não encontrado.'}), 404
        conn.commit()
        element = _load_element(conn, element_id)
    finally:
        conn.close()
    return jsonify({'ok': True, 'elemento': element, 'message': 'Elemento atualizado.'})


@bp.delete('/testes-dev/mapa-caoa/api/elementos/<int:element_id>')
@login_required
def testes_dev_mapa_caoa_delete(element_id: int):
    guard = _access_guard()
    if guard:
        return guard
    ensure_schema()
    conn = get_conn(BIND)
    try:
        cursor = conn.execute(f'DELETE FROM {TABLE_NAME} WHERE id = ?', (element_id,))
        if cursor.rowcount == 0:
            return jsonify({'ok': False, 'error': 'Elemento não encontrado.'}), 404
        conn.commit()
    finally:
        conn.close()
    return jsonify({'ok': True, 'message': 'Elemento removido do mapa.'})


@bp.post('/testes-dev/mapa-caoa/api/restaurar')
@login_required
def testes_dev_mapa_caoa_reset():
    guard = _access_guard(admin=True)
    if guard:
        return guard
    ensure_schema()
    conn = get_conn(BIND)
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute(f'DELETE FROM {TABLE_NAME}')
        total = _insert_base_elements(conn, author=_current_colaborador())
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({'ok': True, 'total': total, 'message': f'Desenho original restaurado ({total} elementos).'})
