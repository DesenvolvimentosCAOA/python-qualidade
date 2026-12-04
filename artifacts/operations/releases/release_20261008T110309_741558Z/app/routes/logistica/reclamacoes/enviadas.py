import mimetypes
import os
import sqlite3
import unicodedata
import io
import zipfile
from datetime import datetime

from flask import abort, jsonify, render_template, request, send_file, send_from_directory, url_for

from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required

from .id import (
    _bqr_slug_for_filename,
    _get_conn,
    _get_logged_user_colaborador,
    _get_logged_username,
    _next_available_file_path,
    _resolve_evidence_target_dir,
    ensure_id_logistica_tables,
)
from .pendencias import (
    PENDENCIA_TYPE_LABELS,
    _load_pendencia_entries_from_row,
    _pendencia_entries_summary,
    ensure_pendencias_table,
)


PENDENCIAS_TABLE = 'pendencias_logistica'
ALLOWED_VIEW_ALL_LEVELS = {
    'lideranca',
    'administrativo',
    'altalideranca',
    'avancado',
    'administrador',
}
SOURCE_TABLES = {
    'atual': 'id_logistica',
}
EVIDENCE_GROUP_META = [
    ('pack_list', 'Pack List'),
    ('embalagem', 'Embalagem'),
    ('evidencias', 'Evidências'),
]
EVIDENCE_PREFIX_TO_GROUP = {
    'pack': 'pack_list',
    'package': 'embalagem',
    'evidence': 'evidencias',
}
EVIDENCE_GROUP_TO_PREFIX = {
    'pack_list': 'pack',
    'embalagem': 'package',
    'evidencias': 'evidence',
}
PENDING_EVIDENCE_FORM_FIELDS = {
    'pack_list_files': 'pack_list',
    'embalagem_files': 'embalagem',
    'evidencias_files': 'evidencias',
}

DATE_PARSE_FORMATS = (
    '%Y-%m-%d',
    '%Y-%m-%d %H:%M',
    '%Y-%m-%d %H:%M:%S',
    '%d/%m/%Y',
    '%d/%m/%Y %H:%M',
    '%d/%m/%Y %H:%M:%S',
)


def _normalize_token(value: str) -> str:
    normalized = unicodedata.normalize('NFD', str(value or ''))
    normalized = normalized.encode('ascii', 'ignore').decode('ascii')
    return ''.join(ch for ch in normalized.lower().strip() if ch.isalnum())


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


def _can_view_all_records(profile: dict) -> bool:
    if profile.get('is_admin'):
        return True
    return _normalize_token(profile.get('nivel') or '') in ALLOWED_VIEW_ALL_LEVELS


def _record_belongs_to_user(row: sqlite3.Row, username: str, colaborador: str) -> bool:
    created_by = str(row['created_by'] or '').strip()
    owner_name = str(row['colaborador'] or '').strip()
    if username and created_by and created_by.casefold() == username.casefold():
        return True
    if colaborador and owner_name and owner_name.casefold() == colaborador.casefold():
        return True
    return False


def _assert_owner_access(row: sqlite3.Row) -> None:
    profile, _perms = get_profile_and_permissions()
    if _can_view_all_records(profile):
        return
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    if _record_belongs_to_user(row, username, colaborador):
        return
    abort(403)


