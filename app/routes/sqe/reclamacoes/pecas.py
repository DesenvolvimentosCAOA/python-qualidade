from __future__ import annotations

import os
import sqlite3
import threading
import time
from typing import Any

from flask import jsonify, render_template, redirect, url_for

from app.routes import bp, login_required
from app.db_sqlite import get_conn, get_db_path


def _nacionais_db_path() -> str:
    # Mesma fonte do Job Allotment Nacional (bind 'nacionais' em app/db_sqlite.py).
    from app.routes.nacionais import banco_dados as nacionais_db
    return os.path.abspath(nacionais_db.DB_PATH)


def _clean_text(value: Any) -> str:
    return str(value or '').strip()


def _clean_upper(value: Any) -> str:
    return _clean_text(value).upper()


def _append_unique(values: list[str], value: Any) -> None:
    cleaned = _clean_text(value)
    if not cleaned:
        return
    if cleaned not in values:
        values.append(cleaned)


def _safe_int(value: Any) -> int:
    try:
        return int(value)
    except Exception:
        return 0


# Valores usados na planilha Master para "sem imagem"; não são URLs válidas.
_IMAGE_PLACEHOLDERS = {'', '-', '—', '0', 'none', 'null', 'nan', 'n/a'}


def _clean_image_url(value: Any) -> str:
    url = _clean_text(value)
    if url.lower() in _IMAGE_PLACEHOLDERS:
        return ''
    return url


def _get_nacionais_part_numbers(part_numbers: list[str]) -> set[str]:
    normalized = sorted({_clean_upper(part_number) for part_number in part_numbers if _clean_upper(part_number)})
    if not normalized:
        return set()

    path = _nacionais_db_path()
    if not os.path.isfile(path):
        return set()
    # Somente leitura: a consulta não cria nem altera o banco de nacionais.
    conn = sqlite3.connect(f'file:{path}?mode=ro', uri=True, timeout=5)
    try:
        cur = conn.cursor()
        placeholders = ', '.join('?' for _ in normalized)
        cur.execute(
            f"""
            SELECT DISTINCT UPPER(TRIM(part_number))
            FROM job_nacionais
            WHERE UPPER(TRIM(part_number)) IN ({placeholders})
            """,
            normalized,
        )
        return {_clean_upper(row[0]) for row in cur.fetchall() if row and row[0] is not None}
    except sqlite3.OperationalError:
        return set()
    finally:
        conn.close()


def _annotate_nacionais_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    nacionais = _get_nacionais_part_numbers([item.get('part_number') for item in items if isinstance(item, dict)])
    for item in items:
        if not isinstance(item, dict):
            continue
        part_number = _clean_upper(item.get('part_number'))
        is_nacional = bool(part_number and part_number in nacionais)
        item['is_nacional'] = is_nacional
        item['isNacional'] = is_nacional
        if is_nacional:
            item['brandKey'] = 'nacional'
            item['brandName'] = 'Nacional'
            item['brand_key'] = 'nacional'
            item['brand_name'] = 'Nacional'
    return items


def _guess_brand_from_texts(*values: str) -> tuple[str, str]:
    tokens = [_clean_upper(value) for value in values if _clean_text(value)]
    joined = ' '.join(tokens)
    if 'NACIONAL' in joined:
        return 'nacional', 'Nacional'
    if any(token.startswith(('TL', 'HR')) for token in tokens) or 'HYUNDAI' in joined:
        return 'hyundai', 'Hyundai'
    if any(token.startswith(('T19', 'T1E', 'T18')) for token in tokens) or 'TIGGO' in joined or 'CHERY' in joined:
        return 'chery', 'Chery'
    if any(token.startswith(('CS', 'UNI', 'S202', 'C928', 'C655')) for token in tokens) or 'CHANGAN' in joined or 'AVATR' in joined:
        return 'changan', 'Changan'
    return '', ''


def _resolve_catalog_brand(item: dict[str, Any]) -> tuple[str, str]:
    if item.get('is_nacional') or item.get('isNacional'):
        return 'nacional', 'Nacional'

    raw_brand = _clean_text(item.get('marca'))
    raw_upper = raw_brand.upper()
    if raw_upper == 'CHERY':
        return 'chery', 'Chery'
    if raw_upper == 'CHANGAN':
        return 'changan', 'Changan'
    if raw_upper == 'HYUNDAI':
        return 'hyundai', 'Hyundai'
    if raw_upper == 'NACIONAL':
        return 'nacional', 'Nacional'
    if raw_brand:
        return raw_brand.lower(), raw_brand

    return _guess_brand_from_texts(
        item.get('titulo_op', ''),
        ' '.join(item.get('models') or []),
        ' '.join(item.get('versoes') or []),
        item.get('versao', ''),
    )


