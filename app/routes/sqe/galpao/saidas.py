from __future__ import annotations

from flask import jsonify, redirect, render_template, request, url_for

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now

from .estoque import TABLE_NAME as ESTOQUE_TABLE_NAME, ensure_bd_galpao_estoque_table
from app.common.text import normalize_text as _normalize_text
from app.schema import schema_sqe_galpao as _schema_sqe_galpao
from app.services.sqe.galpao import saidas as _servico
from app.services.sqe.galpao.saidas import (
    SAIDAS_LIST_COLUMNS,
    SAIDAS_TABLE_NAME,
    _row_value,
)
from app.web import json_error


# id = chave do registro de saída; id_estoque = ID da linha do estoque que saiu.
# Normalmente são iguais; diferem só quando o ID da linha já tinha sido usado por outra saída.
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
    return json_error('Você não possui acesso à página de Saídas.', 403)


def ensure_bd_galpao_saidas_table() -> None:
    # DDL em app/schema/schema_sqe_galpao.py
    _schema_sqe_galpao.ensure_galpao_saidas(connect=_get_conn)


def _query_stock_ids(args) -> dict:
    return _servico._query_stock_ids(
        args,
        ESTOQUE_TABLE_NAME=ESTOQUE_TABLE_NAME,
        _get_conn=_get_conn,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table)


def _query_saidas(args) -> dict:
    return _servico._query_saidas(
        args,
        TIPO_SAIDA_OPTION_MAP=TIPO_SAIDA_OPTION_MAP,
        _get_conn=_get_conn,
        ensure_bd_galpao_saidas_table=ensure_bd_galpao_saidas_table)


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
    return _servico._return_saida_to_stock(
        saida_id,
        ESTOQUE_TABLE_NAME=ESTOQUE_TABLE_NAME,
        _get_conn=_get_conn,
        ensure_bd_galpao_estoque_table=ensure_bd_galpao_estoque_table,
        ensure_bd_galpao_saidas_table=ensure_bd_galpao_saidas_table)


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
        return json_error('Selecione ao menos um ID para registrar a saída.')

    ids: list[int] = []
    for value in raw_ids:
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return json_error('A lista de IDs contém valores inválidos.')
        if parsed < 1:
            return json_error('A lista de IDs contém valores inválidos.')
        ids.append(parsed)

    ids = list(dict.fromkeys(ids))

    if not tipo_saida_key:
        return json_error('Selecione o tipo de saída.')
    if tipo_saida_key not in TIPO_SAIDA_OPTION_MAP:
        return json_error('Tipo de saída inválido.')

    tipo_saida = TIPO_SAIDA_OPTION_MAP[tipo_saida_key]

    try:
        result = _register_saidas(ids, tipo_saida, obs)
        return jsonify({
            'ok': True,
            **result,
            'message': f'{result["registered_count"]} saída(s) registrada(s) com sucesso.',
        })
    except Exception as exc:
        return json_error(exc)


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
        return json_error('ID de saida invalido.')
    try:
        item = _return_saida_to_stock(saida_id)
        return jsonify({
            'ok': True,
            'item': item,
            'message': f'ID {item["id"]} retornado ao estoque com sucesso.',
        })
    except Exception as exc:
        return json_error(exc)
