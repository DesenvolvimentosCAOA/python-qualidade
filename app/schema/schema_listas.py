"""Listas mestras (SQE e Logistica): tabelas montadas a partir da definicao de campos de cada lista.

Unico lugar onde estas tabelas sao criadas/migradas. As rotas mantem os nomes antigos como funcoes finas,
passando a propria conexao em `connect` (assim patches de testes no modulo de rota continuam valendo)."""
from __future__ import annotations

import sqlite3

from app import db_sqlite as _db
from app.common.sql import quote_identifier as _quote_identifier


def ensure_table_with_fields(cur: sqlite3.Cursor, table_name: str, fields: list[dict]) -> None:
    column_defs = ['row_ID INTEGER PRIMARY KEY AUTOINCREMENT']
    for field in fields:
        if field['key'] == 'row_id':
            continue
        field_type = 'INTEGER' if field['type'] == 'integer' else 'TEXT'
        column_defs.append(f'{_quote_identifier(field["db"])} {field_type}')
    cur.execute(f'CREATE TABLE IF NOT EXISTS {_quote_identifier(table_name)} ({", ".join(column_defs)})')


def ensure_all() -> None:
    """As tabelas dependem da definicao de campos de cada lista; sao criadas pelas telas sob demanda."""
