"""Regras de negocio de testes_dev_mapa (sem HTTP).

Usado pelas rotas em app/routes/testes_dev_mapa.py; pode ser testado sem Flask."""
from __future__ import annotations

import json
import re
from typing import Any
from app.schema import schema_testes_dev as _schema_testes_dev
from app.timezone_utils import brasilia_now
from app.db_sqlite import get_schema_lock
import math
from app.common.text import strip_text as _text


TABLE_NAME = 'bd_testes_dev_mapa_elementos'

CATEGORIES = ('Prédio', 'Apoio', 'Pátio', 'Área', 'Portaria', 'Ponto', 'Outro')

NAME_MAX = 120

CODE_MAX = 20

DESCRIPTION_MAX = 1000

COLOR_PATTERN = re.compile(r'^#[0-9a-fA-F]{6}$')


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

BIND = 'banco_dados'

META_TABLE = 'bd_testes_dev_mapa_meta'

SEED_KEY = 'seed_base_v1'

PAGE_ACCESS = ('testes-dev', 'Mapas', 'Mapa CAOA Montadora')

CATEGORY_COLORS = {
    'Prédio': '#5b7fb8', 'Apoio': '#8fa3bb', 'Pátio': '#e2d3a6', 'Área': '#9fcf7f',
    'Portaria': '#f59e0b', 'Ponto': '#e11d48', 'Outro': '#a78bfa',
}

MAX_VERTICES = 500

DATETIME_FORMAT = '%Y-%m-%d %H:%M:%S'


def ensure_schema(*, _insert_base_elements, get_conn) -> None:
    with get_schema_lock(BIND):
        conn = get_conn(BIND)
        try:
            _schema_testes_dev.create_mapa_elementos(conn)
            columns = {row[1] for row in conn.execute(f'PRAGMA table_info({TABLE_NAME})')}
            if 'codigo' not in columns:
                conn.execute(f'ALTER TABLE {TABLE_NAME} ADD COLUMN codigo TEXT')
            _schema_testes_dev.create_mapa_meta(conn)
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


def _insert_base_elements(conn, *, author: str, load_base) -> int:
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


def _permissions(*, get_profile_and_permissions, user_can_access) -> dict[str, bool]:
    profile, permissions = get_profile_and_permissions()
    return {
        'can_edit': user_can_access(profile, permissions, *PAGE_ACCESS, True),
        'is_admin': bool(profile.get('is_admin')),
    }


def _point(raw: Any, *, _limits) -> list[float]:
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


def _validated_geometry(raw: Any, *, _point) -> dict:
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


def listar(*, get_conn):
    conn = get_conn(BIND)
    try:
        rows = conn.execute(
            f'''SELECT * FROM {TABLE_NAME}
                 ORDER BY CASE categoria WHEN 'Pátio' THEN 0 WHEN 'Área' THEN 1 ELSE 2 END, codigo, id'''
        ).fetchall()
    finally:
        conn.close()
    return {'ok': True, 'elementos': [_element(row) for row in rows]}, 200


def criar(payload: dict, *, get_conn, ensure_schema, agora, autor, validar_geometria):
    try:
        values = _validated_properties(payload)
        geometry = validar_geometria(payload.get('geometria'))
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400
    ensure_schema()
    now = agora().strftime(DATETIME_FORMAT)
    author = autor()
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
    return {'ok': True, 'elemento': element, 'message': f"\"{values['nome']}\" adicionado ao mapa."}, 201


def atualizar(element_id: int, payload: dict, *, get_conn, ensure_schema, agora, autor, validar_geometria):
    try:
        values: dict[str, str] = _validated_properties(payload, partial=True)
        if 'geometria' in payload:
            values['geometria'] = json.dumps(validar_geometria(payload.get('geometria')))
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400
    if not values:
        return {'ok': False, 'error': 'Nada para atualizar.'}, 400
    ensure_schema()
    values['atualizado_em'] = agora().strftime(DATETIME_FORMAT)
    values['atualizado_por'] = autor()
    conn = get_conn(BIND)
    try:
        assignments = ', '.join(f'{column} = ?' for column in values)
        cursor = conn.execute(f'UPDATE {TABLE_NAME} SET {assignments} WHERE id = ?', [*values.values(), element_id])
        if cursor.rowcount == 0:
            return {'ok': False, 'error': 'Elemento não encontrado.'}, 404
        conn.commit()
        element = _load_element(conn, element_id)
    finally:
        conn.close()
    return {'ok': True, 'elemento': element, 'message': 'Elemento atualizado.'}, 200


def excluir(element_id: int, *, get_conn, ensure_schema):
    ensure_schema()
    conn = get_conn(BIND)
    try:
        cursor = conn.execute(f'DELETE FROM {TABLE_NAME} WHERE id = ?', (element_id,))
        if cursor.rowcount == 0:
            return {'ok': False, 'error': 'Elemento não encontrado.'}, 404
        conn.commit()
    finally:
        conn.close()
    return {'ok': True, 'message': 'Elemento removido do mapa.'}, 200


def restaurar(*, get_conn, ensure_schema, autor, inserir_base):
    ensure_schema()
    conn = get_conn(BIND)
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute(f'DELETE FROM {TABLE_NAME}')
        total = inserir_base(conn, author=autor())
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {'ok': True, 'total': total, 'message': f'Desenho original restaurado ({total} elementos).'}, 200
