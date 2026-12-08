"""Regras de negocio de sqe > galpao > etiquetas (sem HTTP).

Usado pelas rotas em app/routes/sqe/galpao/etiquetas.py; pode ser testado sem Flask."""
from __future__ import annotations

import re
import unicodedata
from io import BytesIO
from openpyxl import Workbook
from openpyxl.utils import get_column_letter, range_boundaries

from app.db_sqlite import get_conn
from app.common.text import normalize_text as _normalize_text
from pathlib import Path
from openpyxl import load_workbook
import shutil
import subprocess
import tempfile


SOURCE_SQE = 'SQE'

SOURCE_LOGISTICA = 'LOGISTICA'

SOURCE_OPTIONS = (SOURCE_SQE, SOURCE_LOGISTICA)

ALLOWED_ETIQUETA_TIPOS = {
    'REPOSICAO',
    'SUBPART',
    'SUBPARTE',
    'SUBPARTES',
    'LOGC',
}


def _source_bind(source_system: str) -> str:
    normalized = _normalize_text(source_system).upper()
    if normalized == SOURCE_SQE:
        return 'sqe'
    if normalized == SOURCE_LOGISTICA:
        return 'logistica'
    raise ValueError('Origem invalida para etiquetas.')


def _selection_key(item: dict) -> str:
    source_system = _normalize_text(item.get('source_system')).upper()
    source_table = _normalize_text(item.get('source_table')).lower()
    if not source_table:
        source_table = 'id_logistica' if source_system == SOURCE_LOGISTICA else 'id_ckd'
    return f"{source_system}:{source_table}:{item['source_row_id']}"


def _safe_filename_token(value: object) -> str:
    token = _normalize_text(value)
    token = re.sub(r'[^A-Za-z0-9._-]+', '_', token)
    token = token.strip('._')
    return token or 'sem_bqr'


def _format_data(value: object) -> str:
    text = _normalize_text(value)
    if not text:
        return ''
    if re.match(r'^\d{4}-\d{2}-\d{2}$', text):
        year, month, day = text.split('-', 2)
        return f'{day}/{month}/{year}'
    return text


def _normalize_tipo_token(value: object) -> str:
    text = _normalize_text(value).upper()
    if not text:
        return ''
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(char for char in text if not unicodedata.combining(char))
    return re.sub(r'[^A-Z0-9]+', '', text)


def _is_etiqueta_tipo_allowed(value: object) -> bool:
    return _normalize_tipo_token(value) in ALLOWED_ETIQUETA_TIPOS


