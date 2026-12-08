"""Usuarios, permissoes e presenca (banco core). Migracoes de valores ficam em bd_usuarios.ensure_schema.

Unico lugar onde estas tabelas sao criadas/migradas. As rotas mantem os nomes antigos como funcoes finas,
passando a propria conexao em `connect` (assim patches de testes no modulo de rota continuam valendo)."""
from __future__ import annotations

from app import db_sqlite as _db
from app.common import catalogo_usuarios as _catalogo
from app.common import estacoes as _estacoes
from app.schema import migracao_niveis as _migracao_niveis


def create_usuarios_tables(cur) -> None:
    # Tabela principal de usuários
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            Nome TEXT,
            Matricula INTEGER UNIQUE,
            Senha TEXT,
            Setor TEXT,
            Cargo TEXT,
            Colaborador TEXT
        )
        """
    )

    # Colunas adicionadas depois da criação da tabela (out/2026): incrementais, valores atuais ficam vazios.
    cur.execute("PRAGMA table_info(usuarios)")
    usuario_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
    for column in ('Turno', 'Estacao', 'Email', 'telefone_whatsapp'):   # telefone_whatsapp: dez/2026
        if column.lower() not in usuario_columns:
            cur.execute(f'ALTER TABLE usuarios ADD COLUMN {column} TEXT')

    # Trigger: após INSERT, garantir Colaborador no formato 0000000 - Nome
    cur.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_usuarios_set_colaborador_after_insert
        AFTER INSERT ON usuarios
        BEGIN
            UPDATE usuarios
               SET Colaborador = printf('%07d', NEW.Matricula) || ' - ' || COALESCE(NEW.Nome, '')
             WHERE rowid = NEW.rowid;
        END;
        """
    )

    # Trigger: após UPDATE de Nome/Matricula, manter Colaborador sincronizado
    cur.execute(
        """
        CREATE TRIGGER IF NOT EXISTS trg_usuarios_set_colaborador_after_update
        AFTER UPDATE OF Nome, Matricula ON usuarios
        BEGIN
            UPDATE usuarios
               SET Colaborador = printf('%07d', NEW.Matricula) || ' - ' || COALESCE(NEW.Nome, '')
             WHERE rowid = NEW.rowid;
        END;
        """
    )

    # Permissões por usuário
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS usuario_acessos (
            matricula INTEGER NOT NULL,
            sistema TEXT NOT NULL,
            menu TEXT NOT NULL,
            pagina TEXT NOT NULL,
            visualizar INTEGER DEFAULT 0,
            interagir INTEGER DEFAULT 0,
            PRIMARY KEY (matricula, sistema, menu, pagina)
        )
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_usuario_acessos_matricula
            ON usuario_acessos(matricula)
        """
    )

    # Permissões por estação (ADMINISTRADOR dispensa regra: tem acesso total)
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS estacao_acessos (
            estacao TEXT NOT NULL,
            sistema TEXT NOT NULL,
            menu TEXT NOT NULL,
            pagina TEXT NOT NULL,
            visualizar INTEGER DEFAULT 0,
            interagir INTEGER DEFAULT 0,
            PRIMARY KEY (estacao, sistema, menu, pagina)
        )
        """
    )

    # Permissões por cargo (somam-se às do setor/nível e às individuais)
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS cargo_acessos (
            cargo TEXT NOT NULL,
            sistema TEXT NOT NULL,
            menu TEXT NOT NULL,
            pagina TEXT NOT NULL,
            visualizar INTEGER DEFAULT 0,
            interagir INTEGER DEFAULT 0,
            PRIMARY KEY (cargo, sistema, menu, pagina)
        )
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_cargo_acessos_cargo
            ON cargo_acessos(cargo)
        """
    )

    # Notificações do sino que o usuário escolheu NÃO receber (ausência de linha = recebe)
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS usuario_notificacoes_desativadas (
            matricula INTEGER NOT NULL,
            chave TEXT NOT NULL,
            PRIMARY KEY (matricula, chave)
        )
        """
    )

    # Permissões por combinação Setor + Cargo
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS setor_cargo_acessos (
            setor TEXT NOT NULL,
            cargo TEXT NOT NULL,
            sistema TEXT NOT NULL,
            menu TEXT NOT NULL,
            pagina TEXT NOT NULL,
            visualizar INTEGER DEFAULT 0,
            interagir INTEGER DEFAULT 0,
            PRIMARY KEY (setor, cargo, sistema, menu, pagina)
        )
        """
    )

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_setor_cargo_acessos_scope
            ON setor_cargo_acessos(setor, cargo)
        """
    )

    # Permissões mínimas para todos os usuários, independentemente do escopo.
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS global_acessos (
            sistema TEXT NOT NULL,
            menu TEXT NOT NULL,
            pagina TEXT NOT NULL,
            visualizar INTEGER DEFAULT 0,
            interagir INTEGER DEFAULT 0,
            PRIMARY KEY (sistema, menu, pagina)
        )
        """
    )

    # Sessões/atividade online
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS user_sessions (
            matricula INTEGER PRIMARY KEY,
            nome TEXT,
            setor TEXT,
            cargo TEXT,
            estacao TEXT,
            since TEXT,
            last_seen TEXT,
            ip TEXT,
            sistema TEXT,
            pagina TEXT,
            caminho TEXT
        )
        """
    )

    cur.execute("PRAGMA table_info(user_sessions)")
    session_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
    for column in ('sistema', 'pagina', 'caminho', 'estacao'):
        if column not in session_columns:
            cur.execute(f'ALTER TABLE user_sessions ADD COLUMN {column} TEXT')

    cur.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_user_sessions_last_seen
            ON user_sessions(last_seen)
        """
    )

    # Histórico diário de acessos (out/2026). user_sessions guarda só o último acesso.
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS user_access_daily (
            matricula INTEGER NOT NULL,
            dia TEXT NOT NULL,
            logins INTEGER NOT NULL DEFAULT 0,
            hits INTEGER NOT NULL DEFAULT 0,
            first_seen TEXT,
            last_seen TEXT,
            PRIMARY KEY (matricula, dia)
        )
        """
    )
    cur.execute('CREATE INDEX IF NOT EXISTS idx_user_access_daily_dia ON user_access_daily(dia)')

    # O antigo nível vira estação (uma vez por banco); precisa vir depois de todas as tabelas acima.
    ensure_meta_table(cur)
    _migracao_niveis.executar(cur)


