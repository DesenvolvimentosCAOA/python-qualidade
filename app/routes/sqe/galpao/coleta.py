from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from flask import jsonify, redirect, render_template, request, send_file, url_for

from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_conn, get_db_path
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now

from .estoque import ensure_bd_galpao_estoque_table, save_galpao_estoque_item
from app.common.text import normalize_text as _normalize_text
from app.services.sqe.galpao.coleta import (
    SOURCE_LOGISTICA,
    SOURCE_MOVIMENTACAO,
    SOURCE_OPTIONS,
    SOURCE_ORIGIN_CKD,
    SOURCE_ORIGIN_LOGISTICA,
    SOURCE_ORIGIN_MOVIMENTACAO,
    SOURCE_ORIGIN_SUBPARTE,
    SOURCE_SQE,
    _build_mov_stock_update_payload,
    _build_stock_payload,
    _entradas_historico_xlsx,
    _extract_obs_option,
    _get_active_saida_bqrs,
    _has_active_saida_bqr,
    _is_coletado_sim,
    _normalize_obs_transferencia,
    _parse_selection_key,
    _query_source_items,
    _selection_key,
    _source_bind,
    _table_exists,
)
from app.services.sqe.galpao import coleta as _servico
from app.common.excel import XLSX_MIMETYPE
from app.services.sqe.galpao import coleta_lote
from app.web import json_error


def _normalize_existing_stock_obs_transferencia() -> int:
    return _servico._normalize_existing_stock_obs_transferencia(
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table,
        get_conn=get_conn)


def _base_template_context() -> dict:
    profile, _perms = get_profile_and_permissions()
    initial_mode = _normalize_text(request.args.get('mode')).lower()
    if initial_mode not in {'unica', 'multi', 'entradas'}:
        initial_mode = ''
    return {
        'system_name': 'sqe',
        'is_admin': bool(profile.get('is_admin')),
        'default_data_coleta': brasilia_now().strftime('%d/%m/%Y'),
        'initial_mode': initial_mode,
    }


def _get_stock_bqrs() -> set[str]:
    return _servico._get_stock_bqrs(
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table,
        get_conn=get_conn)


def _query_movimentacao_items() -> list[dict]:
    return _servico._query_movimentacao_items(
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table,
        get_conn=get_conn)


def _query_available_source_items(args) -> dict:
    return _servico._query_available_source_items(
        args,
        _get_stock_bqrs=_get_stock_bqrs,
        _query_movimentacao_items=_query_movimentacao_items)


def _query_entradas_historico(args, *, paginate=True) -> dict:
    return _servico._query_entradas_historico(
        args,
        paginate=paginate,
        get_db_path=get_db_path,
        sqlite3=sqlite3)


def _fetch_source_item(source_system: str, source_origin: str, source_row_id: int) -> dict:
    return _servico._fetch_source_item(
        source_system,
        source_origin,
        source_row_id,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table,
        get_conn=get_conn)


@bp.route('/sqe/galpao/coleta')
@login_required
def sq_galpao_coleta():
    ensure_bd_galpao_estoque_table()
    try:
        _normalize_existing_stock_obs_transferencia()
    except Exception:
        pass
    return render_template('sqe/galpao/coleta.html', **_base_template_context())


@bp.route('/sqe/galpao/coleta/unica')
@login_required
def sq_galpao_coleta_unica():
    return redirect(url_for('main.sq_galpao_coleta', mode='unica'))


@bp.route('/sqe/galpao/coleta/multi')
@login_required
def sq_galpao_coleta_multi():
    return redirect(url_for('main.sq_galpao_coleta', mode='multi'))


@bp.get('/sqe/galpao/coleta/ids')
@login_required
def sq_galpao_coleta_ids():
    try:
        try:
            _normalize_existing_stock_obs_transferencia()
        except Exception:
            pass
        return jsonify({'ok': True, **_query_available_source_items(request.args)})
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/coleta/entradas')
@login_required
def sq_galpao_coleta_entradas():
    try:
        return jsonify({'ok': True, **_query_entradas_historico(request.args)})
    except sqlite3.Error:
        return json_error('Não foi possível carregar as entradas do galpão.', 500)


@bp.get('/sqe/galpao/coleta/entradas/export')
@login_required
def sq_galpao_coleta_entradas_export():
    try:
        items = _query_entradas_historico(request.args, paginate=False)['items']
        output = _entradas_historico_xlsx(items)
    except sqlite3.Error:
        return json_error('Não foi possível exportar as entradas do galpão.', 500)
    return send_file(
        output,
        mimetype=XLSX_MIMETYPE,
        as_attachment=True,
        download_name='entradas_galpao.xlsx',
    )


