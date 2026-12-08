"""Regras de negocio de sqe > reclamacoes > id > schema (sem HTTP).

Usado pelas rotas em app/routes/sqe/reclamacoes/id/schema.py; pode ser testado sem Flask."""
from __future__ import annotations

import re
import sqlite3
import unicodedata

from app.schema import schema_sqe as _schema_sqe
from app.timezone_utils import brasilia_year


def _ddl_id_ckd(table_name: str) -> str:
    # DDL em app/schema/schema_sqe.py
    return _schema_sqe._ddl_id_ckd(table_name)


def _ddl_id_subpartes(table_name: str) -> str:
    # DDL em app/schema/schema_sqe.py
    return _schema_sqe._ddl_id_subpartes(table_name)


def _brand_code_from_text(value: str) -> str:
    try:
        normalized = unicodedata.normalize('NFD', str(value or '')).encode('ascii', 'ignore').decode('ascii').strip().lower()
    except Exception:
        normalized = str(value or '').strip().lower()
    mapping = {
        'chery': 'CH',
        'changan': 'CG',
        'hyundai': 'HY',
        'nacional': 'NBR',
    }
    return mapping.get(normalized, '')


def _brand_key_from_text(value: str) -> str:
    try:
        normalized = unicodedata.normalize('NFD', str(value or '')).encode('ascii', 'ignore').decode('ascii').strip().lower()
    except Exception:
        normalized = str(value or '').strip().lower()
    mapping = {
        'chery': 'chery',
        'changan': 'changan',
        'hyundai': 'hyundai',
        'nacional': 'nacional',
        'ch': 'chery',
        'cg': 'changan',
    }
    return mapping.get(normalized, '')


def _brand_label_from_key(value: str) -> str:
    mapping = {
        'chery': 'Chery',
        'changan': 'Changan',
        'hyundai': 'Hyundai',
        'nacional': 'Nacional',
    }
    return mapping.get((value or '').strip().lower(), '')


def _used_existing_subparte_prefix_seqs(cur: sqlite3.Cursor, full_bqr_prefix: str, yy: int) -> list[int]:
    like_prefix = f"{full_bqr_prefix}-%-{yy:02d}"
    cur.execute(
        '''
        SELECT "BQR" AS bqr FROM id_subpartes WHERE "BQR" LIKE ?
        UNION
        SELECT "BQR" AS bqr FROM id_subpartes_arquivo WHERE "BQR" LIKE ?
        ''',
        (like_prefix, like_prefix),
    )
    rows = cur.fetchall()
    seqs: list[int] = []
    for row in rows:
        bqr_val = row[0] if not isinstance(row, sqlite3.Row) else row['bqr']
        seq = _extract_seq_from_bqr(bqr_val, full_bqr_prefix)
        if seq > 0:
            seqs.append(seq)
    return seqs


def _next_subparte_bqr(cur: sqlite3.Cursor, full_bqr_prefix: str, ano_val: int) -> str:
    yy = int(ano_val) % 100
    raw_prefix = re.sub(r'[^A-Z0-9-]+', '', str(full_bqr_prefix or '').strip().upper())
    normalized_prefix = re.sub(r'-{2,}', '-', raw_prefix).strip('-')
    if '-' not in normalized_prefix and normalized_prefix.endswith('SP') and len(normalized_prefix) > 2:
        normalized_prefix = f"{normalized_prefix[:-2]}-SP"
    seq = _smallest_missing_positive(_used_existing_subparte_prefix_seqs(cur, normalized_prefix, yy))
    return f'{normalized_prefix}-{seq}-{yy:02d}'


def _extract_seq_from_bqr(bqr_text: str, prefix: str) -> int:
    try:
        text = (bqr_text or '').strip().upper()
        pref = (prefix or '').strip().upper()
        match = re.match(rf'^{re.escape(pref)}-(\d+)-\d{{2}}$', text)
        return int(match.group(1)) if match else 0
    except Exception:
        return 0


def _smallest_missing_positive(values: list[int]) -> int:
    used = {int(value) for value in values if int(value or 0) > 0}
    candidate = 1
    while candidate in used:
        candidate += 1
    return candidate


def _smallest_missing_seq_from(values: list[int], minimum: int = 1) -> int:
    used = {int(value) for value in values if int(value or 0) > 0}
    candidate = max(int(minimum or 1), 1)
    while candidate in used:
        candidate += 1
    return candidate


def _used_existing_id_anos(cur: sqlite3.Cursor, ano_val: int) -> list[int]:
    cur.execute(
        """
        SELECT id_ano FROM id_ckd WHERE ano=? AND IFNULL(id_ano, 0) > 0
        UNION
        SELECT id_ano FROM id_ckd_arquivo WHERE ano=? AND IFNULL(id_ano, 0) > 0
        """,
        (ano_val, ano_val),
    )
    rows = cur.fetchall()
    return [int(row[0] if not isinstance(row, sqlite3.Row) else row['id_ano']) for row in rows]


def _used_existing_prefix_seqs(cur: sqlite3.Cursor, ano_val: int, full_bqr_prefix: str) -> list[int]:
    like_prefix = f"{full_bqr_prefix}-%"
    cur.execute(
        """
        SELECT bqr FROM id_ckd WHERE ano=? AND bqr LIKE ?
        UNION
        SELECT bqr FROM id_ckd_arquivo WHERE ano=? AND bqr LIKE ?
        """,
        (ano_val, like_prefix, ano_val, like_prefix),
    )
    rows = cur.fetchall()
    seqs: list[int] = []
    for row in rows:
        bqr_val = row[0] if not isinstance(row, sqlite3.Row) else row['bqr']
        seq = _extract_seq_from_bqr(bqr_val, full_bqr_prefix)
        if seq > 0:
            seqs.append(seq)
    return seqs


def ensure_id_subpartes_table(*, _get_conn):
    ddl = _ddl_id_subpartes('id_subpartes')
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        cur.execute("PRAGMA table_info(id_subpartes)")
        cols = [r[1] for r in cur.fetchall()]
        if 'id_ano' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN id_ano INTEGER")
        if 'ano' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN ano INTEGER")
        if 'created_by' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN created_by TEXT")
        if 'status_registro' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN status_registro TEXT")
        if 'cancelado_em' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN cancelado_em TEXT")
        if 'cancelado_por' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN cancelado_por TEXT")
        if 'emitted_at' not in cols:
            cur.execute("ALTER TABLE id_subpartes ADD COLUMN emitted_at TEXT")
        cur.execute("UPDATE id_subpartes SET status_registro='ATIVO' WHERE COALESCE(TRIM(status_registro),'') = ''")
        cur.execute(
            '''
            UPDATE id_subpartes
               SET id_ano = COALESCE(id_ano, id)
             WHERE IFNULL(id_ano, 0) = 0
            '''
        )
        cur.execute(
            '''
            UPDATE id_subpartes
               SET ano = CASE
                   WHEN COALESCE("Data", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*'
                   THEN CAST(substr("Data", 7, 4) AS INTEGER)
                   WHEN COALESCE("Data", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                   THEN CAST(substr("Data", 1, 4) AS INTEGER)
                   ELSE ?
               END
             WHERE IFNULL(ano, 0) = 0
            ''',
            (brasilia_year(),),
        )
        cur.execute(
            '''
            UPDATE id_subpartes
               SET emitted_at = COALESCE("Data", '')
             WHERE COALESCE(TRIM(emitted_at), '') = ''
               AND COALESCE(TRIM("Data"), '') <> ''
            '''
        )
        conn.commit()
    finally:
        conn.close()


def ensure_id_subpartes_arquivo_table(*, _get_conn):
    ddl = _ddl_id_subpartes('id_subpartes_arquivo')
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        cur.execute("PRAGMA table_info(id_subpartes_arquivo)")
        cols = [r[1] for r in cur.fetchall()]
        if 'id_ano' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN id_ano INTEGER")
        if 'ano' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN ano INTEGER")
        if 'created_by' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN created_by TEXT")
        if 'status_registro' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN status_registro TEXT")
        if 'cancelado_em' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN cancelado_em TEXT")
        if 'cancelado_por' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN cancelado_por TEXT")
        if 'emitted_at' not in cols:
            cur.execute("ALTER TABLE id_subpartes_arquivo ADD COLUMN emitted_at TEXT")
        cur.execute("UPDATE id_subpartes_arquivo SET status_registro='ATIVO' WHERE COALESCE(TRIM(status_registro),'') = ''")
        cur.execute(
            '''
            UPDATE id_subpartes_arquivo
               SET id_ano = COALESCE(id_ano, id)
             WHERE IFNULL(id_ano, 0) = 0
            '''
        )
        cur.execute(
            '''
            UPDATE id_subpartes_arquivo
               SET ano = CASE
                   WHEN COALESCE("Data", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*'
                   THEN CAST(substr("Data", 7, 4) AS INTEGER)
                   WHEN COALESCE("Data", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                   THEN CAST(substr("Data", 1, 4) AS INTEGER)
                   ELSE ?
               END
             WHERE IFNULL(ano, 0) = 0
            ''',
            (brasilia_year(),),
        )
        cur.execute(
            '''
            UPDATE id_subpartes_arquivo
               SET emitted_at = COALESCE("Data", '')
             WHERE COALESCE(TRIM(emitted_at), '') = ''
               AND COALESCE(TRIM("Data"), '') <> ''
            '''
        )
        conn.commit()
    finally:
        conn.close()


def ensure_id_ckd_table(*, _get_conn, _migrate_dates):
    """Cria a tabela id_ckd se não existir."""
    ddl = _ddl_id_ckd('id_ckd')
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        cur.execute("PRAGMA table_info(id_ckd)")
        cols = [r[1] for r in cur.fetchall()]
        if 'id_ano' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN id_ano INTEGER")
        if 'ano' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN ano INTEGER")
        if 'predio' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN predio TEXT")
        if 'created_by' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN created_by TEXT")
        if 'status_registro' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN status_registro TEXT")
        if 'cancelado_em' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN cancelado_em TEXT")
        if 'cancelado_por' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN cancelado_por TEXT")
        if 'emitted_at' not in cols:
            cur.execute("ALTER TABLE id_ckd ADD COLUMN emitted_at TEXT")
        cur.execute("UPDATE id_ckd SET status_registro='ATIVO' WHERE COALESCE(TRIM(status_registro),'') = ''")
        cur.execute(
            """
            UPDATE id_ckd
                             SET emitted_at = COALESCE(data, '')
             WHERE COALESCE(TRIM(emitted_at), '') = ''
               AND COALESCE(TRIM(data), '') <> ''
            """
        )
        conn.commit()
        _migrate_dates(cur, 'id_ckd')
    finally:
        conn.close()


def ensure_id_ckd_arquivo_table(*, _get_conn, _migrate_dates):
    """Cria a tabela id_ckd_arquivo (mesmo schema de id_ckd)."""
    ddl = _ddl_id_ckd('id_ckd_arquivo')
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        cur.execute("PRAGMA table_info(id_ckd_arquivo)")
        cols = [r[1] for r in cur.fetchall()]
        if 'id_ano' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN id_ano INTEGER")
        if 'ano' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN ano INTEGER")
        if 'predio' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN predio TEXT")
        if 'created_by' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN created_by TEXT")
        if 'status_registro' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN status_registro TEXT")
        if 'cancelado_em' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN cancelado_em TEXT")
        if 'cancelado_por' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN cancelado_por TEXT")
        if 'emitted_at' not in cols:
            cur.execute("ALTER TABLE id_ckd_arquivo ADD COLUMN emitted_at TEXT")
        cur.execute("UPDATE id_ckd_arquivo SET status_registro='ATIVO' WHERE COALESCE(TRIM(status_registro),'') = ''")
        conn.commit()
        _migrate_dates(cur, 'id_ckd_arquivo')
    finally:
        conn.close()


def _reserve_next_numbers(cur: sqlite3.Cursor, ano_val: int, full_bqr_prefix: str, *, _bqr_sequence_floor) -> tuple[int, int]:
    """Reserva, de forma atômica, o menor id_ano livre e o menor sequencial livre do prefixo."""
    next_id_ano = _smallest_missing_positive(_used_existing_id_anos(cur, ano_val))
    next_seq = _smallest_missing_seq_from(
        _used_existing_prefix_seqs(cur, ano_val, full_bqr_prefix),
        _bqr_sequence_floor(ano_val, full_bqr_prefix),
    )
    return next_id_ano, next_seq
