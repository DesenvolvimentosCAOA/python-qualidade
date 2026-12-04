from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime
from typing import Any

from flask import jsonify, render_template, request

from app.routes import bp, login_required
from app.routes.banco_dados.impacto_manufatura import (
    DB_PATH,
    MASTER_TABLE,
    _normalize_impacto_date_value,
    ensure_impacto_tables,
    sync_impacto_master_improvements,
)


STATUS_ORDER = [
    'Concluido',
    'Validação BP',
    'Problema Processo',
    'Improcedente',
    'Monitoramento',
    'Enviado',
    'Não avaliado',
]
UNEVALUATED_LABEL = 'Não Avaliado'
# O status gravado continua "Sem Tratativa" (Falha Pontual e outros consumidores dependem dele);
# este dashboard apenas o exibe como "Monitoramento".
STORED_MONITORING_STATUS = 'Sem Tratativa'
MONITORING_LABEL = 'Monitoramento'


def _quote(value: str) -> str:
    return '"' + str(value or '').replace('"', '""') + '"'


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 30000')
    conn.row_factory = sqlite3.Row
    return conn


def _clean(value: Any, fallback: str = '') -> str:
    text = str(value or '').strip()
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


def _status(value: Any) -> str:
    value = _clean(value, 'Não avaliado')
    if value.casefold() == STORED_MONITORING_STATUS.casefold():
        return MONITORING_LABEL
    return value


def _sorted_statuses(values: set[str]) -> list[str]:
    order = {value.casefold(): index for index, value in enumerate(STATUS_ORDER)}
    return sorted(values, key=lambda value: (order.get(value.casefold(), 999), value.casefold()))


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


