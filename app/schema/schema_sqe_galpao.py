"""SQE > Galpao (movimentacoes, estoque, saidas) e Sub-Partes.

Unico lugar onde estas tabelas sao criadas/migradas. As rotas mantem os nomes antigos como funcoes finas,
passando a propria conexao em `connect` (assim patches de testes no modulo de rota continuam valendo)."""
from __future__ import annotations

from app import db_sqlite as _db
from app.common.sql import quote_identifier as _quote_identifier


IDMOV_TABLE = 'bd_galpao_idmov'
ESTOQUE_TABLE = 'bd_galpao_estoque'
SAIDAS_TABLE_NAME = 'bd_galpao_saidas'
TABELA_SUBPARTES = 'bd_subpartes'
TABELA_SUBPARTES_ESTOQUE = 'bd_subpartes_estoque'
TABELA_SUBPARTES_MOVIMENTACAO = 'bd_subpartes_movimentacao'
TABELA_SUBPARTES_PEDIDOS = 'bd_subpartes_pedidos'
TABELA_SUBPARTES_EXCLUSOES = 'bd_subpartes_exclusoes'  # auditoria das exclusões do cadastro
LEGACY_COMPONENT_TABLES = (
    'bd_galpao_componentes',
    'bd_galpao_estoque_componentes',
    'bd_galpao_solicitacoes_componentes',
    'bd_galpao_componentes_movimento',
)
MOVIMENTACAO_COLUMNS = {
    'Tipo': 'TEXT',
    'Part_Number': 'TEXT',
    'Part_Name': 'TEXT',
    'Sub_Number': 'TEXT',
    'Sub_Name': 'TEXT',
    'Data': 'TEXT',
    'endereco': 'TEXT',
    'Motivo': 'TEXT',
    'Origem': 'TEXT',
    'Qtd': 'INTEGER',
    'Colaborador': 'TEXT',
    'Pedido_ID': 'INTEGER',  # saída que atendeu um pedido (SC - Gestão de Movimentação)
}


