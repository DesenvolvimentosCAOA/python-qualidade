import sqlite3
from flask import render_template, jsonify, request
from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required
from .id import DB_PATH as SQE_DB_PATH, _get_logged_user_colaborador, _get_logged_username, ensure_id_ckd_tables, ensure_id_subpartes_tables
from app.common.paging import paginate_items as _paginate_items, parse_int_arg as _parse_int_arg, page_payload
from app.common.sql import record_belongs_to_user as _record_belongs_to_user
from app.common.text import normalize_token as _normalize_token
from app.common.capacidades import PENDENCIAS_GERIR, pode
from app.schema import schema_sqe as _schema_sqe
from app.common.reclamacoes import normalize_pendencia_type as _normalize_pendencia_type, PENDENCIA_TYPE_EVIDENCIA, PENDENCIA_TYPE_INFO
from app.services.sqe.reclamacoes.pendencias import (
    PENDENCIA_EVIDENCE_ITEMS,
    PENDENCIA_FIELD_ITEMS,
    _apply_reclamacao_filters,
    _apply_source_pendencia_constraints,
    _item_options_for_type,
)
from app.services.sqe.reclamacoes import pendencias as _servico, pendencias_gravacao
from app.web import json_error

# Usa a mesma base de dados dos demais módulos
DB_PATH = SQE_DB_PATH


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


PENDENCIA_TYPE_LABELS = {
    PENDENCIA_TYPE_EVIDENCIA: 'Falta Evidência',
    PENDENCIA_TYPE_INFO: 'Informações Incoerentes/Erradas',
}

PENDENCIA_TYPE_ORDER = [
    PENDENCIA_TYPE_EVIDENCIA,
    PENDENCIA_TYPE_INFO,
]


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


def _load_current_record(*, rid=None, bqr=None, source=None):
    return _servico._load_current_record(
        rid=rid,
        bqr=bqr,
        source=source,
        _get_conn=_get_conn,
        ensure_id_ckd_tables=ensure_id_ckd_tables,
        ensure_id_subpartes_tables=ensure_id_subpartes_tables)


def _assert_record_access(row: sqlite3.Row):
    if not row:
        return False, (jsonify({'ok': False, 'error': 'ID não encontrado no Atual.'}), 404)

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
    ensure_id_ckd_tables()
    ensure_id_subpartes_tables()
    ensure_pendencias_table()
    can_manage_all = _can_manage_all_current_ids()
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    query = (search_term or '').strip().lower()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
                 SELECT i.id,
                       i.bqr,
                       i.tipo_id,
                       i.data,
                       i.colaborador,
                       i.created_by,
                       i.marca,
                       i.modelo,
                       i.part_number,
                       i.part_name,
                       COALESCE(i.status_registro, 'ATIVO') AS status_registro,
                       i.source_table,
                       p.tipo_pendencia,
                       p.item_pendencia,
                       p.pendencias_json,
                       p.comentario,
                       p.status AS pendencia_status,
                       p.data_abertura,
                       p.data_fechamento
                   FROM (
                        SELECT id,
                             COALESCE(bqr, '') AS bqr,
                             COALESCE(tipo_id, '') AS tipo_id,
                             COALESCE(data, '') AS data,
                             COALESCE(colaborador, '') AS colaborador,
                             COALESCE(created_by, '') AS created_by,
                             COALESCE(marca, '') AS marca,
                             COALESCE(modelo, '') AS modelo,
                             COALESCE(part_number, '') AS part_number,
                             COALESCE(part_name, '') AS part_name,
                             COALESCE(status_registro, 'ATIVO') AS status_registro,
                             'id_ckd' AS source_table
                         FROM id_ckd

                        UNION ALL

                        SELECT id,
                             COALESCE("BQR", '') AS bqr,
                             'SUB-PARTES' AS tipo_id,
                             COALESCE("Data", '') AS data,
                             COALESCE("Colaborador", '') AS colaborador,
                             COALESCE(created_by, '') AS created_by,
                             COALESCE("Marca", '') AS marca,
                             COALESCE("Modelo", '') AS modelo,
                             COALESCE("part_number", '') AS part_number,
                             COALESCE("part_name", '') AS part_name,
                             COALESCE(status_registro, 'ATIVO') AS status_registro,
                             'id_subpartes' AS source_table
                         FROM id_subpartes
                   ) i
                   LEFT JOIN pendencias_sqe p ON p.bqr = i.bqr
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
            'source_table': row['source_table'] or 'id_ckd',
        })
    return items, can_manage_all


