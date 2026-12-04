"""Lançamento › Atendimento a Linha e página Histórico - Atendimento a Linha (bd_atendimento_linha)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from flask import jsonify, render_template, request, session

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import SQE_ATENDIMENTO_LINHA_TABLE as TABLE_NAME, get_conn, init_sqe_atendimento_linha
from app.routes import bp, login_required
from app.routes.sqe.registros.lancamento import _current_colaborador
from app.timezone_utils import brasilia_now


SYSTEM_KEY = 'sqe'
MENU_NAME = 'Registros'
LAUNCH_PAGE = 'Lançamento'
HISTORY_PAGE = 'Histórico - Atendimento a Linha'
PREDIOS = ('Body Shop', 'Paint Shop', 'Trim Shop', 'Small Parts', 'Predio 11', 'WH01', 'WH180', 'FAI', 'PDI', 'DOOWON')
RESULTADOS = ('Problema Fornecedor', 'Problema Processo', 'Improcedente', 'Alarme Falso')
DATETIME_FORMAT = '%Y-%m-%d %H:%M:%S'
TEXT_LIMITS = {'nome_solicitante': 120, 'peca_inspecionada': 200}
TEMPO_MAX_MIN = 24 * 60
HISTORY_DEFAULT_DAYS = 30
HISTORY_ROW_LIMIT = 5000
# Anti-duplicidade: intervalo mínimo entre lançamentos do mesmo usuário (duplo clique, duas abas)
# e confirmação explícita para um atendimento idêntico registrado há pouco.
COOLDOWN_SECONDS = 15
DUPLICATE_WINDOW_MINUTES = 10


def _text(value: Any) -> str:
    return ' '.join(str(value or '').split())


def _guard(page: str, *, interact: bool = False):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, page, interact):
        return None
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


def _choice(value: Any, options: tuple[str, ...]) -> str:
    key = _text(value).casefold()
    return next((option for option in options if option.casefold() == key), '')


def _display_datetime(value: Any) -> str:
    raw = _text(value)
    try:
        return datetime.strptime(raw, DATETIME_FORMAT).strftime('%d/%m/%Y %H:%M')
    except ValueError:
        return raw


def validate_payload(payload: dict) -> dict[str, Any]:
    """Valida os campos digitados. Colaborador e data nunca vêm do formulário."""
    predio = _choice(payload.get('predio'), PREDIOS)
    if not predio:
        raise ValueError('Selecione o prédio.')
    resultado = _choice(payload.get('resultado_inspecao'), RESULTADOS)
    if not resultado:
        raise ValueError('Selecione o resultado da inspeção.')
    values: dict[str, Any] = {'predio': predio, 'resultado_inspecao': resultado}
    labels = {'nome_solicitante': 'Nome do solicitante', 'peca_inspecionada': 'Peça inspecionada'}
    for field, limit in TEXT_LIMITS.items():
        text = _text(payload.get(field))
        if not text:
            raise ValueError(f'Informe: {labels[field]}.')
        if len(text) > limit:
            raise ValueError(f'{labels[field]}: máximo de {limit} caracteres.')
        values[field] = text
    raw_tempo = str(payload.get('tempo_gasto_min') if payload.get('tempo_gasto_min') is not None else '').strip().replace(',', '.')
    try:
        tempo = float(raw_tempo)
    except ValueError:
        raise ValueError('Informe o tempo gasto em minutos.') from None
    if not (0 < tempo <= TEMPO_MAX_MIN) or tempo != tempo:
        raise ValueError(f'O tempo gasto deve ser maior que 0 e no máximo {TEMPO_MAX_MIN} minutos.')
    values['tempo_gasto_min'] = round(tempo, 1)
    return values


@bp.get('/sqe/registros/lancamento/atendimento-linha')
@login_required
def sq_registros_atendimento_linha_form_data():
    guard = _guard(LAUNCH_PAGE)
    if guard:
        return guard
    now = brasilia_now()
    return jsonify({
        'ok': True,
        'colaborador': _current_colaborador(),
        'data': now.strftime(DATETIME_FORMAT),
        'data_display': now.strftime('%d/%m/%Y %H:%M'),
        'predios': list(PREDIOS),
        'resultados': list(RESULTADOS),
        'cooldown_segundos': COOLDOWN_SECONDS,
    })


@bp.post('/sqe/registros/lancamento/atendimento-linha')
@login_required
def sq_registros_atendimento_linha_create():
    guard = _guard(LAUNCH_PAGE, interact=True)
    if guard:
        return guard
    user = _text(session.get('username'))
    if not user:
        return jsonify({'ok': False, 'error': 'Sessão sem usuário identificado. Entre novamente.'}), 401
    payload = request.get_json(silent=True) or {}
    try:
        values = validate_payload(payload)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    init_sqe_atendimento_linha()
    now = brasilia_now()
    values.update(colaborador=_current_colaborador(), data=now.strftime(DATETIME_FORMAT), usuario=user)
    columns = ('colaborador', 'data', 'predio', 'nome_solicitante', 'peca_inspecionada',
               'resultado_inspecao', 'tempo_gasto_min', 'usuario')
    conn = get_conn('sqe')
    try:
        # Checagem e gravação na mesma transação: duas requisições simultâneas não passam juntas.
        conn.execute('BEGIN IMMEDIATE')
        blocked = _duplicate_guard(conn, values, user, now, bool(payload.get('confirmar_duplicado')))
        if blocked:
            conn.rollback()
            return blocked
        cursor = conn.execute(
            f'INSERT INTO "{TABLE_NAME}" ({", ".join(columns)}) VALUES ({", ".join("?" for _ in columns)})',
            [values[column] for column in columns],
        )
        conn.commit()
        record_id = cursor.lastrowid
    finally:
        conn.close()
    values.pop('usuario')
    return jsonify({
        'ok': True,
        'item': {'id': record_id, **values, 'data_display': _display_datetime(values['data'])},
        'message': f"Atendimento registrado: {values['resultado_inspecao']} · {values['predio']}.",
    }), 201


def _duplicate_guard(conn, values: dict[str, Any], user: str, now: datetime, confirmed: bool):
    """Recusa lançamento dentro do intervalo mínimo e pede confirmação para atendimento idêntico recente."""
    now = now.replace(tzinfo=None)  # brasilia_now() tem fuso; a coluna data guarda horário local sem fuso
    last = conn.execute(
        # Estritamente dentro do intervalo: aos 15 s exatos o servidor libera junto com o botão da tela.
        f'SELECT data FROM "{TABLE_NAME}" WHERE usuario = ? AND data > ? AND data <= ? ORDER BY data DESC LIMIT 1',
        (user, (now - timedelta(seconds=COOLDOWN_SECONDS)).strftime(DATETIME_FORMAT), now.strftime(DATETIME_FORMAT)),
    ).fetchone()
    if last:
        elapsed = (now - datetime.strptime(last['data'], DATETIME_FORMAT)).total_seconds()
        wait = max(1, int(COOLDOWN_SECONDS - elapsed + 0.999))
        return jsonify({
            'ok': False, 'code': 'cooldown', 'aguarde_segundos': wait,
            'error': f'Você acabou de registrar um atendimento. Aguarde {wait} s para lançar outro.',
        }), 429
    if confirmed:
        return None
    same = conn.execute(
        f'''SELECT data FROM "{TABLE_NAME}"
             WHERE usuario = ? AND data >= ? AND data <= ? AND predio = ? AND resultado_inspecao = ?
               AND LOWER(TRIM(nome_solicitante)) = LOWER(?) AND LOWER(TRIM(peca_inspecionada)) = LOWER(?)
             ORDER BY data DESC LIMIT 1''',
        (user, (now - timedelta(minutes=DUPLICATE_WINDOW_MINUTES)).strftime(DATETIME_FORMAT), now.strftime(DATETIME_FORMAT), values['predio'],
         values['resultado_inspecao'], values['nome_solicitante'], values['peca_inspecionada']),
    ).fetchone()
    if same:
        return jsonify({
            'ok': False, 'code': 'duplicado', 'registrado_em': _display_datetime(same['data']),
            'error': (f"Você já registrou este mesmo atendimento ({values['peca_inspecionada']} · {values['predio']} · "
                      f"{values['resultado_inspecao']}) às {_display_datetime(same['data'])[-5:]}."),
        }), 409
    return None


@bp.route('/sqe/registros/atendimento-linha/historico')
@login_required
def sq_registros_atendimento_linha_historico():
    return render_template(
        'sqe/registros/atendimento_linha_historico.html', system_name='sqe',
        predios=PREDIOS, resultados=RESULTADOS, default_days=HISTORY_DEFAULT_DAYS,
    )


def _parse_day(value: Any) -> date | None:
    try:
        return datetime.strptime(_text(value), '%Y-%m-%d').date()
    except ValueError:
        return None


def query_history(args) -> dict[str, Any]:
    today = brasilia_now().date()
    end = _parse_day(args.get('ate')) or today
    start = _parse_day(args.get('de')) or end - timedelta(days=HISTORY_DEFAULT_DAYS - 1)
    if start > end:
        start, end = end, start
    conditions = ['data >= ?', 'data < ?']
    params: list[Any] = [start.strftime('%Y-%m-%d'), (end + timedelta(days=1)).strftime('%Y-%m-%d')]
    predio = _choice(args.get('predio'), PREDIOS)
    if predio:
        conditions.append('predio = ?')
        params.append(predio)
    resultado = _choice(args.get('resultado'), RESULTADOS)
    if resultado:
        conditions.append('resultado_inspecao = ?')
        params.append(resultado)
    q = _text(args.get('q'))
    if q:
        conditions.append('(' + ' OR '.join(
            f'COALESCE({column}, "") LIKE ?' for column in ('colaborador', 'nome_solicitante', 'peca_inspecionada')
        ) + ')')
        params.extend([f'%{q}%'] * 3)
    where = ' AND '.join(conditions)

    init_sqe_atendimento_linha()
    conn = get_conn('sqe')
    try:
        totals = conn.execute(
            f'SELECT COUNT(*) AS total, COALESCE(SUM(tempo_gasto_min), 0) AS tempo FROM "{TABLE_NAME}" WHERE {where}', params,
        ).fetchone()
        by_result = {
            row['resultado_inspecao']: {'quantidade': row['qtd'], 'tempo_min': round(row['tempo'] or 0, 1)}
            for row in conn.execute(
                f'''SELECT resultado_inspecao, COUNT(*) AS qtd, SUM(tempo_gasto_min) AS tempo
                      FROM "{TABLE_NAME}" WHERE {where} GROUP BY resultado_inspecao''', params,
            ).fetchall()
        }
        by_building = [
            {'predio': row['predio'], 'quantidade': row['qtd'], 'tempo_min': round(row['tempo'] or 0, 1)}
            for row in conn.execute(
                f'''SELECT predio, COUNT(*) AS qtd, SUM(tempo_gasto_min) AS tempo
                      FROM "{TABLE_NAME}" WHERE {where} GROUP BY predio ORDER BY qtd DESC, predio''', params,
            ).fetchall()
        ]
        rows = conn.execute(
            f'''SELECT id, colaborador, data, predio, nome_solicitante, peca_inspecionada,
                       resultado_inspecao, tempo_gasto_min
                  FROM "{TABLE_NAME}" WHERE {where}
                 ORDER BY data DESC, id DESC LIMIT ?''',
            [*params, HISTORY_ROW_LIMIT],
        ).fetchall()
    finally:
        conn.close()
    items = []
    for row in rows:
        item = dict(row)
        item['data_display'] = _display_datetime(item['data'])
        items.append(item)
    return {
        'items': items,
        'total': int(totals['total'] or 0),
        'truncated': int(totals['total'] or 0) > len(items),
        'tempo_total_min': round(float(totals['tempo'] or 0), 1),
        'por_resultado': [
            {'resultado': name, **by_result.get(name, {'quantidade': 0, 'tempo_min': 0})} for name in RESULTADOS
        ] + [
            {'resultado': name, **value} for name, value in by_result.items() if name not in RESULTADOS
        ],
        'por_predio': by_building,
        'periodo': {'de': start.strftime('%Y-%m-%d'), 'ate': end.strftime('%Y-%m-%d')},
    }


@bp.get('/sqe/registros/atendimento-linha/historico/data')
@login_required
def sq_registros_atendimento_linha_historico_data():
    guard = _guard(HISTORY_PAGE)
    if guard:
        return guard
    return jsonify({'ok': True, **query_history(request.args)})
