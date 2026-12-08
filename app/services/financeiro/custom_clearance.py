"""Regras de negocio de financeiro > custom_clearance (sem HTTP).

Usado pelas rotas em app/routes/financeiro/custom_clearance.py; pode ser testado sem Flask."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any
from app.schema.schema_financeiro import COST_TABLE
from app.schema.schema_financeiro import FX_TABLE
from app.services.financeiro.cotacao import gravar_cotacao
from collections import defaultdict
from app.common.text import strip_text as _clean_text


COST_FIELDS = (
    'tax_ii',
    'tax_antidumping',
    'tax_siscomex_di',
    'clearance_dta',
    'clearance_cargo_agent',
    'clearance_di',
    'clearance_capatazia',
    'storage_di',
    'frete_santos_ps',
    'frete_ps_caoa',
)

DEFAULT_BRANDS = ('CHERY', 'CHANGAN')


def _decimal_value(
    value: Any,
    *,
    field_name: str = 'Valor',
    precision: str = '0.01',
) -> Decimal:
    raw = _clean_text(value)
    if not raw:
        return Decimal('0.00')
    raw = raw.replace('R$', '').replace('US$', '').replace(' ', '')
    if ',' in raw and '.' in raw:
        raw = raw.replace('.', '').replace(',', '.')
    else:
        raw = raw.replace(',', '.')
    try:
        parsed = Decimal(raw)
    except (InvalidOperation, ValueError):
        raise ValueError(f'{field_name} inválido.') from None
    if parsed < 0 or parsed > Decimal('1000000000'):
        raise ValueError(f'{field_name} deve estar entre 0 e 1.000.000.000.')
    return parsed.quantize(Decimal(precision), rounding=ROUND_HALF_UP)


def _cost_payload(payload: dict[str, Any]) -> tuple[dict[str, Any], Decimal]:
    brand = _clean_text(payload.get('brand') or 'CHERY').upper()
    lote_claim = _clean_text(payload.get('lote_claim'))
    bl_hawb = _clean_text(payload.get('bl_hawb'))
    if not lote_claim:
        raise ValueError('Informe o Lote Claim.')
    if brand not in DEFAULT_BRANDS:
        raise ValueError('Selecione Chery ou Changan.')
    if len(lote_claim) > 150 or len(bl_hawb) > 150:
        raise ValueError('Lote Claim e BL-HAWB devem possuir no máximo 150 caracteres.')

    values: dict[str, Any] = {'brand': brand, 'lote_claim': lote_claim, 'bl_hawb': bl_hawb}
    total = Decimal('0.00')
    for field in COST_FIELDS:
        amount = _decimal_value(payload.get(field), field_name=field.replace('_', ' '))
        values[field] = float(amount)
        total += amount
    total = total.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return values, total


def _quotes(selected_date: str = '', *, _ensure_schema, get_conn) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    _ensure_schema()
    conn = get_conn('financeiro')
    try:
        rows = conn.execute(
            f'''
            SELECT quote_date, usd_brl_rate, updated_at, updated_by
              FROM {FX_TABLE}
             ORDER BY quote_date DESC
            '''
        ).fetchall()
    finally:
        conn.close()
    quotes = [
        {
            'date': _clean_text(row['quote_date']),
            'rate': round(float(row['usd_brl_rate'] or 0), 4),
            'updated_at': _clean_text(row['updated_at']),
            'updated_by': _clean_text(row['updated_by']),
        }
        for row in rows
    ]
    selected = next((quote for quote in quotes if quote['date'] == selected_date), None)
    if selected is None and not selected_date and quotes:
        selected = quotes[0]
    return quotes, selected


def _serialize_rows(exchange_rate: float, *, get_conn) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    conn = get_conn('financeiro')
    try:
        rows = conn.execute(
            f'''
            SELECT *
              FROM {COST_TABLE}
             ORDER BY id DESC
            '''
        ).fetchall()
    finally:
        conn.close()

    items: list[dict[str, Any]] = []
    claims: dict[str, dict[str, Any]] = defaultdict(lambda: {
        'brand': '',
        'lote_claim': '',
        'bl_hawb': set(),
        'entries': 0,
        'total_brl': 0.0,
    })
    for row in rows:
        item = dict(row)
        item['total_brl'] = round(float(item.get('total_brl') or 0), 2)
        item['total_usd'] = round(item['total_brl'] / exchange_rate, 2) if exchange_rate > 0 else 0.0
        items.append(item)

        item['brand'] = _clean_text(item.get('brand') or 'CHERY').upper()
        claim_key = f"{item['brand']}::{_clean_text(item.get('lote_claim')).upper()}"
        claim = claims[claim_key]
        claim['brand'] = item['brand']
        claim['lote_claim'] = _clean_text(item.get('lote_claim'))
        if _clean_text(item.get('bl_hawb')):
            claim['bl_hawb'].add(_clean_text(item.get('bl_hawb')))
        claim['entries'] += 1
        claim['total_brl'] += item['total_brl']

    debit_note: list[dict[str, Any]] = []
    for claim in claims.values():
        total_brl = round(float(claim['total_brl']), 2)
        debit_note.append({
            'brand': claim['brand'],
            'lote_claim': claim['lote_claim'],
            'bl_hawb': ' · '.join(sorted(claim['bl_hawb'])) or '-',
            'bl_count': len(claim['bl_hawb']),
            'entries': int(claim['entries']),
            'total_brl': total_brl,
            'exchange_rate': round(exchange_rate, 4),
            'total_usd': round(total_brl / exchange_rate, 2) if exchange_rate > 0 else 0.0,
        })
    debit_note.sort(key=lambda item: (item['total_brl'], item['lote_claim']), reverse=True)
    return items, debit_note


def criar_custo(payload: dict, usuario: str, *, get_conn, garantir_schema):
    try:
        values, total = _cost_payload(payload)
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400
    garantir_schema()
    now = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
    columns = ('brand', 'lote_claim', 'bl_hawb', *COST_FIELDS)
    conn = get_conn('financeiro')
    try:
        cursor = conn.execute(
            f'''
            INSERT INTO {COST_TABLE}
                ({', '.join(columns)}, total_brl, created_at, created_by, updated_at, updated_by)
            VALUES ({', '.join('?' for _ in columns)}, ?, ?, ?, ?, ?)
            ''',
            tuple(values[column] for column in columns) + (float(total), now, usuario, now, usuario),
        )
        conn.commit()
        record_id = int(cursor.lastrowid)
    finally:
        conn.close()
    return {'ok': True, 'id': record_id, 'message': 'Custo de Custom Clearance cadastrado com sucesso.'}, 201


def atualizar_custo(record_id: int, payload: dict, usuario: str, *, get_conn, garantir_schema):
    try:
        values, total = _cost_payload(payload)
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400
    garantir_schema()
    now = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
    columns = ('brand', 'lote_claim', 'bl_hawb', *COST_FIELDS)
    assignments = ', '.join(f'{column} = ?' for column in columns)
    conn = get_conn('financeiro')
    try:
        cursor = conn.execute(
            f'''
            UPDATE {COST_TABLE}
               SET {assignments}, total_brl = ?, updated_at = ?, updated_by = ?
             WHERE id = ?
            ''',
            tuple(values[column] for column in columns) + (float(total), now, usuario, record_id),
        )
        if cursor.rowcount <= 0:
            conn.rollback()
            return {'ok': False, 'error': 'Registro não encontrado.'}, 404
        conn.commit()
    finally:
        conn.close()
    return {'ok': True, 'message': 'Custo atualizado com sucesso.'}, 200


def excluir_custo(record_id: int, *, get_conn, garantir_schema):
    garantir_schema()
    conn = get_conn('financeiro')
    try:
        cursor = conn.execute(f'DELETE FROM {COST_TABLE} WHERE id = ?', (record_id,))
        if cursor.rowcount <= 0:
            conn.rollback()
            return {'ok': False, 'error': 'Registro não encontrado.'}, 404
        conn.commit()
    finally:
        conn.close()
    return {'ok': True, 'message': 'Custo removido com sucesso.'}, 200


def salvar_cotacao(payload: dict, usuario: str, *, get_conn, garantir_schema):
    quote_date = _clean_text(payload.get('quote_date'))
    try:
        datetime.strptime(quote_date, '%Y-%m-%d')
    except ValueError:
        return {'ok': False, 'error': 'Informe uma data válida para a cotação.'}, 400
    try:
        usd_brl_rate = _decimal_value(
            payload.get('usd_brl_rate'),
            field_name='Cotação do dólar',
            precision='0.0001',
        )
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400
    if usd_brl_rate <= 0 or usd_brl_rate > Decimal('1000'):
        return {'ok': False, 'error': 'A cotação deve ser maior que zero e menor que 1.000.'}, 400
    gravar_cotacao(quote_date, float(usd_brl_rate), usuario, datetime.now().strftime('%d/%m/%Y %H:%M:%S'),
                   get_conn=get_conn, garantir_schema=garantir_schema)
    return {
        'ok': True,
        'quote': {'date': quote_date, 'rate': float(usd_brl_rate)},
        'message': 'Cotação do dólar salva com sucesso.',
    }, 200
