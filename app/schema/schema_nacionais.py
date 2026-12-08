"""Nacionais: Job Allotment e IDF (importacoes, RNC, producao, BOM, fornecedores, fechamento).

Unico lugar onde estas tabelas sao criadas/migradas. As rotas mantem os nomes antigos como funcoes finas,
passando a propria conexao em `connect` (assim patches de testes no modulo de rota continuam valendo)."""
from __future__ import annotations

from app import db_sqlite as _db


def ensure_job_nacionais(connect=None):
    connect = connect or (lambda: _db.get_conn('nacionais'))
    ddl = """
    CREATE TABLE IF NOT EXISTS job_nacionais (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        part_number TEXT,
        part_name TEXT,
        unidade TEXT,
        fornecedor_item TEXT,
        fonte TEXT,
        estrutura_media REAL,
        lote_minimo INTEGER,
        valor_unitario REAL
    );
    """
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        conn.commit()
    finally:
        conn.close()


def ensure_idf_tables(bind: str = 'nacionais', connect=None) -> None:
    connect = connect or _db.get_conn
    with _db.get_schema_lock(bind):
        conn = connect(bind)
        try:
            conn.executescript('''
            CREATE TABLE IF NOT EXISTS idf_import_lote (
                id INTEGER PRIMARY KEY AUTOINCREMENT, base TEXT NOT NULL, arquivo TEXT, sha256 TEXT, formato TEXT,
                linhas_lidas INTEGER DEFAULT 0, linhas_aceitas INTEGER DEFAULT 0, linhas_rejeitadas INTEGER DEFAULT 0,
                duplicadas INTEGER DEFAULT 0, avisos TEXT, status TEXT NOT NULL, mensagem TEXT,
                importado_em TEXT, importado_por TEXT);
            CREATE INDEX IF NOT EXISTS ix_idf_import_lote_base ON idf_import_lote (base, status, id);

            CREATE TABLE IF NOT EXISTS idf_rnc_registro (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, linha INTEGER, rnc_aq TEXT, id_app TEXT,
                ano_lista INTEGER, data TEXT, ano INTEGER, mes INTEGER, categoria_origem TEXT, categoria TEXT,
                fornecedor TEXT, fornecedor_norm TEXT, modelo TEXT, part_number TEXT, part_name TEXT,
                qtd_reclamada REAL, contencao TEXT, retorno_8d TEXT, status_geral TEXT, status_idf TEXT,
                duplicado INTEGER DEFAULT 0);
            CREATE INDEX IF NOT EXISTS ix_idf_rnc_registro_periodo ON idf_rnc_registro (ano, mes);
            CREATE INDEX IF NOT EXISTS ix_idf_rnc_registro_rnc ON idf_rnc_registro (rnc_aq);

            CREATE TABLE IF NOT EXISTS idf_rnc_frequencia (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, linha INTEGER, rnc_aq TEXT, id_app TEXT,
                data TEXT, ano INTEGER, mes INTEGER, mes_nome TEXT, categoria TEXT, fornecedor TEXT,
                fornecedor_norm TEXT, modelo TEXT, part_number TEXT, part_name TEXT, qtd_reclamada REAL);
            CREATE INDEX IF NOT EXISTS ix_idf_rnc_frequencia_rnc ON idf_rnc_frequencia (rnc_aq);

            CREATE TABLE IF NOT EXISTS idf_producao_vin (
                vin TEXT PRIMARY KEY, data TEXT NOT NULL, ano INTEGER NOT NULL, mes INTEGER NOT NULL, familia TEXT,
                familia_origem TEXT, produto TEXT, op TEXT, endereco TEXT, arquivo TEXT, lote_id INTEGER,
                atualizado_em TEXT);
            CREATE INDEX IF NOT EXISTS ix_idf_producao_vin_periodo ON idf_producao_vin (ano, mes, familia);

            CREATE TABLE IF NOT EXISTS idf_bom_versao (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, vigente_desde TEXT, colunas TEXT, itens INTEGER);
            CREATE TABLE IF NOT EXISTS idf_bom_item (
                id INTEGER PRIMARY KEY AUTOINCREMENT, versao_id INTEGER NOT NULL, linha INTEGER, numero TEXT,
                part_number TEXT, descricao TEXT, unidade TEXT, fornecedor TEXT, fornecedor_norm TEXT);
            CREATE INDEX IF NOT EXISTS ix_idf_bom_item_versao ON idf_bom_item (versao_id);
            CREATE TABLE IF NOT EXISTS idf_bom_qtd (
                item_id INTEGER NOT NULL, versao TEXT NOT NULL, familia TEXT NOT NULL, qtd REAL NOT NULL,
                PRIMARY KEY (item_id, versao));

            CREATE TABLE IF NOT EXISTS idf_fornecedor (
                chave TEXT PRIMARY KEY, nome TEXT, arquivo TEXT, caminho TEXT, ativo INTEGER DEFAULT 1,
                lote_id INTEGER, atualizado_em TEXT);
            CREATE TABLE IF NOT EXISTS idf_fornecedor_alias (
                alias_norm TEXT PRIMARY KEY, alias_exibicao TEXT, fornecedor_chave TEXT NOT NULL,
                criado_em TEXT, criado_por TEXT);
            CREATE TABLE IF NOT EXISTS idf_fornecedor_cert (
                id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id INTEGER, fornecedor TEXT, fornecedor_norm TEXT,
                nome_fantasia TEXT, tipo TEXT, possui TEXT, informacao TEXT, data_certificacao TEXT, valido_ate TEXT);
            ''')
            conn.commit()
        finally:
            conn.close()


