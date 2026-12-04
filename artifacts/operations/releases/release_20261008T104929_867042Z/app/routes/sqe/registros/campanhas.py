from __future__ import annotations

from datetime import date, datetime
from typing import Any

from flask import abort, jsonify, render_template, request

from app.access_control import get_profile_and_permissions, user_can_access
from app.db_sqlite import get_conn, get_schema_lock
from app.routes import bp, login_required
from app.routes.banco_dados.job_carros_model import get_master_rows, resolve_job_row_identity
from app.timezone_utils import brasilia_now


TABLE_NAME = 'bd_campanhas_reparo_inspecao'
SYSTEM_KEY = 'sqe'
MENU_NAME = 'Registros'
PAGE_NAME = 'Campanhas'


def _text(value: Any) -> str:
    return str(value or '').strip()


def _access_guard(*, interact: bool = False):
    profile, permissions = get_profile_and_permissions()
    if user_can_access(profile, permissions, SYSTEM_KEY, MENU_NAME, PAGE_NAME, interact):
        return None
    if request.path.endswith('/campanhas') and request.method == 'GET':
        abort(403)
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


def _duration_seconds(value: Any) -> int:
    raw = _text(value)
    if not raw:
        raise ValueError('Informe o tempo gasto por VIN.')
    parts = raw.split(':')
    try:
        if len(parts) == 3:
            hours, minutes, seconds = (int(part) for part in parts)
        elif len(parts) == 2:
            hours, minutes, seconds = 0, int(parts[0]), int(parts[1])
        else:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError('Tempo inválido. Use HH:MM:SS.') from None
    if hours < 0 or not 0 <= minutes <= 59 or not 0 <= seconds <= 59:
        raise ValueError('Tempo inválido. Use HH:MM:SS.')
    total = hours * 3600 + minutes * 60 + seconds
    if total <= 0 or total > 86400 * 30:
        raise ValueError('O tempo por VIN deve ser maior que zero e menor que 30 dias.')
    return total


def _format_duration(total_seconds: Any) -> str:
    total = max(0, int(total_seconds or 0))
    hours, remainder = divmod(total, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f'{hours:03d}:{minutes:02d}:{seconds:02d}'


def _normalize_duration(value: Any) -> str:
    return _format_duration(_duration_seconds(value))


def _iso_date(value: Any, *, field: str, allow_blank: bool = False) -> str:
    raw = _text(value)
    if not raw and allow_blank:
        return ''
    for pattern in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(raw[:10], pattern).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f'{field} inválida.')


def _display_date(value: Any) -> str:
    raw = _text(value)
    if not raw:
        return '-'
    try:
        return datetime.strptime(raw[:10], '%Y-%m-%d').strftime('%d/%m/%Y')
    except ValueError:
        return raw