def ensure_pendencias_table():
    # DDL em app/schema/schema_sqe.py
    _schema_sqe.ensure_pendencias(connect=_get_conn)


@bp.route('/sqe/reclamacoes/pendencias')
@login_required
def sq_reclamacoes_pendencias():
    return render_template(
        'sqe/reclamacoes/pendencias.html',
        system_name='sqe',
        can_manage_all=_can_manage_all_current_ids(),
    )


@bp.get('/sqe/reclamacoes/pendencias/data')
@login_required
def sq_reclamacoes_pendencias_data():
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
    except Exception as e:
        return json_error(e, 500)


def _entries_from_payload(payload: dict) -> list[dict]:
    return _normalize_pendencias_payload(payload.get('pendencias'), (payload.get('tipo_pendencia') or '').strip(),
                                         (payload.get('item_pendencia') or '').strip())


def _prepare_entries(entries: list[dict], row) -> dict:
    source_table = row['source_table'] if isinstance(row, sqlite3.Row) else ''
    return pendencias_gravacao.preparar(_apply_source_pendencia_constraints(entries, source_table),
                                        resumir=_pendencia_entries_summary)


@bp.post('/sqe/reclamacoes/pendencias/open')
@login_required
def sq_reclamacoes_pendencias_open():
    """Abre uma nova pendência para um BQR existente no Atual (CKD ou Subparte).

    Body JSON esperado:
    {
      // uma das duas chaves para localizar o registro atual
      "id": 123,                // ID numérico em id_ckd (preferencial) ou
      "bqr": "BQRC 123/25S",   // BQR existente em id_ckd

      "tipo_pendencia": "...",
      "comentario": "...",
      "colaborador": "..."      // opcional; pode ser obtido da sessão em evolução
    }
    """
    try:
        ensure_pendencias_table()
        payload = request.get_json(silent=True) or {}
        rid = payload.get('id')
        rbqr = (payload.get('bqr') or '').strip()
        source = (payload.get('source') or payload.get('source_table') or '').strip()
        try:
            entries = _entries_from_payload(payload)
        except ValueError as val_err:
            return json_error(val_err)
        if not rid and not rbqr:
            return json_error('Informe id ou bqr para localizar o registro atual.')

        row = _load_current_record(rid=rid if rid else None, bqr=rbqr if not rid else None, source=source)
        allowed, error_response = _assert_record_access(row)
        if not allowed:
            return error_response
        try:
            data = _prepare_entries(entries, row)
        except ValueError as val_err:
            return json_error(val_err)

        bqr_val = row['bqr'] if isinstance(row, sqlite3.Row) else row[0]
        pendencias_gravacao.abrir(bqr_val, data, comentario=(payload.get('comentario') or '').strip(),
                                  colaborador=(payload.get('colaborador') or '').strip(), connect=_get_conn)
        return jsonify({'ok': True, 'bqr': bqr_val, 'status': 'ABERTA', 'pendencias': data['pendencias']})
    except Exception as e:
        return json_error(e, 500)


def _record_snapshot(row) -> dict:
    return _servico._record_snapshot(row, _get_conn=_get_conn)


