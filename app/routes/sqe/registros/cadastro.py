import re
import io
from app.report_translation import translate as translate_report_text
from flask import render_template, request, jsonify, session, url_for
from app.routes import bp, login_required
from . import db_takttime
from openpyxl import load_workbook
from app.db_sqlite import get_conn, init_sqe
from app.sqe_operational_assets import get_operational_asset, get_operational_asset_map
from app.routes.banco_dados.job_carros_model import get_master_rows, resolve_job_row_identity
from app.routes.sqe.administrativo.lista_mestra import _ensure_master_table
from app.timezone_utils import brasilia_isoformat


@bp.route('/sqe/registros/cadastro')
@login_required
def sq_registros_cadastro():
    return render_template('sqe/registros/cadastro.html', system_name='sqe')


@bp.get('/sqe/registros/cadastro/takttime')
@login_required
def sq_registros_cadastro_list():
    ensure_cadastro_retr_insp_table()
    sync_cadastro_retr_insp_bp()
    sync_cadastro_activities_to_launches()
    items = db_takttime.list_all()
    atividades = _annotate_activities_nacional(_list_cadastro_retr_insp())
    atividades_arquivadas = _annotate_activities_nacional(_list_cadastro_retr_insp_archive())
    return jsonify({'items': items, 'atividades': atividades, 'atividades_arquivadas': atividades_arquivadas})


def _annotate_activities_nacional(atividades: list[dict]) -> list[dict]:
    """PN do Job Allotment Nacional (inclusive peça não cadastrada, job_nc_*) é exibido como marca NACIONAL.

    Também marca is_nacional: no Lançamento o lote é livre (sem regra de lote Chery/Changan).
    Atividades antigas gravadas com a marca da montadora passam a aparecer como NACIONAL sem alterar o banco.
    """
    try:
        from app.routes.nacionais.banco_dados import get_nacionais_part_numbers

        nacionais = get_nacionais_part_numbers([item.get('part_number') for item in atividades])
    except Exception:
        nacionais = set()
    for item in atividades:
        is_nacional = str(item.get('part_number') or '').strip().upper() in nacionais
        item['is_nacional'] = is_nacional
        if is_nacional:
            item['marca'] = 'NACIONAL'
    return atividades


def _marca_for_part(part_number: str, marca: str) -> str:
    from app.routes.nacionais.banco_dados import resolve_marca_nacional

    return resolve_marca_nacional(part_number, marca).upper()


@bp.get('/sqe/registros/cadastro/atividades')
@login_required
def sq_registros_cadastro_atividades():
    """Expose only the active bd_cadastro_retr_insp list (used by lançamento)."""
    ensure_cadastro_retr_insp_table()
    sync_cadastro_retr_insp_bp()
    sync_cadastro_activities_to_launches()
    atividades = _annotate_activities_nacional(_list_cadastro_retr_insp())
    return jsonify({'atividades': atividades})


@bp.get('/sqe/registros/cadastro/job_master')
@login_required
def sq_registros_cadastro_job_master():
    """Expose Master job list for peça seleção (frontend wizard)."""
    brand_filter = (request.args.get('brand') or '').strip().lower()
    rows = get_master_rows()
    items = []
    for r in rows:
        resolved = resolve_job_row_identity(r)
        if brand_filter and resolved.get('marca') != brand_filter:
            continue
        items.append({
            'seq': resolved.get('seq'),
            'predio': resolved.get('predio'),
            'aps': resolved.get('aps'),
            'titulo_op': resolved.get('titulo_op'),
            'part_number': resolved.get('part_number'),
            'part_name': resolved.get('part_name'),
            'part_name_eng': resolved.get('part_name_eng'),
            'versao': resolved.get('versao'),
            'estacao': resolved.get('estacao'),
            'lado': resolved.get('lado'),
            'grupo_envio': resolved.get('grupo_envio'),
            'imagem_url': resolved.get('imagem_url'),
            'marca': resolved.get('marca'),
            'carro': resolved.get('carro'),
            'brand_key': resolved.get('marca'),
            'brand_name': resolved.get('marca_label'),
            'modelo': resolved.get('carro') or _infer_model_from_master(resolved),
        })
    try:
        from app.routes.nacionais.banco_dados import annotate_nacionais_parts
        annotate_nacionais_parts(items)
    except Exception:
        pass
    return jsonify({'items': items})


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


