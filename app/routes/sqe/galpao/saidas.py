from __future__ import annotations

from flask import jsonify, redirect, render_template, request, url_for

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now

from .estoque import TABLE_NAME as ESTOQUE_TABLE_NAME, ensure_bd_galpao_estoque_table


SAIDAS_TABLE_NAME = 'bd_galpao_saidas'
# id = chave do registro de saída; id_estoque = ID da linha do estoque que saiu.
# Normalmente são iguais; diferem só quando o ID da linha já tinha sido usado por outra saída.
SAIDAS_LIST_COLUMNS = (
    'id',
    'id_estoque',
    'bqr',
    'part_number',
    'part_name',
    'qtde',
    'tipo_saida',
    'obs',
    'data_saida',
    'endereco',
)
TIPO_SAIDA_OPTIONS = (
    'Descarte',
    'Devolução Processo',
    'Reparo',
    'Baixa Sistemica',
    'Retorno Fornecedor',
    'Cancelamento',
)
TIPO_SAIDA_OPTION_MAP = {option.upper(): option for option in TIPO_SAIDA_OPTIONS}


def _get_conn():
    conn = get_conn('sqe')
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def _normalize_text(value: object) -> str:
    if value is None:
        return ''
    text = str(value).strip()
    if text.lower() == 'none':
        return ''
    return text


def _row_value(row, key: str, default=''):
    try:
        value = row[key]
    except (KeyError, IndexError):
        return default
    return default if value is None else value


def _base_template_context() -> dict:
    initial_mode = _normalize_text(request.args.get('mode')).lower()
    if initial_mode not in {'registrar', 'ver'}:
        initial_mode = ''
    return {
        'system_name': 'sqe',
        'tipo_saida_options': TIPO_SAIDA_OPTIONS,
        'initial_mode': initial_mode,
        'can_return': _can_return_to_stock(),
    }


def _can_return_to_stock():
    profile, perms = get_profile_and_permissions()
    return user_can_access(profile, perms, 'sqe', 'Galpão', 'Saídas', False)


def _require_return_access_json():
    if _can_return_to_stock():
        return None
    return jsonify({'ok': False, 'error': 'Você não possui acesso à página de Saídas.'}), 403


