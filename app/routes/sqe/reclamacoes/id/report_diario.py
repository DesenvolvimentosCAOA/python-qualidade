"""SQE > Reclamações > ID: report_diario.

Parte do pacote app.routes.sqe.reclamacoes.id (dividido do antigo id.py; URLs e nomes de endpoint inalterados).
"""
from app.routes import bp, login_required
from app.timezone_utils import BRASILIA_TZ, brasilia_now
from datetime import datetime, timedelta
from flask import jsonify, render_template, request
from .base import REPORT_DIARIO_ALLOWED_PER_PAGE, REPORT_DIARIO_ALLOWED_RANGES, REPORT_DIARIO_DEFAULT_PER_PAGE, REPORT_DIARIO_DEFAULT_RANGE, REPORT_DIARIO_EXCEL_DATETIME_FORMAT, _format_datetime_br, _get_conn, _parse_any_datetime
from .schema import ensure_id_ckd_tables, ensure_id_subpartes_tables
from app.services.sqe.reclamacoes.id.report_diario import (
    _normalize_report_diario_status,
    _paginate_report_diario_items,
    _parse_report_diario_page,
    _report_diario_excel_number,
)
from app.services.sqe.reclamacoes.id import report_diario as _servico
from app.web import json_error, xlsx_download
from app.services.sqe.reclamacoes.id import planilha_report_diario


def _normalize_report_diario_range(value: object) -> str:
    return _servico._normalize_report_diario_range(
        value,
        REPORT_DIARIO_ALLOWED_RANGES=REPORT_DIARIO_ALLOWED_RANGES,
        REPORT_DIARIO_DEFAULT_RANGE=REPORT_DIARIO_DEFAULT_RANGE)


def _parse_report_diario_per_page(value: object) -> tuple[int | None, str]:
    return _servico._parse_report_diario_per_page(
        value,
        REPORT_DIARIO_ALLOWED_PER_PAGE=REPORT_DIARIO_ALLOWED_PER_PAGE,
        REPORT_DIARIO_DEFAULT_PER_PAGE=REPORT_DIARIO_DEFAULT_PER_PAGE)


def _resolve_report_diario_window(params: dict, now_dt: datetime) -> tuple[str, datetime, datetime, str, str, str]:
    return _servico._resolve_report_diario_window(
        params,
        now_dt,
        _normalize_report_diario_range=_normalize_report_diario_range,
        _parse_any_datetime=_parse_any_datetime)


def _report_diario_excel_datetime(value: object) -> datetime | None:
    parsed = _parse_any_datetime(value)
    if parsed is None:
        return None
    return parsed.astimezone(BRASILIA_TZ).replace(tzinfo=None)


