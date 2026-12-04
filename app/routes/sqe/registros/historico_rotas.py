"""SQE › Registros › Histórico - Registro de Rotas: execuções de rotas (bd_rotas_atividades_sqe).

Antes era a aba "Registros de Rotas" do Cadastro - Rotas; a permissão agora é a desta página.
Consultar exige acesso à página; excluir um registro exige Interagir na página e perfil Administrador.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from flask import abort, jsonify, render_template, request

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import SQE_ROTAS_ATIVIDADES_TABLE, get_conn, init_sqe_rotas
from app.routes import bp, login_required
from app.routes.sqe.registros.cadastro_rotas import PREDIOS, _display_datetime, _iso_date_arg, _text
from app.routes.sqe.registros.rotas_atividades import AUTO_CLOSE_HOURS, close_expired_activities
from app.timezone_utils import brasilia_now


SYSTEM_KEY = 'sqe'
MENU_NAME = 'Registros'
PAGE_NAME = 'Histórico - Registro de Rotas'
DEFAULT_DAYS = 30


def _access_guard(*, interact: bool = False):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, interact):
        return None
    if request.method == 'GET' and request.path.endswith('/historico-rotas'):
        abort(403)
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


def _permissions() -> dict[str, bool]:
    profile, permissions = get_profile_and_permissions()
    is_admin = bool(profile.get('is_admin'))
    return {
        'is_admin': is_admin,
        'can_delete': is_admin and user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, True),
    }


@bp.get('/sqe/registros/historico-rotas')
@login_required
def sq_registros_historico_rotas():
    guard = _access_guard()
    if guard:
        return guard
    init_sqe_rotas()
    return render_template(
        'sqe/registros/historico_rotas.html',
        system_name='sqe',
        predios=PREDIOS,
        auto_close_hours=AUTO_CLOSE_HOURS,
        default_days=DEFAULT_DAYS,
    )


@bp.get('/sqe/registros/historico-rotas/data')
@login_required
def sq_registros_historico_rotas_data():
    guard = _access_guard()
    if guard:
        return guard
    try:
        start = _iso_date_arg(request.args.get('de'))
        end = _iso_date_arg(request.args.get('ate'))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    today = brasilia_now().date()
    end = end or today.isoformat()
    start = start or (date.fromisoformat(end) - timedelta(days=DEFAULT_DAYS)).isoformat()
    if start > end:
        return jsonify({'ok': False, 'error': 'A data inicial não pode ser posterior à data final.'}), 400

    init_sqe_rotas()
    conn = get_conn('sqe')
    try:
        conn.execute('BEGIN IMMEDIATE')
        close_expired_activities(conn)
        conn.commit()
        rows = conn.execute(
            f'''SELECT id, id_rota, turno, part_number, part_name, modelo, descricao, local, predio,
                       data, data_inicio, data_fim, status, qtd_ok, qtd_ng, observacao, colaborador, tempo_gasto
                  FROM {SQE_ROTAS_ATIVIDADES_TABLE}
                 WHERE data BETWEEN ? AND ?
                 ORDER BY data_inicio DESC, id DESC''',
            (start, end),
        ).fetchall()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    items: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item['data_inicio_display'] = _display_datetime(item.get('data_inicio'))
        item['data_fim_display'] = _display_datetime(item.get('data_fim'))
        item['situacao'] = item['status'] if _text(item.get('data_fim')) else 'Em andamento'
        items.append(item)
    return jsonify({'ok': True, 'items': items, 'de': start, 'ate': end, 'permissions': _permissions()})


@bp.delete('/sqe/registros/historico-rotas/<int:activity_id>')
@login_required
def sq_registros_historico_rotas_delete(activity_id: int):
    guard = _access_guard(interact=True)
    if guard:
        return guard
    if not _permissions()['is_admin']:
        return jsonify({'ok': False, 'error': 'Apenas administradores podem excluir registros de rotas.'}), 403
    init_sqe_rotas()
    conn = get_conn('sqe')
    try:
        row = conn.execute(
            f'SELECT id_rota FROM {SQE_ROTAS_ATIVIDADES_TABLE} WHERE id = ?', (activity_id,)
        ).fetchone()
        if not row:
            return jsonify({'ok': False, 'error': 'Registro não encontrado.'}), 404
        conn.execute(f'DELETE FROM {SQE_ROTAS_ATIVIDADES_TABLE} WHERE id = ?', (activity_id,))
        conn.commit()
    finally:
        conn.close()
    return jsonify({'ok': True, 'message': f"Registro {activity_id} da rota {row['id_rota']} excluído."})
