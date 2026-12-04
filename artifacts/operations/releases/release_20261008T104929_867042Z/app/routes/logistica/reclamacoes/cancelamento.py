import re
import unicodedata
from datetime import datetime

from flask import jsonify, render_template, request

from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp
from app.routes.sqe.reclamacoes.pendencias import _can_manage_all_current_ids, _record_belongs_to_user
from ..administrativo.relatorios import _ensure_relatorio_status_table

from .id import _get_conn, _get_logged_user_colaborador, _get_logged_username, ensure_id_logistica_tables


CANCEL_ACTION_CANCELAR = 'CANCELAR'
CANCEL_ACTION_RETORNAR_PRODUCAO = 'RETORNAR_PRODUCAO'
CANCEL_ACTION_RETRABALHO = 'RETRABALHO'

CANCEL_ACTION_LABELS = {
    CANCEL_ACTION_CANCELAR: 'Cancelar',
    CANCEL_ACTION_RETORNAR_PRODUCAO: 'Retornar a produção',
    CANCEL_ACTION_RETRABALHO: 'Retrabalho',
}

CANCEL_ACTION_FIELD_VALUES = {
    CANCEL_ACTION_CANCELAR: 'Cancelado',
    CANCEL_ACTION_RETORNAR_PRODUCAO: 'Retornar a produção',
    CANCEL_ACTION_RETRABALHO: 'Retrabalho',
}

DATE_PARSE_FORMATS = (
    '%Y-%m-%d',
    '%Y-%m-%d %H:%M',
    '%Y-%m-%d %H:%M:%S',
    '%d/%m/%Y',
    '%d/%m/%Y %H:%M',
    '%d/%m/%Y %H:%M:%S',
)

MASTER_REPOSICAO_TABLE = 'bd_log_lm_reposicao'


def _normalize_bqr_token(value: object) -> str:
    return str(value or '').strip().upper()


def _is_log_c_tipo(tipo_id: object) -> bool:
    normalized = re.sub(r'\s+', ' ', str(tipo_id or '').strip()).upper()
    return normalized == 'LOG C'


def _table_exists(cur, table_name: str) -> bool:
    cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (str(table_name or '').strip(),),
    )
    return cur.fetchone() is not None


def _find_log_c_bqrs_with_dms(cur, bqrs: list[object]) -> set[str]:
    normalized_bqrs = sorted({
        _normalize_bqr_token(value)
        for value in (bqrs or [])
        if _normalize_bqr_token(value)
    })
    if not normalized_bqrs or not _table_exists(cur, MASTER_REPOSICAO_TABLE):
        return set()

    placeholders = ','.join(['?'] * len(normalized_bqrs))
    cur.execute(
        f'''
        SELECT DISTINCT UPPER(TRIM(COALESCE("BQR", ''))) AS bqr
          FROM {MASTER_REPOSICAO_TABLE}
         WHERE UPPER(TRIM(COALESCE("BQR", ''))) IN ({placeholders})
           AND TRIM(COALESCE("DMS", '')) <> ''
        ''',
        normalized_bqrs,
    )
    return {
        _normalize_bqr_token(row['bqr'])
        for row in (cur.fetchall() or [])
        if _normalize_bqr_token(row['bqr'])
    }


def _log_c_has_master_dms(bqr: object) -> bool:
    normalized_bqr = _normalize_bqr_token(bqr)
    if not normalized_bqr:
        return False
    conn = _get_conn()
    try:
        cur = conn.cursor()
        return normalized_bqr in _find_log_c_bqrs_with_dms(cur, [normalized_bqr])
    finally:
        conn.close()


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


def _extract_iso_date(value: object) -> str:
    raw = str(value or '').strip()
    if not raw:
        return ''

    normalized = raw.replace('T', ' ').replace('Z', '').strip()
    normalized = normalized.split('.', 1)[0].strip()

    for fmt in DATE_PARSE_FORMATS:
        try:
            return datetime.strptime(normalized, fmt).date().isoformat()
        except ValueError:
            continue

    head = normalized[:10]
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(head, fmt).date().isoformat()
        except ValueError:
            continue

    return ''


def _normalize_filter_date(value: object) -> str:
    return _extract_iso_date(value)


def _parse_int_arg(value: object, default: int, *, minimum: int = 1, maximum: int = 200) -> int:
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def _apply_reclamacao_filters(items: list[dict], tipo_filter: str = '', marca_filter: str = '', date_filter: str = '') -> tuple[list[dict], dict]:
    tipo_query = str(tipo_filter or '').strip().casefold()
    marca_query = str(marca_filter or '').strip().casefold()
    date_query = _normalize_filter_date(date_filter)

    tipo_options: set[str] = set()
    marca_options: set[str] = set()
    filtered: list[dict] = []

    for item in items:
        tipo_value = str(item.get('tipo_id') or '').strip()
        marca_value = str(item.get('marca') or '').strip()
        if tipo_value:
            tipo_options.add(tipo_value)
        if marca_value:
            marca_options.add(marca_value)

        if tipo_query and tipo_query not in tipo_value.casefold():
            continue
        if marca_query and marca_query not in marca_value.casefold():
            continue
        if date_query:
            item_date = _extract_iso_date(item.get('data'))
            if item_date != date_query:
                continue

        filtered.append(item)

    return filtered, {
        'tipos': sorted(tipo_options, key=str.casefold),
        'marcas': sorted(marca_options, key=str.casefold),
    }


