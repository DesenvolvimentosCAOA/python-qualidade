"""Regras de negocio de sqe > registros > amostrais (sem HTTP).

Usado pelas rotas em app/routes/sqe/registros/amostrais.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.services.sqe.registros.comum import excluir_por_id

from datetime import datetime
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
from app.job_carros_model import JOB_COLUMNS
from app.job_carros_model import resolve_job_row_identity


def _job_identity_key(value: object) -> str:
    return ''.join(char for char in str(value or '').strip().lower() if char.isalnum())


def _filter_amostrais(items, args):
    search = str(args.get('search') or '').strip().casefold()
    predio = str(args.get('predio') or '').strip().casefold()
    turno = str(args.get('turno') or '').strip().casefold()
    tipo = str(args.get('tipo') or '').strip().casefold()
    date_start = str(args.get('date_start') or '').strip()
    date_end = str(args.get('date_end') or '').strip()

    def trabalho(item):
        raw = str(item.get('tipo') or item.get('trabalho') or '').strip()
        key = raw.casefold()
        if not key or key == 'amostral' or 'inspe' in key:
            return 'Inspeção'
        if 'retrabalho' in key:
            return 'Retrabalho'
        return raw or 'Inspeção'

    filtered = []
    for item in items or []:
        if predio and str(item.get('predio') or '').strip().casefold() != predio:
            continue
        if turno and str(item.get('turno') or '').strip().casefold() != turno:
            continue
        if tipo and trabalho(item).casefold() != tipo:
            continue
        date_key = _date_key(item.get('data_br') or item.get('data'))
        if date_start and (not date_key or date_key < date_start):
            continue
        if date_end and (not date_key or date_key > date_end):
            continue
        if search:
            searchable = (
                item.get('part_number'), item.get('part_name'), item.get('predio'),
                item.get('lote'), item.get('lote_case'), item.get('tipo'),
                item.get('turno'), item.get('colaborador'), item.get('problema'),
            )
            if not any(search in str(value or '').casefold() for value in searchable):
                continue
        exported = dict(item)
        exported['trabalho_label'] = trabalho(item)
        filtered.append(exported)
    return filtered


def _date_key(value):
    raw = str(value or '').strip()
    for pattern in ('%d/%m/%Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(raw[:10], pattern).strftime('%Y-%m-%d')
        except ValueError:
            continue
    return ''


def _excel_text(value):
    text = str(value if value is not None else '')
    return f"'{text}" if text.startswith(('=', '+', '-', '@')) else text


def _excel_number(value):
    try:
        return int(str(value or '0').strip())
    except (TypeError, ValueError):
        return 0


def _build_amostrais_workbook(items):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Registros Amostrais'
    headers = [
        '#', 'Trabalho', 'Data', 'Turno', 'Part Number', 'Peça', 'Prédio',
        'Qtd', 'Qtd NG', 'Lote', 'Case', 'Problema', 'Tipo', 'Colaborador',
    ]
    worksheet.append(headers)

    for index, item in enumerate(items or [], start=1):
        worksheet.append([
            index,
            _excel_text(item.get('trabalho_label') or item.get('tipo') or 'Inspeção'),
            _excel_text(item.get('data_br') or _format_date_br(item.get('data'))),
            _excel_text(item.get('turno')),
            _excel_text(item.get('part_number')),
            _excel_text(item.get('part_name')),
            _excel_text(item.get('predio')),
            _excel_number(item.get('qtd')),
            _excel_number(item.get('qtd_ng')),
            _excel_text(item.get('lote')),
            _excel_text(item.get('lote_case')),
            _excel_text(item.get('problema')),
            _excel_text(item.get('tipo')),
            _excel_text(item.get('colaborador')),
        ])

    header_fill = PatternFill('solid', fgColor='17365D')
    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = Font(color='FFFFFF', bold=True)
        cell.alignment = Alignment(vertical='center')
    worksheet.freeze_panes = 'A2'
    worksheet.auto_filter.ref = worksheet.dimensions
    worksheet.row_dimensions[1].height = 24
    widths = [8, 15, 20, 13, 20, 32, 18, 10, 10, 18, 18, 38, 16, 24]
    for index, width in enumerate(widths, start=1):
        worksheet.column_dimensions[get_column_letter(index)].width = width
    for row in worksheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical='top', wrap_text=cell.column in (6, 12, 14))
    if items:
        table = Table(displayName='TabelaRegistrosAmostrais', ref=worksheet.dimensions)
        table.tableStyleInfo = TableStyleInfo(
            name='TableStyleMedium2', showFirstColumn=False,
            showLastColumn=False, showRowStripes=True, showColumnStripes=False,
        )
        worksheet.add_table(table)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def _format_date_br(value: str) -> str:
    if not value:
        return ''
    v = value.strip()
    try:
        if ' ' in v:
            from datetime import datetime

            dt = datetime.strptime(v, '%Y-%m-%d %H:%M:%S')
            return dt.strftime('%d/%m/%Y %H:%M')
        else:
            from datetime import datetime

            dt = datetime.strptime(v, '%Y-%m-%d')
            return dt.strftime('%d/%m/%Y')
    except Exception:
        return v


def _normalize_brand_key(value: str) -> str:
    v = (value or '').strip().lower()
    if 'changan' in v:
        return 'changan'
    if 'chery' in v:
        return 'chery'
    return ''


def _normalize_model_key(value: str) -> str:
    v = (value or '').strip().lower().replace(' ', '')
    if v in ('s202', 'c928', 'c655'):
        return v
    if v in ('tiggo5', 'tiggo7', 'tiggo8'):
        return v
    if v == 'tiggo05':
        return 'tiggo5'
    if v == 'tiggo07':
        return 'tiggo7'
    if v == 'tiggo08':
        return 'tiggo8'
    return ''

NC_JOB_TABLE = {
    'changan': 'job_nc_changan',
    'chery': 'job_nc_chery',
}


def _matching_nc_job_rows(cur, marca: str, modelo: str, versao: str) -> list[dict]:
    table_name = NC_JOB_TABLE.get(marca)
    if not table_name:
        return []

    cur.execute(f'SELECT {", ".join(JOB_COLUMNS)} FROM "{table_name}"')
    expected_model = _job_identity_key(modelo)
    expected_versions = {
        _job_identity_key(versao),
        _job_identity_key(f'{modelo} {versao}'),
    }

    items = []
    for row in cur.fetchall():
        item = resolve_job_row_identity(dict(row), table_name=table_name)
        if _job_identity_key(item.get('marca')) != _job_identity_key(marca):
            continue
        if _job_identity_key(item.get('carro')) != expected_model:
            continue
        if _job_identity_key(item.get('versao')) not in expected_versions:
            continue
        items.append(item)
    return items


def _fetch_amostrais(*, get_conn, turno_from_datetime_text):
    conn = get_conn('sqe')
    conn.row_factory = None
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            id,
            data,
            part_number,
            part_name,
            predio,
            qtd,
            lote,
            lote_case,
            qtd_ng,
            problema,
            tipo,
            colaborador
        FROM bd_atividades_amostrais
        ORDER BY id DESC
        """
    )
    rows = cur.fetchall()
    cols = [c[0] for c in cur.description]
    items = [dict(zip(cols, r)) for r in rows]
    for idx, item in enumerate(items, start=1):
        item['seq'] = idx
        item['data_br'] = _format_date_br(item.get('data'))
        item['turno'] = turno_from_datetime_text(item.get('data'))
    return items