def _activity_asset_meta(asset_map: dict[int, dict], asset_id: object) -> dict:
    try:
        normalized_id = int(asset_id or 0)
    except Exception:
        normalized_id = 0
    asset = asset_map.get(normalized_id) if normalized_id > 0 else None
    if not asset:
        return {
            'id': None,
            'label': '',
            'original_name': '',
            'url': '',
        }
    label = str(asset.get('title') or asset.get('original_name') or '').strip()
    return {
        'id': int(asset.get('id') or normalized_id),
        'label': label,
        'original_name': str(asset.get('original_name') or '').strip(),
        'url': url_for('main.sq_adm_instrucoes_trabalho_download_asset', asset_id=int(asset['id'])),
    }


def _list_melhoria_bqrs_by_part_number(part_number: str) -> list[dict]:
    normalized_part_number = str(part_number or '').strip()
    if not normalized_part_number:
        return []

    _ensure_master_table('melhoria')
    model_label = _lookup_model_from_master_by_part(normalized_part_number)

    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        seen: set[str] = set()
        items: list[dict] = []
        queries = (
            """
                        SELECT row_ID, BQR, [Status Melhoria], [Part Number], [Part Name], COALESCE(Observacoes, ''), COALESCE([Causa Raiz], ''), COALESCE(BreakPoint, '')
            FROM bd_sqe_lm_melhoria
            WHERE UPPER(TRIM(COALESCE([Part Number], ''))) = UPPER(TRIM(?))
              AND TRIM(COALESCE(BQR, '')) <> ''
            ORDER BY row_ID DESC
            """,
            """
                        SELECT row_ID, BQR, [Status Melhoria], [Part Number], [Part Name], COALESCE(Observacoes, ''), COALESCE([Causa Raiz], ''), COALESCE(BreakPoint, '')
            FROM bd_sqe_lm_melhoria_arquivo
            WHERE UPPER(TRIM(COALESCE([Part Number], ''))) = UPPER(TRIM(?))
              AND TRIM(COALESCE(BQR, '')) <> ''
            ORDER BY row_ID DESC
            """,
        )

        for sql in queries:
            cur.execute(sql, (normalized_part_number,))
            for row in cur.fetchall() or []:
                bqr = str((row[1] if len(row) > 1 else '') or '').strip()
                if not bqr:
                    continue
                bqr_key = bqr.upper()
                if bqr_key in seen:
                    continue
                seen.add(bqr_key)
                status = str((row[2] if len(row) > 2 else '') or '').strip()
                part_number_value = str((row[3] if len(row) > 3 else '') or normalized_part_number).strip()
                part_name = str((row[4] if len(row) > 4 else '') or '').strip()
                observacoes = str((row[5] if len(row) > 5 else '') or '').strip()
                causa_raiz = str((row[6] if len(row) > 6 else '') or '').strip()
                bp = str((row[7] if len(row) > 7 else '') or '').strip()
                items.append({
                    'bqr': bqr,
                    'part_number': part_number_value or normalized_part_number,
                    'modelo': model_label,
                    'descricao': observacoes or causa_raiz,
                    'part_name': part_name,
                    'status_melhoria': status,
                    'bp': bp,
                    'label': bqr,
                })

        return items
    finally:
        conn.close()


@bp.get('/sqe/registros/cadastro/melhoria-bqrs')
@login_required
def sq_registros_cadastro_melhoria_bqrs():
    part_number = str(request.args.get('part_number') or '').strip()
    if not part_number:
        return jsonify({'ok': False, 'error': 'Part number é obrigatório.'}), 400
    return jsonify({'ok': True, 'items': _list_melhoria_bqrs_by_part_number(part_number)})


def _cadastro_bqri_key(value: object) -> str:
    return str(value or '').strip().upper()


def _melhoria_bp_map(bqri_keys: set[str] | None = None) -> dict[str, str]:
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


def _bp_for_bqri(bqri: object) -> str:
    key = _cadastro_bqri_key(bqri)
    if not key:
        return ''
    return _melhoria_bp_map({key}).get(key, '')


def sync_cadastro_retr_insp_bp() -> int:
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


