from flask import render_template, request, redirect, url_for, flash
from app.routes import bp, login_required
from app.access_control import get_profile_and_permissions
from app.db_sqlite import get_schema_lock
from flask import jsonify
from app.job_carros_model import (
    delete_master_row,
    get_master_row,
    list_version_tables,
    rebuild_master_from_versions,
    drop_version_table,
    get_nc_cadastro_catalog,
    insert_nc_part_numbers,
    list_nc_part_numbers,
    delete_nc_part_number,
    JOB_PROCESS_STATUSES,
    get_job_process_availability,
    get_job_process_controls,
    update_job_process_scope_status,
    update_job_process_status,
)
from app.schema import schema_banco_dados as _schema_banco_dados
from app import paths
from app.services.banco_dados import tabelas as _servico
from app.services.banco_dados.tabelas import (
    AUDIT_IDMS_TABLE,
    LEGACY_AUDIT_IDMS_TABLE,
)
from app.common.sql import coluna_db, quote_identifier as _quote_identifier


DB_PATH = paths.BANCO_DADOS_DB
AUDIT_IDMS_COLUMNS = [
    'Distributor',
    'Country',
    'Requisition No.',
    'Shipping order number',
    'SaleConfirmationCode',
    'ModelCode',
    'Claim type',
    'Claim accessories type',
    'emergency level',
    'Method of payment',
    'TransportationType',
    'Process result',
    'Detailed description of the claim',
    'Whether to settle',
    'Arbitration',
    'Status',
    'KDBOM Code',
    'Kdbom version',
    'Shipping part number',
    'English name of shipping parts',
    'Shipping parts name',
    'Part number after change',
    'Change the Chinese name of the part',
    'Change the English name of the part',
    'Number of claims',
    'Is it from KDBOM',
    'Whether SUB',
    'Vendor Code',
    'Estimated stocking completion date',
    'The end date for stock preparation',
    'Estimated delivery date',
    'Delivery date',
    'Factory representative audit time',
    'Project Manager Review Time',
    'Project support department review time',
    'Responsible unit',
    'Responsible unit confirm time',
    'Objection Responsible Unit',
    'Confirmation time of the objection responsible unit',
    'Quality assurance department final review time',
    'Ultimate responsibility unit',
    'Audit opinion of the factory representative',
    'Review comments from the Project Support Department',
    '审核人',
    'ReviewComment',
    '英文审核意见',
    'BatchNo.',
    'KD project state',
    'ClaimNo',
    'Rework content',
    'Number of rework defects',
    'Unit price of working hours',
    'Working hours price',
    '车架/发动机/变速箱',
    'Currency',
    'Remark',
    'Whether it is sent directly by the supplier',
]
AUDIT_IDMS_CHANGAN_TABLE = 'audit_idms_changan'
AUDIT_IDMS_CHANGAN_COLUMNS = [
    'Issue No.',
    'QR_No',
    'QR Create Time',
    'QR_ID',
    'Country',
    'KD Factory Name',
    'Contract No.',
    'Package Batch',
    'New Product/Mass Production',
    'KD Type',
    'Container No.',
    'Problem Description',
    'Unit Box No.',
    'PT No.',
    'KD Part No.',
    'Part Chinese Name',
    'Part English Name',
    'Responsible Unit',
    'Vehicle Series',
    'Problem Discovery Date',
    'Fault Mode',
    'Secondary Fault Mode',
    'Urgency Level',
    'Compensation Mode (Division)',
    'Compensation Mode (Logistics Center)',
    'Disposition Mode',
    'Defect Quantity',
    'Repair Hours',
    'Application Date',
    'Supplier CR Initiated',
    'Claim Initiated',
    'Process Status',
    'Internal Issue No.',
    'Current Audit Node',
    'Audit Opinion',
    'Version',
]
def _dms_config(supplier: str, label: str, headers: list[str], unique_header: str, status_header: str) -> dict:
    """Colunas reais no padrão nome_coluna; `labels` guarda o cabeçalho da planilha IDMS, mostrado na tela."""
    return {
        'supplier': supplier,
        'label': label,
        'columns': [coluna_db(header) for header in headers],
        'labels': {coluna_db(header): header for header in headers},
        'unique_column': coluna_db(unique_header),
        'status_column': coluna_db(status_header),
    }


DMS_SUPPLIER_TABLES = {
    AUDIT_IDMS_TABLE: _dms_config('chery', 'Chery', AUDIT_IDMS_COLUMNS, 'Requisition No.', 'Process result'),
    AUDIT_IDMS_CHANGAN_TABLE: _dms_config('changan', 'Changan', AUDIT_IDMS_CHANGAN_COLUMNS, 'Issue No.', 'Process Status'),
}
_AUDIT_TABLE_LOCK = get_schema_lock('banco_dados')
_AUDIT_TABLE_READY = False


