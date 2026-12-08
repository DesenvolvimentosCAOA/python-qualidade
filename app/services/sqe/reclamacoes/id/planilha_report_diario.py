"""SQE > Reclamações > Report Diário: planilha XLSX (sem HTTP)."""
from __future__ import annotations

from openpyxl import Workbook

CABECALHO = ('BQR', 'Tipo', 'Emitido em', 'Status', 'Cancelado em', 'Cancelado por', 'Marca', 'Modelo',
             'Part Number', 'Part Name', 'Qtde', 'Colaborador')


def montar(itens: list[dict], *, data_excel, numero_excel, formato_data: str) -> Workbook:
    workbook = Workbook()
    planilha = workbook.active
    planilha.title = 'Report Diario'
    planilha.append(list(CABECALHO))
    for item in itens:
        emitido = data_excel(item.get('emitted_at'))
        cancelado = data_excel(item.get('cancelado_em'))
        texto = lambda chave: item.get(chave) or ''  # noqa: E731
        planilha.append([
            texto('bqr'), texto('tipo_id'), emitido if emitido is not None else texto('emitted_at'),
            texto('status_label'), cancelado if cancelado is not None else texto('cancelado_em'),
            texto('cancelado_por'), texto('marca'), texto('modelo'), texto('part_number'), texto('part_name'),
            numero_excel(item.get('qtde')), texto('colaborador'),
        ])
        linha = planilha.max_row
        if emitido is not None:
            planilha.cell(row=linha, column=3).number_format = formato_data
        if cancelado is not None:
            planilha.cell(row=linha, column=5).number_format = formato_data
        planilha.cell(row=linha, column=11).number_format = '0.##'
    return workbook
