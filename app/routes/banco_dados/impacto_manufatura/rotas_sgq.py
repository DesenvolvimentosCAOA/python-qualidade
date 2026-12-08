"""Banco de Dados > Impacto Manufatura: rotas_sgq.

Parte do pacote app.routes.banco_dados.impacto_manufatura (dividido do antigo impacto_manufatura.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
from app.routes import bp, login_required
from flask import jsonify, request, send_file
from io import BytesIO
from openpyxl import Workbook
from .base import MASTER_COLUMNS, MASTER_EDITABLE_COLUMNS, MASTER_TABLE, SOURCE_DEFS, _source_def
from .consultas import _job_catalog_cte
from .importacao import _import_source, _resolve_table, _table_counts, _truthy
from .melhorias import MANUAL_IMPROVEMENT_LIMIT, _list_any_improvement_bqrs, _list_improvement_bqrs, _resolve_improvement_bqr, sync_impacto_master_improvements
from app.common.excel import XLSX_MIMETYPE
from app.services.banco_dados.impacto_manufatura import linhas as _linhas
from app.web import responder

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


@bp.get('/banco-dados/impacto-manufatura/dados-sgq/schema')
@login_required
def bd_impacto_schema():
    guard = _pkg._guard_json(False)
    if guard is not None:
        return guard
    _pkg.ensure_impacto_tables()
    return jsonify({
        'ok': True,
        'sources': SOURCE_DEFS,
        'master': {'table': MASTER_TABLE, 'columns': MASTER_COLUMNS, 'editable': MASTER_EDITABLE_COLUMNS},
        'counts': _table_counts(),
    })


@bp.post('/banco-dados/impacto-manufatura/dados-sgq/upload/<source_key>')
@login_required
def bd_impacto_upload(source_key: str):
    guard = _pkg._guard_json(True)
    if guard is not None:
        return guard
    _pkg.ensure_impacto_tables()
    file_storage = request.files.get('file')
    if not file_storage:
        return jsonify({'ok': False, 'error': 'Arquivo não enviado.'}), 400
    try:
        result = _import_source(source_key, file_storage)
        return jsonify({'ok': True, **result, 'counts': _table_counts()})
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 500


@bp.get('/banco-dados/impacto-manufatura/dados-sgq/template/<source_key>')
@login_required
def bd_impacto_template(source_key: str):
    guard = _pkg._guard_json(False)
    if guard is not None:
        return guard
    try:
        source = _source_def(source_key)
    except KeyError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 404
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = source['label']
    worksheet.append(source['columns'])
    worksheet.freeze_panes = 'A2'
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name=f'{source["table"]}_modelo.xlsx',
        mimetype=XLSX_MIMETYPE,
    )


@bp.get('/banco-dados/impacto-manufatura/dados-sgq/rows/<table_key>')
@login_required
def bd_impacto_rows(table_key: str):
    guard = _pkg._guard_json(False)
    if guard is not None:
        return guard
    _pkg.ensure_impacto_tables()
    return responder(*_linhas.listar_linhas(
        table_key, request.args,
        connect=_pkg._connect, resolver_tabela=_resolve_table,
        sincronizar_melhorias=sync_impacto_master_improvements))


@bp.get('/banco-dados/impacto-manufatura/dados-sgq/job-parts')
@login_required
def bd_impacto_job_parts():
    guard = _pkg._guard_json(False)
    if guard is not None:
        return guard
    return responder(*_linhas.listar_pecas_job(request.args, connect=_pkg._connect, catalogo_cte=_job_catalog_cte))


@bp.get('/banco-dados/impacto-manufatura/dados-sgq/improvement-bqrs')
@login_required
def bd_impacto_improvement_bqrs():
    guard = _pkg._guard_json(False)
    if guard is not None:
        return guard
    query = str(request.args.get('q') or '').strip()[:120]
    if str(request.args.get('scope') or '').strip().lower() == 'all':
        items = _list_any_improvement_bqrs(query)
        return jsonify({
            'ok': True,
            'scope': 'all',
            'items': items,
            'total': len(items),
            'limit': MANUAL_IMPROVEMENT_LIMIT,
        })
    part_number = str(request.args.get('part_number') or '').strip()
    if not part_number:
        return jsonify({'ok': False, 'error': 'Selecione um Part Number antes do BQR.'}), 400
    items = _list_improvement_bqrs(part_number, query)
    return jsonify({
        'ok': True,
        'part_number': part_number,
        'items': items,
        'total': len(items),
    })


@bp.patch('/banco-dados/impacto-manufatura/dados-sgq/master/<int:row_id>')
@login_required
def bd_impacto_update_master(row_id: int):
    guard = _pkg._guard_json(True)
    if guard is not None:
        return guard
    _pkg.ensure_impacto_tables()
    return responder(*_linhas.atualizar_master(
        row_id, request.get_json(silent=True) or {},
        connect=_pkg._connect, resolver_bqr=_resolve_improvement_bqr, truthy=_truthy))
