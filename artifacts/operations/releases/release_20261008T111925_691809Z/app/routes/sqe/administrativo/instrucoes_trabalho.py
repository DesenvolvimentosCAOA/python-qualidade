from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from flask import abort, jsonify, render_template, request, send_file, session, url_for
from openpyxl import load_workbook

from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.sqe_operational_assets import (
    ASSET_STORAGE_ROOT,
    get_operational_asset,
    list_operational_assets,
    resolve_operational_asset_path,
    save_operational_asset_upload,
    update_operational_asset_title,
)


PREVIEW_CACHE_DIR = os.path.join(tempfile.gettempdir(), 'qapp_sqe_it_preview_cache')


def _serialize_asset(item: dict, linked_map: dict[int, list[dict]] | None = None) -> dict:
    asset_id = int(item.get('id') or 0)
    linked_activities = (linked_map or {}).get(asset_id) or []
    return {
        'id': asset_id,
        'kind': item.get('kind') or '',
        'kind_label': item.get('kind_label') or '',
        'title': item.get('title') or '',
        'original_name': item.get('original_name') or '',
        'mime_type': item.get('mime_type') or '',
        'created_at': item.get('created_at') or '',
        'created_by': item.get('created_by') or '',
        'linked_count': len(linked_activities),
        'linked_activities': linked_activities,
        'download_url': url_for('main.sq_adm_instrucoes_trabalho_download_asset', asset_id=asset_id),
        'preview_url': url_for('main.sq_adm_instrucoes_trabalho_preview_asset', asset_id=asset_id),
    }


def _ensure_activity_table() -> None:
    from app.routes.sqe.registros.cadastro import ensure_cadastro_retr_insp_table

    ensure_cadastro_retr_insp_table()


def _activity_type_from_display_id(display_id: object) -> tuple[str, str]:
    value = str(display_id or '').strip().upper()
    if value.endswith('/INSP'):
        return 'inspecao', 'Inspeção'
    return 'retrabalho', 'Reparo'


def _activity_row_to_dict(row) -> dict:
    tipo, tipo_label = _activity_type_from_display_id(row['display_id'])
    return {
        'id': int(row['ID'] or 0),
        'display_id': str(row['display_id'] or '').strip() or str(row['ID'] or '').strip(),
        'tipo': tipo,
        'tipo_label': tipo_label,
        'marca': str(row['Marca'] or '').strip().upper(),
        'modelo': str(row['modelo'] or '').strip(),
        'part_number': str(row['part_number'] or '').strip(),
        'part_name': str(row['part_name'] or '').strip(),
        'problema': str(row['problema'] or '').strip(),
        'code': str(row['code'] or '').strip(),
        'predio': str(row['predio'] or '').strip(),
        'it_asset_id': int(row['it_asset_id'] or 0) or None,
        'video_rep_asset_id': int(row['video_rep_asset_id'] or 0) or None,
    }


def _parse_activity_ids(raw_values: list[object] | object) -> list[int]:
    values = raw_values if isinstance(raw_values, list) else [raw_values]
    normalized: set[int] = set()
    for value in values:
        for token in str(value or '').replace(';', ',').split(','):
            token = token.strip()
            if token.isdigit() and int(token) > 0:
                normalized.add(int(token))
    return sorted(normalized)


def _activity_ids_from_request() -> list[int]:
    values = request.form.getlist('activity_ids')
    if not values:
        values = [request.form.get('activity_ids') or '']
    return _parse_activity_ids(values)


