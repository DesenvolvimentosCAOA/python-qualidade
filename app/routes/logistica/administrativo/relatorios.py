import os

from flask import current_app, jsonify, render_template, request, send_file, session

from app.routes import bp, login_required
from app.routes.logistica.reclamacoes.id import _get_conn, _resolve_evidence_target_dir, ensure_id_logistica_tables
from app.routes.sqe.administrativo.relatorios import (
    _get_part_name_eng_by_pn,
    _report_collect_grid_placements,
    _report_image_paths_by_prefix,
    _report_inject_images_into_xlsx,
    _translate_batch,
)
from app.schema import schema_logistica as _schema_logistica
from app.services.logistica.administrativo.relatorios import (
    _canonical_log_tipo,
    _normalize_report_scope,
    _translate_text_or_original,
)
from app import paths
from app.services.logistica.administrativo import relatorios as _servico
from app.services.logistica.administrativo.relatorios import (
    REPORT_IMAGE_CELL_MAP,
    STATUS_TABLE,
)
from app.common.bancos import uma_vez_por_banco
from app.services import relatorio_status as _relatorio_status
from app.services.logistica.administrativo import relatorio_geracao as _relatorio_geracao
from app.web import responder


TEMPLATE_DIR = paths.XLSX_TEMPLATE_DIR
TEMPLATE_FILENAME = 'Template_Logistica.xlsx'
TEMPLATE_PATH = os.path.abspath(os.path.join(TEMPLATE_DIR, TEMPLATE_FILENAME))
REPORT_SORT_COLUMNS = {
    'id': 'i.id',
    'bqr': 'UPPER(COALESCE(i.bqr, ""))',
    'tipo_id': 'UPPER(COALESCE(i.tipo_id, ""))',
    'data': (
        "CASE "
        "WHEN i.data GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*' "
        "THEN substr(i.data,7,4)||'-'||substr(i.data,4,2)||'-'||substr(i.data,1,2) "
        "WHEN i.data GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*' "
        "THEN substr(i.data,1,10) ELSE '' END"
    ),
    'modelo': 'UPPER(COALESCE(i.modelo, ""))',
    'part_number': 'UPPER(COALESCE(i.part_number, ""))',
    'part_name': 'UPPER(COALESCE(i.part_name, ""))',
    'grupo_falha': 'UPPER(COALESCE(i.grupo_falha, ""))',
}


def _get_user_profile_by_username(username: str) -> dict:
    uname = str(username or '').strip()
    if not uname or not uname.isdigit():
        return {'nome': uname, 'cargo': '', 'colaborador': ''}
    try:
        from app.routes.usuarios.bd_usuarios import get_user_by_matricula

        user = get_user_by_matricula(int(uname)) or {}
    except Exception:
        user = {}
    nome = str(user.get('Nome') or '').strip()
    colaborador = str(user.get('Colaborador') or '').strip()
    cargo = str(user.get('Cargo') or '').strip()
    return {
        'nome': nome or colaborador or uname,
        'cargo': cargo,
        'colaborador': colaborador,
    }


def _get_logged_user_profile() -> dict:
    return _get_user_profile_by_username(session.get('username') or '')


def _find_template_path() -> str:
    return _servico._find_template_path(TEMPLATE_DIR=TEMPLATE_DIR, TEMPLATE_PATH=TEMPLATE_PATH)


def _ensure_relatorio_status_table() -> None:
    # DDL em app/schema/schema_logistica.py
    uma_vez_por_banco('relatorios_status_logistica', 'logistica', lambda: _schema_logistica.ensure_relatorios_status(connect=_get_conn))