def _connect_sqe():
    conn = _db.get_conn('sqe')
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def ensure_galpao_idmov(connect=None) -> None:
    connect = connect or _connect_sqe
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            CREATE TABLE IF NOT EXISTS {IDMOV_TABLE} (
                id INTEGER PRIMARY KEY,
                bqrmov TEXT NOT NULL UNIQUE,
                tipo TEXT,
                part_number TEXT,
                part_name TEXT,
                modelo TEXT,
                predio TEXT,
                qtd INTEGER,
                motivo TEXT,
                colaborador TEXT,
                data TEXT,
                marca TEXT
            )
            '''
        )
        cur.execute(f'PRAGMA table_info({IDMOV_TABLE})')
        existing = {row[1] for row in cur.fetchall()}
        columns = {
            'bqrmov': 'TEXT',
            'tipo': 'TEXT',
            'part_number': 'TEXT',
            'part_name': 'TEXT',
            'modelo': 'TEXT',
            'predio': 'TEXT',
            'qtd': 'INTEGER',
            'motivo': 'TEXT',
            'colaborador': 'TEXT',
            'data': 'TEXT',
            'marca': 'TEXT',
        }
        for column_name, column_type in columns.items():
            if column_name not in existing:
                cur.execute(f'ALTER TABLE {IDMOV_TABLE} ADD COLUMN {column_name} {column_type}')

        # Backfill de registros antigos para manter consistência dos novos campos.
        cur.execute(
            f'''
            UPDATE {IDMOV_TABLE}
               SET tipo = 'MOVIMENTACAO'
             WHERE COALESCE(TRIM(tipo), '') = ''
            '''
        )
        cur.execute(
            f'''
            UPDATE {IDMOV_TABLE}
               SET predio = 'Prédio 11'
             WHERE COALESCE(TRIM(predio), '') = ''
            '''
        )
        cur.execute(
            f'''
            UPDATE {IDMOV_TABLE}
               SET modelo = 'NAO INFORMADO'
             WHERE COALESCE(TRIM(modelo), '') = ''
            '''
        )
        cur.execute(
            f'''
            UPDATE {IDMOV_TABLE}
               SET marca = CASE
                   WHEN UPPER(COALESCE(TRIM(marca), '')) IN ('CH', 'CHERY') THEN 'Chery'
                   WHEN UPPER(COALESCE(TRIM(marca), '')) IN ('CG', 'CHANGAN') THEN 'Changan'
                   WHEN UPPER(COALESCE(TRIM(marca), '')) IN ('NACIONAL', 'NA', 'NAC', 'NC') THEN 'Nacional'
                   WHEN UPPER(COALESCE(TRIM(bqrmov), '')) LIKE 'CH-%' THEN 'Chery'
                   WHEN UPPER(COALESCE(TRIM(bqrmov), '')) LIKE 'CG-%' THEN 'Changan'
                   ELSE 'Nacional'
               END
            '''
        )
        cur.execute(f'CREATE UNIQUE INDEX IF NOT EXISTS idx_{IDMOV_TABLE}_bqrmov ON {IDMOV_TABLE}(bqrmov)')
        conn.commit()
    finally:
        conn.close()


def ensure_galpao_estoque(connect=None) -> None:
    connect = connect or _connect_sqe
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            CREATE TABLE IF NOT EXISTS {ESTOQUE_TABLE} (
                id INTEGER PRIMARY KEY,
                bqr TEXT,
                part_number TEXT,
                part_name TEXT,
                qtde INTEGER,
                tipo TEXT,
                coletado TEXT,
                data_coleta TEXT,
                endereco TEXT,
                obs_transferencia TEXT
            )
            '''
        )
        cur.execute(f'PRAGMA table_info({ESTOQUE_TABLE})')
        existing = {row[1] for row in cur.fetchall()}
        missing_columns = {
            'bqr': 'TEXT',
            'part_number': 'TEXT',
            'part_name': 'TEXT',
            'qtde': 'INTEGER',
            'tipo': 'TEXT',
            'coletado': 'TEXT',
            'data_coleta': 'TEXT',
            'endereco': 'TEXT',
            'obs_transferencia': 'TEXT',
        }
        for column_name, column_type in missing_columns.items():
            if column_name not in existing:
                cur.execute(f'ALTER TABLE {ESTOQUE_TABLE} ADD COLUMN {column_name} {column_type}')
        conn.commit()
    finally:
        conn.close()


