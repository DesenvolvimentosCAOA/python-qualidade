"""Regras de negocio de sqe > registros > cadastro (sem HTTP).

Usado pelas rotas em app/routes/sqe/registros/cadastro.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.common.validacao import primeira_falha

import re

from app.common.bancos import uma_vez_por_banco
from app.report_translation import translate as translate_report_text
from app.db_sqlite import get_conn
from app.sqe_operational_assets import get_operational_asset
from app.job_carros_model import get_master_rows, resolve_job_row_identity
from app.schema import schema_sqe as _schema_sqe
from app.sqe_operational_assets import get_operational_asset_map
import io
from openpyxl import (
    load_workbook,
)


def _coerce_activity_asset_id(value, expected_kind: str) -> int | None:
    raw = str(value or '').strip()
    if not raw:
        return None
    try:
        asset_id = int(raw)
    except Exception as exc:
        raise ValueError('Arquivo vinculado inválido.') from exc
    if asset_id <= 0:
        return None
    asset = get_operational_asset(asset_id)
    if not asset:
        raise ValueError('Arquivo vinculado não encontrado.')
    if str(asset.get('kind') or '').strip().lower() != str(expected_kind or '').strip().lower():
        raise ValueError('Tipo de arquivo vinculado incompatível com a coluna informada.')
    return asset_id


def _cadastro_bqri_key(value: object) -> str:
    return str(value or '').strip().upper()


def _valid_hhmmss(value: str) -> bool:
    return bool(re.fullmatch(r"\d{2}:\d{2}:\d{2}", value or ''))


def _normalize_header(value) -> str:
    raw = str(value or '').strip().lower()
    return re.sub(r"\s+", "_", raw)


def _translate_pt_to_en(text: str) -> str:
    """Use the shared translation service for activity names."""
    return translate_report_text(text, source='pt', target='en')


def ensure_cadastro_retr_insp_archive_table() -> None:
    # DDL em app/schema/schema_sqe.py
    uma_vez_por_banco('cadastro_retr_insp_archive', 'sqe', lambda: _schema_sqe.ensure_cadastro_retr_insp_archive(connect=lambda: get_conn('sqe')))


def _infer_model_from_master(row: dict) -> str:
    """Try to infer modelo from master job data using best-available fields."""
    resolved = resolve_job_row_identity(row)
    car = (resolved.get('carro') or '').strip()
    version = (resolved.get('versao') or '').strip()
    if version:
        return version.upper()
    if car:
        return car.upper()
    for key in ('versao', 'aps', 'titulo_op', 'grupo_envio'):
        val = (resolved.get(key) or '').strip()
        if val:
            return val
    return ''


def _lookup_model_from_master_by_part(part_number: str) -> str:
    pn = (part_number or '').strip()
    if not pn:
        return ''
    target = pn.upper()
    try:
        for row in get_master_rows():
            pn_row = (row.get('part_number') or '').strip().upper()
            if pn_row == target:
                return _infer_model_from_master(row)
    except Exception:
        return ''
    return ''


def _melhoria_bp_map(bqri_keys: set[str] | None = None, *, _ensure_master_table, get_conn) -> dict[str, str]:
    keys = {_cadastro_bqri_key(key) for key in (bqri_keys or set()) if _cadastro_bqri_key(key)}
    if bqri_keys is not None and not keys:
        return {}

    _ensure_master_table('melhoria')
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        mapping: dict[str, str] = {}
        for table_name in ('bd_sqe_lm_melhoria', 'bd_sqe_lm_melhoria_arquivo'):
            cur.execute(
                f"""
                SELECT BQR, COALESCE(BreakPoint, '')
                FROM {table_name}
                WHERE TRIM(COALESCE(BQR, '')) <> ''
                ORDER BY row_ID DESC
                """
            )
            for row in cur.fetchall() or []:
                key = _cadastro_bqri_key(row[0])
                if not key or key in mapping:
                    continue
                if keys and key not in keys:
                    continue
                mapping[key] = str(row[1] or '').strip()
        return mapping
    finally:
        conn.close()


def sync_cadastro_retr_insp_bp(*, _melhoria_bp_map, ensure_cadastro_retr_insp_table, get_conn) -> int:
    """Keep atividade BP derived from the current melhoria master list by BQRI."""
    ensure_cadastro_retr_insp_table()
    ensure_cadastro_retr_insp_archive_table()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        tables = ('bd_cadastro_retr_insp', 'bd_cadastros_retr_insp_arquivo')
        bqri_keys: set[str] = set()
        table_rows: dict[str, list[tuple[int, str, str]]] = {}
        for table_name in tables:
            cur.execute(f"SELECT ID, COALESCE(bqri, ''), COALESCE(bp, '') FROM {table_name}")
            rows = [(int(row[0]), str(row[1] or ''), str(row[2] or '')) for row in (cur.fetchall() or [])]
            table_rows[table_name] = rows
            bqri_keys.update(_cadastro_bqri_key(row[1]) for row in rows if _cadastro_bqri_key(row[1]))

        bp_map = _melhoria_bp_map(bqri_keys)
        updated = 0
        for table_name, rows in table_rows.items():
            for row_id, bqri, current_bp in rows:
                new_bp = bp_map.get(_cadastro_bqri_key(bqri), '')
                if str(current_bp or '') == new_bp:
                    continue
                cur.execute(f"UPDATE {table_name} SET bp = ? WHERE ID = ?", (new_bp, row_id))
                updated += cur.rowcount or 0
        if updated:
            conn.commit()
        return updated
    finally:
        conn.close()


def _sync_activity_to_launches_on_cursor(cur, activity: dict, *, db_takttime) -> dict:
    display_id = str(activity.get('display_id') or '').strip()
    if not display_id:
        return {'retrabalho': 0, 'inspecao': 0, 'total': 0}

    code = str(activity.get('code') or '').strip()
    cur.execute(
        f'''
        SELECT tempo
          FROM {db_takttime.TABLE_NAME}
         WHERE UPPER(TRIM(COALESCE(code, ''))) = UPPER(TRIM(?))
         LIMIT 1
        ''',
        (code,),
    )
    tempo_row = cur.fetchone()
    tempo = str(tempo_row[0] or '').strip() if tempo_row else None

    sync_values = {
        'part_number': str(activity.get('part_number') or '').strip(),
        'part_name': str(activity.get('part_name') or '').strip(),
        'modelo': str(activity.get('modelo') or '').strip(),
        'marca': str(activity.get('marca') or '').strip().upper(),
        'prob': str(activity.get('problema') or '').strip(),
        'code': code,
        'predio': str(activity.get('predio') or '').strip(),
    }
    if tempo is not None:
        sync_values['tempo'] = tempo

    display_key = display_id.upper()
    if display_key.endswith('/REP'):
        table_specs = (('retrabalho', 'bd_inputdados_retrabalho'),)
    elif display_key.endswith('/INSP'):
        table_specs = (('inspecao', 'bd_inputdados_inspecao'),)
    else:
        table_specs = (
            ('retrabalho', 'bd_inputdados_retrabalho'),
            ('inspecao', 'bd_inputdados_inspecao'),
        )

    result = {'retrabalho': 0, 'inspecao': 0, 'total': 0}
    columns = list(sync_values)
    values = [sync_values[column] for column in columns]
    assignments = ', '.join(f'{column} = ?' for column in columns)
    changed_clause = ' OR '.join(f'COALESCE({column}, "") <> ?' for column in columns)
    for result_key, table_name in table_specs:
        cur.execute(
            f'''
            UPDATE {table_name}
               SET {assignments}
             WHERE selected_id = ? COLLATE NOCASE
               AND ({changed_clause})
            ''',
            values + [display_id] + values,
        )
        changed = max(int(cur.rowcount or 0), 0)
        result[result_key] = changed
        result['total'] += changed
    return result


def sync_cadastro_activities_to_launches(*, _ensure_activity_launch_sync_dependencies, _sync_activity_to_launches_on_cursor, ensure_cadastro_retr_insp_table, get_conn) -> dict:
    ensure_cadastro_retr_insp_table()
    _ensure_activity_launch_sync_dependencies()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            '''
            SELECT display_id, Marca AS marca, modelo, part_number, part_name, problema, code, predio
              FROM bd_cadastro_retr_insp
             WHERE TRIM(COALESCE(display_id, '')) <> ''
            '''
        )
        activities = [dict(row) for row in cur.fetchall() or []]
        cur.execute('BEGIN IMMEDIATE')
        result = {'retrabalho': 0, 'inspecao': 0, 'total': 0}
        for activity in activities:
            activity_result = _sync_activity_to_launches_on_cursor(cur, activity)
            result['retrabalho'] += activity_result['retrabalho']
            result['inspecao'] += activity_result['inspecao']
            result['total'] += activity_result['total']
        conn.commit()
        result['activities_checked'] = len(activities)
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _list_cadastro_retr_insp(*, _activity_asset_meta, ensure_cadastro_retr_insp_table, get_conn) -> list[dict]:
    ensure_cadastro_retr_insp_table()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT ID, display_id, Marca, modelo, part_number, part_name, problema, code, bqri, bp, predio, it_asset_id, video_rep_asset_id "
            "FROM bd_cadastro_retr_insp ORDER BY ID DESC"
        )
        rows = cur.fetchall()
        asset_map = get_operational_asset_map([row[11] for row in rows] + [row[12] for row in rows])
        return [
            {
                'id': r[0],
                'display_id': r[1],
                'marca': (r[2] or '').upper(),
                'modelo': r[3],
                'part_number': r[4],
                'part_name': r[5],
                'problema': r[6],
                'code': r[7],
                'bqri': r[8],
                'bp': r[9],
                'predio': r[10],
                'it_asset_id': _activity_asset_meta(asset_map, r[11])['id'],
                'it_asset_label': _activity_asset_meta(asset_map, r[11])['label'],
                'it_asset_name': _activity_asset_meta(asset_map, r[11])['original_name'],
                'it_asset_url': _activity_asset_meta(asset_map, r[11])['url'],
                'video_rep_asset_id': _activity_asset_meta(asset_map, r[12])['id'],
                'video_rep_asset_label': _activity_asset_meta(asset_map, r[12])['label'],
                'video_rep_asset_name': _activity_asset_meta(asset_map, r[12])['original_name'],
                'video_rep_asset_url': _activity_asset_meta(asset_map, r[12])['url'],
            }
            for r in rows
        ]
    finally:
        conn.close()


def _list_cadastro_retr_insp_archive(*, _activity_asset_meta, get_conn) -> list[dict]:
    ensure_cadastro_retr_insp_archive_table()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT ID, display_id, Marca, modelo, part_number, part_name, problema, code, bqri, bp, predio, it_asset_id, video_rep_asset_id, archived_at "
            "FROM bd_cadastros_retr_insp_arquivo ORDER BY ID DESC"
        )
        rows = cur.fetchall()
        asset_map = get_operational_asset_map([row[11] for row in rows] + [row[12] for row in rows])
        return [
            {
                'id': r[0],
                'display_id': r[1],
                'marca': (r[2] or '').upper(),
                'modelo': r[3],
                'part_number': r[4],
                'part_name': r[5],
                'problema': r[6],
                'code': r[7],
                'bqri': r[8],
                'bp': r[9],
                'predio': r[10],
                'it_asset_id': _activity_asset_meta(asset_map, r[11])['id'],
                'it_asset_label': _activity_asset_meta(asset_map, r[11])['label'],
                'it_asset_name': _activity_asset_meta(asset_map, r[11])['original_name'],
                'it_asset_url': _activity_asset_meta(asset_map, r[11])['url'],
                'video_rep_asset_id': _activity_asset_meta(asset_map, r[12])['id'],
                'video_rep_asset_label': _activity_asset_meta(asset_map, r[12])['label'],
                'video_rep_asset_name': _activity_asset_meta(asset_map, r[12])['original_name'],
                'video_rep_asset_url': _activity_asset_meta(asset_map, r[12])['url'],
                'archived_at': r[13],
            }
            for r in rows
        ]
    finally:
        conn.close()


def _next_display_id(tipo: str, *, ensure_cadastro_retr_insp_table, get_conn) -> str:
    """Return next sequential display ID for retrabalho/inspecao as N/REP or N/INSP."""
    ensure_cadastro_retr_insp_table()
    suffix = 'REP' if tipo == 'retrabalho' else 'INSP'
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("SELECT display_id FROM bd_cadastro_retr_insp WHERE display_id LIKE ?", (f'%/{suffix}',))
        max_n = 0
        for row in cur.fetchall():
            val = row[0] or ''
            num_part = val.split('/', 1)[0]
            try:
                n = int(num_part)
                if n > max_n:
                    max_n = n
            except Exception:
                continue
        return f"{max_n + 1}/{suffix}"
    finally:
        conn.close()


def _falha_atividade(part_number, part_name, problema, code) -> str | None:
    return primeira_falha([
        (part_number and part_name, 'Part number e part name são obrigatórios.'),
        (problema, 'Problema é obrigatório.'),
        (code, 'Código é obrigatório.'),
    ])


def cadastro_atividade_save(corpo_json, *, _coerce_activity_asset_id, _lookup_model_from_master_by_part, _marca_for_part, _next_display_id, ensure_cadastro_retr_insp_table, get_conn):
    ensure_cadastro_retr_insp_table()
    payload = corpo_json or {}
    tipo = (payload.get('tipo') or '').strip().lower()
    marca = (payload.get('marca') or '').strip().upper()
    part_number = (payload.get('part_number') or '').strip()
    modelo = (payload.get('modelo') or '').strip() or _lookup_model_from_master_by_part(part_number)
    part_name = (payload.get('part_name') or '').strip()
    problema = (payload.get('problema') or '').strip()
    code = (payload.get('code') or '').strip()
    predio = (payload.get('predio') or '').strip()
    try:
        it_asset_id = _coerce_activity_asset_id(payload.get('it_asset_id'), 'it')
        video_rep_asset_id = _coerce_activity_asset_id(payload.get('video_rep_asset_id'), 'video_rep')
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400

    falha = primeira_falha([(tipo in ('retrabalho', 'inspecao'), 'Tipo inválido.')]) or _falha_atividade(part_number, part_name, problema, code)
    if falha:
        return {'ok': False, 'error': falha}, 400

    marca = _marca_for_part(part_number, marca)
    display_id = _next_display_id(tipo)

    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO bd_cadastro_retr_insp (
                display_id, Marca, modelo, part_number, part_name, problema, code, bqri, bp, predio, it_asset_id, video_rep_asset_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, '', '', ?, ?, ?)
            """,
            (display_id, marca, modelo, part_number, part_name, problema, code, predio, it_asset_id, video_rep_asset_id),
        )
        conn.commit()
    finally:
        conn.close()

    return {'ok': True, 'display_id': display_id}, 200


