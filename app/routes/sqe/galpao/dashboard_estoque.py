from __future__ import annotations

from datetime import date

from flask import jsonify, render_template, request, send_file

from app.db_sqlite import get_conn
from app.routes.logistica.administrativo.lista_mestra import _lookup_audit_map, _resolve_reposicao_dynamic_values
from app.routes import bp, login_required
from app.routes.sqe.galpao import estoque as sqe_estoque
from app.timezone_utils import brasilia_now
from app.services.sqe.galpao.dashboard_estoque import (
    _aging_bucket_label,
    _aging_days,
    _apply_export_filters,
    _apply_filters,
    _build_dashboard_workbook,
    _build_disposal_monthly,
    _build_filter_options,
    _build_origin_breakdown,
    _build_status_ap_breakdown,
    _build_summary,
    _chunked,
    _derive_aging_group,
    _derive_control_brand,
    _derive_monthly_control_group,
    _derive_origin_group,
    _derive_status_ap,
    _derive_validation,
    _format_datetime_br,
    _load_open_pendencias,
    _load_source_map,
    _month_key,
    _normalize_control_model,
    _normalize_lookup_key,
    _normalize_text,
    _pick_latest_timestamp,
    _table_exists,
)
from app.services.sqe.galpao import dashboard_estoque as _servico
from app.common.excel import XLSX_MIMETYPE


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
        mimetype=XLSX_MIMETYPE,
    )


def _collect_dashboard_items(stock_items: list[dict] | None = None) -> list[dict]:
    return _servico._collect_dashboard_items(
        stock_items,
        _load_master_status_map=_load_master_status_map,
        _load_stock_rows=_load_stock_rows)


def _load_exit_rows() -> list[dict]:
    # Read existing history only; dashboard access must not migrate exit tables.
    return _servico._load_exit_rows(sqe_estoque=sqe_estoque)


def _load_stock_rows() -> list[dict]:
    return _servico._load_stock_rows(sqe_estoque=sqe_estoque)


def _load_master_status_map(bqrs: list[object]) -> dict[str, str]:
    return _servico._load_master_status_map(
        bqrs,
        _lookup_audit_map=_lookup_audit_map,
        _resolve_reposicao_dynamic_values=_resolve_reposicao_dynamic_values,
        get_conn=get_conn)
