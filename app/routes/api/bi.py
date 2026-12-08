import os
import sqlite3
from datetime import date

from flask import jsonify, request

from app.routes import bp
from app.web import responder
from app.routes.sqe.administrativo import registros as sqe_registros
from app.routes.sqe.administrativo import lista_mestra as sqe_lista_mestra
from app.routes.sqe.galpao import entradas as sqe_entradas
from app.routes.sqe.galpao import coleta as sqe_coleta
from app.routes.sqe.galpao import estoque as sqe_estoque
from app.routes.sqe.galpao import saidas as sqe_saidas
from app.services.api.bi import _aging_days, _serialize_master_row
from app.services.api import bi as _servico
from app.services.api.bi import (
    _ALL_BRAND_TOKENS,
)


BI_TOKEN_ENV = 'QAPP_BI_TOKEN'
def _guard_bi_access():
    expected = (os.environ.get(BI_TOKEN_ENV) or '').strip()
    if not expected:
        return None

    provided = (
        request.args.get('token')
        or request.headers.get('X-QAPP-BI-Token')
        or request.headers.get('Authorization', '').removeprefix('Bearer ').strip()
    )
    if str(provided or '').strip() == expected:
        return None

    return jsonify(
        {
            'ok': False,
            'error': 'Token invalido para a API de BI.',
            'hint': f'Informe ?token=... ou o header X-QAPP-BI-Token. Variavel usada: {BI_TOKEN_ENV}',
        }
    ), 401


def _current_token_query():
    token = str(request.args.get('token') or '').strip()
    return f'?token={token}' if token else ''


@bp.get('/api/bi')
def api_bi_index():
    guard = _guard_bi_access()
    if guard is not None:
        return guard

    suffix = _current_token_query()
    return jsonify(
        {
            'ok': True,
            'description': 'Endpoints JSON prontos para uso no Power BI.',
            'auth': {
                'token_required': bool((os.environ.get(BI_TOKEN_ENV) or '').strip()),
                'token_env': BI_TOKEN_ENV,
            },
            'links': {
                'sqe_galpao_estoque': f'/api/bi/sqe/galpao/estoque{suffix}',
                'sqe_galpao_entradas': f'/api/bi/sqe/galpao/entradas{suffix}',
                'sqe_galpao_entradas_historico': f'/api/bi/sqe/galpao/entradas-historico{suffix}',
                'sqe_galpao_saidas': f'/api/bi/sqe/galpao/saidas{suffix}',
                'sqe_administrativo_registros': f'/api/bi/sqe/administrativo/registros{suffix}',
                'sqe_lista_mestra_reposicao': f'/api/bi/sqe/administrativo/lista-mestra/reposicao{suffix}',
                'sqe_lista_mestra_melhoria': f'/api/bi/sqe/administrativo/lista-mestra/melhoria{suffix}',
                'sqe_lista_mestra_reposicao_arquivo': f'/api/bi/sqe/administrativo/lista-mestra/reposicao?arquivo=1{("&token=" + request.args.get("token")) if request.args.get("token") else ""}',
                'sqe_lista_mestra_melhoria_arquivo': f'/api/bi/sqe/administrativo/lista-mestra/melhoria?arquivo=1{("&token=" + request.args.get("token")) if request.args.get("token") else ""}',
            },
            'params': {
                'estoque': ['q'],
                'entradas': ['q', 'marca'],
                'entradas_historico': ['q', 'situacao'],
                'saidas': ['q', 'tipo_saida'],
                'registros': ['q', 'tipo', 'marca', 'colaborador', 'status', 'date_from', 'date_to', 'arquivo'],
                'lista_mestra': ['marca', 'arquivo'],
            },
        }
    )


@bp.get('/api/bi/sqe/galpao/estoque')
def api_bi_sqe_galpao_estoque():
    guard = _guard_bi_access()
    if guard is not None:
        return guard

    return responder(*_servico.estoque_galpao(
        request.args, garantir_tabela=sqe_estoque.ensure_bd_galpao_estoque_table, get_conn=sqe_estoque._get_conn))


