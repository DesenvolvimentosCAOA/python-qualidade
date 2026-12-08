"""Regras de negocio de sqe > reclamacoes > id > report_diario (sem HTTP).

Usado pelas rotas em app/routes/sqe/reclamacoes/id/report_diario.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.timezone_utils import BRASILIA_TZ
from datetime import datetime
from datetime import timedelta


def _parse_report_diario_page(value: object) -> int:
    try:
        return max(int(str(value or '').strip() or '1'), 1)
    except Exception:
        return 1


def _normalize_report_diario_status(value: object) -> str:
    token = str(value or '').strip().upper()
    return token or 'ATIVO'


def _paginate_report_diario_items(items: list[dict], page: int, per_page: int | None) -> dict:
    total = len(items)
    if per_page is None:
        return {
            'items': items,
            'total': total,
            'page': 1,
            'per_page': total if total else 0,
            'pages': 1,
            'start': 1 if total else 0,
            'end': total,
            'has_prev': False,
            'has_next': False,
        }

    pages = max((total + per_page - 1) // per_page, 1)
    current_page = min(max(page, 1), pages)
    start_idx = (current_page - 1) * per_page
    end_idx = start_idx + per_page
    page_items = items[start_idx:end_idx]

    return {
        'items': page_items,
        'total': total,
        'page': current_page,
        'per_page': per_page,
        'pages': pages,
        'start': (start_idx + 1) if total else 0,
        'end': start_idx + len(page_items),
        'has_prev': current_page > 1,
        'has_next': current_page < pages,
    }


def _report_diario_excel_number(value: object):
    try:
        parsed = float(str(value or '').strip().replace(',', '.'))
    except Exception:
        return 0
    return int(parsed) if parsed.is_integer() else parsed


def _normalize_report_diario_range(value: object, *, REPORT_DIARIO_ALLOWED_RANGES, REPORT_DIARIO_DEFAULT_RANGE) -> str:
    raw = str(value or '').strip().lower()
    aliases = {
        '24h': '24h',
        '1d': '24h',
        'dia': '24h',
        '7d': '7d',
        '1w': '7d',
        'semana': '7d',
        '30d': '30d',
        '1m': '30d',
        'mes': '30d',
        'mês': '30d',
        'between': 'between',
        'entre': 'between',
    }
    normalized = aliases.get(raw, REPORT_DIARIO_DEFAULT_RANGE)
    return normalized if normalized in REPORT_DIARIO_ALLOWED_RANGES else REPORT_DIARIO_DEFAULT_RANGE


def _parse_report_diario_per_page(value: object, *, REPORT_DIARIO_ALLOWED_PER_PAGE, REPORT_DIARIO_DEFAULT_PER_PAGE) -> tuple[int | None, str]:
    raw = str(value or '').strip().lower()
    if raw == 'all':
        return None, 'all'
    try:
        parsed = int(raw or str(REPORT_DIARIO_DEFAULT_PER_PAGE))
    except Exception:
        parsed = REPORT_DIARIO_DEFAULT_PER_PAGE
    if parsed not in REPORT_DIARIO_ALLOWED_PER_PAGE:
        parsed = REPORT_DIARIO_DEFAULT_PER_PAGE
    return parsed, str(parsed)


def _resolve_report_diario_window(params: dict, now_dt: datetime, *, _normalize_report_diario_range, _parse_any_datetime) -> tuple[str, datetime, datetime, str, str, str]:
    range_key = _normalize_report_diario_range(params.get('date_range'))

    if range_key == 'between':
        start_raw = str(params.get('start_date') or '').strip()
        end_raw = str(params.get('end_date') or '').strip()
        start_dt = _parse_any_datetime(start_raw)
        end_dt = _parse_any_datetime(end_raw)
        if start_dt is None or end_dt is None:
            raise ValueError('Informe a data inicial e final para filtrar entre datas.')
        start_dt = start_dt.astimezone(BRASILIA_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
        end_dt = end_dt.astimezone(BRASILIA_TZ).replace(hour=23, minute=59, second=59, microsecond=999999)
        if end_dt < start_dt:
            raise ValueError('A data final deve ser maior ou igual à data inicial.')
        return range_key, start_dt, end_dt, 'Entre datas', start_dt.date().isoformat(), end_dt.date().isoformat()

    if range_key == '7d':
        start_dt = now_dt - timedelta(days=7)
        return range_key, start_dt, now_dt, 'Última semana', start_dt.date().isoformat(), now_dt.date().isoformat()

    if range_key == '30d':
        start_dt = now_dt - timedelta(days=30)
        return range_key, start_dt, now_dt, 'Último mês', start_dt.date().isoformat(), now_dt.date().isoformat()

    start_dt = now_dt - timedelta(hours=24)
    return '24h', start_dt, now_dt, 'Últimas 24h', start_dt.date().isoformat(), now_dt.date().isoformat()
