"""Regras de negocio de nacionais > idf_pre_fechamento (sem HTTP).

Usado pelas rotas em app/routes/nacionais/idf_pre_fechamento.py; pode ser testado sem Flask."""
from __future__ import annotations

from app import idf_fechamento_controle as ctrl
from datetime import date, datetime
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from typing import Any

from app.common.capacidades import IDF_PRE_FECHAMENTO_GESTAO, pode
from app.timezone_utils import brasilia_now


def _now() -> str:
    return brasilia_now().strftime('%Y-%m-%d %H:%M:%S')


def _public(resultado: dict) -> dict:
    return {key: value for key, value in resultado.items() if not key.startswith('_')}


MAIN_COLUMNS = (
    ('nome', 'Fornecedor'), ('arquivo', 'Planilha IDF'), ('aq', 'AQ'), ('rnc', 'RNC'),
    ('nr_mes', 'Não respondida mensal'), ('nr_ac', 'AC Não respondida'), ('ep_mes', 'Em processo mensal'),
    ('ep_ac', 'AC Em processo'), ('enc_mes', 'Encerrada mensal'), ('enc_ac', 'AC Encerrada'),
    ('parada_linha', 'Parada de linha/Recall'), ('total_ano', 'Total RNC (jan até o mês)'),
    ('pecas_produzidas', 'Peças produzidas (Chery)'), ('pecas_changan', 'Peças Changan (informativo)'),
    ('pecas_nc', 'Peças com NC'), ('retorno_campo', 'Retorno de campo'), ('iq', 'IQ %'), ('irnc', 'IRNC %'),
    ('isg', 'ISG'), ('isg_origem_label', 'Origem do ISG'), ('validacao', 'Validação'), ('pendencias', 'Pendências'),
    ('pendencias_aceitas', 'Pendências aceitas'), ('ajustados', 'Campos ajustados'), ('observacoes', 'Observações'),
)

ISG_ORIGEM = {'certificacao': 'Certificação no cadastro', 'pratica': 'Mantido em 100 (prática)', 'ajuste': 'Ajuste manual'}

STATUS_LABEL = {ctrl.ABERTO: 'Aberto', ctrl.VALIDADO: 'Validado', ctrl.PUBLICADO: 'Publicado'}


def _safe(value: Any) -> Any:
    if isinstance(value, (list, tuple)):
        value = ' | '.join(str(item) for item in value)
    if isinstance(value, str):
        value = value.strip()
    return value


