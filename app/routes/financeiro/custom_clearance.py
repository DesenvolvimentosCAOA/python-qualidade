from __future__ import annotations

from datetime import datetime
from typing import Any

from flask import jsonify, render_template, request, session

from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.web import responder


from app.schema.schema_financeiro import COST_TABLE, FX_TABLE, ensure_custom_clearance  # noqa: E402
from app.services.financeiro.custom_clearance import DEFAULT_BRANDS, _clean_text
from app.services.financeiro import custom_clearance as _servico
def _ensure_schema() -> None:
    ensure_custom_clearance(get_conn)


def _quotes(selected_date: str = '') -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    return _servico._quotes(selected_date, _ensure_schema=_ensure_schema, get_conn=get_conn)


def _serialize_rows(exchange_rate: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    return _servico._serialize_rows(exchange_rate, get_conn=get_conn)


@bp.get('/financeiro/custos-nao-qualidade/custom-clearance')
@login_required
def financeiro_custos_custom_clearance():
    _ensure_schema()
    return render_template('financeiro/custos_custom_clearance.html', system_name='financeiro')


@bp.get('/financeiro/custos-nao-qualidade/custom-clearance/data')
@login_required
def financeiro_custos_custom_clearance_data():
    selected_quote_date = _clean_text(request.args.get('quote_date'))
    if selected_quote_date:
        try:
            datetime.strptime(selected_quote_date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'ok': False, 'error': 'Data da cotação inválida.'}), 400
    quotes, selected_quote = _quotes(selected_quote_date)
    exchange_rate = float(selected_quote['rate']) if selected_quote else 0.0
    items, debit_note = _serialize_rows(exchange_rate)
    total_brl = round(sum(float(item['total_brl']) for item in items), 2)
    summary_by_brand = {}
    for brand in DEFAULT_BRANDS:
        brand_items = [item for item in items if item['brand'] == brand]
        brand_claims = [item for item in debit_note if item['brand'] == brand]
        brand_total_brl = round(sum(float(item['total_brl']) for item in brand_items), 2)
        summary_by_brand[brand] = {
            'records': len(brand_items),
            'claims': len(brand_claims),
            'total_brl': brand_total_brl,
            'total_usd': round(brand_total_brl / exchange_rate, 2) if exchange_rate > 0 else 0.0,
        }
    return jsonify({
        'ok': True,
        'brands': list(DEFAULT_BRANDS),
        'items': items,
        'debit_note': debit_note,
        'dollar_quotes': quotes,
        'selected_quote': selected_quote,
        'summary': {
            'records': len(items),
            'claims': len(debit_note),
            'total_brl': total_brl,
            'total_usd': round(total_brl / exchange_rate, 2) if exchange_rate > 0 else 0.0,
        },
        'summary_by_brand': summary_by_brand,
    })


@bp.post('/financeiro/custos-nao-qualidade/custom-clearance/costs')
@login_required
def financeiro_custos_custom_clearance_create():
    return responder(*_servico.criar_custo(
        request.get_json(silent=True) or {}, _clean_text(session.get('username') or session.get('user_id')),
        get_conn=get_conn, garantir_schema=_ensure_schema))


@bp.put('/financeiro/custos-nao-qualidade/custom-clearance/costs/<int:record_id>')
@login_required
def financeiro_custos_custom_clearance_update(record_id: int):
    return responder(*_servico.atualizar_custo(
        record_id, request.get_json(silent=True) or {}, _clean_text(session.get('username') or session.get('user_id')),
        get_conn=get_conn, garantir_schema=_ensure_schema))


@bp.delete('/financeiro/custos-nao-qualidade/custom-clearance/costs/<int:record_id>')
@login_required
def financeiro_custos_custom_clearance_delete(record_id: int):
    return responder(*_servico.excluir_custo(record_id, get_conn=get_conn, garantir_schema=_ensure_schema))


@bp.put('/financeiro/custos-nao-qualidade/custom-clearance/dollar-rate')
@login_required
def financeiro_custos_custom_clearance_dollar_rate():
    return responder(*_servico.salvar_cotacao(
        request.get_json(silent=True) or {}, _clean_text(session.get('username') or session.get('user_id')),
        get_conn=get_conn, garantir_schema=_ensure_schema))