def ensure_idf_fechamento(bind: str = 'nacionais', connect=None) -> None:
    connect = connect or _db.get_conn
    with _db.get_schema_lock(bind):
        conn = connect(bind)
        try:
            conn.executescript('''
            CREATE TABLE IF NOT EXISTS idf_fechamento (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ano INTEGER NOT NULL, mes INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'ABERTO', versao_atual INTEGER, criado_em TEXT, criado_por TEXT,
                atualizado_em TEXT, UNIQUE (ano, mes));
            CREATE TABLE IF NOT EXISTS idf_fechamento_ajuste (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fechamento_id INTEGER NOT NULL, chave TEXT NOT NULL,
                campo TEXT NOT NULL, valor REAL, valor_calculado REAL, justificativa TEXT NOT NULL,
                criado_em TEXT, criado_por TEXT, removido_em TEXT, removido_por TEXT, motivo_remocao TEXT);
            CREATE INDEX IF NOT EXISTS ix_idf_fechamento_ajuste_ativo ON idf_fechamento_ajuste (fechamento_id, removido_em);
            CREATE TABLE IF NOT EXISTS idf_fechamento_versao (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fechamento_id INTEGER NOT NULL, numero INTEGER NOT NULL,
                validado_em TEXT, validado_por TEXT, regra_versao TEXT, entradas TEXT, avisos TEXT, observacao TEXT,
                reaberto_em TEXT, reaberto_por TEXT, motivo_reabertura TEXT,
                comando_gerado_em TEXT, comando_gerado_por TEXT, comando_sha256 TEXT,
                publicado_em TEXT, publicado_por TEXT, manifesto TEXT, UNIQUE (fechamento_id, numero));
            CREATE TABLE IF NOT EXISTS idf_fechamento_item (
                versao_id INTEGER NOT NULL, chave TEXT NOT NULL, nome TEXT, arquivo TEXT, caminho TEXT,
                dados TEXT NOT NULL, celulas TEXT NOT NULL, memoria TEXT, PRIMARY KEY (versao_id, chave));
            CREATE TABLE IF NOT EXISTS idf_fechamento_evento (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fechamento_id INTEGER NOT NULL, versao_id INTEGER,
                tipo TEXT NOT NULL, detalhe TEXT, em TEXT, por TEXT);
            CREATE INDEX IF NOT EXISTS ix_idf_fechamento_evento ON idf_fechamento_evento (fechamento_id, id);
            ''')
            conn.commit()
        finally:
            conn.close()


def ensure_all() -> None:
    """Nada no boot: o banco de Nacionais so e escrito quando as telas sao usadas."""


def ensure_sob_demanda() -> None:
    ensure_job_nacionais()
    ensure_idf_tables()
    ensure_idf_fechamento()
