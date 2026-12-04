from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
import unicodedata

from flask import jsonify, render_template, request

from app.db_sqlite import get_conn
from app.dms_status import normalize_dms_status
from app.routes.logistica.administrativo.lista_mestra import (
    _lookup_audit_map,
    _resolve_reposicao_dynamic_values,
)
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now


REPORT_STATUS_ORDER = ['Enviado', 'Gerado', 'Não Gerado', 'Para Enviar']
STATUS_DMS_ORDER = ['PARA ENVIAR', 'ENVIADO', 'Agreed', 'Return', 'Reject', 'Rejected', 'Returned', 'CANCELADO', 'N/A']
BRAND_ORDER = ['Changan', 'Chery']


@bp.get('/sqe/dashboards/acompanhamento-relatorios')
@login_required
def sq_dashboards_acompanhamento_relatorios():
    return render_template(
        'dashboards/sqe/acompanhamento_relatorios.html',
        system_name='dashboards',
    )


@bp.get('/sqe/dashboards/acompanhamento-relatorios/data')
@login_required
def sq_dashboards_acompanhamento_relatorios_data():
    now = brasilia_now()
    filters = {
        'period': _clean(request.args.get('period')) or 'all',
        'tipo': _clean(request.args.get('tipo')),
        'part_number': _clean(request.args.get('part_number')),
        'marca': _clean(request.args.get('marca')),
        'report_status': _clean(request.args.get('report_status')),
        'approval_status': _clean(request.args.get('approval_status')),
        'month': _clean(request.args.get('month')),
        'reference_date': _clean(request.args.get('reference_date')),
        'search': _clean(request.args.get('search')),
    }
    master_items = _apply_master_dynamic_values(_load_master_reposicao_items())
    report_items = _attach_report_status(_load_report_items())
    master_items = _attach_master_emission_status(master_items, report_items)
    visible_master = _apply_master_filters(master_items, filters, now)

    return jsonify({
        'ok': True,
        'generated_at': now.strftime('%d/%m/%Y %H:%M:%S'),
        'summary': _build_summary(visible_master, filters, now),
        'charts': _build_charts(visible_master, filters, now),
        'filters': _build_filter_options(master_items),
        'items': _build_table_items(visible_master),
        'active_filters': filters,
    })


def _load_report_items() -> list[dict]:
    items: list[dict] = []
    # Only active reports may enrich BQRs already present in the master table.
    for table, archived in (('id_ckd', False),):
        if not _table_exists(table):
            continue
        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT id, id_ano, bqr, tipo_id, data, emitted_at, marca, modelo, part_number,
                       part_name, qtde, grupo_falha, modo_falha, status_registro
                  FROM {table}
                """
            )
            for row in cur.fetchall() or []:
                items.append({
                    'id': int(row['id'] or 0),
                    'id_ano': _clean(row['id_ano']),
                    'bqr': _clean(row['bqr']),
                    'tipo': _clean(row['tipo_id']) or 'FULL PART',
                    'data': _clean(row['data']),
                    'date': _parse_date(row['emitted_at']) or _parse_date(row['data']),
                    'marca': _clean(row['marca']),
                    'modelo': _clean(row['modelo']),
                    'part_number': _clean(row['part_number']),
                    'part_name': _clean(row['part_name']),
                    'qtde': _to_int(row['qtde']),
                    'grupo_falha': _clean(row['grupo_falha']),
                    'modo_falha': _clean(row['modo_falha']),
                    'status_registro': _clean(row['status_registro']) or 'ATIVO',
                    'archived': archived,
                })
        finally:
            conn.close()
    return items


def _load_subpart_items() -> list[dict]:
    items: list[dict] = []
    for table, archived in (('id_subpartes', False), ('id_subpartes_arquivo', True)):
        if not _table_exists(table):
            continue
        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT id, BQR, [Part number], [Part Name], Modelo, [Sub Number],
                       [Sub Name], Qtd_Subparte, Data, Marca, status_registro, emitted_at
                  FROM {table}
                """
            )
            for row in cur.fetchall() or []:
                items.append({
                    'id': int(row['id'] or 0),
                    'bqr': _clean(row['BQR']),
                    'part_number': _clean(row['Part number']),
                    'part_name': _clean(row['Part Name']),
                    'modelo': _clean(row['Modelo']),
                    'sub_number': _clean(row['Sub Number']),
                    'sub_name': _clean(row['Sub Name']),
                    'qtde': _to_int(row['Qtd_Subparte']),
                    'data': _clean(row['Data']),
                    'date': _parse_date(row['emitted_at']) or _parse_date(row['Data']),
                    'marca': _clean(row['Marca']),
                    'status_registro': _clean(row['status_registro']) or 'ATIVO',
                    'archived': archived,
                })
        finally:
            conn.close()
    return items


