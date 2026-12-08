"""SQE > Sub-Partes: subcomponentes.

Parte do pacote app.routes.sqe.subpartes (dividido do antigo subpartes.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
from app.routes import bp, login_required
from app.timezone_utils import brasilia_timestamp
from flask import request, send_file
from io import BytesIO
from .base import BRAND_LABELS, TABELA_SUBPARTES, TABELA_SUBPARTES_ESTOQUE, TABELA_SUBPARTES_EXCLUSOES, _brand_key_from_any, _brand_label, _component_photo_url, _context, _get_conn, _normalize_text, _require_admin_json, _require_subcomponentes_interact_json, _reserved_qty, _resolve_component_photo_path, _safe_file_stem, _safe_int, _safe_token, _save_photo_file, ensure_bd_subpartes_tables
from app.services.sqe.subpartes import subcomponentes as _servico
from app.common.excel import XLSX_MIMETYPE
from app.services.sqe.subpartes import subcomponentes as _servico_subcomponentes
from app.web import responder

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


@bp.get('/sqe/sub-partes/subcomponentes')
@login_required
def sq_subpartes_subcomponentes():
    return _pkg.render_template('sqe/subpartes/subcomponentes.html', **_context('Subcomponentes'))


@bp.get('/sqe/sub-partes/subcomponentes/data')
@login_required
def sq_subpartes_subcomponentes_data():
    corpo, status = _servico_subcomponentes.subcomponentes_data(
        args=request.args,
        _component_photo_url=_component_photo_url,
        _get_conn=_get_conn,
        _subpartes_facets=_subpartes_facets,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


def _subpartes_facets(cur, table_name: str, marca_filter: str = '', only_positive: bool = False) -> dict:
    return _servico._subpartes_facets(
        cur,
        table_name,
        marca_filter,
        only_positive,
        _normalize_text=_normalize_text)


@bp.post('/sqe/sub-partes/subcomponentes/foto')
@login_required
def sq_subpartes_subcomponentes_foto():
    corpo, status = _servico_subcomponentes.subcomponentes_foto(
        files=request.files,
        form=request.form,
        _component_photo_url=_component_photo_url,
        _get_conn=_get_conn,
        _save_photo_file=_save_photo_file,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


@bp.get('/sqe/sub-partes/subcomponentes/exportar')
@login_required
def sq_subpartes_subcomponentes_exportar():
    admin_denied = _require_admin_json()
    if admin_denied is not None:
        return admin_denied
    corpo, status = _servico_subcomponentes.subcomponentes_exportar(
        _get_conn=_get_conn,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return send_file(**corpo) if status == 200 else responder(corpo, status)


@bp.post('/sqe/sub-partes/subcomponentes/importar')
@login_required
def sq_subpartes_subcomponentes_importar():
    admin_denied = _require_admin_json()
    if admin_denied is not None:
        return admin_denied
    corpo, status = _servico_subcomponentes.subcomponentes_importar(
        files=request.files,
        _get_conn=_get_conn,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


def _archive_component_photo(brand_key: str, sub_number: str) -> str:
    """Move a foto do Sub Number para _excluidos/<Marca>/ (não apaga). Retorna o novo caminho ou ''."""
    photo = _resolve_component_photo_path(brand_key, sub_number)
    if photo is None:
        return ''
    brand_dir = (_pkg.PHOTO_BASE_DIR / BRAND_LABELS.get(brand_key, brand_key.title())).resolve()
    photo = photo.resolve()
    # Só a foto exata deste Sub Number, dentro da pasta da marca.
    if photo.parent != brand_dir or photo.stem.upper() != _safe_file_stem(sub_number).upper():
        return ''
    target_dir = _pkg.PHOTO_BASE_DIR / '_excluidos' / brand_dir.name
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = brasilia_timestamp().replace('-', '').replace(':', '').replace(' ', 'T')
    target = target_dir / f'{photo.stem}_{stamp}{photo.suffix}'
    photo.replace(target)
    return str(target)


@bp.post('/sqe/sub-partes/subcomponentes/<int:row_id>/editar')
@login_required
def sq_subpartes_subcomponentes_editar(row_id: int):
    denied = _require_subcomponentes_interact_json()
    if denied is not None:
        return denied
    corpo, status = _servico_subcomponentes.subcomponentes_editar(
        row_id,
        corpo_json=request.get_json(silent=True),
        _get_conn=_get_conn,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


def _catalog_stock_qty(cur, row):
    # Mesma chave e soma do catálogo: marca + sub_number, inclusive saldos negativos.
    return _servico._catalog_stock_qty(cur, row, TABELA_SUBPARTES_ESTOQUE=TABELA_SUBPARTES_ESTOQUE)


@bp.post('/sqe/sub-partes/subcomponentes/<int:row_id>/excluir')
@login_required
def sq_subpartes_subcomponentes_excluir(row_id: int):
    """Exclui uma sub-parte do cadastro com permissão de interação.

    Bloqueia se houver saldo em estoque ou pedido que reserva saldo. Movimentações e pedidos finalizados
    permanecem como histórico; a foto é arquivada e a exclusão fica registrada em bd_subpartes_exclusoes.
    """
    denied = _require_subcomponentes_interact_json()
    if denied is not None:
        return denied
    corpo, status = _servico_subcomponentes.subcomponentes_excluir(
        row_id,
        corpo_json=request.get_json(silent=True),
        _archive_component_photo=_archive_component_photo,
        _catalog_stock_qty=_catalog_stock_qty,
        _get_conn=_get_conn,
        _session_colaborador_label=_pkg._session_colaborador_label,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


@bp.post('/sqe/sub-partes/subcomponentes/limpar')
@login_required
def sq_subpartes_subcomponentes_limpar():
    admin_denied = _require_admin_json()
    if admin_denied is not None:
        return admin_denied
    corpo, status = _servico_subcomponentes.subcomponentes_limpar(
        _catalog_stock_qty=_catalog_stock_qty,
        _get_conn=_get_conn,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)
