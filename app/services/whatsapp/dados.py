"""WhatsApp: leitura e gravação de configuração, fluxos, notificações, telefones e histórico (sem Flask).

Todas as funções recebem uma conexão do banco core (`get_conn('core')`) já com o schema garantido."""
from __future__ import annotations

import json
import re

from app.common import estacoes as _estacoes
from app.schema.schema_whatsapp import (CONFIG_TABLE, EXECUCOES_TABLE, FLUXOS_TABLE, MENSAGENS_TABLE,
                                        NOTIFICACOES_TABLE, SESSOES_TABLE)
from app.services.whatsapp.eventos import EVENTOS
from app.timezone_utils import brasilia_timestamp

MAX_MENSAGENS = 2000

CONFIG_PADRAO = {
    'auto_ativo': '0',                 # respostas automáticas ligadas?
    'publico': 'todos',                # 'todos' (todos com número) | 'usuarios' (só os marcados)
    'publico_matriculas': '',          # matrículas separadas por vírgula quando publico='usuarios'
    'fluxo_padrao': '',                # id do fluxo usado quando nenhum gatilho combina
    'msg_fallback': 'Não entendi. Envie *menu* para ver as opções.',
    'sessao_minutos': '30',            # tempo para a conversa voltar ao início
}


class WhatsappErro(ValueError):
    pass


# ----- telefones -----

def normalizar_telefone(valor: object) -> str:
    """Só dígitos, com DDI. 10-11 dígitos sem DDI viram Brasil (55). Vazio = sem número."""
    digitos = re.sub(r'\D', '', str(valor or ''))
    if not digitos:
        return ''
    if len(digitos) in (10, 11):
        digitos = '55' + digitos
    if not 12 <= len(digitos) <= 15:
        raise WhatsappErro('Telefone inválido: use DDI + DDD + número (ex.: 55 11 91234-5678).')
    return digitos


def chave_telefone(digitos: str) -> str:
    """Chave de comparação: no Brasil o WhatsApp pode entregar o celular sem o 9º dígito."""
    digitos = re.sub(r'\D', '', digitos or '')
    if digitos.startswith('55') and len(digitos) == 13 and digitos[4] == '9':
        return digitos[:4] + digitos[5:]
    return digitos


def _matriculas(texto: object) -> list[int]:
    itens = texto if isinstance(texto, (list, tuple)) else str(texto or '').split(',')
    saida = []
    for item in itens:
        item = str(item).strip()
        if item.isdigit() and int(item) not in saida:
            saida.append(int(item))
    return saida


def contatos(conn) -> list[dict]:
    """Usuários com o telefone (vazio se não cadastrado) e se são administradores."""
    linhas = conn.execute(
        'SELECT Matricula, Nome, Setor, Cargo, Estacao, telefone_whatsapp FROM usuarios ORDER BY Nome').fetchall()
    saida = []
    for r in linhas:
        if r['Matricula'] is None:
            continue
        estacoes = _estacoes.separar(r['Estacao']) if r['Estacao'] else []
        saida.append({'matricula': int(r['Matricula']), 'nome': r['Nome'] or '', 'setor': r['Setor'] or '',
                      'cargo': r['Cargo'] or '', 'telefone': r['telefone_whatsapp'] or '',
                      'admin': _estacoes.ADMINISTRADOR in estacoes or int(r['Matricula']) == 0})
    return saida


def salvar_telefone(conn, matricula: object, telefone: object) -> str:
    if not str(matricula).strip().isdigit():
        raise WhatsappErro('Matrícula inválida.')
    numero = normalizar_telefone(telefone)
    cur = conn.execute('UPDATE usuarios SET telefone_whatsapp = ? WHERE Matricula = ?', (numero, int(matricula)))
    if not cur.rowcount:
        raise WhatsappErro('Usuário não encontrado.')
    return numero


def destinatarios(conn, *, matriculas=None, somente_admins: bool = False) -> list[dict]:
    """Contatos com número; `matriculas` restringe a esses; `somente_admins` (ambiente de teste) só administradores."""
    filtro = set(_matriculas(matriculas)) if matriculas is not None else None
    return [c for c in contatos(conn) if c['telefone'] and (filtro is None or c['matricula'] in filtro)
            and (not somente_admins or c['admin'])]


# ----- configuração -----

