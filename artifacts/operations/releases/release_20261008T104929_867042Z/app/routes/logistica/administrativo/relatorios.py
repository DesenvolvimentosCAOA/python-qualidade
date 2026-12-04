import os
import sqlite3
import unicodedata
from io import BytesIO

from flask import current_app, jsonify, render_template, request, send_file, session
from openpyxl import Workbook, load_workbook

from app.routes import bp, login_required
from app.routes.logistica.reclamacoes.id import _get_conn, _resolve_evidence_target_dir, ensure_id_logistica_tables
from app.routes.sqe.administrativo.relatorios import (
    _fmt_date_ddmmyyyy,
    _get_part_name_eng_by_pn,
    _report_collect_grid_placements,
    _report_image_paths_by_prefix,
    _report_inject_images_into_xlsx,
    _translate_batch,
)
from app.timezone_utils import brasilia_date_br, brasilia_timestamp


TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), '../../../../assets/xlsx')
TEMPLATE_FILENAME = 'Template_Logistica.xlsx'
TEMPLATE_PATH = os.path.abspath(os.path.join(TEMPLATE_DIR, TEMPLATE_FILENAME))
STATUS_TABLE = 'relatorios_status_logistica'
REPORT_IMAGE_CELL_MAP = {
    'pack_list': 'C13',
    'embalagem': 'E13',
    'evidencias': 'E14',
}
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


def _canonical_log_tipo(value: str) -> str:
    raw = unicodedata.normalize('NFKD', str(value or '')).encode('ascii', 'ignore').decode('ascii').strip().lower()
    if raw in {'log i', 'logi'} or raw.startswith('melh') or raw.startswith('improv'):
        return 'LOG I'
    if raw in {'log c', 'logc'} or raw.startswith('repo') or raw.startswith('claim'):
        return 'LOG C'
    if raw.startswith('cancel'):
        return 'CANCELADO'
    return str(value or '').strip().upper()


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


def _translate_text_or_original(value: str, source: str = 'auto', target: str = 'en') -> str:
    text = str(value or '').strip()
    if not text:
        return ''
    try:
        translated = _translate_batch([text], source=source, target=target)
        return str((translated or [text])[0] or text)
    except Exception:
        return text


def _find_template_path() -> str:
    try:
        if os.path.isfile(TEMPLATE_PATH):
            return TEMPLATE_PATH
        if not os.path.isdir(TEMPLATE_DIR):
            return ''
        for name in os.listdir(TEMPLATE_DIR):
            normalized = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode('ascii').lower().strip()
            if normalized.startswith('template_logistica'):
                candidate = os.path.abspath(os.path.join(TEMPLATE_DIR, name))
                if os.path.isfile(candidate):
                    return candidate
        return ''
    except Exception:
        return ''


