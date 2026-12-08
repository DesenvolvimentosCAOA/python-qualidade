from __future__ import annotations

from io import BytesIO
import sqlite3

from flask import jsonify, redirect, render_template, request, session, send_file, url_for
from openpyxl import Workbook

from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now
from app.routes.sqe.registros.cadastro import ensure_cadastro_retr_insp_table
from app.job_carros_model import list_version_tables, resolve_job_row_identity
from .estoque import TABLE_NAME as ESTOQUE_TABLE_NAME, ensure_bd_galpao_estoque_table, next_stock_id
from app.common.text import normalize_text as _normalize_text
from app.schema import schema_sqe_galpao as _schema_sqe_galpao
from app.services.sqe.galpao.entradas import (
    _brand_name_from_prefix,
    _catalog_target_identity,
    _nc_table_from_prefix,
    _normalize_brand_name,
    _normalize_brand_prefix,
    _process_status_lookup,
    _process_version_key,
)
from app.services.sqe.galpao import entradas as _servico
from app.services.sqe.galpao.entradas import (
    TABLE_COLUMNS,
    TABLE_NAME,
)
from app.common.excel import XLSX_MIMETYPE
from app.common.paging import page_slice
from app.services.sqe.galpao import movimentacao
from app.web import json_error
from app.web import logged_username as _get_logged_username


REGISTROS_EXPORT_COLUMNS = TABLE_COLUMNS
ENTRADA_PECA_COLUMNS = (
    'estoque_id',
    'bqrmov',
    'part_number',
    'part_name',
    'qtde',
    'tipo',
    'coletado',
    'colaborador',
    'motivo',
    'data_movimentacao',
)


def _get_conn():
    conn = get_conn('sqe')
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def _get_logged_user_colaborador(username: str | None = None) -> str:
    colaborador = ''
    try:
        uname = (username or _get_logged_username() or '').strip()
        mat = int(uname) if uname.isdigit() else None
        if mat is not None:
            from app.routes.usuarios.bd_usuarios import ensure_schema as _ensure_user_schema, DB_PATH as _USERS_DB

            _ensure_user_schema()
            users_conn = sqlite3.connect(_USERS_DB)
            try:
                cur = users_conn.cursor()
                cur.execute('SELECT Colaborador FROM usuarios WHERE Matricula = ? LIMIT 1', (mat,))
                row = cur.fetchone()
                colaborador = ((row[0] if row else '') or '').strip()
            finally:
                users_conn.close()
        if not colaborador:
            colaborador = uname
    except Exception:
        colaborador = (username or _get_logged_username() or '').strip()
    return colaborador


def ensure_bd_galpao_idmov_table() -> None:
    # DDL em app/schema/schema_sqe_galpao.py
    _schema_sqe_galpao.ensure_galpao_idmov(connect=_get_conn)


def _next_bqrmov(prefix: str, cursor=None) -> str:
    return _servico._next_bqrmov(prefix, cursor, _get_conn=_get_conn)


def _query_catalog_items() -> list[dict]:
    return _servico._query_catalog_items(ensure_cadastro_retr_insp_table=ensure_cadastro_retr_insp_table)


def _resolve_version_table(marca: str, carro: str, versao: str) -> str:
    return _servico._resolve_version_table(marca, carro, versao, _query_catalog_items=_query_catalog_items)


def _query_catalog_parts(marca: str, carro: str, versao: str) -> list[dict]:
    return _servico._query_catalog_parts(
        marca,
        carro,
        versao,
        _resolve_version_table=_resolve_version_table,
        get_conn=get_conn)


def _query_registros(args) -> dict:
    return _servico._query_registros(
        args,
        _get_conn=_get_conn,
        ensure_bd_galpao_idmov_table=ensure_bd_galpao_idmov_table)


