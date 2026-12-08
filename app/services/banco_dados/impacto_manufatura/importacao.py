"""Regras de negocio de banco_dados > impacto_manufatura > importacao (sem HTTP).

Usado pelas rotas em app/routes/banco_dados/impacto_manufatura/importacao.py; pode ser testado sem Flask."""
from __future__ import annotations
from openpyxl import load_workbook
from app.turnos import turno_from_datetime_text


def _find_source_header(workbook, source: dict, *, _normalize_header):
    expected = {_normalize_header(column) for column in source['columns']}
    worksheets = list(workbook.worksheets)
    if workbook.active in worksheets:
        worksheets.remove(workbook.active)
        worksheets.insert(0, workbook.active)
    matches = []
    closest = None
    for worksheet in worksheets:
        # Some exporters declare only A1 despite writing a complete table.
        # Read actual cells so incorrect dimensions cannot truncate the import.
        worksheet.reset_dimensions()
        for row_number, values in enumerate(
            worksheet.iter_rows(min_row=1, max_row=50, values_only=True), start=1
        ):
            headers = [_normalize_header(value) for value in values]
            header_map = {value: index for index, value in enumerate(headers) if value}
            score = len(expected.intersection(header_map))
            if closest is None or score > closest[0]:
                closest = (score, worksheet.title, row_number, header_map)
            if expected.issubset(header_map):
                if any(headers.count(name) > 1 for name in expected):
                    raise ValueError(f'Cabeçalhos duplicados na aba "{worksheet.title}", linha {row_number}.')
                match = (worksheet, row_number, header_map)
                if worksheet == workbook.active:
                    return match
                matches.append(match)
                break
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ValueError('Mais de uma aba possui as colunas esperadas. Selecione a aba desejada no Excel, salve e envie novamente.')
    if closest is None or closest[0] == 0:
        raise ValueError('Cabeçalho não encontrado nas primeiras 50 linhas das abas. Colunas esperadas: ' + ', '.join(source['columns']))
    _, title, row_number, header_map = closest
    missing = [column for column in source['columns'] if _normalize_header(column) not in header_map]
    raise ValueError(f'Aba "{title}", linha {row_number}. Colunas ausentes: ' + ', '.join(missing))


def _load_workbook_rows(file_storage, source: dict, *, _cell_value, _find_source_header, _normalize_header, _normalize_impacto_date_value) -> list[dict[str, str]]:
    filename = str(getattr(file_storage, 'filename', '') or '').lower()
    if not filename.endswith(('.xlsx', '.xlsm')):
        raise ValueError('Envie um arquivo Excel .xlsx ou .xlsm.')
    workbook = load_workbook(file_storage, data_only=True, read_only=True)
    try:
        worksheet, header_row, header_map = _find_source_header(workbook, source)
        rows = worksheet.iter_rows(min_row=header_row + 1, values_only=True)
        parsed_rows = []
        for row_number, values in enumerate(rows, start=header_row + 1):
            if not any(value not in (None, '') for value in values):
                continue
            payload = {}
            for column in source['columns']:
                index = header_map[_normalize_header(column)]
                value = _cell_value(values[index] if index < len(values) else None)
                payload[column] = (
                    _normalize_impacto_date_value(value)
                    if _normalize_header(column) in {'data', 'userdata', 'datareparo', 'ultimoregistro'}
                    else value
                )
            if 'ID' in source['columns'] and not payload.get('ID'):
                raise ValueError(f'A linha {row_number} não possui ID.')
            parsed_rows.append(payload)
        if not parsed_rows:
            raise ValueError('A planilha não possui linhas de dados.')
        return parsed_rows
    finally:
        workbook.close()


def _resolve_table(table_key: str, *, MASTER_COLUMNS, MASTER_EDITABLE_COLUMNS, MASTER_TABLE, _source_def) -> tuple[str, list[str], list[str]]:
    key = str(table_key or '').strip().lower()
    if key == 'master':
        return MASTER_TABLE, MASTER_COLUMNS, MASTER_EDITABLE_COLUMNS
    source = _source_def(key)
    return source['table'], source['columns'], []


def _paradas_payload(payload: dict | None, *, PARADAS_COLUMNS, _cell_value, _normalize_impacto_date_value) -> dict[str, str]:
    source = payload or {}
    values = {column: _cell_value(source.get(column)) for column in PARADAS_COLUMNS}
    if values.get('Data'):
        values['Data'] = _normalize_impacto_date_value(values['Data'])
    if not values.get('Turno'):
        datetime_text = ' '.join(
            token for token in (values.get('Data', ''), values.get('Horário', '')) if token
        )
        values['Turno'] = turno_from_datetime_text(datetime_text)
    return values
