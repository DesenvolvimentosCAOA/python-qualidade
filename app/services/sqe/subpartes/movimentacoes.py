"""Regras de negocio de sqe > subpartes > movimentacoes (sem HTTP).

Usado pelas rotas em app/routes/sqe/subpartes/movimentacoes.py; pode ser testado sem Flask."""
from __future__ import annotations

from app.common.excel import anexo_xlsx, montar_planilha
from app.common.paging import ler_limite
from app.common.validacao import MSG_QUANTIDADE_ZERO, primeira_falha
import re

from app.services.sqe.subpartes.base import _normalize_level_token, _normalize_text, _quote_identifier, _safe_int
from app.schema.schema_sqe_galpao import (
    TABELA_SUBPARTES,
    TABELA_SUBPARTES_ESTOQUE,
    TABELA_SUBPARTES_MOVIMENTACAO,
)
from app.services.sqe.subpartes.base import (
    _brand_label,
    _insert_movimentacao,
    _key_sql,
    _normalize_brand_key,
    _reserva_join,
    _reserved_qty,
    _stock_qty,
)
from app.services.sqe.subpartes.estoque import (
    _xlsx_datetime,
    _xlsx_text,
)
from app.timezone_utils import (
    brasilia_timestamp,
)


def _movimentacao_date_expr() -> str:
    data_col = _quote_identifier('Data')
    return (
        f"CASE "
        f"WHEN COALESCE({data_col}, '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' THEN substr({data_col}, 1, 10) "
        f"WHEN COALESCE({data_col}, '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*' "
        f"THEN substr({data_col}, 7, 4) || '-' || substr({data_col}, 4, 2) || '-' || substr({data_col}, 1, 2) "
        f"ELSE '' END"
    )


def _movimentacao_where(args) -> tuple[str, list]:
    """Busca livre, tipo (entrada/saída) e período (YYYY-MM-DD, data local da movimentação)."""
    where: list[str] = []
    params: list = []
    q = _normalize_text(args.get('q'))
    if q:
        like = f'%{q}%'
        columns = ('Part_Number', 'Part_Name', 'Sub_Number', 'Sub_Name', 'Origem', 'Motivo', 'endereco', 'Colaborador')
        where.append('(' + ' OR '.join(f'UPPER(COALESCE({_quote_identifier(col)}, "")) LIKE UPPER(?)' for col in columns) + ')')
        params.extend([like] * len(columns))
    tipo = _normalize_level_token(args.get('tipo'))
    if tipo == 'entrada':
        where.append(f"UPPER({_quote_identifier('Tipo')}) = 'ENTRADA'")
    elif tipo == 'saida':
        where.append(f"UPPER({_quote_identifier('Tipo')}) <> 'ENTRADA'")
    for key, operator in (('data_inicial', '>='), ('data_final', '<=')):
        value = _normalize_text(args.get(key))
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            where.append(f'{_movimentacao_date_expr()} {operator} ?')
            params.append(value)
    return (f"WHERE {' AND '.join(where)}" if where else ''), params


def _movimentacao_select_columns() -> str:
    columns = (('rowid', 'id'), ('Tipo', 'tipo'), ('Part_Number', 'part_number'), ('Part_Name', 'part_name'),
               ('Sub_Number', 'sub_number'), ('Sub_Name', 'sub_name'), ('Data', 'data'), ('endereco', 'endereco'),
               ('Motivo', 'motivo'), ('Origem', 'origem'), ('Qtd', 'qtd'), ('Colaborador', 'colaborador'),
               ('Pedido_ID', 'pedido_id'))
    return ', '.join(f'{"rowid" if col == "rowid" else _quote_identifier(col)} AS {alias}' for col, alias in columns)


def _movimentacao_item(row) -> dict:
    return {
        'id': _safe_int(row['id'], 0),
        'tipo': _normalize_text(row['tipo']),
        'part_number': _normalize_text(row['part_number']),
        'part_name': _normalize_text(row['part_name']),
        'sub_number': _normalize_text(row['sub_number']),
        'sub_name': _normalize_text(row['sub_name']),
        'data': _normalize_text(row['data']),
        'endereco': _normalize_text(row['endereco']),
        'motivo': _normalize_text(row['motivo']),
        'origem': _normalize_text(row['origem']),
        'qtd': _safe_int(row['qtd'], 0),
        'colaborador': _normalize_text(row['colaborador']),
        'pedido_id': _safe_int(row['pedido_id'], 0) or None,
    }


