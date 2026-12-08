from __future__ import annotations

from datetime import date

from flask import jsonify, render_template, request

from app.routes.logistica.administrativo.lista_mestra import (
    _lookup_audit_map,
    _resolve_reposicao_dynamic_values,
)
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now
from app.services.sqe.dashboard_relatorios import (
    _apply_master_filters,
    _attach_master_emission_status,
    _attach_report_status,
    _build_charts,
    _build_filter_options,
    _build_summary,
    _build_table_items,
    _clean,
    _load_master_reposicao_items,
    _load_report_items,
    _normalize_approval,
)
from app.services.sqe import dashboard_relatorios as _servico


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


def _apply_master_dynamic_values(items: list[dict]) -> list[dict]:
    return _servico._apply_master_dynamic_values(
        items,
        _lookup_audit_map=_lookup_audit_map,
        _resolve_reposicao_dynamic_values=_resolve_reposicao_dynamic_values)
