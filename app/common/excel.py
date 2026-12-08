"""Conversões de valores lidos de planilhas Excel.

Cópia única das funções que antes estavam repetidas em vários módulos.
"""
from datetime import date, datetime
from io import BytesIO
from typing import NamedTuple

XLSX_MIMETYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


class Formatado(NamedTuple):
    """Celula com formato proprio (data, duracao, numero) dentro de `montar_planilha`."""
    valor: object
    formato: str


def texto_seguro(value):
    """Texto que o Excel nao executa como formula; outros tipos passam sem mudanca."""
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@')):
        return f"'{value}"
    return value


def montar_planilha(abas: list[dict]) -> BytesIO:
    """Gera o XLSX. Cada aba: titulo, cabecalho, linhas e, opcionais, estilo
    (None, 'negrito' ou 'destaque'; com estilo o cabecalho fica fixo e filtravel),
    larguras (uma por coluna) e datas (letras das colunas com data e hora)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    wb.remove(wb.active)
    for aba in abas:
        ws = wb.create_sheet(aba['titulo'])
        ws.append(aba['cabecalho'])
        for linha in aba['linhas']:
            ws.append([c.valor if isinstance(c, Formatado) else c for c in linha])
            for indice, c in enumerate(linha, start=1):
                if isinstance(c, Formatado):
                    ws.cell(row=ws.max_row, column=indice).number_format = c.formato
        estilo = aba.get('estilo')
        if estilo:
            for cell in ws[1]:
                if estilo == 'destaque':
                    cell.fill = PatternFill('solid', fgColor='132238')
                    cell.font = Font(color='FFFFFF', bold=True)
                    cell.alignment = Alignment(horizontal='center', vertical='center')
                else:
                    cell.font = Font(bold=True)
            ws.freeze_panes = 'A2'
            ws.auto_filter.ref = ws.dimensions
        for coluna in aba.get('datas', ()):
            for cell in ws[coluna][1:]:
                cell.number_format = 'DD/MM/YYYY HH:MM'
        for indice, largura in enumerate(aba.get('larguras', ()), start=1):
            ws.column_dimensions[get_column_letter(indice)].width = largura

    stream = BytesIO()
    wb.save(stream)
    stream.seek(0)
    return stream


def anexo_xlsx(stream: BytesIO, nome: str) -> dict:
    """Argumentos de send_file para baixar a planilha."""
    return dict(path_or_file=stream, as_attachment=True, download_name=nome, mimetype=XLSX_MIMETYPE)


def abrir_modelo(caminho: str, palavras: tuple[str, ...]):
    """(workbook, aba) de um modelo .xlsx/.xlsm; sem modelo legivel, um workbook em branco.

    A aba e a primeira cujo nome (sem acento, minusculo) contem alguma das `palavras`; senao, a ativa."""
    import unicodedata
    from openpyxl import Workbook, load_workbook

    wb = None
    if caminho:
        try:
            wb = load_workbook(caminho, keep_vba=caminho.lower().endswith('.xlsm'), data_only=False)
        except Exception:
            wb = None
    if wb is None:
        wb = Workbook()

    def normalizar(nome: str) -> str:
        return unicodedata.normalize('NFKD', nome).encode('ascii', 'ignore').decode('ascii').lower().strip()

    ws = next((wb[n] for n in getattr(wb, 'sheetnames', []) if any(p in normalizar(n) for p in palavras)), None)
    return wb, ws or wb.active


def coerce_excel_number(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value

    raw = str(value).strip()
    if not raw:
        return None

    try:
        parsed = float(raw.replace(',', '.'))
    except Exception:
        return None
    return int(parsed) if parsed.is_integer() else parsed


def coerce_excel_value(value):
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.strftime('%d/%m/%Y')
    if isinstance(value, date):
        return value.strftime('%d/%m/%Y')
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def coerce_excel_date(value):
    raw = str(value or '').strip()
    if not raw:
        return None

    for fmt in ('%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d'):
        try:
            return datetime.strptime(raw, fmt).date()
        except Exception:
            continue
    return None


def coerce_excel_duration(value):
    raw = str(value or '').strip()
    if not raw:
        return None

    try:
        if raw.isdigit():
            total_seconds = int(raw)
        else:
            parts = [int(part) for part in raw.split(':')]
            if len(parts) == 2:
                minutes, seconds = parts
                total_seconds = (minutes * 60) + seconds
            elif len(parts) == 3:
                hours, minutes, seconds = parts
                total_seconds = (hours * 3600) + (minutes * 60) + seconds
            else:
                return None
    except Exception:
        return None

    return total_seconds / 86400
