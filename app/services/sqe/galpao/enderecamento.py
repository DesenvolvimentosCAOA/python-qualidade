"""Regras de negocio de sqe > galpao > enderecamento (sem HTTP).

Usado pelas rotas em app/routes/sqe/galpao/enderecamento.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.common.text import normalize_text as _normalize_text

LIST_COLUMNS = (
    'id',
    'bqr',
    'part_number',
    'part_name',
    'qtde',
    'tipo',
    'coletado',
    'data_coleta',
    'endereco',
    'obs_transferencia',
)


def _query_items(args, reenderecar: bool = False, *, ESTOQUE_TABLE_NAME, _get_conn, ensure_bd_galpao_estoque_table) -> dict:
    ensure_bd_galpao_estoque_table()
    page = max(int(args.get('page') or 1), 1)
    per_page = max(min(int(args.get('per_page') or 20), 200), 1)
    query = _normalize_text(args.get('q'))

    if reenderecar:
        where_clause = (
            "WHERE COALESCE(TRIM(endereco), '') <> '' "
            "AND UPPER(COALESCE(TRIM(coletado), '')) = 'SIM' "
            "AND COALESCE(TRIM(bqr), '') <> ''"
        )
    else:
        where_clause = "WHERE COALESCE(TRIM(endereco), '') = '' AND COALESCE(TRIM(bqr), '') <> ''"
    params: list[object] = []
    if query:
        like = f'%{query}%'
        searchable = (
            'CAST(id AS TEXT)',
            'COALESCE(bqr, "")',
            'COALESCE(part_number, "")',
            'COALESCE(part_name, "")',
            'COALESCE(tipo, "")',
            'COALESCE(coletado, "")',
            'COALESCE(data_coleta, "")',
            'COALESCE(endereco, "")',
            'COALESCE(obs_transferencia, "")',
        )
        where_clause += ' AND (' + ' OR '.join(f'{column} LIKE ?' for column in searchable) + ')'
        params.extend([like] * len(searchable))

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) AS total FROM {ESTOQUE_TABLE_NAME} {where_clause}', params)
        row = cur.fetchone()
        total = int((dict(row).get('total') if row else 0) or 0)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT {", ".join(LIST_COLUMNS)}
              FROM {ESTOQUE_TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        items = [dict(row) for row in (cur.fetchall() or [])]
        return {
            'items': items,
            'page': page,
            'per_page': per_page,
            'total': total,
            'pages': max((total + per_page - 1) // per_page, 1),
        }
    finally:
        conn.close()


def _apply_endereco(ids: list[int], endereco: str, allow_readdress: bool = False, *, ESTOQUE_TABLE_NAME, _get_conn, ensure_bd_galpao_estoque_table) -> int:
    ensure_bd_galpao_estoque_table()
    target_ids = [int(value) for value in ids if int(value) > 0]
    if not target_ids:
        raise ValueError('Selecione ao menos um BQR para endereçar.')
    address_value = _normalize_text(endereco)
    if not address_value:
        raise ValueError('Informe o nome do endereço.')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        updated = 0
        for rid in target_ids:
            if allow_readdress:
                where_extra = (
                    "AND COALESCE(TRIM(endereco), '') <> '' "
                    "AND UPPER(COALESCE(TRIM(coletado), '')) = 'SIM'"
                )
            else:
                where_extra = "AND COALESCE(TRIM(endereco), '') = ''"
            cur.execute(
                f'''
                UPDATE {ESTOQUE_TABLE_NAME}
                   SET endereco = ?
                 WHERE id = ?
                   AND COALESCE(TRIM(bqr), '') <> ''
                   {where_extra}
                ''',
                (address_value, rid),
            )
            updated += int(cur.rowcount or 0)
        conn.commit()
        if updated < 1:
            if allow_readdress:
                raise ValueError('Nenhum item coletado/endereçado foi atualizado com o novo endereço.')
            raise ValueError('Nenhum item pendente foi atualizado com o endereço informado.')
        return updated
    finally:
        conn.close()