def _filter_options(conn: sqlite3.Connection) -> dict[str, Any]:
    options: dict[str, Any] = {}
    for key, column in (
        ('origens', 'Origem'),
        ('versoes', 'Versão'),
        ('barreiras', 'Barreira'),
        ('status_melhoria', 'Status Melhoria'),
        ('criticidades', 'Criticidade'),
    ):
        rows = conn.execute(
            f'''
            SELECT DISTINCT {_quote(column)} AS value
            FROM {_quote(MASTER_TABLE)}
            WHERE TRIM(COALESCE({_quote(column)}, '')) <> ''
            ORDER BY {_quote(column)} COLLATE NOCASE
            '''
        ).fetchall()
        options[key] = [_clean(row['value']) for row in rows]
        if key == 'status_melhoria':
            labels = []
            for value in options[key]:
                label = _status(value)
                if label not in labels:
                    labels.append(label)
            options[key] = [UNEVALUATED_LABEL, *labels]

    dates = [
        parsed
        for row in conn.execute(
            f'SELECT {_quote("Data")} AS value FROM {_quote(MASTER_TABLE)}'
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
            raise ValueError('Período de filtro inválido.') from exc
        clauses.append(f'({date_expr}) {operator} ?')
        params.append(parsed)

    for parameter, column in (
        ('origem', 'Origem'),
        ('versao', 'Versão'),
        ('barreira', 'Barreira'),
        ('status_melhoria', 'Status Melhoria'),
        ('criticidade', 'Criticidade'),
    ):
        value = _clean(request.args.get(parameter))
        if parameter == 'status_melhoria' and value.casefold() == UNEVALUATED_LABEL.casefold():
            clauses.append(f'TRIM(COALESCE({_quote(column)}, "")) = ""')
        elif parameter == 'status_melhoria' and value.casefold() == MONITORING_LABEL.casefold():
            clauses.append(f'TRIM(COALESCE({_quote(column)}, "")) IN (?, ?) COLLATE NOCASE')
            params.extend([STORED_MONITORING_STATUS, MONITORING_LABEL])
        elif value:
            clauses.append(f'COALESCE({_quote(column)}, "") = ? COLLATE NOCASE')
            params.append(value)

    query = _clean(request.args.get('q'))
    if query:
        search_columns = [
            'Origem', 'Modelo', 'Versão', 'Peça', 'Problema', 'Posição', 'Estação',
            'Part Number', 'Part Name', 'BQR', 'BP', 'Barcode',
        ]
        clauses.append(
            '(' + ' OR '.join(
                f'CAST({_quote(column)} AS TEXT) LIKE ? COLLATE NOCASE'
                for column in search_columns
            ) + ')'
        )
        params.extend([f'%{query}%'] * len(search_columns))

    return ('WHERE ' + ' AND '.join(clauses) if clauses else ''), params


def _counter_payload(counter: Counter[str], limit: int | None = None) -> list[dict[str, Any]]:
    values = counter.most_common(limit)
    return [{'label': label, 'total': int(total)} for label, total in values]


# Grupo das falhas sem tratativa ou não avaliadas: exibido como "Monitoramento" (antes "Não tratado").
PARETO_GROUP_ORDER = ['Tratado', 'Monitoramento', 'Improcedente']


def _pareto_status_group(status: Any) -> str:
    value = _status(status)
    token = value.casefold()
    if token == 'improcedente':
        return 'Improcedente'
    if token in {'monitoramento', 'sem tratativa', 'não avaliado', 'nao avaliado'}:
        return 'Monitoramento'
    return 'Tratado'


def _build_barrier_status_payload(rows: list[dict[str, Any]], statuses: list[str]) -> dict[str, Any]:
    barrier_status_map: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        barrier_status_map[_clean(row.get('Barreira'), 'Sem barreira')][_status(row.get('Status Melhoria'))] += 1

    top_barriers = sorted(
        barrier_status_map,
        key=lambda key: (-sum(barrier_status_map[key].values()), key.casefold()),
    )[:8]
    return {
        'labels': top_barriers,
        'datasets': [
            {
                'label': status,
                'values': [int(barrier_status_map[barrier][status]) for barrier in top_barriers],
            }
            for status in statuses
        ],
    }


def _is_line_stop(row: dict[str, Any]) -> bool:
    criticality = _clean(row.get('Criticidade')).casefold()
    context = ' '.join(
        _clean(row.get(column)).casefold()
        for column in ('Status', 'Problema', 'Barreira')
    )
    return criticality == 'n3' or 'parada de linha' in context or 'linha parada' in context


def _build_payload(rows: list[dict[str, Any]], options: dict[str, Any]) -> dict[str, Any]:
    total = len(rows)
    evaluated = sum(1 for row in rows if _clean(row.get('Status Melhoria')))
    treated = sum(
        1 for row in rows
        if _clean(row.get('Status Melhoria'))
        and _clean(row.get('Status Melhoria')).casefold() != 'sem tratativa'
    )
    completed = sum(
        1 for row in rows
        if _clean(row.get('Status Melhoria')).casefold() == 'concluido'
    )
    without_treatment = sum(
        1 for row in rows
        if _clean(row.get('Status Melhoria')).casefold() == 'sem tratativa'
    )
    classification_bqrs = {
        'improcedente', 'outro responsável', 'outro responsavel', 'falha pontual',
    }
    linked_bqr = sum(
        1 for row in rows
        if _clean(row.get('BQR'))
        and _clean(row.get('BQR')).casefold() not in classification_bqrs
    )

    status_counter = Counter(_status(row.get('Status Melhoria')) for row in rows)
    statuses = _sorted_statuses(set(status_counter))
    status_distribution = [
        {'label': status, 'total': int(status_counter[status])}
        for status in statuses
    ]

    barrier_status = _build_barrier_status_payload(rows, statuses)
    barrier_origins = ['Geral', 'Body', 'Paint', 'FA', 'FAI', 'PDI']
    barrier_status_by_origin = {
        origin: _build_barrier_status_payload(
            rows if origin == 'Geral' else [
                row for row in rows
                if _clean(row.get('Origem')).casefold() == origin.casefold()
            ],
            statuses,
        )
        for origin in barrier_origins
    }

    version_status_map: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        version_status_map[_clean(row.get('Versão'), 'Sem versão')][_status(row.get('Status Melhoria'))] += 1
    top_versions = sorted(
        version_status_map,
        key=lambda key: (-sum(version_status_map[key].values()), key.casefold()),
    )[:8]
    version_status = {
        'labels': top_versions,
        'datasets': [
            {
                'label': status,
                'values': [int(version_status_map[version][status]) for version in top_versions],
            }
            for status in statuses
        ],
    }

    problem_status_map: dict[str, dict[str, Counter[str]]] = defaultdict(
        lambda: {group: Counter() for group in PARETO_GROUP_ORDER}
    )
    for row in rows:
        problem = _clean(row.get('Problema'), 'Sem descrição')
        status = _status(row.get('Status Melhoria'))
        group = _pareto_status_group(status)
        problem_status_map[problem][group][status] += 1

    problem_values = sorted(
        (
            (
                problem,
                sum(sum(counter.values()) for counter in groups.values()),
            )
            for problem, groups in problem_status_map.items()
        ),
        key=lambda item: (-item[1], item[0].casefold()),
    )[:10]
    problem_total = sum(total for _, total in problem_values)
    running = 0
    problem_pareto = []
    for label, amount in problem_values:
        running += amount
        groups = {}
        for group in PARETO_GROUP_ORDER:
            group_counter = problem_status_map[label][group]
            groups[group] = {
                'total': int(sum(group_counter.values())),
                'statuses': [
                    {'label': status, 'total': int(total)}
                    for status, total in group_counter.most_common()
                ],
            }
        problem_pareto.append({
            'label': label,
            'total': int(amount),
            'groups': groups,
            'cumulative': round((running / problem_total) * 100, 2) if problem_total else 0,
        })

    daily_map: dict[str, dict[str, int]] = defaultdict(lambda: {'total': 0, 'evaluated': 0, 'treated': 0})
    for row in rows:
        parsed = _parse_date(row.get('Data'))
        if parsed is None:
            continue
        bucket = daily_map[parsed.isoformat()]
        bucket['total'] += 1
        status = _clean(row.get('Status Melhoria'))
        if status:
            bucket['evaluated'] += 1
        if status and status.casefold() != 'sem tratativa':
            bucket['treated'] += 1
    daily = [
        {'date': key, **daily_map[key]}
        for key in sorted(daily_map)
    ]

    daily_status_map: dict[str, Counter[str]] = defaultdict(Counter)
    monthly_map: dict[str, dict[str, Any]] = defaultdict(
        lambda: {'total': 0, 'barcodes': set(), 'line_stops': Counter()}
    )
    line_stop_total = 0
    for row in rows:
        parsed = _parse_date(row.get('Data'))
        if parsed is None:
            continue
        date_key = parsed.isoformat()
        month_key = parsed.strftime('%Y-%m')
        daily_status_map[date_key][_status(row.get('Status Melhoria'))] += 1
        monthly_map[month_key]['total'] += 1
        barcode = _clean(row.get('Barcode'))
        if barcode:
            monthly_map[month_key]['barcodes'].add(barcode)
        if _is_line_stop(row):
            origin = _clean(row.get('Origem'), 'Sem origem')
            monthly_map[month_key]['line_stops'][origin] += 1
            line_stop_total += 1

    recent_dates = sorted(daily_status_map)[-14:]
    daily_statuses = _sorted_statuses({
        status
        for date_key in recent_dates
        for status in daily_status_map[date_key]
    })
    daily_status = {
        'labels': recent_dates,
        'datasets': [
            {
                'label': status,
                'values': [int(daily_status_map[date_key][status]) for date_key in recent_dates],
            }
            for status in daily_statuses
        ],
    }

    month_keys = sorted(monthly_map)
    line_stop_origins = sorted({
        origin
        for month_key in month_keys
        for origin in monthly_map[month_key]['line_stops']
    })
    line_stops = {
        'total': line_stop_total,
        'labels': month_keys,
        'datasets': [
            {
                'label': origin,
                'values': [
                    int(monthly_map[month_key]['line_stops'][origin])
                    for month_key in month_keys
                ],
            }
            for origin in line_stop_origins
        ],
    }
    r100 = [
        {
            'month': month_key,
            'rate': round(
                (monthly_map[month_key]['total'] / len(monthly_map[month_key]['barcodes'])) * 100,
                2,
            ) if monthly_map[month_key]['barcodes'] else 0,
            'occurrences': int(monthly_map[month_key]['total']),
            'vehicles': len(monthly_map[month_key]['barcodes']),
        }
        for month_key in month_keys
    ]

    origin_counter = Counter(_clean(row.get('Origem'), 'Sem origem') for row in rows)
    criticality_counter = Counter(_clean(row.get('Criticidade'), 'Sem criticidade') for row in rows)

    def sort_key(row: dict[str, Any]) -> tuple[date, int]:
        return (_parse_date(row.get('Data')) or date.min, int(row.get('_row_id') or 0))

    details = []
    for row in sorted(rows, key=sort_key, reverse=True)[:100]:
        parsed = _parse_date(row.get('Data'))
        details.append({
            'row_id': int(row.get('_row_id') or 0),
            'date': parsed.strftime('%d/%m/%Y') if parsed else _clean(row.get('Data')),
            'origin': _clean(row.get('Origem'), '-'),
            'shift': _clean(row.get('Turno'), '-'),
            'version': _clean(row.get('Versão'), '-'),
            'barrier': _clean(row.get('Barreira'), '-'),
            'part': _clean(row.get('Peça'), '-'),
            'problem': _clean(row.get('Problema'), '-'),
            'criticality': _clean(row.get('Criticidade'), '-'),
            'status': _status(row.get('Status Melhoria')),
            'bqr': _clean(row.get('BQR'), '-'),
            'bp': _clean(row.get('BP'), '-'),
        })

    return {
        'ok': True,
        'summary': {
            'total': total,
            'evaluated': evaluated,
            'evaluated_rate': round((evaluated / total) * 100, 1) if total else 0,
            'treated': treated,
            'treated_rate': round((treated / total) * 100, 1) if total else 0,
            'completed': completed,
            'completion_rate': round((completed / evaluated) * 100, 1) if evaluated else 0,
            'without_treatment': without_treatment,
            'linked_bqr': linked_bqr,
        },
        'status_distribution': status_distribution,
        'barrier_status': barrier_status,
        'barrier_status_by_origin': barrier_status_by_origin,
        'barrier_status_slides': barrier_origins,
        'version_status': version_status,
        'problem_pareto': problem_pareto,
        'daily': daily,
        'origins': _counter_payload(origin_counter),
        'criticalities': _counter_payload(criticality_counter),
        'operational': {
            'line_stops': line_stops,
            'daily_status': daily_status,
            'r100': r100,
        },
        'details': details,
        'detail_total': total,
        'filters': options,
    }


@bp.get('/dashboards/kpis/impacto-manufatura')
@login_required
def dashboards_impacto_manufatura():
    ensure_impacto_tables()
    return render_template(
        'dashboards/kpis/impacto_manufatura.html',
        system_name='dashboards',
    )


@bp.get('/dashboards/kpis/impacto-manufatura/data')
@login_required
def dashboards_impacto_manufatura_data():
    ensure_impacto_tables()
    sync_impacto_master_improvements()
    try:
        where_sql, params = _build_filters()
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    conn = _connect()
    try:
        options = _filter_options(conn)
        selected_columns = [
            'Data', 'Turno', 'Origem', 'Modelo', 'Versão', 'Barreira', 'Peça', 'Problema',
            'Posição', 'Estação', 'Criticidade', 'Status', 'Part Number',
            'Part Name', 'BQR', 'Status Melhoria', 'BP', 'Barcode',
        ]
        rows = conn.execute(
            f'''
            SELECT rowid AS "_row_id",
                   {", ".join(_quote(column) for column in selected_columns)}
            FROM {_quote(MASTER_TABLE)}
            {where_sql}
            ORDER BY rowid DESC
            ''',
            params,
        ).fetchall()
        payload = _build_payload([dict(row) for row in rows], options)
    finally:
        conn.close()
    return jsonify(payload)