def _query_flat_bi_table(conn, table_name: str, columns: tuple[str, ...], search_columns: tuple[str, ...], *, exact_filters=None):
    where = []
    params = []
    query = str(request.args.get('q') or '').strip()
    if query:
        like = f'%{query}%'
        where.append('(' + ' OR '.join(f'COALESCE(CAST("{column}" AS TEXT), "") LIKE ?' for column in search_columns) + ')')
        params.extend([like] * len(search_columns))

    for argument, column in (exact_filters or {}).items():
        value = str(request.args.get(argument) or '').strip()
        if value:
            where.append(f'UPPER(COALESCE(TRIM("{column}"), "")) = UPPER(?)')
            params.append(value)

    where_sql = f' WHERE {" AND ".join(where)}' if where else ''
    cur = conn.cursor()
    cur.execute(
        f'SELECT {", ".join(f"\"{column}\"" for column in columns)} '
        f'FROM "{table_name}"{where_sql} ORDER BY id DESC',
        params,
    )
    return [dict(row) for row in (cur.fetchall() or [])]


@bp.get('/api/bi/sqe/galpao/entradas')
def api_bi_sqe_galpao_entradas():
    guard = _guard_bi_access()
    if guard is not None:
        return guard

    sqe_entradas.ensure_bd_galpao_idmov_table()
    conn = sqe_entradas._get_conn()
    try:
        return jsonify(
            _query_flat_bi_table(
                conn,
                sqe_entradas.TABLE_NAME,
                sqe_entradas.TABLE_COLUMNS,
                sqe_entradas.TABLE_COLUMNS,
                exact_filters={'marca': 'marca'},
            )
        )
    finally:
        conn.close()


@bp.get('/api/bi/sqe/galpao/entradas-historico')
def api_bi_sqe_galpao_entradas_historico():
    guard = _guard_bi_access()
    if guard is not None:
        return guard
    try:
        return jsonify(sqe_coleta._query_entradas_historico(request.args, paginate=False)['items'])
    except sqlite3.Error:
        return jsonify({'ok': False, 'error': 'Não foi possível consultar o histórico de entradas.'}), 500


@bp.get('/api/bi/sqe/galpao/saidas')
def api_bi_sqe_galpao_saidas():
    guard = _guard_bi_access()
    if guard is not None:
        return guard

    sqe_saidas.ensure_bd_galpao_saidas_table()
    conn = sqe_saidas._get_conn()
    try:
        return jsonify(
            _query_flat_bi_table(
                conn,
                sqe_saidas.SAIDAS_TABLE_NAME,
                sqe_saidas.SAIDAS_LIST_COLUMNS,
                sqe_saidas.SAIDAS_LIST_COLUMNS,
                exact_filters={'tipo_saida': 'tipo_saida'},
            )
        )
    finally:
        conn.close()


@bp.get('/api/bi/sqe/administrativo/registros')
def api_bi_sqe_administrativo_registros():
    guard = _guard_bi_access()
    if guard is not None:
        return guard

    archived = str(request.args.get('arquivo') or '').strip().lower() in {'1', 'true', 'sim', 'yes'}
    table_name = 'id_ckd_arquivo' if archived else 'id_ckd'
    payload = sqe_registros._query_table_rows(table_name, request.args, include_pagination=False)
    return jsonify([
        {**dict(item), 'arquivo': archived}
        for item in (payload.get('items') or [])
    ])


def _resolve_bi_brand_filter(raw_brand: str):
    return _servico._resolve_bi_brand_filter(raw_brand, sqe_lista_mestra=sqe_lista_mestra)


@bp.get('/api/bi/sqe/administrativo/lista-mestra/<string:kind>')
def api_bi_sqe_lista_mestra(kind: str):
    guard = _guard_bi_access()
    if guard is not None:
        return guard

    try:
        normalized_kind = sqe_lista_mestra._normalize_kind(kind)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    archived = str(request.args.get('arquivo') or '').strip().lower() in {'1', 'true', 'sim', 'yes'}
    raw_brand = request.args.get('marca') or ''
    try:
        brands = _resolve_bi_brand_filter(raw_brand)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    sqe_lista_mestra._ensure_master_table(normalized_kind)
    items = []
    for brand in brands:
        brand_rows = sqe_lista_mestra._list_master_rows(normalized_kind, brand, archived=archived)
        items.extend(_serialize_master_row(normalized_kind, archived, row) for row in brand_rows)

    return jsonify(items)
