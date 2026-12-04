from __future__ import annotations

from flask import abort, jsonify, render_template, request, url_for

from app.routes import bp, login_required


NBR_PREFIX = 'NBR'


def _is_nacional_bqr(value: object) -> bool:
    return str(value or '').strip().upper().startswith(NBR_PREFIX)


def _filter_nacionais_items(items: list[dict]) -> list[dict]:
    return [item for item in (items or []) if _is_nacional_bqr(item.get('bqr'))]


def _sqe_enviadas_module():
    from app.routes.sqe.reclamacoes import enviadas as sqe_enviadas

    return sqe_enviadas


def _sqe_pendencias_module():
    from app.routes.sqe.reclamacoes import pendencias as sqe_pendencias

    return sqe_pendencias


def _assert_nacional_record_or_404(source: str, rid: int):
    sqe_enviadas = _sqe_enviadas_module()
    row = sqe_enviadas._get_record_or_404(source, rid)
    if not _is_nacional_bqr(row['bqr']):
        abort(404)
    return row


@bp.route('/nacionais/controle/reclamacoes-enviadas')
@login_required
def nacionais_controle_reclamacoes_enviadas():
    sqe_enviadas = _sqe_enviadas_module()
    _items, can_view_all = sqe_enviadas._fetch_visible_records()
    return render_template(
        'sqe/reclamacoes/enviadas.html',
        system_name='nacionais',
        can_view_all=can_view_all,
        enviadas_section_label='Nacionais · Controle',
        enviadas_page_title='Reclamações Enviadas',
        enviadas_scope_all='Visualizando todos os BQR Nacionais (NBR) atuais.',
        enviadas_scope_own='Visualizando apenas os seus BQR Nacionais (NBR) atuais.',
        enviadas_list_url=url_for('main.nacionais_controle_reclamacoes_enviadas_data'),
        enviadas_detail_url_template='/nacionais/controle/reclamacoes-enviadas/__SOURCE__/__RID__/detail',
        enviadas_create_folder_url_template='/nacionais/controle/reclamacoes-enviadas/__SOURCE__/__RID__/create-folder',
        enviadas_upload_evidence_url_template='/nacionais/controle/reclamacoes-enviadas/__SOURCE__/__RID__/upload-evidence',
        enviadas_download_zip_url_template='/nacionais/controle/reclamacoes-enviadas/__SOURCE__/__RID__/download-evidence-zip',
        enviadas_update_field_url_template='/nacionais/controle/reclamacoes-enviadas/__SOURCE__/__RID__/update-field',
        enviadas_upload_pending_url_template='/nacionais/controle/reclamacoes-enviadas/__SOURCE__/__RID__/upload-pending-evidence',
    )


@bp.get('/nacionais/controle/reclamacoes-enviadas/data')
@login_required
def nacionais_controle_reclamacoes_enviadas_data():
    sqe_enviadas = _sqe_enviadas_module()

    args = request.args
    page = sqe_enviadas._parse_int_arg(args.get('page'), 1, minimum=1, maximum=10_000)
    per_page = sqe_enviadas._parse_int_arg(args.get('per_page'), 20, minimum=5, maximum=200)

    items, can_view_all = sqe_enviadas._fetch_visible_records(args.get('q') or '')
    items = _filter_nacionais_items(items)
    filtered, filter_options = sqe_enviadas._apply_reclamacao_filters(
        items,
        tipo_filter=args.get('tipo') or '',
        marca_filter=args.get('marca') or '',
        date_filter=args.get('data') or '',
    )
    pagination = sqe_enviadas._paginate_items(filtered, page, per_page)

    return jsonify(
        {
            'ok': True,
            'can_view_all': can_view_all,
            'items': pagination['items'],
            'count': pagination['total'],
            'total': pagination['total'],
            'page': pagination['page'],
            'per_page': pagination['per_page'],
            'pages': pagination['pages'],
            'page_count': pagination['page_count'],
            'start': pagination['start'],
            'end': pagination['end'],
            'has_prev': pagination['has_prev'],
            'has_next': pagination['has_next'],
            'filters': filter_options,
        }
    )


@bp.get('/nacionais/controle/reclamacoes-enviadas/<source>/<int:rid>/detail')
@login_required
def nacionais_controle_reclamacoes_enviadas_detail(source: str, rid: int):
    _assert_nacional_record_or_404(source, rid)
    sqe_enviadas = _sqe_enviadas_module()
    return sqe_enviadas.sq_reclamacoes_enviadas_detail(source, rid)


@bp.get('/nacionais/controle/reclamacoes-enviadas/<source>/<int:rid>/evidencias/<path:filename>')
@login_required
def nacionais_controle_reclamacoes_enviadas_evidence_file(source: str, rid: int, filename: str):
    _assert_nacional_record_or_404(source, rid)
    sqe_enviadas = _sqe_enviadas_module()
    return sqe_enviadas.sq_reclamacoes_enviadas_evidence_file(source, rid, filename)


@bp.get('/nacionais/controle/reclamacoes-enviadas/<source>/<int:rid>/download-evidence-zip')
@login_required
def nacionais_controle_reclamacoes_enviadas_download_evidence_zip(source: str, rid: int):
    _assert_nacional_record_or_404(source, rid)
    sqe_enviadas = _sqe_enviadas_module()
    return sqe_enviadas.sq_reclamacoes_enviadas_download_evidence_zip(source, rid)


