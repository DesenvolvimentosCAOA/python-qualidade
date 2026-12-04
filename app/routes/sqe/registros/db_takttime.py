from app.db_sqlite import get_conn, init_sqe


TABLE_NAME = 'registros_takttime'


def ensure_schema() -> None:
    """Ensure the takt time table exists and has expected columns."""
    init_sqe()  # also ensures directories and base tables
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                code TEXT PRIMARY KEY,
                tipo TEXT,
                item TEXT,
                conteudo TEXT,
                atividade TEXT,
                atividade_eng TEXT,
                tempo TEXT
            )
            """
        )
        # Lightweight migrations for missing columns
        cur.execute(f"PRAGMA table_info({TABLE_NAME})")
        existing_cols = {row[1] for row in cur.fetchall()}
        for col in ('tipo', 'item', 'conteudo', 'atividade_eng'):
            if col not in existing_cols:
                cur.execute(f"ALTER TABLE {TABLE_NAME} ADD COLUMN {col} TEXT")
        conn.commit()
    finally:
        conn.close()


def list_all() -> list[dict]:
    """Return all takt time rows as a list of dicts."""
    ensure_schema()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f"SELECT code, tipo, item, conteudo, atividade, atividade_eng, tempo FROM {TABLE_NAME} ORDER BY code"
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def next_code(prefix: str) -> str:
    """Generate the next sequential code as PREFIX-N (e.g., C-1, I-2)."""
    ensure_schema()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f"SELECT code FROM {TABLE_NAME} WHERE code LIKE ?",
            (f"{prefix}-%",)
        )
        max_n = 0
        for row in cur.fetchall():
            code = row[0] or ''
            num_part = code.split('-', 1)[1] if '-' in code else ''
            try:
                n = int(num_part)
                if n > max_n:
                    max_n = n
            except Exception:
                continue
        return f"{prefix}-{max_n + 1}"
    finally:
        conn.close()


def create_entry(prefix: str, tipo: str, item: str, conteudo: str, atividade: str, atividade_eng: str, tempo: str) -> dict:
    """Create a new takttime entry using the next code for the prefix.

    Returns the created row as a dict.
    """
    ensure_schema()
    code = next_code(prefix)
    upsert(code, tipo, item, conteudo, atividade, atividade_eng, tempo)
    return {
        'code': code,
        'tipo': tipo,
        'item': item,
        'conteudo': conteudo,
        'atividade': atividade,
        'atividade_eng': atividade_eng,
        'tempo': tempo,
    }


def upsert(
    code: str,
    tipo: str | None = None,
    item: str | None = None,
    conteudo: str | None = None,
    atividade: str | None = None,
    atividade_eng: str | None = None,
    tempo: str | None = None,
) -> None:
    """Insert or replace a takt time entry.

    tempo is stored as text in the format hh:mm:ss.
    """
    ensure_schema()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            INSERT INTO {TABLE_NAME} (code, tipo, item, conteudo, atividade, atividade_eng, tempo)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET
                tipo=excluded.tipo,
                item=excluded.item,
                conteudo=excluded.conteudo,
                atividade=excluded.atividade,
                atividade_eng=excluded.atividade_eng,
                tempo=excluded.tempo
            """,
            (code, tipo, item, conteudo, atividade, atividade_eng, tempo),
        )
        conn.commit()
    finally:
        conn.close()


def delete(code: str) -> bool:
    """Delete a takt time entry by code. Returns True if a row was deleted."""
    ensure_schema()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(f"DELETE FROM {TABLE_NAME} WHERE code = ?", (code,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def clear_all() -> None:
    """Remove all rows from the takt time table."""
    ensure_schema()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(f"DELETE FROM {TABLE_NAME}")
        conn.commit()
    finally:
        conn.close()


def bulk_upsert(rows: list[dict]) -> None:
    """Upsert multiple rows in a single transaction."""
    if not rows:
        return
    ensure_schema()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.executemany(
            f"""
            INSERT INTO {TABLE_NAME} (code, tipo, item, conteudo, atividade, atividade_eng, tempo)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET
                tipo=excluded.tipo,
                item=excluded.item,
                conteudo=excluded.conteudo,
                atividade=excluded.atividade,
                atividade_eng=excluded.atividade_eng,
                tempo=excluded.tempo
            """,
            [
                (
                    r.get('code'),
                    r.get('tipo'),
                    r.get('item'),
                    r.get('conteudo'),
                    r.get('atividade'),
                    r.get('atividade_eng'),
                    r.get('tempo'),
                )
                for r in rows
            ],
        )
        conn.commit()
    finally:
        conn.close()


def replace_all(rows: list[dict]) -> None:
    """Replace the table contents with the provided rows."""
    ensure_schema()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(f"DELETE FROM {TABLE_NAME}")
        if rows:
            cur.executemany(
                f"""
                INSERT INTO {TABLE_NAME} (code, tipo, item, conteudo, atividade, atividade_eng, tempo)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r.get('code'),
                        r.get('tipo'),
                        r.get('item'),
                        r.get('conteudo'),
                        r.get('atividade'),
                        r.get('atividade_eng'),
                        r.get('tempo'),
                    )
                    for r in rows
                ],
            )
        conn.commit()
    finally:
        conn.close()


# Create the table eagerly when this module is imported.
ensure_schema()
