"""Regras de negocio de logistica > reclamacoes > id (sem HTTP).

Usado pelas rotas em app/routes/logistica/reclamacoes/id.py; pode ser testado sem Flask."""
from __future__ import annotations

import re
import sqlite3

from app.services.evidencias import next_available_file_path as _next_available_file_path, sanitize_windows_folder_name as _sanitize_windows_folder_name  # noqa: F401
from app.common.dates import convert_iso_to_br as _convert_iso_to_br
from app.timezone_utils import brasilia_year
from app.common.text import normalize_ascii as _normalize_ascii
from app.schema import schema_logistica as _schema_logistica
import os


BRAND_CODES = {
    'chery': 'CH',
    'changan': 'CG',
    'hyundai': 'HY',
    'nacional': 'NBR',
}


def _extract_year_from_date(value: str) -> int:
    text = _convert_iso_to_br(value)
    try:
        parts = text.split('/')
        if len(parts) >= 3:
            year_token = parts[2].split()[0]
            return int(year_token)
    except Exception:
        pass
    return brasilia_year()


def _brand_code_for_marca(marca: str) -> str:
    raw = _normalize_ascii(marca).strip().lower()
    if raw in BRAND_CODES:
        return BRAND_CODES[raw]
    if raw.startswith('cher'):
        return 'CH'
    if raw.startswith('chan'):
        return 'CG'
    if raw.startswith('hyun'):
        return 'HY'
    if raw.startswith('nac'):
        return 'NBR'
    if raw.startswith('caoa'):
        return 'CAOA'
    return raw[:4].upper() if raw else ''


def _smallest_missing_positive(values: list[int]) -> int:
    used = {int(item) for item in values if int(item or 0) > 0}
    candidate = 1
    while candidate in used:
        candidate += 1
    return candidate


def _ddl_id_logistica(table_name: str) -> str:
    # DDL em app/schema/schema_logistica.py
    return _schema_logistica._ddl_id_logistica(table_name)


def _ensure_table_columns(cur: sqlite3.Cursor, table_name: str) -> None:
    expected_columns = {
        'id_ano': 'INTEGER',
        'ano': 'INTEGER',
        'data': 'TEXT',
        'colaborador': 'TEXT',
        'marca': 'TEXT',
        'modelo': 'TEXT',
        'part_number': 'TEXT',
        'part_name': 'TEXT',
        'qtde': 'INTEGER',
        'lote': 'TEXT',
        'lote_case': 'TEXT',
        'origem': 'TEXT',
        'grupo_falha': 'TEXT',
        'modo_falha': 'TEXT',
        'local_problema': 'TEXT',
        'predio': 'TEXT',
        'descricao_problema': 'TEXT',
        'Titulo_concatenado': 'TEXT',
        'created_by': 'TEXT',
        'status_registro': 'TEXT',
        'cancelado_em': 'TEXT',
        'cancelado_por': 'TEXT',
    }
    cur.execute(f'PRAGMA table_info({table_name})')
    existing = {row[1] for row in cur.fetchall()}
    for column_name, column_type in expected_columns.items():
        if column_name not in existing:
            cur.execute(f'ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}')
    cur.execute(f"UPDATE {table_name} SET status_registro='ATIVO' WHERE COALESCE(TRIM(status_registro), '') = ''")


def _used_existing_id_anos(cur: sqlite3.Cursor, year_value: int) -> list[int]:
    cur.execute(
        """
        SELECT id_ano FROM id_logistica WHERE ano=? AND IFNULL(id_ano, 0) > 0
        UNION
        SELECT id_ano FROM id_logistica_arquivo WHERE ano=? AND IFNULL(id_ano, 0) > 0
        """,
        (year_value, year_value),
    )
    return [int(row[0] if not isinstance(row, sqlite3.Row) else row['id_ano']) for row in cur.fetchall()]


def _used_existing_prefix_seqs(cur: sqlite3.Cursor, year_value: int, prefix: str) -> list[int]:
    like_prefix = f'{prefix}-%'
    cur.execute(
        """
        SELECT bqr FROM id_logistica WHERE ano=? AND bqr LIKE ?
        UNION
        SELECT bqr FROM id_logistica_arquivo WHERE ano=? AND bqr LIKE ?
        """,
        (year_value, like_prefix, year_value, like_prefix),
    )
    sequences: list[int] = []
    pattern = re.compile(rf'^{re.escape(prefix)}-(\d+)-(\d{{2}})$', re.IGNORECASE)
    for row in cur.fetchall():
        bqr_value = row[0] if not isinstance(row, sqlite3.Row) else row['bqr']
        match = pattern.match(str(bqr_value or '').strip())
        if match:
            sequences.append(int(match.group(1)))
    return sequences


def _reset_rowid_sequence_if_empty(cur: sqlite3.Cursor, table_name: str) -> None:
    cur.execute(f'SELECT COUNT(*) FROM {table_name}')
    row = cur.fetchone()
    total = int((row[0] if not isinstance(row, sqlite3.Row) else list(row)[0]) or 0)
    if total == 0:
        cur.execute('DELETE FROM sqlite_sequence WHERE name=?', (table_name,))








def ensure_id_logistica_table(*, _get_conn) -> None:
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_ddl_id_logistica('id_logistica'))
        _ensure_table_columns(cur, 'id_logistica')
        conn.commit()
    finally:
        conn.close()


def ensure_id_logistica_arquivo_table(*, _get_conn) -> None:
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(_ddl_id_logistica('id_logistica_arquivo'))
        _ensure_table_columns(cur, 'id_logistica_arquivo')
        conn.commit()
    finally:
        conn.close()