def cadastro_atividade_update(activity_id, corpo_json, *, _bp_for_bqri, _coerce_activity_asset_id, _ensure_activity_launch_sync_dependencies, _marca_for_part, _sync_activity_to_launches_on_cursor, ensure_cadastro_retr_insp_table, get_conn):
    ensure_cadastro_retr_insp_table()
    _ensure_activity_launch_sync_dependencies()
    payload = corpo_json or {}
    marca = (payload.get('marca') or '').strip().upper()
    modelo_raw = payload.get('modelo', None)
    modelo = (modelo_raw or '').strip()
    part_number = (payload.get('part_number') or '').strip()
    part_name = (payload.get('part_name') or '').strip()
    problema = (payload.get('problema') or '').strip()
    code = (payload.get('code') or '').strip()
    bqri = (payload.get('bqri') or '').strip()
    predio = (payload.get('predio') or '').strip()
    try:
        it_asset_id = _coerce_activity_asset_id(payload.get('it_asset_id'), 'it')
        video_rep_asset_id = _coerce_activity_asset_id(payload.get('video_rep_asset_id'), 'video_rep')
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400

    falha = _falha_atividade(part_number, part_name, problema, code)
    if falha:
        return {'ok': False, 'error': falha}, 400

    marca = _marca_for_part(part_number, marca)
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("SELECT display_id, modelo FROM bd_cadastro_retr_insp WHERE ID = ?", (activity_id,))
        existing = cur.fetchone()
        if not existing:
            return {'ok': False, 'error': 'Registro não encontrado.'}, 404
        display_id = str(existing[0] or '').strip()
        current_modelo = (existing[1] or '') if existing else ''
        if modelo_raw is None:
            modelo = current_modelo
        cur.execute(
            """
            UPDATE bd_cadastro_retr_insp
            SET Marca = ?, modelo = ?, part_number = ?, part_name = ?, problema = ?, code = ?, bqri = ?, bp = ?, predio = ?,
                it_asset_id = ?, video_rep_asset_id = ?
            WHERE ID = ?
            """,
            (marca, modelo, part_number, part_name, problema, code, bqri, _bp_for_bqri(bqri), predio, it_asset_id, video_rep_asset_id, activity_id),
        )
        sync_result = _sync_activity_to_launches_on_cursor(cur, {
            'display_id': display_id,
            'marca': marca,
            'modelo': modelo,
            'part_number': part_number,
            'part_name': part_name,
            'problema': problema,
            'code': code,
            'predio': predio,
        })
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return {'ok': True, 'sync': sync_result}, 200


