"""SQE > Administrativo > Registros: rotas_registros.

Parte do pacote app.routes.sqe.administrativo.registros (dividido do antigo registros.py; URLs e nomes de endpoint inalterados).
"""
import sys
from app.services.sqe.administrativo.registros import detalhe as _detalhe, exclusao as _exclusao
from app.web import responder
from app.common.sql import reset_table_sequence as _reset_table_sequence
from app.routes import bp, login_required
from app.routes.sqe.administrativo.relatorios import _get_part_name_eng_by_pn
from flask import jsonify, render_template, request
from .acoes import _archive_record, _clear_records_table, _require_admin_json
from .consultas import _export_table_rows, _query_table_rows
from .edicao import _normalize_edit_payload, _source_bqr_for_record, _update_bqr_information
from .importacao import _import_into_table
from .normalizacao import _coerce_int, _normalized_types_on_tables, _remove_evidence_tree

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


def _apagar_na_lista_mestra(cur, bqr) -> None:
    try:
        from app.routes.sqe.administrativo.lista_mestra import delete_master_rows_by_bqrs

        delete_master_rows_by_bqrs(cur, [bqr])
    except Exception:
        pass


@bp.route('/sqe/administrativo/registros')
@login_required
def sq_registros():
    _normalized_types_on_tables()
    return render_template('sqe/administrativo/registros.html', system_name='sqe')


@bp.get('/sqe/administrativo/registros/data')
@login_required
def sq_registros_data():
    return jsonify(_query_table_rows('id_ckd', request.args, include_pagination=True))


@bp.get('/sqe/administrativo/registros/export')
@login_required
def sq_registros_export():
    return _export_table_rows('id_ckd')


@bp.post('/sqe/administrativo/registros/import')
@login_required
def sq_registros_import():
    return _import_into_table('id_ckd')


@bp.post('/sqe/administrativo/registros/clear')
@login_required
def sq_registros_clear_table():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        return jsonify(_clear_records_table('id_ckd'))
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/sqe/administrativo/registros/<int:rid>/detail')
@login_required
def sq_registros_detail(rid: int):
    corpo, status = _detalhe.detalhar(
        rid, request.args, arquivo=False, get_conn=_pkg._get_conn, part_name_eng=_get_part_name_eng_by_pn)
    return responder(corpo, status)


@bp.post('/sqe/administrativo/registros/<int:rid>/update')
@login_required
def sq_registros_update(rid: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    source = str(request.args.get('source') or 'id_ckd').strip().lower()
    payload = request.get_json(silent=True) or {}
    updates = _normalize_edit_payload(payload)

    conn = _pkg._get_conn()
    try:
        cur = conn.cursor()
        bqr = _source_bqr_for_record(cur, source, rid, archived=False)
        totals = _update_bqr_information(cur, bqr, updates)
        conn.commit()
        return jsonify({'ok': True, 'bqr': bqr, 'updated': totals})
    except LookupError as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()


@bp.post('/sqe/administrativo/registros/<int:rid>/delete')
@login_required
def sq_registros_delete(rid: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    corpo, status = _exclusao.excluir(
        rid, request.args, arquivo=False, get_conn=_pkg._get_conn,
        remover_evidencias=_remove_evidence_tree, apagar_na_lista_mestra=_apagar_na_lista_mestra)
    return responder(corpo, status)


@bp.post('/sqe/administrativo/registros/<int:rid>/archive')
@login_required
def sq_registros_archive(rid: int):
    conn = _pkg._get_conn()
    try:
        cur = conn.cursor()
        result = _archive_record(cur, rid)
        if not result.get('ok'):
            return jsonify(result), 404
        _reset_table_sequence(cur, 'id_ckd')
        conn.commit()
        return jsonify(result)
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()


@bp.post('/sqe/administrativo/registros/archive-bulk')
@login_required
def sq_registros_archive_bulk():
    payload = request.get_json(silent=True) or {}
    raw_ids = payload.get('ids') or []
    ids: list[int] = []
    for raw_id in raw_ids:
        parsed = _coerce_int(raw_id, 0)
        if parsed > 0 and parsed not in ids:
            ids.append(parsed)
    if not ids:
        return jsonify({'ok': False, 'error': 'Nenhum ID válido foi informado.'}), 400

    conn = _pkg._get_conn()
    try:
        cur = conn.cursor()
        archived = []
        missing = []
        for rid in ids:
            result = _archive_record(cur, rid)
            if result.get('ok'):
                archived.append(result)
            else:
                missing.append({'id': rid, 'error': result.get('error') or 'ID não encontrado.'})
        _reset_table_sequence(cur, 'id_ckd')
        conn.commit()
        return jsonify({
            'ok': True,
            'archived': archived,
            'missing': missing,
            'archived_count': len(archived),
        })
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()
