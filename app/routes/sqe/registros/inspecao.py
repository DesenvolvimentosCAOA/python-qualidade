from io import BytesIO
from math import ceil
from datetime import datetime

from flask import render_template, jsonify, session, request, send_file
from openpyxl import Workbook

from app.routes import bp, login_required
from app.db_sqlite import get_conn, init_sqe
from app.routes.sqe.registros.lancamento import ensure_input_inspecao_table
from app.routes.sqe.registros.turnos import turno_from_datetime_text


EXCEL_DATE_FORMAT = 'dd/mm/yyyy'
EXCEL_DURATION_FORMAT = '[h]:mm:ss'


@bp.route('/sqe/registros/inspecao')
@login_required
def sq_registros_inspecao():
    return render_template('sqe/registros/inspecao.html', system_name='sqe')


def _is_admin() -> bool:
    return session.get('perfil') == 'Administrador' or session.get('username') == '0000000'


@bp.get('/sqe/registros/inspecao/data')
@login_required
def sq_registros_inspecao_data():
    try:
        q = request.args.get('q', '').strip()
        predio = request.args.get('predio', '').strip()
        page = _parse_page(request.args.get('page'))
        per_page = _parse_per_page(request.args.get('per_page'))
        sort_seq = _normalize_sort_value(request.args.get('sort_seq'), {'none', 'asc', 'desc'}, 'none')
        sort_data = _normalize_sort_value(request.args.get('sort_data'), {'none', 'newest', 'oldest'}, 'newest')
        sort_qtd = _normalize_sort_value(request.args.get('sort_qtd'), {'none', 'desc'}, 'none')
        return jsonify(
            _fetch_inspecao(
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


@bp.get('/sqe/registros/inspecao/export')
@login_required
def sq_registros_inspecao_export():
    try:
        q = request.args.get('q', '').strip()
        predio = request.args.get('predio', '').strip()
        sort_seq = _normalize_sort_value(request.args.get('sort_seq'), {'none', 'asc', 'desc'}, 'none')
        sort_data = _normalize_sort_value(request.args.get('sort_data'), {'none', 'newest', 'oldest'}, 'newest')
        sort_qtd = _normalize_sort_value(request.args.get('sort_qtd'), {'none', 'desc'}, 'none')

        payload = _fetch_inspecao(
            q=q,
            predio=predio,
            page=1,
            per_page=1,
            sort_seq=sort_seq,
            sort_data=sort_data,
            sort_qtd=sort_qtd,
            include_pagination=False,
        )
        items = payload['items']
        wb = Workbook()
        ws = wb.active
        ws.title = 'Inspecao'
        headers = ['Seq', 'ID', 'Data', 'Turno', 'Part Number', 'Peça', 'Modelo', 'Qtd OK', 'Qtd NG', 'Total', 'Tempo', 'Problema', 'Código', 'Colaborador', 'Lote', 'Case', 'Prédio']
        ws.append(headers)
        for row in items:
            excel_date = _coerce_excel_date(row.get('data'))
            excel_qtd_ok = _coerce_excel_number(row.get('qtd_ok'))
            excel_qtd_ng = _coerce_excel_number(row.get('qtd_ng'))
            excel_qtd_total = _coerce_excel_number(row.get('qtd_ttl'))
            excel_tempo = _coerce_excel_duration(row.get('tempo'))
            ws.append([
                row.get('seq'),
                row.get('id'),
                excel_date if excel_date is not None else row.get('data'),
                row.get('turno'),
                row.get('part_number'),
                row.get('part_name'),
                row.get('modelo'),
                excel_qtd_ok if excel_qtd_ok is not None else row.get('qtd_ok'),
                excel_qtd_ng if excel_qtd_ng is not None else row.get('qtd_ng'),
                excel_qtd_total if excel_qtd_total is not None else row.get('qtd_ttl'),
                excel_tempo if excel_tempo is not None else row.get('tempo'),
                row.get('prob'),
                row.get('code'),
                row.get('colaborador'),
                row.get('lote'),
                row.get('lote_case'),
                row.get('predio'),
            ])
            current_row = ws.max_row
            if excel_date is not None:
                ws.cell(row=current_row, column=3).number_format = EXCEL_DATE_FORMAT
            if excel_qtd_ok is not None:
                ws.cell(row=current_row, column=8).number_format = '0.##'
            if excel_qtd_ng is not None:
                ws.cell(row=current_row, column=9).number_format = '0.##'
            if excel_qtd_total is not None:
                ws.cell(row=current_row, column=10).number_format = '0.##'
            if excel_tempo is not None:
                ws.cell(row=current_row, column=11).number_format = EXCEL_DURATION_FORMAT
        output = BytesIO()
        wb.save(output)
        output.seek(0)

        return send_file(
            output,
            as_attachment=True,
            download_name='inspecao.xlsx',
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.delete('/sqe/registros/inspecao/<int:row_id>')
@login_required
def sq_registros_inspecao_delete(row_id: int):
    if not _is_admin():
        return jsonify({'ok': False, 'error': 'Acesso negado'}), 403
    try:
        ensure_input_inspecao_table()
        conn = get_conn('sqe')
        cur = conn.cursor()
        cur.execute("DELETE FROM bd_inputdados_inspecao WHERE id = ?", (row_id,))
        conn.commit()
        deleted = cur.rowcount
        return jsonify({'ok': True, 'deleted': deleted})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


def _parse_page(raw_value) -> int:
    try:
        return max(1, int(raw_value or 1))
    except Exception:
        return 1


def _parse_per_page(raw_value) -> int:
    try:
        value = int(raw_value or 20)
    except Exception:
        value = 20
    return min(200, max(10, value))


def _normalize_sort_value(raw_value, allowed: set[str], default: str) -> str:
    value = str(raw_value or '').strip().lower()
    return value if value in allowed else default


def _parse_number(value) -> float:
    try:
        return float(str(value or '').replace(',', '.'))
    except Exception:
        return 0.0


def _coerce_excel_number(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value

    raw = str(value).strip()
    if not raw:
        return None

    try:
        parsed = float(raw.replace(',', '.'))
    except Exception:
        return None
    return int(parsed) if parsed.is_integer() else parsed


def _coerce_excel_date(value):
    raw = str(value or '').strip()
    if not raw:
        return None

    for fmt in ('%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
        try:
            return datetime.strptime(raw, fmt).date()
        except Exception:
            continue
    return None


def _coerce_excel_duration(value):
    raw = str(value or '').strip()
    if not raw:
        return None

    try:
        if raw.isdigit():
            total_seconds = int(raw)
        else:
            parts = [int(part) for part in raw.split(':')]
            if len(parts) == 2:
                minutes, seconds = parts
                total_seconds = (minutes * 60) + seconds
            elif len(parts) == 3:
                hours, minutes, seconds = parts
                total_seconds = (hours * 3600) + (minutes * 60) + seconds
            else:
                return None
    except Exception:
        return None

    return total_seconds / 86400


def _parse_date_value(value) -> float:
    raw = str(value or '').strip()
    if not raw:
        return 0.0
    parts = raw.split(' ')
    date_part = parts[0] if parts else ''
    date_bits = date_part.split('/')
    if len(date_bits) != 3:
        return 0.0
    try:
        dd, mm, yyyy = [int(bit) for bit in date_bits]
        hh = 0
        minute = 0
        if len(parts) > 1 and parts[1]:
            time_bits = parts[1].split(':')
            hh = int(time_bits[0]) if len(time_bits) > 0 else 0
            minute = int(time_bits[1]) if len(time_bits) > 1 else 0
        from datetime import datetime
        return datetime(yyyy, mm, dd, hh, minute).timestamp()
    except Exception:
        return 0.0


def _get_inspecao_total(row: dict) -> float:
    total = _parse_number(row.get('qtd_ttl'))
    if total > 0:
        return total
    return _parse_number(row.get('qtd_ok')) + _parse_number(row.get('qtd_ng'))


def _fetch_inspecao(
    q: str = '',
    predio: str = '',
    page: int = 1,
    per_page: int = 20,
    sort_seq: str = 'none',
    sort_data: str = 'newest',
    sort_qtd: str = 'none',
    include_pagination: bool = True,
):
    ensure_input_inspecao_table()
    conn = get_conn('sqe')
    conn.row_factory = None
    try:
        cur = conn.cursor()
        cur.execute(
            """
                     SELECT id AS pk,
                         selected_id AS id,
                     data,
                     part_number,
                     part_name,
                     modelo,
                     qtd_ok,
                     qtd_ng,
                     qtd_ttl,
                     tempo,
                     prob,
                     code,
                     colaborador,
                     lote,
                     lote_case,
                     predio
            FROM bd_inputdados_inspecao
            ORDER BY id DESC
            """
        )
        rows = cur.fetchall()
        cols = [c[0] for c in cur.description]
    finally:
        conn.close()

    items = [dict(zip(cols, r)) for r in rows]
    for row in items:
        row['turno'] = turno_from_datetime_text(row.get('data'))
    q_lower = (q or '').lower()
    predio_lower = (predio or '').lower()

    filtered = []
    for row in items:
        if predio_lower and (row.get('predio') or '').lower() != predio_lower:
            continue
        if q_lower:
            haystack = [
                row.get('id'),
                row.get('part_number'),
                row.get('part_name'),
                row.get('modelo'),
                row.get('prob'),
                row.get('code'),
                row.get('colaborador'),
                row.get('lote'),
                row.get('lote_case'),
                row.get('predio'),
            ]
            if not any(q_lower in str(value).lower() for value in haystack if value is not None):
                continue
        filtered.append(row)

    if sort_data == 'oldest':
        filtered.sort(key=lambda row: _parse_date_value(row.get('data')), reverse=False)
    else:
        filtered.sort(key=lambda row: _parse_date_value(row.get('data')), reverse=True)
    if sort_qtd == 'desc':
        filtered.sort(key=_get_inspecao_total, reverse=True)
    if sort_seq in {'asc', 'desc'}:
        filtered.sort(key=lambda row: _parse_number(row.get('pk')), reverse=(sort_seq == 'desc'))

    for idx, row in enumerate(filtered, start=1):
        row['seq'] = idx

    total = len(filtered)
    total_pages = max(1, ceil(total / per_page)) if include_pagination else 1
    current_page = min(max(1, page), total_pages)
    if include_pagination:
        start = (current_page - 1) * per_page
        paged_items = filtered[start:start + per_page]
    else:
        paged_items = filtered

    return {
        'ok': True,
        'items': paged_items,
        'total': total,
        'page': current_page,
        'per_page': per_page,
        'pages': total_pages,
        'summary': {
            'filtered': total,
            'returned': len(paged_items),
            'tab': 'Inspeção',
        },
    }
