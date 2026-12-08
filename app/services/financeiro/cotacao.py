"""Cotação do dólar do Financeiro (tabela financeiro_cotacao_dolar), gravada por Custom Clearance,
Retrabalho/Inspeção e Parada de Linha (sem HTTP)."""
from __future__ import annotations

from app.schema.schema_financeiro import FX_TABLE


def gravar_cotacao(quote_date: str, rate: float, usuario: str, agora: str, *, get_conn, garantir_schema) -> None:
    """Grava (ou atualiza) a cotação do dia. A validação da data e do valor fica em quem chama."""
    garantir_schema()
    conn = get_conn('financeiro')
    try:
        conn.execute(
            f'''
            INSERT INTO {FX_TABLE} (quote_date, usd_brl_rate, updated_at, updated_by)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(quote_date) DO UPDATE SET
                usd_brl_rate=excluded.usd_brl_rate,
                updated_at=excluded.updated_at,
                updated_by=excluded.updated_by
            ''',
            (quote_date, float(rate), agora, usuario),
        )
        conn.commit()
    finally:
        conn.close()
