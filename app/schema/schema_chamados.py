"""Chamados (abertura, historico, anexos e leitura).

Unico lugar onde estas tabelas sao criadas/migradas. As rotas apenas importam
os nomes de tabela e chamam as funcoes ensure_* (idempotentes); `init_all()` (app/schema)
chama `ensure_all()` de cada dominio de forma explicita."""
from __future__ import annotations

from app.db_sqlite import get_conn, get_schema_lock

BIND = 'core'
TABLE = 'bd_chamados'
HISTORY_TABLE = 'bd_chamados_historico'
ATTACH_TABLE = 'bd_chamados_anexos'
READ_TABLE = 'bd_chamados_leitura'     # até qual evento do histórico cada usuário já viu cada chamado
_NEW_COLUMNS = ('status_anterior', 'pedido_info', 'respondido_em', 'aberto_por', 'aberto_por_nome')


def ensure_chamados(get_conn=get_conn) -> None:
    """Idempotente: só cria o que falta (tabelas/colunas), nunca altera linhas existentes."""
    with get_schema_lock(BIND):
        conn = get_conn(BIND)
        try:
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tipo TEXT NOT NULL DEFAULT 'MELHORIA',
                    prioridade TEXT NOT NULL DEFAULT 'MEDIA',
                    status TEXT NOT NULL DEFAULT 'ABERTO',
                    titulo TEXT NOT NULL DEFAULT '',
                    descricao TEXT NOT NULL DEFAULT '',
                    area TEXT NOT NULL DEFAULT '',
                    solicitante TEXT NOT NULL DEFAULT '',
                    solicitante_nome TEXT NOT NULL DEFAULT '',
                    solicitante_setor TEXT NOT NULL DEFAULT '',
                    aberto_em TEXT NOT NULL DEFAULT '',
                    previsao_fim TEXT NOT NULL DEFAULT '',
                    resposta TEXT NOT NULL DEFAULT '',
                    atualizado_em TEXT NOT NULL DEFAULT '',
                    atualizado_por TEXT NOT NULL DEFAULT '',
                    finalizado_em TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            existing = {row[1] for row in conn.execute(f'PRAGMA table_info({TABLE})').fetchall()}
            for column in _NEW_COLUMNS:                      # nomes fixos do código
                if column not in existing:
                    conn.execute(f"ALTER TABLE {TABLE} ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {HISTORY_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chamado_id INTEGER NOT NULL,
                    evento TEXT NOT NULL DEFAULT '',
                    detalhe TEXT NOT NULL DEFAULT '',
                    por TEXT NOT NULL DEFAULT '',
                    em TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {ATTACH_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chamado_id INTEGER NOT NULL,
                    historico_id INTEGER NOT NULL DEFAULT 0,
                    nome_original TEXT NOT NULL DEFAULT '',
                    arquivo TEXT NOT NULL DEFAULT '',
                    mime TEXT NOT NULL DEFAULT '',
                    tamanho INTEGER NOT NULL DEFAULT 0,
                    enviado_por TEXT NOT NULL DEFAULT '',
                    enviado_em TEXT NOT NULL DEFAULT ''
                )
                '''
            )
            first_read_table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (READ_TABLE,)
            ).fetchone() is None
            conn.execute(
                f'''
                CREATE TABLE IF NOT EXISTS {READ_TABLE} (
                    chamado_id INTEGER NOT NULL,
                    usuario TEXT NOT NULL,
                    visto_ate INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (chamado_id, usuario)
                )
                '''
            )
            if first_read_table:
                # Chamados que já existem não geram notificação retroativa: usuário '*' vale para todos.
                conn.execute(
                    f"INSERT OR IGNORE INTO {READ_TABLE} (chamado_id, usuario, visto_ate) "
                    f"SELECT chamado_id, '*', MAX(id) FROM {HISTORY_TABLE} GROUP BY chamado_id"
                )
            conn.execute(f'CREATE INDEX IF NOT EXISTS idx_{TABLE}_solicitante ON {TABLE}(solicitante)')
            conn.execute(f'CREATE INDEX IF NOT EXISTS idx_{TABLE}_aberto_por ON {TABLE}(aberto_por)')
            conn.execute(f'CREATE INDEX IF NOT EXISTS idx_{TABLE}_status ON {TABLE}(status)')
            conn.execute(f'CREATE INDEX IF NOT EXISTS idx_{HISTORY_TABLE}_chamado ON {HISTORY_TABLE}(chamado_id)')
            conn.execute(f'CREATE INDEX IF NOT EXISTS idx_{ATTACH_TABLE}_chamado ON {ATTACH_TABLE}(chamado_id)')
            conn.commit()
        finally:
            conn.close()


def ensure_all() -> None:
    """Cria/migra todas as tabelas do dominio chamados."""
    ensure_chamados()