def amostrais_delete(row_id, *, ensure_amostrais_table, get_conn):
    return excluir_por_id('bd_atividades_amostrais', row_id, ensure=ensure_amostrais_table, get_conn=get_conn)


def amostrais_job_pecas(args, *, JOB_COLUMNS, _job_identity_key, _matching_nc_job_rows, _normalize_brand_key, _normalize_model_key, _part_numbers_nacionais, _resolve_job_prefix, get_conn, list_version_tables):
    marca = _normalize_brand_key(args.get('marca', ''))
    modelo = _normalize_model_key(args.get('modelo', ''))
    versao = (args.get('versao') or '').strip()
    prefix = _resolve_job_prefix(marca, modelo)
    if not prefix or not versao:
        return {'ok': False, 'error': 'Parâmetros inválidos'}, 400

    table_name = f'{prefix}{versao}'
    allowed = set(list_version_tables())
    if table_name not in allowed:
        return {'ok': False, 'error': 'Tabela da versão não encontrada'}, 404

    conn = get_conn('banco_dados')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT
                seq, data_it, predio, aps, titulo_op, part_number,
                part_name_eng, part_name, versao, estacao, lado,
                grupo_envio, range, qtd_carro, imagem_url, grau_peca
            FROM "{table_name}"
            '''
        )
        rows = [dict(row) for row in cur.fetchall()]
        nc_rows = _matching_nc_job_rows(cur, marca, modelo, versao)
    finally:
        conn.close()

    items = rows
    known_part_numbers = {
        _job_identity_key(item.get('part_number'))
        for item in items
        if _job_identity_key(item.get('part_number'))
    }
    for item in nc_rows:
        part_number_key = _job_identity_key(item.get('part_number'))
        if part_number_key and part_number_key in known_part_numbers:
            continue
        items.append({column: item.get(column) for column in JOB_COLUMNS})
        if part_number_key:
            known_part_numbers.add(part_number_key)

    nacionais = _part_numbers_nacionais([item.get('part_number') for item in items])
    for item in items:
        item['is_nacional'] = str(item.get('part_number') or '').strip().upper() in nacionais

    return {'ok': True, 'items': items, 'table': table_name}, 200


def amostrais_create(corpo_json, *, _current_colaborador, _current_timestamp_br, ensure_amostrais_table, get_conn):
    try:
        ensure_amostrais_table()
        payload = corpo_json or {}
        data = _current_timestamp_br()
        colaborador = _current_colaborador()
        part_number = (payload.get('part_number') or '').strip()
        part_name = (payload.get('part_name') or '').strip()
        predio = (payload.get('predio') or '').strip()
        qtd = str(payload.get('qtd') if payload.get('qtd') is not None else '').strip()
        lote = (payload.get('lote') or '').strip()
        lote_case = (payload.get('lote_case') or '').strip()
        qtd_ng = str(payload.get('qtd_ng') if payload.get('qtd_ng') is not None else '').strip()
        problema = (payload.get('problema') or '').strip()
        tipo = (payload.get('tipo') or 'Amostral').strip()

        required = [
            ('part_number', part_number),
            ('part_name', part_name),
            ('predio', predio),
        ]
        for field, value in required:
            if not value:
                return {'ok': False, 'error': f'Campo obrigatório: {field}'}, 400

        try:
            qtd_value = int(qtd or 0)
            qtd_ng_value = int(qtd_ng or 0)
        except (TypeError, ValueError):
            return {
                'ok': False,
                'error': 'Quantidade e QTD NG devem ser numeros inteiros.',
            }, 400
        if qtd_value < 0 or qtd_ng_value < 0:
            return {
                'ok': False,
                'error': 'Quantidade e QTD NG nao podem ser negativas.',
            }, 400
        if qtd_value == 0 and qtd_ng_value == 0:
            return {
                'ok': False,
                'error': 'Informe uma quantidade ou uma QTD NG maior que zero.',
            }, 400
        qtd = str(qtd_value)
        qtd_ng = str(qtd_ng_value)
        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO bd_atividades_amostrais
                    (data, part_number, part_name, predio, qtd, lote, lote_case, qtd_ng, problema, tipo, colaborador)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data,
                    part_number,
                    part_name,
                    predio,
                    qtd,
                    lote,
                    lote_case,
                    qtd_ng,
                    problema,
                    tipo,
                    colaborador,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return {'ok': True, 'id': cur.lastrowid}, 200
    except Exception as e:
        return {'ok': False, 'error': str(e)}, 500
