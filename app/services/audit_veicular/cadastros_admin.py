"""Auditoria veicular: cadastros e regras (metas, parâmetros, departamentos, tipos de defeito, peças, pontos e limites) e histórico.

Sem Flask. Cada alteração registra no histórico (`historico_alteracao`) o campo, o valor antes e depois e quem mudou. Não dão commit.
Os limites são versionados: alterar um limite encerra o atual e cria outro a partir de hoje; medições já feitas mantêm o da época."""
from __future__ import annotations

import re
from datetime import date, timedelta

from app.common import estacoes as _estacoes
from app.services.audit_veicular import regras
from app.services.audit_veicular.consultas import FASES, parametro
from app.services.audit_veicular.medicoes import PROCESSOS
from app.services.audit_veicular.regras import RegraErro, registrar_historico

ZONAS = [(1, 'Cofre do Motor'), (2, 'Frontal'), (3, 'Para-lama LH'), (4, 'Porta FR LH'), (5, 'Habitáculo Motorista'), (6, 'Porta RR LH'),
         (7, 'Habitáculo Passageiro RR LH'), (8, 'QTR LH'), (9, 'Porta-Malas'), (10, 'Traseira'), (11, 'QTR RH'), (12, 'Porta RR RH'),
         (13, 'Habitáculo Passageiro RR RH'), (14, 'Porta FR RH'), (15, 'Habitáculo Passageiro FR RH'), (16, 'Para-lama RH')]
PARTES = ('EXTERIOR', 'INTERIOR', 'COFRE DO MOTOR', 'PORTA-MALAS')
PREFIXO_PONTO = {'GAP': 'G', 'FLUSH': 'F', 'CAMADA': 'P', 'COR': 'C', 'ALASTRAMENTO': 'A', 'TORQUE': 'J', 'FECHAMENTO DE PORTA': 'FP'}
META_FASE = {'SOP': 'meta_score_veiculo', 'PP1': 'meta_score_pp1', 'PP2': 'meta_score_pp2', 'PP3': 'meta_score_pp3'}


def _num(valor, nome='Valor', *, minimo=None, vazio_ok=False):
    if valor in (None, ''):
        if vazio_ok:
            return None
        raise RegraErro(f'{nome}: informe um número.')
    try:
        n = float(str(valor).replace(',', '.'))
    except ValueError:
        raise RegraErro(f'{nome}: informe um número.') from None
    if n != n or n in (float('inf'), float('-inf')) or (minimo is not None and n < minimo):
        raise RegraErro(f'{nome}: valor inválido.')
    return n


def _atualizar(conn, tabela: str, chave_col: str, chave, valores: dict, por: str, nome: str = '') -> None:
    """UPDATE por chave com histórico campo a campo. Colunas e tabela vêm só do código (nunca do usuário)."""
    atual = conn.execute(f'SELECT * FROM {tabela} WHERE {chave_col} = ?', (chave,)).fetchone()
    if atual is None:
        raise RegraErro('Registro não encontrado.')
    mudou = {c: v for c, v in valores.items() if str(atual[c]) != str(v)}
    if not mudou:
        return
    conn.execute(f'UPDATE {tabela} SET ' + ', '.join(f'{c} = ?' for c in mudou) + f' WHERE {chave_col} = ?', [*mudou.values(), chave])
    for c, v in mudou.items():
        registrar_historico(conn, tabela, chave, 'alteração', campo=c, antes=atual[c], depois=v, usuario=por, usuario_nome=nome)


