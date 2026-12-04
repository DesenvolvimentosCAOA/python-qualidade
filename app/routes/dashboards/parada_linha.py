from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime
from typing import Any

from flask import jsonify, render_template, request

from app.routes import bp, login_required
from app.routes.banco_dados.impacto_manufatura import (
    DB_PATH,
    PARADAS_COLUMNS,
    PARADAS_TABLE,
    _format_duration_hhhmmss,
    _format_impacto_datetime,
    _normalize_impacto_date_value,
    _parse_duration_seconds,
    _quote,
    ensure_impacto_tables,
    sync_impacto_paradas_improvements,
)


UNEVALUATED_LABEL = 'Não Avaliado'
STATUS_ORDER = [
    'Concluido',
    'Validação BP',
    'Problema Processo',
    'Improcedente',
    'Sem Tratativa',
    'Enviado',
    UNEVALUATED_LABEL,
]


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 30000')
    conn.row_factory = sqlite3.Row
    return conn


def _clean(value: Any, fallback: str = '') -> str:
    text = str(value or '').replace('\u2800', ' ').strip()
    return text or fallback


def _parse_date(value: Any) -> date | None:
    raw = _normalize_impacto_date_value(value)
    if not raw:
        return None
    token = raw[:10]
    for pattern in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(token, pattern).date()
        except ValueError:
            continue
    return None


def _date_expression() -> str:
    column = _quote('Data')
    return (
        f'CASE '
        f'WHEN SUBSTR(TRIM(COALESCE({column}, "")), 5, 1) = "-" '
        f'THEN SUBSTR(TRIM(COALESCE({column}, "")), 1, 10) '
        f'WHEN SUBSTR(TRIM(COALESCE({column}, "")), 3, 1) = "/" '
        f'THEN SUBSTR(TRIM(COALESCE({column}, "")), 7, 4) || "-" || '
        f'SUBSTR(TRIM(COALESCE({column}, "")), 4, 2) || "-" || '
        f'SUBSTR(TRIM(COALESCE({column}, "")), 1, 2) '
        f'ELSE "" END'
    )


def _status(value: Any) -> str:
    return _clean(value, UNEVALUATED_LABEL)


def _sorted_statuses(values: set[str]) -> list[str]:
    order = {value.casefold(): index for index, value in enumerate(STATUS_ORDER)}
    return sorted(values, key=lambda value: (order.get(value.casefold(), 999), value.casefold()))


def _filter_options(conn: sqlite3.Connection) -> dict[str, Any]:
    options: dict[str, Any] = {}
    for key, column in (
        ('tipos', 'Tipo'),
        ('turnos', 'Turno'),
        ('linhas', 'Linha'),
        ('estacoes', 'Estacao'),
        ('status', 'Status'),
        ('categorias', 'Categoria'),
        ('modelos', 'Modelo'),
        ('status_melhoria', 'Status_Melhoria'),
        ('bps', 'BP'),
    ):
        rows = conn.execute(
            f'''
            SELECT DISTINCT {_quote(column)} AS value
            FROM {_quote(PARADAS_TABLE)}
            WHERE TRIM(COALESCE({_quote(column)}, '')) <> ''
            ORDER BY {_quote(column)} COLLATE NOCASE
            '''
        ).fetchall()
        values = [_clean(row['value']) for row in rows]
        if key == 'status_melhoria':
            values.insert(0, UNEVALUATED_LABEL)
        options[key] = values

    dates = [
        parsed
        for row in conn.execute(
            f'SELECT {_quote("Data")} AS value FROM {_quote(PARADAS_TABLE)}'
        ).fetchall()
        if (parsed := _parse_date(row['value'])) is not None
    ]
    options['min_date'] = min(dates).isoformat() if dates else ''
    options['max_date'] = max(dates).isoformat() if dates else ''
    return options


