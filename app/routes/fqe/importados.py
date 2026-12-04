from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from io import BytesIO
from typing import Any

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import FQE_CBU_REQUEST_COLUMNS, FQE_JOB_COLUMNS, FQE_JOB_TABLES, get_conn, init_fqe
from app.routes import bp, login_required
from app.timezone_utils import brasilia_date


MASTER_TABLE = 'job_fqe_master'
SOURCE_TABLES = tuple(table for table in FQE_JOB_TABLES if table != MASTER_TABLE)
TABLE_LABELS = {
    MASTER_TABLE: 'Master FQE',
    'job_fqe_t1e_24lphev': 'T1E 24L PHEV',
    'job_fqe_t18_fl4phev': 'T18 FL4 PHEV',
    'job_fqe_m1d_cbu': 'M1D CBU',
    'job_fqe_avatr_cbu': 'AVATR CBU',
    'job_fqe_c655_phev': 'C655 PHEV',
}
JOB_COLUMNS = tuple(FQE_JOB_COLUMNS)
JOB_PAGE_ACCESS = ('fqe', 'Importados', "Job - CBU's")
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


def _quote(identifier: str) -> str:
    return '"' + str(identifier or '').replace('"', '""') + '"'


def _require_table(table_name: str, *, source_only: bool = False) -> str:
    normalized = str(table_name or '').strip()
    allowed = SOURCE_TABLES if source_only else FQE_JOB_TABLES
    if normalized not in allowed:
        raise ValueError('Tabela JOB FQE invalida.')
    return normalized


def _excel_text(value: Any) -> Any:
    """Evita que texto vindo do banco seja interpretado como fórmula no Excel."""
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@')):
        return f"'{value}"
    return value


def _job_access_guard(*, interact: bool):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, *JOB_PAGE_ACCESS, interact):
        return None
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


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


def _text(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, date):
        return value.strftime('%Y-%m-%d')
    return str(value).strip()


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


def _rebuild_master_on_cursor(cur) -> int:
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


def rebuild_fqe_master() -> int:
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


def _table_counts() -> dict[str, int]:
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


def _query_rows(table_name: str, args, *, include_filters: bool = False) -> dict:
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


def _query_request_parts(version_key: str, args) -> dict:
    version = _require_request_version(version_key)
    payload = _query_rows(version['table'], args)
    payload['version'] = {'key': version_key, 'label': version['label']}
    return payload


def _get_job_part(version_key: str, part_number: str) -> dict[str, Any] | None:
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


def _insert_request(row: dict[str, Any]) -> int:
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


def _query_requests(args) -> dict:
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


def _query_requests_by_vin(args) -> dict:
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


@bp.get('/fqe/importados/consulta-pecas')
@login_required
def fqe_importados_consulta_pecas():
    init_fqe()
    return render_template(
        'fqe/importados/consulta_pecas.html',
        system_name='fqe',
    )


@bp.get('/fqe/importados/consulta-pecas/data')
@login_required
def fqe_importados_consulta_pecas_data():
    try:
        return jsonify({
            'ok': True,
            **_query_rows(MASTER_TABLE, request.args, include_filters=True),
        })
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/importados/job-cbus')
@login_required
def fqe_importados_job_cbus():
    init_fqe()
    return render_template(
        'fqe/importados/job_cbus.html',
        system_name='fqe',
        tables=[
            {'name': table_name, 'label': TABLE_LABELS[table_name], 'is_master': table_name == MASTER_TABLE}
            for table_name in FQE_JOB_TABLES
        ],
    )


