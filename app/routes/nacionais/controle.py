"""Nacionais › Controle › Registros de BQR: BQRs nacionais (NBR) lançados nas reclamações SQE.

Somente leitura. Os NBR são gerados em SQE › Reclamações › ID e ficam em id_ckd (bind sqe);
id_ckd_arquivo entra quando existir, sem duplicar um BQR que ainda esteja em id_ckd.
"""
from __future__ import annotations

import mimetypes
import os
import re
import tempfile
import zipfile
from datetime import datetime
from io import BytesIO
from typing import Any

from flask import abort, jsonify, render_template, request, send_file, url_for
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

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


SYSTEM_KEY = 'nacionais'
MENU_NAME = 'Controle'
PAGE_NAME = 'Registros de BQR'
SOURCE_TABLES = (('id_ckd', 'Atual'), ('id_ckd_arquivo', 'Arquivo'))
NBR_PATTERN = re.compile(r'^NBR-(\d+)-(\d{2})$')
STATUS_FILTERS = {'ativos': 'ATIVO', 'cancelados': 'CANCELADO'}
# (coluna, título) na ordem da exportação; as primeiras também aparecem na tabela da página.
EXPORT_COLUMNS = (
    ('bqr', 'BQR'),
    ('data', 'Data'),
    ('status', 'Status'),
    ('tipo_id', 'Tipo'),
    ('modelo', 'Modelo'),
    ('part_number', 'Part Number'),
    ('part_name', 'Part Name'),
    ('qtde', 'Qtde'),
    ('lote', 'Lote'),
    ('lote_case', 'Lote Case'),
    ('origem', 'Origem'),
    ('grupo_falha', 'Grupo de Falha'),
    ('modo_falha', 'Modo de Falha'),
    ('local_problema', 'Local do Problema'),
    ('predio', 'Prédio'),
    ('descricao_problema', 'Descrição do Problema'),
    ('diferenca_okng', 'Diferença OK/NG'),
    ('teste_aba', 'Teste ABA'),
    ('resultado_aba', 'Resultado ABA'),
    ('contencao', 'Contenção'),
    ('reparo', 'Reparo'),
    ('colaborador', 'Colaborador'),
    ('emitted_at', 'Emitido em'),
    ('cancelado_em', 'Cancelado em'),
    ('cancelado_por', 'Cancelado por'),
    ('fonte', 'Tabela'),
)
SELECT_COLUMNS = tuple(column for column, _ in EXPORT_COLUMNS if column not in ('status', 'fonte')) + ('status_registro', 'impacto')
ZIP_SPOOL_BYTES = 32 * 1024 * 1024  # acima disso o ZIP vai para arquivo temporário, não para a memória
# Fotos e vídeos já são comprimidos: guardar sem recompressão poupa CPU do servidor.
ZIP_STORED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.heic', '.heif', '.avif',
                         '.mp4', '.mov', '.webm', '.avi', '.mkv', '.zip', '.rar', '.7z'}
SEARCH_FIELDS = ('bqr', 'modelo', 'part_number', 'part_name', 'lote', 'origem', 'grupo_falha', 'modo_falha',
                 'local_problema', 'predio', 'descricao_problema', 'colaborador')


def _guard():
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, False):
        return None
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta página.'}), 403


def _text(value: Any) -> str:
    return str(value if value is not None else '').strip()