def _build_filters() -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    date_expr = _date_expression()

    for parameter, operator in (('date_start', '>='), ('date_end', '<=')):
        value = _clean(request.args.get(parameter))
        if not value:
            continue
        try:
            parsed = datetime.strptime(value, '%Y-%m-%d').date().isoformat()
        except ValueError as exc:
            raise ValueError('Periodo de filtro invalido.') from exc
        clauses.append(f'({date_expr}) {operator} ?')
        params.append(parsed)

    for parameter, column in (
        ('tipo', 'Tipo'),
        ('turno', 'Turno'),
        ('linha', 'Linha'),
        ('estacao', 'Estacao'),
        ('status', 'Status'),
        ('categoria', 'Categoria'),
        ('modelo', 'Modelo'),
        ('bp', 'BP'),
        ('status_melhoria', 'Status_Melhoria'),
    ):
        value = _clean(request.args.get(parameter))
        if parameter == 'status_melhoria' and value.casefold() == UNEVALUATED_LABEL.casefold():
            clauses.append(f'TRIM(COALESCE({_quote(column)}, "")) = ""')
        elif value:
            clauses.append(f'COALESCE({_quote(column)}, "") = ? COLLATE NOCASE')
            params.append(value)

    query = _clean(request.args.get('q'))
    if query:
        clauses.append(
            '(' + ' OR '.join(
                f'CAST({_quote(column)} AS TEXT) LIKE ? COLLATE NOCASE'
                for column in PARADAS_COLUMNS
            ) + ')'
        )
        params.extend([f'%{query}%'] * len(PARADAS_COLUMNS))

    return ('WHERE ' + ' AND '.join(clauses) if clauses else ''), params


def _counter_payload(counter: Counter[str], limit: int | None = None) -> list[dict[str, Any]]:
    return [{'label': label, 'total': int(total)} for label, total in counter.most_common(limit)]


def _seconds_payload(counter: dict[str, int], limit: int | None = None) -> list[dict[str, Any]]:
    items = sorted(counter.items(), key=lambda item: (-item[1], item[0].casefold()))
    if limit:
        items = items[:limit]
    return [
        {
            'label': label,
            'seconds': int(seconds),
            'hours_decimal': round(int(seconds) / 3600, 2),
            'hours': _format_duration_hhhmmss(int(seconds)),
        }
        for label, seconds in items
    ]


def _status_group(value: Any) -> str:
    status = _status(value)
    token = status.casefold()
    if token == 'improcedente':
        return 'Improcedente'
    if token in {'sem tratativa', 'nao avaliado', 'não avaliado'}:
        return 'Não tratado'
    return 'Tratado'


def _period_key(parsed: date, mode: str) -> str:
    if mode == 'yearly':
        return str(parsed.year)
    if mode == 'monthly':
        return parsed.strftime('%Y-%m')
    return parsed.isoformat()


def _period_label(value: str, mode: str) -> str:
    if mode == 'yearly':
        return value
    if mode == 'monthly':
        year, month = value.split('-')
        return f'{month}/{year}'
    year, month, day = value.split('-')
    return f'{day}/{month}/{year}'


def _trend_payload(rows: list[dict[str, Any]], mode: str) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, int]] = defaultdict(lambda: {'total': 0, 'avaliados': 0, 'tratados': 0, 'seconds': 0})
    for row in rows:
        parsed = _parse_date(row.get('Data'))
        if not parsed:
            continue
        key = _period_key(parsed, mode)
        status = _clean(row.get('Status_Melhoria'))
        buckets[key]['total'] += 1
        buckets[key]['seconds'] += _parse_duration_seconds(row.get('Tempo'))
        if status:
            buckets[key]['avaliados'] += 1
        if status and status.casefold() != 'sem tratativa':
            buckets[key]['tratados'] += 1

    return [
        {
            'key': key,
            'label': _period_label(key, mode),
            'total': values['total'],
            'avaliados': values['avaliados'],
            'tratados': values['tratados'],
            'seconds': values['seconds'],
            'hours_decimal': round(values['seconds'] / 3600, 2),
            'hours': _format_duration_hhhmmss(values['seconds']),
        }
        for key, values in sorted(buckets.items())
    ]


def _status_by_line_payload(rows: list[dict[str, Any]], statuses: list[str]) -> dict[str, Any]:
    line_status_map: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        line_status_map[_clean(row.get('Linha'), 'Sem linha')][_status(row.get('Status_Melhoria'))] += 1

    top_lines = sorted(
        line_status_map,
        key=lambda key: (-sum(line_status_map[key].values()), key.casefold()),
    )[:10]
    return {
        'labels': top_lines,
        'datasets': [
            {
                'label': status,
                'values': [int(line_status_map[line][status]) for line in top_lines],
            }
            for status in statuses
        ],
    }


