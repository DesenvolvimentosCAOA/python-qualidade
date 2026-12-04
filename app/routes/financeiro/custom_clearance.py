from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from flask import jsonify, render_template, request, session

from app.db_sqlite import get_conn, get_schema_lock
from app.routes import bp, login_required


COST_TABLE = 'financeiro_custom_clearance_costs'
FX_TABLE = 'financeiro_cotacao_dolar'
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


def _clean_text(value: Any) -> str:
    return str(value or '').strip()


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


def _ensure_schema() -> None:
    with get_schema_lock('financeiro'):
        conn = get_conn('financeiro')
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {COST_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    brand TEXT NOT NULL DEFAULT 'CHERY',
                    lote_claim TEXT NOT NULL,
                    bl_hawb TEXT NOT NULL DEFAULT '',
                    tax_ii REAL NOT NULL DEFAULT 0,
                    tax_antidumping REAL NOT NULL DEFAULT 0,
                    tax_siscomex_di REAL NOT NULL DEFAULT 0,
                    clearance_dta REAL NOT NULL DEFAULT 0,
                    clearance_cargo_agent REAL NOT NULL DEFAULT 0,
                    clearance_di REAL NOT NULL DEFAULT 0,
                    clearance_capatazia REAL NOT NULL DEFAULT 0,
                    storage_di REAL NOT NULL DEFAULT 0,
                    frete_santos_ps REAL NOT NULL DEFAULT 0,
                    frete_ps_caoa REAL NOT NULL DEFAULT 0,
                    total_brl REAL NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT '',
                    created_by TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            existing_columns = {
                _clean_text(row[1]).lower()
                for row in conn.execute(f'PRAGMA table_info("{COST_TABLE}")').fetchall()
            }
            if 'brand' not in existing_columns:
                conn.execute(
                    f"ALTER TABLE {COST_TABLE} ADD COLUMN brand TEXT NOT NULL DEFAULT 'CHERY'"
                )
            conn.execute(
                f"UPDATE {COST_TABLE} SET brand = 'CHERY' WHERE TRIM(COALESCE(brand, '')) = ''"
            )
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {FX_TABLE} (
                    quote_date TEXT PRIMARY KEY,
                    usd_brl_rate REAL NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{COST_TABLE}_brand_lote ON {COST_TABLE} (brand, lote_claim)'
            )
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{COST_TABLE}_bl ON {COST_TABLE} (bl_hawb)'
            )
            conn.commit()
        finally:
            conn.close()


def _quotes(selected_date: str = '') -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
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


def _serialize_rows(exchange_rate: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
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


@bp.get('/financeiro/custos-nao-qualidade/custom-clearance')
@login_required
def financeiro_custos_custom_clearance():
    _ensure_schema()
    return render_template('financeiro/custos_custom_clearance.html', system_name='financeiro')


@bp.get('/financeiro/custos-nao-qualidade/custom-clearance/data')
@login_required
def financeiro_custos_custom_clearance_data():
    selected_quote_date = _clean_text(request.args.get('quote_date'))
    if selected_quote_date:
        try:
            datetime.strptime(selected_quote_date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'ok': False, 'error': 'Data da cotação inválida.'}), 400
    quotes, selected_quote = _quotes(selected_quote_date)
    exchange_rate = float(selected_quote['rate']) if selected_quote else 0.0
    items, debit_note = _serialize_rows(exchange_rate)
    total_brl = round(sum(float(item['total_brl']) for item in items), 2)
    summary_by_brand = {}
    for brand in DEFAULT_BRANDS:
        brand_items = [item for item in items if item['brand'] == brand]
        brand_claims = [item for item in debit_note if item['brand'] == brand]
        brand_total_brl = round(sum(float(item['total_brl']) for item in brand_items), 2)
        summary_by_brand[brand] = {
            'records': len(brand_items),
            'claims': len(brand_claims),
            'total_brl': brand_total_brl,
            'total_usd': round(brand_total_brl / exchange_rate, 2) if exchange_rate > 0 else 0.0,
        }
    return jsonify({
        'ok': True,
        'brands': list(DEFAULT_BRANDS),
        'items': items,
        'debit_note': debit_note,
        'dollar_quotes': quotes,
        'selected_quote': selected_quote,
        'summary': {
            'records': len(items),
            'claims': len(debit_note),
            'total_brl': total_brl,
            'total_usd': round(total_brl / exchange_rate, 2) if exchange_rate > 0 else 0.0,
        },
        'summary_by_brand': summary_by_brand,
    })


