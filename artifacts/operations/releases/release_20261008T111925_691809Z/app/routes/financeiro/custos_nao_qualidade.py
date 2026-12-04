from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from flask import jsonify, render_template, request, session

from app.db_sqlite import get_conn, get_schema_lock
from app.routes import bp, login_required


RATE_TABLE = 'financeiro_custos_padrao'
FX_TABLE = 'financeiro_cotacao_dolar'
COST_TYPES = {'rework', 'inspection'}
DEFAULT_BRANDS = ('CHERY', 'CHANGAN')


def _ensure_schema() -> None:
    with get_schema_lock('financeiro'):
        conn = get_conn('financeiro')
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {RATE_TABLE} (
                    brand TEXT NOT NULL,
                    cost_type TEXT NOT NULL,
                    standard_cost REAL NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (brand, cost_type)
                )
                '''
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
            conn.commit()
        finally:
            conn.close()


def _clean_text(value: Any) -> str:
    return str(value or '').strip()


def _brand_name(value: Any, bqri: Any = '') -> str:
    token = _clean_text(value).upper()
    bqri_token = _clean_text(bqri).upper()
    if 'CHERY' in token or bqri_token.startswith('CH-'):
        return 'CHERY'
    if 'CHANGAN' in token or bqri_token.startswith('CG-'):
        return 'CHANGAN'
    return token or 'SEM MARCA'


def _model_key(value: Any) -> str:
    return re.sub(r'[^A-Z0-9]+', '', _clean_text(value).upper()) or 'SEM_MODELO'


def _vehicle_name(value: Any) -> str:
    """Collapse SQE versions into the commercial vehicle used by Finance."""
    raw = _clean_text(value)
    token = _model_key(raw)
    if token.startswith('T18') or 'TIGGO8' in token:
        return 'Tiggo 8'
    if token.startswith('T1E') or 'TIGGO7' in token:
        return 'Tiggo 7'
    if token.startswith('T19') or 'TIGGO5' in token:
        return 'Tiggo 5'
    if token.startswith('S202') or token.startswith('UNIT'):
        return 'UNI-T'
    if token.startswith('C928'):
        return 'C928'
    if token.startswith('C655'):
        return 'C655'
    if token.startswith('M1D'):
        return 'M1D'
    if 'TUCSON' in token:
        return 'Tucson'
    if token.startswith('HR'):
        return 'HR'
    if token in {'COMUM', 'LV2', 'LV4', 'ADAS', 'LC', 'HC', 'ICE'}:
        return 'Veiculo nao identificado'
    return raw or 'Sem veiculo'


def _number(value: Any) -> float:
    text = _clean_text(value).replace(' ', '')
    if not text:
        return 0.0
    if ',' in text and '.' in text:
        text = text.replace('.', '').replace(',', '.')
    else:
        text = text.replace(',', '.')
    try:
        return max(0.0, float(text))
    except (TypeError, ValueError):
        return 0.0


def _time_seconds(value: Any) -> int:
    text = _clean_text(value)
    if not text:
        return 0
    parts = text.split(':')
    try:
        if len(parts) == 3:
            hours, minutes, seconds = [int(float(part or 0)) for part in parts]
            return max(0, hours * 3600 + minutes * 60 + seconds)
        if len(parts) == 2:
            minutes, seconds = [int(float(part or 0)) for part in parts]
            return max(0, minutes * 60 + seconds)
        return max(0, int(float(text)))
    except (TypeError, ValueError):
        return 0


def _format_duration(seconds: Any) -> str:
    total = max(0, int(round(_number(seconds))))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f'{hours:03d}:{minutes:02d}:{secs:02d}'


def _date_period(value: Any) -> tuple[str, str]:
    text = _clean_text(value)
    for pattern in ('%d/%m/%Y %H:%M', '%d/%m/%Y', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
        try:
            parsed = datetime.strptime(text, pattern)
            return parsed.strftime('%Y-%m'), parsed.strftime('%m/%Y')
        except ValueError:
            continue
    match = re.search(r'(?P<day>\d{1,2})/(?P<month>\d{1,2})/(?P<year>\d{4})', text)
    if match:
        month = int(match.group('month'))
        year = int(match.group('year'))
        if 1 <= month <= 12:
            return f'{year:04d}-{month:02d}', f'{month:02d}/{year:04d}'
    return '', 'Sem período'


def _activity_map(conn) -> dict[str, dict[str, str]]:
    rows = conn.execute(
        '''
        SELECT ID, display_id, Marca, modelo, part_number, part_name, problema, code, bqri
        FROM bd_cadastro_retr_insp
        WHERE TRIM(COALESCE(bqri, '')) <> ''
        ORDER BY ID ASC
        '''
    ).fetchall()
    output: dict[str, dict[str, str]] = {}
    for row in rows:
        key = _clean_text(row['display_id']).upper()
        if key:
            output[key] = dict(row)
    return output


def _launch_rows(conn, cost_type: str):
    if cost_type == 'rework':
        return conn.execute(
            '''
            SELECT id, data, part_number, part_name, modelo, marca, qtd,
                   '' AS qtd_ok, '' AS qtd_ng, '' AS qtd_ttl,
                   prob, tempo, code, selected_id
            FROM bd_inputdados_retrabalho
            ORDER BY id ASC
            '''
        ).fetchall()
    return conn.execute(
        '''
        SELECT id, data, part_number, part_name, modelo, marca, '' AS qtd,
               qtd_ok, qtd_ng, qtd_ttl, prob, tempo, code, selected_id
        FROM bd_inputdados_inspecao
        ORDER BY id ASC
        '''
    ).fetchall()


def _aggregate_launches(
    conn,
    cost_type: str,
    selected_period: str = '',
) -> tuple[list[dict[str, Any]], set[str]]:
    activities = _activity_map(conn)
    groups: dict[tuple[str, ...], dict[str, Any]] = {}
    all_periods: set[str] = set()

    for launch in _launch_rows(conn, cost_type):
        activity_id = _clean_text(launch['selected_id'])
        activity = activities.get(activity_id.upper())
        if not activity:
            continue
        bqri = _clean_text(activity.get('bqri'))
        if not bqri:
            continue

        period_key, period_label = _date_period(launch['data'])
        if period_key:
            all_periods.add(period_key)
        if selected_period and period_key != selected_period:
            continue

        part_number = _clean_text(launch['part_number']) or _clean_text(activity.get('part_number'))
        part_name = _clean_text(launch['part_name']) or _clean_text(activity.get('part_name'))
        model = _clean_text(launch['modelo']) or _clean_text(activity.get('modelo')) or 'SEM MODELO'
        brand = _brand_name(launch['marca'] or activity.get('Marca'), bqri)
        issue = _clean_text(launch['prob']) or _clean_text(activity.get('problema'))
        code = _clean_text(launch['code']) or _clean_text(activity.get('code'))
        code_seconds = _time_seconds(launch['tempo'])
        qty_ng = _number(launch['qtd_ng']) if cost_type == 'inspection' else 0.0
        if cost_type == 'rework':
            quantity = _number(launch['qtd'])
        else:
            quantity = _number(launch['qtd_ttl'])
            if quantity <= 0:
                quantity = _number(launch['qtd_ok']) + qty_ng

        key = (
            brand,
            period_key or 'SEM_PERIODO',
            bqri.upper(),
            part_number.upper(),
            activity_id.upper(),
        )
        item = groups.setdefault(
            key,
            {
                'type': cost_type,
                'brand': brand,
                'id': activity_id,
                'part_number': part_number,
                'part_name': part_name,
                'model': model,
                'period_key': period_key,
                'period': period_label,
                'issue': issue,
                'bqri': bqri,
                'code': code,
                'ttl_reworked': 0.0,
                'ttl_inspected': 0.0,
                'ttl_ng_found': 0.0,
                'code_time': _format_duration(code_seconds),
                'code_time_seconds': code_seconds,
                'total_time_seconds': 0,
                'launch_count': 0,
            },
        )
        item['part_name'] = part_name or item['part_name']
        item['model'] = model or item['model']
        item['issue'] = issue or item['issue']
        item['code'] = code or item['code']
        item['code_time_seconds'] = code_seconds
        item['code_time'] = _format_duration(code_seconds)
        item['launch_count'] += 1
        item['total_time_seconds'] += int(round(quantity * code_seconds))
        if cost_type == 'rework':
            item['ttl_reworked'] += quantity
        else:
            item['ttl_inspected'] += quantity
            item['ttl_ng_found'] += qty_ng

    items = list(groups.values())
    for item in items:
        item['total_time'] = _format_duration(item['total_time_seconds'])
    items.sort(
        key=lambda item: (
            item.get('brand', ''),
            item.get('period_key', ''),
            item.get('bqri', ''),
            item.get('part_number', ''),
        ),
        reverse=True,
    )
    return items, all_periods


def _rates_for(brands: set[str]) -> dict[str, dict[str, float]]:
    _ensure_schema()
    output = {
        brand: {'rework': 0.0, 'inspection': 0.0}
        for brand in sorted(brands | set(DEFAULT_BRANDS))
    }
    conn = get_conn('financeiro')
    try:
        rows = conn.execute(
            f'SELECT brand, cost_type, standard_cost FROM {RATE_TABLE}'
        ).fetchall()
    finally:
        conn.close()
    for row in rows:
        brand = _brand_name(row['brand'])
        cost_type = _clean_text(row['cost_type']).lower()
        if cost_type not in COST_TYPES:
            continue
        output.setdefault(brand, {'rework': 0.0, 'inspection': 0.0})
        output[brand][cost_type] = round(_number(row['standard_cost']), 4)
    return output


def _dollar_quotes(selected_date: str = '') -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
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
            'rate': round(_number(row['usd_brl_rate']), 4),
            'updated_at': _clean_text(row['updated_at']),
            'updated_by': _clean_text(row['updated_by']),
        }
        for row in rows
    ]
    selected = next((quote for quote in quotes if quote['date'] == selected_date), None)
    if selected is None and not selected_date and quotes:
        selected = quotes[0]
    return quotes, selected


def _apply_costs(items: list[dict[str, Any]], rates: dict[str, dict[str, float]]) -> None:
    for item in items:
        cost_type = item['type']
        standard_cost = rates.get(item['brand'], {}).get(cost_type, 0.0)
        item['standard_cost'] = standard_cost
        item['total_cost'] = round(item['total_time_seconds'] / 3600 * standard_cost, 2)


def _brand_payload(
    rework_items: list[dict[str, Any]],
    inspection_items: list[dict[str, Any]],
    rates: dict[str, dict[str, float]],
    exchange_rate: float = 0.0,
    selected_period: str = '',
) -> dict[str, dict[str, Any]]:
    brands = set(rates) | {item['brand'] for item in rework_items + inspection_items}
    payload: dict[str, dict[str, Any]] = {}
    for brand in sorted(brands, key=lambda value: (DEFAULT_BRANDS.index(value) if value in DEFAULT_BRANDS else 99, value)):
        rework = [item for item in rework_items if item['brand'] == brand]
        inspection = [item for item in inspection_items if item['brand'] == brand]
        vehicle_groups: dict[tuple[str, str], dict[str, Any]] = {}
        for item in rework + inspection:
            vehicle_name = _vehicle_name(item['model'])
            debit_period_key = (item['period_key'] or 'SEM_PERIODO') if selected_period else 'GERAL'
            debit_period_label = item['period'] if selected_period else 'Geral'
            key = (_model_key(vehicle_name), debit_period_key)
            vehicle = vehicle_groups.setdefault(
                key,
                {
                    'vehicle': vehicle_name,
                    'period_key': debit_period_key,
                    'period': debit_period_label,
                    'bqris': set(),
                    'ttl_reworked': 0.0,
                    'ttl_inspected': 0.0,
                    'ttl_ng_found': 0.0,
                    'rework_cost': 0.0,
                    'inspection_cost': 0.0,
                },
            )
            vehicle['bqris'].add(item['bqri'].upper())
            if item['type'] == 'rework':
                vehicle['ttl_reworked'] += item['ttl_reworked']
                vehicle['rework_cost'] += item['total_cost']
            else:
                vehicle['ttl_inspected'] += item['ttl_inspected']
                vehicle['ttl_ng_found'] += item['ttl_ng_found']
                vehicle['inspection_cost'] += item['total_cost']

        debit_note = []
        for vehicle in vehicle_groups.values():
            vehicle['bqri_count'] = len(vehicle.pop('bqris'))
            vehicle['rework_cost'] = round(vehicle['rework_cost'], 2)
            vehicle['inspection_cost'] = round(vehicle['inspection_cost'], 2)
            vehicle['total_cost'] = round(vehicle['rework_cost'] + vehicle['inspection_cost'], 2)
            vehicle['exchange_rate'] = round(exchange_rate, 4)
            vehicle['total_cost_brl'] = round(vehicle['total_cost'] * exchange_rate, 2)
            debit_note.append(vehicle)
        debit_note.sort(key=lambda item: (item['period_key'], item['total_cost'], item['vehicle']), reverse=True)

        combined = sorted(
            rework + inspection,
            key=lambda item: (item['period_key'], item['bqri'], item['part_number']),
            reverse=True,
        )
        bqris = {item['bqri'].upper() for item in combined}
        payload[brand] = {
            'rates': rates.get(brand, {'rework': 0.0, 'inspection': 0.0}),
            'debit_note': debit_note,
            'rework': rework,
            'inspection': inspection,
            'database': combined,
            'summary': {
                'bqri_count': len(bqris),
                'ttl_reworked': round(sum(item['ttl_reworked'] for item in rework), 2),
                'ttl_inspected': round(sum(item['ttl_inspected'] for item in inspection), 2),
                'ttl_ng_found': round(sum(item['ttl_ng_found'] for item in inspection), 2),
                'rework_cost': round(sum(item['total_cost'] for item in rework), 2),
                'inspection_cost': round(sum(item['total_cost'] for item in inspection), 2),
                'total_cost': round(sum(item['total_cost'] for item in combined), 2),
                'total_cost_brl': round(sum(item['total_cost'] for item in combined) * exchange_rate, 2),
            },
        }
    return payload


@bp.get('/financeiro/custos-nao-qualidade/retrabalho-inspecao')
@login_required
def financeiro_custos_retrabalho_inspecao():
    _ensure_schema()
    return render_template(
        'financeiro/custos_retrabalho_inspecao.html',
        system_name='financeiro',
    )


@bp.get('/financeiro/custos-nao-qualidade/retrabalho-inspecao/data')
@login_required
def financeiro_custos_retrabalho_inspecao_data():
    selected_period = _clean_text(request.args.get('period'))
    selected_quote_date = _clean_text(request.args.get('quote_date'))
    if selected_period and not re.fullmatch(r'\d{4}-\d{2}', selected_period):
        return jsonify({'ok': False, 'error': 'Período inválido.'}), 400

    if selected_quote_date:
        try:
            datetime.strptime(selected_quote_date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'ok': False, 'error': 'Data da cotacao invalida.'}), 400

    conn = get_conn('sqe')
    try:
        rework_items, rework_periods = _aggregate_launches(conn, 'rework', selected_period)
        inspection_items, inspection_periods = _aggregate_launches(conn, 'inspection', selected_period)
    finally:
        conn.close()

    brands = {item['brand'] for item in rework_items + inspection_items}
    rates = _rates_for(brands)
    dollar_quotes, selected_quote = _dollar_quotes(selected_quote_date)
    exchange_rate = _number(selected_quote['rate']) if selected_quote else 0.0
    _apply_costs(rework_items, rates)
    _apply_costs(inspection_items, rates)
    grouped = _brand_payload(
        rework_items,
        inspection_items,
        rates,
        exchange_rate,
        selected_period,
    )
    periods = sorted(rework_periods | inspection_periods, reverse=True)

    return jsonify({
        'ok': True,
        'brands': list(grouped),
        'data': grouped,
        'rates': rates,
        'periods': [
            {'value': period, 'label': datetime.strptime(period, '%Y-%m').strftime('%m/%Y')}
            for period in periods
        ],
        'selected_period': selected_period,
        'currency': 'USD',
        'dollar_quotes': dollar_quotes,
        'selected_quote': selected_quote,
    })


@bp.put('/financeiro/custos-nao-qualidade/retrabalho-inspecao/dollar-rate')
@login_required
def financeiro_custos_retrabalho_inspecao_dollar_rate():
    payload = request.get_json(silent=True) or {}
    quote_date = _clean_text(payload.get('quote_date'))
    raw_rate = _clean_text(payload.get('usd_brl_rate')).replace(' ', '').replace(',', '.')
    try:
        datetime.strptime(quote_date, '%Y-%m-%d')
    except ValueError:
        return jsonify({'ok': False, 'error': 'Informe uma data valida para a cotacao.'}), 400
    try:
        usd_brl_rate = Decimal(raw_rate)
    except (InvalidOperation, ValueError):
        return jsonify({'ok': False, 'error': 'Informe uma cotacao valida.'}), 400
    if usd_brl_rate <= 0 or usd_brl_rate > Decimal('1000'):
        return jsonify({'ok': False, 'error': 'A cotacao deve ser maior que zero e menor que 1.000.'}), 400

    _ensure_schema()
    now = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
    updated_by = _clean_text(session.get('username') or session.get('user_id'))
    conn = get_conn('financeiro')
    try:
        conn.execute(
            f'''
            INSERT INTO {FX_TABLE} (quote_date, usd_brl_rate, updated_at, updated_by)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(quote_date) DO UPDATE SET
                usd_brl_rate=excluded.usd_brl_rate,
                updated_at=excluded.updated_at,
                updated_by=excluded.updated_by
            ''',
            (quote_date, float(usd_brl_rate), now, updated_by),
        )
        conn.commit()
    finally:
        conn.close()

    return jsonify({
        'ok': True,
        'quote': {'date': quote_date, 'rate': float(usd_brl_rate)},
        'message': 'Cotacao do dolar salva com sucesso.',
    })


@bp.put('/financeiro/custos-nao-qualidade/retrabalho-inspecao/standard-cost')
@login_required
def financeiro_custos_retrabalho_inspecao_standard_cost():
    payload = request.get_json(silent=True) or {}
    brand = _brand_name(payload.get('brand'))
    cost_type = _clean_text(payload.get('cost_type')).lower()
    raw_cost = _clean_text(payload.get('standard_cost')).replace(' ', '').replace(',', '.')
    if not brand or brand == 'SEM MARCA':
        return jsonify({'ok': False, 'error': 'Marca inválida.'}), 400
    if cost_type not in COST_TYPES:
        return jsonify({'ok': False, 'error': 'Tipo de custo inválido.'}), 400
    try:
        standard_cost = Decimal(raw_cost)
    except (InvalidOperation, ValueError):
        return jsonify({'ok': False, 'error': 'Informe um custo padrão válido.'}), 400
    if standard_cost < 0 or standard_cost > Decimal('1000000'):
        return jsonify({'ok': False, 'error': 'O custo deve estar entre 0 e 1.000.000.'}), 400

    _ensure_schema()
    now = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
    updated_by = _clean_text(session.get('username') or session.get('user_id'))
    conn = get_conn('financeiro')
    try:
        conn.execute(
            f'''
            INSERT INTO {RATE_TABLE} (brand, cost_type, standard_cost, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(brand, cost_type) DO UPDATE SET
                standard_cost=excluded.standard_cost,
                updated_at=excluded.updated_at,
                updated_by=excluded.updated_by
            ''',
            (brand, cost_type, float(standard_cost), now, updated_by),
        )
        conn.commit()
    finally:
        conn.close()

    return jsonify({
        'ok': True,
        'brand': brand,
        'cost_type': cost_type,
        'standard_cost': float(standard_cost),
        'currency': 'USD',
        'message': 'Custo padrão atualizado com sucesso.',
    })