def ensure_schema() -> None:
    with get_schema_lock('sqe'):
        conn = get_conn('sqe')
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                    id_campanha TEXT PRIMARY KEY,
                    qtd_vins INTEGER NOT NULL DEFAULT 0,
                    tempo_vin TEXT NOT NULL,
                    modelo TEXT,
                    qtd_pessoas INTEGER NOT NULL DEFAULT 1,
                    bqri TEXT NOT NULL,
                    part_number TEXT,
                    part_name TEXT,
                    descricao TEXT NOT NULL,
                    data_inicio TEXT NOT NULL,
                    data_fim TEXT
                )
                '''
            )
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_bqri ON {TABLE_NAME}(bqri)'
            )
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_inicio ON {TABLE_NAME}(data_inicio)'
            )
            conn.commit()
        finally:
            conn.close()


def _table_exists(conn, table_name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone() is not None


def _bqri_catalog() -> list[dict[str, Any]]:
    model_by_part: dict[str, str] = {}
    try:
        for job_row in get_master_rows():
            resolved = resolve_job_row_identity(job_row)
            part_key = _text(resolved.get('part_number')).upper()
            model = _text(resolved.get('versao') or resolved.get('carro'))
            if part_key and model:
                model_by_part.setdefault(part_key, model)
    except Exception:
        model_by_part = {}

    conn = get_conn('sqe')
    try:
        model_map: dict[str, str] = {}
        for table_name in ('id_ckd', 'id_ckd_arquivo'):
            if not _table_exists(conn, table_name):
                continue
            rows = conn.execute(
                f'''SELECT bqr, modelo FROM {table_name}
                     WHERE TRIM(COALESCE(bqr, '')) <> ''
                       AND TRIM(COALESCE(modelo, '')) <> ''
                     ORDER BY id DESC'''
            ).fetchall()
            for row in rows:
                model_map.setdefault(_text(row['bqr']).upper(), _text(row['modelo']))

        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for table_name, source_label in (
            ('bd_sqe_lm_melhoria', 'Atual'),
            ('bd_sqe_lm_melhoria_arquivo', 'Legado'),
        ):
            if not _table_exists(conn, table_name):
                continue
            rows = conn.execute(
                f'''SELECT BQR, Marca, [Part Number], [Part Name],
                           COALESCE(Observacoes, ''), COALESCE([Status Melhoria], '')
                      FROM {table_name}
                     WHERE TRIM(COALESCE(BQR, '')) <> ''
                     ORDER BY row_ID DESC'''
            ).fetchall()
            for row in rows:
                bqri = _text(row['BQR'])
                key = bqri.upper()
                if not key or key in seen:
                    continue
                seen.add(key)
                part_number = _text(row['Part Number'])
                model = model_map.get(key, '')
                if not model and part_number:
                    model = model_by_part.get(part_number.upper(), '')
                items.append({
                    'bqri': bqri,
                    'brand': _text(row['Marca']).upper(),
                    'part_number': part_number,
                    'part_name': _text(row['Part Name']),
                    'modelo': model,
                    'problema': _text(row[4]),
                    'status': _text(row[5]),
                    'source': source_label,
                })
        return items
    finally:
        conn.close()


def _resolve_bqri(value: Any) -> dict[str, Any] | None:
    key = _text(value).upper()
    if not key:
        return None
    return next((item for item in _bqri_catalog() if item['bqri'].upper() == key), None)


def _campaign_id_on_cursor(conn, year: int) -> str:
    suffix = f'{year % 100:02d}'
    rows = conn.execute(
        f'''SELECT id_campanha FROM {TABLE_NAME}
             WHERE id_campanha LIKE ?''',
        (f'CAM-%-{suffix}',),
    ).fetchall()
    highest = 0
    for row in rows:
        parts = _text(row['id_campanha']).split('-')
        if len(parts) == 3 and parts[1].isdigit():
            highest = max(highest, int(parts[1]))
    return f'CAM-{highest + 1:03d}-{suffix}'


def _campaign_row(row: Any) -> dict[str, Any]:
    item = dict(row)
    quantity = max(0, int(item.get('qtd_vins') or 0))
    try:
        seconds_per_vin = _duration_seconds(item.get('tempo_vin'))
    except ValueError:
        seconds_per_vin = 0
    item.update({
        'qtd_vins': quantity,
        'qtd_pessoas': max(0, int(item.get('qtd_pessoas') or 0)),
        'tempo_vin': _format_duration(seconds_per_vin),
        'tempo_total': _format_duration(seconds_per_vin * quantity),
        'tempo_total_seconds': seconds_per_vin * quantity,
        'data_inicio_display': _display_date(item.get('data_inicio')),
        'data_fim_display': _display_date(item.get('data_fim')),
        'status': 'Concluída' if _text(item.get('data_fim')) else 'Em andamento',
    })
    return item


def _campaigns() -> list[dict[str, Any]]:
    ensure_schema()
    conn = get_conn('sqe')
    try:
        rows = conn.execute(
            f'''SELECT id_campanha, qtd_vins, tempo_vin, modelo, qtd_pessoas,
                       bqri, part_number, part_name, descricao, data_inicio, data_fim
                  FROM {TABLE_NAME}
                 ORDER BY data_inicio DESC, id_campanha DESC'''
        ).fetchall()
        return [_campaign_row(row) for row in rows]
    finally:
        conn.close()


@bp.get('/sqe/registros/campanhas')
@login_required
def sq_registros_campanhas():
    guard = _access_guard()
    if guard:
        return guard
    ensure_schema()
    return render_template('sqe/registros/campanhas.html', system_name='sqe')


@bp.get('/sqe/registros/campanhas/data')
@login_required
def sq_registros_campanhas_data():
    guard = _access_guard()
    if guard:
        return guard
    campaigns = _campaigns()
    bqris = _bqri_catalog()
    return jsonify({
        'ok': True,
        'campaigns': campaigns,
        'bqris': bqris,
        'summary': {
            'campaigns': len(campaigns),
            'active': sum(1 for item in campaigns if not _text(item.get('data_fim'))),
            'vins': sum(int(item.get('qtd_vins') or 0) for item in campaigns),
            'total_seconds': sum(int(item.get('tempo_total_seconds') or 0) for item in campaigns),
            'total_time': _format_duration(sum(int(item.get('tempo_total_seconds') or 0) for item in campaigns)),
        },
    })


@bp.post('/sqe/registros/campanhas')
@login_required
def sq_registros_campanhas_create():
    guard = _access_guard(interact=True)
    if guard:
        return guard
    payload = request.get_json(silent=True) or {}
    bqri_data = _resolve_bqri(payload.get('bqri'))
    if not bqri_data:
        return jsonify({'ok': False, 'error': 'Selecione um BQRI válido da lista de melhorias.'}), 400
    try:
        tempo_vin = _normalize_duration(payload.get('tempo_vin'))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    try:
        qtd_pessoas = int(payload.get('qtd_pessoas') or 0)
    except (TypeError, ValueError):
        return jsonify({'ok': False, 'error': 'Quantidade de pessoas inválida.'}), 400
    descricao = _text(payload.get('descricao'))
    if not descricao:
        return jsonify({'ok': False, 'error': 'Informe a descrição da campanha.'}), 400
    if not 1 <= qtd_pessoas <= 1000:
        return jsonify({'ok': False, 'error': 'A quantidade de pessoas deve ficar entre 1 e 1.000.'}), 400

    ensure_schema()
    start_date = brasilia_now().date().isoformat()
    conn = get_conn('sqe')
    try:
        conn.execute('BEGIN IMMEDIATE')
        campaign_id = _campaign_id_on_cursor(conn, brasilia_now().year)
        conn.execute(
            f'''INSERT INTO {TABLE_NAME}
                (id_campanha, qtd_vins, tempo_vin, modelo, qtd_pessoas, bqri,
                 part_number, part_name, descricao, data_inicio, data_fim)
                VALUES (?, 0, ?, ?, ?, ?, ?, ?, ?, ?, '')''',
            (
                campaign_id, tempo_vin, bqri_data['modelo'], qtd_pessoas,
                bqri_data['bqri'], bqri_data['part_number'], bqri_data['part_name'],
                descricao, start_date,
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({'ok': True, 'id_campanha': campaign_id, 'message': f'Campanha {campaign_id} cadastrada.'}), 201


@bp.put('/sqe/registros/campanhas/<string:campaign_id>')
@login_required
def sq_registros_campanhas_update(campaign_id: str):
    guard = _access_guard(interact=True)
    if guard:
        return guard
    payload = request.get_json(silent=True) or {}
    descricao = _text(payload.get('descricao'))
    if not descricao:
        return jsonify({'ok': False, 'error': 'Informe a descrição da campanha.'}), 400
    try:
        qtd_pessoas = int(payload.get('qtd_pessoas') or 0)
    except (TypeError, ValueError):
        return jsonify({'ok': False, 'error': 'Quantidade de pessoas inválida.'}), 400
    try:
        data_fim = _iso_date(payload.get('data_fim'), field='Data final', allow_blank=True)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400
    if not 1 <= qtd_pessoas <= 1000:
        return jsonify({'ok': False, 'error': 'A quantidade de pessoas deve ficar entre 1 e 1.000.'}), 400

    ensure_schema()
    conn = get_conn('sqe')
    try:
        row = conn.execute(
            f'SELECT data_inicio FROM {TABLE_NAME} WHERE id_campanha=?',
            (_text(campaign_id),),
        ).fetchone()
        if not row:
            return jsonify({'ok': False, 'error': 'Campanha não encontrada.'}), 404
        if data_fim and date.fromisoformat(data_fim) < date.fromisoformat(_text(row['data_inicio'])):
            return jsonify({'ok': False, 'error': 'A data final não pode ser anterior à data inicial.'}), 400
        conn.execute(
            f'''UPDATE {TABLE_NAME}
                   SET descricao=?, qtd_pessoas=?, data_fim=?
                 WHERE id_campanha=?''',
            (descricao, qtd_pessoas, data_fim, _text(campaign_id)),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({'ok': True, 'message': f'Campanha {campaign_id} atualizada.'})


@bp.post('/sqe/registros/campanhas/<string:campaign_id>/quantidade')
@login_required
def sq_registros_campanhas_add_quantity(campaign_id: str):
    guard = _access_guard(interact=True)
    if guard:
        return guard
    payload = request.get_json(silent=True) or {}
    try:
        quantity = int(payload.get('quantidade') or 0)
    except (TypeError, ValueError):
        return jsonify({'ok': False, 'error': 'Quantidade de VINs inválida.'}), 400
    if not 1 <= quantity <= 1_000_000:
        return jsonify({'ok': False, 'error': 'A quantidade deve ficar entre 1 e 1.000.000.'}), 400

    ensure_schema()
    conn = get_conn('sqe')
    try:
        cursor = conn.execute(
            f'''UPDATE {TABLE_NAME}
                   SET qtd_vins = COALESCE(qtd_vins, 0) + ?
                 WHERE id_campanha=?''',
            (quantity, _text(campaign_id)),
        )
        if cursor.rowcount == 0:
            return jsonify({'ok': False, 'error': 'Campanha não encontrada.'}), 404
        conn.commit()
        row = conn.execute(
            f'SELECT qtd_vins, tempo_vin FROM {TABLE_NAME} WHERE id_campanha=?',
            (_text(campaign_id),),
        ).fetchone()
    finally:
        conn.close()
    total_vins = int(row['qtd_vins'] or 0)
    total_time = _format_duration(total_vins * _duration_seconds(row['tempo_vin']))
    return jsonify({
        'ok': True,
        'qtd_vins': total_vins,
        'tempo_total': total_time,
        'message': f'{quantity} VIN(s) adicionados à campanha {campaign_id}.',
    })