@bp.post('/nacionais/controle/reclamacoes-enviadas/<source>/<int:rid>/create-folder')
@login_required
def nacionais_controle_reclamacoes_enviadas_create_folder(source: str, rid: int):
    _assert_nacional_record_or_404(source, rid)
    sqe_enviadas = _sqe_enviadas_module()
    return sqe_enviadas.sq_reclamacoes_enviadas_create_folder(source, rid)


@bp.post('/nacionais/controle/reclamacoes-enviadas/<source>/<int:rid>/upload-evidence')
@login_required
def nacionais_controle_reclamacoes_enviadas_upload_evidence(source: str, rid: int):
    _assert_nacional_record_or_404(source, rid)
    sqe_enviadas = _sqe_enviadas_module()
    return sqe_enviadas.sq_reclamacoes_enviadas_upload_evidence(source, rid)


@bp.post('/nacionais/controle/reclamacoes-enviadas/<source>/<int:rid>/update-field')
@login_required
def nacionais_controle_reclamacoes_enviadas_update_field(source: str, rid: int):
    _assert_nacional_record_or_404(source, rid)
    sqe_enviadas = _sqe_enviadas_module()
    return sqe_enviadas.sq_reclamacoes_enviadas_update_field(source, rid)


@bp.post('/nacionais/controle/reclamacoes-enviadas/<source>/<int:rid>/upload-pending-evidence')
@login_required
def nacionais_controle_reclamacoes_enviadas_upload_pending_evidence(source: str, rid: int):
    _assert_nacional_record_or_404(source, rid)
    sqe_enviadas = _sqe_enviadas_module()
    return sqe_enviadas.sq_reclamacoes_enviadas_upload_pending_evidence(source, rid)


@bp.route('/nacionais/controle/pendencias')
@login_required
def nacionais_controle_pendencias():
    sqe_pendencias = _sqe_pendencias_module()
    can_manage_all = sqe_pendencias._can_manage_all_current_ids()
    return render_template(
        'sqe/reclamacoes/pendencias.html',
        system_name='nacionais',
        can_manage_all=can_manage_all,
        pendencias_section_label='Nacionais · Controle',
        pendencias_page_title='Pendências',
        pendencias_scope_all='Você pode abrir e editar pendências para qualquer BQR Nacional (NBR) atual.',
        pendencias_scope_own='Você pode abrir e editar pendências apenas para seus BQR Nacionais (NBR) atuais.',
        pendencias_list_url=url_for('main.nacionais_controle_pendencias_data'),
        pendencias_get_url=url_for('main.nacionais_controle_pendencias_get'),
        pendencias_save_url=url_for('main.nacionais_controle_pendencias_save'),
    )


@bp.get('/nacionais/controle/pendencias/data')
@login_required
def nacionais_controle_pendencias_data():
    sqe_pendencias = _sqe_pendencias_module()

    args = request.args
    page = sqe_pendencias._parse_int_arg(args.get('page'), 1, minimum=1, maximum=10_000)
    per_page = sqe_pendencias._parse_int_arg(args.get('per_page'), 20, minimum=5, maximum=200)

    items, can_manage_all = sqe_pendencias._fetch_visible_current_records(args.get('q') or '')
    items = _filter_nacionais_items(items)
    filtered, filter_options = sqe_pendencias._apply_reclamacao_filters(
        items,
        tipo_filter=args.get('tipo') or '',
        marca_filter=args.get('marca') or '',
        date_filter=args.get('data') or '',
        status_filter=args.get('status') or '',
    )
    pagination = sqe_pendencias._paginate_items(filtered, page, per_page)

    return jsonify(
        {
            'ok': True,
            'items': pagination['items'],
            'count': pagination['total'],
            'total': pagination['total'],
            'page': pagination['page'],
            'per_page': pagination['per_page'],
            'pages': pagination['pages'],
            'page_count': pagination['page_count'],
            'start': pagination['start'],
            'end': pagination['end'],
            'has_prev': pagination['has_prev'],
            'has_next': pagination['has_next'],
            'can_manage_all': can_manage_all,
            'filters': filter_options,
        }
    )


@bp.get('/nacionais/controle/pendencias/get')
@login_required
def nacionais_controle_pendencias_get():
    bqr = (request.args.get('bqr') or '').strip()
    if not _is_nacional_bqr(bqr):
        return jsonify({'ok': False, 'error': 'BQR não pertence ao fluxo Nacional (NBR).'}), 404

    sqe_pendencias = _sqe_pendencias_module()
    return sqe_pendencias.sq_reclamacoes_pendencias_get()


@bp.post('/nacionais/controle/pendencias/save')
@login_required
def nacionais_controle_pendencias_save():
    payload = request.get_json(silent=True) or {}
    bqr = str(payload.get('bqr') or '').strip()
    if not _is_nacional_bqr(bqr):
        return jsonify({'ok': False, 'error': 'Somente BQR Nacionais (NBR) podem ser editados nesta tela.'}), 400

    sqe_pendencias = _sqe_pendencias_module()
    return sqe_pendencias.sq_reclamacoes_pendencias_save()