def _list_linkable_activities(query: object = '', tipo: object = '') -> list[dict]:
    _ensure_activity_table()
    text_query = str(query or '').strip()
    tipo_filter = str(tipo or '').strip().lower()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT ID, display_id, Marca, modelo, part_number, part_name, problema, code, predio, it_asset_id, video_rep_asset_id
            FROM bd_cadastro_retr_insp
            ORDER BY ID DESC
            '''
        )
        items = [_activity_row_to_dict(row) for row in cur.fetchall() or []]
    finally:
        conn.close()

    if tipo_filter in {'retrabalho', 'reparo', 'rep'}:
        items = [item for item in items if item['tipo'] == 'retrabalho']
    elif tipo_filter in {'inspecao', 'insp', 'inspeção'}:
        items = [item for item in items if item['tipo'] == 'inspecao']

    if text_query:
        needle = text_query.upper()
        searchable_fields = ('display_id', 'marca', 'modelo', 'part_number', 'part_name', 'problema', 'code', 'predio')
        items = [
            item
            for item in items
            if any(needle in str(item.get(field) or '').upper() for field in searchable_fields)
        ]
    return items


def _linked_activities_for_assets(asset_ids: list[int]) -> dict[int, list[dict]]:
    normalized_ids = sorted({int(asset_id) for asset_id in asset_ids if int(asset_id or 0) > 0})
    if not normalized_ids:
        return {}
    _ensure_activity_table()
    placeholders = ','.join('?' for _ in normalized_ids)
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT ID, display_id, Marca, modelo, part_number, part_name, problema, code, predio, it_asset_id, video_rep_asset_id
            FROM bd_cadastro_retr_insp
            WHERE it_asset_id IN ({placeholders}) OR video_rep_asset_id IN ({placeholders})
            ORDER BY ID DESC
            ''',
            normalized_ids + normalized_ids,
        )
        rows = cur.fetchall() or []
    finally:
        conn.close()

    linked: dict[int, list[dict]] = {asset_id: [] for asset_id in normalized_ids}
    for row in rows:
        activity = _activity_row_to_dict(row)
        for column in ('it_asset_id', 'video_rep_asset_id'):
            target_id = activity.get(column)
            if target_id in linked:
                linked[target_id].append(activity)
    return linked


def _link_asset_to_activities(asset_id: int, kind: str, activity_ids: list[int], replace_existing: bool = False) -> None:
    if not asset_id:
        return
    column = 'it_asset_id' if kind == 'it' else 'video_rep_asset_id' if kind == 'video_rep' else ''
    if not column:
        raise ValueError('Tipo de arquivo operacional inválido.')
    _ensure_activity_table()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        if replace_existing:
            cur.execute(f'UPDATE bd_cadastro_retr_insp SET {column} = NULL WHERE {column} = ?', (asset_id,))
        if activity_ids:
            placeholders = ','.join('?' for _ in activity_ids)
            cur.execute(
                f'UPDATE bd_cadastro_retr_insp SET {column} = ? WHERE ID IN ({placeholders})',
                [asset_id] + activity_ids,
            )
        conn.commit()
    finally:
        conn.close()


@bp.route('/sqe/administrativo/instrucoes-trabalho')
@login_required
def sq_adm_instrucoes_trabalho():
    profile, _permissions = get_profile_and_permissions()
    return render_template(
        'sqe/administrativo/instrucoes_trabalho.html',
        system_name='sqe',
        is_admin=bool((profile or {}).get('is_admin')),
        asset_storage_root=ASSET_STORAGE_ROOT,
    )


@bp.get('/sqe/administrativo/instrucoes-trabalho/assets')
@login_required
def sq_adm_instrucoes_trabalho_assets():
    kind = request.args.get('kind') or ''
    query = request.args.get('q') or ''
    raw_items = list_operational_assets(kind=kind, query=query)
    linked_map = _linked_activities_for_assets([int(item.get('id') or 0) for item in raw_items])
    items = [_serialize_asset(item, linked_map) for item in raw_items]
    return jsonify({'ok': True, 'items': items})


@bp.get('/sqe/administrativo/instrucoes-trabalho/activities')
@login_required
def sq_adm_instrucoes_trabalho_activities():
    query = request.args.get('q') or ''
    tipo = request.args.get('tipo') or ''
    return jsonify({'ok': True, 'items': _list_linkable_activities(query=query, tipo=tipo)})


@bp.post('/sqe/administrativo/instrucoes-trabalho/assets/upload')
@login_required
def sq_adm_instrucoes_trabalho_upload_asset():
    kind = request.form.get('kind') or ''
    title = request.form.get('title') or ''
    activity_ids = _activity_ids_from_request()
    require_link = str(request.form.get('require_link') or '').strip().lower() in {'1', 'true', 'yes', 'sim'}
    upload = request.files.get('file')
    if not upload or not str(upload.filename or '').strip():
        return jsonify({'ok': False, 'error': 'Selecione um arquivo para upload.'}), 400
    if require_link and not activity_ids:
        return jsonify({'ok': False, 'error': 'Selecione ao menos um ID de Reparo ou Inspeção para vincular.'}), 400

    created_by = (
        (request.cookies.get('username') or '').strip()
        or (session.get('username') or '').strip()
        or (request.form.get('username') or '').strip()
    )
    try:
        item = save_operational_asset_upload(kind, upload, created_by=created_by, title=title)
        if activity_ids:
            _link_asset_to_activities(int(item.get('id') or 0), str(item.get('kind') or kind).strip().lower(), activity_ids)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    linked_map = _linked_activities_for_assets([int(item.get('id') or 0)])
    return jsonify({'ok': True, 'item': _serialize_asset(item, linked_map)})


