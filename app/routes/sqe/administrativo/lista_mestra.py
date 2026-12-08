import mimetypes
import os
import sqlite3
import logging
import time
from datetime import date, datetime
from io import BytesIO

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook

from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required
from app.routes.logistica.administrativo.lista_mestra import (
    _load_import_rows,
    _lookup_audit_map,
    _quote_identifier,
    _resolve_reposicao_dynamic_values,
)
from app.routes.sqe.reclamacoes.id import _get_conn, ensure_id_ckd_tables
from app.routes.sqe.reclamacoes.enviadas import (
    EVIDENCE_GROUP_META,
    _build_evidence_payload,
    _format_file_size,
    _resolve_evidence_target_dir,
)
from app.common.paging import chunked as _chunked
from app.common.sql import table_exists as _table_exists
from app.common.text import coerce_int as _coerce_int
from app.common.master_list import date_aware_text as _normalize_text, format_display_date as _format_display_date, format_export_field_value as _format_export_field_value
from app.services.sqe.administrativo.lista_mestra import (
    ALLOWED_BRANDS,
    MASTER_LIST_DEFS,
    VISIBLE_SHARED_FIELDS,
    _BACKFILL_STATE_LOCK,
    _LAST_BACKFILL_AT,
    _backfill_due,
    _default_pending_status,
    _ensure_table_with_fields,
    _find_existing_master_row_id,
    _kind_from_tipo_id,
    _normalize_brand,
    _normalize_kind,
    _resolve_master_brand,
    _status_field_key,
    _table_name_for_kind,
    _visible_master_fields,
    delete_master_rows_by_bqrs,
    mark_master_reposicao_cancelado_by_bqr,
)
from app.services.sqe.administrativo import lista_mestra as _servico
from app.common.excel import XLSX_MIMETYPE


def _sync_impacto_master_improvements() -> None:
    try:
        from app.routes.banco_dados.impacto_manufatura import sync_impacto_master_improvements
        sync_impacto_master_improvements()
    except Exception:
        logging.exception('Falha ao sincronizar melhorias com BD_Impacto_Master.')


def _sync_cadastro_retr_insp_bp() -> None:
    try:
        from app.routes.sqe.registros.cadastro import sync_cadastro_retr_insp_bp
        sync_cadastro_retr_insp_bp()
    except Exception:
        logging.exception('Falha ao sincronizar BP com cadastro de atividades.')


def _require_admin_json():
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return jsonify({'ok': False, 'error': 'Apenas administrador pode usar esta acao.'}), 403


def _editable_keys_for_request(config: dict, row_id: int | None, is_admin: bool) -> set[str]:
    return _servico._editable_keys_for_request(config, row_id, is_admin)


def _backfill_master_rows_on_cursor(cur: sqlite3.Cursor, kind: str) -> None:
    _servico._backfill_master_rows_on_cursor(
        cur,
        kind,
        sync_master_list_for_sqe_record=sync_master_list_for_sqe_record)


def _is_readonly_db_error(exc: Exception) -> bool:
    return isinstance(exc, sqlite3.OperationalError) and 'readonly' in str(exc).lower()


def _master_tables_exist(kind: str) -> bool:
    return _servico._master_tables_exist(kind, _get_conn=_get_conn)


# A criação/edição de IDs já sincroniza a lista na mesma transação (reclamacoes/id.py).
# O backfill completo é uma rede de segurança: nas telas da lista ele roda no máximo
# uma vez por intervalo, e consultas comuns (troca de marca, exportação) não gravam.
MASTER_BACKFILL_MIN_INTERVAL_SECONDS = 60
def _ensure_master_table(kind: str, backfill: bool = True, min_interval: float = 0) -> None:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    run_backfill = backfill and _backfill_due(kind, min_interval)
    try:
        ensure_id_ckd_tables()
        conn = _get_conn()
        try:
            cur = conn.cursor()
            _ensure_master_table_on_cursor(cur, kind)
            archive_table_name = str(config.get('archive_table_name') or '').strip()
            if archive_table_name:
                _ensure_archive_table_on_cursor(cur, kind, archive_table_name)
            if run_backfill:
                _backfill_master_rows_on_cursor(cur, kind)
            conn.commit()
        finally:
            conn.close()
        if run_backfill:
            with _BACKFILL_STATE_LOCK:
                _LAST_BACKFILL_AT[_normalize_kind(kind)] = time.monotonic()
    except sqlite3.OperationalError as exc:
        if not _is_readonly_db_error(exc) or not _master_tables_exist(kind):
            raise


def _ensure_master_table_on_cursor(cur: sqlite3.Cursor, kind: str) -> None:
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    _ensure_table_with_fields(cur, config['table_name'], config['fields'])