@bp.get('/fqe/importados/job-cbus/data/<table_name>')
@login_required
def fqe_importados_job_cbus_data(table_name: str):
    try:
        return jsonify({
            'ok': True,
            'table': _require_table(table_name),
            'columns': list(JOB_COLUMNS),
            'counts': _table_counts(),
            **_query_rows(table_name, request.args, include_filters=True),
        })
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/fqe/importados/job-cbus/importar/<table_name>')
@login_required
def fqe_importados_job_cbus_import(table_name: str):
    try:
        table_name = _require_table(table_name, source_only=True)
        file_storage = request.files.get('file')
        if not file_storage:
            return jsonify({'ok': False, 'error': 'Arquivo nao enviado.'}), 400
        mode = _text(request.form.get('mode')).lower()
        if mode not in {'replace', 'append'}:
            mode = 'replace'
        rows, skipped = _read_import_rows(file_storage)
        init_fqe()
        conn = get_conn('fqe')
        try:
            cur = conn.cursor()
            cur.execute('BEGIN IMMEDIATE')
            inserted = 0
            updated = 0
            if mode == 'replace':
                cur.execute(f'DELETE FROM {_quote(table_name)}')
                _insert_rows(cur, table_name, rows)
                inserted = len(rows)
            else:
                columns_sql = ', '.join(_quote(column) for column in JOB_COLUMNS)
                cur.execute(f'SELECT rowid AS _row_id, {columns_sql} FROM {_quote(table_name)}')
                existing = {_row_identity(dict(row)): int(row['_row_id']) for row in cur.fetchall()}
                for row in rows:
                    key = _row_identity(row)
                    row_id = existing.get(key)
                    if row_id:
                        assignments = ', '.join(f'{_quote(column)}=?' for column in JOB_COLUMNS)
                        cur.execute(
                            f'UPDATE {_quote(table_name)} SET {assignments} WHERE rowid=?',
                            [row[column] for column in JOB_COLUMNS] + [row_id],
                        )
                        updated += 1
                    else:
                        _insert_rows(cur, table_name, [row])
                        inserted += 1
            master_total = _rebuild_master_on_cursor(cur)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return jsonify({
            'ok': True,
            'inserted': inserted,
            'updated': updated,
            'skipped': skipped,
            'master_total': master_total,
            'counts': _table_counts(),
        })
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/importados/job-cbus/exportar/<table_name>')
@login_required
def fqe_importados_job_cbus_export(table_name: str):
    try:
        table_name = _require_table(table_name)
        init_fqe()
        conn = get_conn('fqe')
        try:
            cur = conn.cursor()
            columns_sql = ', '.join(_quote(column) for column in JOB_COLUMNS)
            cur.execute(f'SELECT {columns_sql} FROM {_quote(table_name)} ORDER BY rowid')
            rows = cur.fetchall()
        finally:
            conn.close()
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = table_name[:31]
        worksheet.append(list(JOB_COLUMNS))
        for row in rows:
            worksheet.append([_excel_text(row[column]) for column in JOB_COLUMNS])
        worksheet.freeze_panes = 'A2'
        output = BytesIO()
        workbook.save(output)
        output.seek(0)
        return send_file(
            output,
            as_attachment=True,
            download_name=f'{table_name}.xlsx',
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/fqe/importados/job-cbus/peca/<table_name>')
@login_required
def fqe_importados_job_cbus_add_part(table_name: str):
    guard = _job_access_guard(interact=True)
    if guard:
        return guard
    try:
        table_name = _require_table(table_name, source_only=True)
        part = _validated_part(request.get_json(silent=True) or {})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    init_fqe()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        columns_sql = ', '.join(_quote(column) for column in JOB_COLUMNS)
        cur.execute(f'SELECT {columns_sql} FROM {_quote(table_name)}')
        identity = _row_identity(part)
        if any(_row_identity(dict(row)) == identity for row in cur.fetchall()):
            conn.rollback()
            return jsonify({
                'ok': False,
                'error': f"A peça {part['part_number']} já está cadastrada neste job para o mesmo carro, versão e marca.",
            }), 409
        _insert_rows(cur, table_name, [part])
        master_total = _rebuild_master_on_cursor(cur)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({
        'ok': True,
        'part': part,
        'master_total': master_total,
        'counts': _table_counts(),
        'message': f"Peça {part['part_number']} cadastrada em {TABLE_LABELS.get(table_name, table_name)}.",
    }), 201


@bp.delete('/fqe/importados/job-cbus/linha/<table_name>/<int:row_id>')
@login_required
def fqe_importados_job_cbus_delete_row(table_name: str, row_id: int):
    try:
        table_name = _require_table(table_name, source_only=True)
        init_fqe()
        conn = get_conn('fqe')
        try:
            cur = conn.cursor()
            cur.execute('BEGIN IMMEDIATE')
            cur.execute(f'DELETE FROM {_quote(table_name)} WHERE rowid=?', (row_id,))
            deleted = max(int(cur.rowcount or 0), 0)
            master_total = _rebuild_master_on_cursor(cur) if deleted else 0
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        if not deleted:
            return jsonify({'ok': False, 'error': 'Registro nao encontrado.'}), 404
        return jsonify({'ok': True, 'deleted': deleted, 'master_total': master_total, 'counts': _table_counts()})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.delete('/fqe/importados/job-cbus/limpar/<table_name>')
@login_required
def fqe_importados_job_cbus_clear(table_name: str):
    try:
        table_name = _require_table(table_name, source_only=True)
        init_fqe()
        conn = get_conn('fqe')
        try:
            cur = conn.cursor()
            cur.execute('BEGIN IMMEDIATE')
            cur.execute(f'DELETE FROM {_quote(table_name)}')
            deleted = max(int(cur.rowcount or 0), 0)
            master_total = _rebuild_master_on_cursor(cur)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return jsonify({'ok': True, 'deleted': deleted, 'master_total': master_total, 'counts': _table_counts()})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/fqe/importados/job-cbus/reconstruir-master')
@login_required
def fqe_importados_job_cbus_rebuild():
    try:
        total = rebuild_fqe_master()
        return jsonify({'ok': True, 'master_total': total, 'counts': _table_counts()})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/importados/solicitacao-pecas')
@login_required
def fqe_importados_solicitacao_pecas():
    init_fqe()
    return render_template(
        'fqe/importados/solicitacao_pecas.html',
        system_name='fqe',
        versions=[
            {'key': key, **version}
            for key, version in REQUEST_VERSIONS.items()
        ],
    )


@bp.get('/fqe/importados/solicitacoes-realizadas')
@login_required
def fqe_importados_solicitacoes_realizadas():
    init_fqe()
    return render_template(
        'fqe/importados/solicitacoes_realizadas.html',
        system_name='fqe',
    )


@bp.get('/fqe/importados/solicitacoes-realizadas/data')
@login_required
def fqe_importados_solicitacoes_realizadas_data():
    try:
        if _text(request.args.get('view')).lower() == 'vin':
            return jsonify({'ok': True, **_query_requests_by_vin(request.args)})
        return jsonify({'ok': True, **_query_requests(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/importados/controle-pedidos')
@login_required
def fqe_importados_controle_pedidos():
    init_fqe()
    return render_template(
        'fqe/importados/controle_pedidos.html',
        system_name='fqe',
    )


@bp.get('/fqe/importados/controle-pedidos/data')
@login_required
def fqe_importados_controle_pedidos_data():
    try:
        return jsonify({'ok': True, **_query_requests(request.args)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/fqe/importados/controle-pedidos/exportar')
@login_required
def fqe_importados_controle_pedidos_export():
    init_fqe()
    where_sql, params = _request_query_parts(request.args)
    conn = get_conn('fqe')
    try:
        columns_sql = ', '.join(_quote(column) for column in REQUEST_COLUMNS)
        rows = conn.execute(
            f'''SELECT {columns_sql}
                  FROM solicitacao_pecas_cbu
                  {where_sql}
                 ORDER BY rowid DESC''',
            params,
        ).fetchall()
    finally:
        conn.close()

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Pedidos CBU'
    worksheet.freeze_panes = 'A2'
    worksheet.sheet_view.showGridLines = False
    worksheet.append(list(REQUEST_COLUMNS))

    date_columns = {'data_solicitacao', 'data_chegada_pedido'}
    for row in rows:
        values = []
        for column in REQUEST_COLUMNS:
            value = row[column]
            if column in date_columns:
                value = _format_fqe_date(value)
            elif column == 'quantidade':
                value = _qtd(value)
            else:
                value = _excel_text(value)
            values.append(value)
        worksheet.append(values)

    header_fill = PatternFill('solid', fgColor='1F2937')
    header_font = Font(color='FFFFFF', bold=True)
    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
    worksheet.row_dimensions[1].height = 24

    if rows:
        table_ref = f'A1:{get_column_letter(len(REQUEST_COLUMNS))}{len(rows) + 1}'
        excel_table = Table(displayName='PedidosCBU', ref=table_ref)
        excel_table.tableStyleInfo = TableStyleInfo(
            name='TableStyleMedium2',
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        worksheet.add_table(excel_table)
    else:
        worksheet.auto_filter.ref = f'A1:{get_column_letter(len(REQUEST_COLUMNS))}1'

    for index, column in enumerate(REQUEST_COLUMNS, start=1):
        maximum = len(column)
        for cells in worksheet.iter_cols(min_col=index, max_col=index, min_row=2, values_only=True):
            maximum = max(maximum, *(len(str(value or '')) for value in cells))
        worksheet.column_dimensions[get_column_letter(index)].width = min(max(maximum + 2, 12), 38)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name=f'pedidos_cbu_{brasilia_date().replace("-", "")}.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@bp.patch('/fqe/importados/controle-pedidos/<int:row_id>')
@login_required
def fqe_importados_controle_pedidos_update(row_id: int):
    payload = request.get_json(silent=True) or {}
    arrival_date = _text(payload.get('data_chegada_pedido'))
    if arrival_date:
        try:
            arrival_date = datetime.strptime(arrival_date[:10], '%Y-%m-%d').strftime('%Y-%m-%d')
        except ValueError:
            return jsonify({'ok': False, 'error': 'Data de chegada invalida.'}), 400

    values = {
        'pedido_no': _text(payload.get('pedido_no')),
        'nota_fiscal': _text(payload.get('nota_fiscal')),
        'data_chegada_pedido': arrival_date,
        REQUEST_COLUMNS[-1]: _text(payload.get('observacao')),
        'status_pedido': _text(payload.get('status_pedido')) or 'Solicitado',
    }
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('SELECT 1 FROM solicitacao_pecas_cbu WHERE rowid = ?', (row_id,))
        if not cur.fetchone():
            return jsonify({'ok': False, 'error': 'Solicitacao nao encontrada.'}), 404
        assignments = ', '.join(f'{_quote(column)} = ?' for column in values)
        cur.execute(
            f'UPDATE solicitacao_pecas_cbu SET {assignments} WHERE rowid = ?',
            [*values.values(), row_id],
        )
        conn.commit()
        columns_sql = ', '.join(_quote(column) for column in REQUEST_COLUMNS)
        cur.execute(
            f'SELECT rowid AS _row_id, {columns_sql} FROM solicitacao_pecas_cbu WHERE rowid = ?',
            (row_id,),
        )
        item = _prepare_request_item(cur.fetchone())
        return jsonify({'ok': True, 'item': item, 'message': 'Pedido atualizado com sucesso.'})
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@bp.get('/fqe/importados/solicitacao-pecas/pecas/<version_key>')
@login_required
def fqe_importados_solicitacao_pecas_data(version_key: str):
    try:
        return jsonify({'ok': True, **_query_request_parts(version_key, request.args)})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/fqe/importados/solicitacao-pecas/salvar')
@login_required
def fqe_importados_solicitacao_pecas_salvar():
    try:
        payload = request.get_json(silent=True) or request.form
        version_key = _text(payload.get('version_key')).lower()
        version = _require_request_version(version_key)
        part_number = _text(payload.get('part_number'))
        quantidade = _qtd(payload.get('quantidade'))
        vin_cbu = _text(payload.get('vin_cbu')).upper()
        descricao_problema = _text(payload.get('descricao_problema'))

        if not part_number:
            return jsonify({'ok': False, 'error': 'Selecione uma peca.'}), 400
        if quantidade <= 0:
            return jsonify({'ok': False, 'error': 'Informe uma quantidade maior que zero.'}), 400
        if not vin_cbu:
            return jsonify({'ok': False, 'error': 'Informe o VIN/Barcode do carro.'}), 400
        if not descricao_problema:
            return jsonify({'ok': False, 'error': 'Informe a descricao do problema.'}), 400

        part = _get_job_part(version_key, part_number)
        if not part:
            return jsonify({'ok': False, 'error': 'Peca nao encontrada no JOB selecionado.'}), 404

        request_id = _insert_request({
            'part_number': _text(part.get('part_number')),
            'part_name': _text(part.get('part_name')),
            'part_name_eng': _text(part.get('part_name_eng')),
            'quantidade': quantidade,
            'versao': version['label'],
            'model_cbu': version['model_cbu'],
            'vin_cbu': vin_cbu,
            'pedido_no': '',
            'nota_fiscal': '',
            'descricao_problema': descricao_problema,
            'status_pedido': 'Solicitado',
            'data_solicitacao': brasilia_date(),
            'data_chegada_pedido': '',
            'observação': '',
        })
        return jsonify({'ok': True, 'id': request_id, 'message': 'Solicitacao salva com sucesso.'})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500
