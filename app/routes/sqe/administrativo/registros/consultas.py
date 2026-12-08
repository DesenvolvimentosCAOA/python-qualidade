"""SQE > Administrativo > Registros: consultas.

Parte do pacote app.routes.sqe.administrativo.registros (dividido do antigo registros.py; URLs e nomes de endpoint inalterados).
"""
import sys
import sqlite3
import time
from app.common.dates import safe_iso_date as _safe_iso_date
from app.common.sql import table_exists as _table_exists
from app.common.text import search_terms as _search_terms
from app.routes.sqe.administrativo.relatorios import _get_part_name_eng_by_pn
from app.routes.sqe.reclamacoes.id import ensure_id_subpartes_tables
from datetime import datetime
from flask import request, send_file
from io import BytesIO
from openpyxl import Workbook
from .base import CANONICAL_TYPES, DATE_SQL_EXPR, LIST_COLUMNS, SORT_COLUMNS, SQLITE_BUSY_RETRIES, SQLITE_BUSY_RETRY_SLEEP_SECONDS, TABLE_LABELS, _is_locked_error
from .normalizacao import _canonical_tipo
from app.services.sqe.administrativo.registros import consultas as _servico
from app.services.sqe.administrativo.registros.consultas import (
    _base_rows_sql,
)
from app.common.excel import XLSX_MIMETYPE

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


def _build_where_clause(args) -> tuple[str, list]:
    return _servico._build_where_clause(args, DATE_SQL_EXPR=DATE_SQL_EXPR, _canonical_tipo=_canonical_tipo)


def _order_clause(args) -> str:
    return _servico._order_clause(args, SORT_COLUMNS=SORT_COLUMNS)


def _fetch_filter_options(cur: sqlite3.Cursor, base_sql: str) -> dict:
    return _servico._fetch_filter_options(cur, base_sql, CANONICAL_TYPES=CANONICAL_TYPES)


def _query_table_rows(table_name: str, args, include_pagination: bool = True) -> dict:
    # Guarantee Sub-Parte schema before querying unions that reference new columns.
    ensure_id_subpartes_tables()
    where, params = _build_where_clause(args)
    order_clause = _order_clause(args)
    try:
        page = max(1, int(args.get('page') or 1))
    except Exception:
        page = 1
    try:
        per_page = int(args.get('per_page') or 20)
    except Exception:
        per_page = 20
    per_page = min(200, max(5, per_page))
    offset = (page - 1) * per_page

    last_exc = None
    for attempt in range(SQLITE_BUSY_RETRIES):
        conn = _pkg._get_conn()
        try:
            cur = conn.cursor()
            base_sql = _base_rows_sql(table_name, cur)
            cur.execute(f'SELECT COUNT(*) AS c FROM ({base_sql}) src {where}', params)
            total = int(cur.fetchone()[0] or 0)
            select_sql = f"SELECT {', '.join(LIST_COLUMNS)} FROM ({base_sql}) src {where} {order_clause}"
            query_params = list(params)
            if include_pagination:
                select_sql += ' LIMIT ? OFFSET ?'
                query_params.extend([per_page, offset])
            cur.execute(select_sql, query_params)
            rows = [dict(row) for row in cur.fetchall()]
            for row in rows:
                row['part_name_eng'] = _get_part_name_eng_by_pn(row.get('part_number') or '') or ''
            filters = _fetch_filter_options(cur, base_sql)
            break
        except sqlite3.OperationalError as exc:
            last_exc = exc
            if (not _is_locked_error(exc)) or attempt == SQLITE_BUSY_RETRIES - 1:
                raise
            time.sleep(SQLITE_BUSY_RETRY_SLEEP_SECONDS * (attempt + 1))
        finally:
            conn.close()
    else:
        raise last_exc or sqlite3.OperationalError('database is locked')

    payload = {
        'ok': True,
        'items': rows,
        'total': total,
        'page': page,
        'per_page': per_page,
        'filters': filters,
        'summary': {
            'filtered': total,
            'returned': len(rows),
            'tab': TABLE_LABELS.get(table_name, table_name),
        },
    }
    if include_pagination:
        payload['pages'] = max(1, (total + per_page - 1) // per_page)
    return payload


def _export_table_rows(table_name: str):
    # Respeitar paginação para evitar timeout em tabelas grandes
    # Se page/per_page não forem passados, usa valores padrão razoáveis
    args = request.args.copy()
    if 'per_page' not in args:
        args = args.to_dict()
        args['per_page'] = '1000'  # Limite padrão de 1000 registros por export
    
    payload = _query_table_rows(table_name, args, include_pagination=True)
    cols = list(LIST_COLUMNS)

    wb = Workbook()
    ws = wb.active
    ws.title = table_name
    ws.append(cols)
    for item in payload['items']:
        ws.append([item.get(col) for col in cols])

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    stamp = datetime.now().strftime('%Y%m%d_%H%M')
    label = TABLE_LABELS.get(table_name, table_name)
    
    # Incluir info da página no nome do arquivo se houver paginação
    page = payload.get('page', 1)
    total_pages = payload.get('pages', 1)
    if total_pages > 1:
        filename = f'registros_{label}_{stamp}_pag{page}de{total_pages}.xlsx'
    else:
        filename = f'registros_{label}_{stamp}.xlsx'
    
    return send_file(
        output,
        as_attachment=True,
        download_name=filename,
        mimetype=XLSX_MIMETYPE,
    )