def _query_report_diario_reposicao(args: dict | None = None) -> dict:
    ensure_id_ckd_tables()
    ensure_id_subpartes_tables()
    params = args or {}
    page = _parse_report_diario_page(params.get('page'))
    per_page, per_page_value = _parse_report_diario_per_page(params.get('per_page'))

    now_dt = brasilia_now()
    range_key, window_start, window_end, range_label, start_date, end_date = _resolve_report_diario_window(params, now_dt)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT
                id,
                COALESCE(id_ano, id) AS id_ano,
                COALESCE(bqr, '') AS bqr,
                COALESCE(tipo_id, '') AS tipo_id,
                COALESCE(data, '') AS data,
                COALESCE(colaborador, '') AS colaborador,
                COALESCE(marca, '') AS marca,
                COALESCE(modelo, '') AS modelo,
                COALESCE(part_number, '') AS part_number,
                COALESCE(part_name, '') AS part_name,
                COALESCE(qtde, 0) AS qtde,
                COALESCE(predio, '') AS predio,
                COALESCE(emitted_at, '') AS emitted_at,
                     COALESCE(status_registro, 'ATIVO') AS status_registro,
                     COALESCE(cancelado_em, '') AS cancelado_em,
                     COALESCE(cancelado_por, '') AS cancelado_por,
                'id_ckd' AS source_table
              FROM id_ckd
                 WHERE UPPER(COALESCE(TRIM(tipo_id), '')) LIKE 'REPOS%'

            UNION ALL

            SELECT
                id,
                COALESCE(id_ano, id) AS id_ano,
                COALESCE("BQR", '') AS bqr,
                'SUB-PARTES' AS tipo_id,
                COALESCE("Data", '') AS data,
                COALESCE("Colaborador", '') AS colaborador,
                COALESCE("Marca", '') AS marca,
                COALESCE("Modelo", '') AS modelo,
                COALESCE("part_number", '') AS part_number,
                COALESCE("part_name", '') AS part_name,
                COALESCE("Qtd_Subparte", 0) AS qtde,
                '' AS predio,
                COALESCE(emitted_at, COALESCE("Data", '')) AS emitted_at,
                                COALESCE(status_registro, 'ATIVO') AS status_registro,
                                COALESCE(cancelado_em, '') AS cancelado_em,
                                COALESCE(cancelado_por, '') AS cancelado_por,
                'id_subpartes' AS source_table
              FROM id_subpartes

             ORDER BY id DESC
            ''',
        )

        filtered = []
        for row in cur.fetchall() or []:
            emitted = _parse_any_datetime(row['emitted_at']) or _parse_any_datetime(row['data'])
            if emitted is None or emitted < window_start or emitted > window_end:
                continue
            item = dict(row)
            item['emitted_at'] = _format_datetime_br(emitted)
            status_registro = _normalize_report_diario_status(item.get('status_registro'))
            cancelado_dt = _parse_any_datetime(item.get('cancelado_em'))
            item['status_registro'] = status_registro
            item['is_cancelado'] = status_registro == 'CANCELADO'
            item['status_label'] = 'Cancelado' if item['is_cancelado'] else 'Ativo'
            item['cancelado_em'] = _format_datetime_br(cancelado_dt)
            filtered.append(item)

        filtered.sort(
            key=lambda item: _parse_any_datetime(item.get('emitted_at')) or window_start,
            reverse=True,
        )

        pagination = _paginate_report_diario_items(filtered, page, per_page)
        active = [item for item in filtered if not item['is_cancelado']]
        return {
            **pagination,
            # Resumo do período inteiro (não só da página): indicadores da tela.
            'summary': {
                'total': len(filtered),
                'ativos': len(active),
                'cancelados': len(filtered) - len(active),
                'reposicao': sum(1 for item in active if item.get('source_table') == 'id_ckd'),
                'subpartes': sum(1 for item in active if item.get('source_table') == 'id_subpartes'),
                'pecas': sum(_report_diario_excel_number(item.get('qtde')) or 0 for item in active),
                'colaboradores': len({str(item.get('colaborador') or '').strip() for item in active if str(item.get('colaborador') or '').strip()}),
            },
            'per_page_value': per_page_value,
            'window_start': _format_datetime_br(window_start),
            'window_end': _format_datetime_br(window_end),
            'generated_at': _format_datetime_br(now_dt),
            'range_label': range_label,
            'date_range': range_key,
            'start_date': start_date,
            'end_date': end_date,
        }
    finally:
        conn.close()


@bp.route('/sqe/reclamacoes/report-diario')
@login_required
def sq_reclamacoes_report_diario():
    try:
        payload = _query_report_diario_reposicao({'page': 1, 'per_page': REPORT_DIARIO_DEFAULT_PER_PAGE, 'date_range': REPORT_DIARIO_DEFAULT_RANGE})
    except Exception:
        payload = {
            'items': [],
            'page': 1,
            'per_page': REPORT_DIARIO_DEFAULT_PER_PAGE,
            'per_page_value': str(REPORT_DIARIO_DEFAULT_PER_PAGE),
            'total': 0,
            'pages': 1,
            'start': 0,
            'end': 0,
            'window_start': '',
            'window_end': '',
            'generated_at': '',
            'range_label': 'Últimas 24h',
            'date_range': REPORT_DIARIO_DEFAULT_RANGE,
            'start_date': '',
            'end_date': '',
        }
    return render_template('sqe/reclamacoes/report_diario.html', system_name='sqe', report=payload)


@bp.get('/sqe/reclamacoes/report-diario/data')
@login_required
def sq_reclamacoes_report_diario_data():
    try:
        return jsonify({'ok': True, **_query_report_diario_reposicao(request.args)})
    except ValueError as e:
        return json_error(e)
    except Exception as e:
        return json_error(e, 500)


@bp.get('/sqe/reclamacoes/report-diario/export')
@login_required
def sq_reclamacoes_report_diario_export():
    try:
        params = request.args.to_dict(flat=True)
        params['per_page'] = 'all'
        payload = _query_report_diario_reposicao(params)
        workbook = planilha_report_diario.montar(
            payload.get('items') or [], data_excel=_report_diario_excel_datetime,
            numero_excel=_report_diario_excel_number, formato_data=REPORT_DIARIO_EXCEL_DATETIME_FORMAT)
        return xlsx_download(workbook, f"report_diario_{brasilia_now().strftime('%Y%m%d_%H%M')}.xlsx")
    except ValueError as e:
        return json_error(e)
    except Exception as e:
        return json_error(e, 500)
