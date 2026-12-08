"""Regras de negocio de sqe > subpartes > estoque (sem HTTP).

Usado pelas rotas em app/routes/sqe/subpartes/estoque.py; pode ser testado sem Flask."""
from __future__ import annotations

from app.common.excel import anexo_xlsx, montar_planilha
from app.common.paging import faixa, ler_pagina, total_paginas
from app.services.sqe.subpartes.base import _normalize_text, _safe_int
from app.schema.schema_sqe_galpao import (
    TABELA_SUBPARTES_ESTOQUE,
)
from app.timezone_utils import (
    brasilia_timestamp,
)


def _subpartes_estoque_where(args) -> tuple[str, list]:
    """Filtros do estoque; sempre somente endereços com saldo positivo."""
    where = ['COALESCE(qtd, 0) > 0']
    params: list = []
    q = _normalize_text(args.get('q'))
    if q:
        like = f'%{q}%'
        where.append(
            '('
            'UPPER(COALESCE(part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(modelo, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(marca, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(endereco, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like] * 7)
    marca = _normalize_text(args.get('marca'))
    if marca:
        where.append('UPPER(TRIM(COALESCE(marca, ""))) = UPPER(?)')
        params.append(marca)
    modelo = _normalize_text(args.get('modelo'))
    if modelo:
        where.append('UPPER(TRIM(COALESCE(modelo, ""))) = UPPER(?)')
        params.append(modelo)
    return f"WHERE {' AND '.join(where)}", params


def _parse_enderecos(raw: object) -> list[dict]:
    enderecos = []
    for chunk in _normalize_text(raw).split('\x1e'):
        if not chunk:
            continue
        endereco, qtd, data_entrada = (chunk.split('\x1f') + ['', '', ''])[:3]
        enderecos.append({
            'endereco': _normalize_text(endereco),
            'qtd': _safe_int(qtd, 0),
            'data_entrada': _normalize_text(data_entrada),
        })
    return sorted(enderecos, key=lambda item: item['endereco'].upper())


def _xlsx_text(value: object) -> str:
    text = _normalize_text(value)
    return f"'{text}" if text.startswith(('=', '+', '-', '@')) else text


def _xlsx_datetime(value: object):
    from datetime import datetime

    text = _normalize_text(value)
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d', '%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y'):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return _xlsx_text(text) or None


def estoque_data(args, *, ESTOQUE_GROUP_COLUMNS, ESTOQUE_SORTS, _component_photo_url, _get_conn, _subpartes_facets, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    page, per_page = ler_pagina(args)
    offset = (page - 1) * per_page
    sort_key = _normalize_text(args.get('sort')) or 'marca'
    order_sql = ESTOQUE_SORTS.get(sort_key, ESTOQUE_SORTS['marca'])
    where_sql, params = _subpartes_estoque_where(args)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT COUNT(1) AS itens, COALESCE(SUM(qtd_total), 0) AS pecas FROM (
                SELECT SUM(COALESCE(qtd, 0)) AS qtd_total FROM {TABELA_SUBPARTES_ESTOQUE}
                {where_sql}
                GROUP BY {ESTOQUE_GROUP_COLUMNS}
            )
            ''',
            params,
        )
        summary_row = cur.fetchone()
        total = _safe_int(summary_row['itens'], 0)
        cur.execute(
            f'''
            SELECT COUNT(DISTINCT UPPER(TRIM(COALESCE(endereco, '')))) AS enderecos
            FROM {TABELA_SUBPARTES_ESTOQUE} {where_sql}
            ''',
            params,
        )
        enderecos_total = _safe_int((cur.fetchone() or {'enderecos': 0})['enderecos'], 0)

        # Endereços de cada sub-parte em uma coluna (separadores de controle ASCII, sem colisão com texto).
        cur.execute(
            f'''
            SELECT
                {ESTOQUE_GROUP_COLUMNS},
                SUM(COALESCE(qtd, 0)) AS qtd_total,
                MAX(COALESCE(data_entrada, '')) AS ultima_entrada,
                GROUP_CONCAT(
                    COALESCE(endereco, '') || char(31) || COALESCE(qtd, 0) || char(31) || COALESCE(data_entrada, ''),
                    char(30)
                ) AS enderecos_raw
            FROM {TABELA_SUBPARTES_ESTOQUE}
            {where_sql}
            GROUP BY {ESTOQUE_GROUP_COLUMNS}
            ORDER BY {order_sql}
            LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        rows = cur.fetchall()
        facets = _subpartes_facets(cur, TABELA_SUBPARTES_ESTOQUE, _normalize_text(args.get('marca')), only_positive=True)
    finally:
        conn.close()

    total_pages = total_paginas(total, per_page)
    items = [
        {
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'modelo': _normalize_text(row['modelo']),
            'marca': _normalize_text(row['marca']),
            'qtd_total': _safe_int(row['qtd_total'], 0),
            'ultima_entrada': _normalize_text(row['ultima_entrada']),
            'enderecos': _parse_enderecos(row['enderecos_raw']),
            'foto_url': _component_photo_url(_normalize_text(row['marca']), _normalize_text(row['sub_number'])),
        }
        for row in (rows or [])
    ]

    return {
        'ok': True,
        'items': items,
        'total': total,
        'page': page,
        'total_pages': total_pages,
        'per_page': per_page,
        'start': faixa(total, offset, per_page)[0],
        'end': faixa(total, offset, per_page)[1],
        'summary': {'itens': total, 'pecas': _safe_int(summary_row['pecas'], 0), 'enderecos': enderecos_total},
        'facets': facets,
    }, 200


def estoque_exportar(args, *, ESTOQUE_GROUP_COLUMNS, _get_conn, ensure_bd_subpartes_tables):
    """Devolve (corpo, status); com status 200 o corpo são os argumentos de send_file."""
    ensure_bd_subpartes_tables()
    where_sql, params = _subpartes_estoque_where(args)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT marca, modelo, part_number, part_name, sub_number, sub_name, endereco,
                   COALESCE(qtd, 0) AS qtd, data_entrada
            FROM {TABELA_SUBPARTES_ESTOQUE}
            {where_sql}
            ORDER BY UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, '')), UPPER(COALESCE(endereco, ''))
            ''',
            params,
        )
        detail_rows = cur.fetchall() or []
        cur.execute(
            f'''
            SELECT {ESTOQUE_GROUP_COLUMNS}, SUM(COALESCE(qtd, 0)) AS qtd_total,
                   COUNT(DISTINCT UPPER(TRIM(COALESCE(endereco, '')))) AS enderecos,
                   MAX(COALESCE(data_entrada, '')) AS ultima_entrada
            FROM {TABELA_SUBPARTES_ESTOQUE}
            {where_sql}
            GROUP BY {ESTOQUE_GROUP_COLUMNS}
            ORDER BY UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, ''))
            ''',
            params,
        )
        summary_rows = cur.fetchall() or []
    finally:
        conn.close()

    colunas = ['Marca', 'Modelo', 'Part Number', 'Part Name', 'Sub Number', 'Sub Name']
    textos = ('marca', 'modelo', 'part_number', 'part_name', 'sub_number', 'sub_name')
    formato = {'estilo': 'negrito', 'datas': ('I',), 'larguras': (12, 18, 18, 34, 20, 34, 14, 11, 17)}
    stream = montar_planilha([
        {
            'titulo': 'Estoque por endereço',
            'cabecalho': [*colunas, 'Endereço', 'Qtd', 'Data de entrada'],
            'linhas': [[*(_xlsx_text(row[c]) for c in textos), _xlsx_text(row['endereco']),
                        _safe_int(row['qtd'], 0), _xlsx_datetime(row['data_entrada'])] for row in detail_rows],
            **formato,
        },
        {
            'titulo': 'Saldo por sub-parte',
            'cabecalho': [*colunas, 'Qtd total', 'Endereços', 'Última entrada'],
            'linhas': [[*(_xlsx_text(row[c]) for c in textos), _safe_int(row['qtd_total'], 0),
                        _safe_int(row['enderecos'], 0), _xlsx_datetime(row['ultima_entrada'])] for row in summary_rows],
            **formato,
        },
    ])
    filename = f"estoque_subpartes_{brasilia_timestamp()[:10].replace('-', '')}.xlsx"
    return anexo_xlsx(stream, filename), 200
