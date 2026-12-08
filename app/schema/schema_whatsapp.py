"""WhatsApp (Configurações): conexão, fluxos de resposta, respostas automáticas e notificações (banco core).

Único lugar onde estas tabelas são criadas. Idempotente: só cria o que falta. O telefone de cada usuário fica
em `usuarios.telefone_whatsapp` (schema_usuarios)."""
from __future__ import annotations

from app.db_sqlite import get_conn, get_schema_lock

BIND = 'core'
CONFIG_TABLE = 'wa_config'              # chave/valor das respostas automáticas
FLUXOS_TABLE = 'wa_fluxos'              # fluxos: gatilhos + etapas (JSON)
SESSOES_TABLE = 'wa_sessoes'            # em que etapa de qual fluxo cada telefone está
NOTIFICACOES_TABLE = 'wa_notificacoes'  # eventos de notificação e seus destinatários
MENSAGENS_TABLE = 'wa_mensagens'        # histórico curto de mensagens recebidas/enviadas
EXECUCOES_TABLE = 'wa_execucoes'        # cada vez que um fluxo roda: destinatário, caminho e respostas

# Colunas acrescentadas depois (dez/2026): fluxos disparados por evento do app.
_NOVAS_COLUNAS = {
    FLUXOS_TABLE: {
        'tipo_gatilho': "TEXT NOT NULL DEFAULT 'mensagem'",   # 'mensagem' (palavras) | 'evento' (evento do app)
        'evento': "TEXT NOT NULL DEFAULT ''",                 # chave em app/services/whatsapp/eventos.py
        'destino_envolvidos': 'INTEGER NOT NULL DEFAULT 1',   # envia aos envolvidos do evento
        'destino_matriculas': "TEXT NOT NULL DEFAULT ''",     # e/ou a usuários fixos (matrículas)
        'expira_minutos': 'INTEGER NOT NULL DEFAULT 0',       # prazo para responder (0 = padrão da configuração)
    },
    SESSOES_TABLE: {'execucao_id': 'INTEGER'},
}


def ensure_whatsapp(get_conn=get_conn) -> None:
    with get_schema_lock(BIND):
        conn = get_conn(BIND)
        try:
            conn.executescript(
                f'''
                CREATE TABLE IF NOT EXISTS {CONFIG_TABLE} (
                    chave TEXT PRIMARY KEY,
                    valor TEXT NOT NULL DEFAULT '',
                    atualizado_em TEXT NOT NULL DEFAULT '',
                    atualizado_por TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS {FLUXOS_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nome TEXT NOT NULL DEFAULT '',
                    gatilhos TEXT NOT NULL DEFAULT '',
                    etapas_json TEXT NOT NULL DEFAULT '[]',
                    ativo INTEGER NOT NULL DEFAULT 1,
                    atualizado_em TEXT NOT NULL DEFAULT '',
                    atualizado_por TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS {SESSOES_TABLE} (
                    telefone TEXT PRIMARY KEY,
                    fluxo_id INTEGER,
                    etapa TEXT NOT NULL DEFAULT '',
                    atualizado_em TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS {NOTIFICACOES_TABLE} (
                    chave TEXT PRIMARY KEY,
                    nome TEXT NOT NULL DEFAULT '',
                    descricao TEXT NOT NULL DEFAULT '',
                    ativo INTEGER NOT NULL DEFAULT 0,
                    destino TEXT NOT NULL DEFAULT 'todos',
                    matriculas TEXT NOT NULL DEFAULT '',
                    atualizado_em TEXT NOT NULL DEFAULT '',
                    atualizado_por TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS {MENSAGENS_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    direcao TEXT NOT NULL DEFAULT '',
                    telefone TEXT NOT NULL DEFAULT '',
                    nome TEXT NOT NULL DEFAULT '',
                    texto TEXT NOT NULL DEFAULT '',
                    origem TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT '',
                    criado_em TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_wa_mensagens_criado ON {MENSAGENS_TABLE}(criado_em);
                CREATE TABLE IF NOT EXISTS {EXECUCOES_TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fluxo_id INTEGER,
                    fluxo_nome TEXT NOT NULL DEFAULT '',
                    evento TEXT NOT NULL DEFAULT '',
                    referencia TEXT NOT NULL DEFAULT '',
                    telefone TEXT NOT NULL DEFAULT '',
                    matricula INTEGER,
                    nome TEXT NOT NULL DEFAULT '',
                    contexto_json TEXT NOT NULL DEFAULT '{{}}',
                    caminho_json TEXT NOT NULL DEFAULT '[]',
                    respostas_json TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'em_andamento',
                    iniciado_em TEXT NOT NULL DEFAULT '',
                    atualizado_em TEXT NOT NULL DEFAULT '',
                    expira_em TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_wa_execucoes_fluxo ON {EXECUCOES_TABLE}(fluxo_id, id);
                '''
            )
            for tabela, colunas in _NOVAS_COLUNAS.items():          # nomes fixos do código
                existentes = {r[1] for r in conn.execute(f'PRAGMA table_info({tabela})').fetchall()}
                for coluna, tipo in colunas.items():
                    if coluna not in existentes:
                        conn.execute(f'ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}')
            conn.commit()
        finally:
            conn.close()


def ensure_all() -> None:
    ensure_whatsapp()
