import io
from flask import render_template, request, jsonify, session, url_for
from app.common.bancos import uma_vez_por_banco
from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required
from . import db_takttime
from openpyxl import load_workbook
from app.db_sqlite import get_conn, init_sqe
from app.sqe_operational_assets import get_operational_asset_map
from app.job_carros_model import get_master_rows, resolve_job_row_identity
from app.routes.sqe.administrativo.lista_mestra import _ensure_master_table
from app.timezone_utils import brasilia_isoformat
from app.schema import schema_sqe as _schema_sqe
from app.services.sqe.registros.cadastro import (
    _cadastro_bqri_key,
    _coerce_activity_asset_id,
    _infer_model_from_master,
    _lookup_model_from_master_by_part,
    _normalize_header,
    _translate_pt_to_en,
    _valid_hhmmss,
    ensure_cadastro_retr_insp_archive_table,
)
from app.services.sqe.registros import cadastro as _servico
from app.services.sqe.registros import cadastro as _servico_cadastro
from app.web import responder
from app.services.sqe.registros import cadastro_takttime as _servico_takttime


def _admin_da_requisicao() -> bool:
    # Só o servidor decide: cookies e campos de formulário podem ser editados pelo usuário.
    profile, _perms = get_profile_and_permissions()
    return bool(profile.get('is_admin'))


@bp.route('/sqe/registros/cadastro')
@login_required
def sq_registros_cadastro():
    return render_template('sqe/registros/cadastro.html', system_name='sqe', is_admin=_admin_da_requisicao())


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
                        SELECT row_ID, BQR, status_melhoria, part_number, part_name, COALESCE(Observacoes, ''), COALESCE(causa_raiz, ''), COALESCE(BreakPoint, '')
            FROM bd_sqe_lm_melhoria
            WHERE UPPER(TRIM(COALESCE(part_number, ''))) = UPPER(TRIM(?))
              AND TRIM(COALESCE(BQR, '')) <> ''
            ORDER BY row_ID DESC
            """,
            """
                        SELECT row_ID, BQR, status_melhoria, part_number, part_name, COALESCE(Observacoes, ''), COALESCE(causa_raiz, ''), COALESCE(BreakPoint, '')
            FROM bd_sqe_lm_melhoria_arquivo
            WHERE UPPER(TRIM(COALESCE(part_number, ''))) = UPPER(TRIM(?))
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


def _melhoria_bp_map(bqri_keys: set[str] | None = None) -> dict[str, str]:
    return _servico._melhoria_bp_map(bqri_keys, _ensure_master_table=_ensure_master_table, get_conn=get_conn)


def _bp_for_bqri(bqri: object) -> str:
    key = _cadastro_bqri_key(bqri)
    if not key:
        return ''
    return _melhoria_bp_map({key}).get(key, '')


def sync_cadastro_retr_insp_bp() -> int:
    return _servico.sync_cadastro_retr_insp_bp(
        _melhoria_bp_map=_melhoria_bp_map,
        ensure_cadastro_retr_insp_table=ensure_cadastro_retr_insp_table,
        get_conn=get_conn)


@bp.post('/sqe/registros/cadastro/atividade')
@login_required
def sq_registros_cadastro_atividade_save():
    corpo, status = _servico_cadastro.cadastro_atividade_save(
        corpo_json=request.get_json(silent=True),
        _coerce_activity_asset_id=_coerce_activity_asset_id,
        _lookup_model_from_master_by_part=_lookup_model_from_master_by_part,
        _marca_for_part=_marca_for_part,
        _next_display_id=_next_display_id,
        ensure_cadastro_retr_insp_table=ensure_cadastro_retr_insp_table,
        get_conn=get_conn)
    return responder(corpo, status)


@bp.put('/sqe/registros/cadastro/atividade/<int:activity_id>')
@login_required
def sq_registros_cadastro_atividade_update(activity_id: int):
    corpo, status = _servico_cadastro.cadastro_atividade_update(
        activity_id,
        corpo_json=request.get_json(silent=True),
        _bp_for_bqri=_bp_for_bqri,
        _coerce_activity_asset_id=_coerce_activity_asset_id,
        _ensure_activity_launch_sync_dependencies=_ensure_activity_launch_sync_dependencies,
        _marca_for_part=_marca_for_part,
        _sync_activity_to_launches_on_cursor=_sync_activity_to_launches_on_cursor,
        ensure_cadastro_retr_insp_table=ensure_cadastro_retr_insp_table,
        get_conn=get_conn)
    return responder(corpo, status)


