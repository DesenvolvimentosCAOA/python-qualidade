import sqlite3
from datetime import date, datetime
from io import BytesIO

from flask import jsonify, render_template, request, send_file
from openpyxl import Workbook

from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required
from app.routes.logistica.reclamacoes.id import _get_conn, _resolve_evidence_target_dir, ensure_id_logistica_tables
from app.routes.sqe.administrativo.relatorios import _get_part_name_eng_by_pn
from app.common.sql import delete_from_table_if_exists as _delete_from_table_if_exists, reset_table_sequence as _reset_table_sequence
from app.common.text import title_value as _title_value
from app.common.text import int_or_default as _coerce_int
from app.services.logistica.administrativo.registros import (
    _archive_record,
    _bqr_tipo_duplicate_key,
    _build_where_clause,
    _fetch_filter_options,
    _load_import_rows,
    _normalize_import_row,
    _order_clause,
)
from app.services.logistica.administrativo import registros as _servico, registros_acoes as _acoes
from app.services.evidencias import remover_pasta_de_evidencias
from app.web import responder
from app.services.logistica.administrativo.registros import (
    LIST_COLUMNS,
    TABLE_LABELS,
)
from app.common.excel import XLSX_MIMETYPE


def _normalized_types_on_tables() -> None:
    _servico._normalized_types_on_tables(_get_conn=_get_conn)


def _remove_evidence_tree(bqr: str, tipo_id: str) -> tuple[bool, str]:
    return remover_pasta_de_evidencias(bqr, tipo_id, resolver=_resolve_evidence_target_dir)


def _query_table_rows(table_name: str, args, include_pagination: bool = True) -> dict:
    return _servico._query_table_rows(
        table_name,
        args,
        include_pagination,
        _get_conn=_get_conn,
        _get_part_name_eng_by_pn=_get_part_name_eng_by_pn,
        ensure_id_logistica_tables=ensure_id_logistica_tables)


def _export_table_rows(table_name: str):
    # Respeitar paginação para evitar timeout em tabelas grandes
    # Se page/per_page não forem passados, usa valores padrão razoáveis
    args = request.args.copy()
    if 'per_page' not in args:
        args = args.to_dict()
        args['per_page'] = '1000'  # Limite padrão de 1000 registros por export
    
    payload = _query_table_rows(table_name, args, include_pagination=True)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'PRAGMA table_info({table_name})')
        cols = [row[1] for row in cur.fetchall()]
    finally:
        conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = table_name
    ws.append(cols)
    for item in payload['items']:
        ws.append([item.get(col) for col in cols])

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    stamp = datetime.now().strftime('%Y%m%d_%H%M')
    label = TABLE_LABELS.get(table_name, table_name)
    
    # Incluir info da página no nome do arquivo se houver paginação
    page = payload.get('page', 1)
    total_pages = payload.get('pages', 1)
    if total_pages > 1:
        filename = f'logistica_registros_{label}_{stamp}_pag{page}de{total_pages}.xlsx'
    else:
        filename = f'logistica_registros_{label}_{stamp}.xlsx'
    
    return send_file(
        output,
        as_attachment=True,
        download_name=filename,
        mimetype=XLSX_MIMETYPE,
    )


