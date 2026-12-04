from datetime import datetime

from flask import render_template, request

from app.routes import bp, login_required
from app.routes.sqe.administrativo.lista_mestra import _ensure_master_table
from app.routes.sqe.reclamacoes.id import _get_conn


BRANDS = ('Chery', 'Changan')
PENDING_STATUSES = {'', 'PARA ENVIAR'}
SENT_STATUSES = {'ENVIADO'}
VALIDATION_BP_STATUSES = {'VALIDACAO BP', 'VALIDAÇÃO BP', 'EM ANDAMENTO'}
COMPLETED_STATUSES = {'CONCLUIDO', 'CONCLUÍDO'}
REJECTED_STATUSES = {'IMPROCEDENTE'}
OVERDUE_STATUSES = {'ATRASADO', 'RE-COBRAR', 'RE COBRAR'}
DATA_SCOPES = {
    'atual': ('bd_sqe_lm_melhoria', 'Atual'),
    'legado': ('bd_sqe_lm_melhoria_arquivo', 'Legado'),
}
MONTH_OPTIONS = (
    ('01', 'Janeiro'),
    ('02', 'Fevereiro'),
    ('03', 'Março'),
    ('04', 'Abril'),
    ('05', 'Maio'),
    ('06', 'Junho'),
    ('07', 'Julho'),
    ('08', 'Agosto'),
    ('09', 'Setembro'),
    ('10', 'Outubro'),
    ('11', 'Novembro'),
    ('12', 'Dezembro'),
)


@bp.route('/sqe/dashboards/controle-melhorias')
@login_required
def sq_dashboards_controle_melhorias():
    _ensure_master_table('melhoria')
    data_scope = str(request.args.get('fonte') or 'atual').strip().lower()
    if data_scope not in DATA_SCOPES:
        data_scope = 'atual'
    selected_month = _normalize_month(request.args.get('mes'))
    sections = [_build_brand_section(brand, data_scope, selected_month) for brand in BRANDS]
    overall = {
        'total_items': sum(section['summary']['total_items'] for section in sections),
        'total_qty': sum(section['summary']['total_qty'] for section in sections),
        'total_pending': sum(section['summary']['pending'] for section in sections),
        'total_sent': sum(section['summary']['sent'] for section in sections),
        'total_validation_bp': sum(section['summary']['validation_bp'] for section in sections),
        'total_in_progress': sum(section['summary']['in_progress'] for section in sections),
        'total_completed': sum(section['summary']['completed'] for section in sections),
        'total_rejected': sum(section['summary']['rejected'] for section in sections),
        'total_overdue': sum(section['summary']['overdue'] for section in sections),
        'total_with_email': sum(section['summary']['with_email'] for section in sections),
        'total_with_response': sum(section['summary']['with_response'] for section in sections),
    }
    overall['total_treated'] = overall['total_completed'] + overall['total_rejected']
    overall['treatment_rate'] = _percentage(overall['total_treated'], overall['total_items'])
    overall['completion_rate'] = _percentage(overall['total_completed'], overall['total_items'])
    overall['response_rate'] = _percentage(overall['total_with_response'], overall['total_with_email'])
    overall['attention_total'] = overall['total_pending'] + overall['total_overdue']
    return render_template(
        'dashboards/sqe/controle_melhorias.html',
        system_name='dashboards',
        sections=sections,
        overall=overall,
        data_scope=data_scope,
        data_scope_label=DATA_SCOPES[data_scope][1],
        selected_month=selected_month,
        selected_month_label=dict(MONTH_OPTIONS).get(selected_month, ''),
        month_options=MONTH_OPTIONS,
    )


def _build_brand_section(brand: str, data_scope: str = 'atual', selected_month: str = '') -> dict:
    rows = _fetch_brand_rows(brand, data_scope, selected_month)
    summary = _summarize_rows(rows)
    priority_items = sorted(rows, key=_priority_rank)[:12]
    return {
        'brand': brand,
        'summary': summary,
        'latest_items': priority_items,
        'priority_items': priority_items,
        'highlights': _build_highlights(summary),
    }


def _fetch_brand_rows(brand: str, data_scope: str = 'atual', selected_month: str = '') -> list[dict]:
    normalized_scope = data_scope if data_scope in DATA_SCOPES else 'atual'
    table_name, source_label = DATA_SCOPES[normalized_scope]
    conn = _get_conn()
    try:
        cur = conn.cursor()
        items = []
        cur.execute(
            f"""
            SELECT
                row_ID AS row_id,
                BQR AS bqr,
                Marca AS marca,
                Tipo AS tipo,
                [Part Number] AS part_number,
                [Part Name] AS part_name,
                Qtde AS qtde,
                [Status Melhoria] AS status_melhoria,
                [Data Email] AS data_email,
                [Resposta Email] AS resposta_email,
                [Causa Raiz] AS causa_raiz,
                [Acoes Contencao] AS acoes_contencao,
                [Acoes Definitivas] AS acoes_definitivas,
                Observacoes AS observacoes,
                BreakPoint AS breakpoint
            FROM {table_name}
            WHERE UPPER(COALESCE(Marca, '')) = UPPER(?)
            ORDER BY row_ID DESC
            """,
            (brand,),
        )
        for row in cur.fetchall() or []:
            item = dict(row)
            item['fonte_registro'] = source_label
            item['is_archived'] = normalized_scope == 'legado'
            items.append(item)
    finally:
        conn.close()

    for item in items:
        item['is_overdue'] = _is_overdue_row(item)
        item['status_label'] = 'Atrasado' if item['is_overdue'] else _normalize_status_label(item.get('status_melhoria'))
        item['status_tone'] = _status_tone(item['status_label'])
        item['data_email_label'] = _format_date_label(item.get('data_email'))
        item['resposta_email_label'] = _format_date_label(item.get('resposta_email'))
        item['qtde'] = _coerce_int(item.get('qtde'))
    if not selected_month:
        return items

    return [
        item for item in items
        if (parsed_date := _parse_date(item.get('data_email'))) and parsed_date.strftime('%m') == selected_month
    ]


