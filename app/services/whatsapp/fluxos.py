"""Motor das respostas: dada uma mensagem recebida, decide o que responder (sem Flask).

- Conversa em andamento (fluxo por palavra-chave ou por evento do app) continua até concluir/expirar, mesmo que o
  remetente não esteja em "Quem pode conversar": foi o QAPP que iniciou.
- Conversa nova (gatilho, menu, fluxo padrão, mensagem de não entendi) exige respostas automáticas ligadas e
  remetente permitido: fora de produção só administradores com número; em produção, conforme a configuração.
- Número desconhecido nunca recebe resposta."""
from __future__ import annotations

from app.services.whatsapp import dados as _dados
from app.services.whatsapp import execucoes as _ex
from app.services.whatsapp.execucoes import MSG_ENCERRADO, normalizar

PALAVRAS_MENU = {'menu', 'inicio', 'voltar'}
PALAVRAS_SAIR = {'sair', 'encerrar', 'fim'}


def remetente_permitido(conn, telefone: str, *, producao: bool, config: dict | None = None):
    """Contato do remetente se ele pode iniciar conversa com as respostas automáticas; senão None."""
    contato = contato_do_telefone(conn, telefone)
    if contato is None:
        return None
    if not producao:
        return contato if contato['admin'] else None
    config = config or _dados.ler_config(conn)
    if config['publico'] == 'usuarios':
        return contato if contato['matricula'] in _dados._matriculas(config['publico_matriculas']) else None
    return contato


def contato_do_telefone(conn, telefone: str):
    chave = _dados.chave_telefone(telefone)
    if not chave:
        return None
    return next((c for c in _dados.contatos(conn) if c['telefone'] and _dados.chave_telefone(c['telefone']) == chave), None)


def _iniciar(conn, fluxo: dict, telefone: str, contato: dict, config: dict) -> list[str]:
    return _ex.iniciar(conn, fluxo, telefone=telefone, matricula=contato['matricula'], nome=contato['nome'],
                       minutos_padrao=int(config['sessao_minutos'] or 30))[1]


def responder(conn, telefone: str, texto: str, *, producao: bool) -> list[str]:
    """Respostas para a mensagem (lista vazia = não responder). Grava execução/etapa da conversa."""
    chave = _dados.chave_telefone(telefone)
    if not chave:
        return []
    entrada = normalizar(texto)
    atual = _ex.sessao_ativa(conn, chave)

    if entrada in PALAVRAS_SAIR and atual is not None:
        _ex.encerrar(conn, chave)
        return [MSG_ENCERRADO]

    config = _dados.ler_config(conn)
    contato = remetente_permitido(conn, telefone, producao=producao, config=config) if config['auto_ativo'] == '1' else None
    fluxos = [f for f in _dados.listar_fluxos(conn)
              if f['ativo'] and f['etapas'] and f['tipo_gatilho'] == 'mensagem']

    if contato is not None:                              # gatilho exato sempre (re)inicia o fluxo
        for fluxo in fluxos:
            if entrada in {normalizar(g) for g in fluxo['gatilhos'].split(',') if g.strip()}:
                return _iniciar(conn, fluxo, telefone, contato, config)

    if atual is not None and entrada not in PALAVRAS_MENU:
        ex, etapa_id = atual
        return _ex.responder(conn, chave, ex, etapa_id, texto)

    if contato is None:
        return []
    padrao = next((f for f in fluxos if str(f['id']) == config['fluxo_padrao']), None)
    if padrao is not None:
        return _iniciar(conn, padrao, telefone, contato, config)
    return [config['msg_fallback']] if config['msg_fallback'].strip() else []