def _import_into_table(table_name: str):
    ensure_id_logistica_tables()
    file_storage = request.files.get('file')
    if not file_storage:
        return jsonify({'ok': False, 'error': 'Arquivo não enviado.'}), 400

    try:
        headers, data_rows = _load_import_rows(file_storage)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'PRAGMA table_info({table_name})')
        table_cols = [row[1] for row in cur.fetchall() if row[1] != 'id']
        preserve_original_bqr = table_name.endswith('_arquivo')
        known_bqrs: set[str] = set()
        known_bqr_tipo_keys: set[tuple[str, str]] = set()
        if preserve_original_bqr:
            cur.execute(f'SELECT bqr, tipo_id FROM {table_name} WHERE TRIM(COALESCE(bqr, "")) <> ""')
            known_bqr_tipo_keys = {
                _bqr_tipo_duplicate_key(row[0], row[1])
                for row in cur.fetchall()
                if str(row[0] or '').strip()
            }
        else:
            cur.execute(f'SELECT bqr FROM {table_name} WHERE TRIM(COALESCE(bqr, "")) <> ""')
            known_bqrs = {str(row[0] or '').strip().upper() for row in cur.fetchall() if str(row[0] or '').strip()}
        inserted = 0
        ignored = 0
        skipped = 0
        adapted = 0

        for row in data_rows:
            raw_map = {}
            for idx, value in enumerate(row):
                mapped_key = headers[idx] if idx < len(headers) else ''
                if not mapped_key:
                    continue
                raw_map[mapped_key] = value

            normalized, was_adapted = _normalize_import_row(raw_map, preserve_original_bqr=preserve_original_bqr)
            if not normalized or not str(normalized.get('bqr') or '').strip():
                skipped += 1
                continue

            if not normalized.get('tipo_id'):
                normalized['tipo_id'] = 'LOG C'

            normalized_bqr = str(normalized.get('bqr') or '').strip().upper()
            if preserve_original_bqr:
                duplicate_key = _bqr_tipo_duplicate_key(normalized_bqr, normalized.get('tipo_id'))
                if duplicate_key in known_bqr_tipo_keys:
                    ignored += 1
                    continue
            else:
                if normalized_bqr in known_bqrs:
                    ignored += 1
                    continue

            if was_adapted:
                adapted += 1

            row_data = {}
            for col in table_cols:
                if col in normalized:
                    row_data[col] = normalized[col]
            if not row_data.get('tipo_id'):
                row_data['tipo_id'] = 'LOG C'
            if 'qtde' in row_data:
                row_data['qtde'] = _coerce_int(row_data.get('qtde'), 0)
            if not row_data.get('status_registro'):
                row_data['status_registro'] = 'ATIVO'
            row_data['Titulo_concatenado'] = _title_value(row_data)

            cols = list(row_data.keys())
            placeholders = ','.join(['?'] * len(cols))
            cur.execute(
                f"INSERT INTO {table_name} ({','.join(cols)}) VALUES ({placeholders})",
                [row_data[col] for col in cols],
            )
            if preserve_original_bqr:
                known_bqr_tipo_keys.add(_bqr_tipo_duplicate_key(normalized_bqr, row_data.get('tipo_id')))
            else:
                known_bqrs.add(normalized_bqr)
            inserted += 1

        _reset_table_sequence(cur, table_name)
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()

    return jsonify({
        'ok': True,
        'inserted': inserted,
        'ignored': ignored,
        'skipped': skipped,
        'adapted': adapted,
    })


def _require_admin_json():
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return jsonify({'ok': False, 'error': 'Apenas Administrador pode usar esta ferramenta.'}), 403


