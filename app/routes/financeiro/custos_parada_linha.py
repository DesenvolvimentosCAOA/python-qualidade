from __future__ import annotations

from datetime import datetime
from typing import Any

from flask import jsonify, render_template, request, session

from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.web import responder


from app.schema.schema_financeiro import FX_TABLE, INPUT_TABLE, ensure_parada_linha  # noqa: E402
from app.services.financeiro.custos_parada_linha import _duration_seconds, _text
from app.services.financeiro import custos_parada_linha as _servico
from app.services.financeiro.custos_parada_linha import BRANDS
def _ensure_schema() -> None:
    ensure_parada_linha(get_conn)


def _improvement_context() -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    return _servico._improvement_context(get_conn=get_conn)


def _line_stop_data() -> tuple[dict[tuple[str, int, int], dict[str, Any]], set[int]]:
    return _servico._line_stop_data(_improvement_context=_improvement_context, get_conn=get_conn)


def _monthly_inputs() -> tuple[dict[tuple[str, int, int], dict[str, Any]], set[int]]:
    return _servico._monthly_inputs(_ensure_schema=_ensure_schema, get_conn=get_conn)


def _quotes(selected_date: str = '') -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    return _servico._quotes(selected_date, _ensure_schema=_ensure_schema, get_conn=get_conn)


def _report(*, brand: str = 'CHERY', year: int | None = None, quote_date: str = '') -> dict[str, Any]:
    return _servico._report(
        brand=brand,
        year=year,
        quote_date=quote_date,
        _line_stop_data=_line_stop_data,
        _monthly_inputs=_monthly_inputs,
        _quotes=_quotes)


@bp.get('/financeiro/custos-nao-qualidade/parada-linha')
@login_required
def financeiro_custos_parada_linha():
    _ensure_schema()
    return render_template('financeiro/custos_parada_linha.html', system_name='financeiro')


@bp.get('/financeiro/custos-nao-qualidade/parada-linha/data')
@login_required
def financeiro_custos_parada_linha_data():
    raw_year = _text(request.args.get('year'))
    try:
        year = int(raw_year) if raw_year else None
    except ValueError:
        return jsonify({'ok': False, 'error': 'Ano inválido.'}), 400
    if year is not None and not 2000 <= year <= 2200:
        return jsonify({'ok': False, 'error': 'Ano inválido.'}), 400
    quote_date = _text(request.args.get('quote_date'))
    if quote_date:
        try:
            datetime.strptime(quote_date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'ok': False, 'error': 'Data da cotação inválida.'}), 400
    return jsonify({'ok': True, 'brands': list(BRANDS), **_report(
        brand=_text(request.args.get('brand')),
        year=year,
        quote_date=quote_date,
    )})


@bp.put('/financeiro/custos-nao-qualidade/parada-linha/monthly-input')
@login_required
def financeiro_custos_parada_linha_monthly_input():
    return responder(*_servico.salvar_entrada_mensal(
        request.get_json(silent=True) or {}, _text(session.get('username') or session.get('user_id')),
        get_conn=get_conn, garantir_schema=_ensure_schema))


@bp.put('/financeiro/custos-nao-qualidade/parada-linha/dollar-rate')
@login_required
def financeiro_custos_parada_linha_dollar_rate():
    return responder(*_servico.salvar_cotacao(
        request.get_json(silent=True) or {}, _text(session.get('username') or session.get('user_id')),
        get_conn=get_conn, garantir_schema=_ensure_schema))
