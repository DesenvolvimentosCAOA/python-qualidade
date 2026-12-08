from datetime import datetime

from flask import render_template, jsonify, request, send_file
from flask import session

from app.common.bancos import uma_vez_por_banco
from app.routes.sqe.registros.permissoes import is_admin_sessao as _is_admin
from app.routes import bp, login_required
from app.db_sqlite import get_conn, init_sqe
from app.routes.sqe.registros.lancamento import _current_colaborador, _current_timestamp_br
from app.job_carros_model import (
    JOB_COLUMNS,
    get_job_process_availability,
    list_version_tables,
    resolve_job_row_identity,
)
from app.routes.sqe.registros.turnos import turno_from_datetime_text
from app.schema import schema_sqe as _schema_sqe
from app.services.sqe.registros.amostrais import (
    _build_amostrais_workbook,
    _filter_amostrais,
    _format_date_br,
    _job_identity_key,
    _normalize_brand_key,
    _normalize_model_key,
)
from app.services.sqe.registros import amostrais as _servico
from app.services.sqe.registros.amostrais import (
    NC_JOB_TABLE,
)
from app.common.excel import XLSX_MIMETYPE
from app.services.sqe.registros import amostrais as _servico_amostrais
from app.web import responder


MODEL_TABLE_PREFIX = {
    'changan': {
        's202': 'job_changan_s202_',
        'c928': 'job_changan_c928_',
        'c655': 'job_changan_c655_',
    },
    'chery': {
        'tiggo5': 'job_chery_tiggo5_',
        'tiggo7': 'job_chery_tiggo7_',
        'tiggo8': 'job_chery_tiggo8_',
    },
}

def _matching_nc_job_rows(cur, marca: str, modelo: str, versao: str) -> list[dict]:
    return _servico._matching_nc_job_rows(cur, marca, modelo, versao)


@bp.route('/sqe/registros/amostrais')
@login_required
def sq_registros_amostrais():
    ensure_amostrais_table()
    return render_template('sqe/registros/amostrais.html', system_name='sqe')


@bp.route('/sqe/registros/amostrais/registros')
@login_required
def sq_registros_amostrais_registros():
    ensure_amostrais_table()
    return render_template('sqe/registros/amostrais_registros.html', system_name='sqe')


@bp.route('/sqe/dashboards/amostrais-kpis')
@login_required
def sq_dashboards_amostrais_kpis():
    ensure_amostrais_table()
    return render_template('dashboards/sqe/amostrais_kpis.html', system_name='dashboards')


@bp.delete('/sqe/registros/amostrais/<int:row_id>')
@login_required
def sq_registros_amostrais_delete(row_id: int):
    if not _is_admin():
        return jsonify({'ok': False, 'error': 'Acesso negado'}), 403
    corpo, status = _servico_amostrais.amostrais_delete(
        row_id,
        ensure_amostrais_table=ensure_amostrais_table,
        get_conn=get_conn)
    return responder(corpo, status)


@bp.get('/sqe/registros/amostrais/data')
@login_required
def sq_registros_amostrais_data():
    try:
        ensure_amostrais_table()
        items = _fetch_amostrais()
        return jsonify({'ok': True, 'items': items})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/registros/amostrais/exportar')
@login_required
def sq_registros_amostrais_export():
    try:
        ensure_amostrais_table()
        items = _filter_amostrais(_fetch_amostrais(), request.args)
        output = _build_amostrais_workbook(items)
        filename = f'amostrais_registros_{datetime.now():%Y%m%d_%H%M%S}.xlsx'
        return send_file(
            output,
            as_attachment=True,
            download_name=filename,
            mimetype=XLSX_MIMETYPE,
        )
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/registros/amostrais/job_versoes')
@login_required
def sq_registros_amostrais_job_versoes():
    marca = _normalize_brand_key(request.args.get('marca', ''))
    modelo = _normalize_model_key(request.args.get('modelo', ''))
    prefix = _resolve_job_prefix(marca, modelo)
    if not prefix:
        return jsonify({'ok': True, 'items': []})

    allowed = set(list_version_tables())
    version_process = {
        str(version.get('table_name') or ''): version
        for brand in (get_job_process_availability().get('brands') or [])
        for car in (brand.get('cars') or [])
        for version in (car.get('versions') or [])
    }
    table_names = sorted([name for name in allowed if name.startswith(prefix)])
    items = [
        {
            'key': name[len(prefix):],
            'label': name[len(prefix):].replace('_', ' '),
            'status': (version_process.get(name) or {}).get('status', 'producao'),
            'status_label': (version_process.get(name) or {}).get('status_label', 'Produção'),
        }
        for name in table_names
        if name[len(prefix):]
    ]
    return jsonify({'ok': True, 'items': items})


def _part_numbers_nacionais(part_numbers) -> set:
    # PN do Job Allotment Nacional: lote livre (sem regra de lote por marca) no lançamento amostral.
    try:
        from app.routes.nacionais.banco_dados import get_nacionais_part_numbers

        return get_nacionais_part_numbers(part_numbers)
    except Exception:
        return set()


@bp.get('/sqe/registros/amostrais/job_pecas')
@login_required
def sq_registros_amostrais_job_pecas():
    corpo, status = _servico_amostrais.amostrais_job_pecas(
        args=request.args,
        JOB_COLUMNS=JOB_COLUMNS,
        _job_identity_key=_job_identity_key,
        _matching_nc_job_rows=_matching_nc_job_rows,
        _normalize_brand_key=_normalize_brand_key,
        _normalize_model_key=_normalize_model_key,
        _part_numbers_nacionais=_part_numbers_nacionais,
        _resolve_job_prefix=_resolve_job_prefix,
        get_conn=get_conn,
        list_version_tables=list_version_tables)
    return responder(corpo, status)


@bp.post('/sqe/registros/amostrais')
@login_required
def sq_registros_amostrais_create():
    corpo, status = _servico_amostrais.amostrais_create(
        corpo_json=request.get_json(silent=True),
        _current_colaborador=_current_colaborador,
        _current_timestamp_br=_current_timestamp_br,
        ensure_amostrais_table=ensure_amostrais_table,
        get_conn=get_conn)
    return responder(corpo, status)


def _fetch_amostrais():
    return _servico._fetch_amostrais(get_conn=get_conn, turno_from_datetime_text=turno_from_datetime_text)


def ensure_amostrais_table():
    # DDL em app/schema/schema_sqe.py
    uma_vez_por_banco('amostrais', 'sqe', lambda: _schema_sqe.ensure_amostrais(connect=lambda: get_conn('sqe')))


# Garante tabela ao importar
ensure_amostrais_table()


def _resolve_job_prefix(brand_key: str, model_key: str) -> str:
    return MODEL_TABLE_PREFIX.get(brand_key, {}).get(model_key, '')