def _ensure_relatorio_status_table() -> None:
    marcas: list[str] = []
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {STATUS_TABLE} (
                rid INTEGER PRIMARY KEY,
                generated_at TEXT,
                generated_count INTEGER NOT NULL DEFAULT 0,
                downloaded_at TEXT,
                downloaded_count INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def _normalize_report_scope(value: str) -> str:
    raw = unicodedata.normalize('NFKD', str(value or '')).encode('ascii', 'ignore').decode('ascii').strip().lower()
    if raw in {'enviados', 'gerados', 'sent'}:
        return 'enviados'
    if raw in {'pendencias', 'pendentes', 'pending'}:
        return 'pendencias'
    return 'todos'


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
    try:
        folder_path, _tipo_dir = _resolve_evidence_target_dir(bqr or '', tipo_id or '')
    except Exception:
        return ''
    return folder_path if os.path.isdir(folder_path) else ''


def _log_report_image_event(level: str, message: str, **context) -> None:
    logger = getattr(current_app, 'logger', None)
    if logger is None:
        return
    details = ' '.join(f'{key}={value!r}' for key, value in context.items() if value not in (None, ''))
    text = message if not details else f'{message} | {details}'
    log_method = getattr(logger, str(level or 'info').lower(), logger.info)
    log_method(text)


def _collect_report_image_placements(bqr: str, tipo_id: str) -> list[dict]:
    evidence_dir = _report_evidence_dir(bqr, tipo_id)
    if not evidence_dir:
        _log_report_image_event('warning', 'Relatorio da Logistica sem pasta de evidencia para o BQR', bqr=bqr, tipo_id=tipo_id)
        return []

    grouped_images = {
        'pack_list': _report_image_paths_by_prefix(evidence_dir, ('pack',)),
        'embalagem': _report_image_paths_by_prefix(evidence_dir, ('package',)),
        'evidencias': _report_image_paths_by_prefix(evidence_dir, ('evidence', 'evidencia', 'evidencias', 'evd')),
    }
    grouped_counts = {group_key: len(paths or []) for group_key, paths in grouped_images.items()}
    _log_report_image_event('info', 'Relatorio da Logistica encontrou imagens de evidencia', bqr=bqr, tipo_id=tipo_id, evidence_dir=evidence_dir, groups=grouped_counts)

    placements: list[dict] = []
    placements.extend(_report_collect_grid_placements(grouped_images['pack_list'], 'C13', 220, 135, 'Pack List', max_cols=2))
    placements.extend(_report_collect_grid_placements(grouped_images['embalagem'], 'E13', 220, 135, 'Embalagem', max_cols=2))
    placements.extend(_report_collect_grid_placements(grouped_images['evidencias'], 'E14', 220, 135, 'Evidencia', max_cols=2))

    placement_prefix_map = {
        'pack_list': 'Pack List',
        'embalagem': 'Embalagem',
        'evidencias': 'Evidencia',
    }

    for group_key, cell_ref in REPORT_IMAGE_CELL_MAP.items():
        name_prefix = placement_prefix_map[group_key]
        _log_report_image_event(
            'info',
            'Relatorio da Logistica preparou imagens para injecao no XLSX',
            bqr=bqr,
            tipo_id=tipo_id,
            group=group_key,
            cell=cell_ref,
            source_count=len(grouped_images.get(group_key) or []),
            placement_count=len([placement for placement in placements if str(placement.get('name') or '').startswith(name_prefix)]),
        )
    return placements


def _mark_relatorio_generated(rid: int) -> None:
    if not rid:
        return
    _ensure_relatorio_status_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"UPDATE {STATUS_TABLE} SET generated_at=?, generated_count=COALESCE(generated_count,0)+1 WHERE rid=?",
            (brasilia_timestamp(), int(rid)),
        )
        if cur.rowcount == 0:
            cur.execute(
                f"INSERT INTO {STATUS_TABLE} (rid, generated_at, generated_count, downloaded_at, downloaded_count) VALUES (?, ?, 1, '', 0)",
                (int(rid), brasilia_timestamp()),
            )
        conn.commit()
    finally:
        conn.close()


