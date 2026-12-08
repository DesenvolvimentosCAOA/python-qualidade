"""Regras de negocio de sqe > administrativo > instrucoes_trabalho (sem HTTP).

Usado pelas rotas em app/routes/sqe/administrativo/instrucoes_trabalho.py; pode ser testado sem Flask."""
from __future__ import annotations
from openpyxl import load_workbook
from pathlib import Path
import os
import shutil
import subprocess
import uuid


def _activity_type_from_display_id(display_id: object) -> tuple[str, str]:
    value = str(display_id or '').strip().upper()
    if value.endswith('/INSP'):
        return 'inspecao', 'Inspeção'
    return 'retrabalho', 'Reparo'


def _activity_row_to_dict(row) -> dict:
    tipo, tipo_label = _activity_type_from_display_id(row['display_id'])
    return {
        'id': int(row['ID'] or 0),
        'display_id': str(row['display_id'] or '').strip() or str(row['ID'] or '').strip(),
        'tipo': tipo,
        'tipo_label': tipo_label,
        'marca': str(row['Marca'] or '').strip().upper(),
        'modelo': str(row['modelo'] or '').strip(),
        'part_number': str(row['part_number'] or '').strip(),
        'part_name': str(row['part_name'] or '').strip(),
        'problema': str(row['problema'] or '').strip(),
        'code': str(row['code'] or '').strip(),
        'predio': str(row['predio'] or '').strip(),
        'it_asset_id': int(row['it_asset_id'] or 0) or None,
        'video_rep_asset_id': int(row['video_rep_asset_id'] or 0) or None,
    }


def _parse_activity_ids(raw_values: list[object] | object) -> list[int]:
    values = raw_values if isinstance(raw_values, list) else [raw_values]
    normalized: set[int] = set()
    for value in values:
        for token in str(value or '').replace(';', ',').split(','):
            token = token.strip()
            if token.isdigit() and int(token) > 0:
                normalized.add(int(token))
    return sorted(normalized)


def _format_preview_cell(value) -> str:
    if value is None:
        return ''
    if hasattr(value, 'strftime'):
        try:
            return value.strftime('%d/%m/%Y %H:%M') if getattr(value, 'hour', 0) or getattr(value, 'minute', 0) else value.strftime('%d/%m/%Y')
        except Exception:
            pass
    return str(value)


def _list_linkable_activities(query: object = '', tipo: object = '', *, _ensure_activity_table, get_conn) -> list[dict]:
    _ensure_activity_table()
    text_query = str(query or '').strip()
    tipo_filter = str(tipo or '').strip().lower()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT ID, display_id, Marca, modelo, part_number, part_name, problema, code, predio, it_asset_id, video_rep_asset_id
            FROM bd_cadastro_retr_insp
            ORDER BY ID DESC
            '''
        )
        items = [_activity_row_to_dict(row) for row in cur.fetchall() or []]
    finally:
        conn.close()

    if tipo_filter in {'retrabalho', 'reparo', 'rep'}:
        items = [item for item in items if item['tipo'] == 'retrabalho']
    elif tipo_filter in {'inspecao', 'insp', 'inspeção'}:
        items = [item for item in items if item['tipo'] == 'inspecao']

    if text_query:
        needle = text_query.upper()
        searchable_fields = ('display_id', 'marca', 'modelo', 'part_number', 'part_name', 'problema', 'code', 'predio')
        items = [
            item
            for item in items
            if any(needle in str(item.get(field) or '').upper() for field in searchable_fields)
        ]
    return items


def _linked_activities_for_assets(asset_ids: list[int], *, _ensure_activity_table, get_conn) -> dict[int, list[dict]]:
    normalized_ids = sorted({int(asset_id) for asset_id in asset_ids if int(asset_id or 0) > 0})
    if not normalized_ids:
        return {}
    _ensure_activity_table()
    placeholders = ','.join('?' for _ in normalized_ids)
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT ID, display_id, Marca, modelo, part_number, part_name, problema, code, predio, it_asset_id, video_rep_asset_id
            FROM bd_cadastro_retr_insp
            WHERE it_asset_id IN ({placeholders}) OR video_rep_asset_id IN ({placeholders})
            ORDER BY ID DESC
            ''',
            normalized_ids + normalized_ids,
        )
        rows = cur.fetchall() or []
    finally:
        conn.close()

    linked: dict[int, list[dict]] = {asset_id: [] for asset_id in normalized_ids}
    for row in rows:
        activity = _activity_row_to_dict(row)
        for column in ('it_asset_id', 'video_rep_asset_id'):
            target_id = activity.get(column)
            if target_id in linked:
                linked[target_id].append(activity)
    return linked


