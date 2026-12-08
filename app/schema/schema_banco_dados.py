"""Banco de Dados: controle do sistema, fornecedores DMS, Job carros e impacto de manufatura.

Aqui fica so o DDL; cargas e migracoes de dados continuam nos modulos que conhecem os formatos.

Unico lugar onde estas tabelas sao criadas/migradas. As rotas mantem os nomes antigos como funcoes finas,
passando a propria conexao em `connect` (assim patches de testes no modulo de rota continuam valendo)."""
from __future__ import annotations

from app import db_sqlite as _db


def create_table(cur, quoted_name: str, definitions: str, *, if_not_exists: bool = False) -> None:
    clause = 'IF NOT EXISTS ' if if_not_exists else ''
    cur.execute(f'CREATE TABLE {clause}{quoted_name} ({definitions})')


def create_controle_sistema(conn, TABLE_NAME: str) -> None:
    conn.execute(
        f'''
        CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
            endpoint TEXT PRIMARY KEY,
            modo TEXT NOT NULL DEFAULT 'original',
            mensagem TEXT NOT NULL DEFAULT '',
            atualizado_por TEXT NOT NULL DEFAULT '',
            atualizado_em TEXT NOT NULL DEFAULT ''
        )
        '''
    )


def create_dms_supplier_table(cur, quoted_name: str, quoted_row_id: str, columns_sql: str) -> None:
    cur.execute(
        f'CREATE TABLE IF NOT EXISTS {quoted_name} ('
        f'{quoted_row_id} INTEGER PRIMARY KEY AUTOINCREMENT, '
        f'{columns_sql}'
        f')'
    )


def create_job_table(cur, table_name: str, JOB_SCHEMA: str) -> None:
    cur.execute(f'CREATE TABLE IF NOT EXISTS "{table_name}" ({JOB_SCHEMA})')


def create_job_process_control(cur, JOB_PROCESS_CONTROL_TABLE: str) -> None:
    cur.execute(
        f'''
        CREATE TABLE IF NOT EXISTS "{JOB_PROCESS_CONTROL_TABLE}" (
            table_name TEXT PRIMARY KEY,
            marca TEXT NOT NULL DEFAULT '',
            carro TEXT NOT NULL DEFAULT '',
            versao TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'producao',
            updated_at TEXT NOT NULL DEFAULT '',
            updated_by TEXT NOT NULL DEFAULT ''
        )
        '''
    )


def create_job_process_scope(cur, JOB_PROCESS_SCOPE_TABLE: str) -> None:
    cur.execute(
        f'''
        CREATE TABLE IF NOT EXISTS "{JOB_PROCESS_SCOPE_TABLE}" (
            scope_type TEXT NOT NULL,
            scope_key TEXT NOT NULL,
            marca TEXT NOT NULL DEFAULT '',
            carro TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'producao',
            updated_at TEXT NOT NULL DEFAULT '',
            updated_by TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (scope_type, scope_key)
        )
        '''
    )


def create_job_meta(cur, JOB_IDENTITY_MIGRATION_TABLE: str) -> None:
    cur.execute(
        f'''
        CREATE TABLE IF NOT EXISTS "{JOB_IDENTITY_MIGRATION_TABLE}" (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL DEFAULT ''
        )
        '''
    )


def create_job_carros(cur) -> None:
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS job_carros (
            seq TEXT,
            data_it TEXT,
            predio TEXT,
            aps TEXT,
            titulo_op TEXT,
            part_number TEXT,
            part_name_eng TEXT,
            part_name TEXT,
            versao TEXT,
            estacao TEXT,
            lado TEXT,
            grupo_envio TEXT,
            range TEXT,
            qtd_carro INTEGER,
            imagem_url TEXT,
            grau_peca TEXT
        )
        """
    )


def create_impacto_master_map(cur, quoted_name: str) -> None:
    cur.execute(
        f'''
        CREATE TABLE IF NOT EXISTS {quoted_name} (
            "Origem" TEXT NOT NULL,
            "source_id" TEXT NOT NULL,
            "master_rowid" INTEGER NOT NULL,
            PRIMARY KEY ("Origem", "source_id"),
            UNIQUE ("master_rowid")
        )
        '''
    )


def ensure_all() -> None:
    """Nada no boot: criadas pelas telas, junto com as respectivas cargas/migracoes."""
