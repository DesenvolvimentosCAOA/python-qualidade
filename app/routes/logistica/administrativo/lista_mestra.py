import sqlite3
from datetime import date
from io import BytesIO

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook

from app.access_control import get_profile_and_permissions
from app.dms_status import normalize_dms_status
from app.routes import bp, login_required
from app.routes.banco_dados.tabelas import (
    AUDIT_IDMS_CHANGAN_TABLE,
    AUDIT_IDMS_TABLE,
    DB_PATH as BANCO_DADOS_DB_PATH,
    ensure_audit_idms_table,
)
from app.routes.logistica.reclamacoes.id import _get_conn
from app.common.paging import chunked as _chunked
from app.common.sql import table_exists as _table_exists
from app.common.text import coerce_int as _coerce_int
from app.common.master_list import date_aware_text as _normalize_text, format_display_date as _format_display_date, format_export_field_value as _format_export_field_value
from app.services.logistica.administrativo.lista_mestra import (
    ALLOWED_BRANDS,
    MASTER_LIST_DEFS,
    _default_pending_status,
    _ensure_archive_table_on_cursor,
    _ensure_master_table_on_cursor,
    _ensure_table_with_fields,
    _find_existing_master_row_id,
    _load_import_rows,
    _normalize_brand,
    _normalize_kind,
    _quote_identifier,
    _resolve_master_brand,
    _table_name_for_kind,
    _visible_master_fields,
    delete_master_rows_by_bqrs,
    mark_master_reposicao_cancelado_by_bqr,
    sync_master_list_for_logistica_record,
)
from app.services.logistica.administrativo import lista_mestra as _servico
from app.common.excel import XLSX_MIMETYPE


def _require_admin_json():
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return jsonify({'ok': False, 'error': 'Apenas administrador pode usar esta acao.'}), 403


def _editable_keys_for_request(config: dict, row_id: int | None, is_admin: bool) -> set[str]:
    return _servico._editable_keys_for_request(config, row_id, is_admin)


def _lookup_audit_map(dms_values: list[str]) -> dict[str, dict]:
    return _servico._lookup_audit_map(
        dms_values,
        AUDIT_IDMS_CHANGAN_TABLE=AUDIT_IDMS_CHANGAN_TABLE,
        AUDIT_IDMS_TABLE=AUDIT_IDMS_TABLE,
        BANCO_DADOS_DB_PATH=BANCO_DADOS_DB_PATH,
        ensure_audit_idms_table=ensure_audit_idms_table)


def _resolve_reposicao_dynamic_values(dms_value: str, audit_map: dict[str, dict] | None = None) -> dict[str, str]:
    return _servico._resolve_reposicao_dynamic_values(
        dms_value,
        audit_map,
        _lookup_audit_map=_lookup_audit_map)


def _apply_reposicao_dynamic_fields(items: list[dict], brand: str) -> list[dict]:
    return _servico._apply_reposicao_dynamic_fields(
        items,
        brand,
        _lookup_audit_map=_lookup_audit_map,
        _resolve_reposicao_dynamic_values=_resolve_reposicao_dynamic_values)


def _load_master_detail_map(bqrs: list[object]) -> dict[str, dict[str, str]]:
    return _servico._load_master_detail_map(bqrs, _get_conn=_get_conn)


def _ensure_master_table(kind: str) -> None:
    _servico._ensure_master_table(kind, _get_conn=_get_conn)


def _list_master_rows(kind: str, brand: str, archived: bool = False) -> list[dict]:
    return _servico._list_master_rows(
        kind,
        brand,
        archived,
        _apply_reposicao_dynamic_fields=_apply_reposicao_dynamic_fields,
        _get_conn=_get_conn,
        _load_master_detail_map=_load_master_detail_map)


def _find_bqr_detail(bqr: str) -> dict | None:
    return _servico._find_bqr_detail(bqr, _get_conn=_get_conn)


def _import_master_rows(kind: str, brand: str, file_storage, archived: bool = False) -> dict:
    return _servico._import_master_rows(kind, brand, file_storage, archived, _get_conn=_get_conn)


