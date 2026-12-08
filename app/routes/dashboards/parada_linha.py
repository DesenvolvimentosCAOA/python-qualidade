from __future__ import annotations

import sqlite3

from app.common.sql import LinhaRotulada
from collections import Counter, defaultdict
from datetime import date
from typing import Any

from flask import render_template, request

from app.routes import bp, login_required
from app.web import responder
from app.routes.banco_dados.impacto_manufatura import (
    DB_PATH,
    PARADAS_TABLE,
    _format_duration_hhhmmss,
    _format_impacto_datetime,
    _parse_duration_seconds,
    _quote,
    ensure_impacto_tables,
    sync_impacto_paradas_improvements,
)
from app.routes.dashboards.impacto_manufatura import _parse_date
from app.services.dashboards.parada_linha import (
    STATUS_ORDER,
    UNEVALUATED_LABEL,
    _clean,
    _counter_payload,
    _pareto_payload,
    _sorted_statuses,
    _status,
    _status_by_line_payload,
    _status_group,
)
from app.services.dashboards import parada_linha as _servico


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 30000')
    conn.row_factory = LinhaRotulada
    return conn


def _date_expression() -> str:
    return _servico._date_expression(_quote=_quote)


def _filter_options(conn: sqlite3.Connection) -> dict[str, Any]:
    return _servico._filter_options(conn, PARADAS_TABLE=PARADAS_TABLE, _parse_date=_parse_date, _quote=_quote)


def _build_filters() -> tuple[str, list[Any]]:
    return _servico.build_filters(request.args)


def _seconds_payload(counter: dict[str, int], limit: int | None = None) -> list[dict[str, Any]]:
    return _servico._seconds_payload(counter, limit, _format_duration_hhhmmss=_format_duration_hhhmmss)


def _trend_payload(rows: list[dict[str, Any]], mode: str) -> list[dict[str, Any]]:
    return _servico._trend_payload(
        rows,
        mode,
        _format_duration_hhhmmss=_format_duration_hhhmmss,
        _parse_date=_parse_date,
        _parse_duration_seconds=_parse_duration_seconds)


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
                'responsavel': _clean(row.get('Responsável'), '-'),
                'lider': _clean(row.get('Líder'), '-'),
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
    return responder(*_servico.dados(
        request.args, connect=_connect, filter_options=_filter_options, build_payload=_build_payload))
