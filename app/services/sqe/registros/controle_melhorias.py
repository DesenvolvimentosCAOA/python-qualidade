"""Regras de negocio de sqe > registros > controle_melhorias (sem HTTP).

Usado pelas rotas em app/routes/sqe/registros/controle_melhorias.py; pode ser testado sem Flask."""
from __future__ import annotations
from datetime import datetime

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


def _fetch_rows(data_scope: str, *, BRANDS, _get_conn) -> list[dict]:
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
                part_number AS part_number,
                part_name AS part_name,
                Qtde AS qtde,
                status_melhoria AS status_melhoria,
                data_email AS data_email,
                resposta_email AS resposta_email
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


def _brand_label(value, *, BRANDS) -> str:
    token = str(value or '').strip().lower()
    for brand in BRANDS:
        if brand.lower() == token:
            return brand
    return str(value or '').strip()


def _status_key(value, *, _normalize_status_token) -> str:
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


def _is_overdue(row: dict, email, response, today, *, _normalize_status_token) -> bool:
    # Mesma regra da Lista Mestra: e-mail sem resposta há mais de 7 dias.
    if _normalize_status_token(row.get('status_melhoria')) in OVERDUE_STATUSES:
        return True
    if not str(row.get('bqr') or '').strip() or response is not None or email is None:
        return False
    return (today - email).days > OVERDUE_DAYS


def _normalize_status_label(value, *, _normalize_status_token) -> str:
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
