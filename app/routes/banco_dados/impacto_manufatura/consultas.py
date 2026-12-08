"""Banco de Dados > Impacto Manufatura: consultas.

Parte do pacote app.routes.banco_dados.impacto_manufatura (dividido do antigo impacto_manufatura.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
import sqlite3
from datetime import datetime
from typing import Any
from app.common.sql import coluna_select
from .base import IMPACTO_JOB_TABLE_PREFIXES, IMPACTO_NC_JOB_SOURCES, PARADAS_COLUMNS, PARADAS_TABLE, _format_impacto_datetime, _normalize_header, _quote
from .melhorias import _improvement_status_map
from app.services.banco_dados.impacto_manufatura.consultas import (
    _format_duration_hhhmmss,
    _parse_duration_seconds,
    _safe_job_image_url,
)
from app.services.banco_dados.impacto_manufatura import consultas as _servico

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


def sync_impacto_paradas_improvements() -> int:
    _pkg.ensure_impacto_tables()
    conn = _pkg._connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT rowid, {_quote("BQR")}, {_quote("Status_Melhoria")}, {_quote("BP")}
            FROM {_quote(PARADAS_TABLE)}
            '''
        )
        rows = cur.fetchall()
        status_map = _improvement_status_map([row['BQR'] for row in rows])
        updates = []
        for row in rows:
            if _normalize_header(row['BQR']) in {
                'improcedente', 'outroresponsavel', 'falhapontual', 'liberacaoqa',
            }:
                continue
            dynamic = status_map.get(str(row['BQR'] or '').strip().upper(), {})
            status = str(dynamic.get('status_melhoria') or '')
            bp = str(dynamic.get('bp') or '')
            if status == str(row['Status_Melhoria'] or '') and bp == str(row['BP'] or ''):
                continue
            updates.append((status, bp, int(row['rowid'])))
        if updates:
            cur.executemany(
                f'''
                UPDATE {_quote(PARADAS_TABLE)}
                SET {_quote("Status_Melhoria")}=?, {_quote("BP")}=?
                WHERE rowid=?
                ''',
                updates,
            )
            conn.commit()
        return len(updates)
    finally:
        conn.close()


def _query_paradas(args) -> dict:
    _pkg.ensure_impacto_tables()
    _pkg.sync_impacto_paradas_improvements()
    try:
        page = max(1, int(args.get('page', 1) or 1))
        per_page = max(10, min(100, int(args.get('per_page', 25) or 25)))
    except ValueError:
        page = 1
        per_page = 25

    query = str(args.get('q') or '').strip()
    clauses: list[str] = []
    params: list[Any] = []
    if query:
        clauses.append('(' + ' OR '.join(f'CAST({_quote(column)} AS TEXT) LIKE ?' for column in PARADAS_COLUMNS) + ')')
        params.extend([f'%{query}%'] * len(PARADAS_COLUMNS))

    for parameter, column in (
        ('tipo', 'Tipo'),
        ('turno', 'Turno'),
        ('status', 'Status'),
        ('status_melhoria', 'Status_Melhoria'),
        ('categoria', 'Categoria'),
        ('linha', 'Linha'),
    ):
        value = str(args.get(parameter) or '').strip()
        if not value:
            continue
        if parameter == 'status_melhoria' and _normalize_header(value) == 'naotratado':
            clauses.append(f'TRIM(COALESCE({_quote(column)}, ""))=""')
        else:
            clauses.append(f'COALESCE({_quote(column)}, "")=?')
            params.append(value)

    for parameter, operator in (('date_start', '>='), ('date_end', '<=')):
        value = str(args.get(parameter) or '').strip()
        if not value:
            continue
        try:
            parsed_date = datetime.strptime(value, '%Y-%m-%d').strftime('%Y-%m-%d')
        except ValueError:
            continue
        date_expression = (
            f'CASE '
            f'WHEN SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 5, 1) = "-" '
            f'THEN SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 1, 10) '
            f'WHEN SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 3, 1) = "/" '
            f'THEN SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 7, 4) || "-" || '
            f'SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 4, 2) || "-" || '
            f'SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 1, 2) '
            f'ELSE "" END'
        )
        clauses.append(f'({date_expression}) {operator} ?')
        params.append(parsed_date)

    where_sql = 'WHERE ' + ' AND '.join(clauses) if clauses else ''
    conn = _pkg._connect()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {_quote(PARADAS_TABLE)} {where_sql}', params)
        total = int(cur.fetchone()[0] or 0)
        cur.execute(
            f'''
            SELECT {_quote("Tempo")} AS tempo, {_quote("Status_Melhoria")} AS status_melhoria
            FROM {_quote(PARADAS_TABLE)}
            {where_sql}
            ''',
            params,
        )
        summary_rows = cur.fetchall()
        validated_total = sum(
            1
            for row in summary_rows
            if str(row['status_melhoria'] or '').strip()
        )
        total_seconds = sum(_parse_duration_seconds(row['tempo']) for row in summary_rows)
        treated_percent = round((validated_total / total) * 100, 1) if total else 0
        summary = {
            'quantity': total,
            'validated': validated_total,
            'treated_percent': treated_percent,
            'seconds': total_seconds,
            'hours': _format_duration_hhhmmss(total_seconds),
        }
        pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, pages)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT rowid AS "_row_id", {", ".join(coluna_select(column) for column in PARADAS_COLUMNS)}
            FROM {_quote(PARADAS_TABLE)}
            {where_sql}
            ORDER BY rowid DESC
            LIMIT ? OFFSET ?
            ''',
            params + [per_page, offset],
        )
        items = [dict(row) for row in cur.fetchall()]
        for item in items:
            item['Data'] = _format_impacto_datetime(item.get('Data'))

        filters = {}
        for key, column in (
            ('tipo', 'Tipo'),
            ('turno', 'Turno'),
            ('status', 'Status'),
            ('status_melhoria', 'Status_Melhoria'),
            ('categoria', 'Categoria'),
            ('linha', 'Linha'),
        ):
            cur.execute(
                f'SELECT DISTINCT {_quote(column)} FROM {_quote(PARADAS_TABLE)} '
                f'WHERE TRIM(COALESCE({_quote(column)}, "")) <> "" ORDER BY {_quote(column)} ASC'
            )
            values = [str(row[0]) for row in cur.fetchall()]
            if key == 'status_melhoria':
                values = ['Não tratado', *[
                    value for value in values
                    if _normalize_header(value) != 'naotratado'
                ]]
            filters[key] = values

        cur.execute(f'SELECT COUNT(1) FROM {_quote(PARADAS_TABLE)}')
        grand_total = int(cur.fetchone()[0] or 0)
    finally:
        conn.close()

    return {
        'items': items,
        'total': total,
        'grand_total': grand_total,
        'page': page,
        'pages': pages,
        'per_page': per_page,
        'columns': PARADAS_COLUMNS,
        'summary': summary,
        'filters': filters,
    }


def _job_catalog_cte(
    cur: sqlite3.Cursor,
    selected_versions: list[str],
    include_nc: bool = False,
) -> tuple[str, list[str]]:
    return _servico._job_catalog_cte(
        cur,
        selected_versions,
        include_nc,
        IMPACTO_JOB_TABLE_PREFIXES=IMPACTO_JOB_TABLE_PREFIXES,
        IMPACTO_NC_JOB_SOURCES=IMPACTO_NC_JOB_SOURCES,
        _quote=_quote)