def _export_master_rows(kind: str, brand: str, archived: bool = False):
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    rows = _list_master_rows(kind, brand, archived=archived)
    export_fields = _visible_master_fields(config['fields'], kind)
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = f'{kind}_{"arquivo_" if archived else ""}{_normalize_brand(brand)}'
    worksheet.append([field['label'] for field in export_fields])
    for item in rows:
        worksheet.append([_format_export_field_value(field, item) for field in export_fields])
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    file_name = f'{_table_name_for_kind(kind, archived)}_{_normalize_brand(brand).lower()}.xlsx'
    return send_file(output, as_attachment=True, download_name=file_name, mimetype=XLSX_MIMETYPE)


def _save_master_row(kind: str, payload: dict) -> dict:
    return _servico._save_master_row(
        kind,
        payload,
        _editable_keys_for_request=_editable_keys_for_request,
        _get_conn=_get_conn,
        _list_master_rows=_list_master_rows,
        get_profile_and_permissions=get_profile_and_permissions)


def _delete_master_row(kind: str, row_id: int) -> dict:
    return _servico._delete_master_row(kind, row_id, _get_conn=_get_conn)


def _render_master_page(kind: str, archived: bool = False):
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    _ensure_master_table(kind)
    profile, _perms = get_profile_and_permissions()
    base_path = config['base_path']
    archive_enabled = kind == 'reposicao'
    is_archive_view = archive_enabled and archived
    scope_path = f'{base_path}/arquivo' if is_archive_view else base_path
    return render_template(
        'logistica/administrativo/lista_mestra.html',
        system_name='logistica',
        section_label='Logistica · Administrativo',
        brand_description='Gestao por marca para Chery e Changan.',
        page_title=f"{config['page_title']} - Arquivo" if is_archive_view else config['page_title'],
        kind=kind,
        brands=ALLOWED_BRANDS,
        fields=config['fields'],
        is_admin=bool(profile.get('is_admin')),
        read_only=is_archive_view,
        switch_view_url=(base_path if is_archive_view else f'{base_path}/arquivo') if archive_enabled else '',
        switch_view_label='Ver Atual' if is_archive_view else 'Ver Arquivo',
        data_url=f'{scope_path}/data',
        save_url='' if is_archive_view else f'{base_path}/save',
        delete_url_template='' if is_archive_view else f'{base_path}/__ROW_ID__/delete',
        export_url=f'{scope_path}/export',
        import_url=f'{scope_path}/import',
        detail_url=f'{base_path}/bqr-detail',
        dms_preview_url=f'{base_path}/dms-preview' if kind == 'reposicao' and not is_archive_view else '',
        script_filename='js/logistica/administrativo/lista_mestra.js',
    )


@bp.route('/logistica/administrativo/lista_reposicao')
@login_required
def log_lista_mestra_reposicao():
    return _render_master_page('reposicao')


@bp.route('/logistica/administrativo/lista_reposicao/arquivo')
@login_required
def log_lista_mestra_reposicao_arquivo():
    return _render_master_page('reposicao', archived=True)


@bp.route('/logistica/administrativo/lista_melhoria')
@login_required
def log_lista_mestra_melhoria():
    return _render_master_page('melhoria')


