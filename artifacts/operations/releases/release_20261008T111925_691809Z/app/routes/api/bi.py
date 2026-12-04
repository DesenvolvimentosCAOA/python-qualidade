import os
import sqlite3
from datetime import date, datetime

from flask import jsonify, request

from app.routes import bp
from app.routes.sqe.administrativo import registros as sqe_registros
from app.routes.sqe.administrativo import lista_mestra as sqe_lista_mestra
from app.routes.sqe.galpao import entradas as sqe_entradas
from app.routes.sqe.galpao import coleta as sqe_coleta
from app.routes.sqe.galpao import estoque as sqe_estoque
from app.routes.sqe.galpao import saidas as sqe_saidas


BI_TOKEN_ENV = 'QAPP_BI_TOKEN'
_ALL_BRAND_TOKENS = {'', '*', 'all', 'todas', 'todos'}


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


def _serialize_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or '').strip()
    if not text or text == '—':
        return None

    for pattern in ('%d/%m/%Y', '%Y-%m-%d', '%d/%m/%Y %H:%M:%S', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def _aging_days(value):
    parsed = _serialize_date(value)
    if parsed is None:
        return None
    return max((date.today() - parsed).days, 0)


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

    q = sqe_estoque._normalize_text(request.args.get('q'))
    where_clause = ''
    params = []
    if q:
        like = f'%{q}%'
        searchable = (
            'CAST(id AS TEXT)',
            'COALESCE(bqr, "")',
            'COALESCE(part_number, "")',
            'COALESCE(part_name, "")',
            'COALESCE(tipo, "")',
            'COALESCE(coletado, "")',
            'COALESCE(data_coleta, "")',
            'COALESCE(endereco, "")',
            'COALESCE(obs_transferencia, "")',
        )
        where_clause = ' WHERE ' + ' OR '.join(f'{column} LIKE ?' for column in searchable)
        params.extend([like] * len(searchable))

    sqe_estoque.ensure_bd_galpao_estoque_table()
    conn = sqe_estoque._get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT {", ".join(sqe_estoque.LIST_COLUMNS)}
              FROM {sqe_estoque.TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
            ''',
            params,
        )
        items = [dict(row) for row in cur.fetchall() or []]
        status_map = sqe_estoque._build_status_map(cur, [item.get('bqr') for item in items])
        payload = []
        for item in items:
            normalized = sqe_estoque._apply_item_status(item, status_map)
            payload.append(
                {
                    'id': normalized.get('id'),
                    'bqr': normalized.get('bqr') or '',
                    'part_number': normalized.get('part_number') or '',
                    'part_name': normalized.get('part_name') or '',
                    'qtde': normalized.get('qtde'),
                    'tipo': normalized.get('tipo') or '',
                    'coletado': normalized.get('coletado') or '',
                    'data_coleta': normalized.get('data_coleta') or '',
                    'aging_dias': _aging_days(normalized.get('data_coleta')),
                    'endereco': normalized.get('endereco') or '',
                    'obs_transferencia': normalized.get('obs_transferencia') or '',
                    'status': normalized.get('status_registro') or sqe_estoque.STATUS_ATIVO,
                    'status_label': normalized.get('status_label') or 'Ativo',
                    'is_cancelado': bool(normalized.get('is_cancelado')),
                }
            )
        return jsonify(payload)
    finally:
        conn.close()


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
    normalized = str(raw_brand or '').strip().lower()
    if normalized in _ALL_BRAND_TOKENS:
        return list(sqe_lista_mestra.ALLOWED_BRANDS)

    brand = sqe_lista_mestra._resolve_master_brand(raw_brand)
    if not brand:
        raise ValueError('Marca invalida. Use Chery, Changan, Hyundai ou todas.')
    return [brand]


def _serialize_master_row(kind: str, archived: bool, item: dict):
    row = dict(item or {})
    row['lista_tipo'] = kind
    row['arquivo'] = archived
    row['marca'] = row.get('marca') or ''
    return row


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