@bp.post('/sqe/registros/cadastro/atividade')
@login_required
def sq_registros_cadastro_atividade_save():
    ensure_cadastro_retr_insp_table()
    payload = request.get_json(silent=True) or {}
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
        return jsonify({'ok': False, 'error': str(exc)}), 400

    if tipo not in ('retrabalho', 'inspecao'):
        return jsonify({'ok': False, 'error': 'Tipo inválido.'}), 400
    if not part_number or not part_name:
        return jsonify({'ok': False, 'error': 'Part number e part name são obrigatórios.'}), 400
    if not problema:
        return jsonify({'ok': False, 'error': 'Problema é obrigatório.'}), 400
    if not code:
        return jsonify({'ok': False, 'error': 'Código é obrigatório.'}), 400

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

    return jsonify({'ok': True, 'display_id': display_id})


@bp.put('/sqe/registros/cadastro/atividade/<int:activity_id>')
@login_required
def sq_registros_cadastro_atividade_update(activity_id: int):
    ensure_cadastro_retr_insp_table()
    _ensure_activity_launch_sync_dependencies()
    payload = request.get_json(silent=True) or {}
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
        return jsonify({'ok': False, 'error': str(exc)}), 400

    if not part_number or not part_name:
        return jsonify({'ok': False, 'error': 'Part number e part name são obrigatórios.'}), 400
    if not problema:
        return jsonify({'ok': False, 'error': 'Problema é obrigatório.'}), 400
    if not code:
        return jsonify({'ok': False, 'error': 'Código é obrigatório.'}), 400

    marca = _marca_for_part(part_number, marca)
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("SELECT display_id, modelo FROM bd_cadastro_retr_insp WHERE ID = ?", (activity_id,))
        existing = cur.fetchone()
        if not existing:
            return jsonify({'ok': False, 'error': 'Registro não encontrado.'}), 404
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

    return jsonify({'ok': True, 'sync': sync_result})


@bp.delete('/sqe/registros/cadastro/atividade/<int:activity_id>')
@login_required
def sq_registros_cadastro_atividade_delete(activity_id: int):
    ensure_cadastro_retr_insp_table()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM bd_cadastro_retr_insp WHERE ID = ?", (activity_id,))
        if cur.rowcount == 0:
            return jsonify({'ok': False, 'error': 'Registro não encontrado.'}), 404
        conn.commit()
    finally:
        conn.close()

    return jsonify({'ok': True})


@bp.post('/sqe/registros/cadastro/atividade/<int:activity_id>/archive')
@login_required
def sq_registros_cadastro_atividade_archive(activity_id: int):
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
            return jsonify({'ok': False, 'error': 'Registro não encontrado.'}), 404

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

    return jsonify({'ok': True})


@bp.delete('/sqe/registros/cadastro/atividade-archive/<int:activity_id>')
@login_required
def sq_registros_cadastro_atividade_archive_delete(activity_id: int):
    ensure_cadastro_retr_insp_archive_table()
    username = (request.cookies.get('username') or '').strip() or (session.get('username') or '').strip() or (request.form.get('username') or '').strip()
    perfil = (request.cookies.get('perfil') or '').strip() or (session.get('perfil') or '').strip() or (request.form.get('perfil') or '').strip()
    if not (_is_admin(username, perfil)):
        return jsonify({'ok': False, 'error': 'Apenas administrador pode excluir arquivados.'}), 403
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM bd_cadastros_retr_insp_arquivo WHERE ID = ?", (activity_id,))
        if cur.rowcount == 0:
            return jsonify({'ok': False, 'error': 'Registro não encontrado.'}), 404
        conn.commit()
    finally:
        conn.close()

    return jsonify({'ok': True})


ALLOWED_ITEMS = [
    'Limpeza', 'Colagem', 'Solda', 'Aquecimento', 'Inspeção',
    'Reparo', 'Montagem/Desmontagem', 'Pintura', 'Polimento', 'Elétrica', 'Outros'
]