def _ensure_archive_table_on_cursor(cur: sqlite3.Cursor, kind: str, table_name: str) -> None:
    _servico._ensure_archive_table_on_cursor(cur, kind, table_name, _quote_identifier=_quote_identifier)


def _apply_reposicao_dynamic_fields(items: list[dict]) -> list[dict]:
    return _servico._apply_reposicao_dynamic_fields(
        items,
        _lookup_audit_map=_lookup_audit_map,
        _resolve_reposicao_dynamic_values=_resolve_reposicao_dynamic_values)


def _load_master_detail_map(bqrs: list[object]) -> dict[str, dict[str, str]]:
    return _servico._load_master_detail_map(bqrs, _get_conn=_get_conn)


def _list_master_rows(kind: str, brand: str, archived: bool = False) -> list[dict]:
    return _servico._list_master_rows(
        kind,
        brand,
        archived,
        _apply_reposicao_dynamic_fields=_apply_reposicao_dynamic_fields,
        _get_conn=_get_conn,
        _load_master_detail_map=_load_master_detail_map,
        _quote_identifier=_quote_identifier)


def _find_bqr_detail(bqr: str) -> dict | None:
    return _servico._find_bqr_detail(bqr, _get_conn=_get_conn)


def _find_master_improvement_detail(bqr: str) -> tuple[dict, dict] | None:
    return _servico._find_master_improvement_detail(
        bqr,
        _get_conn=_get_conn,
        _quote_identifier=_quote_identifier)


