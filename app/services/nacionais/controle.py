"""Regras de negocio de nacionais > controle (sem HTTP).

Usado pelas rotas em app/routes/nacionais/controle.py; pode ser testado sem Flask."""
from __future__ import annotations

import re
from datetime import datetime
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from typing import Any
import os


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

SEARCH_FIELDS = ('bqr', 'modelo', 'part_number', 'part_name', 'lote', 'origem', 'grupo_falha', 'modo_falha',
                 'local_problema', 'predio', 'descricao_problema', 'colaborador')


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

SOURCE_TABLES = (('id_ckd', 'Atual'), ('id_ckd_arquivo', 'Arquivo'))


def load_nbr_records(*, SELECT_COLUMNS, get_conn) -> list[dict[str, Any]]:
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


def find_record(bqr: str, *, load_nbr_records) -> dict[str, Any] | None:
    """Localiza um NBR pelo BQR exato; qualquer outro texto (caminho, outra marca) não é aceito."""
    key = _text(bqr).upper()
    if not NBR_PATTERN.match(key):
        return None
    return next((item for item in load_nbr_records() if item['bqr'] == key), None)


def evidence_files(record: dict, *, evidence_folder) -> list[tuple[str, str]]:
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
