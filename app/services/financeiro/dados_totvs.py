"""Regras de negocio de financeiro > dados_totvs (sem HTTP).

Usado pelas rotas em app/routes/financeiro/dados_totvs.py; pode ser testado sem Flask."""
from __future__ import annotations

import re
import unicodedata
from io import BytesIO
from typing import Any

from app.common.text import clean_cell as _clean_text
from app.schema import schema_financeiro as _schema_financeiro
from app.db_sqlite import get_schema_lock
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from app.common.excel import XLSX_MIMETYPE, texto_seguro


TABLES: dict[str, dict[str, Any]] = {
    'sb1': {
        'table': 'bd_pecas_sb1',
        'label': 'SB1 · Cadastro de Produtos',
        'columns': (
            'Produto',
            'Desc_Produto',
            'Tipo',
            'Unidade',
            'Desc_Tipo',
            'Armazem',
            'Grupo',
            'Aliq_ICMS',
            'Descricao_Grupo',
            'Aliq_ISS',
            'NCM',
            'Aliq_IPI',
        ),
        'numeric': {'Aliq_ICMS', 'Aliq_ISS', 'Aliq_IPI'},
        'key': ('Produto', 'Armazem'),
    },
    'sb9': {
        'table': 'bd_pecas_sb9',
        'label': 'SB9 · Valor Unitário',
        'columns': ('Produto', 'Valor_Unitario'),
        'numeric': {'Valor_Unitario'},
        'key': ('Produto',),
    },
}


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _normalized(value: Any) -> str:
    text = unicodedata.normalize('NFKD', _clean_text(value))
    text = ''.join(character for character in text if not unicodedata.combining(character))
    return re.sub(r'[^a-z0-9]+', '', text.casefold())


def _number(value: Any) -> float | None:
    if value is None or _clean_text(value) == '':
        return None
    if isinstance(value, (int, float)):
        return float(value)
    raw = _clean_text(value).replace('R$', '').replace('%', '').replace(' ', '')
    if ',' in raw and '.' in raw:
        if raw.rfind(',') > raw.rfind('.'):
            raw = raw.replace('.', '').replace(',', '.')
        else:
            raw = raw.replace(',', '')
    elif ',' in raw:
        raw = raw.replace(',', '.')
    try:
        return float(raw)
    except ValueError:
        raise ValueError(f'Valor numérico inválido: {value}') from None


def _table_config(table_key: str) -> dict[str, Any]:
    config = TABLES.get(_clean_text(table_key).lower())
    if not config:
        raise KeyError('Tabela TOTVS inválida.')
    return config


def _row_key(row: dict[str, Any], config: dict[str, Any]) -> tuple[str, ...]:
    return tuple(_normalized(row.get(column)) for column in config['key'])


def _same_value(left: Any, right: Any, numeric: bool) -> bool:
    if numeric:
        left_number = _number(left)
        right_number = _number(right)
        if left_number is None or right_number is None:
            return left_number is right_number
        return abs(left_number - right_number) < 0.000001
    return _clean_text(left) == _clean_text(right)


def _find_header_row(worksheet, config: dict[str, Any]) -> tuple[int, dict[str, int]]:
    expected = {_normalized(column): column for column in config['columns']}
    aliases = {
        'descproduto': 'Desc_Produto',
        'desctipo': 'Desc_Tipo',
        'aliqicms': 'Aliq_ICMS',
        'descricaogrupo': 'Descricao_Grupo',
        'aliqiss': 'Aliq_ISS',
        'aliqipi': 'Aliq_IPI',
        'valorunitario': 'Valor_Unitario',
    }
    for row_number, values in enumerate(worksheet.iter_rows(min_row=1, max_row=15, values_only=True), start=1):
        positions: dict[str, int] = {}
        for index, value in enumerate(values):
            normalized = _normalized(value)
            column = expected.get(normalized) or aliases.get(normalized)
            if column in config['columns']:
                positions[column] = index
        if 'Produto' in positions:
            return row_number, positions
    raise ValueError('A planilha não possui a coluna Produto no cabeçalho.')

MAX_IMPORT_ROWS = 100_000


def _ensure_schema(*, get_conn) -> None:
    with get_schema_lock('financeiro'):
        conn = get_conn('financeiro')
        try:
            for config in TABLES.values():
                column_definitions = []
                for column in config['columns']:
                    affinity = 'REAL' if column in config['numeric'] else 'TEXT'
                    column_definitions.append(f'{_quote(column)} {affinity}')
                _schema_financeiro.create_totvs_table(conn, _quote(config["table"]), ", ".join(column_definitions))
                existing = {
                    _clean_text(row[1]).casefold()
                    for row in conn.execute(f'PRAGMA table_info({_quote(config["table"])})').fetchall()
                }
                for column in config['columns']:
                    if column.casefold() not in existing:
                        affinity = 'REAL' if column in config['numeric'] else 'TEXT'
                        conn.execute(
                            f'ALTER TABLE {_quote(config["table"])} '
                            f'ADD COLUMN {_quote(column)} {affinity}'
                        )
            conn.commit()
        finally:
            conn.close()


