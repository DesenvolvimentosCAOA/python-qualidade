"""Testes DEV › KPI de Previsão (v2). Regra em app/forecast_engine.py; somente leitura."""
from __future__ import annotations

from flask import jsonify, render_template, request

from app import detection_engine, forecast_engine
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now


@bp.get('/testes-dev/kpi-previsao')
@login_required
def testes_dev_kpi_previsao():
    return render_template('testes_dev/kpi_previsao.html', system_name='testes-dev',
                           series=forecast_engine.SERIES, model_labels=forecast_engine.MODEL_LABELS,
                           pn_window=forecast_engine.PN_WINDOW, pn_half_life=forecast_engine.PN_HALF_LIFE,
                           backtest_pn=forecast_engine.BACKTEST_PN)


@bp.get('/testes-dev/kpi-previsao/api/visao')
@login_required
def testes_dev_kpi_previsao_visao():
    index = detection_engine.get_index()
    return jsonify({'ok': True, **forecast_engine.build_overview(index, brasilia_now().date())})


@bp.get('/testes-dev/kpi-previsao/api/pns')
@login_required
def testes_dev_kpi_previsao_pns():
    series = str(request.args.get('serie') or 'sqe').strip()
    if series not in forecast_engine.SERIES or forecast_engine.SERIES[series]['measure'] != 'count':
        return jsonify({'ok': False, 'error': 'Série inválida para previsão por Part Number.'}), 400
    index = detection_engine.get_index()
    return jsonify({'ok': True, **forecast_engine.part_forecast(index, series, brasilia_now().date())})