def _load_master_reposicao_items() -> list[dict]:
    items: list[dict] = []
    for table, archived in (('bd_sqe_lm_reposicao', False),):
        if not _table_exists(table):
            continue
        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT row_ID, BQR, Marca, Tipo, [Part Number], [Part Name], Qtde,
                       DMS, [Status DMS], Feedback
                  FROM {table}
                """
            )
            for row in cur.fetchall() or []:
                items.append({
                    'row_id': int(row['row_ID'] or 0),
                    'bqr': _clean(row['BQR']),
                    'marca': _clean(row['Marca']),
                    'tipo': _clean(row['Tipo']) or 'FULL PART',
                    'part_number': _clean(row['Part Number']),
                    'part_name': _clean(row['Part Name']),
                    'qtde': _to_int(row['Qtde']),
                    'dms': _clean(row['DMS']),
                    'status_dms': _clean(row['Status DMS']) or 'Sem Status DMS',
                    'approval_status': _normalize_approval(row['Status DMS'] or row['Feedback']),
                    'feedback': _clean(row['Feedback']),
                    'archived': archived,
                })
        finally:
            conn.close()
    return items


def _apply_master_dynamic_values(items: list[dict]) -> list[dict]:
    if not items:
        return items
    audit_map = _lookup_audit_map([item.get('dms') for item in items])
    for item in items:
        dynamic = _resolve_reposicao_dynamic_values(item.get('dms'), audit_map)
        item['status_dms'] = dynamic.get('status_dms') or item.get('status_dms') or 'Sem Status DMS'
        item['feedback'] = dynamic.get('feedback') or item.get('feedback') or ''
        item['approval_status'] = _normalize_approval(item.get('status_dms'))
    return items


def _attach_report_status(items: list[dict]) -> list[dict]:
    if not items or not _table_exists('relatorios_status'):
        for item in items:
            item.update({'report_status': 'Não Gerado', 'generated': False, 'downloaded': False})
        return items

    active_ids = [item['id'] for item in items if not item.get('archived') and item.get('id')]
    status_map: dict[int, dict] = {}
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        for chunk in _chunks(active_ids, 500):
            placeholders = ','.join('?' for _ in chunk)
            cur.execute(
                f"""
                SELECT rid, generated_count, downloaded_count, generated_at, downloaded_at
                  FROM relatorios_status
                 WHERE rid IN ({placeholders})
                """,
                chunk,
            )
            for row in cur.fetchall() or []:
                status_map[int(row['rid'])] = dict(row)
    finally:
        conn.close()

    for item in items:
        status = status_map.get(item['id']) if not item.get('archived') else None
        generated = bool(status and int(status.get('generated_count') or 0) > 0)
        downloaded = bool(status and int(status.get('downloaded_count') or 0) > 0)
        if downloaded:
            report_status = 'Enviado'
        elif generated:
            report_status = 'Gerado'
        else:
            report_status = 'Não Gerado'
        item.update({
            'report_status': report_status,
            'generated': generated,
            'downloaded': downloaded,
            'generated_at': _clean(status.get('generated_at') if status else ''),
            'downloaded_at': _clean(status.get('downloaded_at') if status else ''),
        })
    return items


def _attach_master_emission_status(master_items: list[dict], report_items: list[dict]) -> list[dict]:
    report_by_bqr = {}
    for item in report_items:
        key = _key(item.get('bqr'))
        if not key:
            continue
        current = report_by_bqr.get(key)
        if not current or _report_status_rank(item.get('report_status')) > _report_status_rank(current.get('report_status')):
            report_by_bqr[key] = item

    for item in master_items:
        report = report_by_bqr.get(_key(item.get('bqr')))
        is_cancelled = _ascii_key(item.get('status_dms')) == 'CANCELADO'
        if not report or is_cancelled:
            item.update({
                'report_id': None,
                'report_status': 'Cancelado' if is_cancelled else 'Para Enviar',
                'generated': False,
                'downloaded': False,
                'generated_at': '',
                'downloaded_at': '',
                'date': None,
                'data': '',
                'modo_falha': '',
                'grupo_falha': '',
                'modelo': '',
            })
            continue
        item.update({
            'report_id': report.get('id'),
            'report_status': report.get('report_status') or 'Não Gerado',
            'generated': bool(report.get('generated')),
            'downloaded': bool(report.get('downloaded')),
            'generated_at': report.get('generated_at') or '',
            'downloaded_at': report.get('downloaded_at') or '',
            'report_date': report.get('date'),
            'date': report.get('date'),
            'data': report.get('data') or '',
            'modo_falha': report.get('modo_falha') or '',
            'grupo_falha': report.get('grupo_falha') or '',
            'modelo': report.get('modelo') or '',
        })
    return master_items


def _report_status_rank(status: str) -> int:
    normalized = _ascii_key(status)
    if normalized == 'CANCELADO':
        return 5
    if normalized == 'ENVIADO':
        return 4
    if normalized == 'GERADO':
        return 3
    if normalized == 'NAO GERADO':
        return 2
    if normalized == 'PARA ENVIAR':
        return 1
    return 0


def _attach_master_status(report_items: list[dict], master_items: list[dict]) -> list[dict]:
    master_by_bqr = {}
    for item in master_items:
        key = _key(item.get('bqr'))
        if key and key not in master_by_bqr:
            master_by_bqr[key] = item
    for item in report_items:
        master = master_by_bqr.get(_key(item.get('bqr')), {})
        item['approval_status'] = master.get('approval_status') or 'Sem status'
        item['status_dms'] = master.get('status_dms') or 'Sem Status DMS'
        item['dms'] = master.get('dms') or ''
    return report_items


def _apply_filters(items: list[dict], filters: dict, now: datetime) -> list[dict]:
    start_date = _period_start(filters.get('period'), now)
    month = filters.get('month') or ''
    result = []
    for item in items:
        item_date = item.get('date')
        if start_date and (not item_date or item_date.date() < start_date):
            continue
        if month and (not item_date or item_date.strftime('%Y-%m') != month):
            continue
        if filters.get('tipo') and _key(item.get('tipo')) != _key(filters.get('tipo')):
            continue
        if filters.get('part_number') and filters.get('part_number').lower() not in item.get('part_number', '').lower():
            continue
        if filters.get('marca') and _normalize_brand(item.get('marca')) != _normalize_brand(filters.get('marca')):
            continue
        if filters.get('report_status') and item.get('report_status') != filters.get('report_status'):
            continue
        if filters.get('approval_status') and item.get('status_dms') != filters.get('approval_status'):
            continue
        if filters.get('search') and not _matches_search(item, filters.get('search')):
            continue
        result.append(item)
    return result


def _apply_sub_filters(items: list[dict], filters: dict, now: datetime) -> list[dict]:
    start_date = _period_start(filters.get('period'), now)
    month = filters.get('month') or ''
    result = []
    for item in items:
        item_date = item.get('date')
        if start_date and (not item_date or item_date.date() < start_date):
            continue
        if month and (not item_date or item_date.strftime('%Y-%m') != month):
            continue
        if filters.get('part_number') and filters.get('part_number').lower() not in item.get('part_number', '').lower():
            continue
        if filters.get('marca') and _normalize_brand(item.get('marca')) != _normalize_brand(filters.get('marca')):
            continue
        if filters.get('search') and not _matches_search(item, filters.get('search')):
            continue
        result.append(item)
    return result


def _apply_master_filters(items: list[dict], filters: dict, now: datetime) -> list[dict]:
    start_date = _period_start(filters.get('period'), now)
    month = filters.get('month') or ''
    result = []
    for item in items:
        item_date = item.get('date')
        if start_date and (not item_date or item_date.date() < start_date):
            continue
        if month and (not item_date or item_date.strftime('%Y-%m') != month):
            continue
        if filters.get('tipo') and _key(item.get('tipo')) != _key(filters.get('tipo')):
            continue
        if filters.get('part_number') and filters.get('part_number').lower() not in item.get('part_number', '').lower():
            continue
        if filters.get('marca') and _normalize_brand(item.get('marca')) != _normalize_brand(filters.get('marca')):
            continue
        if filters.get('approval_status') and item.get('status_dms') != filters.get('approval_status'):
            continue
        if filters.get('report_status') and item.get('report_status') != filters.get('report_status'):
            continue
        if filters.get('search') and not _matches_search(item, filters.get('search')):
            continue
        result.append(item)
    return result


def _build_summary(master: list[dict], filters: dict, now: datetime) -> dict:
    reference = _parse_date(filters.get('reference_date')) or now
    week_end = reference.date()
    week_start = week_end - timedelta(days=7)
    bqrs = _master_by_bqr(master)
    total_bqrs = len(bqrs)
    generated = sum(
        1 for item in bqrs.values()
        if _ascii_key(item.get('report_status')) in {'GERADO', 'ENVIADO'}
    )
    sent = sum(
        1 for item in bqrs.values()
        if _ascii_key(item.get('report_status')) == 'ENVIADO'
    )
    to_submit = sum(
        1 for item in bqrs.values()
        if _ascii_key(item.get('report_status')) in {'NAO GERADO', 'PARA ENVIAR'}
    )
    total_parts = sum(max(0, _to_int(item.get('qtde'))) for item in master)
    week_parts = sum(
        max(0, _to_int(item.get('qtde')))
        for item in master
        if item.get('date') and week_start <= item['date'].date() <= week_end
    )
    pending_approval = sum(
        1 for item in bqrs.values()
        if item.get('approval_status') == 'Waiting Evaluation'
    )
    brand_counts = Counter(_normalize_brand(item.get('marca')) for item in bqrs.values())
    return {
        'ids_emitidos': total_bqrs,
        'relatorios_gerados': generated,
        'relatorios_enviados': sent,
        'relatorios_para_enviar': to_submit,
        'pecas_solicitadas': total_parts,
        'pecas_semana': week_parts,
        'pecas_lista_mestra': total_parts,
        'pendencias_fornecedor': pending_approval,
        'taxa_geracao': round((generated / total_bqrs * 100), 1) if total_bqrs else 0,
        'bqrs_changan': brand_counts.get('Changan', 0),
        'bqrs_chery': brand_counts.get('Chery', 0),
    }


def _build_charts(master: list[dict], filters: dict, now: datetime) -> dict:
    return {
        'master_bqrs_by_brand': _master_brand_summary(master, 'bqrs'),
        'master_parts_by_brand': _master_brand_summary(master, 'pecas'),
        'report_status': _master_report_status_counts(master),
        'status_dms': _ordered_counts(Counter(item.get('status_dms') or 'Sem Status DMS' for item in master), STATUS_DMS_ORDER),
        'supplier_approval_rate': _supplier_approval_rate_by_month(master),
        'failure_modes': _top_counter(master, 'modo_falha', None, limit=10),
        'part_types': _ordered_counts(Counter(item.get('tipo') or 'FULL PART' for item in master), []),
        'weekly_requested': _parts_requested_window(master, filters, now),
    }


def _build_table_items(master: list[dict]) -> list[dict]:
    master_sorted = sorted(master, key=lambda item: int(item.get('row_id') or 0), reverse=True)
    table = []
    for item in master_sorted:
        table.append({
            'id': item.get('row_id'),
            'id_ano': item.get('row_id'),
            'bqr': item.get('bqr'),
            'marca': item.get('marca'),
            'tipo': item.get('tipo'),
            'part_number': item.get('part_number'),
            'part_name': item.get('part_name'),
            'qtde': item.get('qtde'),
            'dms': item.get('dms'),
            'report_id': item.get('report_id'),
            'report_status': item.get('report_status') or 'Para Enviar',
            'generated': bool(item.get('generated')),
            'downloaded': bool(item.get('downloaded')),
            'approval_status': item.get('approval_status'),
            'status_dms': item.get('status_dms'),
            'feedback': item.get('feedback'),
            'source': 'bd_sqe_lm_reposicao',
        })
    return table


def _master_report_status_counts(master: list[dict]) -> list[dict]:
    by_bqr = {}
    for item in master:
        key = _key(item.get('bqr')) or f"ROW:{item.get('row_id')}"
        status = item.get('report_status') or 'Para Enviar'
        current = by_bqr.get(key)
        if not current or _report_status_rank(status) > _report_status_rank(current):
            by_bqr[key] = status
    return _ordered_counts(Counter(by_bqr.values()), REPORT_STATUS_ORDER)


def _supplier_approval_rate_by_month(master: list[dict]) -> list[dict]:
    buckets = defaultdict(dict)
    for item in master:
        if _ascii_key(item.get('report_status')) != 'ENVIADO':
            continue
        sent_date = _parse_date(item.get('downloaded_at')) or item.get('report_date')
        if not isinstance(sent_date, datetime):
            continue
        bqr_key = _key(item.get('bqr')) or f"ROW:{item.get('row_id')}"
        month_key = sent_date.strftime('%Y-%m')
        current = buckets[month_key].get(bqr_key)
        is_agreed = _ascii_key(item.get('status_dms')) == 'AGREED'
        if not current:
            buckets[month_key][bqr_key] = {'sent': True, 'agreed': is_agreed}
        else:
            current['agreed'] = bool(current.get('agreed')) or is_agreed

    rows = []
    for month_key, bqrs in sorted(buckets.items())[-12:]:
        sent_total = len(bqrs)
        agreed_total = sum(1 for item in bqrs.values() if item.get('agreed'))
        rows.append({
            'month': month_key,
            'label': _month_label(month_key),
            'sent': sent_total,
            'agreed': agreed_total,
            'rate': round((agreed_total / sent_total * 100), 1) if sent_total else 0,
        })
    return rows


def _build_filter_options(master: list[dict]) -> dict:
    months = sorted({
        item['date'].strftime('%Y-%m')
        for item in master
        if item.get('date')
    }, reverse=True)
    return {
        'tipos': sorted({item.get('tipo') for item in master if item.get('tipo')}),
        'marcas': _ordered_filter_values({_normalize_brand(item.get('marca')) for item in master if item.get('marca')}, BRAND_ORDER),
        'report_statuses': _ordered_filter_values(
            {item.get('report_status') for item in master if item.get('report_status')},
            REPORT_STATUS_ORDER,
        ),
        'approval_statuses': _ordered_filter_values({item.get('status_dms') for item in master if item.get('status_dms')}, STATUS_DMS_ORDER),
        'months': months,
    }


def _master_by_bqr(items: list[dict]) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for item in items:
        key = _key(item.get('bqr')) or f"ROW:{item.get('row_id')}"
        current = result.get(key)
        if not current or _report_status_rank(item.get('report_status')) > _report_status_rank(current.get('report_status')):
            result[key] = item
    return result


def _series_by_month(items: list[dict]) -> list[dict]:
    buckets = defaultdict(lambda: {'ids': 0, 'pecas': 0})
    for item in items:
        if not item.get('date'):
            continue
        key = item['date'].strftime('%Y-%m')
        buckets[key]['ids'] += 1
        buckets[key]['pecas'] += _to_int(item.get('qtde'))
    return [
        {'month': key, 'label': _month_label(key), 'ids': value['ids'], 'pecas': value['pecas']}
        for key, value in sorted(buckets.items())[-12:]
    ]


def _master_brand_summary(items: list[dict], metric: str) -> list[dict]:
    buckets = defaultdict(lambda: {'bqrs': set(), 'pecas': 0})
    for item in items:
        brand = _normalize_brand(item.get('marca'))
        bucket = buckets[brand]
        bqr = _key(item.get('bqr'))
        if bqr:
            bucket['bqrs'].add(bqr)
        bucket['pecas'] += max(0, _to_int(item.get('qtde')))

    labels = BRAND_ORDER + sorted(label for label in buckets if label not in BRAND_ORDER)
    rows = []
    for label in labels:
        bucket = buckets.get(label)
        if not bucket:
            continue
        value = len(bucket['bqrs']) if metric == 'bqrs' else bucket['pecas']
        rows.append({'label': label, 'value': value})
    return rows


def _series_by_week(items: list[dict]) -> list[dict]:
    buckets = defaultdict(int)
    for item in items:
        if not item.get('date'):
            continue
        year, week, _weekday = item['date'].isocalendar()
        buckets[f'{year}-W{week:02d}'] += _to_int(item.get('qtde'))
    return [
        {'week': key, 'label': key.replace('-W', ' Sem '), 'pecas': value}
        for key, value in sorted(buckets.items())[-12:]
    ]


def _parts_requested_window(items: list[dict], filters: dict, now: datetime) -> list[dict]:
    reference = _parse_date(filters.get('reference_date')) or now
    end_day = reference.date()
    start_day = end_day - timedelta(days=7)
    counter = Counter()
    for item in items:
        item_date = item.get('date')
        if not item_date:
            continue
        item_day = item_date.date()
        if start_day <= item_day <= end_day:
            label = _clean(item.get('part_name')) or _clean(item.get('part_number')) or 'Sem informação'
            counter[label] += max(0, _to_int(item.get('qtde')))
    return [{'label': label, 'value': value} for label, value in counter.most_common(15)]


def _top_counter(items: list[dict], label_key: str, value_key: str | None, limit: int) -> list[dict]:
    counter = Counter()
    for item in items:
        label = _clean(item.get(label_key)) or 'Sem informacao'
        counter[label] += _to_int(item.get(value_key)) if value_key else 1
    return [{'label': label, 'value': value} for label, value in counter.most_common(limit)]


def _ordered_counts(counter: Counter, order: list[str]) -> list[dict]:
    labels = list(order) + sorted(label for label in counter if label not in order)
    return [{'label': label, 'value': counter.get(label, 0)} for label in labels if counter.get(label, 0)]


def _ordered_filter_values(values: set[str], order: list[str]) -> list[str]:
    clean_values = {_clean(value) for value in values if _clean(value)}
    ordered = [value for value in order if value in clean_values]
    ordered.extend(sorted(value for value in clean_values if value not in order))
    return ordered


def _table_exists(table_name: str) -> bool:
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1", (table_name,))
        return bool(cur.fetchone())
    finally:
        conn.close()


def _period_start(period: str, now: datetime) -> date | None:
    period = _clean(period).lower()
    today = now.date()
    if period == 'today':
        return today
    if period == 'week':
        return today - timedelta(days=7)
    if period == 'month':
        return today.replace(day=1)
    if period == 'last30':
        return today - timedelta(days=30)
    if period == 'year':
        return today.replace(month=1, day=1)
    if period == 'all':
        return None
    return today - timedelta(days=365)


def _parse_date(value) -> datetime | None:
    raw = _clean(value)
    if not raw:
        return None
    for fmt in ('%Y-%m-%dT%H:%M:%S.%f%z', '%Y-%m-%dT%H:%M:%S%z', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%d/%m/%Y %H:%M:%S', '%d/%m/%Y'):
        try:
            parsed = datetime.strptime(raw, fmt)
            return parsed.replace(tzinfo=None)
        except Exception:
            continue
    try:
        return datetime.fromisoformat(raw.replace('Z', '+00:00')).replace(tzinfo=None)
    except Exception:
        return None


def _normalize_approval(value) -> str:
    raw = normalize_dms_status(_clean(value))
    if not raw:
        return 'Waiting Evaluation'
    upper = raw.upper()
    if 'AGREED' in upper or 'APROV' in upper:
        return 'Agreed'
    if 'REJECT' in upper or 'REPROV' in upper:
        return 'Rejected'
    if 'RETURN' in upper or 'RETORN' in upper:
        return 'Returned'
    if 'WAIT' in upper or 'EVAL' in upper or 'AVALIA' in upper:
        return 'Waiting Evaluation'
    return raw


def _normalize_brand(value) -> str:
    raw = _clean(value)
    upper = raw.upper()
    if 'CHANGAN' in upper:
        return 'Changan'
    if 'CHERY' in upper:
        return 'Chery'
    return raw or 'Sem marca'


def _matches_search(item: dict, query: str) -> bool:
    q = _clean(query).lower()
    if not q:
        return True
    return any(q in _clean(item.get(key)).lower() for key in ('bqr', 'part_number', 'part_name', 'modo_falha', 'dms', 'status_dms', 'approval_status'))


def _clean(value) -> str:
    return str(value or '').strip()


def _key(value) -> str:
    return _clean(value).upper()


def _ascii_key(value) -> str:
    text = unicodedata.normalize('NFKD', _clean(value))
    return ''.join(char for char in text if not unicodedata.combining(char)).upper()


def _to_int(value) -> int:
    try:
        return int(float(str(value or 0).replace(',', '.')))
    except Exception:
        return 0


def _chunks(values: list[int], size: int):
    for index in range(0, len(values), size):
        chunk = values[index:index + size]
        if chunk:
            yield chunk


def _format_date(value: datetime | None) -> str:
    return value.strftime('%d/%m/%Y') if value else ''


def _month_label(value: str) -> str:
    try:
        return datetime.strptime(value, '%Y-%m').strftime('%m/%Y')
    except Exception:
        return value
