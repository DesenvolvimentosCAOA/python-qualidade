from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from io import BytesIO
import unicodedata

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from app.db_sqlite import get_conn
from app.routes.logistica.administrativo.lista_mestra import _lookup_audit_map, _resolve_reposicao_dynamic_values
from app.routes import bp, login_required
from app.routes.sqe.galpao import estoque as sqe_estoque
from app.timezone_utils import brasilia_now


ORIGIN_ORDER = [
    'REPOSICAO',
    'LOGISTICA',
    'SUB-PARTS',
    'CHINA',
    'COMPONENTE',
    'MOVIMENTACAO',
    'NACIONAL',
    'SEM ORIGEM',
]
VALIDATION_ORDER = [
    'Descarte',
    'Nao Coletado',
    'OK',
    'Pendentes SQE',
    'Pendentes LOG',
    'Pendentes Nacional',
]
STATUS_AP_ORDER = [
    'PARA ENVIAR',
    'ENVIADO',
    'Agreed',
    'Return',
    'Reject',
    'CANCELADO',
    'N/A',
]
AGING_BUCKETS = [
    ('0 a 30 Dias', 0, 30),
    ('31 a 60 Dias', 31, 60),
    ('61 a 90 Dias', 61, 90),
    ('Acima de 91 Dias', 91, None),
]
PENDING_OPEN_STATUS = 'FECHADA'
CHANGAN_CONTROL_MODELS = {'UNI-T', 'C928', 'C655'}
CHERY_CONTROL_MODELS = {'T1E', 'T19', 'T18'}


@bp.get('/sqe/dashboards/estoque')
@login_required
def sq_dashboards_estoque():
    return render_template(
        'dashboards/sqe/estoque.html',
        system_name='dashboards',
    )


@bp.get('/sqe/dashboards/estoque/data')
@login_required
def sq_dashboards_estoque_data():
    generated_at = brasilia_now()
    items = _collect_dashboard_items()
    filters = {
        'id': _normalize_text(request.args.get('id')),
        'part_number': _normalize_text(request.args.get('part_number')),
        'origin': _normalize_text(request.args.get('origin')).upper(),
        'validation': _normalize_text(request.args.get('validation')).upper(),
        'status_ap': _normalize_text(request.args.get('status_ap')).upper(),
    }
    filtered_items = _apply_filters(items, filters)
    filtered_items.sort(key=lambda item: (-(item.get('aging_days') or -1), -(item.get('id') or 0)))

    origin_chart_filters = dict(filters)
    origin_chart_filters['origin'] = ''
    status_chart_filters = dict(filters)
    status_chart_filters['status_ap'] = ''

    summary = _build_summary(filtered_items, generated_at)
    filter_options = _build_filter_options(items)
    exit_items = _collect_dashboard_items(_load_exit_rows())
    disposal_monthly = _build_disposal_monthly(items, exit_items, generated_at.date())
    return jsonify(
        {
            'ok': True,
            'generated_at': generated_at.strftime('%d/%m/%Y %H:%M:%S'),
            'summary': summary,
            'charts': {
                'origin_breakdown': _build_origin_breakdown(_apply_filters(items, origin_chart_filters)),
                'status_ap_breakdown': _build_status_ap_breakdown(_apply_filters(items, status_chart_filters)),
            },
            'disposal_monthly': disposal_monthly,
            'filters': filter_options,
            'items': filtered_items,
        }
    )


