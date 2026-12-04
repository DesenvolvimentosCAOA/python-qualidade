"""Lançamento › Rotas: início e encerramento das atividades em bd_rotas_atividades_sqe."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from flask import jsonify, request, session

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import (
    SQE_ROTAS_ATIVIDADES_TABLE,
    SQE_ROTAS_REGISTRO_TABLE,
    get_conn,
    init_sqe_rotas,
)
from app.routes import bp, login_required
from app.routes.sqe.registros.lancamento import _current_colaborador
from app.timezone_utils import brasilia_now
from app.turnos import turno_from_datetime_text


SYSTEM_KEY = 'sqe'
MENU_NAME = 'Registros'
PAGE_NAME = 'Lançamento'
STATUS_OPTIONS = ('OK', 'NG')
DATETIME_FORMAT = '%Y-%m-%d %H:%M:%S'
OBSERVACAO_MAX_LENGTH = 2000
QTD_MAX = 1_000_000
# Rota esquecida aberta: encerrada sozinha com data_fim = início + AUTO_CLOSE_HOURS.
AUTO_CLOSE_HOURS = 4
AUTO_CLOSE_STATUS = 'Não informado'
AUTO_CLOSE_NOTE = f'Encerrada automaticamente após {AUTO_CLOSE_HOURS} horas em aberto.'


def close_expired_activities(conn, now: datetime | None = None) -> list[dict[str, Any]]:
    """Encerra atividades abertas há AUTO_CLOSE_HOURS ou mais. O chamador faz o commit.

    Roda sob demanda (lançamento e consulta de registros), sem agendador: o resultado é o
    mesmo em qualquer momento, porque data_fim é calculada a partir de data_inicio.
    """
    cutoff = ((now or brasilia_now()) - timedelta(hours=AUTO_CLOSE_HOURS)).strftime(DATETIME_FORMAT)
    rows = conn.execute(
        f'''SELECT id, id_rota, usuario FROM {SQE_ROTAS_ATIVIDADES_TABLE}
             WHERE COALESCE(data_fim, '') = '' AND COALESCE(data_inicio, '') <> ''
               AND data_inicio <= ?''',
        (cutoff,),
    ).fetchall()
    for row in rows:
        conn.execute(
            f'''UPDATE {SQE_ROTAS_ATIVIDADES_TABLE}
                   SET data_fim = datetime(data_inicio, '+{AUTO_CLOSE_HOURS} hours'),
                       status = ?, tempo_gasto = ?,
                       observacao = CASE WHEN COALESCE(observacao, '') = '' THEN ?
                                         ELSE observacao || ' | ' || ? END
                 WHERE id = ? AND COALESCE(data_fim, '') = '' ''',
            (AUTO_CLOSE_STATUS, float(AUTO_CLOSE_HOURS), AUTO_CLOSE_NOTE, AUTO_CLOSE_NOTE, row['id']),
        )
    return [dict(row) for row in rows]


def _text(value: Any) -> str:
    return str(value or '').strip()


def _access_guard(*, interact: bool = False):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, interact):
        return None
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


def _current_user() -> str:
    return _text(session.get('username'))


def _display_datetime(value: Any) -> str:
    raw = _text(value)
    try:
        return datetime.strptime(raw, DATETIME_FORMAT).strftime('%d/%m/%Y %H:%M')
    except ValueError:
        return raw


def _hours_between(start: str, end: str) -> float:
    started = datetime.strptime(start, DATETIME_FORMAT)
    finished = datetime.strptime(end, DATETIME_FORMAT)
    return round(max(0.0, (finished - started).total_seconds()) / 3600, 4)


def _quantity(value: Any, label: str) -> int:
    raw = _text(value)
    if not raw.isdigit():
        raise ValueError(f'{label} deve ser um número inteiro maior ou igual a zero.')
    number = int(raw)
    if number > QTD_MAX:
        raise ValueError(f'{label} deve ser no máximo {QTD_MAX:,}.'.replace(',', '.'))
    return number


def _activity_row(row: Any) -> dict[str, Any]:
    item = dict(row)
    item.pop('usuario', None)
    item['data_inicio_display'] = _display_datetime(item.get('data_inicio'))
    item['data_fim_display'] = _display_datetime(item.get('data_fim'))
    return item


def _in_progress(conn, user: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        f'''SELECT id, id_rota, turno, part_number, part_name, modelo, descricao, predio,
                   data, data_inicio, colaborador, usuario
              FROM {SQE_ROTAS_ATIVIDADES_TABLE}
             WHERE usuario = ? AND COALESCE(data_fim, '') = ''
             ORDER BY data_inicio, id''',
        (user,),
    ).fetchall()
    return [_activity_row(row) for row in rows]


@bp.get('/sqe/registros/lancamento/rotas')
@login_required
def sq_registros_lancamento_rotas_data():
    guard = _access_guard()
    if guard:
        return guard
    init_sqe_rotas()
    conn = get_conn('sqe')
    try:
        conn.execute('BEGIN IMMEDIATE')
        close_expired_activities(conn)
        conn.commit()
        routes = [dict(row) for row in conn.execute(
            f'''SELECT id_rota, part_number, part_name, modelo, descricao, predio
                  FROM {SQE_ROTAS_REGISTRO_TABLE}
                 WHERE COALESCE(arquivada, 0) = 0
                 ORDER BY SUBSTR(id_rota, -2) DESC, id_rota DESC'''
        ).fetchall()]
        in_progress = _in_progress(conn, _current_user())
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({
        'ok': True,
        'routes': routes,
        'in_progress': in_progress,
        'status_options': list(STATUS_OPTIONS),
        'server_now': brasilia_now().strftime(DATETIME_FORMAT),
    })


@bp.post('/sqe/registros/lancamento/rotas/iniciar')
@login_required
def sq_registros_lancamento_rotas_start():
    guard = _access_guard(interact=True)
    if guard:
        return guard
    user = _current_user()
    if not user:
        return jsonify({'ok': False, 'error': 'Sessão sem usuário identificado. Entre novamente.'}), 401
    payload = request.get_json(silent=True) or {}
    route_id = _text(payload.get('id_rota'))
    if not route_id:
        return jsonify({'ok': False, 'error': 'Selecione uma rota.'}), 400

    init_sqe_rotas()
    colaborador = _current_colaborador()
    now = brasilia_now()
    started_at = now.strftime(DATETIME_FORMAT)
    conn = get_conn('sqe')
    try:
        conn.execute('BEGIN IMMEDIATE')
        close_expired_activities(conn, now)
        route = conn.execute(
            f'''SELECT id_rota, part_number, part_name, modelo, descricao, predio, arquivada
                  FROM {SQE_ROTAS_REGISTRO_TABLE} WHERE id_rota = ?''',
            (route_id,),
        ).fetchone()
        if not route:
            conn.commit()
            return jsonify({'ok': False, 'error': 'Rota não encontrada.'}), 404
        if route['arquivada']:
            conn.commit()
            return jsonify({'ok': False, 'error': f"A rota {route['id_rota']} está arquivada e não pode ser iniciada."}), 409
        already = conn.execute(
            f'''SELECT 1 FROM {SQE_ROTAS_ATIVIDADES_TABLE}
                 WHERE id_rota = ? AND usuario = ? AND COALESCE(data_fim, '') = '' LIMIT 1''',
            (route['id_rota'], user),
        ).fetchone()
        if already:
            conn.commit()
            return jsonify({'ok': False, 'error': f"A rota {route['id_rota']} já está em andamento para você."}), 409
        cursor = conn.execute(
            f'''INSERT INTO {SQE_ROTAS_ATIVIDADES_TABLE}
                (id_rota, turno, part_number, part_name, modelo, descricao, predio,
                 data, data_inicio, data_fim, status, qtd_ok, qtd_ng, colaborador, usuario)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '', '', 0, 0, ?, ?)''',
            (
                route['id_rota'], turno_from_datetime_text(started_at),
                route['part_number'], route['part_name'], route['modelo'], route['descricao'], route['predio'],
                now.strftime('%Y-%m-%d'), started_at, colaborador, user,
            ),
        )
        activity_id = cursor.lastrowid
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({
        'ok': True,
        'id': activity_id,
        'data_inicio': started_at,
        'message': f"Rota {route['id_rota']} iniciada às {now.strftime('%H:%M')}.",
    }), 201


@bp.post('/sqe/registros/lancamento/rotas/<int:activity_id>/encerrar')
@login_required
def sq_registros_lancamento_rotas_finish(activity_id: int):
    guard = _access_guard(interact=True)
    if guard:
        return guard
    user = _current_user()
    payload = request.get_json(silent=True) or {}
    status_key = _text(payload.get('status')).upper()
    status = next((item for item in STATUS_OPTIONS if item == status_key), '')
    if not status:
        return jsonify({'ok': False, 'error': 'Selecione o Status: OK ou NG.'}), 400
    try:
        qtd_ok = _quantity(payload.get('qtd_ok'), 'Qtd OK')
        qtd_ng = _quantity(payload.get('qtd_ng'), 'Qtd NG')
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    if status == 'NG' and qtd_ng <= 0:
        return jsonify({'ok': False, 'error': 'Com Status NG, a Qtd NG deve ser maior que zero.'}), 400
    if status == 'OK' and qtd_ng > 0:
        return jsonify({'ok': False, 'error': 'Com Status OK, a Qtd NG deve ser zero.'}), 400
    observacao = _text(payload.get('observacao'))
    if len(observacao) > OBSERVACAO_MAX_LENGTH:
        return jsonify({'ok': False, 'error': f'A observação deve ter no máximo {OBSERVACAO_MAX_LENGTH} caracteres.'}), 400

    init_sqe_rotas()
    now = brasilia_now()
    finished_at = now.strftime(DATETIME_FORMAT)
    conn = get_conn('sqe')
    try:
        conn.execute('BEGIN IMMEDIATE')
        close_expired_activities(conn, now)
        row = conn.execute(
            f'''SELECT id_rota, data_inicio, data_fim, status FROM {SQE_ROTAS_ATIVIDADES_TABLE}
                 WHERE id = ? AND usuario = ?''',
            (activity_id, user),
        ).fetchone()
        if not row or _text(row['data_fim']):
            conn.commit()
            if row and row['status'] == AUTO_CLOSE_STATUS:
                return jsonify({
                    'ok': False,
                    'error': f'Esta rota passou de {AUTO_CLOSE_HOURS} horas aberta e foi encerrada automaticamente.',
                }), 409
            return jsonify({'ok': False, 'error': 'Rota em andamento não encontrada ou já encerrada.'}), 404
        tempo_gasto = _hours_between(row['data_inicio'], finished_at)
        conn.execute(
            f'''UPDATE {SQE_ROTAS_ATIVIDADES_TABLE}
                   SET data_fim = ?, status = ?, qtd_ok = ?, qtd_ng = ?, observacao = ?, tempo_gasto = ?
                 WHERE id = ?''',
            (finished_at, status, qtd_ok, qtd_ng, observacao, tempo_gasto, activity_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({
        'ok': True,
        'tempo_gasto': tempo_gasto,
        'message': f"Rota {row['id_rota']} encerrada ({status}).",
    })