@bp.delete('/sqe/registros/cadastro/atividade/<int:activity_id>')
@login_required
def sq_registros_cadastro_atividade_delete(activity_id: int):
    corpo, status = _servico_cadastro.cadastro_atividade_delete(
        activity_id,
        ensure_cadastro_retr_insp_table=ensure_cadastro_retr_insp_table,
        get_conn=get_conn)
    return responder(corpo, status)


@bp.post('/sqe/registros/cadastro/atividade/<int:activity_id>/archive')
@login_required
def sq_registros_cadastro_atividade_archive(activity_id: int):
    corpo, status = _servico_cadastro.cadastro_atividade_archive(
        activity_id,
        brasilia_isoformat=brasilia_isoformat,
        ensure_cadastro_retr_insp_archive_table=ensure_cadastro_retr_insp_archive_table,
        ensure_cadastro_retr_insp_table=ensure_cadastro_retr_insp_table,
        get_conn=get_conn)
    return responder(corpo, status)


@bp.delete('/sqe/registros/cadastro/atividade-archive/<int:activity_id>')
@login_required
def sq_registros_cadastro_atividade_archive_delete(activity_id: int):
    ensure_cadastro_retr_insp_archive_table()
    if not _admin_da_requisicao():
        return jsonify({'ok': False, 'error': 'Apenas administrador pode excluir arquivados.'}), 403
    corpo, status = _servico_cadastro.cadastro_atividade_archive_delete(
        activity_id,
        get_conn=get_conn)
    return responder(corpo, status)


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
        return jsonify({'ok': False, 'error': f'Tradução indisponível: {e}'}), 503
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
        return jsonify({'ok': False, 'error': f'Tradução indisponível: {e}'}), 503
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
    return _servico._sync_activity_to_launches_on_cursor(cur, activity, db_takttime=db_takttime)


def sync_cadastro_activities_to_launches() -> dict:
    return _servico.sync_cadastro_activities_to_launches(
        _ensure_activity_launch_sync_dependencies=_ensure_activity_launch_sync_dependencies,
        _sync_activity_to_launches_on_cursor=_sync_activity_to_launches_on_cursor,
        ensure_cadastro_retr_insp_table=ensure_cadastro_retr_insp_table,
        get_conn=get_conn)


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
    if not _admin_da_requisicao():
        return jsonify({'ok': False, 'error': 'Apenas administrador pode importar.'}), 403
    corpo, status = _servico_takttime.cadastro_upload(
        form=request.form,
        files=request.files,
        ALLOWED_ITEMS=ALLOWED_ITEMS,
        _normalize_header=_normalize_header,
        _translate_pt_to_en=_translate_pt_to_en,
        _valid_hhmmss=_valid_hhmmss,
        db_takttime=db_takttime)
    return responder(corpo, status)


def ensure_cadastro_retr_insp_table() -> None:
    # DDL em app/schema/schema_sqe.py
    uma_vez_por_banco('cadastro_retr_insp', 'sqe', lambda: _schema_sqe.ensure_cadastro_retr_insp(connect=lambda: get_conn('sqe')))


# Ensure table on import
ensure_cadastro_retr_insp_table()


def _list_cadastro_retr_insp() -> list[dict]:
    return _servico._list_cadastro_retr_insp(
        _activity_asset_meta=_activity_asset_meta,
        ensure_cadastro_retr_insp_table=ensure_cadastro_retr_insp_table,
        get_conn=get_conn)


def _list_cadastro_retr_insp_archive() -> list[dict]:
    return _servico._list_cadastro_retr_insp_archive(
        _activity_asset_meta=_activity_asset_meta,
        get_conn=get_conn)


def _next_display_id(tipo: str) -> str:
    return _servico._next_display_id(
        tipo,
        ensure_cadastro_retr_insp_table=ensure_cadastro_retr_insp_table,
        get_conn=get_conn)