@bp.post('/sqe/administrativo/instrucoes-trabalho/assets/<int:asset_id>/links')
@login_required
def sq_adm_instrucoes_trabalho_asset_links(asset_id: int):
    item = get_operational_asset(asset_id)
    if not item:
        return jsonify({'ok': False, 'error': 'Arquivo não encontrado.'}), 404
    payload = request.get_json(silent=True) or {}
    activity_ids = _parse_activity_ids(payload.get('activity_ids') if isinstance(payload.get('activity_ids'), list) else [payload.get('activity_ids')])
    _link_asset_to_activities(asset_id, str(item.get('kind') or '').strip().lower(), activity_ids, replace_existing=True)
    linked_map = _linked_activities_for_assets([asset_id])
    return jsonify({'ok': True, 'item': _serialize_asset(item, linked_map)})


@bp.post('/sqe/administrativo/instrucoes-trabalho/assets/<int:asset_id>/title')
@login_required
def sq_adm_instrucoes_trabalho_asset_title(asset_id: int):
    payload = request.get_json(silent=True) or {}
    title = payload.get('title') or ''
    try:
        item = update_operational_asset_title(asset_id, title)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    linked_map = _linked_activities_for_assets([asset_id])
    return jsonify({'ok': True, 'item': _serialize_asset(item, linked_map)})


@bp.get('/sqe/administrativo/instrucoes-trabalho/assets/<int:asset_id>/download')
@login_required
def sq_adm_instrucoes_trabalho_download_asset(asset_id: int):
    item = get_operational_asset(asset_id)
    if not item:
        abort(404)
    abs_path = resolve_operational_asset_path(item)
    if not abs_path or not os.path.isfile(abs_path):
        abort(404)

    download_name = str(item.get('original_name') or item.get('stored_name') or f'asset_{asset_id}').strip()
    return send_file(abs_path, as_attachment=False, download_name=download_name)


@bp.get('/sqe/administrativo/instrucoes-trabalho/assets/<int:asset_id>/preview')
@login_required
def sq_adm_instrucoes_trabalho_preview_asset(asset_id: int):
    item = get_operational_asset(asset_id)
    if not item:
        abort(404)

    abs_path = resolve_operational_asset_path(item)
    if not abs_path or not os.path.isfile(abs_path):
        abort(404)

    kind = str(item.get('kind') or '').strip().lower()
    original_name = str(item.get('original_name') or item.get('stored_name') or '').strip()
    ext = os.path.splitext(original_name)[1].lower()
    download_url = url_for('main.sq_adm_instrucoes_trabalho_download_asset', asset_id=asset_id)

    if kind != 'it':
        return jsonify({
            'ok': True,
            'type': kind,
            'title': item.get('title') or original_name,
            'download_url': download_url,
        })

    if ext not in {'.xlsx', '.xlsm', '.xls', '.pptx', '.ppt'}:
        return jsonify({
            'ok': False,
            'error': 'Pré-visualização disponível apenas para arquivos .xlsx ou .xlsm.',
            'download_url': download_url,
        }), 400

    if _office_converter_path():
        return jsonify({
            'ok': True,
            'type': 'it',
            'preview_type': 'pdf',
            'title': item.get('title') or original_name,
            'original_name': original_name,
            'download_url': download_url,
            'preview_url': url_for('main.sq_adm_instrucoes_trabalho_preview_pdf', asset_id=asset_id),
        })

    if ext not in {'.xlsx', '.xlsm'}:
        return jsonify({
            'ok': False,
            'error': 'Pré-visualização em tabela disponível apenas para arquivos .xlsx ou .xlsm.',
            'download_url': download_url,
        }), 400

    try:
        workbook = load_workbook(abs_path, read_only=True, data_only=True)
        sheets = []
        for worksheet in workbook.worksheets[:5]:
            rows = []
            for row in worksheet.iter_rows(max_row=120, max_col=30, values_only=True):
                values = [_format_preview_cell(value) for value in row]
                if any(value != '' for value in values):
                    rows.append(values)
            sheets.append({
                'name': worksheet.title,
                'rows': rows,
            })
        workbook.close()
    except Exception as exc:
        return jsonify({
            'ok': False,
            'error': f'Falha ao gerar pré-visualização: {exc}',
            'download_url': download_url,
        }), 400

    return jsonify({
        'ok': True,
        'type': 'it',
        'preview_type': 'table',
        'title': item.get('title') or original_name,
        'original_name': original_name,
        'download_url': download_url,
        'sheets': sheets,
    })


