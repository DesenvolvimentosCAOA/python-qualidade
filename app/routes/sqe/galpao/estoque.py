from __future__ import annotations

import os
from datetime import date
from io import BytesIO

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook, load_workbook

from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.routes.logistica.administrativo.lista_mestra import _lookup_audit_map, _resolve_reposicao_dynamic_values
from app.common.text import normalize_text as _normalize_text
from app.schema import schema_sqe_galpao as _schema_sqe_galpao
from app.services.sqe.galpao.estoque import (
    BRAND_FILTERS,
    ORIGIN_FILTERS,
    SAIDAS_TABLE_NAME,
    STATUS_ATIVO,
    STATUS_CANCELADO,
    TABLE_NAME,
    _aging_bucket,
    _apply_aging,
    _apply_item_status,
    _approval_key,
    _build_status_map,
    _build_summary,
    _count_by,
    _matches_filtered_status,
    _normalize_bqr_key,
    _normalize_filter_key,
    _normalize_header,
    _normalize_integer,
    _normalize_item_status,
    _normalize_lookup_key,
    _sanitize_payload,
    _sort_items,
    _table_columns,
    _table_exists,
    _today,
    _upsert_row,
    next_stock_id,
)
from app.services.sqe.galpao import estoque as _servico
from app.services.sqe.galpao.estoque import (
    AGING_FILTERS,
    APPROVAL_FILTERS,
    HEADER_ALIASES,
    LIST_COLUMNS,
    SORT_OPTIONS,
)
from app.common.excel import XLSX_MIMETYPE
from app.web import json_error


EXPORT_HEADERS = {
    'id': 'ID',
    'bqr': 'BQR',
    'approval_status_label': 'Valida\u00e7\u00e3o BQR',
    'modelo_versao': 'Modelo/Vers\u00e3o',
    'part_number': 'Part Number',
    'part_name': 'Part Name',
    'qtde': 'Qtde',
    'tipo': 'Tipo',
    'coletado': 'Coletado',
    'data_coleta': 'Data Coleta',
    'endereco': 'Endereco',
    'obs_transferencia': 'Obs Transferencia',
}
EXPORT_COLUMNS = (
    'id', 'bqr', 'approval_status_label', 'modelo_versao',
    *LIST_COLUMNS[2:],
)
def _get_conn():
    conn = get_conn('sqe')
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def _build_reposicao_context_map(cur, bqrs: list[object]) -> dict[str, dict]:
    return _servico._build_reposicao_context_map(
        cur,
        bqrs,
        _lookup_audit_map=_lookup_audit_map,
        _resolve_reposicao_dynamic_values=_resolve_reposicao_dynamic_values,
        get_conn=get_conn)


def _build_vehicle_context_map(bqrs: list[object]) -> dict[str, str]:
    return _servico._build_vehicle_context_map(bqrs, get_conn=get_conn)


def ensure_bd_galpao_estoque_table() -> None:
    # DDL em app/schema/schema_sqe_galpao.py
    _schema_sqe_galpao.ensure_galpao_estoque(connect=_get_conn)


def _require_admin_json():
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return json_error('Apenas Administrador pode usar esta ferramenta.', 403)


_next_available_id = next_stock_id


def save_galpao_estoque_item(payload: dict | None = None, row_id: int | None = None) -> dict:
    return _servico.save_galpao_estoque_item(
        payload,
        row_id,
        _get_conn=_get_conn,
        _next_available_id=_next_available_id,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table)


def _query_rows(args, paginate: bool = True) -> dict:
    return _servico._query_rows(
        args,
        paginate,
        _build_reposicao_context_map=_build_reposicao_context_map,
        _build_vehicle_context_map=_build_vehicle_context_map,
        _get_conn=_get_conn,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table)


def _parse_import_workbook(file_storage) -> dict:
    return _servico._parse_import_workbook(
        file_storage,
        _get_conn=_get_conn,
        _next_available_id=_next_available_id,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table)


def _export_workbook(args):
    result = _query_rows(args, paginate=False)
    rows = result['items']

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Galpao Estoque'
    worksheet.append([EXPORT_HEADERS[column] for column in EXPORT_COLUMNS])
    for row in rows:
        worksheet.append([row.get(column) for column in EXPORT_COLUMNS])

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name='bd_galpao_estoque_filtrado.xlsx' if any(
            _normalize_text(args.get(key)) for key in ('q', 'marca', 'origem', 'status_bqr', 'aging', 'aprovacao')
        ) else 'bd_galpao_estoque_todos.xlsx',
        mimetype=XLSX_MIMETYPE,
    )


@bp.route('/sqe/galpao/estoque')
@login_required
def sq_galpao_estoque():
    ensure_bd_galpao_estoque_table()
    profile, _perms = get_profile_and_permissions()
    is_admin = bool(profile.get('is_admin'))
    return render_template(
        'sqe/galpao/estoque.html',
        system_name='sqe',
        aging_filters=AGING_FILTERS,
        approval_filters=APPROVAL_FILTERS,
        is_admin=is_admin,
        bi_copy_token=(os.environ.get('QAPP_BI_TOKEN') or '').strip() if is_admin else '',
    )


@bp.get('/sqe/galpao/estoque/data')
@login_required
def sq_galpao_estoque_data():
    return jsonify({'ok': True, **_query_rows(request.args)})


@bp.get('/sqe/galpao/estoque/<int:rid>/detail')
@login_required
def sq_galpao_estoque_detail(rid: int):
    ensure_bd_galpao_estoque_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT {", ".join(LIST_COLUMNS)} FROM {TABLE_NAME} WHERE id = ?', (rid,))
        row = cur.fetchone()
        if not row:
            return json_error('ID não encontrado.', 404)
        item = dict(row)
        status_map = _build_status_map(cur, [item.get('bqr')])
        reposicao_context_map = _build_reposicao_context_map(cur, [item.get('bqr')])
        vehicle_context_map = _build_vehicle_context_map([item.get('bqr')])
        enriched = _apply_aging(_apply_item_status(item, status_map, reposicao_context_map, vehicle_context_map), _today())
        enriched['aprovacao_key'] = _approval_key(enriched)
        return jsonify({'ok': True, 'item': enriched})
    finally:
        conn.close()


@bp.post('/sqe/galpao/estoque/add-id')
@login_required
def sq_galpao_estoque_add_id():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    payload = request.get_json(silent=True) or {}
    requested_id = payload.get('id')
    if requested_id not in (None, ''):
        return json_error('O ID do estoque é gerado automaticamente em sequência.')
    try:
        item = save_galpao_estoque_item({})
        return jsonify({'ok': True, 'item': item, 'message': f'ID {int(item.get("id") or 0)} adicionado com sucesso.'})
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/estoque/import')
@login_required
def sq_galpao_estoque_import():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    file_storage = request.files.get('file')
    if not file_storage or not file_storage.filename:
        return json_error('Selecione um arquivo XLSX para importar.')
    try:
        result = _parse_import_workbook(file_storage)
        return jsonify({'ok': True, **result, 'message': 'Importação concluída com sucesso.'})
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/estoque/export')
@login_required
def sq_galpao_estoque_export():
    return _export_workbook(request.args)
