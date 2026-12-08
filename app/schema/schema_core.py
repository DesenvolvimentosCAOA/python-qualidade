"""Core: usuarios de login (users), reset de senha e pedidos de reset.

Unico lugar onde estas tabelas sao criadas/migradas (antes em app/db_sqlite.py, cujas funcoes
init_* continuam existindo como atalhos para estas). Conexoes e constantes de colunas sao lidas
de `app.db_sqlite` em tempo de chamada, entao trocar `db_sqlite.get_conn`/`_BINDS` em testes vale aqui."""
from __future__ import annotations

import os

from werkzeug.security import generate_password_hash

from app import db_sqlite as _db


def init_core():
    conn = _db.get_conn('core')
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
        """
    )
    # Password reset tokens table
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token TEXT UNIQUE NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_password_resets_user_id ON password_resets(user_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_password_resets_token ON password_resets(token)")
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS password_reset_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            protocol_code TEXT UNIQUE,
            requester_user_id INTEGER NOT NULL,
            requester_username TEXT NOT NULL,
            requester_name TEXT,
            requester_setor TEXT,
            requester_cargo TEXT,
            request_reason TEXT,
            status TEXT NOT NULL DEFAULT 'PENDENTE',
            decision_type TEXT,
            decision_notes TEXT,
            decided_by_user_id INTEGER,
            decided_by_username TEXT,
            requested_at TEXT DEFAULT (datetime('now')),
            decided_at TEXT,
            reset_token TEXT,
            reset_expires_at TEXT,
            reset_used_at TEXT,
            FOREIGN KEY(requester_user_id) REFERENCES users(id)
        )
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS idx_password_reset_requests_status ON password_reset_requests(status)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_password_reset_requests_requester ON password_reset_requests(requester_user_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_password_reset_requests_token ON password_reset_requests(reset_token)")
    cur.execute("PRAGMA table_info(password_reset_requests)")
    existing_request_cols = {row[1] for row in cur.fetchall()}
    request_columns = {
        'protocol_code': 'TEXT',
        'requester_name': 'TEXT',
        'requester_setor': 'TEXT',
        'requester_cargo': 'TEXT',
        'request_reason': 'TEXT',
        'status': 'TEXT',
        'decision_type': 'TEXT',
        'decision_notes': 'TEXT',
        'decided_by_user_id': 'INTEGER',
        'decided_by_username': 'TEXT',
        'requested_at': 'TEXT',
        'decided_at': 'TEXT',
        'reset_token': 'TEXT',
        'reset_expires_at': 'TEXT',
        'reset_used_at': 'TEXT',
    }
    for column_name, column_def in request_columns.items():
        if column_name not in existing_request_cols:
            cur.execute(f"ALTER TABLE password_reset_requests ADD COLUMN {column_name} {column_def}")
    # Bootstrap is explicit; never recreate accounts with a public password.
    from app.auth_security import migrate_credentials, password_error
    bootstrap_password = os.environ.get('QAPP_BOOTSTRAP_ADMIN_PASSWORD')
    cur.execute("SELECT id FROM users WHERE username = ?", ('0000000',))
    if cur.fetchone() is None and bootstrap_password:
        if password_error(bootstrap_password):
            conn.close()
            raise RuntimeError('QAPP_BOOTSTRAP_ADMIN_PASSWORD deve ter pelo menos 12 caracteres.')
        cur.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            ('0000000', generate_password_hash(bootstrap_password)),
        )
    migrate_credentials(conn)
    conn.commit()
    conn.close()


def ensure_all() -> None:
    init_core()
