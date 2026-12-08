"""Regras de negocio de api > bi (sem HTTP).

Usado pelas rotas em app/routes/api/bi.py; pode ser testado sem Flask."""
from __future__ import annotations

from datetime import date, datetime

from app.common.text import normalize_text as _normalize_text
from app.services.sqe.galpao.estoque import (
    LIST_COLUMNS,
    STATUS_ATIVO,
    TABLE_NAME,
    _apply_item_status,
    _build_status_map,
)


def _serialize_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or '').strip()
    if not text or text == '—':
        return None

    for pattern in ('%d/%m/%Y', '%Y-%m-%d', '%d/%m/%Y %H:%M:%S', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _aging_days(value):
    parsed = _serialize_date(value)
    if parsed is None:
        return None
    return max((date.today() - parsed).days, 0)


def _serialize_master_row(kind: str, archived: bool, item: dict):
    row = dict(item or {})
    row['lista_tipo'] = kind
    row['arquivo'] = archived
    row['marca'] = row.get('marca') or ''
    return row

_ALL_BRAND_TOKENS = {'', '*', 'all', 'todas', 'todos'}


def _resolve_bi_brand_filter(raw_brand: str, *, sqe_lista_mestra):
    normalized = str(raw_brand or '').strip().lower()
    if normalized in _ALL_BRAND_TOKENS:
        return list(sqe_lista_mestra.ALLOWED_BRANDS)

    brand = sqe_lista_mestra._resolve_master_brand(raw_brand)
    if not brand:
        raise ValueError('Marca invalida. Use Chery, Changan, Hyundai ou todas.')
    return [brand]


def estoque_galpao(args, *, garantir_tabela, get_conn):
    """Estoque do galpão SQE para o Power BI (lista JSON). Devolve (corpo, status)."""
    q = _normalize_text(args.get('q'))
    where_clause = ''
    params = []
    if q:
        like = f'%{q}%'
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
        where_clause = ' WHERE ' + ' OR '.join(f'{column} LIKE ?' for column in searchable)
        params.extend([like] * len(searchable))

    garantir_tabela()
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT {", ".join(LIST_COLUMNS)}
              FROM {TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
            ''',
            params,
        )
        items = [dict(row) for row in cur.fetchall() or []]
        status_map = _build_status_map(cur, [item.get('bqr') for item in items])
        payload = []
        for item in items:
            normalized = _apply_item_status(item, status_map)
            payload.append(
                {
                    'id': normalized.get('id'),
                    'bqr': normalized.get('bqr') or '',
                    'part_number': normalized.get('part_number') or '',
                    'part_name': normalized.get('part_name') or '',
                    'qtde': normalized.get('qtde'),
                    'tipo': normalized.get('tipo') or '',
                    'coletado': normalized.get('coletado') or '',
                    'data_coleta': normalized.get('data_coleta') or '',
                    'aging_dias': _aging_days(normalized.get('data_coleta')),
                    'endereco': normalized.get('endereco') or '',
                    'obs_transferencia': normalized.get('obs_transferencia') or '',
                    'status': normalized.get('status_registro') or STATUS_ATIVO,
                    'status_label': normalized.get('status_label') or 'Ativo',
                    'is_cancelado': bool(normalized.get('is_cancelado')),
                }
            )
        return payload, 200
    finally:
        conn.close()