def _fetch_pendencia_by_bqr(bqr: str) -> dict | None:
    ensure_pendencias_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"SELECT bqr, tipo_pendencia, item_pendencia, pendencias_json, comentario, status, data_abertura, data_fechamento FROM {PENDENCIAS_TABLE} WHERE bqr=?",
            (bqr,),
        )
        row = cur.fetchone()
    finally:
        conn.close()

    if not row:
        return None

    summary = _pendencia_entries_summary(_load_pendencia_entries_from_row(row))
    raw_type = str(row['tipo_pendencia'] or '').strip()
    return {
        'bqr': row['bqr'] or '',
        'tipo_pendencia': summary['tipo_pendencia'] or raw_type,
        'tipo_pendencia_label': summary['tipo_pendencia_label'] or PENDENCIA_TYPE_LABELS.get(raw_type, raw_type),
        'item_pendencia': summary['item_pendencia'] or (row['item_pendencia'] or ''),
        'item_pendencia_label': summary['item_pendencia_label'],
        'tipos_pendencia': summary['tipos_pendencia'],
        'tipos_pendencia_labels': summary['tipos_pendencia_labels'],
        'itens_pendencia': summary['itens_pendencia'],
        'itens_pendencia_labels': summary['itens_pendencia_labels'],
        'pendencias': summary['pendencias'],
        'comentario': row['comentario'] or '',
        'status': row['status'] or '',
        'data_abertura': row['data_abertura'] or '',
        'data_fechamento': row['data_fechamento'] or '',
    }


