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


BRANDS = ALLOWED_BRANDS
PENDING_STATUSES = {'', 'PARA ENVIAR'}
SENT_STATUSES = {'ENVIADO'}
VALIDATION_BP_STATUSES = {'VALIDACAO BP', 'VALIDAÇÃO BP', 'EM ANDAMENTO'}
COMPLETED_STATUSES = {'CONCLUIDO', 'CONCLUÍDO'}
REJECTED_STATUSES = {'IMPROCEDENTE'}
OVERDUE_STATUSES = {'ATRASADO', 'RE-COBRAR', 'RE COBRAR'}
OVERDUE_DAYS = 7
DATA_SCOPES = {
    'atual': ('bd_sqe_lm_melhoria', 'Atual'),
    'legado': ('bd_sqe_lm_melhoria_arquivo', 'Legado'),
}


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
    table_name, _source_label = DATA_SCOPES[data_scope]
    # A base legada guarda a data do registro na própria tabela (coluna "Data").
    opened_column = ', Data AS data_abertura' if data_scope == 'legado' else ''
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'PRAGMA table_info({table_name})')
        columns = {str(row[1]) for row in cur.fetchall() or []}
        if data_scope == 'legado' and 'Data' not in columns:
            opened_column = ''
        placeholders = ','.join('?' for _ in BRANDS)
        cur.execute(
            f"""
            SELECT
                row_ID AS row_id,
                BQR AS bqr,
                Marca AS marca,
                [Part Number] AS part_number,
                [Part Name] AS part_name,
                Qtde AS qtde,
                [Status Melhoria] AS status_melhoria,
                [Data Email] AS data_email,
                [Resposta Email] AS resposta_email
                {opened_column}
            FROM {table_name}
            WHERE UPPER(COALESCE(Marca, '')) IN ({placeholders})
            ORDER BY row_ID DESC
            """,
            [brand.upper() for brand in BRANDS],
        )
        return [dict(row) for row in cur.fetchall() or []]
    finally:
        conn.close()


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
    token = str(value or '').strip().lower()
    for brand in BRANDS:
        if brand.lower() == token:
            return brand
    return str(value or '').strip()


def _status_key(value) -> str:
    token = _normalize_status_token(value)
    if token in OVERDUE_STATUSES:
        return 'overdue'
    if token in PENDING_STATUSES:
        return 'pending'
    if token in SENT_STATUSES:
        return 'sent'
    if token in COMPLETED_STATUSES:
        return 'completed'
    if token in REJECTED_STATUSES:
        return 'rejected'
    # Mantém o comportamento anterior: status desconhecidos contam como em validação.
    return 'validation_bp'


def _is_overdue(row: dict, email, response, today) -> bool:
    # Mesma regra da Lista Mestra: e-mail sem resposta há mais de 7 dias.
    if _normalize_status_token(row.get('status_melhoria')) in OVERDUE_STATUSES:
        return True
    if not str(row.get('bqr') or '').strip() or response is not None or email is None:
        return False
    return (today - email).days > OVERDUE_DAYS


def _days_between(start, end):
    if not start or not end:
        return None
    return (end - start).days


def _normalize_status_token(value) -> str:
    return str(value or '').strip().upper()


def _normalize_status_label(value) -> str:
    token = _normalize_status_token(value)
    if token in OVERDUE_STATUSES:
        return 'Atrasado'
    if token in PENDING_STATUSES:
        return 'Para Enviar'
    if token in SENT_STATUSES:
        return 'Enviado'
    if token in VALIDATION_BP_STATUSES:
        return 'Validação BP'
    if token in COMPLETED_STATUSES:
        return 'Concluído'
    if token in REJECTED_STATUSES:
        return 'Improcedente'
    return str(value or '').strip() or 'Para Enviar'


def _parse_date(value):
    raw = str(value or '').strip()
    if not raw:
        return None
    for pattern in ('%Y-%m-%d', '%d/%m/%Y', '%Y-%m-%d %H:%M:%S', '%d/%m/%Y %H:%M:%S', '%d-%m-%Y'):
        try:
            return datetime.strptime(raw, pattern).date()
        except ValueError:
            continue
    return None


def _coerce_int(value) -> int:
    try:
        return int(float(str(value or 0).replace(',', '.')))
    except Exception:
        return 0
