"""Regras de negocio de dashboards > parada_linha (sem HTTP).

Usado pelas rotas em app/routes/dashboards/parada_linha.py; pode ser testado sem Flask."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime
from typing import Any
import sqlite3

from app.services.banco_dados.impacto_manufatura.base import PARADAS_COLUMNS, PARADAS_TABLE, _quote
from app.common.sql import coluna_select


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


def _clean(value: Any, fallback: str = '') -> str:
    text = str(value or '').replace('\u2800', ' ').strip()
    return text or fallback


def _status(value: Any) -> str:
    return _clean(value, UNEVALUATED_LABEL)


def _sorted_statuses(values: set[str]) -> list[str]:
    order = {value.casefold(): index for index, value in enumerate(STATUS_ORDER)}
    return sorted(values, key=lambda value: (order.get(value.casefold(), 999), value.casefold()))


def _counter_payload(counter: Counter[str], limit: int | None = None) -> list[dict[str, Any]]:
    return [{'label': label, 'total': int(total)} for label, total in counter.most_common(limit)]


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


def _date_expression(*, _quote) -> str:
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


def _filter_options(conn: sqlite3.Connection, *, PARADAS_TABLE, _parse_date, _quote) -> dict[str, Any]:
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


def _seconds_payload(counter: dict[str, int], limit: int | None = None, *, _format_duration_hhhmmss) -> list[dict[str, Any]]:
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


def _trend_payload(rows: list[dict[str, Any]], mode: str, *, _format_duration_hhhmmss, _parse_date, _parse_duration_seconds) -> list[dict[str, Any]]:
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


def build_filters(args) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    date_expr = _date_expression(_quote=_quote)

    for parameter, operator in (('date_start', '>='), ('date_end', '<=')):
        value = _clean(args.get(parameter))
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
        value = _clean(args.get(parameter))
        if parameter == 'status_melhoria' and value.casefold() == UNEVALUATED_LABEL.casefold():
            clauses.append(f'TRIM(COALESCE({_quote(column)}, "")) = ""')
        elif value:
            clauses.append(f'COALESCE({_quote(column)}, "") = ? COLLATE NOCASE')
            params.append(value)

    query = _clean(args.get('q'))
    if query:
        clauses.append(
            '(' + ' OR '.join(
                f'CAST({_quote(column)} AS TEXT) LIKE ? COLLATE NOCASE'
                for column in PARADAS_COLUMNS
            ) + ')'
        )
        params.extend([f'%{query}%'] * len(PARADAS_COLUMNS))

    return ('WHERE ' + ' AND '.join(clauses) if clauses else ''), params


def dados(args, *, connect, filter_options, build_payload):
    """Painel de Paradas de Linha. Devolve (corpo, status)."""
    try:
        where_sql, params = build_filters(args)
    except ValueError as exc:
        return {'success': False, 'message': str(exc)}, 400

    conn = connect()
    try:
        options = filter_options(conn)
        rows = [
            dict(row)
            for row in conn.execute(
                f'''
                SELECT rowid AS "_row_id", {", ".join(coluna_select(column) for column in PARADAS_COLUMNS)}
                FROM {_quote(PARADAS_TABLE)}
                {where_sql}
                ''',
                params,
            ).fetchall()
        ]
    finally:
        conn.close()

    payload = build_payload(rows, options)
    payload['success'] = True
    return payload, 200