def ler_config(conn) -> dict:
    config = dict(CONFIG_PADRAO)
    for r in conn.execute(f'SELECT chave, valor FROM {CONFIG_TABLE}').fetchall():
        if r['chave'] in config:
            config[r['chave']] = r['valor']
    return config


def salvar_config(conn, dados: dict, usuario: str) -> dict:
    novo = ler_config(conn)
    for chave in CONFIG_PADRAO:
        if chave in dados:
            novo[chave] = str(dados[chave] if dados[chave] is not None else '').strip()
    novo['auto_ativo'] = '1' if novo['auto_ativo'] in ('1', 'true', 'True', 'on') else '0'
    if novo['publico'] not in ('todos', 'usuarios'):
        raise WhatsappErro('Público inválido.')
    novo['publico_matriculas'] = ','.join(str(m) for m in _matriculas(dados.get('publico_matriculas', novo['publico_matriculas'])))
    if novo['fluxo_padrao'] and not novo['fluxo_padrao'].isdigit():
        raise WhatsappErro('Fluxo padrão inválido.')
    if not novo['sessao_minutos'].isdigit() or not 1 <= int(novo['sessao_minutos']) <= 1440:
        raise WhatsappErro('Tempo de sessão deve ficar entre 1 e 1440 minutos.')
    agora = brasilia_timestamp()
    for chave, valor in novo.items():
        conn.execute(f'INSERT INTO {CONFIG_TABLE} (chave, valor, atualizado_em, atualizado_por) VALUES (?, ?, ?, ?) '
                     'ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor, atualizado_em = excluded.atualizado_em, '
                     'atualizado_por = excluded.atualizado_por', (chave, valor[:2000], agora, usuario))
    return novo


# ----- fluxos -----

TIPOS_ETAPA = ('mensagem', 'menu', 'pergunta')   # informativa | opções | resposta livre gravada
_CAMPO = re.compile(r'^[a-z][a-z0-9_]{0,39}$')


def tipo_etapa(etapa: dict) -> str:
    """Etapas antigas (sem tipo) viram menu se têm opções, senão mensagem."""
    tipo = str(etapa.get('tipo') or '')
    return tipo if tipo in TIPOS_ETAPA else ('menu' if etapa.get('opcoes') else 'mensagem')


def _validar_etapas(etapas) -> list[dict]:
    if not isinstance(etapas, list) or not etapas:
        raise WhatsappErro('O fluxo precisa de pelo menos uma etapa.')
    limpas, ids = [], set()
    for i, etapa in enumerate(etapas[:50]):
        etapa = etapa or {}
        eid = str(etapa.get('id') or f'etapa{i + 1}').strip()[:40]
        mensagem = str(etapa.get('mensagem') or '').strip()[:3000]
        tipo = tipo_etapa(etapa)
        if not mensagem:
            raise WhatsappErro(f'Etapa "{eid}" sem mensagem.')
        if eid in ids:
            raise WhatsappErro(f'Etapa "{eid}" repetida.')
        ids.add(eid)
        campo = str(etapa.get('campo') or '').strip().lower()[:40]
        if campo and not _CAMPO.match(campo):
            raise WhatsappErro(f'Etapa "{eid}": campo "{campo}" deve ter só letras minúsculas, números e _ (ex.: causa_raiz).')
        if tipo == 'pergunta' and not campo:
            raise WhatsappErro(f'Etapa "{eid}" (pergunta): informe o campo onde a resposta será gravada.')
        opcoes = []
        if tipo == 'menu':
            for op in (etapa.get('opcoes') or [])[:20]:
                tecla = str((op or {}).get('tecla') or '').strip()[:20]
                if tecla:
                    opcoes.append({'tecla': tecla, 'rotulo': str(op.get('rotulo') or '').strip()[:200],
                                   'proxima': str(op.get('proxima') or '').strip()[:40]})
            if not opcoes:
                raise WhatsappErro(f'Etapa "{eid}" (menu) precisa de pelo menos uma opção.')
        proxima = '' if tipo == 'menu' else str(etapa.get('proxima') or '').strip()[:40]
        limpas.append({'id': eid, 'tipo': tipo, 'mensagem': mensagem, 'campo': campo, 'proxima': proxima,
                       'opcoes': opcoes})
    for etapa in limpas:
        destinos = [etapa['proxima']] + [op['proxima'] for op in etapa['opcoes']]
        for destino in destinos:
            if destino and destino not in ids:
                raise WhatsappErro(f'Etapa "{etapa["id"]}" aponta para etapa inexistente "{destino}".')
        if etapa['tipo'] == 'mensagem' and etapa['proxima'] == etapa['id']:
            raise WhatsappErro(f'Etapa "{etapa["id"]}" aponta para ela mesma.')
    return limpas