def _query_source_items(bind: str) -> list[dict]:
    source_system = SOURCE_SQE if bind == 'sqe' else SOURCE_LOGISTICA
    conn = get_conn(bind)
    try:
        cur = conn.cursor()
        if bind == 'sqe':
            cur.execute(
                '''
                                SELECT
                                        source_table,
                                        source_row_id,
                                        source_id,
                                        bqr,
                                        tipo_id,
                                        part_number,
                                        part_name,
                                        modelo,
                                        predio,
                                        qtde,
                                        data,
                                        colaborador,
                                        grupo_falha,
                                        modo_falha,
                                        marca
                                    FROM (
                                                SELECT
                                                        'id_ckd' AS source_table,
                                                        id AS source_row_id,
                                                        COALESCE(id_ano, id) AS source_id,
                                                        bqr,
                                                        tipo_id,
                                                        part_number,
                                                        part_name,
                                                        modelo,
                                                        predio,
                                                        qtde,
                                                        data,
                                                        colaborador,
                                                        grupo_falha,
                                                        modo_falha,
                                                        marca
                                                    FROM id_ckd
                                                 WHERE UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                                                     AND COALESCE(TRIM(bqr), '') <> ''

                                                UNION ALL

                                                SELECT
                                                        'id_subpartes' AS source_table,
                                                        id AS source_row_id,
                                                        COALESCE(id_ano, id) AS source_id,
                                                        COALESCE("BQR", '') AS bqr,
                                                        'SUB-PARTES' AS tipo_id,
                                                        COALESCE("part_number", '') AS part_number,
                                                        COALESCE("part_name", '') AS part_name,
                                                        COALESCE("Modelo", '') AS modelo,
                                                        '' AS predio,
                                                        COALESCE("Qtd_Subparte", 0) AS qtde,
                                                        COALESCE("Data", '') AS data,
                                                        COALESCE("Colaborador", '') AS colaborador,
                                                        '' AS grupo_falha,
                                                        '' AS modo_falha,
                                                        COALESCE("Marca", '') AS marca
                                                    FROM id_subpartes
                                                 WHERE UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                                                     AND COALESCE(TRIM("BQR"), '') <> ''
                                    ) src
                                 ORDER BY source_id DESC, source_row_id DESC
                '''
            )
        else:
            cur.execute(
                '''
                SELECT
                                        'id_logistica' AS source_table,
                    id AS source_row_id,
                    COALESCE(id_ano, id) AS source_id,
                    bqr,
                    tipo_id,
                    part_number,
                    part_name,
                    modelo,
                    predio,
                    qtde,
                    data,
                    colaborador,
                    '' AS grupo_falha,
                    modo_falha,
                    marca
                  FROM id_logistica
                 WHERE UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                   AND COALESCE(TRIM(bqr), '') <> ''
                 ORDER BY COALESCE(id_ano, id) DESC, id DESC
                '''
            )

        items = []
        for row in cur.fetchall():
            item = {
                'source_system': source_system,
                'source_table': _normalize_text(row['source_table']).lower(),
                'source_row_id': int(row['source_row_id'] or 0),
                'source_id': int(row['source_id'] or 0),
                'bqr': _normalize_text(row['bqr']),
                'tipo_id': _normalize_text(row['tipo_id']),
                'part_number': _normalize_text(row['part_number']),
                'part_name': _normalize_text(row['part_name']),
                'modelo': _normalize_text(row['modelo']),
                'predio': _normalize_text(row['predio']),
                'qtde': row['qtde'],
                'data': _format_data(row['data']),
                'colaborador': _normalize_text(row['colaborador']),
                'grupo_falha': _normalize_text(row['grupo_falha']),
                'modo_falha': _normalize_text(row['modo_falha']),
                'marca': _normalize_text(row['marca']),
            }
            if not _is_etiqueta_tipo_allowed(item.get('tipo_id')):
                continue
            item['selection_key'] = _selection_key(item)
            items.append(item)
        return items
    finally:
        conn.close()


def _list_filtered_items(args) -> list[dict]:
    query = _normalize_text(args.get('q')).upper()
    source_filter = _normalize_text(args.get('source')).upper()

    all_items: list[dict] = []
    for bind in ('sqe', 'logistica'):
        all_items.extend(_query_source_items(bind))

    filtered_items: list[dict] = []
    for item in all_items:
        if source_filter in SOURCE_OPTIONS and item['source_system'] != source_filter:
            continue
        if query:
            haystack = ' '.join(
                [
                    str(item.get('source_id') or ''),
                    item.get('source_system') or '',
                    item.get('bqr') or '',
                    item.get('tipo_id') or '',
                    item.get('part_number') or '',
                    item.get('part_name') or '',
                    item.get('modelo') or '',
                    item.get('predio') or '',
                    item.get('colaborador') or '',
                    item.get('grupo_falha') or '',
                    item.get('modo_falha') or '',
                    item.get('marca') or '',
                ]
            ).upper()
            if query not in haystack:
                continue
        filtered_items.append(item)

    filtered_items.sort(
        key=lambda item: (item['source_system'], int(item.get('source_id') or 0), int(item.get('source_row_id') or 0)),
        reverse=True,
    )

    return filtered_items


