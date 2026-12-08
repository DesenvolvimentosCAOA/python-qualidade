"""Qualidade de fornecedor: ajustes de producao e pecas por veiculo (PPM).

Unico lugar onde estas tabelas sao criadas/migradas. As rotas apenas importam
os nomes de tabela e chamam as funcoes ensure_* (idempotentes); `init_all()` (app/schema)
chama `ensure_all()` de cada dominio de forma explicita."""
from __future__ import annotations

from app.db_sqlite import get_conn, get_schema_lock

PRODUCTION_TABLE = 'bd_testes_dev_ppm_producao'
BRAND_TABLE = 'bd_testes_dev_ppm_marca'


def ensure_ajustes_ppm(get_conn=get_conn) -> None:
    with get_schema_lock('banco_dados'):
        conn = get_conn('banco_dados')
        try:
            conn.execute(f'''CREATE TABLE IF NOT EXISTS {PRODUCTION_TABLE} (
                marca TEXT NOT NULL, ano INTEGER NOT NULL, mes INTEGER NOT NULL, veiculos INTEGER NOT NULL,
                atualizado_em TEXT, atualizado_por TEXT, PRIMARY KEY (marca, ano, mes))''')
            conn.execute(f'''CREATE TABLE IF NOT EXISTS {BRAND_TABLE} (
                marca TEXT PRIMARY KEY, pecas_por_veiculo REAL NOT NULL, atualizado_em TEXT, atualizado_por TEXT)''')
            conn.commit()
        finally:
            conn.close()


def ensure_all() -> None:
    """Cria/migra todas as tabelas do dominio qualidade_fornecedor."""
    ensure_ajustes_ppm()