def cadastro_atividade_delete(activity_id, *, ensure_cadastro_retr_insp_table, get_conn):
    ensure_cadastro_retr_insp_table()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM bd_cadastro_retr_insp WHERE ID = ?", (activity_id,))
        if cur.rowcount == 0:
            return {'ok': False, 'error': 'Registro não encontrado.'}, 404
        conn.commit()
    finally:
        conn.close()

    return {'ok': True}, 200


def cadastro_atividade_archive(activity_id, *, brasilia_isoformat, ensure_cadastro_retr_insp_archive_table, ensure_cadastro_retr_insp_table, get_conn):
    ensure_cadastro_retr_insp_table()
    ensure_cadastro_retr_insp_archive_table()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT display_id, Marca, modelo, part_number, part_name, problema, code, bqri, bp, predio, it_asset_id, video_rep_asset_id FROM bd_cadastro_retr_insp WHERE ID = ?",
            (activity_id,),
        )
        row = cur.fetchone()
        if not row:
            return {'ok': False, 'error': 'Registro não encontrado.'}, 404

        cur.execute(
            """
            INSERT INTO bd_cadastros_retr_insp_arquivo (
                display_id, Marca, modelo, part_number, part_name, problema, code, bqri, bp, predio, it_asset_id, video_rep_asset_id, archived_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row[0],
                (row[1] or '').upper(),
                row[2],
                row[3],
                row[4],
                row[5],
                row[6],
                row[7],
                row[8],
                row[9],
                row[10],
                row[11],
                brasilia_isoformat(),
            ),
        )
        cur.execute("DELETE FROM bd_cadastro_retr_insp WHERE ID = ?", (activity_id,))
        conn.commit()
    finally:
        conn.close()

    return {'ok': True}, 200


def cadastro_atividade_archive_delete(activity_id, *, get_conn):
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM bd_cadastros_retr_insp_arquivo WHERE ID = ?", (activity_id,))
        if cur.rowcount == 0:
            return {'ok': False, 'error': 'Registro não encontrado.'}, 404
        conn.commit()
    finally:
        conn.close()

    return {'ok': True}, 200
