import os
import posixpath
import sqlite3
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from io import BytesIO
from flask import render_template, request, jsonify, send_file, session, url_for
from app.services.sqe.administrativo import relatorio_geracao as _relatorio_geracao
from app.services.sqe.administrativo import relatorio_status as _relatorio_status
from app.web import responder
from app.routes import bp, login_required
from app.routes.sqe.reclamacoes.id import DB_PATH as SQE_DB_PATH
from openpyxl import Workbook
from openpyxl import load_workbook
from app.timezone_utils import brasilia_date_br, brasilia_timestamp
from app.schema import schema_sqe as _schema_sqe
from app.services.sqe.administrativo.relatorios import (
    _NS_DOC_REL,
    _NS_MAIN,
    _NS_REL,
    _NS_XDR,
    _REPORT_EXCEL_IMAGE_MIME_TYPES,
    _REPORT_VIDEO_MIME_TYPES,
    _fmt_date_ddmmyyyy,
    _fmt_date_en,
    _get_part_name_eng_by_pn,
    _is_melhoria_report,
    _is_reposicao_report,
    _report_base_name,
    _report_build_one_cell_anchor,
    _report_build_two_cell_anchor,
    _report_build_videos_zip,
    _report_cell_box,
    _report_collect_cell_placements,
    _report_collect_grid_placements,
    _report_concat_header,
    _report_detect_video_extension,
    _report_ensure_content_type,
    _report_ensure_override,
    _report_insert_worksheet_child,
    _report_next_index,
    _report_next_rel_id,
    _translate_batch,
    _translate_batch_or_original,
)
from app import paths
from app.services.sqe.administrativo import relatorios as _servico
from app.services.sqe.administrativo.relatorios import (
    _report_image_paths_by_prefix,
    _report_video_paths_by_prefix,
)
from app.common.excel import XLSX_MIMETYPE


@bp.route('/sqe/administrativo/relatorios')
@login_required
def sq_relatorios():
    _ensure_relatorio_status_table()
    return render_template('sqe/administrativo/relatorios.html', system_name='sqe')


@bp.get('/sqe/administrativo/relatorios/status')
@login_required
def sq_relatorios_status():
    corpo, status = _relatorio_status.consultar(
        request.args, ensure_tabela=_ensure_relatorio_status_table, get_conn=_get_conn)
    return responder(corpo, status)


@bp.post('/sqe/administrativo/relatorios/<int:rid>/mark-downloaded')
@login_required
def sq_relatorios_mark_downloaded(rid: int):
    try:
        _mark_relatorio_downloaded(rid)
        return jsonify({'ok': True, 'rid': rid})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/sqe/administrativo/relatorios/translate')
@login_required
def sq_relatorios_translate():
    payload = request.get_json(silent=True) or {}
    text = (payload.get('text') or '').strip()
    source = (payload.get('source') or 'pt').strip() or 'pt'
    target = (payload.get('target') or 'en').strip() or 'en'
    if not text:
        return jsonify({'ok': False, 'error': 'Texto vazio'}), 400
    try:
        translated_list = _translate_batch([text], source=source, target=target)
        out = translated_list[0] if translated_list else ''
        return jsonify({'ok': True, 'text_translated': out})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


# Reaproveita a mesma base do módulo de registros (app.db)
DB_PATH = SQE_DB_PATH
TEMPLATE_DIR = paths.XLSX_TEMPLATE_DIR
TEMPLATE_FILENAME = 'Template_Relatório.xlsx'
TEMPLATE_PATH = os.path.abspath(os.path.join(TEMPLATE_DIR, TEMPLATE_FILENAME))

def _find_template_path() -> str:
    return _servico._find_template_path(TEMPLATE_DIR=TEMPLATE_DIR, TEMPLATE_PATH=TEMPLATE_PATH)


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_relatorio_status_table() -> None:
    # DDL em app/schema/schema_sqe.py
    _schema_sqe.ensure_relatorios_status(connect=_get_conn)


def _mark_relatorio_generated(rid: int) -> None:
    return _servico._mark_relatorio_generated(
        rid,
        _ensure_relatorio_status_table=_ensure_relatorio_status_table,
        _get_conn=_get_conn)


def _mark_relatorio_downloaded(rid: int) -> None:
    return _servico._mark_relatorio_downloaded(
        rid,
        _ensure_relatorio_status_table=_ensure_relatorio_status_table,
        _get_conn=_get_conn)


