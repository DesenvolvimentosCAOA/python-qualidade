"""Regras de negocio de fqe > importados (sem HTTP).

Usado pelas rotas em app/routes/fqe/importados.py; pode ser testado sem Flask."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from openpyxl import load_workbook
from typing import Any

from app.db_sqlite import FQE_CBU_REQUEST_COLUMNS, FQE_JOB_COLUMNS
from app.common.text import cell_text as _text
from app.db_sqlite import FQE_JOB_TABLES
from app.common.sql import quote_identifier as _quote


JOB_COLUMNS = tuple(FQE_JOB_COLUMNS)

PART_TEXT_LIMITS = {
    'part_number': 60, 'part_name': 200, 'part_name_eng': 200, 'carro': 80, 'versao': 80, 'marca': 60,
}

QTD_CARRO_MAX = 999

REQUEST_COLUMNS = tuple(FQE_CBU_REQUEST_COLUMNS)

REQUEST_VERSIONS = {
    't18_fl4phev': {
        'label': 'T18 Fl4PHEV',
        'model_cbu': 'Tiggo 8 PHEV',
        'table': 'job_fqe_t18_fl4phev',
        'image': 'img/cars/tiggo8phev.png',
    },
    't1e_24lphev': {
        'label': 'T1E 24LPHEV',
        'model_cbu': 'Tiggo 7 PHEV',
        'table': 'job_fqe_t1e_24lphev',
        'image': 'img/cars/tiggo7phev.png',
    },
    'm1d': {
        'label': 'M1D',
        'model_cbu': 'M1D',
        'table': 'job_fqe_m1d_cbu',
        'image': 'img/cars/m1d.png',
    },
}


def _excel_text(value: Any) -> Any:
    """Evita que texto vindo do banco seja interpretado como fórmula no Excel."""
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@')):
        return f"'{value}"
    return value


def _validated_part(payload: dict) -> dict[str, Any]:
    """Peça cadastrada manualmente em um JOB: mesmos campos da importação XLSX."""
    part = _normalize_row(payload)
    part['part_number'] = part['part_number'].upper()
    if not part['part_number']:
        raise ValueError('Informe o Part Number.')
    if not part['part_name']:
        raise ValueError('Informe o Part Name.')
    for column, limit in PART_TEXT_LIMITS.items():
        if len(part[column]) > limit:
            raise ValueError(f'O campo {column} deve ter no máximo {limit} caracteres.')
    raw_qtd = _text(payload.get('qtd_carro'))
    if not raw_qtd.isdigit():
        raise ValueError('A quantidade por carro deve ser um número inteiro.')
    part['qtd_carro'] = int(raw_qtd)
    if not 1 <= part['qtd_carro'] <= QTD_CARRO_MAX:
        raise ValueError(f'A quantidade por carro deve ficar entre 1 e {QTD_CARRO_MAX}.')
    return part


def _require_request_version(version_key: str) -> dict[str, str]:
    normalized = str(version_key or '').strip().lower()
    version = REQUEST_VERSIONS.get(normalized)
    if not version:
        raise ValueError('Versao invalida para solicitacao.')
    return version


def _normalize_header(value: Any) -> str:
    text = unicodedata.normalize('NFKD', str(value or '').strip())
    text = ''.join(char for char in text if not unicodedata.combining(char)).lower()
    return re.sub(r'[^a-z0-9]+', '', text)


def _qtd(value: Any) -> int:
    if value in (None, ''):
        return 0
    try:
        return int(float(str(value).strip().replace(',', '.')))
    except (TypeError, ValueError):
        return 0


def _row_identity(row: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        _text(row.get('part_number')).upper(),
        _text(row.get('carro')).upper(),
        _text(row.get('versao')).upper(),
        _text(row.get('marca')).upper(),
    )


def _normalize_row(source: dict[str, Any]) -> dict[str, Any]:
    return {
        'part_number': _text(source.get('part_number')),
        'part_name': _text(source.get('part_name')),
        'part_name_eng': _text(source.get('part_name_eng')),
        'qtd_carro': _qtd(source.get('qtd_carro')),
        'carro': _text(source.get('carro')),
        'versao': _text(source.get('versao')),
        'marca': _text(source.get('marca')),
    }


def _read_import_rows(file_storage) -> tuple[list[dict[str, Any]], int]:
    filename = str(getattr(file_storage, 'filename', '') or '').lower()
    if not filename.endswith(('.xlsx', '.xlsm')):
        raise ValueError('Envie um arquivo XLSX ou XLSM.')
    workbook = load_workbook(file_storage, read_only=True, data_only=True)
    worksheet = workbook.active
    rows = worksheet.iter_rows(values_only=True)
    header = next(rows, None)
    if not header:
        raise ValueError('A planilha esta vazia.')

    aliases = {_normalize_header(column): column for column in JOB_COLUMNS}
    positions: dict[int, str] = {}
    for index, raw_header in enumerate(header):
        column = aliases.get(_normalize_header(raw_header))
        if column:
            positions[index] = column
    if 'part_number' not in positions.values():
        raise ValueError('A coluna part_number e obrigatoria.')

    imported_rows = []
    skipped = 0
    for raw_row in rows:
        payload = {
            column: raw_row[index] if index < len(raw_row) else None
            for index, column in positions.items()
        }
        row = _normalize_row(payload)
        if not row['part_number']:
            skipped += 1
            continue
        imported_rows.append(row)
    return imported_rows, skipped


def _insert_rows(cur, table_name: str, rows: list[dict[str, Any]]) -> None:
    columns_sql = ', '.join(_quote(column) for column in JOB_COLUMNS)
    placeholders = ', '.join('?' for _ in JOB_COLUMNS)
    cur.executemany(
        f'INSERT INTO {_quote(table_name)} ({columns_sql}) VALUES ({placeholders})',
        [[row[column] for column in JOB_COLUMNS] for row in rows],
    )


def _filter_options(cur, table_name: str) -> dict[str, list[str]]:
    options = {}
    for column in ('marca', 'carro', 'versao'):
        cur.execute(
            f'SELECT DISTINCT {_quote(column)} FROM {_quote(table_name)} '
            f'WHERE TRIM(COALESCE({_quote(column)}, "")) <> "" '
            f'ORDER BY {_quote(column)} COLLATE NOCASE'
        )
        options[column] = [str(row[0]) for row in cur.fetchall()]
    return options


def _format_fqe_date(value: Any) -> str:
    text = _text(value)
    if not text:
        return ''
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%d/%m/%Y %H:%M:%S', '%d/%m/%Y'):
        try:
            parsed = datetime.strptime(text[:19] if '%H' in fmt else text[:10], fmt)
            return parsed.strftime('%d/%m/%Y')
        except ValueError:
            continue
    return text


def _request_date_expression(column: str) -> str:
    quoted = _quote(column)
    return (
        f'CASE '
        f'WHEN SUBSTR(TRIM(COALESCE({quoted}, "")), 5, 1) = "-" '
        f'THEN SUBSTR(TRIM(COALESCE({quoted}, "")), 1, 10) '
        f'WHEN SUBSTR(TRIM(COALESCE({quoted}, "")), 3, 1) = "/" '
        f'THEN SUBSTR(TRIM(COALESCE({quoted}, "")), 7, 4) || "-" || '
        f'SUBSTR(TRIM(COALESCE({quoted}, "")), 4, 2) || "-" || '
        f'SUBSTR(TRIM(COALESCE({quoted}, "")), 1, 2) '
        f'ELSE "" END'
    )


def _request_query_parts(args) -> tuple[str, list[Any]]:
    query = _text(args.get('q'))
    clauses = []
    params: list[Any] = []
    if query:
        like = f'%{query}%'
        clauses.append('(' + ' OR '.join(
            f'CAST({_quote(column)} AS TEXT) LIKE ?' for column in REQUEST_COLUMNS
        ) + ')')
        params.extend([like] * len(REQUEST_COLUMNS))

    for column in ('versao', 'status_pedido'):
        value = _text(args.get(column))
        if value:
            clauses.append(f'COALESCE({_quote(column)}, "") = ? COLLATE NOCASE')
            params.append(value)

    date_expr = _request_date_expression('data_solicitacao')
    for key, operator in (('date_start', '>='), ('date_end', '<=')):
        value = _text(args.get(key))
        if not value:
            continue
        try:
            parsed_date = datetime.strptime(value, '%Y-%m-%d').strftime('%Y-%m-%d')
        except ValueError:
            continue
        clauses.append(f'({date_expr}) {operator} ?')
        params.append(parsed_date)

    return ('WHERE ' + ' AND '.join(clauses) if clauses else ''), params


def _request_filter_options(cur) -> dict[str, list[str]]:
    filters = {}
    for column in ('versao', 'status_pedido'):
        cur.execute(
            f'SELECT DISTINCT {_quote(column)} FROM solicitacao_pecas_cbu '
            f'WHERE TRIM(COALESCE({_quote(column)}, "")) <> "" '
            f'ORDER BY {_quote(column)} COLLATE NOCASE'
        )
        filters[column] = [str(row[0]) for row in cur.fetchall()]
    return filters


def _request_summary(cur, where_sql: str, params: list[Any]):
    cur.execute(
        f'''
        SELECT
            COUNT(*) AS total,
            COALESCE(SUM(COALESCE(quantidade, 0)), 0) AS quantidade,
            COUNT(DISTINCT NULLIF(UPPER(TRIM(COALESCE(vin_cbu, ''))), '')) AS vins,
            SUM(CASE WHEN TRIM(COALESCE(status_pedido, '')) <> '' THEN 1 ELSE 0 END) AS com_status,
            SUM(CASE WHEN TRIM(COALESCE(pedido_no, '')) <> '' THEN 1 ELSE 0 END) AS com_pedido,
            SUM(CASE WHEN TRIM(COALESCE(nota_fiscal, '')) <> '' THEN 1 ELSE 0 END) AS com_nf,
            SUM(CASE WHEN TRIM(COALESCE(data_chegada_pedido, '')) <> '' THEN 1 ELSE 0 END) AS recebidos
        FROM solicitacao_pecas_cbu
        {where_sql}
        ''',
        params,
    )
    return cur.fetchone()


def _prepare_request_item(row: Any) -> dict[str, Any]:
    item = dict(row)
    item['data_solicitacao'] = _format_fqe_date(item.get('data_solicitacao'))
    item['data_chegada_pedido'] = _format_fqe_date(item.get('data_chegada_pedido'))
    item['observacao'] = item.get(REQUEST_COLUMNS[-1], '')
    return item


def _request_vehicle_image(version: Any, model: Any) -> str:
    normalized = re.sub(r'[^A-Z0-9]+', '', f'{_text(version)} {_text(model)}'.upper())
    for version_data in REQUEST_VERSIONS.values():
        candidates = (
            re.sub(r'[^A-Z0-9]+', '', version_data['label'].upper()),
            re.sub(r'[^A-Z0-9]+', '', version_data['model_cbu'].upper()),
        )
        if any(candidate and candidate in normalized for candidate in candidates):
            return f"/static/{version_data['image']}"
    return '/static/img/cars/m1d.png'

MASTER_TABLE = 'job_fqe_master'


def _require_table(table_name: str, *, source_only: bool = False, SOURCE_TABLES) -> str:
    normalized = str(table_name or '').strip()
    allowed = SOURCE_TABLES if source_only else FQE_JOB_TABLES
    if normalized not in allowed:
        raise ValueError('Tabela JOB FQE invalida.')
    return normalized


def _rebuild_master_on_cursor(cur, *, SOURCE_TABLES) -> int:
    aggregated: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    columns_sql = ', '.join(_quote(column) for column in JOB_COLUMNS)
    for table_name in SOURCE_TABLES:
        cur.execute(f'SELECT {columns_sql} FROM {_quote(table_name)} ORDER BY rowid')
        for raw_row in cur.fetchall() or []:
            row = _normalize_row(dict(raw_row))
            if not row['part_number']:
                continue
            key = _row_identity(row)
            current = aggregated.get(key)
            if current is None:
                aggregated[key] = row
                continue
            if not current['part_name'] and row['part_name']:
                current['part_name'] = row['part_name']
            if not current['part_name_eng'] and row['part_name_eng']:
                current['part_name_eng'] = row['part_name_eng']
            current['qtd_carro'] = max(current['qtd_carro'], row['qtd_carro'])

    cur.execute(f'DELETE FROM {_quote(MASTER_TABLE)}')
    rows = list(aggregated.values())
    if rows:
        _insert_rows(cur, MASTER_TABLE, rows)
    return len(rows)


def rebuild_fqe_master(*, _rebuild_master_on_cursor, get_conn, init_fqe) -> int:
    init_fqe()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        total = _rebuild_master_on_cursor(cur)
        conn.commit()
        return total
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _table_counts(*, get_conn, init_fqe) -> dict[str, int]:
    init_fqe()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        return {
            table_name: int(cur.execute(
                f'SELECT COUNT(*) FROM {_quote(table_name)}'
            ).fetchone()[0] or 0)
            for table_name in FQE_JOB_TABLES
        }
    finally:
        conn.close()


def _query_rows(table_name: str, args, *, include_filters: bool = False, _require_table, get_conn, init_fqe) -> dict:
    init_fqe()
    table_name = _require_table(table_name)
    page = max(int(args.get('page') or 1), 1)
    per_page = max(10, min(int(args.get('per_page') or 24), 100))
    query = _text(args.get('q'))
    clauses = []
    params: list[Any] = []
    if query:
        like = f'%{query}%'
        clauses.append('(' + ' OR '.join(
            f'CAST({_quote(column)} AS TEXT) LIKE ?' for column in JOB_COLUMNS
        ) + ')')
        params.extend([like] * len(JOB_COLUMNS))
    for column in ('marca', 'carro', 'versao'):
        value = _text(args.get(column))
        if value:
            clauses.append(f'COALESCE({_quote(column)}, "") = ? COLLATE NOCASE')
            params.append(value)
    where_sql = 'WHERE ' + ' AND '.join(clauses) if clauses else ''

    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) FROM {_quote(table_name)} {where_sql}', params)
        total = int(cur.fetchone()[0] or 0)
        cur.execute(
            f'''
            SELECT
                COALESCE(SUM(COALESCE(qtd_carro, 0)), 0),
                COUNT(DISTINCT NULLIF(TRIM(COALESCE(marca, '')), '')),
                COUNT(DISTINCT NULLIF(TRIM(COALESCE(carro, '')), ''))
            FROM {_quote(table_name)} {where_sql}
            ''',
            params,
        )
        summary_row = cur.fetchone()
        pages = max((total + per_page - 1) // per_page, 1)
        page = min(page, pages)
        offset = (page - 1) * per_page
        columns_sql = ', '.join(_quote(column) for column in JOB_COLUMNS)
        cur.execute(
            f'SELECT rowid AS _row_id, {columns_sql} '
            f'FROM {_quote(table_name)} {where_sql} '
            f'ORDER BY part_name COLLATE NOCASE, part_number COLLATE NOCASE '
            f'LIMIT ? OFFSET ?',
            params + [per_page, offset],
        )
        items = [dict(row) for row in cur.fetchall()]
        filters = _filter_options(cur, table_name) if include_filters else {}
        return {
            'items': items,
            'total': total,
            'page': page,
            'pages': pages,
            'per_page': per_page,
            'filters': filters,
            'summary': {
                'qtd_carro': int(summary_row[0] or 0),
                'marcas': int(summary_row[1] or 0),
                'carros': int(summary_row[2] or 0),
            },
        }
    finally:
        conn.close()


def _get_job_part(version_key: str, part_number: str, *, get_conn) -> dict[str, Any] | None:
    version = _require_request_version(version_key)
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        columns_sql = ', '.join(_quote(column) for column in JOB_COLUMNS)
        cur.execute(
            f'''
            SELECT {columns_sql}
              FROM {_quote(version['table'])}
             WHERE UPPER(TRIM(COALESCE(part_number, ''))) = UPPER(TRIM(?))
             ORDER BY rowid DESC
             LIMIT 1
            ''',
            (_text(part_number),),
        )
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _insert_request(row: dict[str, Any], *, get_conn, init_fqe) -> int:
    init_fqe()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        columns_sql = ', '.join(_quote(column) for column in REQUEST_COLUMNS)
        placeholders = ', '.join('?' for _ in REQUEST_COLUMNS)
        cur.execute(
            f'INSERT INTO solicitacao_pecas_cbu ({columns_sql}) VALUES ({placeholders})',
            [row.get(column, '') for column in REQUEST_COLUMNS],
        )
        request_id = int(cur.lastrowid or 0)
        conn.commit()
        return request_id
    finally:
        conn.close()


def _query_requests(args, *, get_conn, init_fqe) -> dict:
    init_fqe()
    page = max(int(args.get('page') or 1), 1)
    per_page = max(10, min(int(args.get('per_page') or 25), 100))
    where_sql, params = _request_query_parts(args)
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        summary_row = _request_summary(cur, where_sql, params)
        total = int(summary_row['total'] or 0) if summary_row else 0
        pages = max((total + per_page - 1) // per_page, 1)
        page = min(page, pages)
        offset = (page - 1) * per_page
        columns_sql = ', '.join(_quote(column) for column in REQUEST_COLUMNS)
        cur.execute(
            f'''
            SELECT rowid AS _row_id, {columns_sql}
            FROM solicitacao_pecas_cbu
            {where_sql}
            ORDER BY rowid DESC
            LIMIT ? OFFSET ?
            ''',
            params + [per_page, offset],
        )
        items = [_prepare_request_item(row) for row in cur.fetchall()]
        return {
            'items': items,
            'columns': list(REQUEST_COLUMNS),
            'total': total,
            'page': page,
            'pages': pages,
            'per_page': per_page,
            'summary': {
                'quantidade': int(summary_row['quantidade'] or 0) if summary_row else 0,
                'vins': int(summary_row['vins'] or 0) if summary_row else 0,
                'com_status': int(summary_row['com_status'] or 0) if summary_row else 0,
                'com_pedido': int(summary_row['com_pedido'] or 0) if summary_row else 0,
                'com_nf': int(summary_row['com_nf'] or 0) if summary_row else 0,
                'recebidos': int(summary_row['recebidos'] or 0) if summary_row else 0,
            },
            'filters': _request_filter_options(cur),
        }
    finally:
        conn.close()


def _query_requests_by_vin(args, *, get_conn, init_fqe) -> dict:
    init_fqe()
    page = max(int(args.get('page') or 1), 1)
    per_page = max(6, min(int(args.get('per_page') or 12), 48))
    where_sql, params = _request_query_parts(args)
    vin_key = "COALESCE(NULLIF(UPPER(TRIM(vin_cbu)), ''), '__ROW__' || rowid)"
    columns_sql = ', '.join(_quote(column) for column in REQUEST_COLUMNS)
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        summary_row = _request_summary(cur, where_sql, params)
        cur.execute(
            f'SELECT COUNT(*) FROM (SELECT 1 FROM solicitacao_pecas_cbu {where_sql} GROUP BY {vin_key})',
            params,
        )
        total = int(cur.fetchone()[0] or 0)
        pages = max((total + per_page - 1) // per_page, 1)
        page = min(page, pages)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT {vin_key} AS vin_key, MAX(rowid) AS latest_rowid
            FROM solicitacao_pecas_cbu
            {where_sql}
            GROUP BY {vin_key}
            ORDER BY latest_rowid DESC
            LIMIT ? OFFSET ?
            ''',
            params + [per_page, offset],
        )
        selected_keys = [str(row['vin_key']) for row in cur.fetchall()]
        groups: list[dict[str, Any]] = []
        if selected_keys:
            placeholders = ', '.join('?' for _ in selected_keys)
            selected_clause = f'{vin_key} IN ({placeholders})'
            combined_where = f'{where_sql} AND {selected_clause}' if where_sql else f'WHERE {selected_clause}'
            cur.execute(
                f'''
                SELECT rowid AS _row_id, {vin_key} AS _vin_key, {columns_sql}
                FROM solicitacao_pecas_cbu
                {combined_where}
                ORDER BY rowid DESC
                ''',
                params + selected_keys,
            )
            grouped_rows: dict[str, list[dict[str, Any]]] = {key: [] for key in selected_keys}
            for row in cur.fetchall():
                item = _prepare_request_item(row)
                grouped_rows.setdefault(str(item.pop('_vin_key')), []).append(item)
            for key in selected_keys:
                requests = grouped_rows.get(key, [])
                if not requests:
                    continue
                first = requests[0]
                statuses = sorted({_text(item.get('status_pedido')) for item in requests if _text(item.get('status_pedido'))})
                orders = sorted({_text(item.get('pedido_no')) for item in requests if _text(item.get('pedido_no'))})
                groups.append({
                    'vin': _text(first.get('vin_cbu')) or 'Sem VIN',
                    'versao': _text(first.get('versao')),
                    'model_cbu': _text(first.get('model_cbu')),
                    'image': _request_vehicle_image(first.get('versao'), first.get('model_cbu')),
                    'request_count': len(requests),
                    'quantity': sum(_qtd(item.get('quantidade')) for item in requests),
                    'order_count': len(orders),
                    'orders': orders,
                    'statuses': statuses,
                    'items': requests,
                })
        return {
            'groups': groups,
            'total': total,
            'page': page,
            'pages': pages,
            'per_page': per_page,
            'summary': {
                'quantidade': int(summary_row['quantidade'] or 0) if summary_row else 0,
                'vins': int(summary_row['vins'] or 0) if summary_row else 0,
                'com_status': int(summary_row['com_status'] or 0) if summary_row else 0,
                'com_pedido': int(summary_row['com_pedido'] or 0) if summary_row else 0,
                'com_nf': int(summary_row['com_nf'] or 0) if summary_row else 0,
                'recebidos': int(summary_row['recebidos'] or 0) if summary_row else 0,
                'requests': int(summary_row['total'] or 0) if summary_row else 0,
            },
            'filters': _request_filter_options(cur),
        }
    finally:
        conn.close()
