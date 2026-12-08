"""Financeiro: custos de Custom Clearance, cotacao do dolar, custos padrao, parada de linha e scrap.

Unico lugar onde estas tabelas sao criadas/migradas. As rotas apenas importam
os nomes de tabela e chamam as funcoes ensure_* (idempotentes); `init_all()` (app/schema)
chama `ensure_all()` de cada dominio de forma explicita."""
from __future__ import annotations

from app.db_sqlite import get_conn, get_schema_lock
from app.common.text import strip_text as _clean_text

COST_TABLE = 'financeiro_custom_clearance_costs'
FX_TABLE = 'financeiro_cotacao_dolar'
RATE_TABLE = 'financeiro_custos_padrao'
INPUT_TABLE = 'financeiro_line_stop_monthly_inputs'
SCRAP_TABLE = 'financeiro_scrap_items'
SETTINGS_TABLE = 'financeiro_scrap_settings'
BRANDS = ('CHERY', 'CHANGAN')


def ensure_custom_clearance(get_conn=get_conn) -> None:
    with get_schema_lock('financeiro'):
        conn = get_conn('financeiro')
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {COST_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    brand TEXT NOT NULL DEFAULT 'CHERY',
                    lote_claim TEXT NOT NULL,
                    bl_hawb TEXT NOT NULL DEFAULT '',
                    tax_ii REAL NOT NULL DEFAULT 0,
                    tax_antidumping REAL NOT NULL DEFAULT 0,
                    tax_siscomex_di REAL NOT NULL DEFAULT 0,
                    clearance_dta REAL NOT NULL DEFAULT 0,
                    clearance_cargo_agent REAL NOT NULL DEFAULT 0,
                    clearance_di REAL NOT NULL DEFAULT 0,
                    clearance_capatazia REAL NOT NULL DEFAULT 0,
                    storage_di REAL NOT NULL DEFAULT 0,
                    frete_santos_ps REAL NOT NULL DEFAULT 0,
                    frete_ps_caoa REAL NOT NULL DEFAULT 0,
                    total_brl REAL NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT '',
                    created_by TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            existing_columns = {
                _clean_text(row[1]).lower()
                for row in conn.execute(f'PRAGMA table_info("{COST_TABLE}")').fetchall()
            }
            if 'brand' not in existing_columns:
                conn.execute(
                    f"ALTER TABLE {COST_TABLE} ADD COLUMN brand TEXT NOT NULL DEFAULT 'CHERY'"
                )
            conn.execute(
                f"UPDATE {COST_TABLE} SET brand = 'CHERY' WHERE TRIM(COALESCE(brand, '')) = ''"
            )
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {FX_TABLE} (
                    quote_date TEXT PRIMARY KEY,
                    usd_brl_rate REAL NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{COST_TABLE}_brand_lote ON {COST_TABLE} (brand, lote_claim)'
            )
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{COST_TABLE}_bl ON {COST_TABLE} (bl_hawb)'
            )
            conn.commit()
        finally:
            conn.close()


def ensure_custos_padrao(get_conn=get_conn) -> None:
    with get_schema_lock('financeiro'):
        conn = get_conn('financeiro')
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {RATE_TABLE} (
                    brand TEXT NOT NULL,
                    cost_type TEXT NOT NULL,
                    standard_cost REAL NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (brand, cost_type)
                )
                '''
            )
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {FX_TABLE} (
                    quote_date TEXT PRIMARY KEY,
                    usd_brl_rate REAL NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            conn.commit()
        finally:
            conn.close()


def ensure_parada_linha(get_conn=get_conn) -> None:
    with get_schema_lock('financeiro'):
        conn = get_conn('financeiro')
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {INPUT_TABLE} (
                    brand TEXT NOT NULL,
                    year INTEGER NOT NULL,
                    month INTEGER NOT NULL,
                    ggf_cost REAL NOT NULL DEFAULT 0,
                    mo_cost REAL NOT NULL DEFAULT 0,
                    ttl_produced INTEGER NOT NULL DEFAULT 0,
                    ttl_work_seconds INTEGER NOT NULL DEFAULT 0,
                    produce_meta INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (brand, year, month)
                )
                '''
            )
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {FX_TABLE} (
                    quote_date TEXT PRIMARY KEY,
                    usd_brl_rate REAL NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            conn.commit()
        finally:
            conn.close()


def ensure_scrap(get_conn=get_conn) -> None:
    with get_schema_lock('financeiro'):
        conn = get_conn('financeiro')
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {SCRAP_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    bqrc TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    data_scrap TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT '',
                    created_by TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {SETTINGS_TABLE} (
                    brand TEXT PRIMARY KEY,
                    aliquota_icms REAL NOT NULL DEFAULT 0,
                    aliquota_cofins REAL NOT NULL DEFAULT 0,
                    aliquota_pis REAL NOT NULL DEFAULT 0,
                    quote_date TEXT NOT NULL DEFAULT '',
                    usd_brl_rate REAL NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            for brand in BRANDS:
                conn.execute(
                    f'INSERT OR IGNORE INTO {SETTINGS_TABLE} (brand) VALUES (?)',
                    (brand,),
                )
            conn.execute(
                f'CREATE INDEX IF NOT EXISTS idx_{SCRAP_TABLE}_data ON {SCRAP_TABLE}(data_scrap)'
            )
            conn.commit()
        finally:
            conn.close()


def create_totvs_table(conn, quoted_name: str, columns_sql: str) -> None:
    """Dados Totvs: as colunas vem da configuracao em routes/financeiro/dados_totvs.py."""
    conn.execute(f'CREATE TABLE IF NOT EXISTS {quoted_name} ({columns_sql})')


def ensure_all() -> None:
    """Cria/migra todas as tabelas do dominio financeiro."""
    ensure_custom_clearance()
    ensure_custos_padrao()
    ensure_parada_linha()
    ensure_scrap()
