"""FQE: campanhas (campanhas, VINs e lancamentos).

Unico lugar onde estas tabelas sao criadas/migradas. As rotas apenas importam
os nomes de tabela e chamam as funcoes ensure_* (idempotentes); `init_all()` (app/schema)
chama `ensure_all()` de cada dominio de forma explicita."""
from __future__ import annotations

from app import db_sqlite as _db
from app.db_sqlite import get_conn, get_schema_lock

CAMPAIGNS_TABLE = 'bd_fqe_campanhas'
VINS_TABLE = 'bd_fqe_campanhas_vins'
LAUNCHES_TABLE = 'bd_fqe_campanhas_lancamentos'


def ensure_campanhas(get_conn=get_conn) -> None:
    with get_schema_lock('fqe'):
        conn = get_conn('fqe')
        try:
            conn.execute(f'''
                CREATE TABLE IF NOT EXISTS {CAMPAIGNS_TABLE} (
                    id_campanha TEXT PRIMARY KEY,
                    carro TEXT NOT NULL,
                    versao TEXT NOT NULL,
                    problema TEXT NOT NULL,
                    criado_em TEXT NOT NULL,
                    criado_por TEXT
                )''')
            conn.execute(f'''
                CREATE TABLE IF NOT EXISTS {VINS_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    id_campanha TEXT NOT NULL,
                    vin TEXT NOT NULL,
                    resultado TEXT NOT NULL DEFAULT '',
                    observacao TEXT,
                    lancado_em TEXT,
                    lancado_por TEXT,
                    UNIQUE (id_campanha, vin)
                )''')
            conn.execute(f'CREATE INDEX IF NOT EXISTS idx_{VINS_TABLE}_vin ON {VINS_TABLE}(vin)')
            # Histórico de lançamentos: toda alteração de resultado fica rastreável.
            conn.execute(f'''
                CREATE TABLE IF NOT EXISTS {LAUNCHES_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    id_campanha TEXT NOT NULL,
                    vin TEXT NOT NULL,
                    resultado TEXT NOT NULL,
                    resultado_anterior TEXT,
                    observacao TEXT,
                    lancado_em TEXT NOT NULL,
                    lancado_por TEXT
                )''')
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{LAUNCHES_TABLE}_campanha ON {LAUNCHES_TABLE}(id_campanha, vin)'
            )
            conn.commit()
        finally:
            conn.close()