def _query_available_ids(args) -> dict:
    page = max(int(args.get('page') or 1), 1)
    per_page = max(min(int(args.get('per_page') or 20), 200), 1)

    filtered_items = _list_filtered_items(args)

    total = len(filtered_items)
    start = (page - 1) * per_page
    end = start + per_page
    return {
        'items': filtered_items[start:end],
        'page': page,
        'per_page': per_page,
        'total': total,
        'pages': max((total + per_page - 1) // per_page, 1),
    }


def _build_etiquetas_export_xlsx(items: list[dict]) -> BytesIO:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Etiquetas'

    headers = [
        'Origem',
        'ID',
        'BQR',
        'Tipo',
        'Part Number',
        'Part Name',
        'Modelo',
        'Predio',
        'Qtde',
        'Data',
        'Marca',
        'Colaborador',
        'Grupo Falha',
        'Modo Falha',
    ]
    worksheet.append(headers)

    for item in items:
        worksheet.append(
            [
                item.get('source_system') or '',
                item.get('source_id') or '',
                item.get('bqr') or '',
                item.get('tipo_id') or '',
                item.get('part_number') or '',
                item.get('part_name') or '',
                item.get('modelo') or '',
                item.get('predio') or '',
                item.get('qtde') if item.get('qtde') is not None else '',
                item.get('data') or '',
                item.get('marca') or '',
                item.get('colaborador') or '',
                item.get('grupo_falha') or '',
                item.get('modo_falha') or '',
            ]
        )

    for col_index, header in enumerate(headers, start=1):
        max_len = len(header)
        for row_index in range(2, len(items) + 2):
            value = worksheet.cell(row=row_index, column=col_index).value
            length = len(str(value)) if value is not None else 0
            if length > max_len:
                max_len = length
        worksheet.column_dimensions[get_column_letter(col_index)].width = min(max(max_len + 2, 10), 48)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    workbook.close()
    return output


def _parse_selection_key(value: object) -> tuple[str, str, int]:
    raw = _normalize_text(value)
    if ':' not in raw:
        raise ValueError('Selecao invalida para etiqueta.')

    source_system = ''
    source_table = ''
    raw_row_id = ''
    parts = raw.split(':')
    if len(parts) == 2:
        source_system, raw_row_id = parts
    elif len(parts) == 3:
        source_system, source_table, raw_row_id = parts
    else:
        raise ValueError('Selecao invalida para etiqueta.')

    source_system = _normalize_text(source_system).upper()
    source_table = _normalize_text(source_table).lower()
    bind = _source_bind(source_system)

    if bind == 'sqe':
        if source_table not in {'', 'id_ckd', 'id_subpartes'}:
            raise ValueError('Selecao invalida para etiqueta.')
        source_table = source_table or 'id_ckd'
    else:
        if source_table not in {'', 'id_logistica'}:
            raise ValueError('Selecao invalida para etiqueta.')
        source_table = 'id_logistica'

    try:
        row_id = int(raw_row_id)
    except (TypeError, ValueError) as exc:
        raise ValueError('Selecao invalida para etiqueta.') from exc
    if row_id < 1:
        raise ValueError('Selecao invalida para etiqueta.')
    return (SOURCE_SQE if bind == 'sqe' else SOURCE_LOGISTICA, source_table, row_id)


def _fetch_source_item(source_system: str, source_table: str, source_row_id: int) -> dict:
    bind = _source_bind(source_system)
    conn = get_conn(bind)
    try:
        cur = conn.cursor()
        if bind == 'sqe' and source_table == 'id_subpartes':
            cur.execute(
                '''
                SELECT
                    id AS source_row_id,
                    COALESCE(id_ano, id) AS source_id,
                    COALESCE("BQR", '') AS bqr,
                    'SUB-PARTES' AS tipo_id,
                    COALESCE("part_number", '') AS part_number,
                    COALESCE("part_name", '') AS part_name,
                    COALESCE("Modelo", '') AS modelo,
                    '' AS predio,
                    COALESCE("Qtd_Subparte", 0) AS qtde,
                    COALESCE("Data", '') AS data,
                    COALESCE("Colaborador", '') AS colaborador,
                    '' AS grupo_falha,
                    '' AS modo_falha,
                    COALESCE("Marca", '') AS marca
                  FROM id_subpartes
                 WHERE id = ?
                   AND UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                 LIMIT 1
                ''',
                (source_row_id,),
            )
        elif bind == 'sqe':
            cur.execute(
                '''
                SELECT
                    id AS source_row_id,
                    COALESCE(id_ano, id) AS source_id,
                    bqr,
                    tipo_id,
                    part_number,
                    part_name,
                    modelo,
                    predio,
                    qtde,
                    data,
                    colaborador,
                    grupo_falha,
                    modo_falha,
                    marca
                  FROM id_ckd
                 WHERE id = ?
                   AND UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                 LIMIT 1
                ''',
                (source_row_id,),
            )
        else:
            cur.execute(
                '''
                SELECT
                    id AS source_row_id,
                    COALESCE(id_ano, id) AS source_id,
                    bqr,
                    tipo_id,
                    part_number,
                    part_name,
                    modelo,
                    predio,
                    qtde,
                    data,
                    colaborador,
                    '' AS grupo_falha,
                    modo_falha,
                    marca
                  FROM id_logistica
                 WHERE id = ?
                   AND UPPER(COALESCE(TRIM(status_registro), 'ATIVO')) = 'ATIVO'
                 LIMIT 1
                ''',
                (source_row_id,),
            )

        row = cur.fetchone()
        if not row:
            raise ValueError('ID nao esta disponivel para etiqueta.')

        item = {
            'source_system': SOURCE_SQE if bind == 'sqe' else SOURCE_LOGISTICA,
            'source_table': 'id_subpartes' if (bind == 'sqe' and source_table == 'id_subpartes') else ('id_ckd' if bind == 'sqe' else 'id_logistica'),
            'source_row_id': int(row['source_row_id'] or 0),
            'source_id': int(row['source_id'] or 0),
            'bqr': _normalize_text(row['bqr']),
            'tipo_id': _normalize_text(row['tipo_id']),
            'part_number': _normalize_text(row['part_number']),
            'part_name': _normalize_text(row['part_name']),
            'modelo': _normalize_text(row['modelo']),
            'predio': _normalize_text(row['predio']),
            'qtde': row['qtde'],
            'data': _format_data(row['data']),
            'colaborador': _normalize_text(row['colaborador']),
            'grupo_falha': _normalize_text(row['grupo_falha']),
            'modo_falha': _normalize_text(row['modo_falha']),
            'marca': _normalize_text(row['marca']),
        }
        if not _is_etiqueta_tipo_allowed(item.get('tipo_id')):
            raise ValueError('ID nao esta disponivel para etiqueta.')
        item['selection_key'] = _selection_key(item)
        return item
    finally:
        conn.close()


def _fill_etiqueta_worksheet(worksheet, item: dict) -> None:
    mapping = {
        'J1': item.get('bqr') or '',
        'J2': item.get('tipo_id') or '',
        'J3': item.get('part_number') or '',
        'J4': item.get('part_name') or '',
        'J5': item.get('modelo') or '',
        'J6': item.get('qtde') if item.get('qtde') is not None else '',
        'J7': item.get('data') or '',
        'J8': item.get('colaborador') or '',
        'J9': item.get('grupo_falha') or '',
        'J10': item.get('modo_falha') or '',
        'J11': item.get('marca') or '',
    }
    for cell, value in mapping.items():
        worksheet[cell] = value


def _normalize_range_ref(range_ref: str) -> str:
    ref = str(range_ref or '').strip()
    if not ref:
        return ''
    if '!' in ref:
        ref = ref.split('!', 1)[1]
    ref = ref.replace('$', '')
    return ref


def _resolve_preview_boundaries(worksheet) -> tuple[int, int, int, int]:
    range_ref = ''
    print_area = worksheet.print_area
    if print_area:
        if isinstance(print_area, (list, tuple)):
            range_ref = str(print_area[0] or '')
        else:
            # Pode vir como string: "'Sheet'!$A$1:$K$40"
            range_ref = str(print_area)
            if ',' in range_ref:
                range_ref = range_ref.split(',', 1)[0]

    range_ref = _normalize_range_ref(range_ref)
    if not range_ref:
        range_ref = _normalize_range_ref(worksheet.calculate_dimension())

    try:
        min_col, min_row, max_col, max_row = range_boundaries(range_ref)
    except Exception:
        min_col, min_row, max_col, max_row = (1, 1, 6, 10)

    # Limita para manter a visualizacao leve, sem perder o contexto da pagina.
    max_preview_cols = 18
    max_preview_rows = 60
    if (max_col - min_col + 1) > max_preview_cols:
        max_col = min_col + max_preview_cols - 1
    if (max_row - min_row + 1) > max_preview_rows:
        max_row = min_row + max_preview_rows - 1

    return (min_col, min_row, max_col, max_row)


def _extract_preview_range(worksheet, min_col: int, min_row: int, max_col: int, max_row: int) -> list[list[str]]:
    grid: list[list[str]] = []
    for row_index in range(min_row, max_row + 1):
        row_values: list[str] = []
        for col_index in range(min_col, max_col + 1):
            col_letter = get_column_letter(col_index)
            cell_ref = f'{col_letter}{row_index}'
            value = worksheet[cell_ref].value
            row_values.append('' if value is None else str(value))
        grid.append(row_values)
    return grid


def _build_etiqueta_xlsm(item: dict, *, ETIQUETA_TEMPLATE_PATH) -> BytesIO:
    if not ETIQUETA_TEMPLATE_PATH.exists():
        raise ValueError(f'Arquivo de etiqueta nao encontrado: {ETIQUETA_TEMPLATE_PATH}')

    workbook = None
    try:
        workbook = load_workbook(filename=str(ETIQUETA_TEMPLATE_PATH), keep_vba=True)
        worksheet = workbook.active
        _fill_etiqueta_worksheet(worksheet, item)

        output = BytesIO()
        workbook.save(output)
        output.seek(0)
        return output
    finally:
        if workbook is not None:
            try:
                workbook.close()
            except Exception:
                pass


def _convert_xlsm_bytes_to_pdf_bytes(xlsm_bytes: bytes) -> bytes:
    with tempfile.TemporaryDirectory(prefix='etiquetas_pdf_') as tmp_dir:
        xlsm_path = Path(tmp_dir) / 'EtiquetaG6_temp.xlsm'
        xlsm_path.write_bytes(xlsm_bytes)

        soffice_bin = shutil.which('soffice') or shutil.which('libreoffice')
        if not soffice_bin:
            raise RuntimeError(
                'Nao foi encontrado LibreOffice (soffice). Instale o LibreOffice para gerar o preview fiel do XLSM sem Excel.'
            )

        cmd = [
            soffice_bin,
            '--headless',
            '--nologo',
            '--norestore',
            '--nolockcheck',
            '--convert-to',
            'pdf:calc_pdf_Export',
            '--outdir',
            str(tmp_dir),
            str(xlsm_path),
        ]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=90,
        )

        pdf_path = Path(tmp_dir) / f'{xlsm_path.stem}.pdf'
        if not pdf_path.exists():
            pdf_candidates = list(Path(tmp_dir).glob('*.pdf'))
            if pdf_candidates:
                pdf_path = pdf_candidates[0]

        if result.returncode != 0 or not pdf_path.exists():
            stderr = (result.stderr or '').strip()
            stdout = (result.stdout or '').strip()
            details = stderr or stdout or f'codigo {result.returncode}'
            raise RuntimeError(f'Falha ao converter XLSM para PDF via LibreOffice: {details}')

        return pdf_path.read_bytes()
