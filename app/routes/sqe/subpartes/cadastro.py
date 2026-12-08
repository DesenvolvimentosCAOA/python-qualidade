"""SQE > Sub-Partes: cadastro.

Parte do pacote app.routes.sqe.subpartes (dividido do antigo subpartes.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.job_carros_model import list_version_tables
from flask import jsonify, redirect, request, send_file, url_for
from .base import BRAND_LABELS, TABELA_SUBPARTES, _brand_key_from_any, _build_table_name, _context, _friendly_model, _friendly_version, _get_conn, _next_sequential_sub_number, _normalize_brand_key, _normalize_text, _parse_version_table, _resolve_component_photo_path, _safe_token, _save_photo_file, ensure_bd_subpartes_tables
from app.services.sqe.subpartes import cadastro as _servico_cadastro
from app.web import responder

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


@bp.get('/sqe/sub-partes')
@login_required
def sq_subpartes_index():
    ensure_bd_subpartes_tables()
    return redirect(url_for('main.sq_subpartes_cadastro'))


@bp.get('/sqe/sub-partes/foto')
@login_required
def sq_subpartes_foto():
    brand_key = _brand_key_from_any(request.args.get('marca'))
    sub_number = _normalize_text(request.args.get('sub_number'))
    if not brand_key or not sub_number:
        return ('', 404)

    target_path = _resolve_component_photo_path(brand_key, sub_number)
    if target_path is None:
        return ('', 404)
    return send_file(str(target_path))


@bp.get('/sqe/sub-partes/cadastro')
@login_required
def sq_subpartes_cadastro():
    return _pkg.render_template('sqe/subpartes/cadastro.html', **_context('Cadastro'))


@bp.get('/sqe/sub-partes/cadastro/modelos')
@login_required
def sq_subpartes_cadastro_modelos():
    ensure_bd_subpartes_tables()
    brand_key = _normalize_brand_key(request.args.get('marca'))
    if not brand_key:
        return jsonify({'ok': False, 'error': 'Marca inválida.'}), 400

    process_brands = {
        str(item.get('key') or '').strip().lower(): item
        for item in (_pkg.get_job_process_availability().get('brands') or [])
    }
    car_statuses = {
        str(car.get('key') or '').strip().lower(): car
        for car in ((process_brands.get(brand_key) or {}).get('cars') or [])
        if car.get('enabled')
    }
    models = {}
    for table_name in list_version_tables():
        parsed = _parse_version_table(table_name)
        if not parsed:
            continue
        brand, model, _version = parsed
        if brand != brand_key:
            continue
        models[model] = _friendly_model(model)

    items = [
        {
            'key': model_key,
            'label': label,
            'status': (car_statuses.get(model_key) or {}).get('status', 'producao'),
            'status_label': (car_statuses.get(model_key) or {}).get('status_label', 'Produção'),
        }
        for model_key, label in sorted(models.items(), key=lambda item: item[1].lower())
    ]
    return jsonify({'ok': True, 'items': items})


@bp.get('/sqe/sub-partes/cadastro/versoes')
@login_required
def sq_subpartes_cadastro_versoes():
    ensure_bd_subpartes_tables()
    brand_key = _normalize_brand_key(request.args.get('marca'))
    model_key = _normalize_text(request.args.get('modelo')).lower().replace(' ', '')
    if not brand_key or not model_key:
        return jsonify({'ok': False, 'error': 'Parâmetros inválidos.'}), 400

    version_process = {
        str(version.get('table_name') or ''): version
        for brand in (_pkg.get_job_process_availability().get('brands') or [])
        for car in (brand.get('cars') or [])
        for version in (car.get('versions') or [])
    }
    versions = {}
    for table_name in list_version_tables():
        parsed = _parse_version_table(table_name)
        if not parsed:
            continue
        brand, model, version = parsed
        if brand != brand_key or model != model_key:
            continue
        versions[version] = {
            'label': _friendly_version(version),
            'process': version_process.get(table_name) or {},
        }

    items = [
        {
            'key': version_key,
            'label': data['label'],
            'status': data['process'].get('status', 'producao'),
            'status_label': data['process'].get('status_label', 'Produção'),
        }
        for version_key, data in sorted(versions.items(), key=lambda item: item[1]['label'].lower())
    ]
    return jsonify({'ok': True, 'items': items})


@bp.get('/sqe/sub-partes/cadastro/pecas')
@login_required
def sq_subpartes_cadastro_pecas():
    corpo, status = _servico_cadastro.cadastro_pecas(
        args=request.args,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)


@bp.post('/sqe/sub-partes/cadastro/salvar')
@login_required
def sq_subpartes_cadastro_salvar():
    corpo, status = _servico_cadastro.cadastro_salvar(
        files=request.files,
        form=request.form,
        _get_conn=_get_conn,
        _save_photo_file=_save_photo_file,
        ensure_bd_subpartes_tables=ensure_bd_subpartes_tables)
    return responder(corpo, status)
