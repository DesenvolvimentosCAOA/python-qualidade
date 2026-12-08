from __future__ import annotations

import logging
import os
import re

from flask import abort, flash, jsonify, redirect, render_template, request, send_file, session, url_for
try:
    from pillow_heif import register_heif_opener
except (ImportError, OSError):
    register_heif_opener = None
else:
    register_heif_opener()

from app import paths
from app.db_sqlite import get_conn, init_salvage
from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required
from app.job_carros_model import get_job_process_availability
from app.timezone_utils import brasilia_now
from app.services.salvage.registros import (
    _display_date,
    _display_datetime,
    _find_record,
    _safe_photo_name,
    _stage,
)
from app.services.salvage import registros as _servico
from app.services.salvage import registros_acoes as _acoes
from app.services.salvage.registros_acoes import (
    FINAL_DESTINATIONS,
    FINAL_RESULTS,
    ORIGIN_BUILDINGS,
    PART_STATUSES,
    REPAIR_RESULTS,
    REPAIR_TYPE_SUGGESTIONS,
)
from app.web import responder


PHOTO_DIR = paths.SALVAGE_PHOTO_DIR      # QAPP_SALVAGE_PHOTO_DIR ainda vale (ver abaixo)
logger = logging.getLogger(__name__)
ID_PATTERN = re.compile(r'^SVG-\d{4}_[0-9]{2}$')
LEGACY_BQR_PATTERN = re.compile(r'^[A-Z0-9][A-Z0-9_-]{0,79}$')
STAGES = {
    'validacao1': 'Aguardando validação 1',
    'validacao2': 'Aguardando validação final',
    'concluido': 'Concluído',
    'cancelado': 'Cancelado',
}
# Mesma regra de _stage(), em SQL, para filtrar e contar na listagem.
STAGE_SQL = (
    "CASE WHEN arquivado = 1 THEN 'cancelado' "
    "WHEN TRIM(COALESCE(validacao2_em, '')) != '' OR TRIM(COALESCE(validacao_final, '')) != '' THEN 'concluido' "
    "WHEN status_peca = 'Reparo' AND TRIM(COALESCE(validacao1_em, '')) = '' "
    "AND TRIM(COALESCE(reparo, '')) = '' THEN 'validacao1' ELSE 'validacao2' END"
)
PHOTO_FIELDS = {'etiqueta': 'foto_etiqueta', 'peca': 'foto_peca', 'reparo': 'foto_reparo'}
def _photo_dir() -> str:
    return os.environ.get('QAPP_SALVAGE_PHOTO_DIR') or PHOTO_DIR


def _stored_photo_path(record: dict, filename: str) -> str | None:
    return _servico._stored_photo_path(
        record,
        filename,
        LEGACY_BQR_PATTERN=LEGACY_BQR_PATTERN,
        _photo_dir=_photo_dir)


def _available_versions() -> list[dict]:
    return _servico._available_versions(get_job_process_availability=get_job_process_availability)


def _job_part(table_name: str, part_number: str) -> dict | None:
    return _servico._job_part(table_name, part_number, get_conn=get_conn)


def _creation_error(message: str):
    if request.accept_mimetypes.best == 'application/json':
        return jsonify({'ok': False, 'error': message}), 400
    flash(message, 'error')
    return redirect(url_for('main.salvage_registros_gerar_id'))


# Cada etapa é uma página própria do menu Salvage > Registros (endpoint e permissão próprios).
PAGE_ENDPOINTS = {
    'registrar': 'main.salvage_registros_gerar_id',
    'validar': 'main.salvage_registros_validacao',
    'acompanhar': 'main.salvage_registros_historico',
    'cancelar': 'main.salvage_registros_cancelar_ids',
}
PAGE_TITLES = {
    'registrar': 'Gerar ID',
    'validar': 'Validação',
    'acompanhar': 'Histórico',
    'cancelar': 'Cancelar ID',
}