# --------------------------------------------------------------------------- leitura por aba
def ler(conn, aba: str, processo: str = 'GAP') -> dict:
    if aba == 'metas':
        fases = {f: parametro(conn, META_FASE[f]) for f in FASES}
        provisorio = any(r['provisorio'] for r in conn.execute('SELECT provisorio FROM parametro WHERE chave LIKE ?', ('meta_score_%',)))
        pars = [dict(r) for r in conn.execute('SELECT * FROM parametro WHERE chave NOT LIKE ? AND chave <> ? ORDER BY chave', ('meta_score_%', 'meta_score_veiculo'))]
        return {'metas_anuais': [dict(r) for r in conn.execute('SELECT * FROM meta_anual ORDER BY ano')], 'parametros': pars,
                'tetos_fase': fases, 'tetos_provisorios': provisorio}
    if aba == 'departamentos':
        return {'departamentos': [dict(r) for r in conn.execute('SELECT * FROM departamento ORDER BY codigo')], 'tetos_fase': {f: parametro(conn, META_FASE[f]) for f in FASES},
                'estacoes': list(_estacoes.ESTACOES_DE_TRABALHO)}
    if aba == 'tipos':
        return {'tipos': [dict(r) for r in conn.execute('SELECT * FROM defeito_tipo ORDER BY classe, ordem, id')]}
    if aba == 'pecas':
        return {'pecas': [dict(r) for r in conn.execute('SELECT * FROM peca_catalogo ORDER BY zona, seq')], 'zonas': ZONAS, 'partes': PARTES}
    if aba == 'pontos':
        if processo not in PROCESSOS:
            raise RegraErro('Processo desconhecido.')
        hoje = regras.agora_iso()[:10]
        carac = [dict(r) for r in conn.execute('SELECT id, nome, unidade FROM caracteristica WHERE processo = ? ORDER BY ordem, id', (processo,))]
        ids = [c['id'] for c in carac]
        marcas = ','.join('?' * len(ids)) or 'NULL'
        limites = [dict(r) for r in conn.execute(
            f'SELECT * FROM especificacao WHERE caracteristica_id IN ({marcas}) AND (vigencia_fim IS NULL OR vigencia_fim >= ?) ORDER BY caracteristica_id, id', [*ids, hoje])]
        pontos = [dict(r) for r in conn.execute('SELECT * FROM ponto_medicao WHERE processo = ? ORDER BY ordem, codigo', (processo,))]
        return {'processo': processo, 'processos': [{'codigo': k, 'nome': v['nome'], 'lados': [x for x in v['lados'] if x]} for k, v in PROCESSOS.items()],
                'caracteristicas': carac, 'pontos': pontos, 'limites': limites, 'proximo_codigo': _proximo_codigo(conn, processo),
                'tem_pontos': processo != 'AIR LEAKAGE',
                'modelos': [r[0] for r in conn.execute('SELECT codigo FROM modelo ORDER BY codigo')], 'cores': [r[0] for r in conn.execute('SELECT codigo FROM cor ORDER BY codigo')]}
    if aba == 'historico':
        return {'historico': [dict(r) for r in conn.execute('SELECT * FROM historico_alteracao ORDER BY id DESC LIMIT 300')]}
    raise RegraErro('Aba desconhecida.')


def _proximo_codigo(conn, processo: str) -> str:
    prefixo = PREFIXO_PONTO.get(processo, processo[0])
    maior = 0
    for (cod,) in conn.execute('SELECT codigo FROM ponto_medicao WHERE processo = ?', (processo,)):
        resto = cod[len(prefixo):] if cod.startswith(prefixo) else ''
        if resto.isdigit():
            maior = max(maior, int(resto))
    return f'{prefixo}{maior + 1:02d}'


# --------------------------------------------------------------------------- gravações
def meta_anual(conn, d, por, nome):
    ano, volume = int(_num(d.get('ano'), 'Ano', minimo=2000)), int(_num(d.get('volume'), 'Volume', minimo=1))
    taxa = _num(d.get('taxa'), 'Taxa (%)', minimo=0.0001, vazio_ok=True)       # informada em % (0,3 = 0,3%)
    fracao = None if taxa is None else taxa / 100
    if conn.execute('SELECT 1 FROM meta_anual WHERE ano = ?', (ano,)).fetchone() is None:
        conn.execute('INSERT INTO meta_anual (ano, volume_producao, taxa_auditoria) VALUES (?, ?, ?)', (ano, volume, fracao if fracao is not None else 0.003))
        registrar_historico(conn, 'meta_anual', ano, 'criação', usuario=por, usuario_nome=nome)
    else:
        _atualizar(conn, 'meta_anual', 'ano', ano, {'volume_producao': volume, **({'taxa_auditoria': fracao} if fracao is not None else {})}, por, nome)


