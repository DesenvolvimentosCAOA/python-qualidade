import sqlite3

from flask import jsonify, render_template, request

from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required

from .id import _get_conn, _get_logged_user_colaborador, _get_logged_username, ensure_id_logistica_tables
from app.common.paging import paginate_items as _paginate_items, parse_int_arg as _parse_int_arg, page_payload
from app.common.sql import record_belongs_to_user as _record_belongs_to_user
from app.common.text import normalize_token as _normalize_token
from app.common.capacidades import PENDENCIAS_GERIR, pode
from app.schema import schema_logistica as _schema_logistica
from app.common.reclamacoes import normalize_pendencia_type as _normalize_pendencia_type, PENDENCIA_TYPE_EVIDENCIA, PENDENCIA_TYPE_INFO
from app.services.logistica.reclamacoes.pendencias import (
    PENDENCIA_EVIDENCE_ITEMS,
    PENDENCIA_FIELD_ITEMS,
    _apply_reclamacao_filters,
    _item_options_for_type,
    _record_snapshot,
)
from app.common.bancos import uma_vez_por_banco
from app.services import pendencias_gravacao
from app.services.logistica.reclamacoes import pendencias as _servico
from app.web import json_error


PENDENCIAS_TABLE = 'pendencias_logistica'
_pendencias = pendencias_gravacao.Pendencias(PENDENCIAS_TABLE)
PENDENCIA_TYPE_LABELS = {
    PENDENCIA_TYPE_EVIDENCIA: 'Falta Evidência',
    PENDENCIA_TYPE_INFO: 'Informações Incoerentes/Erradas',
}

PENDENCIA_TYPE_ORDER = [
    PENDENCIA_TYPE_EVIDENCIA,
    PENDENCIA_TYPE_INFO,
]

PENDENCIA_EVIDENCE_TOKEN_MAP = {}
PENDENCIA_FIELD_TOKEN_MAP = {}


PENDENCIA_EVIDENCE_TOKEN_MAP = {
    _normalize_token(key): key for key in PENDENCIA_EVIDENCE_ITEMS.keys()
}
PENDENCIA_FIELD_TOKEN_MAP = {
    _normalize_token(key): key for key in PENDENCIA_FIELD_ITEMS.keys()
}

DATE_PARSE_FORMATS = (
    '%Y-%m-%d',
    '%Y-%m-%d %H:%M',
    '%Y-%m-%d %H:%M:%S',
    '%d/%m/%Y',
    '%d/%m/%Y %H:%M',
    '%d/%m/%Y %H:%M:%S',
)


def _normalize_pendencia_item_for_type(item_pendencia: str, tipo_pendencia: str) -> str:
    return _servico._normalize_pendencia_item_for_type(
        item_pendencia,
        tipo_pendencia,
        PENDENCIA_EVIDENCE_TOKEN_MAP=PENDENCIA_EVIDENCE_TOKEN_MAP,
        PENDENCIA_FIELD_TOKEN_MAP=PENDENCIA_FIELD_TOKEN_MAP)


def _normalize_pendencias_payload(raw_pendencias, fallback_tipo: str = '', fallback_item: str = '') -> list[dict]:
    return _servico._normalize_pendencias_payload(
        raw_pendencias,
        fallback_tipo,
        fallback_item,
        PENDENCIA_TYPE_LABELS=PENDENCIA_TYPE_LABELS,
        PENDENCIA_TYPE_ORDER=PENDENCIA_TYPE_ORDER,
        _normalize_pendencia_item_for_type=_normalize_pendencia_item_for_type)


def _serialize_pendencia_entries(entries: list[dict]) -> list[dict]:
    return _servico._serialize_pendencia_entries(
        entries,
        PENDENCIA_TYPE_LABELS=PENDENCIA_TYPE_LABELS,
        _normalize_pendencia_item_for_type=_normalize_pendencia_item_for_type,
        _item_options_for_type=_item_options_for_type)


def _load_pendencia_entries_from_row(row: sqlite3.Row | dict | None) -> list[dict]:
    return _servico._load_pendencia_entries_from_row(
        row,
        _normalize_pendencias_payload=_normalize_pendencias_payload)


def _pendencia_entries_summary(entries: list[dict]) -> dict:
    return _servico._pendencia_entries_summary(
        entries,
        _serialize_pendencia_entries=_serialize_pendencia_entries)


