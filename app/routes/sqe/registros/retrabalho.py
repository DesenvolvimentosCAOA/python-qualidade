from io import BytesIO
from math import ceil
from datetime import datetime

from flask import render_template, jsonify, session, request, send_file
from openpyxl import Workbook

from app.routes.sqe.registros.permissoes import is_admin_sessao as _is_admin
from app.routes import bp, login_required
from app.db_sqlite import get_conn, init_sqe
from app.routes.sqe.registros.lancamento import ensure_input_retrabalho_table
from app.routes.sqe.registros.turnos import turno_from_datetime_text
from app.common.dates import parse_date_value as _parse_date_value
from app.common.excel import coerce_excel_date as _coerce_excel_date, coerce_excel_duration as _coerce_excel_duration, coerce_excel_number as _coerce_excel_number, XLSX_MIMETYPE
from app.common.paging import parse_number as _parse_number, parse_page as _parse_page, parse_per_page as _parse_per_page
from app.services.sqe.registros import retrabalho as _servico
from app.services.sqe.registros import retrabalho as _servico_retrabalho
from app.web import responder


EXCEL_DATE_FORMAT = 'dd/mm/yyyy'
EXCEL_DURATION_FORMAT = '[h]:mm:ss'


@bp.route('/sqe/registros/retrabalho')
@login_required
def sq_registros_retrabalho():
    return render_template('sqe/registros/retrabalho.html', system_name='sqe')


@bp.get('/sqe/registros/retrabalho/data')
@login_required
def sq_registros_retrabalho_data():
    try:
        q = request.args.get('q', '').strip()
        predio = request.args.get('predio', '').strip()
        page = _parse_page(request.args.get('page'))
        per_page = _parse_per_page(request.args.get('per_page'))
        sort_seq = _normalize_sort_value(request.args.get('sort_seq'), {'none', 'asc', 'desc'}, 'none')
        sort_data = _normalize_sort_value(request.args.get('sort_data'), {'none', 'newest', 'oldest'}, 'newest')
        sort_qtd = _normalize_sort_value(request.args.get('sort_qtd'), {'none', 'desc'}, 'none')
        return jsonify(
            _fetch_retrabalho(
                q=q,
                predio=predio,
                page=page,
                per_page=per_page,
                sort_seq=sort_seq,
                sort_data=sort_data,
                sort_qtd=sort_qtd,
                include_pagination=True,
            )
        )
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/registros/retrabalho/export')
@login_required
def sq_registros_retrabalho_export():
    corpo, status = _servico_retrabalho.retrabalho_export(
        args=request.args,
        EXCEL_DATE_FORMAT=EXCEL_DATE_FORMAT,
        EXCEL_DURATION_FORMAT=EXCEL_DURATION_FORMAT,
        _fetch_retrabalho=_fetch_retrabalho,
        _normalize_sort_value=_normalize_sort_value)
    return send_file(**corpo) if status == 200 else responder(corpo, status)


@bp.delete('/sqe/registros/retrabalho/<int:row_id>')
@login_required
def sq_registros_retrabalho_delete(row_id: int):
    if not _is_admin():
        return jsonify({'ok': False, 'error': 'Acesso negado'}), 403
    corpo, status = _servico_retrabalho.retrabalho_delete(
        row_id,
        ensure_input_retrabalho_table=ensure_input_retrabalho_table,
        get_conn=get_conn)
    return responder(corpo, status)


def _normalize_sort_value(raw_value, allowed: set[str], default: str) -> str:
    value = str(raw_value or '').strip().lower()
    return value if value in allowed else default


def _fetch_retrabalho(
    q: str = '',
    predio: str = '',
    page: int = 1,
    per_page: int = 20,
    sort_seq: str = 'none',
    sort_data: str = 'newest',
    sort_qtd: str = 'none',
    include_pagination: bool = True,
):
    return _servico._fetch_retrabalho(
        q,
        predio,
        page,
        per_page,
        sort_seq,
        sort_data,
        sort_qtd,
        include_pagination,
        ensure_input_retrabalho_table=ensure_input_retrabalho_table,
        get_conn=get_conn,
        turno_from_datetime_text=turno_from_datetime_text)
