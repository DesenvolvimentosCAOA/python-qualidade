from datetime import datetime

from flask import render_template, request

from app.routes import bp, login_required
from app.routes.sqe.administrativo.lista_mestra import (
    ALLOWED_BRANDS,
    MASTER_BACKFILL_MIN_INTERVAL_SECONDS,
    _ensure_master_table,
    _load_master_detail_map,
)
from app.routes.sqe.reclamacoes.id import _get_conn
from app.timezone_utils import brasilia_now
from app.services.sqe.registros import controle_melhorias as _servico
from app.services.sqe.registros.controle_melhorias import (
    COMPLETED_STATUSES,
    DATA_SCOPES,
    OVERDUE_DAYS,
    OVERDUE_STATUSES,
    PENDING_STATUSES,
    REJECTED_STATUSES,
    SENT_STATUSES,
    VALIDATION_BP_STATUSES,
    _parse_date,
)


BRANDS = ALLOWED_BRANDS
@bp.route('/sqe/dashboards/controle-melhorias')
@login_required
def sq_dashboards_controle_melhorias():
    _ensure_master_table('melhoria', min_interval=MASTER_BACKFILL_MIN_INTERVAL_SECONDS)
    data_scope = str(request.args.get('fonte') or 'atual').strip().lower()
    if data_scope not in DATA_SCOPES:
        data_scope = 'atual'
    raw_rows = _fetch_rows(data_scope)
    opened_map = _load_master_detail_map([row.get('bqr') for row in raw_rows])
    today = brasilia_now().date()
    items = build_dashboard_items(raw_rows, opened_map, today)
    return render_template(
        'dashboards/sqe/controle_melhorias.html',
        system_name='dashboards',
        items=items,
        brands=list(BRANDS),
        data_scope=data_scope,
        data_scope_label=DATA_SCOPES[data_scope][1],
        today=today.isoformat(),
        generated_at=brasilia_now().strftime('%d/%m/%Y %H:%M'),
        overdue_days=OVERDUE_DAYS,
    )


def _fetch_rows(data_scope: str) -> list[dict]:
    return _servico._fetch_rows(data_scope, BRANDS=BRANDS, _get_conn=_get_conn)


def build_dashboard_items(raw_rows: list[dict], opened_map: dict, today) -> list[dict]:
    """Normaliza as linhas da lista mestra para o painel (datas ISO, status e prazos)."""
    items = []
    for row in raw_rows:
        bqr = str(row.get('bqr') or '').strip()
        detail = opened_map.get(bqr.upper(), {}) if bqr else {}
        opened = _parse_date(row.get('data_abertura')) or _parse_date(detail.get('data'))
        email = _parse_date(row.get('data_email'))
        response = _parse_date(row.get('resposta_email'))
        overdue = _is_overdue(row, email, response, today)
        status_key = 'overdue' if overdue else _status_key(row.get('status_melhoria'))
        items.append({
            'bqr': bqr,
            'marca': _brand_label(row.get('marca')),
            'part_number': str(row.get('part_number') or '').strip(),
            'part_name': str(row.get('part_name') or '').strip(),
            'qtde': _coerce_int(row.get('qtde')),
            'status': status_key,
            'status_label': 'Atrasado' if overdue else _normalize_status_label(row.get('status_melhoria')),
            'opened': opened.isoformat() if opened else '',
            'email': email.isoformat() if email else '',
            'response': response.isoformat() if response else '',
            'days_to_email': _days_between(opened, email),
            'days_to_response': _days_between(email, response),
            'days_waiting': (today - email).days if email and not response else None,
        })
    return items


def _brand_label(value) -> str:
    return _servico._brand_label(value, BRANDS=BRANDS)


def _status_key(value) -> str:
    return _servico._status_key(value, _normalize_status_token=_normalize_status_token)


def _is_overdue(row: dict, email, response, today) -> bool:
    # Mesma regra da Lista Mestra: e-mail sem resposta há mais de 7 dias.
    return _servico._is_overdue(row, email, response, today, _normalize_status_token=_normalize_status_token)


def _days_between(start, end):
    if not start or not end:
        return None
    return (end - start).days


def _normalize_status_token(value) -> str:
    return str(value or '').strip().upper()


def _normalize_status_label(value) -> str:
    return _servico._normalize_status_label(value, _normalize_status_token=_normalize_status_token)


def _coerce_int(value) -> int:
    try:
        return int(float(str(value or 0).replace(',', '.')))
    except Exception:
        return 0