@bp.post('/sqe/registros/cadastro/takttime')
@login_required
def sq_registros_cadastro_create():
    ensure_cadastro_retr_insp_table()
    payload = request.get_json(silent=True) or {}
    tipo = (payload.get('tipo') or '').strip().lower()
    item = (payload.get('item') or '').strip()
    conteudo = (payload.get('conteudo') or '').strip()
    atividade = (payload.get('atividade') or '').strip()
    tempo = (payload.get('tempo') or '').strip()

    if tipo not in ('retrabalho', 'inspecao'):
        return jsonify({'ok': False, 'error': 'Tipo deve ser retrabalho ou inspecao.'}), 400
    if item not in ALLOWED_ITEMS:
        return jsonify({'ok': False, 'error': 'Item inválido.'}), 400
    if not atividade:
        return jsonify({'ok': False, 'error': 'Atividade é obrigatória.'}), 400
    if not _valid_hhmmss(tempo):
        return jsonify({'ok': False, 'error': 'Tempo deve estar no formato hh:mm:ss.'}), 400

    prefix = 'C' if tipo == 'retrabalho' else 'I'
    try:
        atividade_eng = _translate_pt_to_en(atividade)
    except Exception as e:
        return jsonify({'ok': False, 'error': f'Tradução indisponível (deep-translator): {e}'}), 503
    created = db_takttime.create_entry(prefix, tipo, item, conteudo, atividade, atividade_eng, tempo)
    created['tipo'] = tipo
    created['item'] = item
    created['conteudo'] = conteudo
    return jsonify({'ok': True, 'item': created})


@bp.put('/sqe/registros/cadastro/takttime/<code>')
@login_required
def sq_registros_cadastro_update(code: str):
    ensure_cadastro_retr_insp_table()
    payload = request.get_json(silent=True) or {}
    tipo = (payload.get('tipo') or '').strip().lower()
    item = (payload.get('item') or '').strip()
    conteudo = (payload.get('conteudo') or '').strip()
    atividade = (payload.get('atividade') or '').strip()
    tempo = (payload.get('tempo') or '').strip()

    if not code:
        return jsonify({'ok': False, 'error': 'Código é obrigatório.'}), 400
    if tipo not in ('retrabalho', 'inspecao'):
        return jsonify({'ok': False, 'error': 'Tipo deve ser retrabalho ou inspecao.'}), 400
    if item not in ALLOWED_ITEMS:
        return jsonify({'ok': False, 'error': 'Item inválido.'}), 400
    if not atividade:
        return jsonify({'ok': False, 'error': 'Atividade é obrigatória.'}), 400
    if not _valid_hhmmss(tempo):
        return jsonify({'ok': False, 'error': 'Tempo deve estar no formato hh:mm:ss.'}), 400

    try:
        atividade_eng = _translate_pt_to_en(atividade)
    except Exception as e:
        return jsonify({'ok': False, 'error': f'Tradução indisponível (deep-translator): {e}'}), 503
    db_takttime.upsert(code, tipo, item, conteudo, atividade, atividade_eng, tempo)
    sync_result = _sync_tempo_to_launches(code, tempo)
    return jsonify({'ok': True, 'item': {
        'code': code,
        'tipo': tipo,
        'item': item,
        'conteudo': conteudo,
        'atividade': atividade,
        'atividade_eng': atividade_eng,
        'tempo': tempo,
    }, 'sync': sync_result})


@bp.delete('/sqe/registros/cadastro/takttime/<code>')
@login_required
def sq_registros_cadastro_delete(code: str):
    ensure_cadastro_retr_insp_table()
    if not code:
        return jsonify({'ok': False, 'error': 'Código é obrigatório.'}), 400
    deleted = db_takttime.delete(code)
    if not deleted:
        return jsonify({'ok': False, 'error': 'Código não encontrado.'}), 404
    return jsonify({'ok': True})


def _ensure_activity_launch_sync_dependencies() -> None:
    from app.routes.sqe.registros.lancamento import ensure_input_inspecao_table, ensure_input_retrabalho_table

    ensure_input_retrabalho_table()
    ensure_input_inspecao_table()
    db_takttime.ensure_schema()


def _sync_activity_to_launches_on_cursor(cur, activity: dict) -> dict:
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


def sync_cadastro_activities_to_launches() -> dict:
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