def _list_entrada_peca_items(query: str = '') -> list[dict]:
    return _servico._list_entrada_peca_items(
        query,
        ESTOQUE_TABLE_NAME=ESTOQUE_TABLE_NAME,
        _get_conn=_get_conn,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table,
        ensure_bd_galpao_idmov_table=ensure_bd_galpao_idmov_table)


def _query_entrada_peca(args) -> dict:
    return _servico._query_entrada_peca(args, _list_entrada_peca_items=_list_entrada_peca_items)


def _list_cancelamento_items(query: str = '') -> list[dict]:
    return _servico._list_cancelamento_items(
        query,
        ESTOQUE_TABLE_NAME=ESTOQUE_TABLE_NAME,
        _get_conn=_get_conn,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table,
        ensure_bd_galpao_idmov_table=ensure_bd_galpao_idmov_table)


def _query_cancelamento(args) -> dict:
    return _servico._query_cancelamento(args, _list_cancelamento_items=_list_cancelamento_items)


def _export_entrada_peca_workbook(args):
    all_items = _normalize_text(args.get('all')).lower() in {'1', 'true', 'yes', 'on'}
    query = '' if all_items else _normalize_text(args.get('q'))
    items = _list_entrada_peca_items(query)

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Entrada de Peca'
    headers = {
        'estoque_id': 'ID Estoque',
        'bqrmov': 'BQRMOV',
        'part_number': 'Part Number',
        'part_name': 'Part Name',
        'qtde': 'Qtde',
        'tipo': 'Tipo',
        'coletado': 'Coletado',
        'colaborador': 'Colaborador',
        'motivo': 'Motivo',
        'data_movimentacao': 'Data Movimentacao',
    }
    worksheet.append([headers[col] for col in ENTRADA_PECA_COLUMNS])
    for item in items:
        worksheet.append([item.get(col, '') for col in ENTRADA_PECA_COLUMNS])

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    workbook.close()
    return send_file(
        output,
        as_attachment=True,
        download_name='entradas_peca_movimentacao.xlsx',
        mimetype=XLSX_MIMETYPE,
    )


