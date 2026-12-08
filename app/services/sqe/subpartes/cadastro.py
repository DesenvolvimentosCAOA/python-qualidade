"""SQE > Sub-Partes: regras e consultas de cadastro (sem HTTP)."""
from __future__ import annotations
from app.common.paging import ler_limite
from app.db_sqlite import (
    get_conn,
)
from app.job_carros_model import (
    list_version_tables,
)
from app.schema.schema_sqe_galpao import (
    TABELA_SUBPARTES,
)
from app.services.sqe.subpartes.base import (
    BRAND_LABELS,
    _build_table_name,
    _friendly_model,
    _next_sequential_sub_number,
    _normalize_brand_key,
    _normalize_text,
    _safe_token,
)


def cadastro_pecas(args, *, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    brand_key = _normalize_brand_key(args.get('marca'))
    model_key = _normalize_text(args.get('modelo')).lower().replace(' ', '')
    version_key = _normalize_text(args.get('versao'))
    if not brand_key or not model_key or not version_key:
        return {'ok': False, 'error': 'Parâmetros inválidos.'}, 400

    table_name = _build_table_name(brand_key, model_key, version_key)
    allowed = set(list_version_tables())
    if table_name not in allowed:
        return {'ok': False, 'error': 'Tabela da versão não encontrada.'}, 404

    query = _normalize_text(args.get('q'))
    safe_limit, safe_offset = ler_limite(args, padrao=24, maximo=100)

    where_parts = ['TRIM(COALESCE(part_number, "")) <> ""']
    params: list = []
    if query:
        like = f'%{query}%'
        where_parts.append(
            '('
            'UPPER(COALESCE(part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(part_name_eng, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like, like, like])
    where_sql = f"WHERE {' AND '.join(where_parts)}"

    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()

        cur.execute(
            f'''
            SELECT COUNT(1)
            FROM (
                SELECT 1
                FROM "{table_name}"
                {where_sql}
                GROUP BY UPPER(TRIM(COALESCE(part_number, "")))
            ) grouped
            ''',
            params,
        )
        total = int((cur.fetchone() or [0])[0] or 0)

        cur.execute(
            f'''
            SELECT
                UPPER(TRIM(COALESCE(part_number, ""))) AS part_number,
                MAX(COALESCE(NULLIF(TRIM(part_name), ""), NULLIF(TRIM(part_name_eng), ""), "")) AS part_name,
                MAX(COALESCE(TRIM(imagem_url), "")) AS imagem_url
            FROM "{table_name}"
            {where_sql}
            GROUP BY UPPER(TRIM(COALESCE(part_number, "")))
            ORDER BY part_number
            LIMIT ? OFFSET ?
            ''',
            [*params, safe_limit, safe_offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = []
    for row in rows:
        part_number = _normalize_text(row[0] if not isinstance(row, dict) else row.get('part_number')).upper()
        if not part_number:
            continue
        part_name = _normalize_text(row[1] if not isinstance(row, dict) else row.get('part_name'))
        image_url = _normalize_text(row[2] if not isinstance(row, dict) else row.get('imagem_url'))
        items.append(
            {
                'part_number': part_number,
                'part_name': part_name,
                'imagem_url': image_url,
            }
        )

    return {
            'ok': True,
            'items': items,
            'table': table_name,
            'total': total,
            'limit': safe_limit,
            'offset': safe_offset,
            'has_more': (safe_offset + len(items)) < total,
        }, 200


def cadastro_salvar(files, form, *, _get_conn, _save_photo_file, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    payload = form or {}

    brand_key = _normalize_brand_key(payload.get('marca'))
    model_key = _normalize_text(payload.get('modelo')).lower().replace(' ', '')
    version_key = _normalize_text(payload.get('versao'))
    part_number = _safe_token(payload.get('part_number'))
    part_name = _normalize_text(payload.get('part_name'))
    sub_name = _normalize_text(payload.get('sub_name'))

    if not brand_key or not model_key or not version_key:
        return {'ok': False, 'error': 'Marca, veículo e versão são obrigatórios.'}, 400
    if not part_number or not part_name:
        return {'ok': False, 'error': 'Part number e part name são obrigatórios.'}, 400
    if not sub_name:
        return {'ok': False, 'error': 'Sub name é obrigatório.'}, 400

    conn = _get_conn()
    try:
        cur = conn.cursor()

        sub_number = _next_sequential_sub_number(cur, part_number)

        cur.execute(
            f'SELECT COUNT(1) FROM {TABELA_SUBPARTES} WHERE UPPER(COALESCE(sub_number, "")) = UPPER(?)',
            (sub_number,),
        )
        exists = int((cur.fetchone() or [0])[0] or 0)
        if exists:
            return {'ok': False, 'error': 'Sub number já existe. Use outro valor.'}, 400

        photo_file = files.get('foto')
        photo_path = _save_photo_file(photo_file, brand_key, sub_number)

        cur.execute(
            f'''
            INSERT INTO {TABELA_SUBPARTES}
            (part_number, part_name, sub_number, sub_name, modelo, marca)
            VALUES (?, ?, ?, ?, ?, ?)
            ''',
            (
                part_number,
                part_name,
                sub_number,
                sub_name,
                _friendly_model(model_key),
                BRAND_LABELS.get(brand_key, brand_key.title()),
            ),
        )
        conn.commit()
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}, 400
    finally:
        conn.close()

    return {
            'ok': True,
            'message': 'Sub-parte cadastrada com sucesso.',
            'sub_number': sub_number,
            'foto_path': photo_path,
        }, 200