def create_catalogo_tables(cur) -> None:
    """Catálogo de setores, cargos e estações (quem aparece nos formulários e nos acessos). Carga inicial = listas antigas do código."""
    cur.execute('CREATE TABLE IF NOT EXISTS catalogo_setor (valor TEXT PRIMARY KEY, rotulo TEXT NOT NULL, ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1)')
    cur.execute('CREATE TABLE IF NOT EXISTS catalogo_cargo (valor TEXT PRIMARY KEY, rotulo TEXT NOT NULL, ordem INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1)')
    cur.execute('CREATE TABLE IF NOT EXISTS catalogo_estacao (estacao TEXT NOT NULL, setor TEXT NOT NULL, ordem INTEGER NOT NULL DEFAULT 0, '
                'ativo INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (estacao, setor))')
    for tabela, itens in (('catalogo_setor', _catalogo.PADRAO_SETORES), ('catalogo_cargo', _catalogo.PADRAO_CARGOS)):
        if cur.execute(f'SELECT 1 FROM {tabela} LIMIT 1').fetchone() is None:           # nome fixo do código
            cur.executemany(f'INSERT INTO {tabela} (valor, rotulo, ordem) VALUES (?, ?, ?)',
                            [(v, r, i) for i, (v, r) in enumerate(itens, 1)])
    if cur.execute('SELECT 1 FROM catalogo_estacao LIMIT 1').fetchone() is None:
        cur.executemany('INSERT INTO catalogo_estacao (estacao, setor, ordem) VALUES (?, ?, ?)',
                        [(e, s, i) for s, lista in _estacoes.PADRAO_POR_SETOR.items() for i, e in enumerate(lista, 1)])


def ensure_meta_table(cur, SCHEMA_META_TABLE: str = '_usuarios_meta') -> None:
    cur.execute(
        f'''
        CREATE TABLE IF NOT EXISTS {SCHEMA_META_TABLE} (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL DEFAULT ''
        )
        '''
    )


def ensure_all() -> None:
    """Tabelas e triggers; as migracoes de valores e o admin continuam em bd_usuarios."""
    conn = _db.get_conn('core')
    try:
        cur = conn.cursor()
        create_usuarios_tables(cur)
        create_catalogo_tables(cur)
        ensure_meta_table(cur)
        conn.commit()
    finally:
        conn.close()