def _import_workbook(file_storage, config: dict[str, Any], *, get_conn) -> dict[str, int]:
    try:
        workbook = load_workbook(file_storage, read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError('Não foi possível ler o arquivo XLSX.') from exc

    preferred = next(
        (sheet for sheet in workbook.worksheets if _normalized(sheet.title) in {_normalized(config['table']), _normalized(config['label'])}),
        workbook.active,
    )
    header_row, positions = _find_header_row(preferred, config)
    incoming: dict[tuple[str, ...], dict[str, Any]] = {}
    duplicates = 0
    processed = 0
    for values in preferred.iter_rows(min_row=header_row + 1, values_only=True):
        if processed >= MAX_IMPORT_ROWS:
            raise ValueError(f'O arquivo ultrapassa o limite de {MAX_IMPORT_ROWS:,} linhas.')
        raw_product = values[positions['Produto']] if positions['Produto'] < len(values) else None
        if not _clean_text(raw_product):
            continue
        row: dict[str, Any] = {}
        for column in config['columns']:
            position = positions.get(column)
            value = values[position] if position is not None and position < len(values) else None
            row[column] = _number(value) if column in config['numeric'] else _clean_text(value)
        key = _row_key(row, config)
        if key in incoming:
            duplicates += 1
        incoming[key] = row
        processed += 1
    workbook.close()

    if not incoming:
        raise ValueError('Nenhum produto válido foi encontrado na planilha.')

    table = config['table']
    columns = config['columns']
    conn = get_conn('financeiro')
    inserted = updated = unchanged = 0
    try:
        existing_rows = conn.execute(
            f'SELECT rowid AS _row_id, * FROM {_quote(table)} ORDER BY rowid ASC'
        ).fetchall()
        existing: dict[tuple[str, ...], dict[str, Any]] = {}
        for sqlite_row in existing_rows:
            mapped = dict(sqlite_row)
            existing.setdefault(_row_key(mapped, config), mapped)

        assignments = ', '.join(f'{_quote(column)} = ?' for column in columns)
        insert_columns = ', '.join(_quote(column) for column in columns)
        placeholders = ', '.join('?' for _ in columns)
        for key, row in incoming.items():
            current = existing.get(key)
            values = [row[column] for column in columns]
            if current is None:
                conn.execute(
                    f'INSERT INTO {_quote(table)} ({insert_columns}) VALUES ({placeholders})',
                    values,
                )
                inserted += 1
                continue
            changed = any(
                not _same_value(current.get(column), row[column], column in config['numeric'])
                for column in columns
            )
            if not changed:
                unchanged += 1
                continue
            conn.execute(
                f'UPDATE {_quote(table)} SET {assignments} WHERE rowid = ?',
                values + [current['_row_id']],
            )
            updated += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {
        'inserted': inserted,
        'updated': updated,
        'unchanged': unchanged,
        'duplicates': duplicates,
    }


def listar_linhas(table_key: str, args, *, get_conn):
    try:
        config = _table_config(table_key)
        limit = max(10, min(int(args.get('limit', 50) or 50), 200))
        offset = max(int(args.get('offset', 0) or 0), 0)
    except (KeyError, ValueError) as exc:
        return {'ok': False, 'error': str(exc) or 'Parâmetros inválidos.'}, 400
    search = _clean_text(args.get('q'))
    _ensure_schema(get_conn=get_conn)
    where_sql = ''
    params: list[Any] = []
    if search:
        where_sql = 'WHERE ' + ' OR '.join(
            f'CAST({_quote(column)} AS TEXT) LIKE ?' for column in config['columns']
        )
        params = [f'%{search}%'] * len(config['columns'])
    conn = get_conn('financeiro')
    try:
        total = int(conn.execute(
            f'SELECT COUNT(1) FROM {_quote(config["table"])} {where_sql}', params
        ).fetchone()[0] or 0)
        rows = conn.execute(
            f'SELECT rowid AS _row_id, * FROM {_quote(config["table"])} '
            f'{where_sql} ORDER BY rowid DESC LIMIT ? OFFSET ?',
            params + [limit, offset],
        ).fetchall()
    finally:
        conn.close()
    return {
        'ok': True,
        'table': config['table'],
        'label': config['label'],
        'columns': list(config['columns']),
        'numeric_columns': sorted(config['numeric']),
        'items': [dict(row) for row in rows],
        'total': total,
        'limit': limit,
        'offset': offset,
    }, 200


def exportar(table_key: str, *, get_conn):
    try:
        config = _table_config(table_key)
    except KeyError as exc:
        return {'ok': False, 'error': str(exc)}, 400
    _ensure_schema(get_conn=get_conn)
    conn = get_conn('financeiro')
    try:
        rows = conn.execute(
            f'SELECT * FROM {_quote(config["table"])} ORDER BY rowid ASC'
        ).fetchall()
    finally:
        conn.close()

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = config['table'][:31]
    worksheet.freeze_panes = 'A2'
    worksheet.append(list(config['columns']))
    header_fill = PatternFill('solid', fgColor='1F2937')
    for cell in worksheet[1]:
        cell.font = Font(color='FFFFFF', bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center')
    for row in rows:
        worksheet.append([texto_seguro(row[column]) for column in config['columns']])
    if rows:
        table = Table(displayName=f'Tabela{table_key.upper()}', ref=f'A1:{get_column_letter(len(config["columns"]))}{len(rows) + 1}')
        table.tableStyleInfo = TableStyleInfo(name='TableStyleMedium2', showRowStripes=True)
        worksheet.add_table(table)
    for index, column in enumerate(config['columns'], start=1):
        worksheet.column_dimensions[get_column_letter(index)].width = min(max(len(column) + 3, 14), 34)
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return {
        'path_or_file': output,
        'as_attachment': True,
        'download_name': f'{config["table"]}.xlsx',
        'mimetype': XLSX_MIMETYPE,
    }, 200