def ensure_bd_galpao_saidas_table() -> None:
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            CREATE TABLE IF NOT EXISTS {SAIDAS_TABLE_NAME} (
                id INTEGER PRIMARY KEY,
                bqr TEXT,
                part_number TEXT,
                part_name TEXT,
                qtde INTEGER,
                tipo_saida TEXT,
                obs TEXT,
                data_saida TEXT,
                endereco TEXT
            )
            '''
        )
        cur.execute(f'PRAGMA table_info({SAIDAS_TABLE_NAME})')
        existing = {row[1] for row in cur.fetchall()}
        columns = {
            'bqr': 'TEXT',
            'part_number': 'TEXT',
            'part_name': 'TEXT',
            'qtde': 'INTEGER',
            'tipo_saida': 'TEXT',
            'obs': 'TEXT',
            'data_saida': 'TEXT',
            'endereco': 'TEXT',
            'estoque_tipo': 'TEXT',
            'estoque_coletado': 'TEXT',
            'estoque_data_coleta': 'TEXT',
            'estoque_obs_transferencia': 'TEXT',
            'id_estoque': 'INTEGER',
        }
        for column_name, column_type in columns.items():
            if column_name not in existing:
                cur.execute(f'ALTER TABLE {SAIDAS_TABLE_NAME} ADD COLUMN {column_name} {column_type}')
        # Até esta coluna existir, a chave da saída era o próprio ID da linha do estoque.
        cur.execute(f'UPDATE {SAIDAS_TABLE_NAME} SET id_estoque = id WHERE id_estoque IS NULL')
        cur.execute(f'CREATE INDEX IF NOT EXISTS idx_{SAIDAS_TABLE_NAME}_id_estoque ON {SAIDAS_TABLE_NAME}(id_estoque)')
        conn.commit()
    finally:
        conn.close()


def _query_stock_ids(args) -> dict:
    ensure_bd_galpao_estoque_table()
    page = max(int(args.get('page') or 1), 1)
    per_page = max(min(int(args.get('per_page') or 20), 200), 1)
    q = _normalize_text(args.get('q'))
    where_clause = ''
    params: list[object] = []
    if q:
        like = f'%{q}%'
        searchable = (
            'CAST(id AS TEXT)',
            'COALESCE(bqr, "")',
            'COALESCE(part_number, "")',
            'COALESCE(part_name, "")',
            'COALESCE(endereco, "")',
        )
        where_clause = ' WHERE ' + ' OR '.join(f'{column} LIKE ?' for column in searchable)
        params.extend([like] * len(searchable))

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) FROM {ESTOQUE_TABLE_NAME}{where_clause}', params)
        total = int(cur.fetchone()[0] or 0)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT
                id, bqr, part_number, part_name, qtde, endereco,
                tipo, coletado, data_coleta, obs_transferencia
              FROM {ESTOQUE_TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        return {
            'items': [dict(row) for row in cur.fetchall()],
            'page': page,
            'per_page': per_page,
            'total': total,
            'pages': max((total + per_page - 1) // per_page, 1),
        }
    finally:
        conn.close()


def _query_saidas(args) -> dict:
    ensure_bd_galpao_saidas_table()
    page = max(int(args.get('page') or 1), 1)
    per_page = max(min(int(args.get('per_page') or 20), 200), 1)
    q = _normalize_text(args.get('q'))
    tipo = TIPO_SAIDA_OPTION_MAP.get(_normalize_text(args.get('tipo')).upper(), '')
    conditions: list[str] = []
    params: list[object] = []
    if q:
        like = f'%{q}%'
        searchable = (
            'CAST(COALESCE(id_estoque, id) AS TEXT)',
            'COALESCE(bqr, "")',
            'COALESCE(part_number, "")',
            'COALESCE(part_name, "")',
            'COALESCE(tipo_saida, "")',
            'COALESCE(obs, "")',
            'COALESCE(data_saida, "")',
            'COALESCE(endereco, "")',
        )
        conditions.append('(' + ' OR '.join(f'{column} LIKE ?' for column in searchable) + ')')
        params.extend([like] * len(searchable))
    if tipo:
        conditions.append('UPPER(TRIM(COALESCE(tipo_saida, ""))) = ?')
        params.append(tipo.upper())
    where_clause = f' WHERE {" AND ".join(conditions)}' if conditions else ''

    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) FROM {SAIDAS_TABLE_NAME}{where_clause}', params)
        total = int(cur.fetchone()[0] or 0)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            SELECT {", ".join(SAIDAS_LIST_COLUMNS)}
              FROM {SAIDAS_TABLE_NAME}
              {where_clause}
             ORDER BY id DESC
             LIMIT ? OFFSET ?
            ''',
            [*params, per_page, offset],
        )
        items = [dict(row) for row in cur.fetchall()]
        for item in items:
            item['id_estoque'] = item.get('id_estoque') or item['id']
        return {
            'items': items,
            'tipo': tipo,
            'page': page,
            'per_page': per_page,
            'total': total,
            'pages': max((total + per_page - 1) // per_page, 1),
        }
    finally:
        conn.close()


def _register_saidas(ids: list[int], tipo_saida: str, obs: str) -> dict:
    ensure_bd_galpao_estoque_table()
    ensure_bd_galpao_saidas_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        # Trava de escrita antes de ler: duas confirmações simultâneas não registram a mesma linha.
        cur.execute('BEGIN IMMEDIATE')
        placeholders = ','.join(['?'] * len(ids))
        cur.execute(
            f'''
            SELECT
                id, bqr, part_number, part_name, qtde, endereco,
                tipo, coletado, data_coleta, obs_transferencia
              FROM {ESTOQUE_TABLE_NAME}
             WHERE id IN ({placeholders})
             ORDER BY id ASC
            ''',
            ids,
        )
        rows = cur.fetchall()
        found_ids = {int(row['id']) for row in rows}
        missing = [row_id for row_id in ids if row_id not in found_ids]
        if missing:
            raise ValueError(
                'Estes IDs não estão mais no estoque (saída já registrada ou linha removida): '
                f'{", ".join(str(value) for value in missing)}. Atualize a lista.'
            )

        # A saída é da linha do estoque (ID da linha), não do BQR. Se o número da linha já foi
        # usado por uma saída antiga de outra peça, o registro de saída recebe uma chave nova e
        # guarda o ID da linha em id_estoque.
        cur.execute(f'SELECT id FROM {SAIDAS_TABLE_NAME} WHERE id IN ({placeholders})', ids)
        taken_keys = {int(row['id']) for row in cur.fetchall()}
        next_key = None
        if taken_keys:
            cur.execute(
                f'SELECT MAX(COALESCE((SELECT MAX(id) FROM {SAIDAS_TABLE_NAME}), 0), '
                f'COALESCE((SELECT MAX(id) FROM {ESTOQUE_TABLE_NAME}), 0)) + 1'
            )
            next_key = int(cur.fetchone()[0])

        data_saida = brasilia_now().strftime('%d/%m/%Y %H:%M')
        for row in rows:
            stock_id = int(row['id'])
            saida_key = stock_id
            if stock_id in taken_keys:
                saida_key = next_key
                next_key += 1
            cur.execute(
                f'''
                INSERT INTO {SAIDAS_TABLE_NAME} (
                    id, id_estoque, bqr, part_number, part_name, qtde, tipo_saida, obs, data_saida, endereco,
                    estoque_tipo, estoque_coletado, estoque_data_coleta, estoque_obs_transferencia
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                (
                    saida_key,
                    stock_id,
                    row['bqr'] or '',
                    row['part_number'] or '',
                    row['part_name'] or '',
                    row['qtde'],
                    tipo_saida,
                    obs,
                    data_saida,
                    row['endereco'] or '',
                    _row_value(row, 'tipo'),
                    _row_value(row, 'coletado'),
                    _row_value(row, 'data_coleta'),
                    _row_value(row, 'obs_transferencia'),
                ),
            )

        cur.execute(f'DELETE FROM {ESTOQUE_TABLE_NAME} WHERE id IN ({placeholders})', ids)
        conn.commit()
        return {
            'registered_count': len(rows),
            'data_saida': data_saida,
            'ids': [int(row['id']) for row in rows],
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _return_saida_to_stock(saida_id: int) -> dict:
    ensure_bd_galpao_estoque_table()
    ensure_bd_galpao_saidas_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        cur.execute(
            f'''
            SELECT
                id, COALESCE(id_estoque, id) AS id_estoque, bqr, part_number, part_name, qtde, endereco,
                estoque_tipo, estoque_coletado, estoque_data_coleta, estoque_obs_transferencia
              FROM {SAIDAS_TABLE_NAME}
             WHERE id = ?
             LIMIT 1
            ''',
            (saida_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise ValueError('Registro de saída não encontrado.')
        stock_id = int(row['id_estoque'])

        cur.execute(f'SELECT 1 FROM {ESTOQUE_TABLE_NAME} WHERE id = ? LIMIT 1', (stock_id,))
        if cur.fetchone() is not None:
            raise ValueError(f'O ID {stock_id} já está em uso no estoque por outra linha; o retorno não foi feito.')

        cur.execute(
            f'''
            INSERT INTO {ESTOQUE_TABLE_NAME} (
                id, bqr, part_number, part_name, qtde, tipo,
                coletado, data_coleta, endereco, obs_transferencia
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                stock_id,
                row['bqr'] or '',
                row['part_number'] or '',
                row['part_name'] or '',
                row['qtde'],
                row['estoque_tipo'] or 'RETORNO DE SAIDA',
                row['estoque_coletado'] or 'SIM',
                row['estoque_data_coleta'] or '',
                row['endereco'] or '',
                row['estoque_obs_transferencia'] or '',
            ),
        )
        cur.execute(f'DELETE FROM {SAIDAS_TABLE_NAME} WHERE id = ?', (saida_id,))
        if int(cur.rowcount or 0) != 1:
            raise ValueError('Não foi possível concluir o retorno da saída.')
        conn.commit()
        return {
            'id': stock_id,
            'saida_id': int(row['id']),
            'bqr': row['bqr'] or '',
            'part_number': row['part_number'] or '',
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@bp.route('/sqe/galpao/saidas')
@login_required
def sq_galpao_saidas():
    ensure_bd_galpao_estoque_table()
    ensure_bd_galpao_saidas_table()
    return render_template('sqe/galpao/saidas.html', **_base_template_context())


@bp.route('/sqe/galpao/saidas/registrar')
@login_required
def sq_galpao_saidas_registrar():
    return redirect(url_for('main.sq_galpao_saidas', mode='registrar'))


@bp.route('/sqe/galpao/saidas/ver')
@login_required
def sq_galpao_saidas_ver():
    return redirect(url_for('main.sq_galpao_saidas', mode='ver'))


@bp.get('/sqe/galpao/saidas/estoque-ids')
@login_required
def sq_galpao_saidas_estoque_ids():
    return jsonify({'ok': True, **_query_stock_ids(request.args)})


@bp.post('/sqe/galpao/saidas/register')
@login_required
def sq_galpao_saidas_register():
    payload = request.get_json(silent=True) or {}
    raw_ids = payload.get('ids') or []
    tipo_saida_key = _normalize_text(payload.get('tipo_saida')).upper()
    obs = _normalize_text(payload.get('obs'))

    if not isinstance(raw_ids, list) or not raw_ids:
        return jsonify({'ok': False, 'error': 'Selecione ao menos um ID para registrar a saída.'}), 400

    ids: list[int] = []
    for value in raw_ids:
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return jsonify({'ok': False, 'error': 'A lista de IDs contém valores inválidos.'}), 400
        if parsed < 1:
            return jsonify({'ok': False, 'error': 'A lista de IDs contém valores inválidos.'}), 400
        ids.append(parsed)

    ids = list(dict.fromkeys(ids))

    if not tipo_saida_key:
        return jsonify({'ok': False, 'error': 'Selecione o tipo de saída.'}), 400
    if tipo_saida_key not in TIPO_SAIDA_OPTION_MAP:
        return jsonify({'ok': False, 'error': 'Tipo de saída inválido.'}), 400

    tipo_saida = TIPO_SAIDA_OPTION_MAP[tipo_saida_key]

    try:
        result = _register_saidas(ids, tipo_saida, obs)
        return jsonify({
            'ok': True,
            **result,
            'message': f'{result["registered_count"]} saída(s) registrada(s) com sucesso.',
        })
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/sqe/galpao/saidas/data')
@login_required
def sq_galpao_saidas_data():
    return jsonify({'ok': True, **_query_saidas(request.args)})


@bp.post('/sqe/galpao/saidas/<int:saida_id>/retornar')
@login_required
def sq_galpao_saidas_return_to_stock(saida_id: int):
    guard = _require_return_access_json()
    if guard is not None:
        return guard
    if saida_id < 1:
        return jsonify({'ok': False, 'error': 'ID de saida invalido.'}), 400
    try:
        item = _return_saida_to_stock(saida_id)
        return jsonify({
            'ok': True,
            'item': item,
            'message': f'ID {item["id"]} retornado ao estoque com sucesso.',
        })
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