def _fluxo(r) -> dict:
    etapas = json.loads(r['etapas_json'] or '[]')
    for etapa in etapas:
        etapa['tipo'] = tipo_etapa(etapa)
        etapa.setdefault('campo', '')
        etapa.setdefault('proxima', '')
        etapa.setdefault('opcoes', [])
    return {'id': r['id'], 'nome': r['nome'], 'gatilhos': r['gatilhos'], 'ativo': bool(r['ativo']), 'etapas': etapas,
            'tipo_gatilho': r['tipo_gatilho'] or 'mensagem', 'evento': r['evento'] or '',
            'destino_envolvidos': bool(r['destino_envolvidos']), 'destino_matriculas': _matriculas(r['destino_matriculas']),
            'expira_minutos': int(r['expira_minutos'] or 0),
            'atualizado_em': r['atualizado_em'], 'atualizado_por': r['atualizado_por']}


def listar_fluxos(conn) -> list[dict]:
    return [_fluxo(r) for r in conn.execute(f'SELECT * FROM {FLUXOS_TABLE} ORDER BY nome').fetchall()]


def obter_fluxo(conn, fid) -> dict | None:
    r = conn.execute(f'SELECT * FROM {FLUXOS_TABLE} WHERE id = ?', (fid,)).fetchone()
    return None if r is None else _fluxo(r)


def salvar_fluxo(conn, dados: dict, usuario: str) -> int:
    from app.services.whatsapp.eventos import evento as _evento

    nome = str(dados.get('nome') or '').strip()[:120]
    if not nome:
        raise WhatsappErro('Informe o nome do fluxo.')
    tipo_gatilho = str(dados.get('tipo_gatilho') or 'mensagem')
    if tipo_gatilho not in ('mensagem', 'evento'):
        raise WhatsappErro('Tipo de gatilho inválido.')
    gatilhos = ', '.join(g.strip() for g in str(dados.get('gatilhos') or '').split(',') if g.strip())[:500]
    evento = str(dados.get('evento') or '').strip()
    if tipo_gatilho == 'evento':
        if not (_evento(evento) or {}).get('fluxo'):
            raise WhatsappErro('Escolha o evento do app que inicia o fluxo.')
        gatilhos = ''
    else:
        evento = ''
    envolvidos = 1 if dados.get('destino_envolvidos', True) else 0
    fixos = ','.join(str(m) for m in _matriculas(dados.get('destino_matriculas')))
    if tipo_gatilho == 'evento' and not envolvidos and not fixos:
        raise WhatsappErro('Escolha os destinatários: envolvidos do evento e/ou usuários fixos.')
    try:
        expira = int(dados.get('expira_minutos') or 0)
    except (TypeError, ValueError):
        raise WhatsappErro('Prazo para responder inválido.') from None
    if not 0 <= expira <= 43200:
        raise WhatsappErro('Prazo para responder deve ficar entre 0 e 43200 minutos (30 dias).')
    etapas = json.dumps(_validar_etapas(dados.get('etapas')), ensure_ascii=False)
    valores = (nome, gatilhos, etapas, 1 if dados.get('ativo', True) else 0, tipo_gatilho, evento, envolvidos, fixos,
               expira, brasilia_timestamp(), usuario)
    colunas = ('nome', 'gatilhos', 'etapas_json', 'ativo', 'tipo_gatilho', 'evento', 'destino_envolvidos',
               'destino_matriculas', 'expira_minutos', 'atualizado_em', 'atualizado_por')
    fid = dados.get('id')
    if fid:
        cur = conn.execute(f'UPDATE {FLUXOS_TABLE} SET {", ".join(c + "=?" for c in colunas)} WHERE id=?',
                           (*valores, int(fid)))
        if not cur.rowcount:
            raise WhatsappErro('Fluxo não encontrado.')
        return int(fid)
    cur = conn.execute(f'INSERT INTO {FLUXOS_TABLE} ({", ".join(colunas)}) VALUES ({", ".join("?" * len(colunas))})',
                       valores)
    return int(cur.lastrowid)