@bp.get('/sqe/dashboards/estoque/export')
@login_required
def sq_dashboards_estoque_export():
    generated_at = brasilia_now()
    items = _collect_dashboard_items()
    filtered_items = _apply_export_filters(items, request.args)
    output = _build_dashboard_workbook(filtered_items, generated_at)
    return send_file(
        output,
        as_attachment=True,
        download_name=f"dashboard-estoque-{generated_at.strftime('%Y%m%d-%H%M%S')}.xlsx",
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


def _apply_export_filters(items: list[dict], args) -> list[dict]:
    search = _normalize_lookup_key(args.get('search'))
    table_search = _normalize_lookup_key(args.get('table_search'))
    exact_filters = {
        'origem': _normalize_lookup_key(args.get('origin')),
        'validacao': _normalize_lookup_key(args.get('validation')),
        'status_ap': _normalize_lookup_key(args.get('status_ap')),
        'aging_bucket': _normalize_lookup_key(args.get('aging_bucket')),
        'grupo_aging': _normalize_lookup_key(args.get('aging_group')),
        'coletado': _normalize_lookup_key(args.get('coletado')),
    }
    status_registro = _normalize_lookup_key(args.get('status_registro'))
    quick_filters = {
        value.strip().lower()
        for value in str(args.get('quick_filters') or '').split(',')
        if value.strip()
    }

    def matches(item: dict) -> bool:
        primary_values = [
            item.get('id'), item.get('bqr'), item.get('origem'), item.get('endereco'),
            item.get('part_number'), item.get('part_name'), item.get('status_ap'),
            item.get('validacao'), item.get('aging_bucket'), item.get('grupo_aging'),
            item.get('status_label'), item.get('updated_at'),
        ]
        if search and search not in _normalize_lookup_key(' '.join(str(value or '') for value in primary_values)):
            return False
        for field, expected in exact_filters.items():
            if expected and _normalize_lookup_key(item.get(field)) != expected:
                return False
        if status_registro and _normalize_lookup_key(item.get('status_label') or item.get('status_registro')) != status_registro:
            return False

        aging = item.get('aging_days')
        aging_value = int(aging) if aging is not None else -1
        if 'pending' in quick_filters and 'PENDENTES' not in _normalize_lookup_key(item.get('validacao')):
            return False
        if 'critical' in quick_filters and aging_value < 61:
            return False
        if 'cancelled' in quick_filters and _normalize_lookup_key(item.get('status_label') or item.get('status_registro')) != 'CANCELADO':
            return False
        if 'not_collected' in quick_filters and _normalize_lookup_key(item.get('coletado')) == 'SIM':
            return False
        if 'no_origin' in quick_filters and _normalize_lookup_key(item.get('origem')) != 'SEM ORIGEM':
            return False

        if table_search:
            table_values = [
                item.get('id'), item.get('bqr'), item.get('origem'), item.get('endereco'),
                item.get('part_number'), item.get('part_name'), item.get('qtde'),
                item.get('data_coleta'), item.get('aging_days'), item.get('aging_bucket'),
                item.get('grupo_aging'), item.get('status_ap'), item.get('validacao'),
                item.get('status_label'), item.get('updated_at'),
            ]
            if table_search not in _normalize_lookup_key(' '.join(str(value or '') for value in table_values)):
                return False
        return True

    rows = [item for item in items if matches(item)]
    sort_mode = str(args.get('sort') or 'aging_desc').strip().lower()

    def key(item: dict):
        aging = int(item.get('aging_days')) if item.get('aging_days') is not None else -1
        qty = int(item.get('qtde') or 0)
        bqr = _normalize_lookup_key(item.get('bqr'))
        if sort_mode == 'aging_asc':
            return (aging, _normalize_lookup_key(item.get('part_number')), bqr)
        if sort_mode == 'qty_desc':
            return (-qty, -aging, bqr)
        if sort_mode == 'qty_asc':
            return (qty, -aging, bqr)
        if sort_mode == 'updated_desc':
            return (_normalize_lookup_key(item.get('updated_sort')), -aging, bqr)
        if sort_mode == 'part_number_asc':
            return (_normalize_lookup_key(item.get('part_number')), -aging, bqr)
        if sort_mode == 'origin_asc':
            return (_normalize_lookup_key(item.get('origem')), -aging, bqr)
        return (-aging, -qty, bqr)

    rows.sort(key=key, reverse=sort_mode == 'updated_desc')
    return rows


def _build_dashboard_workbook(items: list[dict], generated_at: datetime) -> BytesIO:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Estoque'
    headers = [
        'ID', 'BQR', 'Origem', 'Endereco', 'Part Number', 'Part Name', 'Qtde',
        'Data Coleta', 'Aging', 'Faixa Aging', 'Grupo Aging', 'Status AP',
        'Validacao', 'Coletado', 'Registro', 'Atualizado em',
    ]
    sheet.append(headers)

    for item in items:
        sheet.append([
            item.get('id') or '',
            item.get('bqr') or '',
            item.get('origem') or '',
            item.get('endereco') or '',
            item.get('part_number') or '',
            item.get('part_name') or '',
            int(item.get('qtde') or 0),
            item.get('data_coleta') or '',
            item.get('aging_days') if item.get('aging_days') is not None else '',
            item.get('aging_bucket') or '',
            item.get('grupo_aging') or '',
            item.get('status_ap') or '',
            item.get('validacao') or '',
            item.get('coletado') or '',
            item.get('status_label') or item.get('status_registro') or '',
            item.get('updated_at') or '',
        ])

    header_fill = PatternFill('solid', fgColor='172033')
    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = Font(color='FFFFFF', bold=True)
        cell.alignment = Alignment(horizontal='center', vertical='center')

    sheet.freeze_panes = 'A2'
    sheet.auto_filter.ref = sheet.dimensions
    widths = [10, 22, 18, 24, 22, 42, 10, 18, 12, 20, 18, 18, 22, 12, 16, 22]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width

    if items:
        table = Table(displayName='TabelaEstoqueDashboard', ref=f'A1:P{len(items) + 1}')
        table.tableStyleInfo = TableStyleInfo(
            name='TableStyleMedium2',
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        sheet.add_table(table)

    summary = workbook.create_sheet('Resumo')
    summary.append(['Indicador', 'Valor'])
    summary.append(['Gerado em', generated_at.strftime('%d/%m/%Y %H:%M:%S')])
    summary.append(['Registros exportados', len(items)])
    summary.append(['Total de pecas', sum(int(item.get('qtde') or 0) for item in items)])
    summary.append(['Aging 60d+', sum(1 for item in items if int(item.get('aging_days') or -1) >= 61)])
    summary.append(['Pendencias', sum(1 for item in items if 'PENDENTES' in _normalize_lookup_key(item.get('validacao')))])
    for cell in summary[1]:
        cell.fill = header_fill
        cell.font = Font(color='FFFFFF', bold=True)
    summary.column_dimensions['A'].width = 24
    summary.column_dimensions['B'].width = 24

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def _collect_dashboard_items(stock_items: list[dict] | None = None) -> list[dict]:
    if stock_items is None:
        stock_items = _load_stock_rows()
    bqrs = [item.get('bqr') for item in stock_items if _normalize_text(item.get('bqr'))]
    source_map = _load_source_map(bqrs)
    master_status_map = _load_master_status_map(bqrs)
    sqe_pending = _load_open_pendencias('sqe', 'pendencias_sqe', bqrs)
    log_pending = _load_open_pendencias('logistica', 'pendencias_logistica', bqrs)

    items: list[dict] = []
    for item in stock_items:
        bqr_key = _normalize_lookup_key(item.get('bqr'))
        source = source_map.get(bqr_key, {})
        origin_group = _derive_origin_group(item, source)
        collection_date = _normalize_text(item.get('data_coleta') or source.get('data_ref'))
        aging_days = _aging_days(collection_date)
        status_ap = _derive_status_ap(item, source, origin_group, master_status_map.get(bqr_key, ''))
        validation = _derive_validation(item, source, bqr_key, origin_group, status_ap, aging_days, sqe_pending, log_pending)
        source_updated_at = _pick_latest_timestamp(source)
        is_cancelado = bool(item.get('is_cancelado')) or _normalize_lookup_key(source.get('status_registro')) == 'CANCELADO'
        model = _normalize_text(source.get('modelo'))
        model_group = _normalize_control_model(model)
        brand = _derive_control_brand(item, source, model_group)
        control_group = _derive_monthly_control_group(origin_group, brand, model_group)
        items.append(
            {
                'id': int(item.get('id') or 0),
                'bqr': _normalize_text(item.get('bqr')),
                'origem': origin_group,
                'endereco': _normalize_text(item.get('endereco')),
                'part_number': _normalize_text(item.get('part_number') or source.get('part_number')),
                'part_name': _normalize_text(item.get('part_name') or source.get('part_name')),
                'qtde': int(item.get('qtde') or 0),
                'data_coleta': collection_date,
                'entry_month': _month_key(collection_date),
                'marca': brand.title() if brand else _normalize_text(source.get('marca')),
                'modelo': model,
                'modelo_grupo': model_group,
                'control_group': control_group,
                'aging_days': aging_days,
                'aging_bucket': _aging_bucket_label(aging_days),
                'grupo_aging': _derive_aging_group(item, origin_group),
                'status_ap': status_ap,
                'validacao': validation,
                'coletado': _normalize_text(item.get('coletado')).upper(),
                'status_registro': 'CANCELADO' if is_cancelado else 'ATIVO',
                'status_label': 'Cancelado' if is_cancelado else 'Ativo',
                'updated_at': _format_datetime_br(source_updated_at),
                'updated_sort': source_updated_at.isoformat() if source_updated_at else '',
                'data_saida': _normalize_text(item.get('data_saida')),
                'tipo_saida': _normalize_text(item.get('tipo_saida')),
            }
        )
    return items


def _load_exit_rows() -> list[dict]:
    # Read existing history only; dashboard access must not migrate exit tables.
    conn = sqe_estoque._get_conn()
    try:
        cur = conn.cursor()
        if not _table_exists(cur, 'bd_galpao_saidas'):
            return []
        cur.execute('SELECT * FROM bd_galpao_saidas')
        rows = []
        for row in cur.fetchall():
            item = dict(row)
            item.update(tipo=item.get('estoque_tipo', ''), coletado=item.get('estoque_coletado', ''),
                        data_coleta=item.get('estoque_data_coleta', ''))
            rows.append(item)
        return rows
    finally:
        conn.close()


def _build_disposal_monthly(stock: list[dict], exits: list[dict], today: date) -> dict:
    months = []
    current = today.replace(day=1)
    for offset in range(11, -1, -1):
        number = current.year * 12 + current.month - 1 - offset
        start = date(number // 12, number % 12 + 1, 1)
        following = date((number + 1) // 12, (number + 1) % 12 + 1, 1)
        months.append((start, min(following - timedelta(days=1), today)))

    records = []
    unknown_disposal_qty = 0
    for item in stock + exits:
        qty = max(int(item.get('qtde') or 0), 0)
        collected = _parse_any_date(item.get('data_coleta'))
        exit_date = _parse_any_date(item.get('data_saida'))
        discarded = _normalize_lookup_key(item.get('tipo_saida')) == 'DESCARTE'
        if discarded and exit_date is None:
            unknown_disposal_qty += qty
        eligible = (
            collected + timedelta(days=31)
            if collected and _is_descarte_validation(item, {}, item.get('origem', ''), item.get('status_ap', ''), 31)
            and _normalize_lookup_key(item.get('status_registro')) != 'CANCELADO'
            and _normalize_lookup_key(item.get('coletado')) == 'SIM'
            else None
        )
        records.append((qty, eligible, exit_date, discarded, bool(item.get('tipo_saida'))))

    series = []
    for start, end in months:
        potential = discarded_qty = eligible_discarded = 0
        for qty, eligible, exit_date, discarded, has_exit in records:
            if eligible and eligible <= end and (not has_exit or (exit_date and exit_date >= max(start, eligible))):
                potential += qty
            if discarded and exit_date and start <= exit_date <= end:
                discarded_qty += qty
                if eligible and eligible <= exit_date:
                    eligible_discarded += qty
        series.append({
            'month': start.strftime('%Y-%m'), 'eligible_qty': potential,
            'discarded_qty': discarded_qty, 'eligible_discarded_qty': eligible_discarded,
            'not_discarded_qty': potential - eligible_discarded,
            'outside_criteria_qty': discarded_qty - eligible_discarded,
            'execution_pct': round(eligible_discarded / potential * 100, 1) if potential else None,
        })
    return {'months': series, 'unknown_disposal_qty': unknown_disposal_qty, 'estimated': True}


def _load_stock_rows() -> list[dict]:
    sqe_estoque.ensure_bd_galpao_estoque_table()
    conn = sqe_estoque._get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT {", ".join(sqe_estoque.LIST_COLUMNS)}
              FROM {sqe_estoque.TABLE_NAME}
             ORDER BY id DESC
            '''
        )
        rows = [dict(row) for row in cur.fetchall() or []]
        status_map: dict[str, str] = {}
        bqrs = [row.get('bqr') for row in rows]
        for chunk in _chunked(bqrs):
            status_map.update(sqe_estoque._build_status_map(cur, list(chunk)))
        return [sqe_estoque._apply_item_status(row, status_map) for row in rows]
    finally:
        conn.close()


def _load_source_map(bqrs: list[object]) -> dict[str, dict]:
    sqe_specs = (
        {
            'table': 'id_ckd',
            'bind': 'sqe',
            'bqr_expr': 'bqr',
            'part_expr': 'part_number',
            'origin_expr': 'origem',
            'status_expr': 'status_registro',
            'time_expr': 'emitted_at',
            'date_expr': 'data',
            'type_expr': 'tipo_id',
            'brand_expr': 'marca',
            'model_expr': 'modelo',
            'name_expr': 'part_name',
            'source_kind': 'sqe',
        },
        {
            'table': 'id_ckd_arquivo',
            'bind': 'sqe',
            'bqr_expr': 'bqr',
            'part_expr': 'part_number',
            'origin_expr': 'origem',
            'status_expr': 'status_registro',
            'time_expr': 'emitted_at',
            'date_expr': 'data',
            'type_expr': 'tipo_id',
            'brand_expr': 'marca',
            'model_expr': 'modelo',
            'name_expr': 'part_name',
            'source_kind': 'sqe_arquivo',
        },
        {
            'table': 'id_subpartes',
            'bind': 'sqe',
            'bqr_expr': '"BQR"',
            'part_expr': '"Part number"',
            'origin_expr': "'SUB-PARTS'",
            'status_expr': 'status_registro',
            'time_expr': 'emitted_at',
            'date_expr': '"Data"',
            'type_expr': "'SUB-PARTE'",
            'brand_expr': '"Marca"',
            'model_expr': '"Modelo"',
            'name_expr': '"Part Name"',
            'source_kind': 'subpartes',
        },
        {
            'table': 'id_subpartes_arquivo',
            'bind': 'sqe',
            'bqr_expr': '"BQR"',
            'part_expr': '"Part number"',
            'origin_expr': "'SUB-PARTS'",
            'status_expr': 'status_registro',
            'time_expr': 'emitted_at',
            'date_expr': '"Data"',
            'type_expr': "'SUB-PARTE'",
            'brand_expr': '"Marca"',
            'model_expr': '"Modelo"',
            'name_expr': '"Part Name"',
            'source_kind': 'subpartes_arquivo',
        },
        {
            'table': 'id_logistica',
            'bind': 'logistica',
            'bqr_expr': 'bqr',
            'part_expr': 'part_number',
            'origin_expr': 'origem',
            'status_expr': 'status_registro',
            'time_expr': "''",
            'date_expr': 'data',
            'type_expr': 'tipo_id',
            'brand_expr': 'marca',
            'model_expr': 'modelo',
            'name_expr': 'part_name',
            'source_kind': 'logistica',
        },
        {
            'table': 'id_logistica_arquivo',
            'bind': 'logistica',
            'bqr_expr': 'bqr',
            'part_expr': 'part_number',
            'origin_expr': 'origem',
            'status_expr': 'status_registro',
            'time_expr': "''",
            'date_expr': 'data',
            'type_expr': 'tipo_id',
            'brand_expr': 'marca',
            'model_expr': 'modelo',
            'name_expr': 'part_name',
            'source_kind': 'logistica_arquivo',
        },
        {
            'table': 'bd_galpao_idmov',
            'bind': 'sqe',
            'bqr_expr': 'bqrmov',
            'part_expr': 'part_number',
            'origin_expr': "'MOVIMENTACAO'",
            'status_expr': "'ATIVO'",
            'time_expr': "''",
            'date_expr': 'data',
            'type_expr': 'tipo',
            'brand_expr': 'marca',
            'model_expr': 'modelo',
            'name_expr': 'part_name',
            'source_kind': 'movimentacao',
        },
    )

    source_map: dict[str, dict] = {}
    for spec in sqe_specs:
        conn = get_conn(spec['bind'])
        try:
            cur = conn.cursor()
            if not _table_exists(cur, spec['table']):
                continue
            for chunk in _chunked(bqrs):
                keys = [_normalize_lookup_key(value) for value in chunk if _normalize_lookup_key(value)]
                if not keys:
                    continue
                placeholders = ','.join('?' for _ in keys)
                cur.execute(
                    f'''
                    SELECT
                        UPPER(TRIM(COALESCE({spec['bqr_expr']}, ''))) AS bqr_key,
                        COALESCE({spec['part_expr']}, '') AS part_number,
                        COALESCE({spec['origin_expr']}, '') AS origem,
                        COALESCE({spec['status_expr']}, 'ATIVO') AS status_registro,
                        COALESCE({spec['time_expr']}, '') AS emitted_at,
                        COALESCE({spec['date_expr']}, '') AS data_ref,
                        COALESCE({spec['type_expr']}, '') AS tipo_id,
                        COALESCE({spec['brand_expr']}, '') AS marca,
                        COALESCE({spec['model_expr']}, '') AS modelo,
                        COALESCE({spec['name_expr']}, '') AS part_name
                    FROM {spec['table']}
                    WHERE UPPER(TRIM(COALESCE({spec['bqr_expr']}, ''))) IN ({placeholders})
                    ''',
                    keys,
                )
                for row in cur.fetchall() or []:
                    bqr_key = _normalize_lookup_key(row['bqr_key'])
                    if not bqr_key or bqr_key in source_map:
                        continue
                    source_map[bqr_key] = {
                        'part_number': _normalize_text(row['part_number']),
                        'origem': _normalize_text(row['origem']),
                        'status_registro': _normalize_text(row['status_registro']) or 'ATIVO',
                        'emitted_at': _normalize_text(row['emitted_at']),
                        'data_ref': _normalize_text(row['data_ref']),
                        'tipo_id': _normalize_text(row['tipo_id']),
                        'marca': _normalize_text(row['marca']),
                        'modelo': _normalize_text(row['modelo']),
                        'part_name': _normalize_text(row['part_name']),
                        'source_kind': spec['source_kind'],
                    }
        finally:
            conn.close()
    return source_map


def _load_open_pendencias(bind: str, table_name: str, bqrs: list[object]) -> set[str]:
    conn = get_conn(bind)
    try:
        cur = conn.cursor()
        if not _table_exists(cur, table_name):
            return set()
        open_bqrs: set[str] = set()
        for chunk in _chunked(bqrs):
            keys = [_normalize_lookup_key(value) for value in chunk if _normalize_lookup_key(value)]
            if not keys:
                continue
            placeholders = ','.join('?' for _ in keys)
            cur.execute(
                f'''
                SELECT UPPER(TRIM(COALESCE(bqr, ''))) AS bqr_key
                  FROM {table_name}
                 WHERE UPPER(TRIM(COALESCE(bqr, ''))) IN ({placeholders})
                   AND UPPER(TRIM(COALESCE(status, 'ABERTA'))) <> ?
                ''',
                [*keys, PENDING_OPEN_STATUS],
            )
            open_bqrs.update(_normalize_lookup_key(row['bqr_key']) for row in cur.fetchall() or [])
        return open_bqrs
    finally:
        conn.close()


def _load_master_status_map(bqrs: list[object]) -> dict[str, str]:
    specs = (
        ('sqe', 'bd_sqe_lm_reposicao'),
        ('logistica', 'bd_log_lm_reposicao'),
    )
    rows: list[tuple[str, str]] = []

    for bind, table_name in specs:
        conn = get_conn(bind)
        try:
            cur = conn.cursor()
            if not _table_exists(cur, table_name):
                continue
            for chunk in _chunked(bqrs):
                keys = [_normalize_lookup_key(value) for value in chunk if _normalize_lookup_key(value)]
                if not keys:
                    continue
                placeholders = ','.join('?' for _ in keys)
                cur.execute(
                    f'''
                    SELECT
                        UPPER(TRIM(COALESCE("BQR", ''))) AS bqr_key,
                        COALESCE("DMS", '') AS dms
                    FROM {table_name}
                    WHERE UPPER(TRIM(COALESCE("BQR", ''))) IN ({placeholders})
                    ''',
                    keys,
                )
                for row in cur.fetchall() or []:
                    bqr_key = _normalize_lookup_key(row['bqr_key'])
                    if not bqr_key:
                        continue
                    rows.append((bqr_key, _normalize_text(row['dms'])))
        finally:
            conn.close()

    audit_map = _lookup_audit_map([dms for _bqr, dms in rows])
    master_status_map: dict[str, str] = {}
    for bqr_key, dms in rows:
        if bqr_key in master_status_map:
            continue
        master_status_map[bqr_key] = _resolve_reposicao_dynamic_values(dms, audit_map)['status_dms']
    return master_status_map


def _apply_filters(items: list[dict], filters: dict[str, str]) -> list[dict]:
    id_query = filters.get('id', '').lower()
    part_query = filters.get('part_number', '').lower()
    origin_filter = filters.get('origin', '')
    validation_filter = filters.get('validation', '')
    status_ap_filter = filters.get('status_ap', '')

    filtered: list[dict] = []
    for item in items:
        if id_query and id_query not in str(item.get('id') or '').lower() and id_query not in str(item.get('bqr') or '').lower():
            continue
        if part_query:
            haystack = ' '.join(
                [
                    str(item.get('part_number') or ''),
                    str(item.get('part_name') or ''),
                ]
            ).lower()
            if part_query not in haystack:
                continue
        if origin_filter and _normalize_lookup_key(item.get('origem')) != origin_filter:
            continue
        if validation_filter and _normalize_lookup_key(item.get('validacao')) != validation_filter:
            continue
        if status_ap_filter and _normalize_lookup_key(item.get('status_ap')) != status_ap_filter:
            continue
        filtered.append(item)
    return filtered


def _build_summary(items: list[dict], generated_at: datetime | None = None) -> dict:
    total_ids = len(items)
    total_parts = sum(int(item.get('qtde') or 0) for item in items)

    aging_counter = defaultdict(lambda: {'ids': 0, 'componentes': 0})

    for item in items:
        bucket = item.get('aging_bucket') or 'Sem Aging'
        group_key = 'componentes' if item.get('grupo_aging') == 'Componentes' else 'ids'
        aging_counter[bucket][group_key] += 1

    current_timestamp = generated_at or brasilia_now()

    aging_breakdown = []
    for label, _start, _end in AGING_BUCKETS:
        counts = aging_counter.get(label, {'ids': 0, 'componentes': 0})
        aging_breakdown.append(
            {
                'label': label,
                'ids': counts['ids'],
                'componentes': counts['componentes'],
            }
        )

    return {
        'last_update': _format_datetime_br(current_timestamp),
        'total_ids': total_ids,
        'total_parts': total_parts,
        'origin_breakdown': _build_origin_breakdown(items),
        'validation_breakdown': _build_validation_breakdown(items),
        'status_ap_breakdown': _build_status_ap_breakdown(items),
        'aging_breakdown': aging_breakdown,
    }


def _build_origin_breakdown(items: list[dict]) -> list[dict]:
    origin_counter = Counter()
    for item in items:
        origin_counter[item.get('origem') or 'SEM ORIGEM'] += 1
    return _ordered_breakdown(origin_counter, ORIGIN_ORDER)


def _build_validation_breakdown(items: list[dict]) -> list[dict]:
    validation_parts = defaultdict(int)
    for item in items:
        validation_parts[item.get('validacao') or 'OK'] += int(item.get('qtde') or 0)
    return _ordered_breakdown(validation_parts, VALIDATION_ORDER)


def _build_status_ap_breakdown(items: list[dict]) -> list[dict]:
    status_ap_parts = defaultdict(int)
    for item in items:
        status_ap_parts[item.get('status_ap') or 'N/A'] += int(item.get('qtde') or 0)
    return _ordered_breakdown(status_ap_parts, STATUS_AP_ORDER)


def _build_filter_options(items: list[dict]) -> dict:
    origin_values = {_normalize_text(item.get('origem')) for item in items if _normalize_text(item.get('origem'))}
    validation_values = {_normalize_text(item.get('validacao')) for item in items if _normalize_text(item.get('validacao'))}
    status_ap_values = {_normalize_text(item.get('status_ap')) for item in items if _normalize_text(item.get('status_ap'))}

    origins = [value for value in ORIGIN_ORDER if value in origin_values]
    origins.extend(sorted(value for value in origin_values if value not in ORIGIN_ORDER))

    validations = [value for value in VALIDATION_ORDER if value in validation_values]
    validations.extend(sorted(value for value in validation_values if value not in VALIDATION_ORDER))

    ordered_status_ap = [value for value in STATUS_AP_ORDER if value in status_ap_values]
    ordered_status_ap.extend(sorted(value for value in status_ap_values if value not in STATUS_AP_ORDER))
    return {
        'origins': origins,
        'validations': validations,
        'status_ap': ordered_status_ap,
    }


def _derive_origin_group(item: dict, source: dict) -> str:
    source_kind = _normalize_lookup_key(source.get('source_kind'))
    raw_origin = _normalize_lookup_key(source.get('origem'))
    bqr = _normalize_lookup_key(item.get('bqr'))
    tipo = _normalize_lookup_key(source.get('tipo_id') or item.get('tipo'))
    if bqr.startswith('NBR'):
        return 'NACIONAL'
    if source_kind.startswith('SUBPARTES'):
        return 'SUB-PARTS'
    if 'SUB' in tipo or 'SPR' in bqr:
        return 'SUB-PARTS'
    if 'MOV' in raw_origin or 'MOV' in tipo or '-MOV-' in bqr:
        return 'MOVIMENTACAO'
    if 'REPOS' in raw_origin or 'BQRC' in bqr or tipo == 'REPOSICAO':
        return 'REPOSICAO'
    if 'LOG' in raw_origin or 'LQRC' in bqr or 'LQRI' in bqr or source_kind.startswith('LOGISTICA'):
        return 'LOGISTICA'
    if 'SUB' in raw_origin:
        return 'SUB-PARTS'
    if 'CHINA' in raw_origin:
        return 'CHINA'
    if 'COMPON' in raw_origin or 'COMPON' in tipo:
        return 'COMPONENTE'
    if 'NACIONAL' in raw_origin or bqr.startswith('NBR'):
        return 'NACIONAL'
    if raw_origin:
        return _normalize_display_label(source.get('origem'))
    return 'SEM ORIGEM'


def _is_reposicao_dashboard_item(item: dict, source: dict, origin_group: str) -> bool:
    bqr = _normalize_lookup_key(item.get('bqr'))
    tipo = _normalize_lookup_key(source.get('tipo_id') or item.get('tipo'))
    if 'BQRC' in bqr or 'LQRC' in bqr:
        return True
    if tipo in {'REPOSICAO', 'LOG C'}:
        return True
    return origin_group == 'REPOSICAO'


def _is_descarte_validation(item: dict, source: dict, origin_group: str, status_ap: str, aging_days: int | None) -> bool:
    if _normalize_lookup_key(status_ap) != 'AGREED':
        return False
    if aging_days is None or aging_days <= 30:
        return False
    return _is_reposicao_dashboard_item(item, source, origin_group)


def _derive_validation(
    item: dict,
    source: dict,
    bqr_key: str,
    origin_group: str,
    status_ap: str,
    aging_days: int | None,
    sqe_pending: set[str],
    log_pending: set[str],
) -> str:
    if _is_descarte_validation(item, source, origin_group, status_ap, aging_days):
        return 'Descarte'
    if _normalize_lookup_key(item.get('coletado')) != 'SIM':
        return 'Nao Coletado'
    if bqr_key in log_pending:
        return 'Pendentes LOG'
    if bqr_key in sqe_pending and bqr_key.startswith('NBR'):
        return 'Pendentes Nacional'
    if bqr_key in sqe_pending:
        return 'Pendentes SQE'
    return 'OK'


def _derive_status_ap(item: dict, source: dict, origin_group: str, master_status: str) -> str:
    tipo = _normalize_lookup_key(source.get('tipo_id') or item.get('tipo'))
    bqr = _normalize_lookup_key(item.get('bqr'))
    if origin_group in {'MOVIMENTACAO', 'SUB-PARTS'} or 'MOV' in tipo or 'SUB' in tipo or '-MOV-' in bqr or bqr.startswith('SPR'):
        return 'N/A'
    if master_status:
        return master_status
    if tipo in {'REPOSICAO', 'LOG C'} or 'BQRC' in bqr or 'LQRC' in bqr:
        return 'PARA ENVIAR'
    return 'N/A'


def _derive_aging_group(item: dict, origin_group: str) -> str:
    tipo = _normalize_lookup_key(item.get('tipo'))
    if origin_group == 'COMPONENTE' or 'COMPON' in tipo:
        return 'Componentes'
    return "ID's"


def _normalize_control_model(value: object) -> str:
    token = _normalize_lookup_key(value)
    compact = ''.join(char for char in token if char.isalnum())
    if 'S202' in compact or 'UNIT' in compact:
        return 'UNI-T'
    if 'C928' in compact:
        return 'C928'
    if 'C655' in compact:
        return 'C655'
    if 'T1E' in compact:
        return 'T1E'
    if 'T19' in compact:
        return 'T19'
    if 'T18' in compact:
        return 'T18'
    return ''


def _derive_control_brand(item: dict, source: dict, model_group: str) -> str:
    if model_group in CHANGAN_CONTROL_MODELS:
        return 'CHANGAN'
    if model_group in CHERY_CONTROL_MODELS:
        return 'CHERY'

    brand = _normalize_lookup_key(source.get('marca') or item.get('marca_label'))
    if 'CHANGAN' in brand or brand == 'CG':
        return 'CHANGAN'
    if 'CHERY' in brand or brand == 'CH':
        return 'CHERY'

    bqr = _normalize_lookup_key(item.get('bqr'))
    if bqr.startswith('CG-'):
        return 'CHANGAN'
    if bqr.startswith('CH-'):
        return 'CHERY'
    return ''


def _derive_monthly_control_group(origin_group: str, brand: str, model_group: str) -> str:
    if not model_group:
        return ''
    origin = _normalize_lookup_key(origin_group)
    if origin == 'NACIONAL':
        return f'nacional_{brand.lower()}' if brand in {'CHANGAN', 'CHERY'} else ''
    if origin == 'SUB-PARTS':
        return f'subcomponentes_{brand.lower()}' if brand in {'CHANGAN', 'CHERY'} else ''
    if origin == 'MOVIMENTACAO':
        if brand == 'CHERY' and model_group in CHERY_CONTROL_MODELS:
            return 'quarentena_chery'
        if brand == 'CHANGAN' and model_group in CHANGAN_CONTROL_MODELS:
            return 'quarentena_changan'
        return ''
    if origin in {'REPOSICAO', 'LOGISTICA'}:
        return f'reposicao_{brand.lower()}' if brand in {'CHANGAN', 'CHERY'} else ''
    return ''


def _month_key(value: object) -> str:
    parsed = _parse_any_date(value)
    return parsed.strftime('%Y-%m') if parsed else ''


def _ordered_breakdown(counter: dict, preferred_order: list[str]) -> list[dict]:
    ordered: list[dict] = []
    used = set()
    for label in preferred_order:
        value = int(counter.get(label, 0) or 0)
        if value > 0:
            ordered.append({'label': label, 'value': value})
            used.add(label)
    leftovers = sorted((label, int(value or 0)) for label, value in counter.items() if label not in used and int(value or 0) > 0)
    for label, value in leftovers:
        ordered.append({'label': label, 'value': value})
    return ordered


def _aging_days(value: object) -> int | None:
    parsed = _parse_any_date(value)
    if parsed is None:
        return None
    return max((brasilia_now().date() - parsed).days, 0)


def _aging_bucket_label(value: int | None) -> str:
    if value is None:
        return 'Sem Aging'
    for label, start, end in AGING_BUCKETS:
        if value >= start and (end is None or value <= end):
            return label
    return 'Sem Aging'


def _pick_latest_timestamp(source: dict) -> datetime | None:
    return _parse_any_datetime(source.get('emitted_at') or source.get('data_ref'))


def _chunked(values: list[object], size: int = 800):
    chunk: list[object] = []
    for value in values:
        chunk.append(value)
        if len(chunk) >= size:
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def _table_exists(cur, table_name: str) -> bool:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ? LIMIT 1", (table_name,))
    return cur.fetchone() is not None


def _normalize_text(value: object) -> str:
    if value is None:
        return ''
    text = str(value).strip()
    return '' if text.lower() == 'none' else text


def _normalize_lookup_key(value: object) -> str:
    text = _normalize_text(value)
    if not text:
        return ''
    normalized = unicodedata.normalize('NFKD', text)
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    return normalized.upper()


def _normalize_display_label(value: object) -> str:
    text = _normalize_lookup_key(value)
    return text or 'SEM ORIGEM'


def _parse_any_date(value: object) -> date | None:
    text = _normalize_text(value)
    if not text:
        return None
    for pattern in ('%d/%m/%Y', '%Y-%m-%d', '%d/%m/%Y %H:%M:%S', '%Y-%m-%d %H:%M:%S', '%d/%m/%Y %H:%M', '%Y-%m-%dT%H:%M:%S'):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _parse_any_datetime(value: object) -> datetime | None:
    text = _normalize_text(value)
    if not text:
        return None
    for pattern in ('%d/%m/%Y %H:%M:%S', '%Y-%m-%d %H:%M:%S', '%d/%m/%Y %H:%M', '%Y-%m-%dT%H:%M:%S', '%d/%m/%Y', '%Y-%m-%d'):
        try:
            parsed = datetime.strptime(text, pattern)
            if pattern in ('%d/%m/%Y', '%Y-%m-%d'):
                return datetime.combine(parsed.date(), time.min)
            return parsed
        except ValueError:
            continue
    return None


def _format_datetime_br(value: datetime | None) -> str:
    if value is None:
        return ''
    return value.strftime('%d/%m/%Y %H:%M:%S')