def _build_archived_evidence_payload(item: dict) -> dict:
    try:
        folder_path, tipo_dir = _resolve_evidence_target_dir(item.get('bqr') or '', item.get('tipo_id') or '')
    except Exception:
        return {'available': False, 'total': 0, 'message': 'Pasta de evidencias nao encontrada.', 'groups': []}

    groups = {
        key: {'key': key, 'label': label, 'items': []}
        for key, label in EVIDENCE_GROUP_META
    }
    total = 0
    if os.path.isdir(folder_path):
        from app.routes.sqe.reclamacoes.enviadas import _detect_evidence_group

        for file_name in sorted(os.listdir(folder_path), key=str.lower):
            file_path = os.path.join(folder_path, file_name)
            if not os.path.isfile(file_path):
                continue
            group_key = _detect_evidence_group(file_name)
            if group_key not in groups:
                group_key = 'evidencias'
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
                'url': '',
            })
            total += 1

    return {
        'folder': folder_path,
        'tipo_dir': tipo_dir,
        'total': total,
        'available': True,
        'message': '' if total else 'Nenhuma evidencia encontrada para este BQR.',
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


def _build_master_detail_response(item: dict, master_item: dict | None = None, include_evidence: bool = True) -> dict:
    return _servico._build_master_detail_response(
        item,
        master_item,
        include_evidence,
        _build_archived_evidence_payload=_build_archived_evidence_payload,
        _build_evidence_payload=_build_evidence_payload)


def sync_master_list_for_sqe_record(cur: sqlite3.Cursor, record: dict) -> None:
    return _servico.sync_master_list_for_sqe_record(
        cur,
        record,
        _ensure_master_table_on_cursor=_ensure_master_table_on_cursor,
        _quote_identifier=_quote_identifier)


def _import_master_rows(kind: str, brand: str, file_storage, archived: bool = False) -> dict:
    return _servico._import_master_rows(
        kind,
        brand,
        file_storage,
        archived,
        _ensure_archive_table_on_cursor=_ensure_archive_table_on_cursor,
        _get_conn=_get_conn,
        _load_import_rows=_load_import_rows,
        _quote_identifier=_quote_identifier)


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
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    profile, _perms = get_profile_and_permissions()
    is_admin = bool(profile.get('is_admin'))
    brand = _normalize_brand(payload.get('marca') or '')
    row_id = _coerce_int(payload.get('row_id'))
    if not row_id:
        raise ValueError('Novos registros sao criados automaticamente a partir dos IDs emitidos ou por importacao.')
    allowed_keys = _editable_keys_for_request(config, row_id, is_admin)
    if not allowed_keys:
        raise ValueError('Voce nao tem permissao para editar este registro.')
    values = {'marca': brand}
    meaningful = False

    for field in config['fields']:
        key = field['key']
        if key in {'row_id', 'marca'}:
            continue
        if key not in allowed_keys:
            continue
        raw_value = payload.get(key)
        if field['type'] == 'integer':
            parsed = _coerce_int(raw_value)
            values[key] = parsed if parsed is not None else ''
            if parsed is not None:
                meaningful = True
        else:
            text = str(raw_value or '').strip()
            values[key] = text
            if text:
                meaningful = True

    if config['table_name'] == 'bd_sqe_lm_reposicao' and row_id:
        meaningful = True

    if not meaningful:
        raise ValueError('Preencha ao menos um campo antes de salvar.')

    derived_dms_status = None
    if _normalize_kind(kind) == 'reposicao' and 'dms' in allowed_keys:
        derived_dms_status = _resolve_reposicao_dynamic_values(values.get('dms'))['status_dms']

    table_name = _quote_identifier(config['table_name'])
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT row_ID FROM {table_name} WHERE row_ID=?', (row_id,))
        if cur.fetchone() is None:
            raise ValueError('Registro nao encontrado para atualizacao.')
        cur.execute(f'SELECT * FROM {table_name} WHERE row_ID=?', (row_id,))
        existing_row = dict(cur.fetchone() or {})
        assignments = []
        params = []
        for field in config['fields']:
            key = field['key']
            if key == 'row_id':
                continue
            if key == 'status_dms' and derived_dms_status is not None:
                values[key] = derived_dms_status
            elif key not in allowed_keys:
                values[key] = existing_row.get(field['db'], existing_row.get(key, ''))
            assignments.append(f'{_quote_identifier(field["db"])}=?')
            params.append(values[key])
        params.append(row_id)
        cur.execute(f'UPDATE {table_name} SET {", ".join(assignments)} WHERE row_ID=?', params)
        conn.commit()
    finally:
        conn.close()

    rows = _list_master_rows(kind, brand)
    item = next((row for row in rows if int(row.get('row_id') or 0) == int(row_id)), None)
    return {'ok': True, 'item': item, 'brand': brand, 'row_id': row_id}


def _delete_master_row(kind: str, row_id: int) -> dict:
    return _servico._delete_master_row(kind, row_id, _get_conn=_get_conn, _quote_identifier=_quote_identifier)


def _render_master_page(kind: str, archived: bool = False):
    config = MASTER_LIST_DEFS[_normalize_kind(kind)]
    _ensure_master_table(kind, min_interval=MASTER_BACKFILL_MIN_INTERVAL_SECONDS)
    profile, _perms = get_profile_and_permissions()
    is_admin = bool(profile.get('is_admin'))
    base_path = config['base_path']
    archive_enabled = kind == 'reposicao'
    is_archive_view = archive_enabled and archived
    scope_path = f'{base_path}/arquivo' if is_archive_view else base_path
    return render_template(
        'sqe/administrativo/lista_mestra.html',
        system_name='sqe',
        section_label='SQE · Administrativo',
        brand_description='Gestao por marca para Chery, Changan e Hyundai.',
        page_title=f"{config['page_title']} - Arquivo" if is_archive_view else config['page_title'],
        kind=kind,
        brands=ALLOWED_BRANDS,
        fields=config['fields'],
        table_fields=_visible_master_fields(config['fields'], kind),
        is_admin=is_admin,
        bi_copy_token=(os.environ.get('QAPP_BI_TOKEN') or '').strip() if is_admin else '',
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
        use_improvement_filters=kind == 'melhoria' and not is_archive_view,
        default_filter_year=str(datetime.now().year),
        script_filename='js/logistica/administrativo/lista_mestra.js',
    )


@bp.route('/sqe/administrativo/lista_reposicao')
@login_required
def sq_lista_mestra_reposicao():
    return _render_master_page('reposicao')


@bp.route('/sqe/administrativo/lista_reposicao/arquivo')
@login_required
def sq_lista_mestra_reposicao_arquivo():
    return _render_master_page('reposicao', archived=True)


@bp.route('/sqe/administrativo/lista_melhoria')
@login_required
def sq_lista_mestra_melhoria():
    return _render_master_page('melhoria')


@bp.get('/sqe/administrativo/lista_reposicao/data')
@login_required
def sq_lista_mestra_reposicao_data():
    try:
        _ensure_master_table(
            'reposicao',
            backfill=request.args.get('sync') == '1',
            min_interval=MASTER_BACKFILL_MIN_INTERVAL_SECONDS,
        )
        brand = request.args.get('marca') or ALLOWED_BRANDS[0]
        return jsonify({'ok': True, 'items': _list_master_rows('reposicao', brand), 'brand': _normalize_brand(brand)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/sqe/administrativo/lista_reposicao/dms-preview')
@login_required
def sq_lista_mestra_reposicao_dms_preview():
    try:
        dms_value = request.args.get('dms') or ''
        return jsonify({'ok': True, **_resolve_reposicao_dynamic_values(dms_value)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/sqe/administrativo/lista_reposicao/export')
@login_required
def sq_lista_mestra_reposicao_export():
    _ensure_master_table('reposicao', backfill=False)
    brand = request.args.get('marca') or ALLOWED_BRANDS[0]
    return _export_master_rows('reposicao', brand)


@bp.get('/sqe/administrativo/lista_reposicao/arquivo/data')
@login_required
def sq_lista_mestra_reposicao_arquivo_data():
    try:
        _ensure_master_table('reposicao', backfill=False)
        brand = request.args.get('marca') or ALLOWED_BRANDS[0]
        return jsonify({'ok': True, 'items': _list_master_rows('reposicao', brand, archived=True), 'brand': _normalize_brand(brand)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/sqe/administrativo/lista_reposicao/arquivo/export')
@login_required
def sq_lista_mestra_reposicao_arquivo_export():
    _ensure_master_table('reposicao', backfill=False)
    brand = request.args.get('marca') or ALLOWED_BRANDS[0]
    return _export_master_rows('reposicao', brand, archived=True)


@bp.post('/sqe/administrativo/lista_reposicao/save')
@login_required
def sq_lista_mestra_reposicao_save():
    try:
        _ensure_master_table('reposicao')
        payload = request.get_json(silent=True) or {}
        return jsonify(_save_master_row('reposicao', payload))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/sqe/administrativo/lista_reposicao/import')
@login_required
def sq_lista_mestra_reposicao_import():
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


@bp.post('/sqe/administrativo/lista_reposicao/arquivo/import')
@login_required
def sq_lista_mestra_reposicao_arquivo_import():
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


@bp.post('/sqe/administrativo/lista_reposicao/<int:row_id>/delete')
@login_required
def sq_lista_mestra_reposicao_delete(row_id: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('reposicao')
        result = _delete_master_row('reposicao', row_id)
        return jsonify(result), (200 if result.get('ok') else 404)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/sqe/administrativo/lista_reposicao/bqr-detail')
@login_required
def sq_lista_mestra_reposicao_bqr_detail():
    try:
        item = _find_bqr_detail(request.args.get('bqr') or '')
        if not item:
            return jsonify({'ok': False, 'error': 'BQR nao encontrado.'}), 404
        include_evidence = str(request.args.get('include_evidence', '1')).strip().lower() not in {'0', 'false', 'nao', 'não', 'no'}
        return jsonify(_build_master_detail_response(item, include_evidence=include_evidence))
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/sqe/administrativo/lista_melhoria/data')
@login_required
def sq_lista_mestra_melhoria_data():
    try:
        _ensure_master_table(
            'melhoria',
            backfill=request.args.get('sync') == '1',
            min_interval=MASTER_BACKFILL_MIN_INTERVAL_SECONDS,
        )
        brand = request.args.get('marca') or ALLOWED_BRANDS[0]
        return jsonify({'ok': True, 'items': _list_master_rows('melhoria', brand), 'brand': _normalize_brand(brand)})
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/sqe/administrativo/lista_melhoria/export')
@login_required
def sq_lista_mestra_melhoria_export():
    _ensure_master_table('melhoria', backfill=False)
    brand = request.args.get('marca') or ALLOWED_BRANDS[0]
    return _export_master_rows('melhoria', brand)


@bp.post('/sqe/administrativo/lista_melhoria/save')
@login_required
def sq_lista_mestra_melhoria_save():
    try:
        _ensure_master_table('melhoria')
        payload = request.get_json(silent=True) or {}
        result = _save_master_row('melhoria', payload)
        _sync_impacto_master_improvements()
        _sync_cadastro_retr_insp_bp()
        return jsonify(result)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/sqe/administrativo/lista_melhoria/import')
@login_required
def sq_lista_mestra_melhoria_import():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('melhoria')
        brand = request.form.get('marca') or ALLOWED_BRANDS[0]
        file_storage = request.files.get('file')
        if not file_storage:
            return jsonify({'ok': False, 'error': 'Arquivo nao enviado.'}), 400
        result = _import_master_rows('melhoria', brand, file_storage)
        _sync_impacto_master_improvements()
        _sync_cadastro_retr_insp_bp()
        return jsonify(result)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.post('/sqe/administrativo/lista_melhoria/<int:row_id>/delete')
@login_required
def sq_lista_mestra_melhoria_delete(row_id: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        _ensure_master_table('melhoria')
        result = _delete_master_row('melhoria', row_id)
        if result.get('ok'):
            _sync_impacto_master_improvements()
            _sync_cadastro_retr_insp_bp()
        return jsonify(result), (200 if result.get('ok') else 404)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/sqe/administrativo/lista_melhoria/bqr-detail')
@login_required
def sq_lista_mestra_melhoria_bqr_detail():
    try:
        item = _find_bqr_detail(request.args.get('bqr') or '')
        master_item = None
        if not item:
            master_detail = _find_master_improvement_detail(request.args.get('bqr') or '')
            if not master_detail:
                return jsonify({'ok': False, 'error': 'BQR nao encontrado.'}), 404
            item, master_item = master_detail
        include_evidence = str(request.args.get('include_evidence', '1')).strip().lower() not in {'0', 'false', 'nao', 'não', 'no'}
        return jsonify(_build_master_detail_response(
            item,
            master_item=master_item,
            include_evidence=include_evidence,
        ))
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500
