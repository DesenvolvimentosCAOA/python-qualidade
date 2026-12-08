"""Execuções de fluxos: cada vez que um fluxo roda para um telefone (por palavra-chave ou evento do app).

Guarda o caminho percorrido (ids das etapas), as respostas ({etapa, campo, valor, em}) e o status:
em_andamento | concluida | expirada | interrompida (outro fluxo começou) | encerrada (pessoa pediu ou fluxo excluído).
A conversa em andamento fica em wa_sessoes (telefone → execução/etapa). Sem Flask."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import timedelta

from app.schema.schema_whatsapp import EXECUCOES_TABLE, SESSOES_TABLE
from app.services.whatsapp import dados as _dados
from app.timezone_utils import brasilia_now

FORMATO = '%Y-%m-%d %H:%M:%S'
MAX_ENCADEADAS = 10            # etapas informativas seguidas numa só vez (protege contra ciclos)
_VARIAVEL = re.compile(r'\{([a-z][a-z0-9_]*)\}')
MSG_ENCERRADO = 'Atendimento encerrado. Envie *menu* quando precisar.'
MSG_REGISTRADO = 'Obrigado! Resposta registrada.'


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize('NFD', str(texto or '').strip().lower())
    return ''.join(c for c in texto if unicodedata.category(c) != 'Mn')


def _agora() -> str:
    return brasilia_now().strftime(FORMATO)


def renderizar(texto: str, variaveis: dict) -> str:
    """Troca {variavel} pelos dados do evento/respostas; variável desconhecida fica como está."""
    return _VARIAVEL.sub(lambda m: str(variaveis[m.group(1)]) if m.group(1) in variaveis else m.group(0), texto or '')


def mensagem_da_etapa(etapa: dict, variaveis: dict) -> str:
    linhas = [renderizar(etapa['mensagem'], variaveis)]
    if etapa['tipo'] == 'menu' and etapa.get('opcoes'):
        linhas.append('')
        linhas.extend(f"*{op['tecla']}* - {renderizar(op['rotulo'], variaveis)}" if op.get('rotulo') else f"*{op['tecla']}*"
                      for op in etapa['opcoes'])
    return '\n'.join(linhas)


def _linha(conn, execucao_id: int):
    return conn.execute(f'SELECT * FROM {EXECUCOES_TABLE} WHERE id = ?', (execucao_id,)).fetchone()


def _como_dict(r) -> dict:
    return {'id': r['id'], 'fluxo_id': r['fluxo_id'], 'fluxo_nome': r['fluxo_nome'], 'evento': r['evento'],
            'referencia': r['referencia'], 'telefone': r['telefone'], 'matricula': r['matricula'], 'nome': r['nome'],
            'contexto': json.loads(r['contexto_json'] or '{}'), 'caminho': json.loads(r['caminho_json'] or '[]'),
            'respostas': json.loads(r['respostas_json'] or '[]'), 'status': r['status'],
            'iniciado_em': r['iniciado_em'], 'atualizado_em': r['atualizado_em'], 'expira_em': r['expira_em']}


def variaveis(execucao: dict) -> dict:
    valores = dict(execucao['contexto'])
    for resposta in execucao['respostas']:
        valores[resposta['campo']] = resposta['valor']
    return valores


def _salvar(conn, ex: dict, status: str | None = None) -> None:
    ex['status'] = status or ex['status']
    conn.execute(f'UPDATE {EXECUCOES_TABLE} SET caminho_json = ?, respostas_json = ?, status = ?, atualizado_em = ? '
                 'WHERE id = ?', (json.dumps(ex['caminho'], ensure_ascii=False),
                                  json.dumps(ex['respostas'], ensure_ascii=False), ex['status'], _agora(), ex['id']))


def _sessao_set(conn, chave: str, ex: dict, etapa_id: str) -> None:
    conn.execute(f'INSERT INTO {SESSOES_TABLE} (telefone, fluxo_id, etapa, atualizado_em, execucao_id) VALUES (?, ?, ?, ?, ?) '
                 'ON CONFLICT(telefone) DO UPDATE SET fluxo_id = excluded.fluxo_id, etapa = excluded.etapa, '
                 'atualizado_em = excluded.atualizado_em, execucao_id = excluded.execucao_id',
                 (chave, ex['fluxo_id'], etapa_id, _agora(), ex['id']))


def _sessao_del(conn, chave: str) -> None:
    conn.execute(f'DELETE FROM {SESSOES_TABLE} WHERE telefone = ?', (chave,))


def sessao_ativa(conn, chave: str):
    """(execução, etapa_id) da conversa em andamento deste telefone; expira e limpa o que venceu."""
    s = conn.execute(f'SELECT execucao_id, etapa FROM {SESSOES_TABLE} WHERE telefone = ?', (chave,)).fetchone()
    if s is None or s['execucao_id'] is None:
        if s is not None:
            _sessao_del(conn, chave)          # sessão do formato antigo (sem execução)
        return None
    r = _linha(conn, s['execucao_id'])
    if r is None or r['status'] != 'em_andamento':
        _sessao_del(conn, chave)
        return None
    ex = _como_dict(r)
    if ex['expira_em'] and ex['expira_em'] < _agora():
        _salvar(conn, ex, 'expirada')
        _sessao_del(conn, chave)
        return None
    return ex, s['etapa']


def encerrar(conn, chave: str, status: str = 'encerrada') -> bool:
    atual = sessao_ativa(conn, chave)
    if atual is not None:
        _salvar(conn, atual[0], status)
    _sessao_del(conn, chave)
    return atual is not None


def _avancar(conn, ex: dict, chave: str, etapa_id: str, fluxo: dict | None) -> list[str]:
    """Envia a etapa `etapa_id` (e as informativas encadeadas). Para em menu/pergunta (espera resposta) ou conclui."""
    etapas = {e['id']: e for e in (fluxo or {}).get('etapas', [])}
    mensagens: list[str] = []
    for _ in range(MAX_ENCADEADAS):
        etapa = etapas.get(etapa_id)
        if etapa is None:
            break
        ex['caminho'].append(etapa['id'])
        mensagens.append(mensagem_da_etapa(etapa, variaveis(ex)))
        if etapa['tipo'] in ('menu', 'pergunta'):
            _salvar(conn, ex)
            _sessao_set(conn, chave, ex, etapa['id'])
            return mensagens
        if not etapa['proxima']:
            break
        etapa_id = etapa['proxima']
    _salvar(conn, ex, 'concluida')
    _sessao_del(conn, chave)
    return mensagens


def iniciar(conn, fluxo: dict, *, telefone: str, matricula=None, nome: str = '', contexto: dict | None = None,
            referencia: str = '', minutos_padrao: int = 30) -> tuple[int, list[str]]:
    """Começa o fluxo para o telefone (interrompe a conversa anterior). Devolve (id da execução, mensagens)."""
    chave = _dados.chave_telefone(telefone)
    encerrar(conn, chave, 'interrompida')
    minutos = fluxo.get('expira_minutos') or minutos_padrao or 30
    contexto = {**(contexto or {}), 'nome': nome or '', 'matricula': '' if matricula is None else str(matricula)}
    agora = brasilia_now()
    cur = conn.execute(
        f'INSERT INTO {EXECUCOES_TABLE} (fluxo_id, fluxo_nome, evento, referencia, telefone, matricula, nome, contexto_json, '
        'status, iniciado_em, atualizado_em, expira_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (fluxo['id'], fluxo['nome'], fluxo.get('evento') or '', referencia[:200], telefone, matricula, nome[:120],
         json.dumps(contexto, ensure_ascii=False), 'em_andamento', agora.strftime(FORMATO), agora.strftime(FORMATO),
         (agora + timedelta(minutes=int(minutos))).strftime(FORMATO)))
    ex = _como_dict(_linha(conn, cur.lastrowid))
    return ex['id'], _avancar(conn, ex, chave, fluxo['etapas'][0]['id'], fluxo)


def responder(conn, chave: str, ex: dict, etapa_id: str, texto: str) -> list[str]:
    """Trata a resposta da pessoa na etapa em que a conversa parou."""
    fluxo = _dados.obter_fluxo(conn, ex['fluxo_id'])
    etapa = next((e for e in (fluxo or {}).get('etapas', []) if e['id'] == etapa_id), None)
    if etapa is None:                                   # fluxo editado/excluído no meio da conversa
        _salvar(conn, ex, 'encerrada')
        _sessao_del(conn, chave)
        return [MSG_ENCERRADO]
    entrada = normalizar(texto)
    if etapa['tipo'] == 'menu':
        opcao = next((op for op in etapa['opcoes']
                      if entrada in (normalizar(op['tecla']), normalizar(op['rotulo'])) and entrada), None)
        if opcao is None:
            return [f"Opção inválida.\n\n{mensagem_da_etapa(etapa, variaveis(ex))}"]
        valor, proxima, final = opcao['rotulo'] or opcao['tecla'], opcao['proxima'], MSG_ENCERRADO
    else:
        valor, proxima, final = str(texto or '').strip()[:1000], etapa['proxima'], MSG_REGISTRADO
    ex['respostas'].append({'etapa': etapa['id'], 'campo': etapa['campo'] or etapa['id'], 'valor': valor, 'em': _agora()})
    if proxima:
        return _avancar(conn, ex, chave, proxima, fluxo)
    _salvar(conn, ex, 'concluida')
    _sessao_del(conn, chave)
    return [final]


def listar(conn, fluxo_id=None, limite: int = 100) -> list[dict]:
    sql, args = f'SELECT * FROM {EXECUCOES_TABLE}', []
    if fluxo_id is not None:
        sql, args = sql + ' WHERE fluxo_id = ?', [int(fluxo_id)]
    agora = _agora()
    saida = []
    for r in conn.execute(sql + ' ORDER BY id DESC LIMIT ?', (*args, limite)).fetchall():
        ex = _como_dict(r)
        if ex['status'] == 'em_andamento' and ex['expira_em'] and ex['expira_em'] < agora:
            ex['status'] = 'expirada'                   # só para exibir; grava na próxima mensagem do telefone
        saida.append(ex)
    return saida

