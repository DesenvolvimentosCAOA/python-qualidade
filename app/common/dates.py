"""Datas: extração/normalização/formatação usadas por várias telas.

Cópia única das funções que antes estavam repetidas em vários módulos.
"""
import re
from datetime import date, datetime


DATE_PARSE_FORMATS = (
    '%Y-%m-%d',
    '%Y-%m-%d %H:%M',
    '%Y-%m-%d %H:%M:%S',
    '%d/%m/%Y',
    '%d/%m/%Y %H:%M',
    '%d/%m/%Y %H:%M:%S',
)


def normalize_display_date(value) -> str:
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.strftime('%d/%m/%Y')
    if isinstance(value, date):
        return value.strftime('%d/%m/%Y')
    text = str(value).strip()
    if not text:
        return ''
    if re.fullmatch(r'\d{2}/\d{2}/\d{4}', text):
        return text
    if re.fullmatch(r'\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}(:\d{2})?', text):
        return text
    for fmt in ('%Y-%m-%d', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%d-%m-%Y', '%d-%m-%Y %H:%M:%S'):
        try:
            return datetime.strptime(text, fmt).strftime('%d/%m/%Y')
        except Exception:
            continue
    return text


def convert_iso_to_br(val: str) -> str:
    if not val:
        return ''
    s = str(val).strip()
    if '/' in s:
        return s
    try:
        dt = datetime.strptime(s, '%Y-%m-%d %H:%M:%S')
        return dt.strftime('%d/%m/%Y %H:%M')
    except Exception:
        pass
    try:
        dt = datetime.strptime(s, '%Y-%m-%d')
        return dt.strftime('%d/%m/%Y')
    except Exception:
        return s


def safe_iso_date(value: str) -> str:
    text = str(value or '').strip()
    if not text:
        return ''
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', text):
        return text
    if re.fullmatch(r'\d{2}/\d{2}/\d{4}', text):
        day, month, year = text.split('/')
        return f'{year}-{month}-{day}'
    return ''


def extract_iso_date(value: object) -> str:
    raw = str(value or '').strip()
    if not raw:
        return ''

    normalized = raw.replace('T', ' ').replace('Z', '').strip()
    normalized = normalized.split('.', 1)[0].strip()

    for fmt in DATE_PARSE_FORMATS:
        try:
            return datetime.strptime(normalized, fmt).date().isoformat()
        except ValueError:
            continue

    head = normalized[:10]
    for fmt in ('%Y-%m-%d', '%d/%m/%Y'):
        try:
            return datetime.strptime(head, fmt).date().isoformat()
        except ValueError:
            continue

    return ''


def parse_date_value(value) -> float:
    raw = str(value or '').strip()
    if not raw:
        return 0.0
    parts = raw.split(' ')
    date_part = parts[0] if parts else ''
    date_bits = date_part.split('/')
    if len(date_bits) != 3:
        return 0.0
    try:
        dd, mm, yyyy = [int(bit) for bit in date_bits]
        hh = 0
        minute = 0
        if len(parts) > 1 and parts[1]:
            time_bits = parts[1].split(':')
            hh = int(time_bits[0]) if len(time_bits) > 0 else 0
            minute = int(time_bits[1]) if len(time_bits) > 1 else 0
        from datetime import datetime
        return datetime(yyyy, mm, dd, hh, minute).timestamp()
    except Exception:
        return 0.0
