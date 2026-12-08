"""Logistica: IDs de reclamacao, pendencias, status de relatorios e lotes de embarque.

Unico lugar onde estas tabelas sao criadas/migradas. As rotas mantem os nomes antigos como funcoes finas,
passando a propria conexao em `connect` (assim patches de testes no modulo de rota continuam valendo)."""
from __future__ import annotations

from app import db_sqlite as _db


STATUS_TABLE = 'relatorios_status_logistica'
PENDENCIAS_TABLE = 'pendencias_logistica'


def _ddl_id_logistica(table_name: str) -> str:
    return f"""
    CREATE TABLE IF NOT EXISTS {table_name} (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bqr TEXT NOT NULL,
        tipo_id TEXT NOT NULL,
        id_ano INTEGER,
        ano INTEGER,
        data TEXT,
        colaborador TEXT,
        marca TEXT,
        modelo TEXT,
        part_number TEXT,
        part_name TEXT,
        qtde INTEGER,
        lote TEXT,
        lote_case TEXT,
        origem TEXT,
        grupo_falha TEXT,
        modo_falha TEXT,
        local_problema TEXT,
        predio TEXT,
        descricao_problema TEXT,
        Titulo_concatenado TEXT,
        created_by TEXT,
        status_registro TEXT,
        cancelado_em TEXT,
        cancelado_por TEXT
    );
    """


def ensure_relatorios_status(connect=None) -> None:
    connect = connect or (lambda: _db.get_conn('logistica'))
    marcas: list[str] = []
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {STATUS_TABLE} (
                rid INTEGER PRIMARY KEY,
                generated_at TEXT,
                generated_count INTEGER NOT NULL DEFAULT 0,
                downloaded_at TEXT,
                downloaded_count INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def ensure_pendencias(connect=None) -> None:
    connect = connect or (lambda: _db.get_conn('logistica'))
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{PENDENCIAS_TABLE}'")
        if cur.fetchone():
            cur.execute(f'PRAGMA table_info({PENDENCIAS_TABLE})')
            cols = [row[1] for row in cur.fetchall()]
            if 'id' in cols:
                cur.execute(f'DROP TABLE {PENDENCIAS_TABLE}')
        cur.execute(
            f"CREATE TABLE IF NOT EXISTS {PENDENCIAS_TABLE} ("
            "  bqr TEXT PRIMARY KEY,"
            "  tipo_pendencia TEXT,"
            "  item_pendencia TEXT,"
            "  comentario TEXT,"
            "  colaborador TEXT,"
            "  status TEXT,"
            "  data_abertura TEXT,"
            "  data_fechamento TEXT"
            ")"
        )
        cur.execute(f'PRAGMA table_info({PENDENCIAS_TABLE})')
        cols = {row[1] for row in cur.fetchall()}
        if 'item_pendencia' not in cols:
            cur.execute(f'ALTER TABLE {PENDENCIAS_TABLE} ADD COLUMN item_pendencia TEXT')
        if 'pendencias_json' not in cols:
            cur.execute(f'ALTER TABLE {PENDENCIAS_TABLE} ADD COLUMN pendencias_json TEXT')
        conn.commit()
    finally:
        conn.close()


def create_lotes_table(conn, table_name: str, definitions: str) -> None:
    conn.execute(f"CREATE TABLE {table_name} ({definitions})")


def ensure_all() -> None:
    """Nada e criado no boot: estas tabelas sao criadas pelas telas."""


def ensure_sob_demanda() -> None:
    ensure_relatorios_status()
    ensure_pendencias()