@bp.post('/sqe/galpao/coleta/collect')
@login_required
def sq_galpao_coleta_collect():
    payload = request.get_json(silent=True) or request.form.to_dict()
    selection_key = payload.get('selection_key')
    obs_transferencia = _normalize_obs_transferencia(payload.get('obs_transferencia'))

    try:
        source_system, source_origin, source_row_id = _parse_selection_key(selection_key)
        item = _fetch_source_item(source_system, source_origin, source_row_id)
        if _has_active_saida_bqr(item.get('bqr')):
            raise ValueError('Este BQR ja possui saida registrada e nao pode voltar para coleta.')
        if source_system == SOURCE_MOVIMENTACAO:
            saved_item = save_galpao_estoque_item(
                _build_mov_stock_update_payload(item, obs_transferencia),
                row_id=int(item.get('source_row_id') or 0),
            )
            message = f"ID de movimentação {item['bqr']} coletado com sucesso."
        else:
            stock_bqrs = _get_stock_bqrs()
            bqr_key = _normalize_text(item.get('bqr')).upper()
            if bqr_key and bqr_key in stock_bqrs:
                raise ValueError('Este ID já foi coletado para o estoque.')
            saved_item = save_galpao_estoque_item(_build_stock_payload(item, obs_transferencia))
            message = f"{item['source_system']} ID {item['source_id']} coletado com sucesso."
        return jsonify(
            {
                'ok': True,
                'item': saved_item,
                'source_item': item,
                'message': message,
            }
        )
    except Exception as exc:
        return json_error(exc)


def _save_collected(item: dict, obs_transferencia: str):
    if item.get('source_system') == SOURCE_MOVIMENTACAO:
        return save_galpao_estoque_item(_build_mov_stock_update_payload(item, obs_transferencia),
                                        row_id=int(item.get('source_row_id') or 0))
    return save_galpao_estoque_item(_build_stock_payload(item, obs_transferencia))


@bp.post('/sqe/galpao/coleta/collect-bulk')
@login_required
def sq_galpao_coleta_collect_bulk():
    """Coleta vários IDs; qualquer recusa impede a gravação do lote (services/sqe/galpao/coleta_lote.py)."""
    payload = request.get_json(silent=True) or request.form.to_dict(flat=False)
    raw_keys = payload.get('selection_keys') or []
    if not isinstance(raw_keys, list):
        raw_keys = [raw_keys]
    try:
        obs = _normalize_obs_transferencia(payload.get('obs_transferencia'))
        if not raw_keys:
            return json_error('Selecione ao menos um ID para coleta.')
        items = coleta_lote.conferir(
            coleta_lote.chaves_unicas(raw_keys, interpretar=_parse_selection_key), buscar_item=_fetch_source_item,
            bqrs_no_estoque=_get_stock_bqrs(), bqrs_com_saida=_get_active_saida_bqrs(),
            origem_movimentacao=SOURCE_MOVIMENTACAO)
        saved = [_save_collected(item, obs) for item in items]
        return jsonify({'ok': True, 'count': len(saved), 'items': saved,
                        'message': f'{len(saved)} ID(s) coletado(s) com sucesso.'})
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/coleta/save')
@login_required
def sq_galpao_coleta_save():
    payload = request.get_json(silent=True) or request.form.to_dict()
    raw_id = str(payload.get('id') or '').strip()
    if raw_id:
        return json_error('O ID do estoque é gerado automaticamente em sequência.')

    normalized_payload = {
        'bqr': payload.get('bqr') or '',
        'part_number': payload.get('part_number') or '',
        'part_name': payload.get('part_name') or '',
        'qtde': payload.get('qtde') or '',
        'tipo': payload.get('tipo') or '',
        'coletado': payload.get('coletado') or 'SIM',
        'data_coleta': brasilia_now().strftime('%d/%m/%Y'),
        'endereco': '',
        'obs_transferencia': payload.get('obs_transferencia') or '',
    }

    try:
        item = save_galpao_estoque_item(normalized_payload)
        action_label = 'registrado'
        return jsonify(
            {
                'ok': True,
                'item': item,
                'message': f'ID {int(item.get("id") or 0)} {action_label} com sucesso na coleta.',
            }
        )
    except Exception as exc:
        return json_error(exc)