def _pendencia_status_payload_from_row(row: sqlite3.Row | dict | None) -> dict:
    return _servico._pendencia_status_payload_from_row(
        row,
        _load_pendencia_entries_from_row=_load_pendencia_entries_from_row,
        _pendencia_entries_summary=_pendencia_entries_summary)


def _can_manage_all_current_ids() -> bool:
    profile, _perms = get_profile_and_permissions()
    return pode(profile, PENDENCIAS_GERIR)


def _load_current_record(*, rid=None, bqr=None):
    return _servico._load_current_record(
        rid=rid,
        bqr=bqr,
        _get_conn=_get_conn,
        ensure_id_logistica_tables=ensure_id_logistica_tables)


def _assert_record_access(row: sqlite3.Row):
    if not row:
        return False, (jsonify({'ok': False, 'error': 'ID não encontrado no Atual (id_logistica).'}), 404)

    status_registro = (row['status_registro'] or 'ATIVO').strip().upper()
    if status_registro == 'CANCELADO':
        return False, (jsonify({'ok': False, 'error': 'IDs cancelados não podem receber pendência.'}), 400)

    if _can_manage_all_current_ids():
        return True, None

    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    if _record_belongs_to_user(row, username, colaborador):
        return True, None
    return False, (jsonify({'ok': False, 'error': 'Você não tem permissão para abrir ou editar pendência neste ID.'}), 403)