@bp.post('/financeiro/custos-nao-qualidade/custom-clearance/costs')
@login_required
def financeiro_custos_custom_clearance_create():
    payload = request.get_json(silent=True) or {}
    try:
        values, total = _cost_payload(payload)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    _ensure_schema()
    now = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
    username = _clean_text(session.get('username') or session.get('user_id'))
    columns = ('brand', 'lote_claim', 'bl_hawb', *COST_FIELDS)
    conn = get_conn('financeiro')
    try:
        cursor = conn.execute(
            f'''
            INSERT INTO {COST_TABLE}
                ({', '.join(columns)}, total_brl, created_at, created_by, updated_at, updated_by)
            VALUES ({', '.join('?' for _ in columns)}, ?, ?, ?, ?, ?)
            ''',
            tuple(values[column] for column in columns) + (float(total), now, username, now, username),
        )
        conn.commit()
        record_id = int(cursor.lastrowid)
    finally:
        conn.close()
    return jsonify({'ok': True, 'id': record_id, 'message': 'Custo de Custom Clearance cadastrado com sucesso.'}), 201


@bp.put('/financeiro/custos-nao-qualidade/custom-clearance/costs/<int:record_id>')
@login_required
def financeiro_custos_custom_clearance_update(record_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        values, total = _cost_payload(payload)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    _ensure_schema()
    now = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
    username = _clean_text(session.get('username') or session.get('user_id'))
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
            tuple(values[column] for column in columns) + (float(total), now, username, record_id),
        )
        if cursor.rowcount <= 0:
            conn.rollback()
            return jsonify({'ok': False, 'error': 'Registro não encontrado.'}), 404
        conn.commit()
    finally:
        conn.close()
    return jsonify({'ok': True, 'message': 'Custo atualizado com sucesso.'})


@bp.delete('/financeiro/custos-nao-qualidade/custom-clearance/costs/<int:record_id>')
@login_required
def financeiro_custos_custom_clearance_delete(record_id: int):
    _ensure_schema()
    conn = get_conn('financeiro')
    try:
        cursor = conn.execute(f'DELETE FROM {COST_TABLE} WHERE id = ?', (record_id,))
        if cursor.rowcount <= 0:
            conn.rollback()
            return jsonify({'ok': False, 'error': 'Registro não encontrado.'}), 404
        conn.commit()
    finally:
        conn.close()
    return jsonify({'ok': True, 'message': 'Custo removido com sucesso.'})


@bp.put('/financeiro/custos-nao-qualidade/custom-clearance/dollar-rate')
@login_required
def financeiro_custos_custom_clearance_dollar_rate():
    payload = request.get_json(silent=True) or {}
    quote_date = _clean_text(payload.get('quote_date'))
    try:
        datetime.strptime(quote_date, '%Y-%m-%d')
    except ValueError:
        return jsonify({'ok': False, 'error': 'Informe uma data válida para a cotação.'}), 400
    try:
        usd_brl_rate = _decimal_value(
            payload.get('usd_brl_rate'),
            field_name='Cotação do dólar',
            precision='0.0001',
        )
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    if usd_brl_rate <= 0 or usd_brl_rate > Decimal('1000'):
        return jsonify({'ok': False, 'error': 'A cotação deve ser maior que zero e menor que 1.000.'}), 400

    _ensure_schema()
    now = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
    username = _clean_text(session.get('username') or session.get('user_id'))
    conn = get_conn('financeiro')
    try:
        conn.execute(
            f'''
            INSERT INTO {FX_TABLE} (quote_date, usd_brl_rate, updated_at, updated_by)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(quote_date) DO UPDATE SET
                usd_brl_rate = excluded.usd_brl_rate,
                updated_at = excluded.updated_at,
                updated_by = excluded.updated_by
            ''',
            (quote_date, float(usd_brl_rate), now, username),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({
        'ok': True,
        'quote': {'date': quote_date, 'rate': float(usd_brl_rate)},
        'message': 'Cotação do dólar salva com sucesso.',
    })
