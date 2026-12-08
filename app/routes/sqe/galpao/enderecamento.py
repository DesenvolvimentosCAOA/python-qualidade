from __future__ import annotations

from flask import jsonify, redirect, render_template, request, url_for

from app.db_sqlite import get_conn
from app.routes import bp, login_required
from .estoque import TABLE_NAME as ESTOQUE_TABLE_NAME, ensure_bd_galpao_estoque_table
from app.common.text import normalize_text as _normalize_text
from app.services.sqe.galpao import enderecamento as _servico
from app.services.sqe.galpao.enderecamento import (
    LIST_COLUMNS,
)
from app.web import json_error


def _get_conn():
    conn = get_conn('sqe')
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def _first_value(value: object) -> object:
    if isinstance(value, (list, tuple)):
        return value[0] if value else None
    return value


def _base_template_context() -> dict:
    initial_mode = _normalize_text(request.args.get('mode')).lower()
    if initial_mode not in {'unico', 'multiplo', 'reunico', 'remultiplo'}:
        initial_mode = ''
    return {
        'system_name': 'sqe',
        'initial_mode': initial_mode,
    }


def _query_items(args, reenderecar: bool = False) -> dict:
    return _servico._query_items(
        args,
        reenderecar,
        ESTOQUE_TABLE_NAME=ESTOQUE_TABLE_NAME,
        _get_conn=_get_conn,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table)


def _query_pendentes(args) -> dict:
    return _query_items(args, reenderecar=False)


def _query_reenderecaveis(args) -> dict:
    return _query_items(args, reenderecar=True)


def _apply_endereco(ids: list[int], endereco: str, allow_readdress: bool = False) -> int:
    return _servico._apply_endereco(
        ids,
        endereco,
        allow_readdress,
        ESTOQUE_TABLE_NAME=ESTOQUE_TABLE_NAME,
        _get_conn=_get_conn,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table)


@bp.route('/sqe/galpao/enderecamento')
@login_required
def sq_galpao_enderecamento():
    ensure_bd_galpao_estoque_table()
    return render_template('sqe/galpao/enderecamento.html', **_base_template_context())


@bp.route('/sqe/galpao/enderecamento/unico')
@login_required
def sq_galpao_enderecamento_unico():
    return redirect(url_for('main.sq_galpao_enderecamento', mode='unico'))


@bp.route('/sqe/galpao/enderecamento/multiplo')
@login_required
def sq_galpao_enderecamento_multiplo():
    return redirect(url_for('main.sq_galpao_enderecamento', mode='multiplo'))


@bp.route('/sqe/galpao/enderecamento/reenderecar-unico')
@login_required
def sq_galpao_enderecamento_reenderecar_unico():
    return redirect(url_for('main.sq_galpao_enderecamento', mode='reunico'))


@bp.route('/sqe/galpao/enderecamento/reenderecar-multiplo')
@login_required
def sq_galpao_enderecamento_reenderecar_multiplo():
    return redirect(url_for('main.sq_galpao_enderecamento', mode='remultiplo'))


@bp.get('/sqe/galpao/enderecamento/pendentes')
@login_required
def sq_galpao_enderecamento_pendentes():
    try:
        return jsonify({'ok': True, **_query_pendentes(request.args)})
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/enderecamento/reenderecaveis')
@login_required
def sq_galpao_enderecamento_reenderecaveis():
    try:
        return jsonify({'ok': True, **_query_reenderecaveis(request.args)})
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/enderecamento/save')
@login_required
def sq_galpao_enderecamento_save():
    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        rid = int(payload.get('id') or 0)
        updated = _apply_endereco([rid], _first_value(payload.get('endereco')), allow_readdress=False)
        return jsonify({'ok': True, 'updated': updated, 'message': 'Endereço salvo com sucesso.'})
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/enderecamento/save-bulk')
@login_required
def sq_galpao_enderecamento_save_bulk():
    payload = request.get_json(silent=True) or request.form.to_dict(flat=False)
    raw_ids = payload.get('ids') or []
    if not isinstance(raw_ids, list):
        raw_ids = [raw_ids]
    try:
        normalized_ids = []
        seen: set[int] = set()
        for value in raw_ids:
            rid = int(value)
            if rid < 1 or rid in seen:
                continue
            seen.add(rid)
            normalized_ids.append(rid)
        updated = _apply_endereco(normalized_ids, _first_value(payload.get('endereco')), allow_readdress=False)
        return jsonify({'ok': True, 'updated': updated, 'message': f'{updated} item(ns) endereçado(s) com sucesso.'})
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/enderecamento/reenderecar')
@login_required
def sq_galpao_enderecamento_reenderecar():
    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        rid = int(payload.get('id') or 0)
        updated = _apply_endereco([rid], _first_value(payload.get('endereco')), allow_readdress=True)
        return jsonify({'ok': True, 'updated': updated, 'message': 'Reendereçamento salvo com sucesso.'})
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/enderecamento/reenderecar-bulk')
@login_required
def sq_galpao_enderecamento_reenderecar_bulk():
    payload = request.get_json(silent=True) or request.form.to_dict(flat=False)
    raw_ids = payload.get('ids') or []
    if not isinstance(raw_ids, list):
        raw_ids = [raw_ids]
    try:
        normalized_ids = []
        seen: set[int] = set()
        for value in raw_ids:
            rid = int(value)
            if rid < 1 or rid in seen:
                continue
            seen.add(rid)
            normalized_ids.append(rid)
        updated = _apply_endereco(normalized_ids, _first_value(payload.get('endereco')), allow_readdress=True)
        return jsonify({'ok': True, 'updated': updated, 'message': f'{updated} item(ns) reendereçado(s) com sucesso.'})
    except Exception as exc:
        return json_error(exc)