def _link_asset_to_activities(asset_id: int, kind: str, activity_ids: list[int], replace_existing: bool = False, *, _ensure_activity_table, get_conn) -> None:
    if not asset_id:
        return
    column = 'it_asset_id' if kind == 'it' else 'video_rep_asset_id' if kind == 'video_rep' else ''
    if not column:
        raise ValueError('Tipo de arquivo operacional inválido.')
    _ensure_activity_table()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        if replace_existing:
            cur.execute(f'UPDATE bd_cadastro_retr_insp SET {column} = NULL WHERE {column} = ?', (asset_id,))
        if activity_ids:
            placeholders = ','.join('?' for _ in activity_ids)
            cur.execute(
                f'UPDATE bd_cadastro_retr_insp SET {column} = ? WHERE ID IN ({placeholders})',
                [asset_id] + activity_ids,
            )
        conn.commit()
    finally:
        conn.close()


def _ensure_asset_pdf_preview(asset_id: int, abs_path: str, *, PREVIEW_CACHE_DIR) -> str:
    converter = _office_converter_path()
    if not converter:
        raise RuntimeError('Conversor de Office não encontrado no servidor.')

    os.makedirs(PREVIEW_CACHE_DIR, exist_ok=True)
    stat = os.stat(abs_path)
    cache_name = f'asset_{int(asset_id)}_{int(stat.st_mtime_ns)}_{int(stat.st_size)}.pdf'
    cache_path = os.path.join(PREVIEW_CACHE_DIR, cache_name)
    if os.path.isfile(cache_path):
        return cache_path

    work_dir = os.path.join(PREVIEW_CACHE_DIR, f'work_{uuid.uuid4().hex}')
    try:
        profile_dir = os.path.join(work_dir, 'lo-profile')
        out_dir = os.path.join(work_dir, 'out')
        os.makedirs(profile_dir, exist_ok=True)
        os.makedirs(out_dir, exist_ok=True)
        cmd = [
            converter,
            '--headless',
            '--nologo',
            '--nofirststartwizard',
            '--nolockcheck',
            f'-env:UserInstallation={Path(profile_dir).as_uri()}',
            '--convert-to',
            'pdf',
            '--outdir',
            out_dir,
            abs_path,
        ]
        try:
            completed = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('Tempo excedido ao gerar a visualização da IT.') from exc

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or '').strip()
            raise RuntimeError(detail or 'Falha ao converter a IT para visualização.')

        pdf_candidates = [
            os.path.join(out_dir, name)
            for name in os.listdir(out_dir)
            if name.lower().endswith('.pdf')
        ]
        if not pdf_candidates:
            raise RuntimeError('O conversor não gerou o PDF de visualização.')

        os.replace(pdf_candidates[0], cache_path)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    return cache_path


def _office_converter_path() -> str:
    candidates = [
        os.getenv('LIBREOFFICE_PATH') or '',
        shutil.which('soffice') or '',
        shutil.which('libreoffice') or '',
        r'C:\Program Files\LibreOffice\program\soffice.exe',
        r'C:\Program Files (x86)\LibreOffice\program\soffice.exe',
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return ''


EXTENSOES_PLANILHA = {'.xlsx', '.xlsm'}


def _linhas_da_planilha(caminho: str) -> list[dict]:
    """Até 5 abas, 120 linhas e 30 colunas, sem linhas vazias."""
    workbook = load_workbook(caminho, read_only=True, data_only=True)
    abas = []
    for ws in workbook.worksheets[:5]:
        linhas = [[_format_preview_cell(v) for v in row] for row in ws.iter_rows(max_row=120, max_col=30, values_only=True)]
        abas.append({'name': ws.title, 'rows': [linha for linha in linhas if any(v != '' for v in linha)]})
    workbook.close()
    return abas


def preview_asset(item: dict, caminho: str, *, download_url: str, pdf_url: str, tem_conversor):
    """Devolve (corpo, status) da pré-visualização de um anexo."""
    kind = str(item.get('kind') or '').strip().lower()
    original_name = str(item.get('original_name') or item.get('stored_name') or '').strip()
    ext = os.path.splitext(original_name)[1].lower()
    titulo = item.get('title') or original_name

    def recusa(mensagem):
        return {'ok': False, 'error': mensagem, 'download_url': download_url}, 400

    if kind != 'it':
        return {'ok': True, 'type': kind, 'title': titulo, 'download_url': download_url}, 200
    if ext not in EXTENSOES_PLANILHA | {'.xls', '.pptx', '.ppt'}:
        return recusa('Pré-visualização disponível apenas para arquivos .xlsx ou .xlsm.')

    comum = {'ok': True, 'type': 'it', 'title': titulo, 'original_name': original_name, 'download_url': download_url}
    if tem_conversor():
        return {**comum, 'preview_type': 'pdf', 'preview_url': pdf_url}, 200
    if ext not in EXTENSOES_PLANILHA:
        return recusa('Pré-visualização em tabela disponível apenas para arquivos .xlsx ou .xlsm.')
    try:
        abas = _linhas_da_planilha(caminho)
    except Exception as exc:
        return recusa(f'Falha ao gerar pré-visualização: {exc}')
    return {**comum, 'preview_type': 'table', 'sheets': abas}, 200