# JOB/CBU (antes em app/db_sqlite.py; db_sqlite.init_fqe continua como atalho)
def init_fqe() -> None:
    conn = _db.get_conn('fqe')
    try:
        cur = conn.cursor()
        column_sql = ', '.join(
            f'"{column_name}" {column_type}'
            for column_name, column_type in _db.FQE_JOB_COLUMNS.items()
        )
        for table_name in _db.FQE_JOB_TABLES:
            cur.execute(f'CREATE TABLE IF NOT EXISTS "{table_name}" ({column_sql})')
            cur.execute(f'PRAGMA table_info("{table_name}")')
            existing_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
            for column_name, column_type in _db.FQE_JOB_COLUMNS.items():
                if column_name.lower() not in existing_columns:
                    cur.execute(
                        f'ALTER TABLE "{table_name}" '
                        f'ADD COLUMN "{column_name}" {column_type}'
                    )
        request_column_sql = ', '.join(
            f'"{column_name}" {column_type}'
            for column_name, column_type in _db.FQE_CBU_REQUEST_COLUMNS.items()
        )
        cur.execute(f'CREATE TABLE IF NOT EXISTS solicitacao_pecas_cbu ({request_column_sql})')
        cur.execute('PRAGMA table_info("solicitacao_pecas_cbu")')
        existing_request_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
        for column_name, column_type in _db.FQE_CBU_REQUEST_COLUMNS.items():
            if column_name.lower() not in existing_request_columns:
                cur.execute(
                    f'ALTER TABLE "solicitacao_pecas_cbu" '
                    f'ADD COLUMN "{column_name}" {column_type}'
                )
        # Complete legacy requests that were saved before the CBU model existed.
        # Versions are normalized so historical labels with spaces, hyphens or
        # underscores receive the same model as new requests.
        normalized_version = (
            "UPPER(REPLACE(REPLACE(REPLACE(TRIM(COALESCE(versao, '')), ' ', ''), '_', ''), '-', ''))"
        )
        cur.execute(
            f'''
            UPDATE solicitacao_pecas_cbu
               SET model_cbu = CASE {normalized_version}
                   WHEN 'T18FL4PHEV' THEN 'Tiggo 8 PHEV'
                   WHEN 'T1E24LPHEV' THEN 'Tiggo 7 PHEV'
                   WHEN 'M1D' THEN 'M1D'
                   ELSE model_cbu
               END
             WHERE {normalized_version} IN ('T18FL4PHEV', 'T1E24LPHEV', 'M1D')
               AND TRIM(COALESCE(model_cbu, '')) IN ('', '-')
            '''
        )
        cur.execute(
            '''
            CREATE INDEX IF NOT EXISTS idx_solicitacao_pecas_cbu_versao
            ON solicitacao_pecas_cbu (versao)
            '''
        )
        cur.execute(
            '''
            CREATE INDEX IF NOT EXISTS idx_solicitacao_pecas_cbu_vin
            ON solicitacao_pecas_cbu (vin_cbu)
            '''
        )

        stock_column_sql = ', '.join(
            f'"{column_name}" {column_type}'
            for column_name, column_type in _db.FQE_CBU_STOCK_COLUMNS.items()
        )
        cur.execute(f'CREATE TABLE IF NOT EXISTS bd_estoque_cbus ({stock_column_sql})')
        cur.execute('PRAGMA table_info("bd_estoque_cbus")')
        existing_stock_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
        for column_name, column_type in _db.FQE_CBU_STOCK_COLUMNS.items():
            if column_name.lower() not in existing_stock_columns:
                safe_type = column_type.replace(' PRIMARY KEY', '').replace(' NOT NULL', '')
                cur.execute(
                    'ALTER TABLE "bd_estoque_cbus" '
                    f'ADD COLUMN "{column_name}" {safe_type}'
                )

        movement_column_sql = ', '.join(
            f'"{column_name}" {column_type}'
            for column_name, column_type in _db.FQE_CBU_MOVEMENT_COLUMNS.items()
        )
        cur.execute(
            'CREATE TABLE IF NOT EXISTS bd_estoque_cbus_movimentacoes '
            f'(movimento_id INTEGER PRIMARY KEY AUTOINCREMENT, {movement_column_sql})'
        )
        cur.execute('PRAGMA table_info("bd_estoque_cbus_movimentacoes")')
        existing_movement_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
        for column_name, column_type in _db.FQE_CBU_MOVEMENT_COLUMNS.items():
            if column_name.lower() not in existing_movement_columns:
                safe_type = column_type.replace(' PRIMARY KEY', '').replace(' NOT NULL', '')
                cur.execute(
                    'ALTER TABLE "bd_estoque_cbus_movimentacoes" '
                    f'ADD COLUMN "{column_name}" {safe_type}'
                )

        location_column_sql = ', '.join(
            f'"{column_name}" {column_type}'
            for column_name, column_type in _db.FQE_CBU_LOCATION_COLUMNS.items()
        )
        cur.execute(
            'CREATE TABLE IF NOT EXISTS bd_estoque_cbus_enderecos '
            f'(localizacao_id INTEGER PRIMARY KEY AUTOINCREMENT, {location_column_sql})'
        )
        cur.execute('PRAGMA table_info("bd_estoque_cbus_enderecos")')
        existing_location_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
        for column_name, column_type in _db.FQE_CBU_LOCATION_COLUMNS.items():
            if column_name.lower() not in existing_location_columns:
                safe_type = column_type.replace(' PRIMARY KEY', '').replace(' NOT NULL', '')
                cur.execute(
                    'ALTER TABLE "bd_estoque_cbus_enderecos" '
                    f'ADD COLUMN "{column_name}" {safe_type}'
                )
        cur.execute(
            'CREATE UNIQUE INDEX IF NOT EXISTS idx_bd_estoque_cbus_id '
            'ON bd_estoque_cbus (id_cbu)'
        )
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_bd_estoque_cbus_part_number '
            'ON bd_estoque_cbus (part_number)'
        )
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_bd_estoque_cbus_mov_id '
            'ON bd_estoque_cbus_movimentacoes (id_cbu, movimento_id)'
        )
        cur.execute(
            'CREATE UNIQUE INDEX IF NOT EXISTS idx_bd_estoque_cbus_endereco '
            'ON bd_estoque_cbus_enderecos (id_cbu, endereco COLLATE NOCASE)'
        )
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_bd_estoque_cbus_endereco_busca '
            'ON bd_estoque_cbus_enderecos (endereco COLLATE NOCASE)'
        )
        cur.execute(
            '''
            INSERT INTO bd_estoque_cbus_enderecos
                (id_cbu, endereco, quantidade, atualizado_em)
            SELECT s.id_cbu, UPPER(TRIM(COALESCE(s.endereco, ''))),
                   COALESCE(s.qtd, 0), datetime('now', 'localtime')
              FROM bd_estoque_cbus s
             WHERE COALESCE(s.qtd, 0) > 0
               AND NOT EXISTS (
                   SELECT 1
                     FROM bd_estoque_cbus_enderecos l
                    WHERE l.id_cbu = s.id_cbu
               )
            '''
        )
        conn.commit()
    finally:
        conn.close()


def ensure_all() -> None:
    """Cria/migra todas as tabelas do dominio fqe."""
    init_fqe()
    ensure_campanhas()