def _paginate_items(items: list[dict], page: int, per_page: int) -> dict:
    total = len(items)
    pages = max((total + per_page - 1) // per_page, 1)
    current_page = min(max(page, 1), pages)
    start_idx = (current_page - 1) * per_page
    end_idx = start_idx + per_page
    page_items = items[start_idx:end_idx]
    start = (start_idx + 1) if total else 0
    end = start_idx + len(page_items)

    return {
        'items': page_items,
        'total': total,
        'page': current_page,
        'per_page': per_page,
        'pages': pages,
        'page_count': len(page_items),
        'start': start,
        'end': end,
        'has_prev': current_page > 1,
        'has_next': current_page < pages,
    }


def _load_current_record(identifier):
    ensure_id_logistica_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        if isinstance(identifier, int):
            cur.execute('SELECT * FROM id_logistica WHERE id=?', (identifier,))
        else:
            cur.execute('SELECT * FROM id_logistica WHERE bqr=?', (identifier,))
        return cur.fetchone()
    finally:
        conn.close()


def _normalize_cancel_action(value: object) -> str:
    raw = str(value or '').strip()
    if not raw:
        return CANCEL_ACTION_CANCELAR
    normalized = unicodedata.normalize('NFKD', raw)
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    normalized = re.sub(r'[^A-Za-z0-9]+', '_', normalized).strip('_').upper()
    if normalized == CANCEL_ACTION_CANCELAR:
        return CANCEL_ACTION_CANCELAR
    if normalized in {'RETORNAR_PRODUCAO', 'RETORNAR_A_PRODUCAO'}:
        return CANCEL_ACTION_RETORNAR_PRODUCAO
    if normalized == CANCEL_ACTION_RETRABALHO:
        return CANCEL_ACTION_RETRABALHO
    raise ValueError('Ação de cancelamento inválida.')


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

        return jsonify({
            'ok': True,
            'items': pagination['items'],
            'count': pagination['total'],
            'total': pagination['total'],
            'page': pagination['page'],
            'per_page': pagination['per_page'],
            'pages': pagination['pages'],
            'page_count': pagination['page_count'],
            'start': pagination['start'],
            'end': pagination['end'],
            'has_prev': pagination['has_prev'],
            'has_next': pagination['has_next'],
            'can_manage_all': can_manage_all,
            'filters': filter_options,
        })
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
            return jsonify({'ok': False, 'error': str(exc)}), 400
        if rid is None and not bqr:
            return jsonify({'ok': False, 'error': 'Informe o ID ou o BQR para cancelar.'}), 400

        identifier = rid if rid is not None else bqr
        row = _load_current_record(identifier)
        allowed, error_response = _assert_record_access(row, action_key)
        if not allowed:
            return error_response

        if str((row['status_registro'] or 'ATIVO')).strip().upper() == 'CANCELADO':
            return jsonify({'ok': False, 'error': 'Este ID já está cancelado.'}), 400

        if action_key == CANCEL_ACTION_CANCELAR and _is_log_c_tipo(row['tipo_id']) and _log_c_has_master_dms(row['bqr']):
            return jsonify({'ok': False, 'error': 'IDs LOG C com DMS preenchido na Lista Mestra não podem ser cancelados.'}), 400

        now_iso = brasilia_timestamp()
        cancelado_por = _get_logged_username() or _get_logged_user_colaborador()
        action_field_value = CANCEL_ACTION_FIELD_VALUES.get(action_key, 'Cancelado')

        conn = _get_conn()
        try:
            cur = conn.cursor()
            if action_key == CANCEL_ACTION_CANCELAR:
                cur.execute(
                    """
                    UPDATE id_logistica
                       SET tipo_id='CANCELADO',
                           qtde=0,
                           lote=?,
                           lote_case=?,
                           origem=?,
                           modo_falha=?,
                           local_problema=?,
                           predio=?,
                           descricao_problema=?,
                           Titulo_concatenado = bqr || ' ' || ?,
                           status_registro='CANCELADO',
                           cancelado_em=?,
                           cancelado_por=?
                     WHERE id=?
                    """,
                    (
                        action_field_value,
                        action_field_value,
                        action_field_value,
                        action_field_value,
                        action_field_value,
                        action_field_value,
                        action_field_value,
                        action_field_value,
                        now_iso,
                        cancelado_por,
                        row['id'],
                    ),
                )
                try:
                    from app.routes.logistica.administrativo.lista_mestra import mark_master_reposicao_cancelado_by_bqr

                    mark_master_reposicao_cancelado_by_bqr(cur, row['bqr'])
                except Exception:
                    pass
            else:
                cur.execute('PRAGMA table_info(id_logistica)')
                has_diff_column = any(str(col[1] or '') == 'diferenca_okng' for col in cur.fetchall())
                if has_diff_column:
                    cur.execute(
                        """
                        UPDATE id_logistica
                           SET descricao_problema=?,
                               diferenca_okng=?
                         WHERE id=?
                        """,
                        (action_field_value, action_field_value, row['id']),
                    )
                else:
                    cur.execute(
                        """
                        UPDATE id_logistica
                           SET descricao_problema=?
                         WHERE id=?
                        """,
                        (action_field_value, row['id']),
                    )
            conn.commit()
        finally:
            conn.close()

        next_status = 'CANCELADO' if action_key == CANCEL_ACTION_CANCELAR else (row['status_registro'] or 'ATIVO')
        return jsonify({'ok': True, 'bqr': row['bqr'], 'status_registro': next_status, 'action': action_key, 'action_label': CANCEL_ACTION_LABELS.get(action_key, 'Cancelar')})
    except Exception as error:
        return jsonify({'ok': False, 'error': str(error)}), 500