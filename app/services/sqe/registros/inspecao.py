"""Regras de negocio de sqe > registros > inspecao (sem HTTP).

Usado pelas rotas em app/routes/sqe/registros/inspecao.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.services.sqe.registros.comum import excluir_por_id, exportar_lancamentos
from app.common.dates import parse_date_value as _parse_date_value
from app.common.paging import parse_number as _parse_number
from math import ceil

COLUNAS_INSPECAO = (
    ('Seq', 'seq', None),
    ('ID', 'id', None),
    ('Data', 'data', 'data'),
    ('Turno', 'turno', None),
    ('Part Number', 'part_number', None),
    ('Peça', 'part_name', None),
    ('Modelo', 'modelo', None),
    ('Qtd OK', 'qtd_ok', 'numero'),
    ('Qtd NG', 'qtd_ng', 'numero'),
    ('Total', 'qtd_ttl', 'numero'),
    ('Tempo', 'tempo', 'tempo'),
    ('Problema', 'prob', None),
    ('Código', 'code', None),
    ('Colaborador', 'colaborador', None),
    ('Lote', 'lote', None),
    ('Case', 'lote_case', None),
    ('Prédio', 'predio', None),
)


def _fetch_inspecao(
    q: str = '',
    predio: str = '',
    page: int = 1,
    per_page: int = 20,
    sort_seq: str = 'none',
    sort_data: str = 'newest',
    sort_qtd: str = 'none',
    include_pagination: bool = True, *, _get_inspecao_total, ensure_input_inspecao_table, get_conn, turno_from_datetime_text):
    ensure_input_inspecao_table()
    conn = get_conn('sqe')
    conn.row_factory = None
    try:
        cur = conn.cursor()
        cur.execute(
            """
                     SELECT id AS pk,
                         selected_id AS id,
                     data,
                     part_number,
                     part_name,
                     modelo,
                     qtd_ok,
                     qtd_ng,
                     qtd_ttl,
                     tempo,
                     prob,
                     code,
                     colaborador,
                     lote,
                     lote_case,
                     predio
            FROM bd_inputdados_inspecao
            ORDER BY id DESC
            """
        )
        rows = cur.fetchall()
        cols = [c[0] for c in cur.description]
    finally:
        conn.close()

    items = [dict(zip(cols, r)) for r in rows]
    for row in items:
        row['turno'] = turno_from_datetime_text(row.get('data'))
    q_lower = (q or '').lower()
    predio_lower = (predio or '').lower()

    filtered = []
    for row in items:
        if predio_lower and (row.get('predio') or '').lower() != predio_lower:
            continue
        if q_lower:
            haystack = [
                row.get('id'),
                row.get('part_number'),
                row.get('part_name'),
                row.get('modelo'),
                row.get('prob'),
                row.get('code'),
                row.get('colaborador'),
                row.get('lote'),
                row.get('lote_case'),
                row.get('predio'),
            ]
            if not any(q_lower in str(value).lower() for value in haystack if value is not None):
                continue
        filtered.append(row)

    if sort_data == 'oldest':
        filtered.sort(key=lambda row: _parse_date_value(row.get('data')), reverse=False)
    else:
        filtered.sort(key=lambda row: _parse_date_value(row.get('data')), reverse=True)
    if sort_qtd == 'desc':
        filtered.sort(key=_get_inspecao_total, reverse=True)
    if sort_seq in {'asc', 'desc'}:
        filtered.sort(key=lambda row: _parse_number(row.get('pk')), reverse=(sort_seq == 'desc'))

    for idx, row in enumerate(filtered, start=1):
        row['seq'] = idx

    total = len(filtered)
    total_pages = max(1, ceil(total / per_page)) if include_pagination else 1
    current_page = min(max(1, page), total_pages)
    if include_pagination:
        start = (current_page - 1) * per_page
        paged_items = filtered[start:start + per_page]
    else:
        paged_items = filtered

    return {
        'ok': True,
        'items': paged_items,
        'total': total,
        'page': current_page,
        'per_page': per_page,
        'pages': total_pages,
        'summary': {
            'filtered': total,
            'returned': len(paged_items),
            'tab': 'Inspeção',
        },
    }


def inspecao_export(args, *, EXCEL_DATE_FORMAT, EXCEL_DURATION_FORMAT, _fetch_inspecao, _normalize_sort_value):
    """Devolve (corpo, status); com status 200 o corpo são os argumentos de send_file."""
    try:
        payload = _fetch_inspecao(
            q=args.get('q', '').strip(),
            predio=args.get('predio', '').strip(),
            page=1,
            per_page=1,
            sort_seq=_normalize_sort_value(args.get('sort_seq'), {'none', 'asc', 'desc'}, 'none'),
            sort_data=_normalize_sort_value(args.get('sort_data'), {'none', 'newest', 'oldest'}, 'newest'),
            sort_qtd=_normalize_sort_value(args.get('sort_qtd'), {'none', 'desc'}, 'none'),
            include_pagination=False,
        )
        return exportar_lancamentos(
            'Inspecao', 'inspecao.xlsx', COLUNAS_INSPECAO, payload['items'],
            formato_data=EXCEL_DATE_FORMAT, formato_duracao=EXCEL_DURATION_FORMAT), 200
    except Exception as e:
        return {'ok': False, 'error': str(e)}, 500


def inspecao_delete(row_id, *, ensure_input_inspecao_table, get_conn):
    return excluir_por_id('bd_inputdados_inspecao', row_id, ensure=ensure_input_inspecao_table, get_conn=get_conn)