def _translate_part_name_eng(value: str) -> str:
    text = str(value or '').strip()
    if not text:
        return ''
    try:
        from app.routes.sqe.administrativo.relatorios import _translate_batch_or_original

        translated = _translate_batch_or_original([text], source='pt', target='en')
        output = str((translated or [''])[0] or '').strip()
        return output or text
    except Exception:
        return text


def _ensure_audit_idms_table() -> None:
    _servico._ensure_audit_idms_table(
        DB_PATH=DB_PATH,
        DMS_SUPPLIER_TABLES=DMS_SUPPLIER_TABLES,
        _quote_identifier=_quote_identifier)


def ensure_audit_idms_table() -> None:
    global _AUDIT_TABLE_READY
    if _AUDIT_TABLE_READY:
        return
    with _AUDIT_TABLE_LOCK:
        if _AUDIT_TABLE_READY:
            return
        _ensure_audit_idms_table()
        _AUDIT_TABLE_READY = True



# --- JobCarros CRUD e visualização ---
@bp.route('/banco-dados/job-carros', methods=['GET'])
@login_required
def visualizar_job_carros():
    version_tables = list_version_tables(include_inactive=True)
    return render_template(
        'banco_dados/job_carros.html',
        system_name='banco-dados',
        version_tables=version_tables,
    )


@bp.get('/banco-dados/pecas/cadastro-nc')
@login_required
def bd_cadastro_nc():
    catalog = get_nc_cadastro_catalog()
    profile, _perms = get_profile_and_permissions()
    return render_template(
        'banco_dados/cadastro_nc.html',
        system_name='banco-dados',
        catalog=catalog,
        is_admin=bool(profile.get('is_admin')),
    )


@bp.post('/banco-dados/pecas/cadastro-nc/cadastrar')
@login_required
def bd_cadastro_nc_cadastrar():
    payload = request.get_json(silent=True) or request.form.to_dict() or {}
    try:
        part_name = str(payload.get('part_name') or '').strip()
        part_name_eng = _translate_part_name_eng(part_name) if part_name else str(payload.get('part_name_eng') or '').strip()

        result = insert_nc_part_numbers(
            brand=payload.get('marca') or '',
            car=payload.get('carro') or '',
            version=payload.get('versao') or '',
            row_payload={
                'seq': payload.get('seq') or '',
                'data_it': payload.get('data_it') or '',
                'predio': payload.get('predio') or '',
                'aps': payload.get('aps') or '',
                'titulo_op': payload.get('titulo_op') or '',
                'part_number': payload.get('part_number') or '',
                'part_name': part_name,
                'part_name_eng': part_name_eng,
                'estacao': payload.get('estacao') or '',
                'lado': payload.get('lado') or '',
                'grupo_envio': payload.get('grupo_envio') or '',
                'range': payload.get('range') or '',
                'qtd_carro': payload.get('qtd_carro') or 0,
                'imagem_url': payload.get('imagem_url') or '',
                'grau_peca': payload.get('grau_peca') or 'NC',
            },
        )
        return jsonify({
            **result,
            'message': f"{result.get('created', 0)} cadastro(s) NC criado(s) com sucesso.",
        })
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/banco-dados/pecas/cadastro-nc/cadastros')
@login_required
def bd_cadastro_nc_listar():
    try:
        brand = request.args.get('marca') or ''
        q = request.args.get('q') or ''
        limit = int(request.args.get('limit') or 50)
        offset = int(request.args.get('offset') or 0)
        data = list_nc_part_numbers(brand=brand, q=q, limit=limit, offset=offset)
        return jsonify(data)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.delete('/banco-dados/pecas/cadastro-nc/cadastros/<brand>/<int:row_id>')
@login_required
def bd_cadastro_nc_deletar(brand: str, row_id: int):
    profile, _perms = get_profile_and_permissions()
    if not profile.get('is_admin'):
        return jsonify({'ok': False, 'error': 'Apenas administrador pode excluir registros.'}), 403

    try:
        result = delete_nc_part_number(brand=brand, row_id=row_id)
        if not result.get('deleted'):
            return jsonify({'ok': False, 'error': 'Registro não encontrado.'}), 404
        return jsonify({
            **result,
            'message': 'Registro NC excluído com sucesso.',
        })
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.route('/banco-dados/job-carros/importar', methods=['POST'])
@login_required
def importar_job_carros():
    # Only XLSX imports into a selected version table
    mensagem, categoria = _servico.importar_job_carros(request.form.get('target_table'), request.files.get('file'))
    flash(mensagem, categoria)
    return redirect(url_for('main.visualizar_job_carros'))


@bp.route('/banco-dados/job-carros/exportar', methods=['GET'])
@login_required
def exportar_job_carros():
    # Legacy CSV export removed; guide user to Export tab (XLSX only)
    flash('Exportação CSV legada indisponível. Use a aba Exportar e selecione uma tabela de versão para baixar XLSX.', 'info')
    return redirect(url_for('main.visualizar_job_carros'))


