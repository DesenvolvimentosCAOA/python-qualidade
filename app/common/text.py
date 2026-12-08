"""Normalização de texto, chaves e números simples.

Cópia única das funções que antes estavam repetidas em vários módulos.
"""
import re
import unicodedata
from typing import Any
from datetime import date, datetime


def normalize_text(value: object) -> str:
    if value is None:
        return ''
    text = str(value).strip()
    if text.lower() == 'none':
        return ''
    return text


def normalize_token(value: str) -> str:
    normalized = unicodedata.normalize('NFD', str(value or ''))
    normalized = normalized.encode('ascii', 'ignore').decode('ascii')
    return ''.join(ch for ch in normalized.lower().strip() if ch.isalnum())


def normalize_ascii(value: str) -> str:
    try:
        return unicodedata.normalize('NFD', str(value or '')).encode('ascii', 'ignore').decode('ascii')
    except Exception:
        return str(value or '')


def coerce_int(value):
    if value in (None, ''):
        return None
    try:
        return int(float(str(value).strip().replace(',', '.')))
    except Exception:
        return None


def normalize_key(value: str) -> str:
    text = normalize_ascii(value).strip().lower()
    text = re.sub(r'[^a-z0-9]+', '_', text)
    return text.strip('_')


def title_value(data_map: dict) -> str:
    parts = [
        str(data_map.get('bqr') or '').strip(),
        str(data_map.get('part_number') or '').strip(),
        str(data_map.get('part_name') or '').strip(),
    ]
    return ' '.join([part for part in parts if part]).strip()


def format_file_size(size_bytes: int) -> str:
    size = float(size_bytes or 0)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024 or unit == 'GB':
            if unit == 'B':
                return f'{int(size)} {unit}'
            return f'{size:.1f} {unit}'
        size /= 1024
    return '0 B'


def search_terms(raw_query: str) -> list[str]:
    pieces = re.split(r'[\s,;\n\r]+', str(raw_query or '').strip())
    return [piece for piece in pieces if piece]


def cell_text(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, date):
        return value.strftime('%Y-%m-%d')
    return str(value).strip()


def int_or_default(value, default: int = 0) -> int:
    if value in (None, ''):
        return default
    try:
        return int(float(str(value).strip().replace(',', '.')))
    except Exception:
        return default


def clean_cell(value: Any) -> str:
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def strip_text(value: Any) -> str:
    """Texto sem espaços nas pontas; None e vazio viram ''."""
    return str(value or '').strip()