def _pareto_payload(problem_counter: Counter[str], problem_group_map: dict[str, Counter[str]]) -> list[dict[str, Any]]:
    top = problem_counter.most_common(10)
    total = sum(problem_counter.values()) or 1
    cumulative = 0
    payload = []
    for label, count in top:
        cumulative += count
        groups = problem_group_map.get(label, Counter())
        payload.append(
            {
                'label': label,
                'total': int(count),
                'cumulative': round((cumulative / total) * 100, 1),
                'groups': {
                    'Tratado': int(groups.get('Tratado', 0)),
                    'Não tratado': int(groups.get('Não tratado', 0)),
                    'Improcedente': int(groups.get('Improcedente', 0)),
                },
            }
        )
    return payload


def _build_payload(rows: list[dict[str, Any]], options: dict[str, Any]) -> dict[str, Any]:
    total = len(rows)
    evaluated = sum(1 for row in rows if _clean(row.get('Status_Melhoria')))
    treated = sum(
        1
        for row in rows
        if _clean(row.get('Status_Melhoria'))
        and _clean(row.get('Status_Melhoria')).casefold() != 'sem tratativa'
    )
    total_seconds = sum(_parse_duration_seconds(row.get('Tempo')) for row in rows)
    average_seconds = round(total_seconds / total) if total else 0
    status_counter: Counter[str] = Counter(_status(row.get('Status_Melhoria')) for row in rows)
    statuses = _sorted_statuses(set(status_counter.keys()) | set(STATUS_ORDER))

    line_seconds: dict[str, int] = defaultdict(int)
    station_seconds: dict[str, int] = defaultdict(int)
    shift_seconds: dict[str, int] = defaultdict(int)
    part_seconds: dict[str, int] = defaultdict(int)
    problem_counter: Counter[str] = Counter()
    problem_group_map: dict[str, Counter[str]] = defaultdict(Counter)
    category_counter: Counter[str] = Counter()
    bqr_values: set[str] = set()

    for row in rows:
        seconds = _parse_duration_seconds(row.get('Tempo'))
        line_seconds[_clean(row.get('Linha'), 'Sem linha')] += seconds
        station_seconds[_clean(row.get('Estacao'), 'Sem estacao')] += seconds
        shift_seconds[_clean(row.get('Turno'), 'Sem turno')] += seconds
        part_number = _clean(row.get('Part_Number'), 'Sem Part Number')
        part_name = _clean(row.get('Part_Name'))
        part_label = f'{part_number} · {part_name}' if part_name else part_number
        part_seconds[part_label] += seconds
        problem = _clean(row.get('Descricao'), 'Sem descricao')
        problem_counter[problem] += 1
        problem_group_map[problem][_status_group(row.get('Status_Melhoria'))] += 1
        category_counter[_clean(row.get('Categoria'), 'Sem categoria')] += 1
        bqr = _clean(row.get('BQR'))
        if bqr and bqr.casefold() not in {'-', 'na', 'n/a'}:
            bqr_values.add(bqr)

    sorted_rows = sorted(
        rows,
        key=lambda row: (_parse_date(row.get('Data')) or date.min, int(row.get('_row_id') or 0)),
        reverse=True,
    )
    longest_row = max(rows, key=lambda row: _parse_duration_seconds(row.get('Tempo')), default={})
    longest_seconds = _parse_duration_seconds(longest_row.get('Tempo'))
    critical_line = max(line_seconds, key=line_seconds.get, default='-')
    top_problem, top_problem_total = problem_counter.most_common(1)[0] if problem_counter else ('-', 0)
    pending = sum(
        1
        for row in rows
        if _status(row.get('Status_Melhoria')).casefold() in {'sem tratativa', UNEVALUATED_LABEL.casefold()}
    )

    details = []
    for row in sorted_rows[:250]:
        details.append(
            {
                'row_id': row.get('_row_id'),
                'date': _format_impacto_datetime(row.get('Data')),
                'horario': _clean(row.get('Horário'), '-'),
                'turno': _clean(row.get('Turno'), '-'),
                'tipo': _clean(row.get('Tipo'), '-'),
                'linha': _clean(row.get('Linha'), '-'),
                'estacao': _clean(row.get('Estacao'), '-'),
                'tempo': _format_duration_hhhmmss(_parse_duration_seconds(row.get('Tempo'))),
                'responsavel': _clean(row.get('Responsavel') or row.get('Responsável'), '-'),
                'lider': _clean(row.get('Lider') or row.get('Líder'), '-'),
                'descricao': _clean(row.get('Descricao'), '-'),
                'status': _clean(row.get('Status'), '-'),
                'categoria': _clean(row.get('Categoria'), '-'),
                'modelo': _clean(row.get('Modelo'), '-'),
                'part_number': _clean(row.get('Part_Number'), '-'),
                'part_name': _clean(row.get('Part_Name'), '-'),
                'bqr': _clean(row.get('BQR'), '-'),
                'status_melhoria': _status(row.get('Status_Melhoria')),
                'bp': _clean(row.get('BP'), '-'),
            }
        )

    return {
        'summary': {
            'total': total,
            'evaluated': evaluated,
            'evaluated_rate': round((evaluated / total) * 100, 1) if total else 0,
            'treated': treated,
            'treated_rate': round((treated / total) * 100, 1) if total else 0,
            'seconds': total_seconds,
            'hours': _format_duration_hhhmmss(total_seconds),
            'average_seconds': average_seconds,
            'average_time': _format_duration_hhhmmss(average_seconds),
            'longest_seconds': longest_seconds,
            'longest_time': _format_duration_hhhmmss(longest_seconds),
            'longest_description': _clean(longest_row.get('Descricao'), '-'),
            'longest_line': _clean(longest_row.get('Linha'), '-'),
            'pending': pending,
            'pending_rate': round((pending / total) * 100, 1) if total else 0,
            'critical_line': critical_line,
            'critical_line_time': _format_duration_hhhmmss(line_seconds.get(critical_line, 0)),
            'top_problem': top_problem,
            'top_problem_total': int(top_problem_total),
            'lines': len([key for key in line_seconds if key != 'Sem linha']),
            'linked_bqr': len(bqr_values),
        },
        'options': options,
        'charts': {
            'statuses': _counter_payload(status_counter),
            'line_hours': _seconds_payload(line_seconds, 12),
            'station_hours': _seconds_payload(station_seconds, 12),
            'shift_hours': _seconds_payload(shift_seconds, 4),
            'part_hours': _seconds_payload(part_seconds, 10),
            'categories': _counter_payload(category_counter, 10),
            'trend': {
                'daily': _trend_payload(rows, 'daily'),
                'monthly': _trend_payload(rows, 'monthly'),
                'yearly': _trend_payload(rows, 'yearly'),
            },
            'status_by_line': _status_by_line_payload(rows, statuses),
            'pareto': _pareto_payload(problem_counter, problem_group_map),
        },
        'details': details,
    }


@bp.get('/dashboards/kpis/parada-linha')
@login_required
def dashboards_kpis_parada_linha():
    ensure_impacto_tables()
    return render_template('dashboards/kpis/parada_linha.html', system_name='dashboards')


@bp.get('/dashboards/kpis/parada-linha/data')
@login_required
def dashboards_kpis_parada_linha_data():
    ensure_impacto_tables()
    sync_impacto_paradas_improvements()
    try:
        where_sql, params = _build_filters()
    except ValueError as exc:
        return jsonify({'success': False, 'message': str(exc)}), 400

    conn = _connect()
    try:
        options = _filter_options(conn)
        rows = [
            dict(row)
            for row in conn.execute(
                f'''
                SELECT rowid AS "_row_id", {", ".join(_quote(column) for column in PARADAS_COLUMNS)}
                FROM {_quote(PARADAS_TABLE)}
                {where_sql}
                ''',
                params,
            ).fetchall()
        ]
    finally:
        conn.close()

    payload = _build_payload(rows, options)
    payload['success'] = True
    return jsonify(payload)
