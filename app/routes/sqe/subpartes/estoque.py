"""SQE > Sub-Partes: estoque.

Parte do pacote app.routes.sqe.subpartes (dividido do antigo subpartes.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp
from flask import request, send_file
from io import BytesIO
from .base import TABELA_SUBPARTES_ESTOQUE, _component_photo_url, _context, _get_conn, _normalize_text, _safe_int, ensure_bd_subpartes_tables
from .subcomponentes import _subpartes_facets
from app.services.sqe.subpartes.estoque import (
    _parse_enderecos,
    _subpartes_estoque_where,
    _xlsx_datetime,
    _xlsx_text,
)
from app.common.excel import XLSX_MIMETYPE
from app.services.sqe.subpartes import estoque as _servico_estoque
from app.web import responder

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


@bp.get('/sqe/sub-partes/estoque')
@login_required
def sq_subpartes_estoque():
    return _pkg.render_template('sqe/subpartes/estoque.html', **_context('Estoque'))


ESTOQUE_GROUP_COLUMNS = 'part_number, part_name, sub_number, sub_name, modelo, marca'


ESTOQUE_SORTS = {
    'marca': "UPPER(COALESCE(marca, '')), UPPER(COALESCE(sub_number, ''))",
    'qtd_desc': "qtd_total DESC, UPPER(COALESCE(sub_number, ''))",
    'entrada_desc': "ultima_entrada DESC, UPPER(COALESCE(sub_number, ''))",
    'entrada_asc': "ultima_entrada ASC, UPPER(COALESCE(sub_number, ''))",
}


@bp.get('/sqe/sub-partes/estoque/data')
@login_required
def sq_subpartes_estoque_data():
    corpo, status = _servico_estoque.estoque_data(
        args=request.args,
        ESTOQUE_GROUP_COLUMNS=ESTOQUE_GROUP_COLUMNS,
        ESTOQUE_SORTS=ESTOQUE_SORTS,
        _component_photo_url=_component_photo_url,
        _get_conn=_get_conn,
        _subpartes_facets=_subpartes_facets,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


@bp.get('/sqe/sub-partes/estoque/exportar')
@login_required
def sq_subpartes_estoque_exportar():
    """Toda a seleção filtrada (sem paginação): saldo por endereço e saldo por sub-parte."""
    corpo, status = _servico_estoque.estoque_exportar(
        args=request.args,
        ESTOQUE_GROUP_COLUMNS=ESTOQUE_GROUP_COLUMNS,
        _get_conn=_get_conn,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return send_file(**corpo) if status == 200 else responder(corpo, status)