def _fetch_visible_current_records(search_term: str = '') -> tuple[list[dict], bool]:
    ensure_id_logistica_tables()
    ensure_pendencias_table()
    can_manage_all = _can_manage_all_current_ids()
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    query = (search_term or '').strip().lower()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT i.id, i.bqr, i.tipo_id, i.data, i.colaborador, i.created_by, i.marca, i.modelo,
                   i.part_number, i.part_name, COALESCE(i.status_registro, 'ATIVO') AS status_registro,
                   p.tipo_pendencia, p.item_pendencia, p.pendencias_json, p.comentario, p.status AS pendencia_status,
                   p.data_abertura, p.data_fechamento
              FROM id_logistica i
              LEFT JOIN {PENDENCIAS_TABLE} p ON p.bqr = i.bqr
             WHERE COALESCE(i.status_registro, 'ATIVO') <> 'CANCELADO'
             ORDER BY i.id DESC
            """
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    items = []
    for row in rows:
        if not can_manage_all and not _record_belongs_to_user(row, username, colaborador):
            continue
        pendencia_summary = _pendencia_entries_summary(_load_pendencia_entries_from_row(row))
        haystack = ' '.join([
            str(row['bqr'] or ''),
            str(row['tipo_id'] or ''),
            str(row['colaborador'] or ''),
            str(row['marca'] or ''),
            str(row['modelo'] or ''),
            str(row['part_number'] or ''),
            str(row['part_name'] or ''),
            str(pendencia_summary['tipo_pendencia_label'] or ''),
            str(pendencia_summary['item_pendencia_label'] or ''),
        ]).lower()
        if query and query not in haystack:
            continue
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
            'pendencia_status': row['pendencia_status'] or '',
            'tipo_pendencia': pendencia_summary['tipo_pendencia'],
            'tipo_pendencia_label': pendencia_summary['tipo_pendencia_label'],
            'item_pendencia': pendencia_summary['item_pendencia'],
            'item_pendencia_label': pendencia_summary['item_pendencia_label'],
            'tipos_pendencia': pendencia_summary['tipos_pendencia'],
            'tipos_pendencia_labels': pendencia_summary['tipos_pendencia_labels'],
            'itens_pendencia': pendencia_summary['itens_pendencia'],
            'itens_pendencia_labels': pendencia_summary['itens_pendencia_labels'],
            'pendencias': pendencia_summary['pendencias'],
            'comentario': row['comentario'] or '',
            'data_abertura': row['data_abertura'] or '',
            'data_fechamento': row['data_fechamento'] or '',
        })
    return items, can_manage_all


def ensure_pendencias_table() -> None:
    # DDL em app/schema/schema_logistica.py
    uma_vez_por_banco('pendencias_logistica', 'logistica', lambda: _schema_logistica.ensure_pendencias(connect=_get_conn))


@bp.route('/logistica/reclamacoes/pendencias')
@login_required
def log_reclamacoes_pendencias():
    return render_template(
        'logistica/reclamacoes/pendencias.html',
        system_name='logistica',
        can_manage_all=_can_manage_all_current_ids(),
    )


@bp.get('/logistica/reclamacoes/pendencias/data')
@login_required
def log_reclamacoes_pendencias_data():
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
            status_filter=args.get('status') or '',
        )
        pagination = _paginate_items(filtered, page, per_page)

        return jsonify(page_payload(pagination, can_manage_all=can_manage_all, filters=filter_options))
    except Exception as error:
        return jsonify({'ok': False, 'error': str(error)}), 500


@bp.get('/logistica/reclamacoes/pendencias/get')
@login_required
def log_reclamacoes_pendencias_get():
    try:
        ensure_pendencias_table()
        ensure_id_logistica_tables()
        bqr = (request.args.get('bqr') or '').strip()
        if not bqr:
            return json_error('Parâmetro bqr é obrigatório')

        record_row = _load_current_record(bqr=bqr)
        allowed, error_response = _assert_record_access(record_row)
        if not allowed:
            return error_response

        row = _pendencias.buscar(bqr, connect=_get_conn)
        record = _record_snapshot(record_row)
        if not row:
            return jsonify({'ok': True, 'item': None, 'record': record})
        item = dict(row)
        item.update(_pendencia_entries_summary(_load_pendencia_entries_from_row(row)))
        return jsonify({'ok': True, 'item': item, 'record': record})
    except Exception as error:
        return json_error(error, 500)


@bp.get('/logistica/reclamacoes/pendencias/status')
@login_required
def log_reclamacoes_pendencias_status():
    try:
        ensure_pendencias_table()
        bqrs = pendencias_gravacao.bqrs_da_consulta(request.args.get('bqrs'))
        statuses = _pendencias.situacao_por_bqr(bqrs, connect=_get_conn, montar=_pendencia_status_payload_from_row)
        return jsonify({'ok': True, 'statuses': statuses})
    except Exception as error:
        return json_error(error, 500)


@bp.post('/logistica/reclamacoes/pendencias/save')
@login_required
def log_reclamacoes_pendencias_save():
    try:
        ensure_pendencias_table()
        payload = request.get_json(silent=True) or {}
        bqr = (payload.get('bqr') or '').strip()
        status = (payload.get('status') or 'ABERTA').strip().upper()
        if not bqr:
            return json_error('BQR é obrigatório')

        try:
            entries = _normalize_pendencias_payload(
                payload.get('pendencias'),
                (payload.get('tipo_pendencia') or '').strip(),
                (payload.get('item_pendencia') or '').strip())
        except ValueError as value_error:
            return json_error(value_error)

        allowed, error_response = _assert_record_access(_load_current_record(bqr=bqr))
        if not allowed:
            return error_response

        data = pendencias_gravacao.preparar(entries, resumir=_pendencia_entries_summary)
        _pendencias.salvar(bqr, data, comentario=(payload.get('comentario') or '').strip(),
                           colaborador=(payload.get('colaborador') or '').strip(), status=status, connect=_get_conn)
        return jsonify({'ok': True, 'pendencias': data['pendencias']})
    except Exception as error:
        return json_error(error, 500)


@bp.post('/logistica/reclamacoes/pendencias/corrigir')
@login_required
def log_reclamacoes_pendencias_corrigir():
    """Corrige Part Number (fluxo de seleção) e/ou Quantidade pedidos na pendência aberta do BQR de Logística.

    A correção reflete em Registros e Listas Mestras de Logística e no Galpão (app/bqr_corrections.py).
    """
    from app.bqr_corrections import CorrectionError, apply_logistica, build_updates

    payload = request.get_json(silent=True) or {}
    bqr = str(payload.get('bqr') or '').strip()
    if not bqr:
        return json_error('BQR é obrigatório.')
    try:
        ensure_pendencias_table()
        record_row = _load_current_record(bqr=bqr)
        allowed, error_response = _assert_record_access(record_row)
        if not allowed:
            return error_response
        pend_row = _pendencias.buscar(bqr, connect=_get_conn)
        if not pendencias_gravacao.aberta(pend_row):
            return json_error('Não existe pendência aberta para este ID.')
        pending_fields = pendencias_gravacao.campos_de_informacao(_load_pendencia_entries_from_row(pend_row))
        updates = build_updates(payload, {'bqr': bqr, 'marca': record_row['marca']}, pending_fields)
        totals = apply_logistica(bqr, updates)
        return jsonify({'ok': True, 'bqr': bqr, 'updated': totals, 'record': _record_snapshot(_load_current_record(bqr=bqr))})
    except CorrectionError as exc:
        return json_error(exc)
    except Exception as exc:
        return json_error(exc, 500)
