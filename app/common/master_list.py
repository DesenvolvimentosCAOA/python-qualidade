"""Formatacao de campos das Listas Mestras (SQE e Logistica)."""
from __future__ import annotations

from datetime import date, datetime


def date_aware_text(value) -> str:
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d')
    if isinstance(value, date):
        return value.strftime('%Y-%m-%d')
    return str(value or '').strip()


def format_display_date(value) -> str:
    if isinstance(value, datetime):
        return value.strftime('%d/%m/%Y')
    if isinstance(value, date):
        return value.strftime('%d/%m/%Y')

    raw = date_aware_text(value)
    if not raw:
        return ''

    candidate = raw.replace('.', '/')
    if 'T' in candidate:
        candidate = candidate.split('T', 1)[0]
    if ' ' in candidate and ':' in candidate:
        candidate = candidate.split(' ', 1)[0]

    for fmt in ('%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d', '%Y/%m/%d'):
        try:
            return datetime.strptime(candidate, fmt).strftime('%d/%m/%Y')
        except ValueError:
            continue
    return raw


def format_export_field_value(field: dict, item: dict):
    value = item.get(field.get('key', ''), '')
    if value in (None, ''):
        return ''
    if field.get('type') == 'date':
        return format_display_date(value)
    return value