def _sync_tempo_to_launches(code: str, tempo: str) -> dict:
    normalized_code = str(code or '').strip()
    if not normalized_code:
        return {'retrabalho': 0, 'inspecao': 0, 'total': 0}

    from app.routes.sqe.registros.lancamento import ensure_input_inspecao_table, ensure_input_retrabalho_table

    ensure_input_retrabalho_table()
    ensure_input_inspecao_table()

    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        cur.execute(
            """
            UPDATE bd_inputdados_retrabalho
            SET tempo = ?
            WHERE UPPER(TRIM(COALESCE(code, ''))) = UPPER(TRIM(?))
            """,
            (tempo, normalized_code),
        )
        retrabalho_count = cur.rowcount if cur.rowcount is not None and cur.rowcount > 0 else 0

        cur.execute(
            """
            UPDATE bd_inputdados_inspecao
            SET tempo = ?
            WHERE UPPER(TRIM(COALESCE(code, ''))) = UPPER(TRIM(?))
            """,
            (tempo, normalized_code),
        )
        inspecao_count = cur.rowcount if cur.rowcount is not None and cur.rowcount > 0 else 0
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return {
        'retrabalho': retrabalho_count,
        'inspecao': inspecao_count,
        'total': retrabalho_count + inspecao_count,
    }


@bp.post('/sqe/registros/cadastro/takttime/upload')
@login_required
def sq_registros_cadastro_upload():
    ensure_cadastro_retr_insp_table()
    # Apenas admin pode importar
    username = (request.cookies.get('username') or '').strip() or (session.get('username') or '').strip() or (request.form.get('username') or '').strip()
    perfil = (request.cookies.get('perfil') or '').strip() or (session.get('perfil') or '').strip() or (request.form.get('perfil') or '').strip()
    if not (_is_admin(username, perfil)):
        return jsonify({'ok': False, 'error': 'Apenas administrador pode importar.'}), 403

    file = request.files.get('file')
    if not file:
        return jsonify({'ok': False, 'error': 'Arquivo não enviado.'}), 400
    if not file.filename.lower().endswith('.xlsx'):
        return jsonify({'ok': False, 'error': 'Envie um arquivo .xlsx.'}), 400

    replace = (request.form.get('replace') or '').lower() in ('1', 'true', 'yes', 'on')

    try:
        data = file.read()
        wb = load_workbook(io.BytesIO(data), data_only=True)
        ws = wb.active
    except Exception:
        return jsonify({'ok': False, 'error': 'Não foi possível ler o arquivo.'}), 400

    # Espera cabeçalhos conhecidos
    headers_expected = ['code', 'tipo', 'item', 'conteudo', 'atividade', 'atividade_eng', 'tempo']
    header_row = [_normalize_header(c.value) for c in next(ws.iter_rows(min_row=1, max_row=1)) if str(c.value or '').strip()]
    if header_row[: len(headers_expected)] != headers_expected:
        return jsonify({'ok': False, 'error': f'Cabeçalhos inválidos. Esperado: {", ".join(headers_expected)}'}), 400

    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        code, tipo, item, conteudo, atividade, atividade_eng, tempo = [(v or '') for v in row[:7]]
        code = str(code).strip()
        tipo = str(tipo).strip().lower()
        item = str(item).strip()
        conteudo = str(conteudo).strip()
        atividade = str(atividade).strip()
        atividade_eng = str(atividade_eng).strip()

        # Auto-translate if English activity is missing
        if not atividade_eng:
            try:
                atividade_eng = _translate_pt_to_en(atividade)
            except Exception as e:
                return jsonify({'ok': False, 'error': f'Tradução indisponível na linha {code or "(sem code)"}: {e}'}), 503
        tempo = str(tempo).strip()

        if not code:
            return jsonify({'ok': False, 'error': 'Linha sem code informado.'}), 400
        if tipo not in ('retrabalho', 'inspecao'):
            return jsonify({'ok': False, 'error': f'Tipo inválido para {code}.'}), 400
        if item not in ALLOWED_ITEMS:
            return jsonify({'ok': False, 'error': f'Item inválido para {code}.'}), 400
        if not atividade:
            return jsonify({'ok': False, 'error': f'Atividade obrigatória para {code}.'}), 400
        if not _valid_hhmmss(tempo):
            return jsonify({'ok': False, 'error': f'Tempo inválido para {code} (use hh:mm:ss).'}), 400
        rows.append({
            'code': code,
            'tipo': tipo,
            'item': item,
            'conteudo': conteudo,
            'atividade': atividade,
            'atividade_eng': atividade_eng,
            'tempo': tempo,
        })

    try:
        if replace:
            db_takttime.replace_all(rows)
        else:
            db_takttime.bulk_upsert(rows)
    except Exception:
        return jsonify({'ok': False, 'error': 'Falha ao gravar dados.'}), 500

    return jsonify({'ok': True, 'count': len(rows), 'mode': 'replace' if replace else 'upsert'})


