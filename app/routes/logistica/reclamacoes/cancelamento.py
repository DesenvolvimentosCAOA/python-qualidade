
from flask import jsonify, render_template, request

from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp
from app.routes.sqe.reclamacoes.pendencias import _can_manage_all_current_ids, _record_belongs_to_user
from ..administrativo.relatorios import _ensure_relatorio_status_table

from .id import _get_conn, _get_logged_user_colaborador, _get_logged_username, ensure_id_logistica_tables
from app.common.paging import paginate_items as _paginate_items, parse_int_arg as _parse_int_arg, page_payload
from app.common.reclamacoes import normalize_cancel_action as _normalize_cancel_action, CANCEL_ACTION_CANCELAR
from app.services.logistica.reclamacoes.cancelamento import (
    _apply_reclamacao_filters,
    _find_log_c_bqrs_with_dms,
    _is_log_c_tipo,
    _normalize_bqr_token,
)
from app.services.logistica.reclamacoes import cancelamento as _servico, cancelamento_acao
from app.web import json_error


DATE_PARSE_FORMATS = (
    '%Y-%m-%d',
    '%Y-%m-%d %H:%M',
    '%Y-%m-%d %H:%M:%S',
    '%d/%m/%Y',
    '%d/%m/%Y %H:%M',
    '%d/%m/%Y %H:%M:%S',
)

def _mark_master_cancelled(cur, bqr: str) -> None:
    # import tardio: lista_mestra importa o pacote de reclamacoes
    from app.routes.logistica.administrativo.lista_mestra import mark_master_reposicao_cancelado_by_bqr

    mark_master_reposicao_cancelado_by_bqr(cur, bqr)


def _log_c_has_master_dms(bqr: object) -> bool:
    return _servico._log_c_has_master_dms(bqr, _get_conn=_get_conn)


@bp.route('/logistica/reclamacoes/cancelamento')
@login_required
def log_reclamacoes_cancelamento():
    return render_template(
        'logistica/reclamacoes/cancelamento.html',
        system_name='logistica',
        can_manage_all=_can_manage_all_current_ids(),
    )