def parametro_salvar(conn, d, por, nome):
    chave = str(d.get('chave') or '')
    atual = conn.execute('SELECT * FROM parametro WHERE chave = ?', (chave,)).fetchone()
    if atual is None or chave.startswith('meta_score_'):
        raise RegraErro('Parâmetro desconhecido.')
    if atual['valor_num'] is None and atual['valor_txt'] is not None:
        texto = str(d.get('valor') or '').strip()
        if not texto:
            raise RegraErro('Informe o valor.')
        valores = {'valor_txt': texto, 'provisorio': 0}
    else:
        valores = {'valor_num': _num(d.get('valor'), atual['descricao'] or chave, minimo=0), 'provisorio': 0}
    _atualizar(conn, 'parametro', 'chave', chave, valores, por, nome)


def tetos_fase(conn, d, por, nome):
    for fase in FASES:
        _atualizar(conn, 'parametro', 'chave', META_FASE[fase], {'valor_num': _num((d.get('tetos') or {}).get(fase), f'Teto {fase}', minimo=1), 'provisorio': 0}, por, nome)


def _nome_departamento(d) -> str:
    texto = ' '.join(str(d.get('nome') or '').split())
    if not texto or len(texto) > 60:
        raise RegraErro('Informe o nome do departamento (até 60 caracteres).')
    return texto


def _estacao_valida(valor) -> str:
    texto = str(valor or '').strip()
    if not texto:
        return ''
    try:
        return _estacoes.normalizar(texto)[0]
    except ValueError as exc:
        raise RegraErro(str(exc)) from exc


def _valores_departamento(d) -> dict:
    valores = {'teto_score': int(_num(d.get('teto_sop'), 'Teto SOP', minimo=0))}
    for f in ('pp1', 'pp2', 'pp3'):
        valores[f'teto_{f}'] = int(_num(d.get(f'teto_{f}'), f'Teto {f.upper()}', minimo=0))
    if d.get('tipo') not in ('interno', 'externo'):
        raise RegraErro('Tipo inválido (interno ou externo).')
    setor = str(d.get('setor') or '').strip().upper()
    estacao = _estacao_valida(d.get('estacao'))
    valores.update(tipo=d['tipo'], setor=setor, estacao=estacao, provisorio=0)
    return valores


def departamento(conn, d, por, nome):
    """Altera um departamento. O nome só muda quando vem no pedido (a rota só aceita de administrador); o código nunca muda."""
    valores = _valores_departamento(d)
    if 'nome' in d:
        valores['nome'] = _nome_departamento(d)
    _atualizar(conn, 'departamento', 'codigo', str(d.get('codigo') or ''), valores, por, nome)


def departamentos_lote(conn, d, por, nome):
    """Salva várias linhas de uma vez: tudo ou nada (se uma linha for inválida, nenhuma é gravada e o erro diz qual)."""
    itens = d.get('itens')
    if not isinstance(itens, list) or not itens:
        raise RegraErro('Nenhuma alteração para salvar.')
    for item in itens:
        try:
            departamento(conn, item if isinstance(item, dict) else {}, por, nome)
        except RegraErro as exc:
            raise RegraErro(f"{(item or {}).get('codigo', '?')}: {exc}") from exc


def departamento_criar(conn, d, por, nome):
    codigo = str(d.get('codigo') or '').strip().upper()
    if not re.fullmatch(r'[A-Z0-9]{1,10}', codigo):
        raise RegraErro('Código: de 1 a 10 letras ou números, sem espaço nem acento.')
    if conn.execute('SELECT 1 FROM departamento WHERE codigo = ?', (codigo,)).fetchone():
        raise RegraErro('Já existe um departamento com esse código.')
    v = _valores_departamento(d)
    conn.execute(
        'INSERT INTO departamento (codigo, nome, teto_score, teto_pp1, teto_pp2, teto_pp3, tipo, setor, estacao, provisorio) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)',
        (codigo, _nome_departamento(d), v['teto_score'], v['teto_pp1'], v['teto_pp2'], v['teto_pp3'], v['tipo'], v['setor'], v['estacao']))
    registrar_historico(conn, 'departamento', codigo, 'criação', usuario=por, usuario_nome=nome)


