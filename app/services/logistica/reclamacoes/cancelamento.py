"""Regras de negocio de logistica > reclamacoes > cancelamento (sem HTTP).

Usado pelas rotas em app/routes/logistica/reclamacoes/cancelamento.py; pode ser testado sem Flask."""
from __future__ import annotations

import re

from app.common.reclamacoes import filtrar_reclamacoes as _apply_reclamacao_filters  # noqa: F401


MASTER_REPOSICAO_TABLE = 'bd_log_lm_reposicao'


def _normalize_bqr_token(value: object) -> str:
    return str(value or '').strip().upper()


def _is_log_c_tipo(tipo_id: object) -> bool:
    normalized = re.sub(r'\s+', ' ', str(tipo_id or '').strip()).upper()
    return normalized == 'LOG C'


def _table_exists(cur, table_name: str) -> bool:
    cur.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1",
        (str(table_name or '').strip(),),
    )
    return cur.fetchone() is not None


def _find_log_c_bqrs_with_dms(cur, bqrs: list[object]) -> set[str]:
    normalized_bqrs = sorted({
        _normalize_bqr_token(value)
        for value in (bqrs or [])
        if _normalize_bqr_token(value)
    })
    if not normalized_bqrs or not _table_exists(cur, MASTER_REPOSICAO_TABLE):
        return set()

    placeholders = ','.join(['?'] * len(normalized_bqrs))
    cur.execute(
        f'''
        SELECT DISTINCT UPPER(TRIM(COALESCE("BQR", ''))) AS bqr
          FROM {MASTER_REPOSICAO_TABLE}
         WHERE UPPER(TRIM(COALESCE("BQR", ''))) IN ({placeholders})
           AND TRIM(COALESCE("DMS", '')) <> ''
        ''',
        normalized_bqrs,
    )
    return {
        _normalize_bqr_token(row['bqr'])
        for row in (cur.fetchall() or [])
        if _normalize_bqr_token(row['bqr'])
    }


def _log_c_has_master_dms(bqr: object, *, _get_conn) -> bool:
    normalized_bqr = _normalize_bqr_token(bqr)
    if not normalized_bqr:
        return False
    conn = _get_conn()
    try:
        cur = conn.cursor()
        return normalized_bqr in _find_log_c_bqrs_with_dms(cur, [normalized_bqr])
    finally:
        conn.close()


def _load_current_record(identifier, *, _get_conn, ensure_id_logistica_tables):
    ensure_id_logistica_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        if isinstance(identifier, int):
            cur.execute('SELECT * FROM id_logistica WHERE id=?', (identifier,))
        else:
            cur.execute('SELECT * FROM id_logistica WHERE bqr=?', (identifier,))
        return cur.fetchone()
    finally:
        conn.close()