def _filtro_movimentacao(args):
    """(marca, busca, limit, offset) das listas de entrada e saída; None com marca inválida."""
    brand_key = _normalize_brand_key(args.get('marca'))
    if not brand_key:
        return None
    return (brand_key, _normalize_text(args.get('q')), *ler_limite(args, padrao=30, maximo=100))


def movimentacoes_subpartes(args, *, _component_photo_url, _get_conn, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    filtro = _filtro_movimentacao(args)
    if not filtro:
        return {'ok': False, 'error': 'Marca inválida.'}, 400
    brand_key, q, limit, offset = filtro

    where = ['UPPER(COALESCE(s.marca, "")) = UPPER(?)']
    params = [_brand_label(brand_key)]
    if q:
        like = f'%{q}%'
        where.append(
            '('
            'UPPER(COALESCE(s.part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.sub_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(s.sub_name, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(where)}"

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {TABELA_SUBPARTES} s {where_sql}', params)
        total = int((cur.fetchone() or [0])[0] or 0)

        cur.execute(
            f'''
            SELECT s.part_number, s.part_name, s.sub_number, s.sub_name, s.modelo, s.marca,
                   COALESCE(e.qtd_estoque, 0) AS qtd_estoque, COALESCE(e.enderecos, 0) AS enderecos
            FROM {TABELA_SUBPARTES} s
            LEFT JOIN (
                SELECT UPPER(COALESCE(marca, '')) AS marca_key, UPPER(COALESCE(sub_number, '')) AS sub_key,
                       SUM(COALESCE(qtd, 0)) AS qtd_estoque, COUNT(1) AS enderecos
                FROM {TABELA_SUBPARTES_ESTOQUE}
                WHERE COALESCE(qtd, 0) > 0
                GROUP BY UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, ''))
            ) e ON e.marca_key = UPPER(COALESCE(s.marca, '')) AND e.sub_key = UPPER(COALESCE(s.sub_number, ''))
            {where_sql}
            ORDER BY UPPER(COALESCE(s.sub_number, '')), UPPER(COALESCE(s.sub_name, ''))
            LIMIT ? OFFSET ?
            ''',
            [*params, limit, offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = [
        {
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'modelo': _normalize_text(row['modelo']),
            'marca': _normalize_text(row['marca']),
            'qtd_estoque': _safe_int(row['qtd_estoque'], 0),
            'enderecos': _safe_int(row['enderecos'], 0),
            'foto_url': _component_photo_url(_normalize_text(row['marca']), _normalize_text(row['sub_number'])),
        }
        for row in (rows or [])
    ]

    return {
            'ok': True,
            'items': items,
            'total': total,
            'limit': limit,
            'offset': offset,
        }, 200


def movimentacoes_estoque_data(args, *, _component_photo_url, _get_conn, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    filtro = _filtro_movimentacao(args)
    if not filtro:
        return {'ok': False, 'error': 'Marca inválida.'}, 400
    brand_key, q, limit, offset = filtro

    where = ['UPPER(COALESCE(marca, "")) = UPPER(?)', 'COALESCE(qtd, 0) > 0']
    params = [_brand_label(brand_key)]
    if q:
        like = f'%{q}%'
        where.append(
            '('
            'UPPER(COALESCE(part_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(part_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_number, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(sub_name, "")) LIKE UPPER(?) '
            'OR UPPER(COALESCE(endereco, "")) LIKE UPPER(?)'
            ')'
        )
        params.extend([like, like, like, like, like])

    where_sql = f"WHERE {' AND '.join(where)}"

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {TABELA_SUBPARTES_ESTOQUE} {where_sql}', params)
        total = int((cur.fetchone() or [0])[0] or 0)

        cur.execute(
            f'''
            SELECT e.*, COALESCE(tot.saldo_sub, 0) AS saldo_sub, COALESCE(res.reservado, 0) AS reservado
            FROM (
                SELECT rowid AS estoque_id, part_number, part_name, sub_number, sub_name, modelo, marca, qtd, endereco, data_entrada
                FROM {TABELA_SUBPARTES_ESTOQUE}
                {where_sql}
                ORDER BY UPPER(COALESCE(sub_number, '')), UPPER(COALESCE(endereco, ''))
                LIMIT ? OFFSET ?
            ) e
            LEFT JOIN (
                SELECT {_key_sql('part_number')} AS part_key, {_key_sql('sub_number')} AS sub_key, SUM(COALESCE(qtd, 0)) AS saldo_sub
                FROM {TABELA_SUBPARTES_ESTOQUE} WHERE COALESCE(qtd, 0) > 0 GROUP BY 1, 2
            ) tot ON tot.part_key = {_key_sql('e.part_number')} AND tot.sub_key = {_key_sql('e.sub_number')}
            {_reserva_join('e')}
            ORDER BY UPPER(COALESCE(e.sub_number, '')), UPPER(COALESCE(e.endereco, ''))
            ''',
            [*params, limit, offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = [
        {
            'qtd_reservada_sub': _safe_int(row['reservado'], 0),
            'qtd_livre_sub': max(_safe_int(row['saldo_sub'], 0) - _safe_int(row['reservado'], 0), 0),
            'estoque_id': int(row['estoque_id'] or 0),
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'sub_number': _normalize_text(row['sub_number']),
            'sub_name': _normalize_text(row['sub_name']),
            'modelo': _normalize_text(row['modelo']),
            'marca': _normalize_text(row['marca']),
            'qtd': _safe_int(row['qtd'], 0),
            'endereco': _normalize_text(row['endereco']),
            'data_entrada': _normalize_text(row['data_entrada']),
            'foto_url': _component_photo_url(_normalize_text(row['marca']), _normalize_text(row['sub_number'])),
        }
        for row in (rows or [])
    ]

    return {
            'ok': True,
            'items': items,
            'total': total,
            'limit': limit,
            'offset': offset,
        }, 200


def movimentacoes_entrada(corpo_json, *, _get_conn, _session_colaborador_label, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    payload = corpo_json or {}

    brand_key = _normalize_brand_key(payload.get('marca'))
    sub_number = _normalize_text(payload.get('sub_number'))
    qtd = _safe_int(payload.get('qtd'), 0)
    endereco = _normalize_text(payload.get('endereco'))
    origem = _normalize_text(payload.get('origem'))

    falha = primeira_falha([
        (brand_key, 'Marca inválida.'),
        (sub_number, 'Sub Number é obrigatório.'),
        (qtd > 0, MSG_QUANTIDADE_ZERO),
        (endereco, 'Endereço é obrigatório.'),
        (origem, 'Origem é obrigatória.'),
    ])
    if falha:
        return {'ok': False, 'error': falha}, 400

    marca_label = _brand_label(brand_key)
    colaborador = _session_colaborador_label()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT part_number, part_name, sub_number, sub_name, modelo, marca
            FROM {TABELA_SUBPARTES}
            WHERE UPPER(COALESCE(marca, '')) = UPPER(?)
              AND UPPER(COALESCE(sub_number, '')) = UPPER(?)
            LIMIT 1
            ''',
            (marca_label, sub_number),
        )
        base_item = cur.fetchone()
        if not base_item:
            return {'ok': False, 'error': 'Sub-parte não encontrada para a marca selecionada.'}, 404

        cur.execute(
            f'''
            SELECT rowid AS estoque_id, COALESCE(qtd, 0) AS qtd
            FROM {TABELA_SUBPARTES_ESTOQUE}
            WHERE UPPER(COALESCE(marca, '')) = UPPER(?)
              AND UPPER(COALESCE(sub_number, '')) = UPPER(?)
              AND UPPER(COALESCE(endereco, '')) = UPPER(?)
            LIMIT 1
            ''',
            (marca_label, sub_number, endereco),
        )
        estoque_row = cur.fetchone()
        now = brasilia_timestamp()
        if estoque_row:
            cur.execute(
                f'''
                UPDATE {TABELA_SUBPARTES_ESTOQUE}
                SET qtd = COALESCE(qtd, 0) + ?,
                    data_entrada = ?
                WHERE rowid = ?
                ''',
                (qtd, now, int(estoque_row['estoque_id'])),
            )
        else:
            cur.execute(
                f'''
                INSERT INTO {TABELA_SUBPARTES_ESTOQUE}
                (part_number, part_name, sub_number, sub_name, modelo, marca, qtd, endereco, data_entrada)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    _normalize_text(base_item['part_number']),
                    _normalize_text(base_item['part_name']),
                    _normalize_text(base_item['sub_number']),
                    _normalize_text(base_item['sub_name']),
                    _normalize_text(base_item['modelo']),
                    marca_label,
                    qtd,
                    endereco,
                    now,
                ),
            )

        _insert_movimentacao(
            cur,
            tipo='Entrada',
            part_number=_normalize_text(base_item['part_number']),
            part_name=_normalize_text(base_item['part_name']),
            sub_number=_normalize_text(base_item['sub_number']),
            sub_name=_normalize_text(base_item['sub_name']),
            endereco=endereco,
            motivo='-',
            origem=origem,
            qtd=qtd,
            colaborador=colaborador,
        )

        conn.commit()
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}, 400
    finally:
        conn.close()

    return {'ok': True, 'message': 'Entrada registrada com sucesso.'}, 200


def movimentacoes_saida(corpo_json, *, _get_conn, _session_colaborador_label, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()
    payload = corpo_json or {}

    estoque_id = _safe_int(payload.get('estoque_id'), 0)
    qtd = _safe_int(payload.get('qtd'), 0)
    motivo = _normalize_text(payload.get('motivo'))

    falha = primeira_falha([
        (estoque_id > 0, 'Sub-parte de estoque inválida.'),
        (qtd > 0, MSG_QUANTIDADE_ZERO),
        (motivo in {'Reparo', 'Descarte', 'Entrega'}, 'Motivo inválido.'),
    ])
    if falha:
        return {'ok': False, 'error': falha}, 400

    colaborador = _session_colaborador_label()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')  # leitura do saldo e baixa na mesma transação
        cur.execute(
            f'''
            SELECT
                rowid AS estoque_id,
                part_number,
                part_name,
                sub_number,
                sub_name,
                modelo,
                marca,
                COALESCE(qtd, 0) AS qtd,
                endereco
            FROM {TABELA_SUBPARTES_ESTOQUE}
            WHERE rowid = ?
            LIMIT 1
            ''',
            (estoque_id,),
        )
        estoque_row = cur.fetchone()
        if not estoque_row:
            return {'ok': False, 'error': 'Item de estoque não encontrado.'}, 404

        current_qtd = _safe_int(estoque_row['qtd'], 0)
        if qtd > current_qtd:
            return {'ok': False, 'error': f'Quantidade máxima disponível: {current_qtd}.'}, 400
        # Saída comum não pode consumir saldo reservado por pedidos (Pendente, Aguardando ou Aprovado).
        saldo_total = _stock_qty(cur, estoque_row['part_number'], estoque_row['sub_number'])
        reservado = _reserved_qty(cur, estoque_row['part_number'], estoque_row['sub_number'])
        livre = max(saldo_total - reservado, 0)
        if qtd > livre:
            return {
                'ok': False,
                'error': (f'Somente {livre} un. livres desta sub-parte: {reservado} un. estão reservadas para pedidos. '
                          'Atenda o pedido em SC - Gestão de Movimentação ou negue-o antes.'),
            }, 409

        remaining = current_qtd - qtd
        if remaining > 0:
            cur.execute(
                f'UPDATE {TABELA_SUBPARTES_ESTOQUE} SET qtd = ? WHERE rowid = ?',
                (remaining, estoque_id),
            )
        else:
            cur.execute(
                f'DELETE FROM {TABELA_SUBPARTES_ESTOQUE} WHERE rowid = ?',
                (estoque_id,),
            )

        _insert_movimentacao(
            cur,
            tipo='Saída',
            part_number=_normalize_text(estoque_row['part_number']),
            part_name=_normalize_text(estoque_row['part_name']),
            sub_number=_normalize_text(estoque_row['sub_number']),
            sub_name=_normalize_text(estoque_row['sub_name']),
            endereco=_normalize_text(estoque_row['endereco']),
            motivo=motivo,
            origem='-',
            qtd=qtd,
            colaborador=colaborador,
        )

        conn.commit()
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}, 400
    finally:
        conn.close()

    return {'ok': True, 'message': 'Saída registrada com sucesso.', 'qtd_restante': remaining}, 200


def movimentacoes_historico(args, *, _colaborador_labels, _get_conn, ensure_bd_subpartes_tables):
    ensure_bd_subpartes_tables()

    limit, offset = ler_limite(args, padrao=100, maximo=500)
    where_sql, params = _movimentacao_where(args)
    table = _quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)
    qtd_col = _quote_identifier('Qtd')
    tipo_col = _quote_identifier('Tipo')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT COUNT(1) AS total,
                   COALESCE(SUM(CASE WHEN UPPER({tipo_col}) = 'ENTRADA' THEN COALESCE({qtd_col}, 0) ELSE 0 END), 0) AS entradas,
                   COALESCE(SUM(CASE WHEN UPPER({tipo_col}) <> 'ENTRADA' THEN COALESCE({qtd_col}, 0) ELSE 0 END), 0) AS saidas
            FROM {table} {where_sql}
            ''',
            params,
        )
        summary_row = cur.fetchone()
        total = _safe_int(summary_row['total'], 0)
        cur.execute(
            f'''
            SELECT {_movimentacao_select_columns()}
            FROM {table}
            {where_sql}
            ORDER BY rowid DESC
            LIMIT ? OFFSET ?
            ''',
            [*params, limit, offset],
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = [_movimentacao_item(row) for row in (rows or [])]
    labels = _colaborador_labels(item['colaborador'] for item in items)
    for item in items:
        item['colaborador_label'] = labels.get(item['colaborador'], item['colaborador'])

    return {
        'ok': True, 'items': items, 'total': total, 'limit': limit, 'offset': offset,
        'summary': {
            'movimentacoes': total,
            'qtd_entradas': _safe_int(summary_row['entradas'], 0),
            'qtd_saidas': _safe_int(summary_row['saidas'], 0),
        },
    }, 200


def movimentacoes_historico_exportar(args, *, _colaborador_labels, _get_conn, ensure_bd_subpartes_tables):
    """Devolve (corpo, status); com status 200 o corpo são os argumentos de send_file."""
    ensure_bd_subpartes_tables()
    where_sql, params = _movimentacao_where(args)
    conn = _get_conn()
    try:
        rows = conn.execute(
            f'''
            SELECT {_movimentacao_select_columns()}
            FROM {_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)}
            {where_sql}
            ORDER BY rowid DESC
            ''',
            params,
        ).fetchall() or []
    finally:
        conn.close()

    items = [_movimentacao_item(row) for row in rows]
    labels = _colaborador_labels(item['colaborador'] for item in items)

    stream = montar_planilha([{
        'titulo': 'Movimentações',
        'cabecalho': ['Data', 'Tipo', 'Part Number', 'Part Name', 'Sub Number', 'Sub Name', 'Qtd', 'Endereço', 'Origem', 'Motivo', 'Pedido', 'Colaborador'],
        'linhas': [[
            _xlsx_datetime(item['data']), _xlsx_text(item['tipo']), _xlsx_text(item['part_number']),
            _xlsx_text(item['part_name']), _xlsx_text(item['sub_number']), _xlsx_text(item['sub_name']),
            item['qtd'], _xlsx_text(item['endereco']), _xlsx_text(item['origem']), _xlsx_text(item['motivo']),
            item['pedido_id'], _xlsx_text(labels.get(item['colaborador'], item['colaborador'])),
        ] for item in items],
        'estilo': 'negrito',
        'datas': ('A',),
        'larguras': (17, 9, 18, 30, 20, 30, 8, 14, 22, 12, 9, 30),
    }])
    filename = f"movimentacoes_subpartes_{brasilia_timestamp()[:10].replace('-', '')}.xlsx"
    return anexo_xlsx(stream, filename), 200