def _export_registros_workbook(args):
    ensure_bd_galpao_idmov_table()
    query = _normalize_text(args.get('q'))

    where_clause = ''
    params: list[object] = []
    if query:
        like = f'%{query}%'
        searchable = (
            'CAST(id AS TEXT)',
            'COALESCE(bqrmov, "")',
            'COALESCE(tipo, "")',
            'COALESCE(part_number, "")',
            'COALESCE(part_name, "")',
            'COALESCE(modelo, "")',
            'COALESCE(predio, "")',
            'COALESCE(motivo, "")',
            'COALESCE(marca, "")',
            'COALESCE(colaborador, "")',
            'COALESCE(data, "")',
        )
        where_clause = ' WHERE ' + ' OR '.join(f'{column} LIKE ?' for column in searchable)
        params.extend([like] * len(searchable))

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT {", ".join(REGISTROS_EXPORT_COLUMNS)}
              FROM {TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
            ''',
            params,
        )
        items = [dict(row) for row in (cur.fetchall() or [])]
    finally:
        conn.close()

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Registros de Entrada'
    headers = {
        'id': 'ID',
        'bqrmov': 'BQRMOV',
        'tipo': 'Tipo',
        'part_number': 'Part Number',
        'part_name': 'Part Name',
        'modelo': 'Modelo',
        'predio': 'Predio',
        'qtd': 'Quantidade',
        'data': 'Data',
        'marca': 'Marca',
        'colaborador': 'Colaborador',
        'motivo': 'Motivo',
    }
    worksheet.append([headers.get(col, col) for col in REGISTROS_EXPORT_COLUMNS])
    for item in items:
        worksheet.append([item.get(col, '') for col in REGISTROS_EXPORT_COLUMNS])

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    workbook.close()
    return send_file(
        output,
        as_attachment=True,
        download_name='entradas_registros.xlsx',
        mimetype=XLSX_MIMETYPE,
    )


def _insert_idmov_into_estoque(cur, bqrmov: str, part_number: str, part_name: str, qtd: int, motivo: str) -> None:
    return _servico._insert_idmov_into_estoque(
        cur,
        bqrmov,
        part_number,
        part_name,
        qtd,
        motivo,
        ESTOQUE_TABLE_NAME=ESTOQUE_TABLE_NAME,
        next_stock_id=next_stock_id)


def _sync_idmov_update_to_estoque(cur, old_bqrmov: str, item: dict) -> int:
    return _servico._sync_idmov_update_to_estoque(
        cur,
        old_bqrmov,
        item,
        ESTOQUE_TABLE_NAME=ESTOQUE_TABLE_NAME,
        _insert_idmov_into_estoque=_insert_idmov_into_estoque)


def _sync_idmov_delete_from_estoque(cur, bqrmov: str) -> int:
    return _servico._sync_idmov_delete_from_estoque(cur, bqrmov, ESTOQUE_TABLE_NAME=ESTOQUE_TABLE_NAME)


def _require_admin_json():
    profile, _perms = get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return json_error('Apenas Administrador pode usar esta ação.', 403)


def _delete_registro(rid: int) -> dict:
    return _servico._delete_registro(
        rid,
        _get_conn=_get_conn,
        _sync_idmov_delete_from_estoque=_sync_idmov_delete_from_estoque,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table,
        ensure_bd_galpao_idmov_table=ensure_bd_galpao_idmov_table)


def _cancelar_id_nao_coletado(rid: int) -> dict:
    ensure_bd_galpao_idmov_table()
    ensure_bd_galpao_estoque_table()
    target_id = int(rid)
    if target_id < 1:
        raise ValueError('ID inválido para cancelamento.')

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT id, bqrmov FROM {TABLE_NAME} WHERE id = ? LIMIT 1', (target_id,))
        row = cur.fetchone()
        if row is None:
            raise ValueError('Registro não encontrado para cancelamento.')

        bqrmov = _normalize_text(row['bqrmov'])
        if not bqrmov:
            raise ValueError('BQRMOV inválido para cancelamento.')

        cur.execute(
            f'''
            SELECT e.id
              FROM {ESTOQUE_TABLE_NAME} e
             WHERE UPPER(COALESCE(TRIM(e.bqr), '')) = UPPER(COALESCE(TRIM(?), ''))
               AND UPPER(COALESCE(TRIM(e.coletado), '')) <> 'SIM'
             LIMIT 1
            ''',
            (bqrmov,),
        )
        if cur.fetchone() is None:
            raise ValueError('Este ID já foi coletado e não pode ser cancelado nesta tela.')
    finally:
        conn.close()

    result = _delete_registro(target_id)
    return {
        **result,
        'bqrmov': bqrmov,
    }


def _update_registro(rid: int, payload: dict) -> dict:
    return _servico._update_registro(
        rid,
        payload,
        _get_conn=_get_conn,
        _sync_idmov_update_to_estoque=_sync_idmov_update_to_estoque,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table,
        ensure_bd_galpao_idmov_table=ensure_bd_galpao_idmov_table)


def _template_context() -> dict:
    initial_mode = _normalize_text(request.args.get('mode')).lower()
    if initial_mode not in {'criar-id', 'entrada-peca', 'registros', 'cancelar'}:
        initial_mode = ''
    profile, _perms = get_profile_and_permissions()
    return {
        'system_name': 'sqe',
        'default_data': brasilia_now().strftime('%d/%m/%Y'),
        'initial_mode': initial_mode,
        'is_admin': bool(profile.get('is_admin')),
    }


@bp.route('/sqe/galpao/entradas')
@login_required
def sq_galpao_entradas():
    ensure_bd_galpao_idmov_table()
    return render_template('sqe/galpao/entradas.html', **_template_context())


@bp.route('/sqe/galpao/entradas/criar-id')
@login_required
def sq_galpao_entradas_criar_id():
    return redirect(url_for('main.sq_galpao_entradas', mode='criar-id'))


@bp.route('/sqe/galpao/entradas/entrada-peca')
@login_required
def sq_galpao_entradas_entrada_peca():
    return redirect(url_for('main.sq_galpao_entradas', mode='entrada-peca'))


@bp.route('/sqe/galpao/entradas/registros')
@login_required
def sq_galpao_entradas_registros():
    return redirect(url_for('main.sq_galpao_entradas', mode='registros'))


@bp.route('/sqe/galpao/entradas/cancelar')
@login_required
def sq_galpao_entradas_cancelar():
    return redirect(url_for('main.sq_galpao_entradas', mode='cancelar'))


@bp.get('/sqe/galpao/entradas/wizard/marcas')
@login_required
def sq_galpao_entradas_wizard_marcas():
    try:
        items = _query_catalog_items() or []
        counts: dict[str, set[str]] = {}
        for item in items:
            marca = item['marca']
            if marca not in counts:
                counts[marca] = set()
            counts[marca].add(item['carro'])
        process_brands, _process_cars, _process_versions = _process_status_lookup()
        marcas = [
            {
                'marca': marca,
                'total': len(counts[marca]),
                'status': (process_brands.get(marca) or {}).get('status', 'producao'),
                'status_label': (process_brands.get(marca) or {}).get('status_label', 'Produção'),
            }
            for marca in sorted(counts.keys())
            if marca in process_brands
        ]
        return jsonify({'ok': True, 'items': marcas})
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/entradas/wizard/carros')
@login_required
def sq_galpao_entradas_wizard_carros():
    marca = _normalize_text(request.args.get('marca'))
    try:
        prefix = _normalize_brand_prefix(marca)
        items = _query_catalog_items() or []
        carros: dict[str, int] = {}
        for item in items:
            if item['marca'] != prefix:
                continue
            carro = item['carro']
            carros[carro] = carros.get(carro, 0) + 1
        _process_brands, process_cars, _process_versions = _process_status_lookup()
        payload = [
            {
                'carro': key,
                'total': carros[key],
                'status': (process_cars.get((prefix, key)) or {}).get('status', 'producao'),
                'status_label': (process_cars.get((prefix, key)) or {}).get('status_label', 'Produção'),
            }
            for key in sorted(carros.keys())
            if (prefix, key) in process_cars
        ]
        return jsonify({'ok': True, 'items': payload})
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/entradas/wizard/veiculos')
@login_required
def sq_galpao_entradas_wizard_veiculos_alias():
    # Alias de compatibilidade para chamadas antigas do frontend.
    return sq_galpao_entradas_wizard_carros()


@bp.get('/sqe/galpao/entradas/wizard/versoes')
@login_required
def sq_galpao_entradas_wizard_versoes():
    marca = _normalize_text(request.args.get('marca'))
    carro = _normalize_text(request.args.get('carro')).upper()
    try:
        prefix = _normalize_brand_prefix(marca)
        if not carro:
            raise ValueError('Carro é obrigatório.')
        items = _query_catalog_items() or []
        versoes: dict[str, dict] = {}
        for item in items:
            if item['marca'] != prefix:
                continue
            if item['carro'] != carro:
                continue
            versao = item['versao']
            version_entry = versoes.setdefault(versao, {'total': 0, 'table': item['table']})
            version_entry['total'] += 1
        _process_brands, _process_cars, process_versions = _process_status_lookup()
        payload = []
        for key in sorted(versoes.keys()):
            version_entry = versoes[key]
            process_version = process_versions.get((prefix, carro, _process_version_key(key)))
            if process_version is None:
                process_version = process_versions.get((prefix, carro, _normalize_text(version_entry.get('table')).lower()))
            if process_version is None:
                continue
            payload.append(
                {
                    'versao': key,
                    'total': version_entry['total'],
                    'status': process_version.get('status', 'producao'),
                    'status_label': process_version.get('status_label', 'Produção'),
                }
            )
        return jsonify({'ok': True, 'items': payload})
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/entradas/wizard/pecas')
@login_required
def sq_galpao_entradas_wizard_pecas():
    marca = _normalize_text(request.args.get('marca'))
    carro = _normalize_text(request.args.get('carro'))
    versao = _normalize_text(request.args.get('versao'))
    query = _normalize_text(request.args.get('q'))
    page = max(int(request.args.get('page') or 1), 1)
    per_page = max(min(int(request.args.get('per_page') or 20), 200), 1)
    try:
        parts = movimentacao.filtrar_pecas(_query_catalog_parts(marca, carro, versao), query)
        return jsonify({'ok': True, **page_slice(parts, page, per_page)})
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/entradas/idmov/create')
@login_required
def sq_galpao_entradas_idmov_create():
    """Cria um ID de movimento (regra em app/services/sqe/galpao/movimentacao.py)."""
    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        data = movimentacao.validar(payload, prefixo_da_marca=_normalize_brand_prefix)
        created_by = _normalize_text(session.get('username'))
        record = movimentacao.montar_registro(
            data, colaborador=_get_logged_user_colaborador(created_by) or 'SEM_USUARIO',
            nome_da_marca=_brand_name_from_prefix)
        ensure_bd_galpao_idmov_table()
        ensure_bd_galpao_estoque_table()
        bqrmov, saved = movimentacao.gravar(
            record, data['prefixo'], connect=_get_conn, tabela=TABLE_NAME, colunas=TABLE_COLUMNS,
            proximo_bqr=_next_bqrmov, inserir_no_estoque=_insert_idmov_into_estoque)
        return jsonify({'ok': True, 'item': saved, 'message': f'ID de movimento {bqrmov} criado com sucesso.'})
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/entradas/registros/data')
@login_required
def sq_galpao_entradas_registros_data():
    try:
        return jsonify({'ok': True, **_query_registros(request.args)})
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/entradas/registros/export')
@login_required
def sq_galpao_entradas_registros_export():
    try:
        return _export_registros_workbook(request.args)
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/entradas/registros/<int:rid>/delete')
@login_required
def sq_galpao_entradas_registros_delete(rid: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    try:
        return jsonify(_delete_registro(rid))
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/entradas/registros/<int:rid>/update')
@login_required
def sq_galpao_entradas_registros_update(rid: int):
    guard = _require_admin_json()
    if guard is not None:
        return guard
    payload = request.get_json(silent=True) or request.form.to_dict()
    try:
        result = _update_registro(rid, payload)
        return jsonify({
            **result,
            'message': 'Registro atualizado com sucesso e sincronizado com estoque.',
        })
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/entradas/entrada-peca/data')
@login_required
def sq_galpao_entradas_entrada_peca_data():
    try:
        return jsonify({'ok': True, **_query_entrada_peca(request.args)})
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/entradas/entrada-peca/export')
@login_required
def sq_galpao_entradas_entrada_peca_export():
    try:
        return _export_entrada_peca_workbook(request.args)
    except Exception as exc:
        return json_error(exc)


@bp.get('/sqe/galpao/entradas/cancelamento/data')
@login_required
def sq_galpao_entradas_cancelamento_data():
    try:
        return jsonify({'ok': True, **_query_cancelamento(request.args)})
    except Exception as exc:
        return json_error(exc)


@bp.post('/sqe/galpao/entradas/cancelamento/<int:rid>/cancelar')
@login_required
def sq_galpao_entradas_cancelamento_cancelar(rid: int):
    try:
        result = _cancelar_id_nao_coletado(rid)
        return jsonify({
            **result,
            'message': f'ID {result.get("bqrmov") or rid} cancelado com sucesso.',
        })
    except Exception as exc:
        return json_error(exc)
