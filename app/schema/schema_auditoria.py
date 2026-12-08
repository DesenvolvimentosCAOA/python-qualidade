"""Auditoria (dbfiles/auditoria/audit.db, fora dos binds): app/audit_log.py chama no primeiro uso.

Unico lugar onde estas tabelas sao criadas/migradas. As rotas mantem os nomes antigos como funcoes finas,
passando a propria conexao em `connect` (assim patches de testes no modulo de rota continuam valendo)."""
from __future__ import annotations

from app import db_sqlite as _db


def create_audit_eventos(conn) -> None:
    conn.execute('''CREATE TABLE IF NOT EXISTS audit_eventos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts_utc TEXT NOT NULL,
        ts_local TEXT NOT NULL,
        matricula TEXT,
        ip TEXT,
        metodo TEXT,
        endpoint TEXT,
        caminho TEXT,
        consulta TEXT,
        status INTEGER,
        categoria TEXT NOT NULL,
        resultado TEXT NOT NULL,
        detalhe TEXT,
        navegador TEXT)''')


def ensure_all() -> None:
    """Fora do init_all: o caminho do audit.db nao segue _BINDS (nao tocar no banco real em testes)."""