def ensure_galpao_saidas(connect=None) -> None:
    connect = connect or _connect_sqe
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            CREATE TABLE IF NOT EXISTS {SAIDAS_TABLE_NAME} (
                id INTEGER PRIMARY KEY,
                bqr TEXT,
                part_number TEXT,
                part_name TEXT,
                qtde INTEGER,
                tipo_saida TEXT,
                obs TEXT,
                data_saida TEXT,
                endereco TEXT
            )
            '''
        )
        cur.execute(f'PRAGMA table_info({SAIDAS_TABLE_NAME})')
        existing = {row[1] for row in cur.fetchall()}
        columns = {
            'bqr': 'TEXT',
            'part_number': 'TEXT',
            'part_name': 'TEXT',
            'qtde': 'INTEGER',
            'tipo_saida': 'TEXT',
            'obs': 'TEXT',
            'data_saida': 'TEXT',
            'endereco': 'TEXT',
            'estoque_tipo': 'TEXT',
            'estoque_coletado': 'TEXT',
            'estoque_data_coleta': 'TEXT',
            'estoque_obs_transferencia': 'TEXT',
            'id_estoque': 'INTEGER',
        }
        for column_name, column_type in columns.items():
            if column_name not in existing:
                cur.execute(f'ALTER TABLE {SAIDAS_TABLE_NAME} ADD COLUMN {column_name} {column_type}')
        # Até esta coluna existir, a chave da saída era o próprio ID da linha do estoque.
        cur.execute(f'UPDATE {SAIDAS_TABLE_NAME} SET id_estoque = id WHERE id_estoque IS NULL')
        cur.execute(f'CREATE INDEX IF NOT EXISTS idx_{SAIDAS_TABLE_NAME}_id_estoque ON {SAIDAS_TABLE_NAME}(id_estoque)')
        conn.commit()
    finally:
        conn.close()


def _ensure_table(cur, table_name: str, columns: dict[str, str]) -> None:
    columns_sql = ',\n            '.join(f'{column_name} {column_type}' for column_name, column_type in columns.items())
    cur.execute(
        f'''
        CREATE TABLE IF NOT EXISTS {table_name} (
            {columns_sql}
        )
        '''
    )

    cur.execute(f'PRAGMA table_info({table_name})')
    existing = {row[1] for row in (cur.fetchall() or [])}
    for column_name, column_type in columns.items():
        if column_name not in existing:
            cur.execute(f'ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}')


def ensure_subpartes(connect=None) -> None:
    connect = connect or _connect_sqe
    conn = connect()
    try:
        cur = conn.cursor()

        # Remove legado de componentes do Galpao.
        for table_name in LEGACY_COMPONENT_TABLES:
            cur.execute(f'DROP TABLE IF EXISTS {table_name}')

        _ensure_table(
            cur,
            TABELA_SUBPARTES,
            {
                'part_number': 'TEXT',
                'part_name': 'TEXT',
                'sub_number': 'TEXT',
                'sub_name': 'TEXT',
                'modelo': 'TEXT',
                'marca': 'TEXT',
            },
        )

        _ensure_table(
            cur,
            TABELA_SUBPARTES_ESTOQUE,
            {
                'part_number': 'TEXT',
                'part_name': 'TEXT',
                'sub_number': 'TEXT',
                'sub_name': 'TEXT',
                'modelo': 'TEXT',
                'marca': 'TEXT',
                'qtd': 'INTEGER',
                'endereco': 'TEXT',
                'data_entrada': 'TEXT',
            },
        )

        columns_sql = ',\n            '.join(
            f'{_quote_identifier(column_name)} {column_type}'
            for column_name, column_type in MOVIMENTACAO_COLUMNS.items()
        )
        cur.execute(
            f'''
            CREATE TABLE IF NOT EXISTS {_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)} (
                {columns_sql}
            )
            '''
        )
        cur.execute(f'PRAGMA table_info({_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)})')
        existing_mov_cols = {row[1] for row in (cur.fetchall() or [])}
        for column_name, column_type in MOVIMENTACAO_COLUMNS.items():
            if column_name not in existing_mov_cols:
                cur.execute(
                    f'ALTER TABLE {_quote_identifier(TABELA_SUBPARTES_MOVIMENTACAO)} '
                    f'ADD COLUMN {_quote_identifier(column_name)} {column_type}'
                )

        _ensure_table(
            cur,
            TABELA_SUBPARTES_PEDIDOS,
            {
                'Colaborador': 'TEXT',
                'part_number': 'TEXT',
                'part_name': 'TEXT',
                'sub_number': 'TEXT',
                'sub_name': 'TEXT',
                'quantidade': 'INTEGER',
                'qtd_entregue': 'INTEGER',
                'status': 'TEXT',
                'historico': 'TEXT',
                'solicitante_user': 'TEXT',
                'created_at': 'TEXT',
                'updated_at': 'TEXT',
                'updated_by': 'TEXT',
            },
        )

        _ensure_table(
            cur,
            TABELA_SUBPARTES_EXCLUSOES,
            {
                'part_number': 'TEXT',
                'part_name': 'TEXT',
                'sub_number': 'TEXT',
                'sub_name': 'TEXT',
                'modelo': 'TEXT',
                'marca': 'TEXT',
                'motivo': 'TEXT',
                'foto_arquivada': 'TEXT',
                'excluido_por': 'TEXT',
                'excluido_em': 'TEXT',
            },
        )

        conn.commit()
    finally:
        conn.close()


def ensure_all() -> None:
    """No boot, nada: estas tabelas continuam sendo criadas/migradas pelas telas."""


def ensure_sob_demanda() -> None:
    """Criacao + backfills e descarte de tabelas legadas."""
    ensure_galpao_idmov()
    ensure_galpao_estoque()
    ensure_galpao_saidas()
    ensure_subpartes()
