"""Nacionais › Fechamento IDF › Pré-fechamento IDF: cálculo do mês, ajustes, validação, comando e publicação.

Regras: app/idf_fechamento.py (cálculo) e app/idf_fechamento_controle.py (status, ajustes, versões, comando).
Permissões: visualizar = acesso à página; ajustar (POST) = Interagir; validar, reabrir, gerar comando e registrar
manifesto = Interagir + nível de gestão (MANAGE_LEVELS) ou administrador. O QAPP não grava nas planilhas oficiais.
"""
from __future__ import annotations

import os
from datetime import date, datetime
from io import BytesIO
from typing import Any

from flask import jsonify, render_template, request, send_file, session
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app import idf_fechamento as fech
from app import idf_fechamento_controle as ctrl
from app import idf_nacional as idf
from app.access_control import get_profile_and_permissions, user_can_access
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now

SYSTEM_KEY = 'nacionais'
MENU_NAME = 'Fechamento IDF'
PAGE_NAME = 'Pré-fechamento IDF'
# Níveis que, com Interagir na página, podem validar, reabrir, gerar comando e registrar manifesto.
MANAGE_LEVELS = {'avancado', 'lideranca', 'altalideranca', 'administrador'}
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
EXECUTOR_VBA = os.path.join(_ROOT, 'scripts', 'vba', 'IDF_QAPP_Executor.bas')
MAX_MANIFESTO_BYTES = 5 * 1024 * 1024
MANAGE_DENIED = 'exige Interagir e nível de gestão (avançado, liderança ou administrador).'


def _allowed(interact: bool = False) -> bool:
    profile, permissions = get_profile_and_permissions()
    return user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, interact)


def _can_manage() -> bool:
    profile, permissions = get_profile_and_permissions()
    if not user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, True):
        return False
    level = idf.hkey(profile.get('nivel')).lower().replace(' ', '')
    return bool(profile.get('is_admin')) or level in MANAGE_LEVELS


def _denied(message: str = 'Você não possui permissão para esta página.'):
    return jsonify({'ok': False, 'error': message}), 403


def _user() -> str:
    return str(session.get('username') or '')


def _now() -> str:
    return brasilia_now().strftime('%Y-%m-%d %H:%M:%S')


def _period(source=None) -> tuple[int, int]:
    """Ano e mês pedidos; padrão = mês anterior (o fechamento é feito depois do fim do mês)."""
    source = source if source is not None else request.args
    today = brasilia_now().date()
    default_year, default_month = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    try:
        year = int(source.get('ano') or default_year)
        month = int(source.get('mes') or default_month)
    except (TypeError, ValueError):
        raise ValueError('Ano ou mês inválido.')
    if not (2000 <= year <= 2100 and 1 <= month <= 12):
        raise ValueError('Ano ou mês inválido.')
    return year, month


def _public(resultado: dict) -> dict:
    return {key: value for key, value in resultado.items() if not key.startswith('_')}


def _error(exc: Exception):
    if isinstance(exc, ctrl.FechamentoErro):
        payload = {'ok': False, 'error': str(exc)}
        if exc.detalhes is not None:
            payload['detalhes'] = exc.detalhes
        return jsonify(payload), exc.status
    return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/nacionais/fechamento-idf/pre-fechamento')
@login_required
def nacionais_idf_pre_fechamento():
    today = brasilia_now().date()
    year, month = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    return render_template('nacionais/idf/pre_fechamento.html', system_name='nacionais', ano=year, mes=month,
                           meses=idf.MESES, can_adjust=_allowed(True), can_manage=_can_manage())


@bp.get('/nacionais/fechamento-idf/pre-fechamento/dados')
@login_required
def nacionais_idf_pre_fechamento_dados():
    if not _allowed():
        return _denied()
    try:
        year, month = _period()
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    state = ctrl.estado(year, month)
    payload = _public(state['resultado'])
    payload['itens'] = fech.filtrar(state['resultado']['itens'], request.args)
    fechamento = dict(state['fechamento'])
    fechamento.update(pode_ajustar=fechamento['status'] == ctrl.ABERTO and _allowed(True), pode_gerir=_can_manage())
    return jsonify({'ok': True, **payload, 'fechamento': fechamento})


@bp.get('/nacionais/fechamento-idf/pre-fechamento/fornecedor')
@login_required
def nacionais_idf_pre_fechamento_fornecedor():
    if not _allowed():
        return _denied()
    try:
        year, month = _period()
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    detail = ctrl.detalhe(ctrl.estado(year, month), str(request.args.get('chave') or ''))
    if detail is None:
        return jsonify({'ok': False, 'error': 'Fornecedor não encontrado na carteira.'}), 404
    return jsonify({'ok': True, **detail})


# ----------------------------------------------------------------------------------- ações do fechamento

