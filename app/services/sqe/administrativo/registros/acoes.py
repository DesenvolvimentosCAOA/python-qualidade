"""Regras de negocio de sqe > administrativo > registros > acoes (sem HTTP).

Usado pelas rotas em app/routes/sqe/administrativo/registros/acoes.py; pode ser testado sem Flask."""
from __future__ import annotations
import sqlite3


def _archive_record(cur: sqlite3.Cursor, rid: int) -> dict:
    cur.execute('SELECT * FROM id_ckd WHERE id=?', (rid,))
    row = cur.fetchone()
    if not row:
        return {'ok': False, 'error': f'ID {rid} não encontrado.'}

    cur.execute('PRAGMA table_info(id_ckd_arquivo)')
    cols = [item[1] for item in cur.fetchall() if item[1] != 'id']
    data_map = {col: row[col] for col in cols if col in row.keys()}
    bqr = str(data_map.get('bqr') or '').strip()

    existing_row = None
    if bqr:
        cur.execute('SELECT id FROM id_ckd_arquivo WHERE UPPER(TRIM(bqr)) = UPPER(TRIM(?)) ORDER BY id DESC LIMIT 1', (bqr,))
        existing_row = cur.fetchone()

    if existing_row:
        set_clause = ', '.join([f'{col}=?' for col in cols])
        cur.execute(f'UPDATE id_ckd_arquivo SET {set_clause} WHERE id=?', [data_map.get(col) for col in cols] + [existing_row[0]])
        archived_id = int(existing_row[0])
    else:
        placeholders = ','.join(['?'] * len(cols))
        cur.execute(f"INSERT INTO id_ckd_arquivo ({','.join(cols)}) VALUES ({placeholders})", [data_map.get(col) for col in cols])
        archived_id = int(cur.lastrowid)

    cur.execute('DELETE FROM id_ckd WHERE id=?', (rid,))
    return {'ok': True, 'removed_id': rid, 'archived_id': archived_id, 'bqr': bqr}
