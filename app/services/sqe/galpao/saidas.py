"""Regras de negocio de sqe > galpao > saidas (sem HTTP).

Usado pelas rotas em app/routes/sqe/galpao/saidas.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.common.text import normalize_text as _normalize_text

SAIDAS_TABLE_NAME = 'bd_galpao_saidas'

SAIDAS_LIST_COLUMNS = (
    'id',
    'id_estoque',
    'bqr',
    'part_number',
    'part_name',
    'qtde',
    'tipo_saida',
    'obs',
    'data_saida',
    'endereco',
)


def _row_value(row, key: str, default=''):
    try:
        value = row[key]
    except (KeyError, IndexError):
        return default
    return default if value is None else value


def _query_stock_ids(args, *, ESTOQUE_TABLE_NAME, _get_conn, ensure_bd_galpao_estoque_table) -> dict:
    ensure_bd_galpao_estoque_table()
    page = max(int(args.get('page') or 1), 1)
    per_page = max(min(int(args.get('per_page') or 20), 200), 1)
    q = _normalize_text(args.get('q'))
    where_clause = ''
    params: list[object] = []
    if q:
        like = f'%{q}%'
        searchable = (
            'CAST(id AS TEXT)',
            'COALESCE(bqr, "")',
            'COALESCE(part_number, "")',
            'COALESCE(part_name, "")',
            'COALESCE(endereco, "")',
        )
        where_clause = ' WHERE ' + ' OR '.join(f'{column} LIKE ?' for column in searchable)
        params.extend([like] * len(searchable))

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) FROM {ESTOQUE_TABLE_NAME}{where_clause}', params)
        total = int(cur.fetchone()[0] or 0)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT
                id, bqr, part_number, part_name, qtde, endereco,
                tipo, coletado, data_coleta, obs_transferencia
              FROM {ESTOQUE_TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        return {
            'items': [dict(row) for row in cur.fetchall()],
            'page': page,
            'per_page': per_page,
            'total': total,
            'pages': max((total + per_page - 1) // per_page, 1),
        }
    finally:
        conn.close()


def _query_saidas(args, *, TIPO_SAIDA_OPTION_MAP, _get_conn, ensure_bd_galpao_saidas_table) -> dict:
    ensure_bd_galpao_saidas_table()
    page = max(int(args.get('page') or 1), 1)
    per_page = max(min(int(args.get('per_page') or 20), 200), 1)
    q = _normalize_text(args.get('q'))
    tipo = TIPO_SAIDA_OPTION_MAP.get(_normalize_text(args.get('tipo')).upper(), '')
    conditions: list[str] = []
    params: list[object] = []
    if q:
        like = f'%{q}%'
        searchable = (
            'CAST(COALESCE(id_estoque, id) AS TEXT)',
            'COALESCE(bqr, "")',
            'COALESCE(part_number, "")',
            'COALESCE(part_name, "")',
            'COALESCE(tipo_saida, "")',
            'COALESCE(obs, "")',
            'COALESCE(data_saida, "")',
            'COALESCE(endereco, "")',
        )
        conditions.append('(' + ' OR '.join(f'{column} LIKE ?' for column in searchable) + ')')
        params.extend([like] * len(searchable))
    if tipo:
        conditions.append('UPPER(TRIM(COALESCE(tipo_saida, ""))) = ?')
        params.append(tipo.upper())
    where_clause = f' WHERE {" AND ".join(conditions)}' if conditions else ''

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) FROM {SAIDAS_TABLE_NAME}{where_clause}', params)
        total = int(cur.fetchone()[0] or 0)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT {", ".join(SAIDAS_LIST_COLUMNS)}
              FROM {SAIDAS_TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        items = [dict(row) for row in cur.fetchall()]
        for item in items:
            item['id_estoque'] = item.get('id_estoque') or item['id']
        return {
            'items': items,
            'tipo': tipo,
            'page': page,
            'per_page': per_page,
            'total': total,
            'pages': max((total + per_page - 1) // per_page, 1),
        }
    finally:
        conn.close()


def _return_saida_to_stock(saida_id: int, *, ESTOQUE_TABLE_NAME, _get_conn, ensure_bd_galpao_estoque_table, ensure_bd_galpao_saidas_table) -> dict:
    ensure_bd_galpao_estoque_table()
    ensure_bd_galpao_saidas_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        cur.execute(
            f'''
            SELECT
                id, COALESCE(id_estoque, id) AS id_estoque, bqr, part_number, part_name, qtde, endereco,
                estoque_tipo, estoque_coletado, estoque_data_coleta, estoque_obs_transferencia
              FROM {SAIDAS_TABLE_NAME}
             WHERE id = ?
             LIMIT 1
            ''',
            (saida_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise ValueError('Registro de saída não encontrado.')
        stock_id = int(row['id_estoque'])

        cur.execute(f'SELECT 1 FROM {ESTOQUE_TABLE_NAME} WHERE id = ? LIMIT 1', (stock_id,))
        if cur.fetchone() is not None:
            raise ValueError(f'O ID {stock_id} já está em uso no estoque por outra linha; o retorno não foi feito.')

        cur.execute(
            f'''
            INSERT INTO {ESTOQUE_TABLE_NAME} (
                id, bqr, part_number, part_name, qtde, tipo,
                coletado, data_coleta, endereco, obs_transferencia
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                stock_id,
                row['bqr'] or '',
                row['part_number'] or '',
                row['part_name'] or '',
                row['qtde'],
                row['estoque_tipo'] or 'RETORNO DE SAIDA',
                row['estoque_coletado'] or 'SIM',
                row['estoque_data_coleta'] or '',
                row['endereco'] or '',
                row['estoque_obs_transferencia'] or '',
            ),
        )
        cur.execute(f'DELETE FROM {SAIDAS_TABLE_NAME} WHERE id = ?', (saida_id,))
        if int(cur.rowcount or 0) != 1:
            raise ValueError('Não foi possível concluir o retorno da saída.')
        conn.commit()
        return {
            'id': stock_id,
            'saida_id': int(row['id']),
            'bqr': row['bqr'] or '',
            'part_number': row['part_number'] or '',
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