def _fetch_visible_records(search_term: str = '') -> tuple[list[dict], bool]:
    ensure_id_logistica_tables()
    ensure_pendencias_table()
    profile, _perms = get_profile_and_permissions()
    can_view_all = _can_view_all_records(profile)
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    query = (search_term or '').strip().lower()

    items: list[dict] = []
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT i.id AS id,
                   i.bqr AS bqr,
                   i.tipo_id AS tipo_id,
                   i.data AS data,
                   i.colaborador AS colaborador,
                   i.created_by AS created_by,
                   i.marca AS marca,
                   i.modelo AS modelo,
                   i.part_number AS part_number,
                   i.part_name AS part_name,
                   p.tipo_pendencia AS tipo_pendencia,
                   p.item_pendencia AS item_pendencia,
                   p.status AS pendencia_status
              FROM id_logistica i
              LEFT JOIN {PENDENCIAS_TABLE} p ON p.bqr = i.bqr
             WHERE COALESCE(i.status_registro, 'ATIVO') <> 'CANCELADO'
            """
        )
        rows = cur.fetchall()
        for row in rows:
            if not can_view_all and not _record_belongs_to_user(row, username, colaborador):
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

            items.append({
                'source': 'atual',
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
                'tipo_pendencia': row['tipo_pendencia'] or '',
                'item_pendencia': row['item_pendencia'] or '',
            })
    finally:
        conn.close()

    items.sort(key=lambda item: int(item.get('id') or 0), reverse=True)
    return items, can_view_all


def _get_record_or_404(source: str, rid: int, *, initialize: bool = True) -> sqlite3.Row:
    if initialize:
        ensure_id_logistica_tables()
    if (source or '').strip().lower() != 'atual':
        abort(404)
    table_name = SOURCE_TABLES.get((source or '').strip().lower())
    if not table_name:
        abort(404)

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT * FROM {table_name} WHERE id = ?', (rid,))
        row = cur.fetchone()
    finally:
        conn.close()

    if not row:
        abort(404)

    profile, _perms = get_profile_and_permissions()
    if not _can_view_all_records(profile):
        username = _get_logged_username()
        colaborador = _get_logged_user_colaborador(username)
        if not _record_belongs_to_user(row, username, colaborador):
            abort(403)
    return row


def _format_file_size(size_bytes: int) -> str:
    size = float(size_bytes or 0)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024 or unit == 'GB':
            if unit == 'B':
                return f'{int(size)} {unit}'
            return f'{size:.1f} {unit}'
        size /= 1024
    return '0 B'


def _detect_evidence_group(file_name: str) -> str:
    stem = os.path.splitext(file_name or '')[0]
    prefix = stem.split('-', 1)[0].strip().lower()
    return EVIDENCE_PREFIX_TO_GROUP.get(prefix, 'evidencias')


def _build_evidence_payload(source: str, row: sqlite3.Row) -> dict:
    folder_path, tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    groups = {
        key: {'key': key, 'label': label, 'items': []}
        for key, label in EVIDENCE_GROUP_META
    }
    total = 0

    if os.path.isdir(folder_path):
        for file_name in sorted(os.listdir(folder_path), key=str.lower):
            file_path = os.path.join(folder_path, file_name)
            if not os.path.isfile(file_path):
                continue
            group_key = _detect_evidence_group(file_name)
            mime_type, _enc = mimetypes.guess_type(file_name)
            media_kind = 'file'
            if (mime_type or '').startswith('image/'):
                media_kind = 'image'
            elif (mime_type or '').startswith('video/'):
                media_kind = 'video'
            groups[group_key]['items'].append({
                'name': file_name,
                'size': _format_file_size(os.path.getsize(file_path)),
                'kind': media_kind,
                'url': url_for('main.log_reclamacoes_enviadas_evidence_file', source=source, rid=row['id'], filename=file_name),
            })
            total += 1

    return {
        'folder': folder_path,
        'tipo_dir': tipo_dir,
        'total': total,
        'available': True,
        'message': '',
        'groups': [
            {
                'key': group['key'],
                'label': group['label'],
                'count': len(group['items']),
                'items': group['items'],
            }
            for group in groups.values()
        ],
    }


def _serialize_record(row: sqlite3.Row) -> dict:
    fields = [
        'id', 'bqr', 'tipo_id', 'id_ano', 'ano', 'data', 'colaborador', 'created_by',
        'marca', 'modelo', 'part_number', 'part_name', 'qtde', 'lote', 'lote_case',
        'origem', 'modo_falha', 'local_problema', 'predio', 'descricao_problema',
        'titulo_concatenado', 'status_registro', 'cancelado_em', 'cancelado_por',
    ]
    row_keys = set(row.keys())
    return {field: row[field] if field in row_keys else '' for field in fields}


@bp.route('/logistica/reclamacoes/enviadas')
@login_required
def log_reclamacoes_enviadas():
    _items, can_view_all = _fetch_visible_records()
    return render_template(
        'logistica/reclamacoes/enviadas.html',
        system_name='logistica',
        can_view_all=can_view_all,
    )


@bp.get('/logistica/reclamacoes/enviadas/data')
@login_required
def log_reclamacoes_enviadas_data():
    args = request.args
    page = _parse_int_arg(args.get('page'), 1, minimum=1, maximum=10_000)
    per_page = _parse_int_arg(args.get('per_page'), 20, minimum=5, maximum=200)

    items, can_view_all = _fetch_visible_records(args.get('q') or '')
    filtered, filter_options = _apply_reclamacao_filters(
        items,
        tipo_filter=args.get('tipo') or '',
        marca_filter=args.get('marca') or '',
        date_filter=args.get('data') or '',
    )
    pagination = _paginate_items(filtered, page, per_page)

    return jsonify({
        'ok': True,
        'can_view_all': can_view_all,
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
        'filters': filter_options,
    })


@bp.get('/logistica/reclamacoes/enviadas/<source>/<int:rid>/detail')
@login_required
def log_reclamacoes_enviadas_detail(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    profile, _perms = get_profile_and_permissions()
    can_upload_evidence = _can_view_all_records(profile) or _record_belongs_to_user(row, username, colaborador)
    return jsonify({
        'ok': True,
        'record': _serialize_record(row),
        'evidence': _build_evidence_payload(source, row),
        'pendencia': _fetch_pendencia_by_bqr(row['bqr'] or ''),
        'can_upload_evidence': can_upload_evidence,
    })


@bp.get('/logistica/reclamacoes/enviadas/<source>/<int:rid>/evidencias/<path:filename>')
@login_required
def log_reclamacoes_enviadas_evidence_file(source: str, rid: int, filename: str):
    row = _get_record_or_404(source, rid, initialize=False)
    safe_name = os.path.basename(filename or '')
    if safe_name != filename:
        abort(404)
    folder_path, _tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    file_path = os.path.join(folder_path, safe_name)
    if not os.path.isfile(file_path):
        abort(404)
    from app.evidence_media import send_evidence
    return send_evidence(folder_path, safe_name)


@bp.get('/logistica/reclamacoes/enviadas/<source>/<int:rid>/download-evidence-zip')
@login_required
def log_reclamacoes_enviadas_download_evidence_zip(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    folder_path, _tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    if not os.path.isdir(folder_path):
        return jsonify({'ok': False, 'error': 'Pasta de evidências não encontrada para este ID.'}), 404

    files_to_zip: list[tuple[str, str]] = []
    for file_name in sorted(os.listdir(folder_path), key=str.lower):
        safe_name = os.path.basename(file_name or '')
        if safe_name != file_name:
            continue
        file_path = os.path.join(folder_path, safe_name)
        if os.path.isfile(file_path):
            files_to_zip.append((safe_name, file_path))

    if not files_to_zip:
        return jsonify({'ok': False, 'error': 'Nenhuma evidência foi encontrada para download.'}), 404

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, mode='w', compression=zipfile.ZIP_DEFLATED) as archive:
        for safe_name, file_path in files_to_zip:
            archive.write(file_path, arcname=safe_name)
    zip_buffer.seek(0)

    id_token = str(row['id'] or rid)
    part_name_token = _bqr_slug_for_filename(row['part_name'] or '') or 'sem-partname'
    part_number_token = _bqr_slug_for_filename(row['part_number'] or '') or 'sem-partnumber'
    download_name = f'{id_token}-{part_name_token}-{part_number_token}.zip'
    return send_file(
        zip_buffer,
        mimetype='application/zip',
        as_attachment=True,
        download_name=download_name,
    )


@bp.post('/logistica/reclamacoes/enviadas/<source>/<int:rid>/create-folder')
@login_required
def log_reclamacoes_enviadas_create_folder(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    _assert_owner_access(row)
    folder_path, tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    existed = os.path.isdir(folder_path)
    os.makedirs(folder_path, exist_ok=True)
    return jsonify({'ok': True, 'exists': existed, 'folder': folder_path, 'tipo_dir': tipo_dir})


@bp.post('/logistica/reclamacoes/enviadas/<source>/<int:rid>/upload-evidence')
@login_required
def log_reclamacoes_enviadas_upload_evidence(source: str, rid: int):
    row = _get_record_or_404(source, rid)
    _assert_owner_access(row)

    folder_path, tipo_dir = _resolve_evidence_target_dir(row['bqr'] or '', row['tipo_id'] or '')
    os.makedirs(folder_path, exist_ok=True)

    bqr_slug = _bqr_slug_for_filename(row['bqr'] or '')
    if not bqr_slug:
        return jsonify({'ok': False, 'error': 'BQR inválido para nome de arquivo.'}), 400

    saved = []
    total_saved = 0
    for field_name, item_key in PENDING_EVIDENCE_FORM_FIELDS.items():
        prefix = EVIDENCE_GROUP_TO_PREFIX.get(item_key)
        if not prefix:
            continue
        files = [item for item in request.files.getlist(field_name) if item and (item.filename or '').strip()]
        if not files:
            continue
        for file_item in files:
            mime = (file_item.mimetype or '').lower()
            if mime and not (mime.startswith('image/') or mime.startswith('video/')):
                return jsonify({'ok': False, 'error': 'Apenas arquivos de imagem ou vídeo são permitidos.'}), 400
            ext = os.path.splitext(file_item.filename or '')[1] or ''
            stem = f'{prefix}-{bqr_slug}'
            out_path = _next_available_file_path(folder_path, stem, ext)
            file_item.save(out_path)
            saved.append({'item_pendencia': item_key, 'file_name': os.path.basename(out_path)})
            total_saved += 1

    if total_saved == 0:
        return jsonify({'ok': False, 'error': 'Selecione ao menos um arquivo para upload.'}), 400

    return jsonify({'ok': True, 'folder': folder_path, 'tipo_dir': tipo_dir, 'count': total_saved, 'saved': saved})
