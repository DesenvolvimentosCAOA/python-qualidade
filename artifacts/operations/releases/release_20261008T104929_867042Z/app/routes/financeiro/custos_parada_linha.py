from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from flask import jsonify, render_template, request, session

from app.db_sqlite import get_conn, get_schema_lock
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp


INPUT_TABLE = 'financeiro_line_stop_monthly_inputs'
FX_TABLE = 'financeiro_cotacao_dolar'
BRANDS = ('CHERY', 'CHANGAN')
MONTHS_EN = (
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
)
MONTHS_PT = (
    'Janeiro', 'Fevereiro', 'MarÃ§o', 'Abril', 'Maio', 'Junho',
    'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro',
)


def _text(value: Any) -> str:
    return str(value or '').strip()


def _number(value: Any, *, field: str = 'Valor', integer: bool = False) -> float | int:
    if value is None or _text(value) == '':
        return 0 if integer else 0.0
    if isinstance(value, (int, float, Decimal)):
        parsed = Decimal(str(value))
    else:
        raw = _text(value).replace('R$', '').replace('US$', '').replace('%', '').replace(' ', '')
        if ',' in raw and '.' in raw:
            raw = raw.replace('.', '').replace(',', '.')
        else:
            raw = raw.replace(',', '.')
        try:
            parsed = Decimal(raw)
        except (InvalidOperation, ValueError):
            raise ValueError(f'{field} invÃ¡lido.') from None
    if parsed < 0 or parsed > Decimal('1000000000000'):
        raise ValueError(f'{field} fora do intervalo permitido.')
    if integer:
        return int(parsed.quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    return float(parsed.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def _duration_seconds(value: Any, *, field: str = 'Tempo') -> int:
    if value is None or _text(value) == '':
        return 0
    if isinstance(value, (int, float, Decimal)):
        numeric = float(value)
        if 0 <= numeric < 1:
            return max(0, int(round(numeric * 86400)))
        return max(0, int(round(numeric)))
    raw = _text(value)
    if 'day' in raw.lower():
        raw = raw.split()[-1]
    parts = raw.split(':')
    try:
        if len(parts) == 3:
            hours, minutes, seconds = (float(part or 0) for part in parts)
            return max(0, int(round(hours * 3600 + minutes * 60 + seconds)))
        if len(parts) == 2:
            hours, minutes = (float(part or 0) for part in parts)
            return max(0, int(round(hours * 3600 + minutes * 60)))
        numeric = float(raw.replace(',', '.'))
        if 0 <= numeric < 1:
            return max(0, int(round(numeric * 86400)))
        return max(0, int(round(numeric)))
    except (TypeError, ValueError):
        raise ValueError(f'{field} invÃ¡lido. Use HHH:MM:SS.') from None


def _format_duration(value: Any) -> str:
    total = max(0, int(round(float(value or 0))))
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f'{hours:03d}:{minutes:02d}:{seconds:02d}'


def _date_parts(value: Any) -> tuple[int, int] | None:
    if isinstance(value, datetime):
        return value.year, value.month
    if isinstance(value, date):
        return value.year, value.month
    raw = _text(value)
    for pattern in (
        '%Y-%m-%d', '%Y-%m-%d %H:%M:%S', '%d/%m/%Y', '%d/%m/%Y %H:%M',
        '%d-%m-%Y', '%Y/%m/%d',
    ):
        try:
            parsed = datetime.strptime(raw[:19], pattern)
            return parsed.year, parsed.month
        except ValueError:
            continue
    return None


def _brand(value: Any, bqri: Any = '') -> str:
    raw = _text(value).upper()
    bqr = _text(bqri).upper()
    if 'CHANGAN' in raw or bqr.startswith('CG-'):
        return 'CHANGAN'
    if 'CHERY' in raw or bqr.startswith('CH-'):
        return 'CHERY'
    return raw or 'CHERY'


def _model_family(value: Any) -> str:
    raw = _text(value).upper()
    compact = ''.join(char for char in raw if char.isalnum())
    for prefix in ('T18', 'T19', 'T1E', 'S202', 'C928', 'C655', 'M1D'):
        if compact.startswith(prefix):
            return prefix
    if compact.startswith('UNIT'):
        return 'S202'
    return _text(value) or 'Sem modelo'


def _ensure_schema() -> None:
    with get_schema_lock('financeiro'):
        conn = get_conn('financeiro')
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {INPUT_TABLE} (
                    brand TEXT NOT NULL,
                    year INTEGER NOT NULL,
                    month INTEGER NOT NULL,
                    ggf_cost REAL NOT NULL DEFAULT 0,
                    mo_cost REAL NOT NULL DEFAULT 0,
                    ttl_produced INTEGER NOT NULL DEFAULT 0,
                    ttl_work_seconds INTEGER NOT NULL DEFAULT 0,
                    produce_meta INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (brand, year, month)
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


def _improvement_context() -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    conn = get_conn('sqe')
    improvements: dict[str, dict[str, str]] = {}
    models: dict[str, str] = {}
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for table in ('bd_sqe_lm_melhoria', 'bd_sqe_lm_melhoria_arquivo'):
            if table not in tables:
                continue
            rows = conn.execute(
                f'''SELECT BQR, Marca, [Part Number], [Part Name]
                      FROM {table}
                     WHERE TRIM(COALESCE(BQR, '')) <> ''
                     ORDER BY rowid DESC'''
            ).fetchall()
            for row in rows:
                key = _text(row['BQR']).upper()
                improvements.setdefault(key, {
                    'brand': _brand(row['Marca'], row['BQR']),
                    'part_number': _text(row['Part Number']),
                    'part_name': _text(row['Part Name']),
                })
        for table in ('id_ckd', 'id_ckd_arquivo'):
            if table not in tables:
                continue
            rows = conn.execute(
                f'''SELECT bqr, modelo FROM {table}
                     WHERE TRIM(COALESCE(bqr, '')) <> ''
                     ORDER BY rowid DESC'''
            ).fetchall()
            for row in rows:
                key = _text(row['bqr']).upper()
                if key and _text(row['modelo']):
                    models.setdefault(key, _text(row['modelo']))
    finally:
        conn.close()
    return improvements, models


def _line_stop_data() -> tuple[dict[tuple[str, int, int], dict[str, Any]], set[int]]:
    improvements, model_by_bqri = _improvement_context()
    conn = get_conn('banco_dados')
    output: dict[tuple[str, int, int], dict[str, Any]] = {}
    years: set[int] = set()
    try:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='bd_impacto_paradas_linha'"
        ).fetchone()
        if not exists:
            return output, years
        rows = conn.execute(
            '''
            SELECT rowid AS source_id, Data, Tempo, Modelo, Part_Number, Part_Name,
                   BQR, Status_Melhoria
              FROM bd_impacto_paradas_linha
             WHERE TRIM(COALESCE(BQR, '')) <> ''
            '''
        ).fetchall()
    finally:
        conn.close()

    for row in rows:
        bqri = _text(row['BQR'])
        context = improvements.get(bqri.upper())
        if not context:
            continue
        period = _date_parts(row['Data'])
        if not period:
            continue
        year, month = period
        years.add(year)
        seconds = _duration_seconds(row['Tempo'])
        brand = context['brand']
        model = _model_family(_text(row['Modelo']) or model_by_bqri.get(bqri.upper(), ''))
        key = (brand, year, month)
        item = output.setdefault(key, {
            'seconds': 0,
            'records': 0,
            'bqris': set(),
            'models': defaultdict(int),
        })
        item['seconds'] += seconds
        item['records'] += 1
        item['bqris'].add(bqri.upper())
        item['models'][model] += seconds
    return output, years


def _monthly_inputs() -> tuple[dict[tuple[str, int, int], dict[str, Any]], set[int]]:
    _ensure_schema()
    conn = get_conn('financeiro')
    try:
        rows = conn.execute(f'SELECT * FROM {INPUT_TABLE}').fetchall()
    finally:
        conn.close()
    output = {}
    years = set()
    for row in rows:
        item = dict(row)
        key = (_text(item['brand']).upper(), int(item['year']), int(item['month']))
        output[key] = item
        years.add(int(item['year']))
    return output, years


def _quotes(selected_date: str = '') -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    _ensure_schema()
    conn = get_conn('financeiro')
    try:
        rows = conn.execute(
            f'SELECT quote_date, usd_brl_rate, updated_at, updated_by FROM {FX_TABLE} ORDER BY quote_date DESC'
        ).fetchall()
    finally:
        conn.close()
    quotes = [
        {
            'date': _text(row['quote_date']),
            'rate': round(float(row['usd_brl_rate'] or 0), 4),
            'updated_at': _text(row['updated_at']),
            'updated_by': _text(row['updated_by']),
        }
        for row in rows
    ]
    selected = next((item for item in quotes if item['date'] == selected_date), None)
    if selected is None and not selected_date and quotes:
        selected = quotes[0]
    return quotes, selected


def _sum_rows(rows: list[dict[str, Any]], label: str, months: list[int]) -> dict[str, Any]:
    selected = [row for row in rows if row['month'] in months]
    work_seconds = sum(row['ttl_work_seconds'] for row in selected)
    stop_seconds = sum(row['sqe_line_stop_seconds'] for row in selected)
    quality_brl = round(sum(row['ttl_quality_stop_cost'] for row in selected), 2)
    return {
        'label': label,
        'months': months,
        'ggf_cost': round(sum(row['ggf_cost'] for row in selected), 2),
        'mo_cost': round(sum(row['mo_cost'] for row in selected), 2),
        'ttl_produced': sum(row['ttl_produced'] for row in selected),
        'ttl_work_seconds': work_seconds,
        'ttl_work_hours': _format_duration(work_seconds),
        'produce_meta': sum(row['produce_meta'] for row in selected),
        'sqe_line_stop_seconds': stop_seconds,
        'sqe_line_stop': _format_duration(stop_seconds),
        'stop_pct': round(stop_seconds / work_seconds * 100, 4) if work_seconds > 0 else 0.0,
        'ggf_cost_sqe': round(sum(row['ggf_cost_sqe'] for row in selected), 2),
        'mo_cost_sqe': round(sum(row['mo_cost_sqe'] for row in selected), 2),
        'ttl_quality_stop_cost': quality_brl,
        'ttl_quality_stop_usd': round(sum(row['ttl_quality_stop_usd'] for row in selected), 2),
        'records': sum(row['records'] for row in selected),
    }


def _report(*, brand: str = 'CHERY', year: int | None = None, quote_date: str = '') -> dict[str, Any]:
    selected_brand = _text(brand).upper()
    if selected_brand not in BRANDS:
        selected_brand = BRANDS[0]
    stops, stop_years = _line_stop_data()
    inputs, input_years = _monthly_inputs()
    years = stop_years | input_years | {datetime.now().year}
    selected_year = int(year or max(years))
    years.add(selected_year)
    quotes, selected_quote = _quotes(quote_date)
    rate = float(selected_quote['rate']) if selected_quote else 0.0

    rows: list[dict[str, Any]] = []
    model_names: set[str] = set()
    for month in range(1, 13):
        source = inputs.get((selected_brand, selected_year, month), {})
        stop = stops.get((selected_brand, selected_year, month), {})
        ggf_cost = float(source.get('ggf_cost') or 0)
        mo_cost = float(source.get('mo_cost') or 0)
        ttl_work_seconds = int(source.get('ttl_work_seconds') or 0)
        line_stop_seconds = int(stop.get('seconds') or 0)
        stop_ratio = line_stop_seconds / ttl_work_seconds if ttl_work_seconds > 0 else 0.0
        ggf_cost_sqe = round(stop_ratio * ggf_cost, 2)
        mo_cost_sqe = round(stop_ratio * mo_cost, 2)
        quality_brl = round(ggf_cost_sqe + mo_cost_sqe, 2)
        models = dict(stop.get('models') or {})
        model_names.update(models)
        row = {
            'month': month,
            'month_name': MONTHS_PT[month - 1],
            'period': f'{MONTHS_EN[month - 1]} {selected_year}',
            'ggf_cost': round(ggf_cost, 2),
            'mo_cost': round(mo_cost, 2),
            'ttl_produced': int(source.get('ttl_produced') or 0),
            'ttl_work_seconds': ttl_work_seconds,
            'ttl_work_hours': _format_duration(ttl_work_seconds),
            'produce_meta': int(source.get('produce_meta') or 0),
            'sqe_line_stop_seconds': line_stop_seconds,
            'sqe_line_stop': _format_duration(line_stop_seconds),
            'stop_pct': round(stop_ratio * 100, 4),
            'ggf_cost_sqe': ggf_cost_sqe,
            'mo_cost_sqe': mo_cost_sqe,
            'ttl_quality_stop_cost': quality_brl,
            'ttl_quality_stop_usd': round(quality_brl / rate, 2) if rate > 0 else 0.0,
            'records': int(stop.get('records') or 0),
            'bqri_count': len(stop.get('bqris') or set()),
            'model_seconds': models,
        }
        rows.append(row)

    preferred_order = ('T18', 'T19', 'T1E', 'S202', 'C928', 'C655', 'M1D', 'Sem modelo')
    models = sorted(model_names, key=lambda value: (preferred_order.index(value) if value in preferred_order else 99, value))
    model_rows = []
    for row in rows:
        total_seconds = row['sqe_line_stop_seconds']
        breakdown = {}
        for model in models:
            seconds = int(row['model_seconds'].get(model, 0))
            ratio = seconds / total_seconds if total_seconds > 0 else 0.0
            cost_brl = round(row['ttl_quality_stop_cost'] * ratio, 2)
            breakdown[model] = {
                'seconds': seconds,
                'duration': _format_duration(seconds),
                'percentage': round(ratio * 100, 2),
                'cost_brl': cost_brl,
                'cost_usd': round(cost_brl / rate, 2) if rate > 0 else 0.0,
            }
        model_rows.append({
            'month': row['month'],
            'month_name': row['month_name'],
            'total_seconds': total_seconds,
            'total_duration': row['sqe_line_stop'],
            'models': breakdown,
        })

    total = _sum_rows(rows, 'TOTAL', list(range(1, 13)))
    quarters = [
        _sum_rows(rows, f'{quarter}Âº Trimestre', list(range(start, start + 3)))
        for quarter, start in enumerate((1, 4, 7, 10), start=1)
    ]
    semesters = [
        _sum_rows(rows, '1Âº Semestre', list(range(1, 7))),
        _sum_rows(rows, '2Âº Semestre', list(range(7, 13))),
    ]
    return {
        'brand': selected_brand,
        'year': selected_year,
        'years': sorted(years, reverse=True),
        'months': rows,
        'total': total,
        'models': models,
        'model_rows': model_rows,
        'quarters': quarters,
        'semesters': semesters,
        'quotes': quotes,
        'selected_quote': selected_quote,
        'summary': {
            'records': total['records'],
            'line_stop': total['sqe_line_stop'],
            'line_stop_seconds': total['sqe_line_stop_seconds'],
            'quality_cost_brl': total['ttl_quality_stop_cost'],
            'quality_cost_usd': total['ttl_quality_stop_usd'],
            'stop_pct': total['stop_pct'],
        },
    }


@bp.get('/financeiro/custos-nao-qualidade/parada-linha')
@login_required
def financeiro_custos_parada_linha():
    _ensure_schema()
    return render_template('financeiro/custos_parada_linha.html', system_name='financeiro')


@bp.get('/financeiro/custos-nao-qualidade/parada-linha/data')
@login_required
def financeiro_custos_parada_linha_data():
    raw_year = _text(request.args.get('year'))
    try:
        year = int(raw_year) if raw_year else None
    except ValueError:
        return jsonify({'ok': False, 'error': 'Ano invÃ¡lido.'}), 400
    if year is not None and not 2000 <= year <= 2200:
        return jsonify({'ok': False, 'error': 'Ano invÃ¡lido.'}), 400
    quote_date = _text(request.args.get('quote_date'))
    if quote_date:
        try:
            datetime.strptime(quote_date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'ok': False, 'error': 'Data da cotaÃ§Ã£o invÃ¡lida.'}), 400
    return jsonify({'ok': True, 'brands': list(BRANDS), **_report(
        brand=_text(request.args.get('brand')),
        year=year,
        quote_date=quote_date,
    )})


@bp.put('/financeiro/custos-nao-qualidade/parada-linha/monthly-input')
@login_required
def financeiro_custos_parada_linha_monthly_input():
    payload = request.get_json(silent=True) or {}
    brand = _text(payload.get('brand')).upper()
    try:
        year = int(payload.get('year'))
        month = int(payload.get('month'))
        values = {
            'ggf_cost': _number(payload.get('ggf_cost'), field='GGF Cost'),
            'mo_cost': _number(payload.get('mo_cost'), field='MO Cost'),
            'ttl_produced': _number(payload.get('ttl_produced'), field='TTL Produced', integer=True),
            'ttl_work_seconds': _duration_seconds(payload.get('ttl_work_hours'), field='TTL Work Hours'),
            'produce_meta': _number(payload.get('produce_meta'), field='Produce Meta', integer=True),
        }
    except (TypeError, ValueError) as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    if brand not in BRANDS or not 2000 <= year <= 2200 or not 1 <= month <= 12:
        return jsonify({'ok': False, 'error': 'Marca, ano ou mÃªs invÃ¡lido.'}), 400
    _ensure_schema()
    now = brasilia_timestamp()
    username = _text(session.get('username') or session.get('user_id'))
    conn = get_conn('financeiro')
    try:
        conn.execute(
            f'''
            INSERT INTO {INPUT_TABLE}
                (brand, year, month, ggf_cost, mo_cost, ttl_produced,
                 ttl_work_seconds, produce_meta, updated_at, updated_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(brand, year, month) DO UPDATE SET
                ggf_cost=excluded.ggf_cost,
                mo_cost=excluded.mo_cost,
                ttl_produced=excluded.ttl_produced,
                ttl_work_seconds=excluded.ttl_work_seconds,
                produce_meta=excluded.produce_meta,
                updated_at=excluded.updated_at,
                updated_by=excluded.updated_by
            ''',
            (brand, year, month, values['ggf_cost'], values['mo_cost'], values['ttl_produced'],
             values['ttl_work_seconds'], values['produce_meta'], now, username),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({'ok': True, 'message': f'Dados de {MONTHS_PT[month - 1]} atualizados.'})


@bp.put('/financeiro/custos-nao-qualidade/parada-linha/dollar-rate')
@login_required
def financeiro_custos_parada_linha_dollar_rate():
    payload = request.get_json(silent=True) or {}
    quote_date = _text(payload.get('quote_date'))
    try:
        datetime.strptime(quote_date, '%Y-%m-%d')
        rate = float(_number(payload.get('usd_brl_rate'), field='CotaÃ§Ã£o do dÃ³lar'))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    if rate <= 0 or rate > 1000:
        return jsonify({'ok': False, 'error': 'A cotaÃ§Ã£o deve ser maior que zero e menor que 1.000.'}), 400
    _ensure_schema()
    now = brasilia_timestamp()
    username = _text(session.get('username') or session.get('user_id'))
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
            (quote_date, rate, now, username),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({'ok': True, 'message': 'CotaÃ§Ã£o do dÃ³lar atualizada.'})