def _render_ids_page(mode: str):
    init_salvage()
    query = request.args.get('q', '').strip()[:100]
    page = max(1, min(request.args.get('page', 1, type=int), 10000))
    stage_filter = request.args.get('etapa', '')
    allowed_stages = {
        'validar': ('validacao1', 'validacao2'),
        'cancelar': ('validacao1', 'validacao2', 'concluido'),
    }.get(mode, tuple(STAGES))
    if stage_filter not in allowed_stages:
        stage_filter = ''
    records = []
    total = 0
    counts = {key: 0 for key in STAGES}
    selected = None
    conn = get_conn('salvage')
    try:
        union = ' UNION ALL '.join(
            f'SELECT id_svg, part_numer, Part_name, carro, modelo, data, quantidade, '
            f'status_peca, defeito, reparo, validacao1_em, validacao_final, validacao2_em, '
            f'destino_final, eficiencia_reparo, {1 if table == "bd_svg_arquivo" else 0} AS arquivado '
            f'FROM "{table}"'
            for table in ('bd_svg_registros', 'bd_svg_arquivo')
        )
        staged = f'SELECT *, {STAGE_SQL} AS etapa FROM ({union})'
        for row in conn.execute(f'SELECT etapa, COUNT(*) FROM ({staged}) GROUP BY etapa').fetchall():
            counts[row[0]] = row[1]
        if mode in {'validar', 'acompanhar', 'cancelar'}:
            stages = (stage_filter,) if stage_filter else allowed_stages
            where = [f'etapa IN ({", ".join("?" for _ in stages)})']
            params = list(stages)
            if query:
                where.append('(id_svg LIKE ? OR part_numer LIKE ? OR Part_name LIKE ?)')
                params.extend((f'%{query}%',) * 3)
            filter_sql = ' WHERE ' + ' AND '.join(where)
            # Fila de validação: mais antigos primeiro; histórico e cancelamento: mais recentes primeiro.
            order = 'data ASC, id_svg ASC' if mode == 'validar' else 'data DESC, id_svg DESC'
            total = conn.execute(f'SELECT COUNT(*) FROM ({staged}){filter_sql}', params).fetchone()[0]
            records = [dict(row) for row in conn.execute(
                f'SELECT * FROM ({staged}){filter_sql} ORDER BY {order} LIMIT 25 OFFSET ?',
                (*params, (page - 1) * 25),
            ).fetchall()]
            record_id = request.args.get('view', '')
            if mode in {'validar', 'acompanhar'} and ID_PATTERN.fullmatch(record_id):
                selected = _find_record(conn, record_id)
                if selected:
                    selected['etapa'] = _stage(selected)
    finally:
        conn.close()
    return render_template(
        'salvage/registros_ids.html', system_name='salvage', mode=mode,
        page_endpoint=PAGE_ENDPOINTS[mode], page_title=PAGE_TITLES[mode],
        records=records, total=total, page=page, query=query, selected=selected,
        stage_filter=stage_filter, allowed_stages=allowed_stages, stages=STAGES, counts=counts,
        origin_buildings=ORIGIN_BUILDINGS, part_statuses=PART_STATUSES,
        repair_results=REPAIR_RESULTS, repair_types=REPAIR_TYPE_SUGGESTIONS,
        final_results=FINAL_RESULTS, final_destinations=FINAL_DESTINATIONS,
        today=brasilia_now().date().isoformat(),
        can_delete=bool(get_profile_and_permissions()[0].get('is_admin')),
        display_date=_display_date, display_datetime=_display_datetime,
    )


@bp.get('/salvage/registros/gerar-id')
@login_required
def salvage_registros_gerar_id():
    return _render_ids_page('registrar')


@bp.get('/salvage/registros/validacao')
@login_required
def salvage_registros_validacao():
    return _render_ids_page('validar')


@bp.get('/salvage/registros/historico')
@login_required
def salvage_registros_historico():
    return _render_ids_page('acompanhar')


@bp.get('/salvage/registros/cancelar')
@login_required
def salvage_registros_cancelar_ids():
    return _render_ids_page('cancelar')


@bp.get('/salvage/registros/ids')
@login_required
def salvage_registros_ids():
    """Endereço antigo (página única com ?modo=): redireciona para a página separada equivalente."""
    mode = request.args.get('modo', '')
    endpoint = PAGE_ENDPOINTS.get(mode, PAGE_ENDPOINTS['acompanhar'])
    kept = {key: request.args[key] for key in ('q', 'etapa', 'page', 'view') if request.args.get(key)}
    return redirect(url_for(endpoint, **kept))


@bp.get('/salvage/registros/ids/catalogo')
@login_required
def salvage_registros_catalogo():
    return jsonify({'ok': True, 'versions': _available_versions()})


@bp.get('/salvage/registros/ids/pecas')
@login_required
def salvage_registros_pecas():
    return responder(*_acoes.listar_pecas(request.args, disponiveis=_available_versions, get_conn=get_conn))