def _payload() -> dict:
    return request.get_json(silent=True) or {}


@bp.post('/nacionais/fechamento-idf/pre-fechamento/ajuste')
@login_required
def nacionais_idf_pre_fechamento_ajuste():
    if not _allowed(True):
        return _denied('Ajustar exige permissão de Interagir nesta página.')
    data = _payload()
    try:
        year, month = _period(data)
        ctrl.salvar_ajuste(year, month, str(data.get('chave') or ''), str(data.get('campo') or ''), data.get('valor'),
                           str(data.get('justificativa') or ''), _user(), _now())
    except (ctrl.FechamentoErro, ValueError) as exc:
        return _error(exc)
    return jsonify({'ok': True})


@bp.post('/nacionais/fechamento-idf/pre-fechamento/ajuste/remover')
@login_required
def nacionais_idf_pre_fechamento_ajuste_remover():
    if not _allowed(True):
        return _denied('Ajustar exige permissão de Interagir nesta página.')
    data = _payload()
    try:
        year, month = _period(data)
        ctrl.remover_ajuste(year, month, int(data.get('id') or 0), str(data.get('motivo') or ''), _user(), _now())
    except (ctrl.FechamentoErro, ValueError) as exc:
        return _error(exc)
    return jsonify({'ok': True})


@bp.post('/nacionais/fechamento-idf/pre-fechamento/validar')
@login_required
def nacionais_idf_pre_fechamento_validar():
    if not _can_manage():
        return _denied('Validar ' + MANAGE_DENIED)
    data = _payload()
    try:
        year, month = _period(data)
        result = ctrl.validar(year, month, str(data.get('observacao') or ''), _user(), _now())
    except (ctrl.FechamentoErro, ValueError) as exc:
        return _error(exc)
    return jsonify({'ok': True, **result})


@bp.post('/nacionais/fechamento-idf/pre-fechamento/reabrir')
@login_required
def nacionais_idf_pre_fechamento_reabrir():
    if not _can_manage():
        return _denied('Reabrir ' + MANAGE_DENIED)
    data = _payload()
    try:
        year, month = _period(data)
        ctrl.reabrir(year, month, str(data.get('motivo') or ''), _user(), _now())
    except (ctrl.FechamentoErro, ValueError) as exc:
        return _error(exc)
    return jsonify({'ok': True})


@bp.get('/nacionais/fechamento-idf/pre-fechamento/comando')
@login_required
def nacionais_idf_pre_fechamento_comando():
    if not _can_manage():
        return _denied('Gerar o comando ' + MANAGE_DENIED)
    try:
        year, month = _period()
        content, filename = ctrl.gerar_comando(year, month, _user(), _now())
    except (ctrl.FechamentoErro, ValueError) as exc:
        return _error(exc)
    return send_file(BytesIO(content), as_attachment=True, download_name=filename, mimetype='text/csv')


@bp.post('/nacionais/fechamento-idf/pre-fechamento/manifesto')
@login_required
def nacionais_idf_pre_fechamento_manifesto():
    if not _can_manage():
        return _denied('Registrar o manifesto ' + MANAGE_DENIED)
    upload = request.files.get('file')
    if not upload or not upload.filename:
        return jsonify({'ok': False, 'error': 'Selecione o manifesto gerado pelo executor.'}), 400
    content = upload.read(MAX_MANIFESTO_BYTES + 1)
    if len(content) > MAX_MANIFESTO_BYTES:
        return jsonify({'ok': False, 'error': 'Manifesto acima de 5 MB.'}), 400
    try:
        year, month = _period(request.form)
        result = ctrl.registrar_manifesto(year, month, content, _user(), _now())
    except (ctrl.FechamentoErro, ValueError) as exc:
        return _error(exc)
    return jsonify({'ok': True, **result})


@bp.get('/nacionais/fechamento-idf/pre-fechamento/executor-vba')
@login_required
def nacionais_idf_pre_fechamento_executor():
    if not _allowed():
        return _denied()
    return send_file(EXECUTOR_VBA, as_attachment=True, download_name='IDF_QAPP_Executor.bas', mimetype='text/plain')


# ------------------------------------------------------------------------------------------- exportação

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


@bp.get('/nacionais/fechamento-idf/pre-fechamento/export')
@login_required
def nacionais_idf_pre_fechamento_export():
    if not _allowed():
        return _denied()
    try:
        year, month = _period()
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    state = ctrl.estado(year, month)
    itens = fech.filtrar(state['resultado']['itens'], request.args)
    filename = f'pre_fechamento_idf_{year}_{month:02d}_{brasilia_now().strftime("%Y%m%d_%H%M")}.xlsx'
    return send_file(build_workbook(state, itens, _user()), as_attachment=True, download_name=filename,
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