def excluir_fluxo(conn, fid: object) -> None:
    """Exclui o fluxo e encerra conversas em andamento; o histórico de execuções fica (com o nome do fluxo)."""
    if not str(fid).isdigit():
        raise WhatsappErro('Fluxo inválido.')
    conn.execute(f'DELETE FROM {FLUXOS_TABLE} WHERE id = ?', (int(fid),))
    conn.execute(f'DELETE FROM {SESSOES_TABLE} WHERE fluxo_id = ?', (int(fid),))
    conn.execute(f"UPDATE {EXECUCOES_TABLE} SET status = 'encerrada' WHERE fluxo_id = ? AND status = 'em_andamento'",
                 (int(fid),))


# ----- notificações -----

def listar_notificacoes(conn) -> list[dict]:
    """Eventos do catálogo (app/services/whatsapp/eventos.py) com a configuração gravada; cria o que falta."""
    eventos = [e for e in EVENTOS if e.get('notificacao', True)]
    for evento in eventos:
        conn.execute(f'INSERT OR IGNORE INTO {NOTIFICACOES_TABLE} (chave, nome, descricao) VALUES (?, ?, ?)',
                     (evento['chave'], evento['nome'], evento.get('descricao', '')))
        conn.execute(f'UPDATE {NOTIFICACOES_TABLE} SET nome = ?, descricao = ? WHERE chave = ?',
                     (evento['nome'], evento.get('descricao', ''), evento['chave']))
    chaves = [e['chave'] for e in eventos]
    linhas = {r['chave']: r for r in conn.execute(f'SELECT * FROM {NOTIFICACOES_TABLE}').fetchall()}
    return [{'chave': c, 'nome': linhas[c]['nome'], 'descricao': linhas[c]['descricao'], 'ativo': bool(linhas[c]['ativo']),
             'destino': linhas[c]['destino'], 'matriculas': _matriculas(linhas[c]['matriculas'])}
            for c in chaves if c in linhas]


def salvar_notificacao(conn, dados: dict, usuario: str) -> None:
    chave = str(dados.get('chave') or '')
    if chave not in {e['chave'] for e in EVENTOS if e.get('notificacao', True)}:
        raise WhatsappErro('Notificação desconhecida.')
    destino = str(dados.get('destino') or 'todos')
    if destino not in ('todos', 'usuarios'):
        raise WhatsappErro('Destino inválido.')
    matriculas = ','.join(str(m) for m in _matriculas(dados.get('matriculas')))
    listar_notificacoes(conn)                     # garante a linha do evento antes do UPDATE
    conn.execute(f'UPDATE {NOTIFICACOES_TABLE} SET ativo = ?, destino = ?, matriculas = ?, atualizado_em = ?, '
                 'atualizado_por = ? WHERE chave = ?',
                 (1 if dados.get('ativo') else 0, destino, matriculas, brasilia_timestamp(), usuario, chave))


def notificacao(conn, chave: str):
    listar_notificacoes(conn)
    r = conn.execute(f'SELECT * FROM {NOTIFICACOES_TABLE} WHERE chave = ?', (chave,)).fetchone()
    return None if r is None else {'ativo': bool(r['ativo']), 'destino': r['destino'], 'matriculas': _matriculas(r['matriculas'])}


# ----- histórico -----

def registrar_mensagem(conn, direcao: str, telefone: str, texto: str, *, nome: str = '', origem: str = '',
                       status: str = '') -> None:
    conn.execute(f'INSERT INTO {MENSAGENS_TABLE} (direcao, telefone, nome, texto, origem, status, criado_em) '
                 'VALUES (?, ?, ?, ?, ?, ?, ?)',
                 (direcao, telefone, nome[:120], texto[:4000], origem[:60], status[:200], brasilia_timestamp()))
    conn.execute(f'DELETE FROM {MENSAGENS_TABLE} WHERE id <= (SELECT MAX(id) FROM {MENSAGENS_TABLE}) - ?', (MAX_MENSAGENS,))


def ultimas_mensagens(conn, limite: int = 200) -> list[dict]:
    return [dict(r) for r in conn.execute(f'SELECT direcao, telefone, nome, texto, origem, status, criado_em '
                                          f'FROM {MENSAGENS_TABLE} ORDER BY id DESC LIMIT ?', (limite,)).fetchall()]
