"""Regras de negocio de sqe > administrativo > registros > normalizacao (sem HTTP).

Usado pelas rotas em app/routes/sqe/administrativo/registros/normalizacao.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.common.excel import coerce_excel_value as _coerce_excel_value
from app.common.text import int_or_default as _coerce_int
from app.common.text import normalize_ascii as _normalize_ascii
from app.common.dates import normalize_display_date as _normalize_display_date
from app.common.text import title_value as _title_value
from app.timezone_utils import brasilia_year
import re


def _canonical_tipo(value: str) -> str:
    raw = _normalize_ascii(value).strip().lower()
    if not raw:
        return ''
    if raw.startswith('repo'):
        return 'REPOSIÇÃO'
    if raw.startswith('melh'):
        return 'MELHORIA'
    if raw.startswith('sub'):
        return 'SUB-PARTES'
    if raw.startswith('cancel'):
        return 'CANCELADO'
    return str(value or '').strip().upper()


def _base_prefix_for_tipo(tipo_id: str) -> str:
    tipo = _canonical_tipo(tipo_id)
    if tipo == 'MELHORIA':
        return 'BQRI'
    if tipo == 'SUB-PARTES':
        return 'SPR'
    return 'BQRC'


def _compose_bqr_prefix(brand_prefix: str, base_prefix: str) -> str:
    brand = (brand_prefix or '').strip().upper()
    base = (base_prefix or '').strip().upper()
    if not brand:
        return base
    if brand == 'NBR' and base == 'BR':
        return 'NBR'
    return f'{brand}-{base}'


def _parse_sequence_year(text: str) -> tuple[int | None, int | None]:
    raw = str(text or '').strip().upper()
    if not raw:
        return None, None

    patterns = [
        re.compile(r'\b(?:ID\s*)?(\d{1,6})\s*/\s*(\d{2,4})S?\b', re.IGNORECASE),
        re.compile(r'\b(?:[A-Z]{2,4}-)?(?:BQRC|BQRI|SPR|BR)-?(\d{1,6})-(\d{2,4})\b', re.IGNORECASE),
        re.compile(r'\b([A-Z]{2,4})(?:BQRC|BQRI|SPR|BR)-(\d{1,6})-(\d{2,4})\b', re.IGNORECASE),
    ]
    for pattern in patterns:
        match = pattern.search(raw)
        if not match:
            continue
        groups = match.groups()
        if len(groups) == 2:
            seq, year = groups
        else:
            _, seq, year = groups
        seq_num = _coerce_int(seq, 0)
        year_num = _coerce_int(year, 0)
        if year_num and year_num < 100:
            year_num += 2000
        return (seq_num or None), (year_num or None)
    return None, None


def _normalize_import_row(row_map: dict, preserve_original_bqr: bool = False, *, _normalize_bqr_candidate, _normalize_brand) -> tuple[dict, bool]:
    data_map = {key: _coerce_excel_value(value) for key, value in (row_map or {}).items()}
    if not any(str(value or '').strip() for value in data_map.values()):
        return {}, False

    merged_text = ' '.join(str(value or '') for value in data_map.values() if value)
    tipo_id = _canonical_tipo(data_map.get('tipo_id') or merged_text)
    if not tipo_id:
        tipo_id = 'REPOSIÇÃO'

    marca = _normalize_brand(data_map.get('marca') or merged_text)
    raw_bqr = str(data_map.get('bqr') or '').strip()
    bqr_source = raw_bqr or data_map.get('titulo_concatenado') or merged_text
    if preserve_original_bqr and raw_bqr:
        bqr = raw_bqr
        adapted = False
    else:
        bqr, adapted = _normalize_bqr_candidate(bqr_source, tipo_id, marca)

    seq_num, year_num = _parse_sequence_year(bqr or bqr_source)
    if not year_num:
        year_num = brasilia_year()

    normalized = {}
    for key, value in data_map.items():
        if key == 'id':
            normalized['id'] = _coerce_int(value, 0)
            continue
        if key == 'qtde':
            normalized[key] = _coerce_int(value, 0)
            continue
        if key == 'data':
            normalized[key] = _normalize_display_date(value)
            continue
        normalized[key] = str(value or '').strip()

    normalized['tipo_id'] = tipo_id
    normalized['marca'] = marca or normalized.get('marca', '')
    normalized['bqr'] = bqr
    normalized['ano'] = _coerce_int(normalized.get('ano') or year_num, year_num or brasilia_year())
    normalized['id_ano'] = _coerce_int(normalized.get('id_ano') or seq_num, seq_num or 0)
    if not normalized.get('status_registro'):
        normalized['status_registro'] = 'ATIVO'
    normalized['titulo_concatenado'] = _title_value(normalized)
    return normalized, adapted