def _clear_records_table(table_name: str) -> dict:
    if table_name not in TABLE_LABELS:
        raise ValueError('Tabela inválida.')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT id, bqr, tipo_id FROM {table_name}')
        rows = cur.fetchall()

        deleted_ids: list[int] = []
        deleted_bqrs: list[str] = []
        folders_removed = 0

        for row in rows:
            rid = int((row['id'] if isinstance(row, sqlite3.Row) else row[0]) or 0)
            bqr = str((row['bqr'] if isinstance(row, sqlite3.Row) else row[1]) or '').strip()
            tipo_id = str((row['tipo_id'] if isinstance(row, sqlite3.Row) else row[2]) or '').strip()
            if rid > 0:
                deleted_ids.append(rid)
            if bqr:
                deleted_bqrs.append(bqr)
            folder_removed, _folder_path = _remove_evidence_tree(bqr, tipo_id)
            if folder_removed:
                folders_removed += 1

        cur.execute(f'DELETE FROM {table_name}')
        if table_name == 'id_logistica' and deleted_ids:
            try:
                from app.routes.logistica.administrativo.relatorios import STATUS_TABLE

                placeholders = ','.join(['?'] * len(deleted_ids))
                cur.execute(f'DELETE FROM {STATUS_TABLE} WHERE rid IN ({placeholders})', deleted_ids)
            except Exception:
                pass
        for bqr in sorted(set(deleted_bqrs)):
            _delete_from_table_if_exists(cur, 'pendencias_logistica', 'bqr=?', (bqr,))
        if deleted_bqrs:
            try:
                from app.routes.logistica.administrativo.lista_mestra import delete_master_rows_by_bqrs

                delete_master_rows_by_bqrs(cur, deleted_bqrs)
            except Exception:
                pass
        _reset_table_sequence(cur, table_name)
        conn.commit()
        return {
            'ok': True,
            'table': table_name,
            'label': TABLE_LABELS.get(table_name, table_name),
            'deleted_count': len(rows),
            'folders_removed': folders_removed,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _detail_item_from_row(row: sqlite3.Row) -> dict:
    return _servico._detail_item_from_row(row, _get_part_name_eng_by_pn=_get_part_name_eng_by_pn)


@bp.route('/logistica/administrativo/registros')
@login_required
def log_registros():
    ensure_id_logistica_tables()
    _normalized_types_on_tables()
    return render_template('logistica/administrativo/registros.html', system_name='logistica')


@bp.get('/logistica/administrativo/registros/data')
@login_required
def log_registros_data():
    return jsonify(_query_table_rows('id_logistica', request.args, include_pagination=True))


@bp.get('/logistica/administrativo/registros/export')
@login_required
def log_registros_export():
    return _export_table_rows('id_logistica')


@bp.post('/logistica/administrativo/registros/import')
@login_required
def log_registros_import():
    return _import_into_table('id_logistica')


@bp.post('/logistica/administrativo/registros/clear')
@login_required
def log_registros_clear_table():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        return jsonify(_clear_records_table('id_logistica'))
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


def _apagar_na_lista_mestra(cur, bqrs: list[str]) -> None:
    # import tardio: lista_mestra importa o pacote de reclamacoes
    from app.routes.logistica.administrativo.lista_mestra import delete_master_rows_by_bqrs

    delete_master_rows_by_bqrs(cur, bqrs)


def _detalhe(rid: int, *, arquivo: bool):
    ensure_id_logistica_tables()
    return responder(*_acoes.detalhar(rid, arquivo=arquivo, get_conn=_get_conn, montar_item=_detail_item_from_row))


def _excluir(rid: int, *, arquivo: bool):
    ensure_id_logistica_tables()
    return responder(*_acoes.excluir(
        rid, arquivo=arquivo, get_conn=_get_conn, remover_evidencias=_remove_evidence_tree,
        apagar_na_lista_mestra=_apagar_na_lista_mestra))


@bp.get('/logistica/administrativo/registros/<int:rid>/detail')
@login_required
def log_registros_detail(rid: int):
    return _detalhe(rid, arquivo=False)


@bp.post('/logistica/administrativo/registros/<int:rid>/delete')
@login_required
def log_registros_delete(rid: int):
    return _excluir(rid, arquivo=False)


@bp.post('/logistica/administrativo/registros/<int:rid>/archive')
@login_required
def log_registros_archive(rid: int):
    ensure_id_logistica_tables()
    return responder(*_acoes.arquivar(rid, get_conn=_get_conn))


@bp.post('/logistica/administrativo/registros/archive-bulk')
@login_required
def log_registros_archive_bulk():
    ensure_id_logistica_tables()
    return responder(*_acoes.arquivar_em_lote(request.get_json(silent=True) or {}, get_conn=_get_conn))


@bp.get('/logistica/administrativo/registros/arquivo/data')
@login_required
def log_registros_arquivo_data():
    return jsonify(_query_table_rows('id_logistica_arquivo', request.args, include_pagination=True))


@bp.get('/logistica/administrativo/registros/arquivo/export')
@login_required
def log_registros_arquivo_export():
    return _export_table_rows('id_logistica_arquivo')


@bp.post('/logistica/administrativo/registros/arquivo/import')
@login_required
def log_registros_arquivo_import():
    return _import_into_table('id_logistica_arquivo')


@bp.post('/logistica/administrativo/registros/arquivo/clear')
@login_required
def log_registros_arquivo_clear_table():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        return jsonify(_clear_records_table('id_logistica_arquivo'))
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/logistica/administrativo/registros/arquivo/<int:rid>/detail')
@login_required
def log_registros_arquivo_detail(rid: int):
    return _detalhe(rid, arquivo=True)


@bp.post('/logistica/administrativo/registros/arquivo/<int:rid>/delete')
@login_required
def log_registros_arquivo_delete(rid: int):
    return _excluir(rid, arquivo=True)