def _mark_relatorio_downloaded(rid: int) -> None:
    if not rid:
        return
    _ensure_relatorio_status_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"UPDATE {STATUS_TABLE} SET downloaded_at=?, downloaded_count=COALESCE(downloaded_count,0)+1 WHERE rid=?",
            (brasilia_timestamp(), int(rid)),
        )
        if cur.rowcount == 0:
            cur.execute(
                f"INSERT INTO {STATUS_TABLE} (rid, generated_at, generated_count, downloaded_at, downloaded_count) VALUES (?, '', 0, ?, 1)",
                (int(rid), brasilia_timestamp()),
            )
        conn.commit()
    finally:
        conn.close()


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
    try:
        _ensure_relatorio_status_table()
        raw_ids = (request.args.get('ids') or '').strip()
        if not raw_ids:
            return jsonify({'ok': True, 'statuses': {}})

        ids = []
        seen = set()
        for part in raw_ids.split(','):
            token = (part or '').strip()
            if not token.isdigit():
                continue
            rid = int(token)
            if rid > 0 and rid not in seen:
                ids.append(rid)
                seen.add(rid)
        if not ids:
            return jsonify({'ok': True, 'statuses': {}})

        placeholders = ','.join(['?'] * len(ids))
        conn = _get_conn()
        try:
            cur = conn.cursor()
            cur.execute(
                f"SELECT rid, generated_at, generated_count, downloaded_at, downloaded_count FROM {STATUS_TABLE} WHERE rid IN ({placeholders})",
                ids,
            )
            rows = cur.fetchall()
        finally:
            conn.close()

        statuses = {str(rid): {'generated': False, 'downloaded': False, 'generated_at': '', 'downloaded_at': ''} for rid in ids}
        for row in rows:
            statuses[str(row['rid'])] = {
                'generated': int(row['generated_count'] or 0) > 0,
                'downloaded': int(row['downloaded_count'] or 0) > 0,
                'generated_at': row['generated_at'] or '',
                'downloaded_at': row['downloaded_at'] or '',
            }
        return jsonify({'ok': True, 'statuses': statuses})
    except Exception as error:
        return jsonify({'ok': False, 'error': str(error)}), 500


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
    payload = request.get_json(silent=True) or {}
    ensure_id_logistica_tables()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT * FROM id_logistica WHERE id=?', (rid,))
        row = cur.fetchone()
        if not row:
            return jsonify({'ok': False, 'error': 'ID not found'}), 404
        item = dict(row)
    finally:
        conn.close()

    if str(item.get('status_registro') or '').strip().upper() == 'CANCELADO':
        return jsonify({'ok': False, 'error': 'Nao e permitido gerar relatorio para ID cancelado.'}), 409

    tipo_id = _canonical_log_tipo(item.get('tipo_id') or '')
    bqr_value = item.get('bqr') or ''
    part_number = item.get('part_number') or ''
    part_name = _get_part_name_eng_by_pn(part_number) or item.get('part_name') or ''
    title_value = ' '.join([part for part in [bqr_value, part_number, part_name] if str(part or '').strip()]).strip()
    id_issuer_profile = _get_user_profile_by_username(item.get('created_by') or '')
    report_issuer_profile = _get_logged_user_profile()
    id_issuer_cargo_en = _translate_text_or_original(id_issuer_profile.get('cargo') or '', source='auto', target='en')
    predio_en = _translate_text_or_original(item.get('predio') or '', source='auto', target='en')
    origem_en = _translate_text_or_original(item.get('origem') or '', source='auto', target='en')

    wb = None
    template_path = _find_template_path()
    if template_path:
        try:
            wb = load_workbook(template_path, keep_vba=template_path.lower().endswith('.xlsm'), data_only=False)
        except Exception:
            wb = None
    if wb is None:
        wb = Workbook()

    ws = wb.active
    try:
        for sheet_name in wb.sheetnames:
            normalized = unicodedata.normalize('NFKD', sheet_name).encode('ascii', 'ignore').decode('ascii').lower().strip()
            if 'logistica' in normalized or 'relatorio' in normalized or 'report' in normalized:
                ws = wb[sheet_name]
                break
    except Exception:
        ws = wb.active

    modo_falha = (payload.get('modo_falha') or item.get('modo_falha') or '').strip()
    descricao_problema = (payload.get('descricao_problema') or item.get('descricao_problema') or '').strip()

    def _set(cell_ref: str, value):
        try:
            ws[cell_ref] = value
        except Exception:
            return

    _set('B3', item.get('marca') or '')
    _set('B2', title_value)
    _set('C3', 'LOGISTIC REPORT - CLAIM' if tipo_id == 'LOG C' else 'LOGISTIC REPORT - IMPROVEMENT')
    _set('G4', bqr_value)
    _set('C5', part_number)
    _set('C6', part_name)
    _set('C7', item.get('modelo') or '')
    _set('E5', item.get('lote') or '')
    _set('E6', item.get('lote_case') or '')
    _set('E7', item.get('qtde') or '')
    _set('E8', id_issuer_cargo_en)
    _set('E9', predio_en)
    _set('E10', origem_en)
    _set('G5', _fmt_date_ddmmyyyy(item.get('data') or '') or (item.get('data') or ''))
    _set('G6', brasilia_date_br())
    _set('E11', modo_falha)
    _set('E12', descricao_problema)
    _set('C18', 'FULL PART REQUEST' if tipo_id == 'LOG C' else 'WE REQUEST THE IMPROVEMENT REPORT AND BREAK POINT')
    _set('G21', report_issuer_profile.get('cargo') or '')
    _set('G22', report_issuer_profile.get('nome') or '')

    image_placements = _collect_report_image_placements(bqr_value, item.get('tipo_id') or '')
    ws.row_dimensions[13].height = max(float(ws.row_dimensions[13].height or 0), 110.0)
    ws.row_dimensions[14].height = max(float(ws.row_dimensions[14].height or 0), 110.0)

    output = BytesIO()
    _log_report_image_event('info', 'Relatorio da Logistica iniciando save do workbook', rid=rid, bqr=bqr_value, image_placements=len(image_placements))
    wb.save(output)
    xlsx_bytes = output.getvalue()
    sheet_path = str(getattr(ws, 'path', '') or '').lstrip('/')
    xlsx_bytes = _report_inject_images_into_xlsx(xlsx_bytes, sheet_path, image_placements)
    output = BytesIO(xlsx_bytes)
    output.seek(0)
    _log_report_image_event('info', 'Relatorio da Logistica workbook salvo com sucesso', rid=rid, bqr=bqr_value, output_size=len(xlsx_bytes), sheet_path=sheet_path)
    _mark_relatorio_generated(rid)

    safe_title = str(title_value or f'ID{rid}').replace('/', '-').replace('\\', '-').replace(' ', '_')
    safe_pn = str(part_number or '').replace('/', '-').replace('\\', '-').replace(' ', '_')
    file_name = '_'.join([part for part in [safe_title, safe_pn] if part]) + '.xlsx'
    if file_name == '.xlsx':
        file_name = f'logistica_report_{rid}.xlsx'

    return send_file(
        output,
        as_attachment=True,
        download_name=file_name,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )