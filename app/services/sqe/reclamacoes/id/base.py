"""Regras de negocio de sqe > reclamacoes > id > base (sem HTTP).

Usado pelas rotas em app/routes/sqe/reclamacoes/id/base.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.timezone_utils import BRASILIA_TZ
from app.common.dates import convert_iso_to_br as _convert_iso_to_br
from datetime import datetime
import sqlite3


def _copy_table_data(src_conn: sqlite3.Connection, dst_conn: sqlite3.Connection, table_name: str, *, _quote_identifier, _table_exists) -> None:
    src_cur = src_conn.cursor()
    dst_cur = dst_conn.cursor()

    src_cur.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    row = src_cur.fetchone()
    create_sql = (row['sql'] if isinstance(row, sqlite3.Row) else (row[0] if row else '')) or ''
    if create_sql and not _table_exists(dst_conn, table_name):
        dst_cur.execute(create_sql)

    if not _table_exists(dst_conn, table_name):
        return

    src_cols = [item['name'] for item in src_cur.execute(f'PRAGMA table_info({_quote_identifier(table_name)})').fetchall() or []]
    dst_cols = [item['name'] for item in dst_cur.execute(f'PRAGMA table_info({_quote_identifier(table_name)})').fetchall() or []]
    common_cols = [col for col in src_cols if col in dst_cols]
    if not common_cols:
        return

    column_sql = ', '.join(_quote_identifier(col) for col in common_cols)
    placeholders = ', '.join(['?'] * len(common_cols))
    src_cur.execute(f'SELECT {column_sql} FROM {_quote_identifier(table_name)}')
    rows = src_cur.fetchall() or []
    if not rows:
        return

    dst_cur.executemany(
        f'INSERT OR IGNORE INTO {_quote_identifier(table_name)} ({column_sql}) VALUES ({placeholders})',
        [tuple(row[col] for col in common_cols) for row in rows],
    )


def _parse_any_datetime(val: object) -> datetime | None:
    raw = str(val or '').strip()
    if not raw:
        return None

    candidates = (
        '%Y-%m-%d %H:%M:%S',
        '%Y-%m-%d %H:%M',
        '%Y-%m-%d',
        '%d/%m/%Y %H:%M:%S',
        '%d/%m/%Y %H:%M',
        '%d/%m/%Y',
    )

    for fmt in candidates:
        try:
            parsed = datetime.strptime(raw, fmt)
            return parsed.replace(tzinfo=BRASILIA_TZ)
        except Exception:
            continue

    try:
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=BRASILIA_TZ)
        return parsed.astimezone(BRASILIA_TZ)
    except Exception:
        return None


def _migrate_dates(cur: sqlite3.Cursor, table: str) -> None:
    rows = cur.execute(f"SELECT id, data FROM {table}").fetchall()
    for row in rows:
        br = _convert_iso_to_br(row['data'])
        if br != row['data']:
            cur.execute(f"UPDATE {table} SET data=? WHERE id=?", (br, row['id']))
    cur.connection.commit()
