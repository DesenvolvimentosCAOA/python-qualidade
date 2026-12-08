
from flask import render_template, jsonify, request, redirect, url_for, send_file

from app.routes import bp, login_required
from app.db_sqlite import get_conn, init_sqe
from app.services.sqe.registros.controle_atividades import (
    _build_controle_atividades_workbook,
    _collect_export_rows,
    _collect_stats,
    ensure_tables,
)
from app.common.excel import XLSX_MIMETYPE


@bp.route('/sqe/dashboards/controle-atividades')
@login_required
def sq_dashboards_controle_atividades():
    return render_template('dashboards/sqe/controle_atividades.html', system_name='dashboards')


@bp.route('/sqe/registros/controle-atividades')  # legado
@login_required
def sq_registros_controle_atividades_legacy():
    return redirect(url_for('main.sq_dashboards_controle_atividades'), code=302)


@bp.get('/sqe/dashboards/controle-atividades/data')
@login_required
def sq_dashboards_controle_atividades_data():
    tipo = (request.args.get('tipo') or '').strip().lower()
    if tipo not in ('retrabalho', 'inspecao'):
        return jsonify({'ok': False, 'error': 'Tipo inválido.'}), 400
    start = (request.args.get('start') or '').strip()
    end = (request.args.get('end') or '').strip()
    predio = (request.args.get('predio') or '').strip()
    modelo = (request.args.get('modelo') or '').strip()
    marca = (request.args.get('marca') or '').strip()
    turno = (request.args.get('turno') or '').strip()
    search = (request.args.get('search') or '').strip()
    qtd_field = (request.args.get('qtd_field') or '').strip().lower()
    month = (request.args.get('month') or '').strip()
    year = (request.args.get('year') or '').strip()

    try:
        ensure_tables()
        data = _collect_stats(tipo, start, end, predio, modelo, marca, turno, search, qtd_field, month, year)
        return jsonify({'ok': True, **data})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/dashboards/controle-atividades/export')
@login_required
def sq_dashboards_controle_atividades_export():
    tipo = (request.args.get('tipo') or '').strip().lower()
    if tipo not in ('retrabalho', 'inspecao'):
        return jsonify({'ok': False, 'error': 'Tipo inválido.'}), 400

    start = (request.args.get('start') or '').strip()
    end = (request.args.get('end') or '').strip()
    predio = (request.args.get('predio') or '').strip()
    modelo = (request.args.get('modelo') or '').strip()
    marca = (request.args.get('marca') or '').strip()
    turno = (request.args.get('turno') or '').strip()
    search = (request.args.get('search') or '').strip()
    qtd_field = (request.args.get('qtd_field') or '').strip().lower()
    month = (request.args.get('month') or '').strip()
    year = (request.args.get('year') or '').strip()

    try:
        ensure_tables()
        rows = _collect_export_rows(tipo, start, end, predio, modelo, marca, turno, search, qtd_field, month, year)
        output = _build_controle_atividades_workbook(tipo, rows)
        return send_file(
            output,
            as_attachment=True,
            download_name=f"controle_atividades_{tipo}.xlsx",
            mimetype=XLSX_MIMETYPE,
        )
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.get('/sqe/registros/controle-atividades/data')  # legado
@login_required
def sq_dashboards_controle_atividades_data_legacy():
    return redirect(url_for('main.sq_dashboards_controle_atividades_data', **request.args), code=302)
