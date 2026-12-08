"""SQE > Administrativo > Registros: normalizacao.

Parte do pacote app.routes.sqe.administrativo.registros (dividido do antigo registros.py; URLs e nomes de endpoint inalterados).
"""
import sys
import os
import re
import shutil
from app.common.dates import normalize_display_date as _normalize_display_date
from app.common.excel import coerce_excel_value as _coerce_excel_value
from app.common.text import normalize_ascii as _normalize_ascii, title_value as _title_value
from app.routes.sqe.reclamacoes.id import _resolve_evidence_target_dir
from app.timezone_utils import brasilia_year
from .base import BRAND_CODES, BRAND_DISPLAY
from app.common.text import int_or_default as _coerce_int
from app.services.evidencias import remover_pasta_de_evidencias
from app.services.sqe.administrativo.registros import normalizacao as _servico
from app.services.sqe.administrativo.registros.normalizacao import (
    _base_prefix_for_tipo,
    _canonical_tipo,
    _compose_bqr_prefix,
    _parse_sequence_year,
)

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


def _normalize_brand(value: str) -> str:
    raw = _normalize_ascii(value).strip().lower()
    if not raw:
        return ''
    return BRAND_DISPLAY.get(raw, str(value or '').strip())


def _brand_code(value: str) -> str:
    raw = _normalize_ascii(value).strip().lower()
    return BRAND_CODES.get(raw, '')


def _normalize_bqr_candidate(raw_bqr: str, tipo_id: str, marca: str) -> tuple[str, bool]:
    raw = str(raw_bqr or '').strip().upper()
    if not raw:
        return '', False

    compact = re.sub(r'\s+', '', raw)
    canonical_patterns = [
        re.compile(r'^(?P<brand>[A-Z]{2,4})-(?P<base>BQRC|BQRI|SPR|BR)-(?P<seq>\d{1,6})-(?P<year>\d{2})$'),
        re.compile(r'^(?P<base>BQRC|BQRI|SPR|BR)-(?P<seq>\d{1,6})-(?P<year>\d{2})$'),
        re.compile(r'^(?P<brand>[A-Z]{2,4})(?P<base>BQRC|BQRI|SPR|BR)-(?P<seq>\d{1,6})-(?P<year>\d{2})$'),
    ]
    for pattern in canonical_patterns:
        match = pattern.match(compact)
        if not match:
            continue
        brand = (match.groupdict().get('brand') or '').upper()
        base = (match.groupdict().get('base') or '').upper()
        seq = str(_coerce_int(match.group('seq'), 0))
        year = f"{_coerce_int(match.group('year'), 0) % 100:02d}"
        if brand:
            adapted = '-' not in compact[:len(brand) + len(base) + 1]
            return f'{brand}-{base}-{seq}-{year}', adapted
        return f'{base}-{seq}-{year}', False

    normalized_text = _normalize_ascii(raw).lower()
    inferred_tipo = _canonical_tipo(tipo_id)
    if not inferred_tipo:
        if 'melhor' in normalized_text:
            inferred_tipo = 'MELHORIA'
        elif 'sub' in normalized_text:
            inferred_tipo = 'SUB-PARTES'
        else:
            inferred_tipo = 'REPOSIÇÃO'

    inferred_brand = _normalize_brand(marca)
    if not inferred_brand:
        for key, label in BRAND_DISPLAY.items():
            if key in normalized_text:
                inferred_brand = label
                break

    seq_num, year_num = _parse_sequence_year(raw)
    if not seq_num or not year_num:
        return raw, False

    base_prefix = 'BR' if _normalize_ascii(inferred_brand).strip().lower() == 'nacional' else _base_prefix_for_tipo(inferred_tipo)
    brand_prefix = _brand_code(inferred_brand)
    full_prefix = _compose_bqr_prefix(brand_prefix, base_prefix)
    return f'{full_prefix}-{seq_num}-{year_num % 100:02d}', True


def _bqr_tipo_duplicate_key(bqr: object, tipo_id: object) -> tuple[str, str]:
    normalized_bqr = str(bqr or '').strip().upper()
    normalized_tipo = _canonical_tipo(str(tipo_id or ''))
    return normalized_bqr, normalized_tipo


def _normalize_import_row(row_map: dict, preserve_original_bqr: bool = False) -> tuple[dict, bool]:
    return _servico._normalize_import_row(
        row_map,
        preserve_original_bqr,
        _normalize_bqr_candidate=_normalize_bqr_candidate,
        _normalize_brand=_normalize_brand)


def _normalized_types_on_tables() -> None:
    try:
        conn = _pkg._get_conn()
        try:
            cur = conn.cursor()
            for table_name in ('id_ckd', 'id_ckd_arquivo'):
                cur.execute(f"UPDATE {table_name} SET tipo_id='REPOSIÇÃO' WHERE LOWER(COALESCE(tipo_id,'')) LIKE 'repo%'")
                cur.execute(f"UPDATE {table_name} SET tipo_id='MELHORIA' WHERE LOWER(COALESCE(tipo_id,'')) LIKE 'melh%'")
                cur.execute(f"UPDATE {table_name} SET tipo_id='SUB-PARTES' WHERE LOWER(COALESCE(tipo_id,'')) LIKE 'sub%'")
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass


def _remove_evidence_tree(bqr: str, tipo_id: str) -> tuple[bool, str]:
    return remover_pasta_de_evidencias(bqr, tipo_id, resolver=_resolve_evidence_target_dir)
