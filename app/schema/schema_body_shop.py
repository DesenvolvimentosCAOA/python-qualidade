"""Body Shop: retrabalho.

Unico lugar onde estas tabelas sao criadas/migradas. As rotas apenas importam
os nomes de tabela e chamam as funcoes ensure_* (idempotentes); `init_all()` (app/schema)
chama `ensure_all()` de cada dominio de forma explicita."""
from __future__ import annotations

from app.db_sqlite import get_conn, get_schema_lock

TABLE_NAME = 'bd_body_retrabalho'


def ensure_retrabalho(get_conn=get_conn) -> None:
    conn = get_conn('body_shop')
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                display_id TEXT,
                marca TEXT,
                modelo TEXT,
                part_number TEXT,
                part_name TEXT,
                problema TEXT,
                atividade TEXT,
                code TEXT,
                tempo TEXT,
                predio TEXT,
                observacao TEXT,
                status TEXT DEFAULT 'ATIVO',
                created_at TEXT,
                updated_at TEXT
            )
            """
        )
        cur.execute(f'PRAGMA table_info({TABLE_NAME})')
        existing = {row[1] for row in (cur.fetchall() or [])}
        columns = {
            'display_id': 'TEXT',
            'marca': 'TEXT',
            'modelo': 'TEXT',
            'part_number': 'TEXT',
            'part_name': 'TEXT',
            'problema': 'TEXT',
            'atividade': 'TEXT',
            'code': 'TEXT',
            'tempo': 'TEXT',
            'predio': 'TEXT',
            'observacao': 'TEXT',
            'status': "TEXT DEFAULT 'ATIVO'",
            'created_at': 'TEXT',
            'updated_at': 'TEXT',
        }
        for column_name, column_def in columns.items():
            if column_name not in existing:
                cur.execute(f'ALTER TABLE {TABLE_NAME} ADD COLUMN {column_name} {column_def}')
        conn.commit()
    finally:
        conn.close()


def ensure_all() -> None:
    """Cria/migra todas as tabelas do dominio body_shop."""
    ensure_retrabalho()