@bp.route('/banco-dados/job-carros/deletar', methods=['POST'])
@login_required
def deletar_job_carros():
    # Clear a selected version table while preserving its schema.
    table = request.form.get('target_table_delete')
    allowed = set(list_version_tables(include_inactive=True))
    if not table or table not in allowed:
        flash('Selecione uma tabela de versão válida para limpar.', 'danger')
        return redirect(url_for('main.visualizar_job_carros'))
    ok = drop_version_table(table)
    if ok:
        # Also refresh Master since a source table changed
        total = rebuild_master_from_versions()
        flash(f'Registros da tabela {table} removidos. A estrutura foi preservada. Master atualizada ({total} linhas).', 'success')
    else:
        flash('Não foi possível limpar a tabela selecionada.', 'error')
    return redirect(url_for('main.visualizar_job_carros'))


# ---- Master table edit/delete endpoints ----

@bp.route('/banco-dados/master/update', methods=['POST'])
@login_required
def master_update_row():
    mensagem, categoria = _servico.atualizar_master(request.form)
    flash(mensagem, categoria)
    return redirect(url_for('main.visualizar_job_carros'))


@bp.route('/banco-dados/master/delete', methods=['POST'])
@login_required
def master_delete_row():
    rowid = request.form.get('rowid')
    if not rowid:
        flash('RowID inválido.', 'danger')
        return redirect(url_for('main.visualizar_job_carros'))
    delete_master_row(int(rowid))
    flash('Linha removida da Master.', 'success')
    return redirect(url_for('main.visualizar_job_carros'))


@bp.route('/banco-dados/master/editar/<int:rowid>', methods=['GET'])
@login_required
def master_editar_row_form(rowid: int):
    row = get_master_row(rowid)
    if not row:
        flash('Linha não encontrada na Master.', 'danger')
        return redirect(url_for('main.visualizar_job_carros'))
    return render_template('banco_dados/master_edit.html', system_name='banco-dados', row=row)


@bp.route('/banco-dados/master/rebuild', methods=['POST'])
@login_required
def master_rebuild():
    total = rebuild_master_from_versions()
    flash(f'Master recarregada a partir das tabelas de versão. Total de linhas: {total}.', 'success')
    return redirect(url_for('main.visualizar_job_carros'))


@bp.route('/banco-dados/dados-marcas')
@login_required
def bd_dados_marcas():
    ensure_audit_idms_table()
    items = _servico.listar_tabelas_marcas(db_path=DB_PATH, DMS_SUPPLIER_TABLES=DMS_SUPPLIER_TABLES)
    process_controls = get_job_process_controls()
    process_availability = get_job_process_availability()
    profile, _permissions = get_profile_and_permissions()
    return render_template(
        'banco_dados/dados_marcas.html',
        system_name='banco-dados',
        tables=items,
        process_controls=process_controls,
        process_availability=process_availability,
        process_statuses=JOB_PROCESS_STATUSES,
        can_manage_process=bool(profile.get('is_admin')),
    )


@bp.post('/banco-dados/dados-marcas/status-job')
@login_required
def bd_dados_marcas_status_job():
    profile, _permissions = get_profile_and_permissions()
    if not profile.get('is_admin'):
        return jsonify({'ok': False, 'error': 'Apenas administradores podem alterar o ciclo dos jobs.'}), 403

    payload = request.get_json(silent=True) or {}
    try:
        updated_by = (
            profile.get('nome')
            or profile.get('username')
            or profile.get('login')
            or 'Administrador'
        )
        scope_type = str(payload.get('scope_type') or 'versao').strip().lower()
        if scope_type in {'marca', 'carro'}:
            result = update_job_process_scope_status(
                scope_type=scope_type,
                scope_key=payload.get('scope_key') or '',
                status=payload.get('status') or '',
                updated_by=updated_by,
            )
            entity_name = result['entity_label']
        else:
            result = update_job_process_status(
                table_name=payload.get('table_name') or '',
                status=payload.get('status') or '',
                updated_by=updated_by,
            )
            entity_name = result['table_name']
        return jsonify({
            **result,
            'message': (
                f"{entity_name} definido como {result['status_label']}. "
                f"Master atualizada com {result['master_total']} linhas."
            ),
            'availability': get_job_process_availability(),
        })
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.post('/banco-dados/admin/drop-legacy')
@login_required
def bd_drop_legacy_tables():
    ensure_audit_idms_table()
    payload = request.get_json(silent=True) or {}
    names = payload.get('tables') or request.form.getlist('tables') or []
    if not isinstance(names, list):
        names = [names]
    names = [n for n in names if isinstance(n, str)]
    dropped, skipped, total = _servico.remover_tabelas_legadas(names, db_path=DB_PATH)

    # Vindo de um formulário, volta para a página com flash
    if request.content_type and 'application/json' in request.content_type:
        return jsonify({'ok': True, 'dropped': dropped, 'skipped': skipped, 'master_total': total})
    if dropped:
        flash(f"Tabelas removidas: {', '.join(dropped)}", 'success')
    if skipped:
        flash(f"Ignoradas (não existem ou protegidas): {', '.join(skipped)}", 'info')
    return redirect(url_for('main.bd_dados_marcas'))