def _aggregate_master_items() -> list[dict[str, Any]]:
    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT rowid,
                   titulo_op,
                   part_number,
                   part_name_eng,
                   part_name,
                   versao,
                   estacao,
                   qtd_carro,
                   imagem_url,
                   marca,
                   carro
            FROM Master
            ORDER BY rowid
            """
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    aggregated: dict[str, dict[str, Any]] = {}
    for row in rows:
        part_number = _clean_text(row['part_number'])
        part_name = _clean_text(row['part_name'])
        key = (
            f"PN:{_clean_upper(part_number)}"
            if part_number
            else f"NM:{_clean_upper(part_name)}"
            if part_name
            else f"ROW:{row['rowid']}"
        )

        item = aggregated.get(key)
        if item is None:
            item = {
                'part_number': part_number,
                'part_name': part_name,
                'part_name_eng': _clean_text(row['part_name_eng']),
                'titulo_op': _clean_text(row['titulo_op']),
                'versao': _clean_text(row['versao']),
                'estacao': _clean_text(row['estacao']),
                'qtd_carro': _safe_int(row['qtd_carro']),
                'imagem_url': _clean_image_url(row['imagem_url']),
                'marca': _clean_text(row['marca']),
                'models': [],
                'versoes': [],
                'estacoes': [],
            }
            aggregated[key] = item
        else:
            if not item['part_number'] and part_number:
                item['part_number'] = part_number
            if not item['part_name'] and part_name:
                item['part_name'] = part_name
            if not item['part_name_eng'] and _clean_text(row['part_name_eng']):
                item['part_name_eng'] = _clean_text(row['part_name_eng'])
            if not item['titulo_op'] and _clean_text(row['titulo_op']):
                item['titulo_op'] = _clean_text(row['titulo_op'])
            if not item['versao'] and _clean_text(row['versao']):
                item['versao'] = _clean_text(row['versao'])
            if not item['estacao'] and _clean_text(row['estacao']):
                item['estacao'] = _clean_text(row['estacao'])
            if not item['imagem_url'] and _clean_image_url(row['imagem_url']):
                item['imagem_url'] = _clean_image_url(row['imagem_url'])
            if not item['marca'] and _clean_text(row['marca']):
                item['marca'] = _clean_text(row['marca'])
            item['qtd_carro'] = max(item['qtd_carro'], _safe_int(row['qtd_carro']))

        _append_unique(item['models'], row['carro'])
        _append_unique(item['versoes'], row['versao'])
        _append_unique(item['estacoes'], row['estacao'])

    items = _annotate_nacionais_items(list(aggregated.values()))
    for item in items:
        item['models'] = sorted(item.get('models') or [], key=lambda value: value.casefold())
        item['versoes'] = sorted(item.get('versoes') or [], key=lambda value: value.casefold())
        item['estacoes'] = sorted(item.get('estacoes') or [], key=lambda value: value.casefold())
        brand_key, brand_name = _resolve_catalog_brand(item)
        if brand_key:
            item['brandKey'] = brand_key
            item['brandName'] = brand_name
            item['brand_key'] = brand_key
            item['brand_name'] = brand_name
        item['hasImage'] = bool(item.get('imagem_url'))
    return items


# Campos usados pela tela de consulta (o restante só aumentava o JSON de ~5 mil peças).
_PAYLOAD_FIELDS = ('part_number', 'part_name', 'part_name_eng', 'titulo_op', 'qtd_carro', 'imagem_url',
                   'hasImage', 'isNacional', 'brandKey', 'brandName', 'models', 'versoes', 'estacoes')
_CATALOG_CACHE_SECONDS = 300
_catalog_cache: dict[str, Any] = {'key': None, 'at': 0.0, 'items': None}
_catalog_lock = threading.Lock()


def _catalog_version() -> tuple:
    stamps = []
    for path in (get_db_path('banco_dados'), _nacionais_db_path()):
        try:
            stamps.append(os.path.getmtime(path))
        except OSError:
            stamps.append(0)
    return tuple(stamps)


def _catalog_items() -> list[dict[str, Any]]:
    # Cache curto por processo: a Master muda por importação (o mtime do banco muda junto).
    version = _catalog_version()
    with _catalog_lock:
        cached = _catalog_cache['items']
        if cached is not None and _catalog_cache['key'] == version and time.monotonic() - _catalog_cache['at'] < _CATALOG_CACHE_SECONDS:
            return cached
    items = [{field: item.get(field) for field in _PAYLOAD_FIELDS} for item in _aggregate_master_items()]
    # Medida depois da leitura: o primeiro acesso pode criar o banco de nacionais e mudar o mtime.
    version = _catalog_version()
    with _catalog_lock:
        _catalog_cache.update(key=version, at=time.monotonic(), items=items)
    return items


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
        return jsonify({'ok': False, 'error': str(exc)}), 500