def _valid_hhmmss(value: str) -> bool:
    return bool(re.fullmatch(r"\d{2}:\d{2}:\d{2}", value or ''))


def _normalize_header(value) -> str:
    raw = str(value or '').strip().lower()
    return re.sub(r"\s+", "_", raw)


def _translate_pt_to_en(text: str) -> str:
    """Use the shared translation service for activity names."""
    return translate_report_text(text, source='pt', target='en')


def _is_admin(username: str, perfil: str) -> bool:
    u = (username or '').strip()
    p = (perfil or '').strip()
    return u in {'0000000', 'admin'} or p.lower() == 'administrador'


def ensure_cadastro_retr_insp_table() -> None:
    """Ensure the bd_cadastro_retr_insp table exists with expected columns."""
    init_sqe()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_cadastro_retr_insp (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                display_id TEXT,
                Marca TEXT,
                modelo TEXT,
                part_number TEXT,
                part_name TEXT,
                problema TEXT,
                code TEXT,
                bqri TEXT,
                bp TEXT,
                predio TEXT,
                it_asset_id INTEGER,
                video_rep_asset_id INTEGER
            )
            """
        )
        # add missing display_id if table already existed
        cur.execute("PRAGMA table_info(bd_cadastro_retr_insp)")
        cols = {row[1] for row in cur.fetchall()}
        if 'display_id' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN display_id TEXT")
            cols.add('display_id')
        if 'modelo' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN modelo TEXT")
        if 'predio' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN predio TEXT")
        if 'it_asset_id' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN it_asset_id INTEGER")
            cols.add('it_asset_id')
        if 'video_rep_asset_id' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN video_rep_asset_id INTEGER")
        if 'bp' not in cols:
            cur.execute("ALTER TABLE bd_cadastro_retr_insp ADD COLUMN bp TEXT")
        conn.commit()
    finally:
        conn.close()


def ensure_cadastro_retr_insp_archive_table() -> None:
    """Ensure the archive table exists for atividades arquivadas."""
    init_sqe()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_cadastros_retr_insp_arquivo (
                ID INTEGER PRIMARY KEY AUTOINCREMENT,
                display_id TEXT,
                Marca TEXT,
                modelo TEXT,
                part_number TEXT,
                part_name TEXT,
                problema TEXT,
                code TEXT,
                bqri TEXT,
                bp TEXT,
                predio TEXT,
                it_asset_id INTEGER,
                video_rep_asset_id INTEGER,
                archived_at TEXT
            )
            """
        )
        cur.execute("PRAGMA table_info(bd_cadastros_retr_insp_arquivo)")
        cols = {row[1] for row in cur.fetchall()}
        if 'modelo' not in cols:
            cur.execute("ALTER TABLE bd_cadastros_retr_insp_arquivo ADD COLUMN modelo TEXT")
        if 'predio' not in cols:
            cur.execute("ALTER TABLE bd_cadastros_retr_insp_arquivo ADD COLUMN predio TEXT")
        if 'it_asset_id' not in cols:
            cur.execute("ALTER TABLE bd_cadastros_retr_insp_arquivo ADD COLUMN it_asset_id INTEGER")
            cols.add('it_asset_id')
        if 'video_rep_asset_id' not in cols:
            cur.execute("ALTER TABLE bd_cadastros_retr_insp_arquivo ADD COLUMN video_rep_asset_id INTEGER")
        if 'bp' not in cols:
            cur.execute("ALTER TABLE bd_cadastros_retr_insp_arquivo ADD COLUMN bp TEXT")
        conn.commit()
    finally:
        conn.close()


# Ensure table on import
ensure_cadastro_retr_insp_table()


def _list_cadastro_retr_insp() -> list[dict]:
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


def _list_cadastro_retr_insp_archive() -> list[dict]:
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


def _next_display_id(tipo: str) -> str:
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