def tipo_defeito_criar(conn, d, por, nome):
    classe, texto = d.get('classe'), str(d.get('nome') or '').strip()
    if classe not in ('APARÊNCIA', 'FUNCIONAL') or not texto or len(texto) > 80:
        raise RegraErro('Informe a classe e o nome do tipo (até 80 caracteres).')
    if conn.execute('SELECT 1 FROM defeito_tipo WHERE classe = ? AND nome = ?', (classe, texto)).fetchone():
        raise RegraErro('Esse tipo já existe.')
    novo = conn.execute('INSERT INTO defeito_tipo (classe, nome, ordem, provisorio) VALUES (?, ?, 99, 0)', (classe, texto)).lastrowid
    registrar_historico(conn, 'defeito_tipo', novo, 'criação', usuario=por, usuario_nome=nome)


def tipo_defeito_ativar(conn, d, por, nome):
    _atualizar(conn, 'defeito_tipo', 'id', int(d.get('id') or 0), {'ativo': 1 if d.get('ativo') else 0}, por, nome)


def _zona(d):
    zona = int(_num(d.get('zona'), 'Região', minimo=1))
    if zona not in dict(ZONAS):
        raise RegraErro('Região inválida (1 a 16).')
    if d.get('regiao') not in PARTES:
        raise RegraErro('Parte do carro inválida.')
    return zona, d['regiao']


def _proxima_seq(conn, zona: int) -> int:
    seq = conn.execute('SELECT COALESCE(MAX(seq), 0) + 1 FROM peca_catalogo WHERE zona = ?', (zona,)).fetchone()[0]
    if seq > 99:
        raise RegraErro('Essa região já tem 99 peças.')
    return seq


def peca_criar(conn, d, por, nome):
    texto = str(d.get('nome') or '').strip()
    if not texto or len(texto) > 80:
        raise RegraErro('Informe o nome da peça (até 80 caracteres).')
    codigo = texto.upper()
    if conn.execute('SELECT 1 FROM peca_catalogo WHERE codigo = ?', (codigo,)).fetchone():
        raise RegraErro('Já existe uma peça com esse nome.')
    zona, regiao = _zona(d)
    seq = _proxima_seq(conn, zona)
    conn.execute('INSERT INTO peca_catalogo (codigo, nome, regiao, grupo, ordem, zona, seq) VALUES (?, ?, ?, NULL, ?, ?, ?)',
                 (codigo, texto, regiao, zona * 100 + seq, zona, seq))
    registrar_historico(conn, 'peca_catalogo', codigo, 'criação', usuario=por, usuario_nome=nome)


def peca_salvar(conn, d, por, nome):
    codigo = str(d.get('codigo') or '')
    atual = conn.execute('SELECT * FROM peca_catalogo WHERE codigo = ?', (codigo,)).fetchone()
    texto = str(d.get('nome') or '').strip()
    if atual is None or not texto or len(texto) > 80:
        raise RegraErro('Informe o nome da peça (até 80 caracteres).')
    zona, regiao = _zona(d)
    seq = atual['seq'] if zona == atual['zona'] else _proxima_seq(conn, zona)    # mudou de região: vai para o fim da nova
    _atualizar(conn, 'peca_catalogo', 'codigo', codigo, {'nome': texto, 'zona': zona, 'seq': seq, 'regiao': regiao, 'ordem': zona * 100 + seq}, por, nome)


def peca_ativar(conn, d, por, nome):
    _atualizar(conn, 'peca_catalogo', 'codigo', str(d.get('codigo') or ''), {'ativo': 1 if d.get('ativo') else 0}, por, nome)


