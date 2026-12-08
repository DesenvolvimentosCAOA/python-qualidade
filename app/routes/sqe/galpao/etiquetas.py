from __future__ import annotations

from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import tempfile

from flask import jsonify, render_template, request, send_file
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from app.routes import bp, login_required
from app.routes.logistica.reclamacoes.id import ensure_id_logistica_tables
from app.routes.sqe.reclamacoes.id import ensure_id_ckd_tables, ensure_id_subpartes_tables
from app.services.sqe.galpao.etiquetas import (
    _build_etiquetas_export_xlsx,
    _extract_preview_range,
    _fetch_source_item,
    _fill_etiqueta_worksheet,
    _list_filtered_items,
    _parse_selection_key,
    _query_available_ids,
    _resolve_preview_boundaries,
    _safe_filename_token,
)
from app import paths
from app.services.sqe.galpao import etiquetas as _servico
from app.services.sqe.galpao.etiquetas import (
    _convert_xlsm_bytes_to_pdf_bytes,
)
from app.common.excel import XLSX_MIMETYPE
from app.web import json_error


ETIQUETA_TEMPLATE_PATH = paths.ETIQUETA_TEMPLATE
def _build_etiqueta_xlsm(item: dict) -> BytesIO:
    return _servico._build_etiqueta_xlsm(item, ETIQUETA_TEMPLATE_PATH=ETIQUETA_TEMPLATE_PATH)


@bp.route('/sqe/galpao/etiquetas')
@login_required
def sq_galpao_etiquetas():
    ensure_id_ckd_tables()
    ensure_id_subpartes_tables()
    ensure_id_logistica_tables()
    return render_template('sqe/galpao/etiquetas.html', system_name='sqe')


@bp.get('/sqe/galpao/etiquetas/ids')
@login_required
def sq_galpao_etiquetas_ids():
    try:
        ensure_id_ckd_tables()
        ensure_id_subpartes_tables()
        ensure_id_logistica_tables()
        return jsonify({'ok': True, **_query_available_ids(request.args)})
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/etiquetas/export')
@login_required
def sq_galpao_etiquetas_export():
    try:
        ensure_id_ckd_tables()
        ensure_id_subpartes_tables()
        ensure_id_logistica_tables()
        filtered_items = _list_filtered_items(request.args)
        output = _build_etiquetas_export_xlsx(filtered_items)
        return send_file(
            output,
            as_attachment=True,
            download_name='Etiquetas_todos_itens.xlsx',
            mimetype=XLSX_MIMETYPE,
        )
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/etiquetas/preview')
@login_required
def sq_galpao_etiquetas_preview():
    payload = request.get_json(silent=True) or request.form.to_dict()
    selection_key = payload.get('selection_key')
    workbook = None
    try:
        source_system, source_table, source_row_id = _parse_selection_key(selection_key)
        item = _fetch_source_item(source_system, source_table, source_row_id)

        if not ETIQUETA_TEMPLATE_PATH.exists():
            raise ValueError(f'Arquivo de etiqueta nao encontrado: {ETIQUETA_TEMPLATE_PATH}')

        workbook = load_workbook(filename=str(ETIQUETA_TEMPLATE_PATH), keep_vba=True)
        worksheet = workbook.active
        _fill_etiqueta_worksheet(worksheet, item)
        min_col, min_row, max_col, max_row = _resolve_preview_boundaries(worksheet)
        grid = _extract_preview_range(worksheet, min_col=min_col, min_row=min_row, max_col=max_col, max_row=max_row)
        columns = [get_column_letter(idx) for idx in range(min_col, max_col + 1)]
        row_labels = list(range(min_row, max_row + 1))

        return jsonify(
            {
                'ok': True,
                'item': item,
                'preview': {
                    'range': f'{get_column_letter(min_col)}{min_row}:{get_column_letter(max_col)}{max_row}',
                    'columns': columns,
                    'row_labels': row_labels,
                    'rows': grid,
                },
            }
        )
    except Exception as exc:
        return json_error(exc)
    finally:
        if workbook is not None:
            try:
                workbook.close()
            except Exception:
                pass


@bp.post('/sqe/galpao/etiquetas/preview-pdf')
@login_required
def sq_galpao_etiquetas_preview_pdf():
    payload = request.get_json(silent=True) or request.form.to_dict()
    selection_key = payload.get('selection_key')
    try:
        source_system, source_table, source_row_id = _parse_selection_key(selection_key)
        item = _fetch_source_item(source_system, source_table, source_row_id)
        xlsm_output = _build_etiqueta_xlsm(item)
        pdf_bytes = _convert_xlsm_bytes_to_pdf_bytes(xlsm_output.getvalue())

        bqr_token = _safe_filename_token(item.get('bqr') or f"ID_{item.get('source_id') or source_row_id}")
        return send_file(
            BytesIO(pdf_bytes),
            as_attachment=False,
            download_name=f'EtiquetaG6_{bqr_token}.pdf',
            mimetype='application/pdf',
        )
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/etiquetas/print')
@login_required
def sq_galpao_etiquetas_print():
    payload = request.get_json(silent=True) or request.form.to_dict()
    selection_key = payload.get('selection_key')
    try:
        source_system, source_table, source_row_id = _parse_selection_key(selection_key)
        item = _fetch_source_item(source_system, source_table, source_row_id)
        output = _build_etiqueta_xlsm(item)
        bqr_token = _safe_filename_token(item.get('bqr') or f"ID_{item.get('source_id') or source_row_id}")
        return send_file(
            output,
            as_attachment=True,
            download_name=f'EtiquetaG6_{bqr_token}.xlsm',
            mimetype='application/vnd.ms-excel.sheet.macroEnabled.12',
        )
    except Exception as exc:
        return json_error(exc)