LABEL_EN = {
    'id': 'ID',
    'bqr': 'BQR',
    'data': 'Date',
    'colaborador': 'Collaborator',
    'marca': 'Brand',
    'modelo': 'Model',
    'part_number': 'Part Number',
    'part_name': 'Part Name',
    'qtde': 'Quantity',
    'lote': 'Lot',
    'lote_case': 'Lot Case',
    'grupo_falha': 'Failure Group',
    'modo_falha': 'Failure Mode',
    'descricao_problema': 'Description',
    'diferenca_okng': 'OK/NG Difference',
    'impacto': 'Impact',
    'contencao': 'Containment',
    'reparo': 'Repair',
    'teste_aba': 'ABA Test',
    'resultado_aba': 'ABA Result',
    'tipo_id': 'ID Type',
}


def _get_user_cargo_en() -> str:
    return _servico._get_user_cargo_en(_get_logged_user_profile=_get_logged_user_profile)


def _get_logged_user_profile() -> dict:
    """Fetch logged user profile from usuarios DB.

    Returns {'nome': str, 'cargo': str}.
    """
    try:
        uname = session.get('username') or ''
        mat = int(uname) if uname.isdigit() else None
        if mat is None:
            return {'nome': uname or '', 'cargo': ''}
        try:
            from app.routes.usuarios.bd_usuarios import ensure_schema as _ensure_user_schema, DB_PATH as _USERS_DB
            _ensure_user_schema()
            conn = sqlite3.connect(_USERS_DB)
            try:
                cur = conn.cursor()
                cur.execute('SELECT Colaborador, Cargo FROM usuarios WHERE Matricula = ? LIMIT 1', (mat,))
                r = cur.fetchone()
                nome = ((r[0] if r else '') or '').strip()
                cargo = ((r[1] if r else '') or '').strip()
            finally:
                conn.close()
        except Exception:
            nome = ''
            cargo = ''
        if not nome:
            nome = uname
        return {'nome': nome, 'cargo': cargo}
    except Exception:
        return {'nome': '', 'cargo': ''}


def _report_evidence_dir(bqr: str, tipo_id: str) -> str:
    try:
        from app.routes.sqe.reclamacoes.id import _resolve_evidence_target_dir

        folder, _subdir = _resolve_evidence_target_dir(bqr or '', tipo_id or '')
        return folder if os.path.isdir(folder) else ''
    except Exception:
        return ''


def _report_resolve_target(source_path: str, target: str) -> str:
    if target.startswith('/'):
        return target.lstrip('/')
    return posixpath.normpath(posixpath.join(posixpath.dirname(source_path), target))


def _report_collect_image_placements(item: dict, ws=None) -> list[dict]:
    return _servico._report_collect_image_placements(item, ws, _report_evidence_dir=_report_evidence_dir)


def _report_collect_video_paths(item: dict) -> list[str]:
    return _servico._report_collect_video_paths(item, _report_evidence_dir=_report_evidence_dir)


def _report_inject_images_into_xlsx(xlsx_bytes: bytes, sheet_path: str, placements: list[dict]) -> bytes:
    return _servico._report_inject_images_into_xlsx(
        xlsx_bytes,
        sheet_path,
        placements,
        _report_resolve_target=_report_resolve_target)


@bp.get('/sqe/administrativo/relatorios/<int:rid>/videos-zip')
@login_required
def sq_relatorio_download_videos_zip(rid: int):
    corpo, status = _relatorio_geracao.videos_zip(rid, get_conn=_get_conn, coletar_videos=_report_collect_video_paths)
    return send_file(**corpo) if status == 200 else responder(corpo, status)


@bp.post('/sqe/administrativo/relatorios/<int:rid>/xlsx')
@login_required
def sq_relatorio_generate_xlsx(rid: int):
    """Gera o XLSX do relatório do ID, com as imagens de evidência, para download."""
    corpo, status = _relatorio_geracao.gerar_xlsx(
        rid, request.get_json(silent=True),
        get_conn=_get_conn,
        caminho_modelo=_find_template_path,
        traduzir=_translate_batch_or_original,
        part_name_eng=_get_part_name_eng_by_pn,
        perfil=_get_logged_user_profile,
        cargo_en=_get_user_cargo_en,
        coletar_videos=_report_collect_video_paths,
        coletar_imagens=_report_collect_image_placements,
        inserir_imagens=_report_inject_images_into_xlsx,
        marcar_gerado=_mark_relatorio_generated)
    if status != 200:
        return responder(corpo, status)
    response = send_file(**corpo['anexo'])
    response.headers['X-Has-Videos'] = '1' if corpo['tem_videos'] else '0'
    if corpo['tem_videos']:
        response.headers['X-Videos-Download-Url'] = url_for('main.sq_relatorio_download_videos_zip', rid=rid)
    return response