def _list_report_rows(args) -> dict:
    _ensure_relatorio_status_table()
    ensure_id_logistica_tables()

    page = max(int(request.args.get('page') or args.get('page') or 1), 1)
    per_page = max(1, min(int(request.args.get('per_page') or args.get('per_page') or 20), 100))
    scope = _normalize_report_scope(args.get('scope') or 'todos')
    query = str(args.get('q') or '').strip()
    tipo = _canonical_log_tipo(args.get('tipo') or '')
    marca = str(args.get('marca') or '').strip()
    sort_by = str(args.get('sort_by') or 'id').strip().lower()
    sort_dir = str(args.get('sort_dir') or 'desc').strip().lower()
    if sort_dir not in {'asc', 'desc'}:
        sort_dir = 'desc'
    order_expr = REPORT_SORT_COLUMNS.get(sort_by, REPORT_SORT_COLUMNS['id'])

    where_parts = ["COALESCE(i.status_registro, 'ATIVO') <> 'CANCELADO'"]
    params: list[object] = []
    if query:
        like = f'%{query}%'
        where_parts.append('(' + ' OR '.join([
            'i.bqr LIKE ?',
            'i.part_number LIKE ?',
            'i.part_name LIKE ?',
            'i.modelo LIKE ?',
            'i.marca LIKE ?',
            'i.colaborador LIKE ?',
            'i.grupo_falha LIKE ?',
        ]) + ')')
        params.extend([like] * 7)
    if tipo and tipo != 'TODOS':
        where_parts.append('i.tipo_id = ?')
        params.append(tipo)
    if marca:
        where_parts.append('UPPER(TRIM(COALESCE(i.marca, ""))) = UPPER(TRIM(?))')
        params.append(marca)
    if scope == 'enviados':
        where_parts.append('(COALESCE(s.generated_count, 0) > 0 OR COALESCE(s.downloaded_count, 0) > 0)')
    elif scope == 'pendencias':
        where_parts.append('(COALESCE(s.generated_count, 0) = 0 AND COALESCE(s.downloaded_count, 0) = 0)')

    where_sql = ' WHERE ' + ' AND '.join(where_parts)
    offset = (page - 1) * per_page

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT COUNT(*) AS total
              FROM id_logistica i
              LEFT JOIN {STATUS_TABLE} s ON s.rid = i.id
            {where_sql}
            """,
            params,
        )
        total = int((cur.fetchone() or {'total': 0})['total'] or 0)

        cur.execute(
            f"""
            SELECT i.id, i.bqr, i.tipo_id, i.data, i.colaborador, i.marca, i.modelo,
                     i.part_number, i.part_name, COALESCE(i.grupo_falha, '') AS grupo_falha, i.status_registro,
                   COALESCE(s.generated_count, 0) AS generated_count,
                   COALESCE(s.downloaded_count, 0) AS downloaded_count,
                   COALESCE(s.generated_at, '') AS generated_at,
                   COALESCE(s.downloaded_at, '') AS downloaded_at
              FROM id_logistica i
              LEFT JOIN {STATUS_TABLE} s ON s.rid = i.id
            {where_sql}
             ORDER BY {order_expr} {sort_dir.upper()}, i.id DESC
             LIMIT ? OFFSET ?
            """,
            [*params, per_page, offset],
        )
        rows = cur.fetchall()

        cur.execute(
            """
            SELECT DISTINCT TRIM(COALESCE(i.marca, '')) AS marca
              FROM id_logistica i
             WHERE COALESCE(i.status_registro, 'ATIVO') <> 'CANCELADO'
               AND TRIM(COALESCE(i.marca, '')) <> ''
             ORDER BY UPPER(TRIM(COALESCE(i.marca, '')))
            """
        )
        marcas = [str(row['marca'] or '').strip() for row in cur.fetchall() if str(row['marca'] or '').strip()]
    finally:
        conn.close()

    items = []
    for row in rows:
        part_number = row['part_number'] or ''
        part_name_eng = _get_part_name_eng_by_pn(part_number) or ''
        items.append({
            'id': row['id'],
            'bqr': row['bqr'] or '',
            'tipo_id': row['tipo_id'] or '',
            'data': row['data'] or '',
            'colaborador': row['colaborador'] or '',
            'marca': row['marca'] or '',
            'modelo': row['modelo'] or '',
            'part_number': part_number,
            'part_name': row['part_name'] or '',
            'grupo_falha': row['grupo_falha'] or '',
            'status_registro': row['status_registro'] or '',
            'part_name_eng': part_name_eng,
            'report_status': {
                'generated': int(row['generated_count'] or 0) > 0,
                'downloaded': int(row['downloaded_count'] or 0) > 0,
                'generated_at': row['generated_at'] or '',
                'downloaded_at': row['downloaded_at'] or '',
            },
        })

    return {
        'ok': True,
        'items': items,
        'count': len(items),
        'total': total,
        'page': page,
        'per_page': per_page,
        'scope': scope,
        'filters': {
            'marcas': marcas,
        },
    }
def _report_evidence_dir(bqr: str, tipo_id: str) -> str:
    return _servico._report_evidence_dir(
        bqr,
        tipo_id,
        _resolve_evidence_target_dir=_resolve_evidence_target_dir)


def _log_report_image_event(level: str, message: str, **context) -> None:
    logger = getattr(current_app, 'logger', None)
    if logger is None:
        return
    details = ' '.join(f'{key}={value!r}' for key, value in context.items() if value not in (None, ''))
    text = message if not details else f'{message} | {details}'
    log_method = getattr(logger, str(level or 'info').lower(), logger.info)
    log_method(text)


def _collect_report_image_placements(bqr: str, tipo_id: str) -> list[dict]:
    return _servico._collect_report_image_placements(
        bqr,
        tipo_id,
        _log_report_image_event=_log_report_image_event,
        _report_collect_grid_placements=_report_collect_grid_placements,
        _report_evidence_dir=_report_evidence_dir,
        _report_image_paths_by_prefix=_report_image_paths_by_prefix)


def _mark_relatorio_generated(rid: int) -> None:
    return _servico._mark_relatorio_generated(
        rid,
        _ensure_relatorio_status_table=_ensure_relatorio_status_table,
        _get_conn=_get_conn)


def _mark_relatorio_downloaded(rid: int) -> None:
    return _servico._mark_relatorio_downloaded(
        rid,
        _ensure_relatorio_status_table=_ensure_relatorio_status_table,
        _get_conn=_get_conn)


@bp.route('/logistica/administrativo/relatorios')
@login_required
def log_relatorios():
    _ensure_relatorio_status_table()
    return render_template('logistica/administrativo/relatorios.html', system_name='logistica')


@bp.get('/logistica/administrativo/relatorios/data')
@login_required
def log_relatorios_data():
    try:
        return jsonify(_list_report_rows(request.args))
    except Exception as error:
        return jsonify({'ok': False, 'error': str(error)}), 500


@bp.get('/logistica/administrativo/relatorios/status')
@login_required
def log_relatorios_status():
    corpo, status = _relatorio_status.consultar(
        request.args, ensure_tabela=_ensure_relatorio_status_table, get_conn=_get_conn, tabela=STATUS_TABLE)
    return responder(corpo, status)


@bp.post('/logistica/administrativo/relatorios/<int:rid>/mark-downloaded')
@login_required
def log_relatorios_mark_downloaded(rid: int):
    try:
        _mark_relatorio_downloaded(rid)
        return jsonify({'ok': True, 'rid': rid})
    except Exception as error:
        return jsonify({'ok': False, 'error': str(error)}), 500


@bp.post('/logistica/administrativo/relatorios/translate')
@login_required
def log_relatorios_translate():
    payload = request.get_json(silent=True) or {}
    text = (payload.get('text') or '').strip()
    source = (payload.get('source') or 'pt').strip() or 'pt'
    target = (payload.get('target') or 'en').strip() or 'en'
    if not text:
        return jsonify({'ok': False, 'error': 'Texto vazio'}), 400
    try:
        translated = _translate_batch([text], source=source, target=target)
        return jsonify({'ok': True, 'text_translated': translated[0] if translated else ''})
    except Exception as error:
        return jsonify({'ok': False, 'error': str(error)}), 500


@bp.post('/logistica/administrativo/relatorios/<int:rid>/xlsx')
@login_required
def log_relatorios_xlsx(rid: int):
    ensure_id_logistica_tables()
    corpo, status = _relatorio_geracao.gerar_xlsx(
        rid, request.get_json(silent=True),
        get_conn=_get_conn,
        caminho_modelo=_find_template_path,
        traduzir=_translate_text_or_original,
        part_name_eng=_get_part_name_eng_by_pn,
        perfil_do_usuario=_get_user_profile_by_username,
        perfil_logado=_get_logged_user_profile,
        coletar_imagens=_collect_report_image_placements,
        inserir_imagens=_report_inject_images_into_xlsx,
        marcar_gerado=_mark_relatorio_generated,
        registrar=_log_report_image_event)
    return send_file(**corpo) if status == 200 else responder(corpo, status)
