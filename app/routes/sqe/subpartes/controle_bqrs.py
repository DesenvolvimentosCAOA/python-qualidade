"""SQE > Sub-Partes: controle_bqrs.

Parte do pacote app.routes.sqe.subpartes (dividido do antigo subpartes.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
import mimetypes
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp
from flask import request, send_file, url_for
from io import BytesIO
from pathlib import Path
from .base import _context, _ensure_subpartes_bqr_tables, _get_conn, _safe_int, _subpartes_bqr_date_expr, _subpartes_bqr_query_parts
from app.common.excel import XLSX_MIMETYPE
from app.services.sqe.subpartes import controle_bqrs as _servico_controle_bqrs
from app.web import responder

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


@bp.get('/sqe/sub-partes/controle-bqrs')
@login_required
def sq_subpartes_controle_bqrs():
    _ensure_subpartes_bqr_tables()
    return _pkg.render_template(
        'sqe/subpartes/controle_bqrs.html',
        **_context('Controle de BQRs'),
    )


@bp.get('/sqe/sub-partes/controle-bqrs/data')
@login_required
def sq_subpartes_controle_bqrs_data():
    corpo, status = _servico_controle_bqrs.controle_bqrs_data(
        args=request.args,
        _ensure_subpartes_bqr_tables=_ensure_subpartes_bqr_tables,
        _get_conn=_get_conn)
    return responder(corpo, status)


@bp.get('/sqe/sub-partes/controle-bqrs/<int:record_id>/detail')
@login_required
def sq_subpartes_controle_bqrs_detail(record_id: int):
    from app.routes.sqe.reclamacoes.enviadas import (
        SUBPARTE_EVIDENCE_GROUP_META,
        _detect_evidence_group,
        _fetch_pendencia_by_bqr,
        _format_file_size,
    )
    from app.routes.sqe.reclamacoes.id import _resolve_evidence_target_dir
    corpo, status = _servico_controle_bqrs.controle_bqrs_detail(
        record_id,
        SUBPARTE_EVIDENCE_GROUP_META=SUBPARTE_EVIDENCE_GROUP_META,
        _detect_evidence_group=_detect_evidence_group,
        _ensure_subpartes_bqr_tables=_ensure_subpartes_bqr_tables,
        _fetch_pendencia_by_bqr=_fetch_pendencia_by_bqr,
        _format_file_size=_format_file_size,
        _get_conn=_get_conn,
        _resolve_evidence_target_dir=_resolve_evidence_target_dir,
        url_for=url_for)
    return responder(corpo, status)


@bp.get('/sqe/sub-partes/controle-bqrs/<int:record_id>/evidencias/<path:filename>')
@login_required
def sq_subpartes_controle_bqrs_evidence_file(record_id: int, filename: str):
    _ensure_subpartes_bqr_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('SELECT COALESCE("BQR", "") AS bqr FROM id_subpartes WHERE id = ?', (record_id,))
        row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        return ('', 404)

    safe_name = Path(filename).name
    if safe_name != filename:
        return ('', 404)
    from app.routes.sqe.reclamacoes.id import _resolve_evidence_target_dir

    folder_path, _tipo_dir = _resolve_evidence_target_dir(row['bqr'], 'SUB-PARTES')
    folder = Path(folder_path).resolve()
    file_path = (folder / safe_name).resolve()
    if file_path.parent != folder or not file_path.is_file():
        return ('', 404)
    return send_file(str(file_path))


@bp.get('/sqe/sub-partes/controle-bqrs/exportar')
@login_required
def sq_subpartes_controle_bqrs_exportar():
    corpo, status = _servico_controle_bqrs.controle_bqrs_exportar(
        args=request.args,
        _ensure_subpartes_bqr_tables=_ensure_subpartes_bqr_tables,
        _get_conn=_get_conn)
    return send_file(**corpo) if status == 200 else responder(corpo, status)
