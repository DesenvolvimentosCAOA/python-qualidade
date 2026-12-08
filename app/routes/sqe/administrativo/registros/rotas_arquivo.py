"""SQE > Administrativo > Registros: rotas_arquivo.

Parte do pacote app.routes.sqe.administrativo.registros (dividido do antigo registros.py; URLs e nomes de endpoint inalterados).
"""
import sys
from app.services.sqe.administrativo.registros import detalhe as _detalhe, exclusao as _exclusao
from app.web import responder
from app.routes import bp, login_required
from flask import jsonify, request
from .acoes import _clear_records_table, _require_admin_json
from .consultas import _export_table_rows, _query_table_rows
from .edicao import _normalize_edit_payload, _source_bqr_for_record, _update_bqr_information
from .importacao import _import_into_table
from .normalizacao import _remove_evidence_tree
from .rotas_registros import _apagar_na_lista_mestra

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


@bp.get('/sqe/administrativo/registros/arquivo/data')
@login_required
def sq_registros_arquivo_data():
    return jsonify(_query_table_rows('id_ckd_arquivo', request.args, include_pagination=True))


@bp.get('/sqe/administrativo/registros/arquivo/export')
@login_required
def sq_registros_arquivo_export():
    return _export_table_rows('id_ckd_arquivo')


@bp.post('/sqe/administrativo/registros/arquivo/import')
@login_required
def sq_registros_arquivo_import():
    return _import_into_table('id_ckd_arquivo')


@bp.post('/sqe/administrativo/registros/arquivo/clear')
@login_required
def sq_registros_arquivo_clear_table():
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        return jsonify(_clear_records_table('id_ckd_arquivo'))
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/sqe/administrativo/registros/arquivo/<int:rid>/detail')
@login_required
def sq_registros_arquivo_detail(rid: int):
    corpo, status = _detalhe.detalhar(rid, request.args, arquivo=True, get_conn=_pkg._get_conn)
    return responder(corpo, status)


@bp.post('/sqe/administrativo/registros/arquivo/<int:rid>/update')
@login_required
def sq_registros_arquivo_update(rid: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    source = str(request.args.get('source') or 'id_ckd_arquivo').strip().lower()
    payload = request.get_json(silent=True) or {}
    updates = _normalize_edit_payload(payload)

    conn = _pkg._get_conn()
    try:
        cur = conn.cursor()
        bqr = _source_bqr_for_record(cur, source, rid, archived=True)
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


@bp.post('/sqe/administrativo/registros/arquivo/<int:rid>/delete')
@login_required
def sq_registros_arquivo_delete(rid: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    corpo, status = _exclusao.excluir(
        rid, request.args, arquivo=True, get_conn=_pkg._get_conn,
        remover_evidencias=_remove_evidence_tree, apagar_na_lista_mestra=_apagar_na_lista_mestra)
    return responder(corpo, status)