def peca_mover(conn, d, por, nome):
    peca = conn.execute('SELECT * FROM peca_catalogo WHERE codigo = ?', (str(d.get('codigo') or ''),)).fetchone()
    passo = -1 if int(d.get('passo') or 0) < 0 else 1
    if peca is None:
        raise RegraErro('Peça não encontrada.')
    lista = [dict(r) for r in conn.execute('SELECT codigo, seq FROM peca_catalogo WHERE zona = ? ORDER BY seq, codigo', (peca['zona'],))]
    i = next(k for k, p in enumerate(lista) if p['codigo'] == peca['codigo'])
    j = i + passo
    if not 0 <= j < len(lista):
        return
    lista[i], lista[j] = lista[j], lista[i]
    for seq, p in enumerate(lista, 1):
        if p['seq'] != seq:
            _atualizar(conn, 'peca_catalogo', 'codigo', p['codigo'], {'seq': seq, 'ordem': peca['zona'] * 100 + seq}, por, nome)


def _limites_validos(minimo, maximo, nominal):
    if minimo is not None and maximo is not None and minimo > maximo:
        raise RegraErro('Mínimo maior que o máximo.')
    if nominal is not None and minimo is None and maximo is None:
        raise RegraErro('Informe mínimo ou máximo.')


def _limite_criar(conn, car: int, d: dict, item, por: str, nome: str, origem='Cadastrado no sistema') -> None:
    minimo, maximo, nominal = (_num(d.get(k), k, vazio_ok=True) for k in ('minimo', 'maximo', 'nominal'))
    if minimo is None and maximo is None:
        raise RegraErro('Informe mínimo ou máximo.')
    _limites_validos(minimo, maximo, nominal)
    ori = d.get('orientacao') or None
    if ori not in (None, 'V', 'H'):
        raise RegraErro('Orientação inválida.')
    novo = conn.execute(
        'INSERT INTO especificacao (caracteristica_id, modelo_codigo, cor_codigo, item, lado, orientacao, minimo, maximo, nominal, vigencia_inicio, origem, provisorio) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)',
        (car, d.get('modelo_codigo') or None, d.get('cor_codigo') or None, item, d.get('lado') or None, ori, minimo, maximo, nominal, regras.agora_iso()[:10], origem)).lastrowid
    registrar_historico(conn, 'especificacao', novo, 'criação', usuario=por, usuario_nome=nome)


def ponto_criar(conn, d, por, nome):
    processo = str(d.get('processo') or '')
    if processo not in PROCESSOS or processo == 'AIR LEAKAGE':
        raise RegraErro('Processo desconhecido ou sem pontos.')
    texto = str(d.get('nome') or '').strip()
    if not texto or len(texto) > 80:
        raise RegraErro('Informe o nome do ponto (até 80 caracteres).')
    codigo = _proximo_codigo(conn, processo)
    ordem = conn.execute('SELECT COALESCE(MAX(ordem), 0) + 1 FROM ponto_medicao WHERE processo = ?', (processo,)).fetchone()[0]
    novo = conn.execute('INSERT INTO ponto_medicao (processo, codigo, nome, grupo, orientacao, ordem) VALUES (?, ?, ?, ?, ?, ?)',
                        (processo, codigo, texto, str(d.get('grupo') or '').strip() or None, d.get('orientacao') or None, ordem)).lastrowid
    registrar_historico(conn, 'ponto_medicao', novo, 'criação', usuario=por, usuario_nome=nome)
    if d.get('caracteristica_id') and (d.get('minimo') not in (None, '') or d.get('maximo') not in (None, '')):
        _limite_criar(conn, int(d['caracteristica_id']), d, codigo, por, nome)


