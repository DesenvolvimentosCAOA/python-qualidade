"""Padroniza nomes de coluna no formato `nome_coluna` (sem espaço, acento ou símbolo).

Roda no início de `init_all()`, antes dos `ensure_*`: renomeia (ALTER TABLE ... RENAME COLUMN) toda coluna cujo nome
tenha caractere fora de `[A-Za-z0-9_]`. O novo nome é derivado do antigo (`nome_padrao`), sem tabela de-para; o SQLite
atualiza índices, gatilhos e views junto. É idempotente: depois da primeira execução não encontra mais nada.
Os rótulos mostrados na tela continuam os de antes (aliases no SQL e rótulos em `app/common/rotulos_colunas.py`).
"""
from __future__ import annotations

import logging
import re
import sqlite3
import unicodedata

log = logging.getLogger(__name__)

# Nomes sem transliteração automática (planilha IDMS Chery).
_ESPECIAIS = {
    '审核人': 'auditor',
    '英文审核意见': 'english_audit_opinion',
    '车架/发动机/变速箱': 'frame_engine_gearbox',
}
_FORA_DO_PADRAO = re.compile(r'[^A-Za-z0-9_]')


def nome_padrao(nome: str) -> str:
    """'Part Number' -> 'part_number'; 'Peça' -> 'peca'; 'VIN/Barcode' -> 'vin_barcode'."""
    if nome in _ESPECIAIS:
        return _ESPECIAIS[nome]
    texto = unicodedata.normalize('NFKD', str(nome)).encode('ascii', 'ignore').decode()
    return re.sub(r'[^A-Za-z0-9]+', '_', texto).strip('_').lower()


def fora_do_padrao(nome: str) -> bool:
    return bool(_FORA_DO_PADRAO.search(str(nome)))


def normalizar_conexao(conn: sqlite3.Connection) -> list[tuple[str, str, str]]:
    """Renomeia as colunas fora do padrão de todas as tabelas da conexão. Devolve [(tabela, antigo, novo)]."""
    feitas = []
    tabelas = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    for tabela in tabelas:
        q_tab = '"' + tabela.replace('"', '""') + '"'
        colunas = [r[1] for r in conn.execute(f'PRAGMA table_info({q_tab})')]
        existentes = {c.lower() for c in colunas}
        for antigo in colunas:
            if not fora_do_padrao(antigo):
                continue
            novo = nome_padrao(antigo)
            if not novo or novo in existentes:
                log.warning('schema: coluna %s.%s não renomeada (destino %r vazio ou já existe)', tabela, antigo, novo)
                continue
            q_ant = '"' + antigo.replace('"', '""') + '"'
            conn.execute(f'ALTER TABLE {q_tab} RENAME COLUMN {q_ant} TO "{novo}"')
            existentes.add(novo)
            feitas.append((tabela, antigo, novo))
    return feitas


def normalizar_bancos(caminhos) -> int:
    """Aplica `normalizar_conexao` em cada banco existente. Devolve o total de colunas renomeadas."""
    import os

    total = 0
    for caminho in caminhos:
        if not caminho or not os.path.exists(caminho):
            continue
        conn = sqlite3.connect(caminho, timeout=30.0)
        try:
            conn.execute('PRAGMA busy_timeout = 30000')
            with conn:
                feitas = normalizar_conexao(conn)
            if feitas:
                log.info('schema: %s colunas renomeadas para o padrão em %s', len(feitas), os.path.basename(os.path.dirname(caminho)))
            total += len(feitas)
        finally:
            conn.close()
    return total
