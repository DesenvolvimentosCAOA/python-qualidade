"""Nacionais › Controle › Registros de BQR: BQRs nacionais (NBR) lançados nas reclamações SQE.

Somente leitura. Os NBR são gerados em SQE › Reclamações › ID e ficam em id_ckd (bind sqe);
id_ckd_arquivo entra quando existir, sem duplicar um BQR que ainda esteja em id_ckd.
"""
from __future__ import annotations

import mimetypes
import os
import tempfile
import zipfile
from io import BytesIO
from typing import Any

from flask import abort, jsonify, render_template, request, send_file, url_for

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import get_conn
from app.evidence_media import send_evidence
from app.routes import bp, login_required
# Mesma pasta e mesma organização das evidências de SQE › Reclamações (Enviadas).
from app.routes.sqe.reclamacoes.enviadas import (
    EVIDENCE_GROUP_META,
    _detect_evidence_group,
    _download_filename_token,
    _format_file_size,
)
from app.routes.sqe.reclamacoes.id import _resolve_evidence_target_dir
from app.timezone_utils import brasilia_now
from app.services.nacionais.controle import (
    EXPORT_COLUMNS,
    NBR_PATTERN,
    _parse_date,
    _status,
    _text,
    _year,
    build_workbook,
    filter_records,
)
from app.services.nacionais import controle as _servico
from app.services.nacionais.controle import (
    SOURCE_TABLES,
)
from app.common.excel import XLSX_MIMETYPE


SYSTEM_KEY = 'nacionais'
MENU_NAME = 'Controle'
PAGE_NAME = 'Registros de BQR'
SELECT_COLUMNS = tuple(column for column, _ in EXPORT_COLUMNS if column not in ('status', 'fonte')) + ('status_registro', 'impacto')
ZIP_SPOOL_BYTES = 32 * 1024 * 1024  # acima disso o ZIP vai para arquivo temporário, não para a memória
# Fotos e vídeos já são comprimidos: guardar sem recompressão poupa CPU do servidor.
ZIP_STORED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.heic', '.heif', '.avif',
                         '.mp4', '.mov', '.webm', '.avi', '.mkv', '.zip', '.rar', '.7z'}
def _guard():
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, False):
        return None
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta página.'}), 403


def load_nbr_records() -> list[dict[str, Any]]:
    return _servico.load_nbr_records(SELECT_COLUMNS=SELECT_COLUMNS, get_conn=get_conn)


@bp.route('/nacionais/controle/registros-bqr')
@login_required
def nacionais_controle_registros_bqr():
    return render_template('nacionais/controle/registros_bqr.html', system_name='nacionais')


@bp.get('/nacionais/controle/registros-bqr/data')
@login_required
def nacionais_controle_registros_bqr_data():
    guard = _guard()
    if guard:
        return guard
    records = load_nbr_records()
    items = filter_records(records, request.args)
    return jsonify({
        'ok': True,
        'items': [{column: item.get(column) for column, _ in EXPORT_COLUMNS} for item in items],
        'total': len(items),
        'total_geral': len(records),
        'ativos': sum(1 for item in records if item['status'] == 'ATIVO'),
        'cancelados': sum(1 for item in records if item['status'] == 'CANCELADO'),
        'anos': sorted({_year(item) for item in records if _year(item)}, reverse=True),
    })


@bp.get('/nacionais/controle/registros-bqr/export')
@login_required
def nacionais_controle_registros_bqr_export():
    guard = _guard()
    if guard:
        return guard
    items = filter_records(load_nbr_records(), request.args)
    filename = f"registros_bqr_nacionais_{brasilia_now().strftime('%Y%m%d_%H%M')}.xlsx"
    return send_file(
        build_workbook(items),
        as_attachment=True,
        download_name=filename,
        mimetype=XLSX_MIMETYPE,
    )

# ---------------------------------------------------------------- detalhe e evidências de um NBR

def find_record(bqr: str) -> dict[str, Any] | None:
    return _servico.find_record(bqr, load_nbr_records=load_nbr_records)


def _record_or_404(bqr: str) -> dict[str, Any]:
    record = find_record(bqr)
    if record is None:
        abort(404)
    return record


def evidence_folder(record: dict) -> str:
    folder, _subdir = _resolve_evidence_target_dir(record['bqr'], record.get('tipo_id') or '')
    return folder


