from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from flask import abort, jsonify, render_template, request, send_file, session, url_for

from app.web import responder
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
from app.services.sqe.administrativo.instrucoes_trabalho import (
    _activity_row_to_dict,
    _parse_activity_ids,
)
from app.services.sqe.administrativo import instrucoes_trabalho as _servico
from app.services.sqe.administrativo.instrucoes_trabalho import (
    _office_converter_path,
)


PREVIEW_CACHE_DIR = os.path.join(tempfile.gettempdir(), 'qapp_sqe_it_preview_cache')


def _asset_ou_404(asset_id: int):
    """(registro, caminho no disco) do anexo; 404 se faltar um dos dois."""
    item = get_operational_asset(asset_id)
    if not item:
        abort(404)
    abs_path = resolve_operational_asset_path(item)
    if not abs_path or not os.path.isfile(abs_path):
        abort(404)
    return item, abs_path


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


def _activity_ids_from_request() -> list[int]:
    values = request.form.getlist('activity_ids')
    if not values:
        values = [request.form.get('activity_ids') or '']
    return _parse_activity_ids(values)


def _list_linkable_activities(query: object = '', tipo: object = '') -> list[dict]:
    return _servico._list_linkable_activities(
        query,
        tipo,
        _ensure_activity_table=_ensure_activity_table,
        get_conn=get_conn)


def _linked_activities_for_assets(asset_ids: list[int]) -> dict[int, list[dict]]:
    return _servico._linked_activities_for_assets(
        asset_ids,
        _ensure_activity_table=_ensure_activity_table,
        get_conn=get_conn)


def _link_asset_to_activities(asset_id: int, kind: str, activity_ids: list[int], replace_existing: bool = False) -> None:
    return _servico._link_asset_to_activities(
        asset_id,
        kind,
        activity_ids,
        replace_existing,
        _ensure_activity_table=_ensure_activity_table,
        get_conn=get_conn)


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

    created_by = (session.get('username') or '').strip()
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
    item, abs_path = _asset_ou_404(asset_id)
    corpo, status = _servico.preview_asset(
        item, abs_path,
        download_url=url_for('main.sq_adm_instrucoes_trabalho_download_asset', asset_id=asset_id),
        pdf_url=url_for('main.sq_adm_instrucoes_trabalho_preview_pdf', asset_id=asset_id),
        tem_conversor=_office_converter_path)
    return responder(corpo, status)


@bp.get('/sqe/administrativo/instrucoes-trabalho/assets/<int:asset_id>/preview-pdf')
@login_required
def sq_adm_instrucoes_trabalho_preview_pdf(asset_id: int):
    item, abs_path = _asset_ou_404(asset_id)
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
    return _servico._ensure_asset_pdf_preview(asset_id, abs_path, PREVIEW_CACHE_DIR=PREVIEW_CACHE_DIR)