@bp.post('/salvage/registros/ids/criar')
@login_required
def salvage_registros_criar():
    record_id, erro = _acoes.criar_registro(
        request.form, request.files, session.get('username', ''),
        get_conn=get_conn, garantir_schema=init_salvage, agora=brasilia_now, pasta_fotos=_photo_dir,
        abrir=open, disponiveis=_available_versions, buscar_peca=_job_part)
    if erro:
        return _creation_error(erro)
    destination = url_for('main.salvage_registros_historico', view=record_id)
    if request.accept_mimetypes.best == 'application/json':
        return jsonify({'ok': True, 'id': record_id, 'redirect': destination})
    flash(f'{record_id} registrado com sucesso.', 'success')
    return redirect(destination)


def _validation_response(record_id: str, message: str, *, ok: bool, status: int = 200):
    destination = url_for('main.salvage_registros_validacao', view=record_id)
    if request.accept_mimetypes.best == 'application/json':
        payload = {'ok': ok, 'redirect': destination}
        payload['message' if ok else 'error'] = message
        return jsonify(payload), status
    flash(message, 'success' if ok else 'error')
    return redirect(destination)


@bp.post('/salvage/registros/ids/<record_id>/validacao-1')
@login_required
def salvage_registros_validacao1(record_id: str):
    """Validação 1: resultado do reparo, tipo, subparte usada e foto do reparo (só status Reparo)."""
    if not ID_PATTERN.fullmatch(record_id):
        abort(404)
    ok, message, status = _acoes.validar_reparo(
        record_id, request.form, request.files, session.get('username', ''),
        get_conn=get_conn, garantir_schema=init_salvage, agora=brasilia_now, pasta_fotos=_photo_dir, abrir=open)
    return _validation_response(record_id, message, ok=ok, status=status)


@bp.post('/salvage/registros/ids/<record_id>/validacao-2')
@login_required
def salvage_registros_validacao2(record_id: str):
    """Validação 2 (final): eficiência do reparo, resultado, data e destino final. Conclui o ID."""
    if not ID_PATTERN.fullmatch(record_id):
        abort(404)
    ok, message, status = _acoes.validar_final(
        record_id, request.form, session.get('username', ''),
        get_conn=get_conn, garantir_schema=init_salvage, agora=brasilia_now)
    return _validation_response(record_id, message, ok=ok, status=status)


@bp.post('/salvage/registros/ids/<record_id>/cancelar')
@login_required
def salvage_registros_cancelar(record_id: str):
    if not ID_PATTERN.fullmatch(record_id):
        abort(404)
    if not _acoes.cancelar(record_id, session.get('username', ''),
                           get_conn=get_conn, garantir_schema=init_salvage, agora=brasilia_now):
        abort(404)
    flash(f'{record_id} cancelado e preservado no arquivo.', 'success')
    return redirect(url_for('main.salvage_registros_historico', view=record_id))


@bp.post('/salvage/registros/ids/<record_id>/excluir')
@login_required
def salvage_registros_excluir(record_id: str):
    if not get_profile_and_permissions()[0].get('is_admin'):
        abort(403)
    if not ID_PATTERN.fullmatch(record_id):
        abort(404)
    resultado = _acoes.excluir(
        record_id, get_conn=get_conn, garantir_schema=init_salvage, agora=brasilia_now,
        pasta_fotos=_photo_dir, caminho_foto=_stored_photo_path)
    if resultado == 'inexistente':
        abort(404)
    if resultado == 'erro':
        flash('Não foi possível excluir o ID e suas fotos. Tente novamente.', 'error')
        return redirect(url_for('main.salvage_registros_historico', view=record_id))
    flash(f'{record_id} excluído. O número ficará disponível para o próximo ID deste ano.', 'success')
    return redirect(url_for('main.salvage_registros_historico'))


@bp.get('/salvage/registros/ids/<record_id>/foto/<tipo>')
@login_required
def salvage_registros_foto(record_id: str, tipo: str):
    if not ID_PATTERN.fullmatch(record_id) or tipo not in PHOTO_FIELDS:
        abort(404)
    conn = get_conn('salvage')
    try:
        record = _find_record(conn, record_id)
    finally:
        conn.close()
    if not record:
        abort(404)
    filename = _safe_photo_name(record_id, record.get(PHOTO_FIELDS[tipo]))
    if not filename:
        abort(404)
    path = _stored_photo_path(record, filename)
    if not path:
        abort(404)
    response = send_file(path, conditional=True, max_age=3600)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response