@bp.get('/sqe/administrativo/instrucoes-trabalho/assets/<int:asset_id>/preview-pdf')
@login_required
def sq_adm_instrucoes_trabalho_preview_pdf(asset_id: int):
    item = get_operational_asset(asset_id)
    if not item:
        abort(404)

    abs_path = resolve_operational_asset_path(item)
    if not abs_path or not os.path.isfile(abs_path):
        abort(404)
    if str(item.get('kind') or '').strip().lower() != 'it':
        abort(404)

    try:
        pdf_path = _ensure_asset_pdf_preview(asset_id, abs_path)
    except RuntimeError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500

    base_name = Path(str(item.get('original_name') or item.get('stored_name') or f'asset_{asset_id}')).stem
    return send_file(
        pdf_path,
        as_attachment=False,
        download_name=f'{base_name}.pdf',
        mimetype='application/pdf',
    )


def _ensure_asset_pdf_preview(asset_id: int, abs_path: str) -> str:
    converter = _office_converter_path()
    if not converter:
        raise RuntimeError('Conversor de Office não encontrado no servidor.')

    os.makedirs(PREVIEW_CACHE_DIR, exist_ok=True)
    stat = os.stat(abs_path)
    cache_name = f'asset_{int(asset_id)}_{int(stat.st_mtime_ns)}_{int(stat.st_size)}.pdf'
    cache_path = os.path.join(PREVIEW_CACHE_DIR, cache_name)
    if os.path.isfile(cache_path):
        return cache_path

    work_dir = os.path.join(PREVIEW_CACHE_DIR, f'work_{uuid.uuid4().hex}')
    try:
        profile_dir = os.path.join(work_dir, 'lo-profile')
        out_dir = os.path.join(work_dir, 'out')
        os.makedirs(profile_dir, exist_ok=True)
        os.makedirs(out_dir, exist_ok=True)
        cmd = [
            converter,
            '--headless',
            '--nologo',
            '--nofirststartwizard',
            '--nolockcheck',
            f'-env:UserInstallation={Path(profile_dir).as_uri()}',
            '--convert-to',
            'pdf',
            '--outdir',
            out_dir,
            abs_path,
        ]
        try:
            completed = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('Tempo excedido ao gerar a visualização da IT.') from exc

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or '').strip()
            raise RuntimeError(detail or 'Falha ao converter a IT para visualização.')

        pdf_candidates = [
            os.path.join(out_dir, name)
            for name in os.listdir(out_dir)
            if name.lower().endswith('.pdf')
        ]
        if not pdf_candidates:
            raise RuntimeError('O conversor não gerou o PDF de visualização.')

        os.replace(pdf_candidates[0], cache_path)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    return cache_path


def _office_converter_path() -> str:
    candidates = [
        os.getenv('LIBREOFFICE_PATH') or '',
        shutil.which('soffice') or '',
        shutil.which('libreoffice') or '',
        r'C:\Program Files\LibreOffice\program\soffice.exe',
        r'C:\Program Files (x86)\LibreOffice\program\soffice.exe',
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return ''


def _format_preview_cell(value) -> str:
    if value is None:
        return ''
    if hasattr(value, 'strftime'):
        try:
            return value.strftime('%d/%m/%Y %H:%M') if getattr(value, 'hour', 0) or getattr(value, 'minute', 0) else value.strftime('%d/%m/%Y')
        except Exception:
            pass
    return str(value)
