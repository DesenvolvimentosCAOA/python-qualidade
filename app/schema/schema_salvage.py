"""Salvage: registros/arquivo SVG, sequencia e IDs reaproveitaveis.

Unico lugar onde estas tabelas sao criadas/migradas (antes em app/db_sqlite.py, cujas funcoes
init_* continuam existindo como atalhos para estas). Conexoes e constantes de colunas sao lidas
de `app.db_sqlite` em tempo de chamada, entao trocar `db_sqlite.get_conn`/`_BINDS` em testes vale aqui."""
from __future__ import annotations


from app import db_sqlite as _db


def init_salvage() -> None:
    with _db.get_schema_lock('salvage'):
        conn = _db.get_conn('salvage')
        try:
            cur = conn.cursor()
            column_sql = ', '.join(
                f'"{name}" {column_type}'
                for name, column_type in _db.SALVAGE_COLUMNS.items()
            )
            for table_name in _db.SALVAGE_TABLES:
                existing_info = cur.execute(f'PRAGMA table_info("{table_name}")').fetchall()
                existing_names = [str(row[1]).lower() for row in existing_info]
                if (existing_info and 'defeito' not in existing_names
                        and cur.execute(f'SELECT 1 FROM "{table_name}" LIMIT 1').fetchone() is None):
                    cur.execute(f'DROP TABLE "{table_name}"')
                cur.execute(f'CREATE TABLE IF NOT EXISTS "{table_name}" ({column_sql})')
                existing = {
                    str(row[1]).lower()
                    for row in cur.execute(f'PRAGMA table_info("{table_name}")')
                }
                for name, column_type in _db.SALVAGE_COLUMNS.items():
                    if name.lower() not in existing:
                        cur.execute(
                            f'ALTER TABLE "{table_name}" ADD COLUMN "{name}" {column_type}'
                        )
                cur.execute(
                    f'CREATE UNIQUE INDEX IF NOT EXISTS "idx_{table_name}_id_svg" '
                    f'ON "{table_name}" ("id_svg")'
                )
            cur.execute(
                'CREATE TABLE IF NOT EXISTS bd_svg_sequence '
                '(ano INTEGER PRIMARY KEY, ultimo_numero INTEGER NOT NULL)'
            )
            cur.execute(
                'CREATE TABLE IF NOT EXISTS bd_svg_reusable_ids '
                '(ano INTEGER NOT NULL, numero INTEGER NOT NULL, liberado_em TEXT NOT NULL, '
                'PRIMARY KEY (ano, numero))'
            )
            conn.commit()
        finally:
            conn.close()


def ensure_all() -> None:
    init_salvage()