def ponto_salvar(conn, d, por, nome):
    ponto = conn.execute('SELECT * FROM ponto_medicao WHERE id = ?', (int(d.get('id') or 0),)).fetchone()
    if ponto is None:
        raise RegraErro('Ponto não encontrado.')
    codigo, texto = str(d.get('codigo') or '').strip().upper(), str(d.get('nome') or '').strip()
    if not codigo or not texto:
        raise RegraErro('Informe o código e o nome.')
    if codigo != ponto['codigo']:
        if conn.execute('SELECT 1 FROM ponto_medicao WHERE processo = ? AND codigo = ?', (ponto['processo'], codigo)).fetchone():
            raise RegraErro(f'Já existe o ponto {codigo}.')
        for tabela in ('especificacao', 'medicao'):        # o código novo vai para limites e medições (como o gatilho do original)
            conn.execute(f'UPDATE {tabela} SET item = ? WHERE item = ? AND caracteristica_id IN (SELECT id FROM caracteristica WHERE processo = ?)',
                         (codigo, ponto['codigo'], ponto['processo']))
    valores = {'codigo': codigo, 'nome': texto}
    if 'ativo' in d:
        valores['ativo'] = 1 if d['ativo'] else 0
    _atualizar(conn, 'ponto_medicao', 'id', ponto['id'], valores, por, nome)


def limite_salvar(conn, d, por, nome):
    """Alterar encerra o limite atual (ontem) e cria a nova versão a partir de hoje; sem mínimo e máximo, só encerra."""
    atual = conn.execute('SELECT * FROM especificacao WHERE id = ?', (int(d.get('id') or 0),)).fetchone()
    if atual is None:
        raise RegraErro('Limite não encontrado.')
    minimo, maximo, nominal = (_num(d.get(k), k, vazio_ok=True) for k in ('minimo', 'maximo', 'nominal'))
    hoje = regras.agora_iso()[:10]
    ontem = (date.fromisoformat(hoje) - timedelta(days=1)).isoformat()
    if minimo is None and maximo is None:
        _atualizar(conn, 'especificacao', 'id', atual['id'], {'vigencia_fim': ontem}, por, nome)
        return
    _limites_validos(minimo, maximo, nominal)
    if (minimo, maximo, nominal) == (atual['minimo'], atual['maximo'], atual['nominal']):
        return
    if atual['vigencia_inicio'] >= hoje:
        _atualizar(conn, 'especificacao', 'id', atual['id'], {'minimo': minimo, 'maximo': maximo, 'nominal': nominal, 'provisorio': 0}, por, nome)
        return
    _atualizar(conn, 'especificacao', 'id', atual['id'], {'vigencia_fim': ontem}, por, nome)
    novo = conn.execute(
        'INSERT INTO especificacao (caracteristica_id, modelo_codigo, cor_codigo, item, lado, orientacao, minimo, maximo, nominal, vigencia_inicio, origem, provisorio) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)',
        (atual['caracteristica_id'], atual['modelo_codigo'], atual['cor_codigo'], atual['item'], atual['lado'], atual['orientacao'], minimo, maximo, nominal, hoje, 'Alterado no sistema')).lastrowid
    registrar_historico(conn, 'especificacao', novo, 'criação', usuario=por, usuario_nome=nome)


def limite_criar(conn, d, por, nome):
    car = conn.execute('SELECT id FROM caracteristica WHERE id = ?', (int(d.get('caracteristica_id') or 0),)).fetchone()
    if car is None:
        raise RegraErro('Escolha a característica.')
    _limite_criar(conn, car['id'], d, str(d.get('item') or '') or None, por, nome)


ACOES = {'meta_anual': meta_anual, 'parametro': parametro_salvar, 'tetos_fase': tetos_fase, 'departamento': departamento, 'departamento_criar': departamento_criar, 'departamentos_lote': departamentos_lote,
         'tipo_criar': tipo_defeito_criar, 'tipo_ativar': tipo_defeito_ativar, 'peca_criar': peca_criar, 'peca_salvar': peca_salvar,
         'peca_ativar': peca_ativar, 'peca_mover': peca_mover, 'ponto_criar': ponto_criar, 'ponto_salvar': ponto_salvar,
         'limite_salvar': limite_salvar, 'limite_criar': limite_criar}


def executar(conn, acao: str, dados: dict, por: str = '', nome: str = '') -> None:
    funcao = ACOES.get(acao)
    if funcao is None:
        raise RegraErro('Ação desconhecida.')
    funcao(conn, dados or {}, por, nome)
