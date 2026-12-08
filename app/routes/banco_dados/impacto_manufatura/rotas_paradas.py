"""Banco de Dados > Impacto Manufatura: rotas_paradas.

Parte do pacote app.routes.banco_dados.impacto_manufatura (dividido do antigo impacto_manufatura.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
from app.routes import bp, login_required
from flask import jsonify, render_template, request, send_file
from io import BytesIO
from openpyxl import Workbook
from .base import MASTER_COLUMNS, PARADAS_COLUMNS, PARADAS_PAGE_NAME, PARADAS_TABLE, SOURCE_DEFS, _can_delete_paradas
from .consultas import _query_paradas
from .importacao import _apply_improvement_classification, _import_paradas, _paradas_payload, _stored_bqr
from .schema import _paradas_dedupe_key
from app.common.excel import XLSX_MIMETYPE
from app.services.banco_dados.impacto_manufatura import linhas as _linhas
from app.web import responder

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


@bp.get('/banco-dados/impacto-manufatura/dados-sgq')
@login_required
def bd_impacto_dados_sgq():
    _pkg.ensure_impacto_tables()
    return render_template(
        'banco_dados/impacto_dados_sgq.html',
        system_name='banco-dados',
        sources=SOURCE_DEFS,
        master_columns=MASTER_COLUMNS,
    )


@bp.get('/banco-dados/impacto-manufatura/paradas-linha')
@login_required
def bd_impacto_paradas_linha():
    _pkg.ensure_impacto_tables()
    return render_template(
        'banco_dados/impacto_paradas_linha.html',
        system_name='banco-dados',
        table_name=PARADAS_TABLE,
        columns=PARADAS_COLUMNS,
        can_delete=_can_delete_paradas(),
    )


@bp.get('/banco-dados/impacto-manufatura/paradas-linha/data')
@login_required
def bd_impacto_paradas_linha_data():
    guard = _pkg._guard_json(False, PARADAS_PAGE_NAME)
    if guard is not None:
        return guard
    return jsonify({'ok': True, **_query_paradas(request.args)})


@bp.post('/banco-dados/impacto-manufatura/paradas-linha/upload')
@login_required
def bd_impacto_paradas_linha_upload():
    guard = _pkg._guard_json(True, PARADAS_PAGE_NAME)
    if guard is not None:
        return guard
    _pkg.ensure_impacto_tables()
    file_storage = request.files.get('file')
    if not file_storage:
        return jsonify({'ok': False, 'error': 'Arquivo n\u00e3o enviado.'}), 400
    try:
        result = _import_paradas(file_storage)
        return jsonify({'ok': True, **result, 'message': 'Planilha de paradas importada com sucesso.'})
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/banco-dados/impacto-manufatura/paradas-linha/template')
@login_required
def bd_impacto_paradas_linha_template():
    guard = _pkg._guard_json(False, PARADAS_PAGE_NAME)
    if guard is not None:
        return guard
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Paradas de Linha'
    worksheet.append(PARADAS_COLUMNS)
    worksheet.freeze_panes = 'A2'
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name=f'{PARADAS_TABLE}_modelo.xlsx',
        mimetype=XLSX_MIMETYPE,
    )


@bp.post('/banco-dados/impacto-manufatura/paradas-linha/data')
@login_required
def bd_impacto_paradas_linha_create():
    guard = _pkg._guard_json(True, PARADAS_PAGE_NAME)
    if guard is not None:
        return guard
    _pkg.ensure_impacto_tables()
    return responder(*_linhas.criar_parada(
        request.get_json(silent=True) or {},
        connect=_pkg._connect, paradas_payload=_paradas_payload,
        classificar=_apply_improvement_classification, chave_dedupe=_paradas_dedupe_key))


@bp.patch('/banco-dados/impacto-manufatura/paradas-linha/<int:row_id>')
@login_required
def bd_impacto_paradas_linha_update(row_id: int):
    guard = _pkg._guard_json(True, PARADAS_PAGE_NAME)
    if guard is not None:
        return guard
    _pkg.ensure_impacto_tables()
    return responder(*_linhas.atualizar_parada(
        row_id, request.get_json(silent=True) or {},
        connect=_pkg._connect, paradas_payload=_paradas_payload,
        classificar=_apply_improvement_classification, bqr_atual=_stored_bqr,
        chave_dedupe=_paradas_dedupe_key))


@bp.delete('/banco-dados/impacto-manufatura/paradas-linha/<int:row_id>')
@login_required
def bd_impacto_paradas_linha_delete(row_id: int):
    if not _can_delete_paradas():
        return jsonify({'ok': False, 'error': 'Você não possui permissão para excluir registros.'}), 403
    _pkg.ensure_impacto_tables()
    return responder(*_linhas.excluir_parada(row_id, connect=_pkg._connect))