def _parse_date(value: Any) -> datetime | None:
    raw = _text(value)
    for fmt in ('%d/%m/%Y', '%Y-%m-%d', '%d/%m/%Y %H:%M', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    return None


def _status(row: dict) -> str:
    raw = _text(row.get('status_registro')).upper()
    if raw.startswith('CANCEL') or _text(row.get('tipo_id')).upper().startswith('CANCEL') or _text(row.get('cancelado_em')):
        return 'CANCELADO'
    return raw or 'ATIVO'


def load_nbr_records() -> list[dict[str, Any]]:
    """Todos os NBR, do mais recente (ano e sequência) para o mais antigo."""
    records: dict[str, dict[str, Any]] = {}
    conn = get_conn('sqe')
    try:
        for table, label in SOURCE_TABLES:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                continue
            available = {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')}
            columns = ', '.join(f'"{c}"' if c in available else f"'' AS \"{c}\"" for c in SELECT_COLUMNS)
            rows = conn.execute(
                f'''SELECT {columns} FROM "{table}"
                     WHERE UPPER(TRIM(COALESCE(bqr, ''))) LIKE 'NBR-%' ''',
            ).fetchall()
            for row in rows:
                item = {key: row[key] for key in row.keys()}
                item['bqr'] = _text(item['bqr']).upper()
                # O mesmo BQR em id_ckd e no arquivo é o mesmo registro: vale o de id_ckd.
                if item['bqr'] in records:
                    continue
                item['status'] = _status(item)
                item['fonte'] = label
                records[item['bqr']] = item
    finally:
        conn.close()

    def order(item: dict) -> tuple:
        match = NBR_PATTERN.match(item['bqr'])
        if match:
            return (int(match.group(2)), int(match.group(1)), item['bqr'])
        parsed = _parse_date(item.get('data'))
        return ((parsed.year % 100) if parsed else -1, -1, item['bqr'])

    return sorted(records.values(), key=order, reverse=True)


def _year(item: dict) -> str:
    match = NBR_PATTERN.match(item['bqr'])
    if match:
        return f'20{match.group(2)}'
    parsed = _parse_date(item.get('data'))
    return str(parsed.year) if parsed else ''


def filter_records(records: list[dict], args) -> list[dict]:
    status = STATUS_FILTERS.get(_text(args.get('status')).lower(), '')
    year = _text(args.get('ano'))
    terms = [term for term in _text(args.get('q')).casefold().split() if term]
    selected = []
    for item in records:
        if status and item['status'] != status:
            continue
        if year and _year(item) != year:
            continue
        if terms:
            haystack = ' '.join(_text(item.get(field)) for field in SEARCH_FIELDS).casefold()
            if not all(term in haystack for term in terms):
                continue
        selected.append(item)
    return selected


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


def _excel_value(column: str, value: Any) -> Any:
    if column == 'qtde':
        try:
            return int(value)
        except (TypeError, ValueError):
            return _text(value)
    if column == 'data':
        parsed = _parse_date(value)
        return parsed.date() if parsed else _text(value)
    return _text(value)


def build_workbook(items: list[dict]) -> BytesIO:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'NBR'
    sheet.append([title for _, title in EXPORT_COLUMNS])
    header_fill = PatternFill('solid', fgColor='1F2937')
    for cell in sheet[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = header_fill
        cell.alignment = Alignment(vertical='center')
    widths = [len(title) for _, title in EXPORT_COLUMNS]
    for row_index, item in enumerate(items, start=2):
        for col_index, (column, _) in enumerate(EXPORT_COLUMNS, start=1):
            value = _excel_value(column, item.get(column))
            cell = sheet.cell(row=row_index, column=col_index, value=value)
            if isinstance(value, str) and value[:1] in ('=', '+', '-', '@', '\t', '\r'):
                # Texto do banco nunca vira fórmula no Excel.
                cell.data_type = 's'
            if column == 'data' and not isinstance(value, str):
                cell.number_format = 'DD/MM/YYYY'
            widths[col_index - 1] = max(widths[col_index - 1], min(len(_text(item.get(column))), 60))
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width + 2
    sheet.freeze_panes = 'B2'
    sheet.auto_filter.ref = sheet.dimensions
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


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
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )

# ---------------------------------------------------------------- detalhe e evidências de um NBR

def find_record(bqr: str) -> dict[str, Any] | None:
    """Localiza um NBR pelo BQR exato; qualquer outro texto (caminho, outra marca) não é aceito."""
    key = _text(bqr).upper()
    if not NBR_PATTERN.match(key):
        return None
    return next((item for item in load_nbr_records() if item['bqr'] == key), None)


def _record_or_404(bqr: str) -> dict[str, Any]:
    record = find_record(bqr)
    if record is None:
        abort(404)
    return record


def evidence_folder(record: dict) -> str:
    folder, _subdir = _resolve_evidence_target_dir(record['bqr'], record.get('tipo_id') or '')
    return folder


def evidence_files(record: dict) -> list[tuple[str, str]]:
    """(nome, caminho) dos arquivos diretamente na pasta do BQR; subpastas e links para fora são ignorados."""
    folder = evidence_folder(record)
    if not os.path.isdir(folder):
        return []
    root = os.path.realpath(folder)
    files = []
    for name in sorted(os.listdir(folder), key=str.lower):
        path = os.path.join(folder, name)
        if name != os.path.basename(name) or not os.path.isfile(path):
            continue
        if os.path.dirname(os.path.realpath(path)) != root:
            continue
        files.append((name, path))
    return files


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