def _summarize_rows(rows: list[dict]) -> dict:
    pending = 0
    sent = 0
    validation_bp = 0
    completed = 0
    rejected = 0
    overdue = 0
    with_email = 0
    with_response = 0
    total_qty = 0

    for row in rows:
        status = _normalize_status_token(row.get('status_melhoria'))
        qty = _coerce_int(row.get('qtde'))
        total_qty += qty
        if row.get('data_email_label'):
            with_email += 1
        if row.get('resposta_email_label'):
            with_response += 1
        if _is_overdue_row(row):
            overdue += 1
        elif status in PENDING_STATUSES:
            pending += 1
        elif status in SENT_STATUSES:
            sent += 1
        elif status in VALIDATION_BP_STATUSES:
            validation_bp += 1
        elif status in COMPLETED_STATUSES:
            completed += 1
        elif status in REJECTED_STATUSES:
            rejected += 1
        else:
            validation_bp += 1

    total_items = len(rows)
    in_progress = sent + validation_bp
    completion_rate = round((completed / total_items) * 100, 1) if total_items else 0.0
    treated = completed + rejected
    return {
        'total_items': total_items,
        'total_qty': total_qty,
        'pending': pending,
        'sent': sent,
        'validation_bp': validation_bp,
        'in_progress': in_progress,
        'completed': completed,
        'rejected': rejected,
        'overdue': overdue,
        'with_email': with_email,
        'with_response': with_response,
        'completion_rate': completion_rate,
        'treated': treated,
        'treatment_rate': _percentage(treated, total_items),
        'response_rate': _percentage(with_response, with_email),
        'attention_total': pending + overdue,
    }


def _priority_rank(row: dict) -> int:
    if row.get('is_overdue'):
        return 0
    status = _normalize_status_token(row.get('status_melhoria'))
    if status in PENDING_STATUSES:
        return 1
    if status in SENT_STATUSES or status in VALIDATION_BP_STATUSES:
        return 2
    if status in COMPLETED_STATUSES:
        return 4
    if status in REJECTED_STATUSES:
        return 5
    return 3


def _percentage(numerator: int, denominator: int) -> float:
    return round((numerator / denominator) * 100, 1) if denominator else 0.0


def _build_highlights(summary: dict) -> list[str]:
    total_items = summary['total_items']
    if total_items == 0:
        return ['Nenhuma melhoria cadastrada para esta marca até o momento.']

    lines = [
        f"{summary['pending']} itens aguardando envio ou definição inicial.",
        f"{summary['sent']} itens enviados e {summary['validation_bp']} em validação BP.",
        f"{summary['completed']} itens concluídos ({summary['completion_rate']}% de fechamento).",
    ]
    if summary['overdue']:
        lines.append(f"{summary['overdue']} itens estao atrasados e precisam de acompanhamento.")
    if summary['with_response']:
        lines.append(f"{summary['with_response']} itens já possuem resposta registrada.")
    return lines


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


def _status_tone(label: str) -> str:
    normalized = str(label or '').strip().lower()
    if normalized in {'atrasado', 're-cobrar', 're cobrar'}:
        return 'error'
    if normalized in {'concluído', 'concluido'}:
        return 'success'
    if normalized == 'improcedente':
        return 'neutral'
    if normalized in {'enviado', 'validação bp', 'validacao bp', 'em andamento'}:
        return 'warning'
    return 'primary'


def _is_overdue_row(row: dict) -> bool:
    if _normalize_status_token(row.get('status_melhoria')) in OVERDUE_STATUSES:
        return True
    if not str(row.get('bqr') or '').strip() or str(row.get('resposta_email') or '').strip():
        return False
    email_date = _parse_date(row.get('data_email'))
    if email_date is None:
        return False
    return (datetime.now().date() - email_date.date()).days > 7


def _parse_date(value):
    raw = str(value or '').strip()
    if not raw:
        return None
    for pattern in ('%Y-%m-%d', '%d/%m/%Y', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(raw, pattern)
        except ValueError:
            continue
    return None


def _normalize_month(value) -> str:
    raw = str(value or '').strip()
    if not raw:
        return ''
    try:
        month = int(raw)
    except (TypeError, ValueError):
        return ''
    return f'{month:02d}' if 1 <= month <= 12 else ''


def _format_date_label(value) -> str:
    raw = str(value or '').strip()
    if not raw:
        return ''
    for pattern in ('%Y-%m-%d', '%d/%m/%Y', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(raw, pattern).strftime('%d/%m/%Y')
        except ValueError:
            continue
    return raw


def _coerce_int(value) -> int:
    try:
        return int(float(str(value or 0).replace(',', '.')))
    except Exception:
        return 0