@bp.get('/sqe/reclamacoes/pendencias/get')
@login_required
def sq_reclamacoes_pendencias_get():
    """Obtém a pendência por BQR, se existir."""
    try:
        ensure_pendencias_table()
        ensure_id_ckd_tables()
        bqr = (request.args.get('bqr') or '').strip()
        if not bqr:
            return json_error('Parâmetro bqr é obrigatório')

        record_row = _load_current_record(bqr=bqr)
        allowed, error_response = _assert_record_access(record_row)
        if not allowed:
            return error_response

        row = pendencias_gravacao.buscar(bqr, connect=_get_conn)
        record = _record_snapshot(record_row)
        if not row:
            return jsonify({'ok': True, 'item': None, 'record': record})
        item = dict(row)
        item.update(_pendencia_entries_summary(_load_pendencia_entries_from_row(row)))
        return jsonify({'ok': True, 'item': item, 'record': record})
    except Exception as e:
        return json_error(e, 500)


@bp.get('/sqe/reclamacoes/pendencias/status')
@login_required
def sq_reclamacoes_pendencias_status():
    try:
        ensure_pendencias_table()
        bqrs = pendencias_gravacao.bqrs_da_consulta(request.args.get('bqrs'))
        statuses = pendencias_gravacao.situacao_por_bqr(bqrs, connect=_get_conn, montar=_pendencia_status_payload_from_row)
        return jsonify({'ok': True, 'statuses': statuses})
    except Exception as e:
        return json_error(e, 500)


@bp.post('/sqe/reclamacoes/pendencias/save')
@login_required
def sq_reclamacoes_pendencias_save():
    """Cria/atualiza a pendência de um BQR (BQR como chave lógica).

    - Valida que o BQR exista na tabela Atual (id_ckd ou id_subpartes), não aceita BQRs somente no arquivo.
    - Se não existir pendência: insere com data_abertura=agora; data_fechamento NULL (exceto status FECHADA → data_fechamento=agora)
    - Se existir: atualiza campos; ajusta data_fechamento conforme status (FECHADA => agora, caso contrário NULL)
    """
    try:
        ensure_pendencias_table()
        payload = request.get_json(silent=True) or {}
        bqr = (payload.get('bqr') or '').strip()
        status = (payload.get('status') or 'ABERTA').strip().upper()
        if not bqr:
            return json_error('BQR é obrigatório')
        try:
            entries = _entries_from_payload(payload)
        except ValueError as val_err:
            return json_error(val_err)

        record_row = _load_current_record(bqr=bqr)
        allowed, error_response = _assert_record_access(record_row)
        if not allowed:
            return error_response
        try:
            data = _prepare_entries(entries, record_row)
        except ValueError as val_err:
            return json_error(val_err)

        pendencias_gravacao.salvar(bqr, data, comentario=(payload.get('comentario') or '').strip(),
                                   colaborador=(payload.get('colaborador') or '').strip(), status=status,
                                   connect=_get_conn)
        return jsonify({'ok': True, 'pendencias': data['pendencias']})
    except Exception as e:
        return json_error(e, 500)


@bp.post('/sqe/reclamacoes/pendencias/corrigir')
@login_required
def sq_reclamacoes_pendencias_corrigir():
    """Corrige Part Number (fluxo de seleção) e/ou Quantidade pedidos na pendência aberta do BQR.

    A correção reflete em Registros, Listas Mestras e Galpão (app/bqr_corrections.py).
    """
    from app.bqr_corrections import CorrectionError, apply_sqe, build_updates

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
        pend_row = pendencias_gravacao.buscar(bqr, connect=_get_conn)
        if not pendencias_gravacao.aberta(pend_row):
            return json_error('Não existe pendência aberta para este ID.')
        pending_fields = pendencias_gravacao.campos_de_informacao(_load_pendencia_entries_from_row(pend_row))
        updates = build_updates(payload, {'bqr': bqr, 'marca': record_row['marca']}, pending_fields)
        totals = apply_sqe(bqr, updates)
        return jsonify({'ok': True, 'bqr': bqr, 'updated': totals, 'record': _record_snapshot(_load_current_record(bqr=bqr))})
    except CorrectionError as exc:
        return json_error(exc)
    except Exception as exc:
        return json_error(exc, 500)
