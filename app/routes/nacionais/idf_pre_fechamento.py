"""Nacionais › Fechamento IDF › Pré-fechamento IDF: cálculo do mês, ajustes, validação, comando e publicação.

Regras: app/idf_fechamento.py (cálculo) e app/idf_fechamento_controle.py (status, ajustes, versões, comando).
Permissões: visualizar = acesso à página; ajustar (POST) = Interagir; validar, reabrir, gerar comando e registrar
manifesto = Interagir + regra especial "IDF pré-fechamento: ações de gestão" (Usuários › Acessos) ou administrador. O QAPP não grava nas planilhas oficiais.
"""
from __future__ import annotations

import os
from io import BytesIO

from flask import jsonify, render_template, request, send_file, session

from app import idf_fechamento as fech
from app import idf_fechamento_controle as ctrl
from app import idf_nacional as idf
from app.access_control import get_profile_and_permissions, user_can_access
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now
from app.services.nacionais.idf_pre_fechamento import _now, _public, build_workbook
from app import paths
from app.services.nacionais import idf_pre_fechamento as _servico
from app.services.nacionais.idf_pre_fechamento import (
    MENU_NAME,
    PAGE_NAME,
    SYSTEM_KEY,
)
from app.common.excel import XLSX_MIMETYPE

# Níveis que, com Interagir na página, podem validar, reabrir, gerar comando e registrar manifesto.
_ROOT = paths.ROOT
EXECUTOR_VBA = paths.IDF_EXECUTOR_VBA
MAX_MANIFESTO_BYTES = 5 * 1024 * 1024
MANAGE_DENIED = 'exige Interagir e a regra especial de gestão do pré-fechamento (Regras especiais em Acessos).'


def _allowed(interact: bool = False) -> bool:
    profile, permissions = get_profile_and_permissions()
    return user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, interact)


def _can_manage() -> bool:
    return _servico._can_manage(
        get_profile_and_permissions=get_profile_and_permissions,
        user_can_access=user_can_access)


def _denied(message: str = 'Você não possui permissão para esta página.'):
    return jsonify({'ok': False, 'error': message}), 403


def _user() -> str:
    return str(session.get('username') or '')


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
                     mimetype=XLSX_MIMETYPE)
