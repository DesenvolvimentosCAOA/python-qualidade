from flask import jsonify, render_template, request
from app.access_control import get_profile_and_permissions
from app.common.capacidades import RECLAMACOES_CANCELAR_APOS_RELATORIO, pode
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp
from .id import _get_conn, _get_logged_user_colaborador, _get_logged_username, ensure_id_ckd_tables, ensure_id_subpartes_tables
from .pendencias import _can_manage_all_current_ids, _record_belongs_to_user
from ..administrativo.relatorios import _ensure_relatorio_status_table
from app.common.paging import paginate_items as _paginate_items, parse_int_arg as _parse_int_arg, page_payload
from app.common.reclamacoes import normalize_cancel_action as _normalize_cancel_action
from app.services.sqe.reclamacoes import cancelamento as _servico, cancelamento_acao
from app.web import json_error
from app.common.reclamacoes import filtrar_reclamacoes as _apply_reclamacao_filters


def _can_admin_cancel_any_id() -> bool:
    profile, _perms = get_profile_and_permissions()
    return pode(profile, RECLAMACOES_CANCELAR_APOS_RELATORIO)


@bp.route('/sqe/reclamacoes/cancelamento')
@login_required
def sq_reclamacoes_cancelamento():
    can_manage_all = _can_manage_all_current_ids() or _can_admin_cancel_any_id()
    allow_cancel_after_report = _can_admin_cancel_any_id()
    return render_template(
        'sqe/reclamacoes/cancelamento.html',
        system_name='sqe',
        can_manage_all=can_manage_all,
        allow_cancel_after_report=allow_cancel_after_report,
    )


def _fetch_visible_current_records(search_term: str = '') -> tuple[list[dict], bool]:
    ensure_id_ckd_tables()
    ensure_id_subpartes_tables()
    _ensure_relatorio_status_table()
    allow_cancel_after_report = _can_admin_cancel_any_id()
    can_manage_all = _can_manage_all_current_ids() or allow_cancel_after_report
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    query = (search_term or '').strip().lower()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
              SELECT src.id,
                    src.bqr,
                    src.tipo_id,
                    src.data,
                    src.colaborador,
                    src.created_by,
                    src.marca,
                    src.modelo,
                    src.part_number,
                    src.part_name,
                    src.qtde,
                    src.status_registro,
                    src.cancelado_em,
                    src.cancelado_por,
                    src.source_table,
                   COALESCE(rs.generated_at, '') AS report_generated_at,
                   COALESCE(rs.generated_count, 0) AS report_generated_count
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
                          COALESCE(qtde, 0) AS qtde,
                          COALESCE(status_registro, 'ATIVO') AS status_registro,
                          COALESCE(cancelado_em, '') AS cancelado_em,
                          COALESCE(cancelado_por, '') AS cancelado_por,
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
                          COALESCE("Qtd_Subparte", 0) AS qtde,
                          COALESCE(status_registro, 'ATIVO') AS status_registro,
                          COALESCE(cancelado_em, '') AS cancelado_em,
                          COALESCE(cancelado_por, '') AS cancelado_por,
                          'id_subpartes' AS source_table
                      FROM id_subpartes
                ) src
                LEFT JOIN relatorios_status rs ON rs.rid = src.id AND src.source_table = 'id_ckd'
               ORDER BY src.id DESC
            """
        )
        rows = cur.fetchall()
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
        report_generated = bool((row['report_generated_at'] or '').strip() or int(row['report_generated_count'] or 0) > 0)
        cancel_locked_reason = ''
        if report_generated and not allow_cancel_after_report:
            cancel_locked_reason = 'O relatório deste ID já foi gerado e ele não pode mais ser cancelado.'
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
            'status_registro': row['status_registro'] or 'ATIVO',
            'cancelado_em': row['cancelado_em'] or '',
            'cancelado_por': row['cancelado_por'] or '',
            'report_generated': report_generated,
            'report_generated_at': row['report_generated_at'] or '',
            'can_cancel': not cancel_locked_reason,
            'cancel_locked_reason': cancel_locked_reason,
            'source_table': row['source_table'] or 'id_ckd',
        })
    return items, can_manage_all


def _load_current_record(identifier, source_table: str = ''):
    return _servico._load_current_record(
        identifier,
        source_table,
        _get_conn=_get_conn,
        ensure_id_ckd_tables=ensure_id_ckd_tables,
        ensure_id_subpartes_tables=ensure_id_subpartes_tables)


def _check_record_access(row, action_key: str) -> tuple[str, int]:
    """('', 200) se permitido; senao (mensagem, status). A regra esta em cancelamento_acao.motivo_da_recusa."""
    if not row:
        return 'ID não encontrado no Atual.', 404
    _ensure_relatorio_status_table()
    admin = _can_admin_cancel_any_id()

    def dono():
        username = _get_logged_username()
        return _record_belongs_to_user(row, username, _get_logged_user_colaborador(username))

    recusa = cancelamento_acao.motivo_da_recusa(
        action_key, relatorio=cancelamento_acao.relatorio_gerado(row, connect=_get_conn), admin=admin,
        gerencia_todos=_can_manage_all_current_ids, dono=dono)
    return (recusa, 403) if recusa else ('', 200)


def _mark_master_cancelled(cur, bqr: str) -> None:
    # import tardio: lista_mestra importa o pacote de reclamacoes
    from app.routes.sqe.administrativo.lista_mestra import mark_master_reposicao_cancelado_by_bqr

    mark_master_reposicao_cancelado_by_bqr(cur, bqr)


@bp.get('/sqe/reclamacoes/cancelamento/data')
@login_required
def sq_reclamacoes_cancelamento_data():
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
    except Exception as e:
        return json_error(e, 500)


@bp.post('/sqe/reclamacoes/cancelamento/cancel')
@login_required
def sq_reclamacoes_cancelamento_cancel():
    """Cancela, devolve à produção ou manda para retrabalho (regra em services/sqe/reclamacoes/cancelamento_acao)."""
    try:
        ensure_id_ckd_tables()
        ensure_id_subpartes_tables()
        payload = request.get_json(silent=True) or {}
        rid = payload.get('id')
        bqr = (payload.get('bqr') or '').strip()
        source_table = (payload.get('source') or payload.get('source_table') or '').strip().lower()
        try:
            action_key = _normalize_cancel_action(payload.get('action') or payload.get('cancel_action'))
        except ValueError as exc:
            return json_error(exc)
        if rid is None and not bqr:
            return json_error('Informe o ID ou o BQR para cancelar.')

        row = _load_current_record(rid if rid is not None else bqr, source_table)
        error, status = _check_record_access(row, action_key)
        if error:
            return json_error(error, status)
        if cancelamento_acao.ja_cancelado(row):
            return json_error('Este ID já está cancelado.')

        resultado = cancelamento_acao.aplicar(
            row, action_key, usuario=_get_logged_username() or _get_logged_user_colaborador(),
            agora=brasilia_timestamp(), connect=_get_conn, marcar_lista_mestra=_mark_master_cancelled)
        return jsonify({'ok': True, **resultado})
    except Exception as e:
        return json_error(e, 500)