def _sheet(workbook: Workbook, title: str, header: list[str], rows: list[list[Any]], first: bool = False):
    sheet = workbook.active if first else workbook.create_sheet()
    sheet.title = title
    sheet.append(header)
    fill = PatternFill('solid', fgColor='1F2937')
    for cell in sheet[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = fill
        cell.alignment = Alignment(vertical='center', wrap_text=True)
    widths = [len(str(title)) for title in header]
    for row in rows:
        values = [_safe(value) for value in row]
        sheet.append(values)
        for index, value in enumerate(values):
            if isinstance(value, str) and value[:1] in ('=', '+', '-', '@', '\t', '\r'):
                sheet.cell(row=sheet.max_row, column=index + 1).data_type = 's'  # texto das bases nunca vira fórmula
            elif isinstance(value, (date, datetime)):
                sheet.cell(row=sheet.max_row, column=index + 1).number_format = 'DD/MM/YYYY'
            elif isinstance(value, float):
                sheet.cell(row=sheet.max_row, column=index + 1).number_format = '#,##0.00'
            widths[index] = max(widths[index], min(len(str(value if value is not None else '')), 60))
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width + 2
    sheet.freeze_panes = 'B2'
    if rows:
        sheet.auto_filter.ref = sheet.dimensions
    return sheet


def _date(iso: str | None):
    try:
        return date.fromisoformat(iso[:10]) if iso else None
    except ValueError:
        return iso


def _datetime(text_value: str | None):
    try:
        return datetime.strptime(text_value, '%Y-%m-%d %H:%M:%S') if text_value else None
    except ValueError:
        return text_value


def build_workbook(state: dict, itens: list[dict], user: str) -> BytesIO:
    resultado = state['resultado']
    fechamento = state['fechamento']
    workbook = Workbook()
    rows = []
    for item in itens:
        row = {**item, 'isg_origem_label': ISG_ORIGEM.get(item.get('isg_origem'), ''),
               'ajustados': [ctrl.CAMPOS_AJUSTAVEIS.get(campo, 'Aceite de pendências') for campo in (item.get('ajustes') or {})]}
        rows.append([row.get(column) for column, _ in MAIN_COLUMNS])
    _sheet(workbook, 'Pré-fechamento', [title for _, title in MAIN_COLUMNS], rows, first=True)
    cells, pecas, rncs, ajustes = [], [], [], []
    for item in itens:
        detail = ctrl.detalhe(state, item['chave']) or {}
        for cell in detail.get('celulas', []):
            cells.append([item['nome'], item['arquivo'], cell['rotulo'], f"{cell['aba']}!{cell['celula']}", cell['valor'],
                          cell['calculado'], 'Sim' if cell['ajustado'] else 'Não'])
        for peca in detail.get('pecas', []):
            pecas.append([item['nome'], peca['part_number'], peca['descricao'], peca['unidade'], peca['familia'],
                          peca['marca'], peca['versao'], peca['qtd_veiculo'], peca['veiculos'], peca['pecas'],
                          'Sim' if peca['entra_idf'] else 'Não'])
        for rnc in detail.get('rncs', []):
            rncs.append([item['nome'], rnc['rnc_aq'], rnc['id_app'], _date(rnc['data']), rnc['categoria'],
                         rnc['status_idf'], 'Sim' if rnc['no_mes'] else 'Não', rnc['fornecedor'], rnc['part_number'],
                         rnc['part_name'], rnc['qtd_reclamada'], rnc['pecas_nc_mes']])
        for campo, ajuste in (item.get('ajustes') or {}).items():
            ajustes.append([item['nome'], ctrl.CAMPOS_AJUSTAVEIS.get(campo, 'Aceite de pendências'), ajuste['valor_calculado'],
                            ajuste['valor'], ajuste['justificativa'], ajuste['criado_por'], _datetime(ajuste['criado_em'])])
    _sheet(workbook, 'Células do mês', ['Fornecedor', 'Planilha IDF', 'Campo', 'Célula', 'Valor', 'Calculado', 'Ajustado'], cells)
    _sheet(workbook, 'Peças por PN', ['Fornecedor', 'Part Number', 'Descrição', 'Unid.', 'Família', 'Marca',
                                      'Versão (maior qtd.)', 'Qtd./veículo', 'Veículos no mês', 'Peças',
                                      'Entra no IDF'], pecas)
    _sheet(workbook, 'RNC-AQ', ['Fornecedor', 'RNC/AQ', 'ID_APP', 'Data', 'Categoria', 'Status p/ IDF', 'Aberta no mês',
                                'Fornecedor na base', 'Part Number', 'Part Name', 'Qtd. reclamada',
                                'Peças com NC no mês'], rncs)
    _sheet(workbook, 'Ajustes', ['Fornecedor', 'Campo', 'Calculado', 'Ajustado', 'Justificativa', 'Por', 'Em'], ajustes)
    params = [['Referência', f"{resultado['mes_nome']}/{resultado['ano']}"],
              ['Status do fechamento', STATUS_LABEL.get(fechamento['status'], fechamento['status'])],
              ['Versão', fechamento.get('versao') or '—'],
              ['Validado por / em', f"{fechamento.get('validado_por') or ''} {fechamento.get('validado_em') or ''}".strip() or '—'],
              ['Regra de cálculo', resultado['regra_versao']],
              ['Gerado em', brasilia_now().strftime('%d/%m/%Y %H:%M')], ['Gerado por', user],
              ['Última produção importada', _date(resultado['ultima_producao'])],
              ['BOM (importada em)', _date((resultado['bom_versao'] or {}).get('vigente_desde'))]]
    params += [[f'Veículos {familia}', count] for familia, count in resultado['veiculos'].items()]
    params += [['Aviso', aviso] for aviso in resultado['avisos']]
    _sheet(workbook, 'Parâmetros', ['Item', 'Valor'], params)
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output

SYSTEM_KEY = 'nacionais'

MENU_NAME = 'Fechamento IDF'

PAGE_NAME = 'Pré-fechamento IDF'

def _can_manage(*, get_profile_and_permissions, user_can_access) -> bool:
    profile, permissions = get_profile_and_permissions()
    if not user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, True):
        return False
    return pode(profile, IDF_PRE_FECHAMENTO_GESTAO)