def evidence_files(record: dict) -> list[tuple[str, str]]:
    return _servico.evidence_files(record, evidence_folder=evidence_folder)


def build_evidence_payload(record: dict) -> dict[str, Any]:
    groups = {key: {'key': key, 'label': label, 'items': []} for key, label in EVIDENCE_GROUP_META}
    total_bytes = 0
    files = evidence_files(record)
    for name, path in files:
        size = os.path.getsize(path)
        total_bytes += size
        mime = mimetypes.guess_type(name)[0] or ''
        kind = 'image' if mime.startswith('image/') else 'video' if mime.startswith('video/') else 'file'
        group = _detect_evidence_group(name)
        groups.get(group, groups['evidencias'])['items'].append({
            'name': name,
            'size': _format_file_size(size),
            'kind': kind,
            'url': url_for('main.nacionais_controle_registros_bqr_evidence_file', bqr=record['bqr'], filename=name),
        })
    _folder, subdir = _resolve_evidence_target_dir(record['bqr'], record.get('tipo_id') or '')
    return {
        'total': len(files),
        'total_size': _format_file_size(total_bytes),
        'pasta': f"SQE\\{subdir}\\{record['bqr']}",
        'zip_url': url_for('main.nacionais_controle_registros_bqr_evidence_zip', bqr=record['bqr']) if files else '',
        'groups': [{**group, 'count': len(group['items'])} for group in groups.values()],
    }


@bp.get('/nacionais/controle/registros-bqr/<bqr>/detail')
@login_required
def nacionais_controle_registros_bqr_detail(bqr: str):
    guard = _guard()
    if guard:
        return guard
    record = find_record(bqr)
    if record is None:
        return jsonify({'ok': False, 'error': 'BQR nacional não encontrado.'}), 404
    fields = [column for column, _ in EXPORT_COLUMNS] + ['impacto']
    return jsonify({'ok': True, 'record': {field: record.get(field) for field in fields}})


@bp.get('/nacionais/controle/registros-bqr/<bqr>/evidencias')
@login_required
def nacionais_controle_registros_bqr_evidence(bqr: str):
    guard = _guard()
    if guard:
        return guard
    record = find_record(bqr)
    if record is None:
        return jsonify({'ok': False, 'error': 'BQR nacional não encontrado.'}), 404
    try:
        payload = build_evidence_payload(record)
    except OSError:
        return jsonify({'ok': False, 'error': 'Não foi possível acessar a pasta de evidências agora. Tente novamente.'}), 503
    return jsonify({'ok': True, **payload})


@bp.get('/nacionais/controle/registros-bqr/<bqr>/evidencias/<path:filename>')
@login_required
def nacionais_controle_registros_bqr_evidence_file(bqr: str, filename: str):
    guard = _guard()
    if guard:
        return guard
    record = _record_or_404(bqr)
    return send_evidence(evidence_folder(record), filename)


@bp.get('/nacionais/controle/registros-bqr/<bqr>/evidencias.zip')
@login_required
def nacionais_controle_registros_bqr_evidence_zip(bqr: str):
    guard = _guard()
    if guard:
        return guard
    record = find_record(bqr)
    if record is None:
        return jsonify({'ok': False, 'error': 'BQR nacional não encontrado.'}), 404
    files = evidence_files(record)
    if not files:
        return jsonify({'ok': False, 'error': 'Este BQR não tem evidências para baixar.'}), 404
    # Arquivo temporário (em disco acima de ZIP_SPOOL_BYTES): vídeos grandes não ocupam a memória do serviço.
    buffer = tempfile.SpooledTemporaryFile(max_size=ZIP_SPOOL_BYTES)
    with zipfile.ZipFile(buffer, 'w') as archive:
        for name, path in files:
            stored = os.path.splitext(name)[1].lower() in ZIP_STORED_EXTENSIONS
            archive.write(path, arcname=name, compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
    buffer.seek(0)
    tokens = [_download_filename_token(record.get(field)) for field in ('bqr', 'part_number', 'part_name')]
    download_name = '_'.join(token for token in tokens if token) + '_evidencias.zip'
    return send_file(buffer, mimetype='application/zip', as_attachment=True, download_name=download_name)
