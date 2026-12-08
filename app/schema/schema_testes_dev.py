"""Testes-Dev: feedback do motor de deteccao e mapa da montadora.

Unico lugar onde estas tabelas sao criadas/migradas. As rotas mantem os nomes antigos como funcoes finas,
passando a propria conexao em `connect` (assim patches de testes no modulo de rota continuam valendo)."""
from __future__ import annotations

from app import db_sqlite as _db


FEEDBACK_TABLE = 'testes_dev_detection_feedback'
TABLE_NAME = 'bd_testes_dev_mapa_elementos'
META_TABLE = 'bd_testes_dev_mapa_meta'


def ensure_feedback_table(conn) -> None:
    # Mesma tabela da versão anterior do motor: o feedback já registrado é preservado.
    conn.execute(f'''
        CREATE TABLE IF NOT EXISTS {FEEDBACK_TABLE} (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, username TEXT,
            query_signature TEXT NOT NULL, query_bqr TEXT, match_bqr TEXT, match_source TEXT,
            score INTEGER, verdict TEXT NOT NULL, notes TEXT, payload_json TEXT)''')
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_detection_feedback_pair ON {FEEDBACK_TABLE}(query_signature, match_bqr)')


def create_mapa_elementos(conn) -> None:
    conn.execute(
        f'''
        CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo TEXT,
            nome TEXT NOT NULL,
            categoria TEXT NOT NULL,
            cor TEXT NOT NULL,
            descricao TEXT,
            geometria TEXT NOT NULL,
            criado_em TEXT,
            criado_por TEXT,
            atualizado_em TEXT,
            atualizado_por TEXT
        )
        '''
    )


def create_mapa_meta(conn) -> None:
    conn.execute(f'CREATE TABLE IF NOT EXISTS {META_TABLE} (chave TEXT PRIMARY KEY, valor TEXT)')


def ensure_all() -> None:
    """Nada no boot: criadas pelas telas (o mapa tambem faz a carga inicial do desenho)."""