def _fetch_visible_current_records(search_term: str = '') -> tuple[list[dict], bool]:
    ensure_id_logistica_tables()
    _ensure_relatorio_status_table()
    can_manage_all = _can_manage_all_current_ids()
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    query = (search_term or '').strip().lower()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, bqr, tipo_id, data, colaborador, created_by, marca, modelo,
                   part_number, part_name, qtde,
                   COALESCE(status_registro, 'ATIVO') AS status_registro,
                   cancelado_em, cancelado_por,
                   COALESCE(rs.generated_at, '') AS report_generated_at,
                   COALESCE(rs.generated_count, 0) AS report_generated_count
              FROM id_logistica
              LEFT JOIN relatorios_status_logistica rs ON rs.rid = id_logistica.id
             ORDER BY id DESC
            """
        )
        rows = cur.fetchall()
        log_c_bqrs_with_dms = _find_log_c_bqrs_with_dms(
            cur,
            [row['bqr'] for row in rows if _is_log_c_tipo(row['tipo_id'])],
        )
    finally:
        conn.close()

    items = []
    for row in rows:
        if not can_manage_all and not _record_belongs_to_user(row, username, colaborador):
            continue
        haystack = ' '.join([
            str(row['bqr'] or ''),
            str(row['tipo_id'] or ''),
            str(row['colaborador'] or ''),
            str(row['marca'] or ''),
            str(row['modelo'] or ''),
            str(row['part_number'] or ''),
            str(row['part_name'] or ''),
        ]).lower()
        if query and query not in haystack:
            continue
        status_registro = row['status_registro'] or 'ATIVO'
        is_canceled = str(status_registro).strip().upper() == 'CANCELADO'
        report_generated = bool((row['report_generated_at'] or '').strip() or int(row['report_generated_count'] or 0) > 0)
        has_master_dms_lock = _is_log_c_tipo(row['tipo_id']) and _normalize_bqr_token(row['bqr']) in log_c_bqrs_with_dms
        cancel_locked_reason = ''
        if is_canceled:
            cancel_locked_reason = 'Este ID já está cancelado.'
        elif has_master_dms_lock:
            cancel_locked_reason = 'IDs LOG C com DMS preenchido na Lista Mestra não podem ser cancelados.'
        items.append({
            'id': row['id'],
            'bqr': row['bqr'] or '',
            'tipo_id': row['tipo_id'] or '',
            'data': row['data'] or '',
            'colaborador': row['colaborador'] or '',
            'marca': row['marca'] or '',
            'modelo': row['modelo'] or '',
            'part_number': row['part_number'] or '',
            'part_name': row['part_name'] or '',
            'qtde': row['qtde'] or 0,
            'status_registro': status_registro,
            'cancelado_em': row['cancelado_em'] or '',
            'cancelado_por': row['cancelado_por'] or '',
            'report_generated': report_generated,
            'report_generated_at': row['report_generated_at'] or '',
            'can_cancel': not cancel_locked_reason,
            'cancel_locked_reason': cancel_locked_reason,
            'has_master_dms_lock': has_master_dms_lock,
        })
    return items, can_manage_all


def _load_current_record(identifier):
    return _servico._load_current_record(
        identifier,
        _get_conn=_get_conn,
        ensure_id_logistica_tables=ensure_id_logistica_tables)


def _assert_record_access(row, _action_key: str):
    if not row:
        return False, (jsonify({'ok': False, 'error': 'ID não encontrado no Atual (id_logistica).'}), 404)

    # Logistica: IDs podem ser cancelados mesmo após geração de relatório.
    if _can_manage_all_current_ids():
        return True, None
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    if _record_belongs_to_user(row, username, colaborador):
        return True, None
    return False, (jsonify({'ok': False, 'error': 'Você não tem permissão para cancelar este ID.'}), 403)


@bp.get('/logistica/reclamacoes/cancelamento/data')
@login_required
def log_reclamacoes_cancelamento_data():
    try:
        args = request.args
        page = _parse_int_arg(args.get('page'), 1, minimum=1, maximum=10_000)
        per_page = _parse_int_arg(args.get('per_page'), 20, minimum=5, maximum=200)

        items, can_manage_all = _fetch_visible_current_records(args.get('q') or '')
        filtered, filter_options = _apply_reclamacao_filters(
            items,
            tipo_filter=args.get('tipo') or '',
            marca_filter=args.get('marca') or '',
            date_filter=args.get('data') or '',
        )
        pagination = _paginate_items(filtered, page, per_page)

        return jsonify(page_payload(pagination, can_manage_all=can_manage_all, filters=filter_options))
    except Exception as error:
        return jsonify({'ok': False, 'error': str(error)}), 500


@bp.post('/logistica/reclamacoes/cancelamento/cancel')
@login_required
def log_reclamacoes_cancelamento_cancel():
    try:
        ensure_id_logistica_tables()
        payload = request.get_json(silent=True) or {}
        rid = payload.get('id')
        bqr = (payload.get('bqr') or '').strip()
        try:
            action_key = _normalize_cancel_action(payload.get('action') or payload.get('cancel_action'))
        except ValueError as exc:
            return json_error(exc)
        if rid is None and not bqr:
            return json_error('Informe o ID ou o BQR para cancelar.')

        row = _load_current_record(rid if rid is not None else bqr)
        allowed, error_response = _assert_record_access(row, action_key)
        if not allowed:
            return error_response

        if cancelamento_acao.ja_cancelado(row):
            return json_error('Este ID já está cancelado.')
        if action_key == CANCEL_ACTION_CANCELAR and _is_log_c_tipo(row['tipo_id']) and _log_c_has_master_dms(row['bqr']):
            return json_error('IDs LOG C com DMS preenchido na Lista Mestra não podem ser cancelados.')

        resultado = cancelamento_acao.aplicar(
            row, action_key, usuario=_get_logged_username() or _get_logged_user_colaborador(),
            agora=brasilia_timestamp(), connect=_get_conn, marcar_lista_mestra=_mark_master_cancelled)
        return jsonify({'ok': True, **resultado})
    except Exception as error:
        return json_error(error, 500)