@bp.get('/logistica/administrativo/lista_reposicao/data')
@login_required
def log_lista_mestra_reposicao_data():
    try:
        _ensure_master_table('reposicao')
        brand = request.args.get('marca') or ALLOWED_BRANDS[0]
        return jsonify({'ok': True, 'items': _list_master_rows('reposicao', brand), 'brand': _normalize_brand(brand)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_reposicao/dms-preview')
@login_required
def log_lista_mestra_reposicao_dms_preview():
    try:
        dms_value = request.args.get('dms') or ''
        return jsonify({'ok': True, **_resolve_reposicao_dynamic_values(dms_value)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_reposicao/export')
@login_required
def log_lista_mestra_reposicao_export():
    _ensure_master_table('reposicao')
    brand = request.args.get('marca') or ALLOWED_BRANDS[0]
    return _export_master_rows('reposicao', brand)


@bp.get('/logistica/administrativo/lista_reposicao/arquivo/data')
@login_required
def log_lista_mestra_reposicao_arquivo_data():
    try:
        _ensure_master_table('reposicao')
        brand = request.args.get('marca') or ALLOWED_BRANDS[0]
        return jsonify({'ok': True, 'items': _list_master_rows('reposicao', brand, archived=True), 'brand': _normalize_brand(brand)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_reposicao/arquivo/export')
@login_required
def log_lista_mestra_reposicao_arquivo_export():
    _ensure_master_table('reposicao')
    brand = request.args.get('marca') or ALLOWED_BRANDS[0]
    return _export_master_rows('reposicao', brand, archived=True)


@bp.post('/logistica/administrativo/lista_reposicao/save')
@login_required
def log_lista_mestra_reposicao_save():
    try:
        _ensure_master_table('reposicao')
        payload = request.get_json(silent=True) or {}
        return jsonify(_save_master_row('reposicao', payload))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/logistica/administrativo/lista_reposicao/import')
@login_required
def log_lista_mestra_reposicao_import():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('reposicao')
        brand = request.form.get('marca') or ALLOWED_BRANDS[0]
        file_storage = request.files.get('file')
        if not file_storage:
            return jsonify({'ok': False, 'error': 'Arquivo nao enviado.'}), 400
        return jsonify(_import_master_rows('reposicao', brand, file_storage))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/logistica/administrativo/lista_reposicao/arquivo/import')
@login_required
def log_lista_mestra_reposicao_arquivo_import():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('reposicao')
        brand = request.form.get('marca') or ALLOWED_BRANDS[0]
        file_storage = request.files.get('file')
        if not file_storage:
            return jsonify({'ok': False, 'error': 'Arquivo nao enviado.'}), 400
        return jsonify(_import_master_rows('reposicao', brand, file_storage, archived=True))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/logistica/administrativo/lista_reposicao/<int:row_id>/delete')
@login_required
def log_lista_mestra_reposicao_delete(row_id: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('reposicao')
        result = _delete_master_row('reposicao', row_id)
        return jsonify(result), (200 if result.get('ok') else 404)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_reposicao/bqr-detail')
@login_required
def log_lista_mestra_reposicao_bqr_detail():
    try:
        item = _find_bqr_detail(request.args.get('bqr') or '')
        if not item:
            return jsonify({'ok': False, 'error': 'BQR nao encontrado.'}), 404
        return jsonify({'ok': True, 'item': item})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_melhoria/data')
@login_required
def log_lista_mestra_melhoria_data():
    try:
        _ensure_master_table('melhoria')
        brand = request.args.get('marca') or ALLOWED_BRANDS[0]
        return jsonify({'ok': True, 'items': _list_master_rows('melhoria', brand), 'brand': _normalize_brand(brand)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_melhoria/export')
@login_required
def log_lista_mestra_melhoria_export():
    _ensure_master_table('melhoria')
    brand = request.args.get('marca') or ALLOWED_BRANDS[0]
    return _export_master_rows('melhoria', brand)


@bp.post('/logistica/administrativo/lista_melhoria/save')
@login_required
def log_lista_mestra_melhoria_save():
    try:
        _ensure_master_table('melhoria')
        payload = request.get_json(silent=True) or {}
        return jsonify(_save_master_row('melhoria', payload))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/logistica/administrativo/lista_melhoria/import')
@login_required
def log_lista_mestra_melhoria_import():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('melhoria')
        brand = request.form.get('marca') or ALLOWED_BRANDS[0]
        file_storage = request.files.get('file')
        if not file_storage:
            return jsonify({'ok': False, 'error': 'Arquivo nao enviado.'}), 400
        return jsonify(_import_master_rows('melhoria', brand, file_storage))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/logistica/administrativo/lista_melhoria/<int:row_id>/delete')
@login_required
def log_lista_mestra_melhoria_delete(row_id: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('melhoria')
        result = _delete_master_row('melhoria', row_id)
        return jsonify(result), (200 if result.get('ok') else 404)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/lista_melhoria/bqr-detail')
@login_required
def log_lista_mestra_melhoria_bqr_detail():
    try:
        item = _find_bqr_detail(request.args.get('bqr') or '')
        if not item:
            return jsonify({'ok': False, 'error': 'BQR nao encontrado.'}), 404
        return jsonify({'ok': True, 'item': item})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500
