"""Auditoria veicular: medições técnicas (camada, cor, alastramento, gap/flush, air leakage, porta, torque) e naked test.

Sem Flask. Recebem uma conexão SQLite aberta e NÃO dão commit. Com a auditoria do veículo fechada, o que já foi lançado fica só
para consulta; o que ainda estava pendente pode ser lançado (como no original)."""
from __future__ import annotations

import math

from app.services.audit_veicular import regras
from app.services.audit_veicular.consultas import FECHADA, parametro
from app.services.audit_veicular.regras import RegraErro

# processo -> nome, descrição, meta de aprovação (parâmetro) e lados da medição
PROCESSOS = {
    'GAP': {'nome': 'Gap', 'desc': 'Folga entre peças, LH e RH, com paralelismo', 'meta': 'meta_gap_flush', 'lados': ['LH', 'RH']},
    'FLUSH': {'nome': 'Flush', 'desc': 'Desnível entre peças, LH e RH', 'meta': 'meta_gap_flush', 'lados': ['LH', 'RH']},
    'CAMADA': {'nome': 'Camada de pintura', 'desc': '66 pontos de espessura, faixa por cor', 'meta': 'meta_camada', 'lados': [None]},
    'COR': {'nome': 'Cor', 'desc': 'DL, DA e DB em 25°, 45° e 75° por par de peças', 'meta': 'meta_cor', 'lados': ['A', 'B']},
    'ALASTRAMENTO': {'nome': 'Alastramento', 'desc': 'LW, SW, CF, DOI e OP por peça', 'meta': 'meta_alastramento', 'lados': [None]},
    'TORQUE': {'nome': 'Torque', 'desc': 'Torque e ângulo por junta', 'meta': 'meta_torque', 'lados': [None]},
    'AIR LEAKAGE': {'nome': 'Air leakage', 'desc': 'Vazão de ar (volume flow) por modelo', 'meta': 'meta_air', 'lados': [None]},
    'FECHAMENTO DE PORTA': {'nome': 'Fechamento de porta', 'desc': 'Velocidade de fechamento das 4 portas', 'meta': 'meta_porta', 'lados': [None]},
}
MAX_VALORES = 800
MAX_PROBLEMA = 600


def _veiculo(conn, veiculo_id: int):
    row = conn.execute('SELECT * FROM veiculo WHERE id = ? AND ativo = 1', (veiculo_id,)).fetchone()
    if row is None:
        raise RegraErro('Veículo não encontrado.')
    return row


def veiculo_fechado(conn, veiculo_id: int) -> bool:
    row = conn.execute("SELECT COUNT(*) AS n, SUM(status = 'ABERTA') AS abertas FROM auditoria WHERE veiculo_id = ? AND ativo = 1",
                       (veiculo_id,)).fetchone()
    return bool(row['n']) and not row['abertas']


def estrutura(conn, veiculo_id: int, processo: str) -> dict:
    """Pontos, características e o limite de cada campo (item × lado × característica) para este veículo."""
    if processo not in PROCESSOS:
        raise RegraErro('Processo desconhecido.')
    v = _veiculo(conn, veiculo_id)
    hoje = regras.agora_iso()[:10]
    pontos = [dict(p) for p in conn.execute(
        'SELECT codigo, nome, grupo, orientacao, espelhar, ordem, provisorio FROM ponto_medicao WHERE processo = ? AND ativo = 1 ORDER BY ordem, codigo',
        (processo,))] or [{'codigo': None, 'nome': PROCESSOS[processo]['nome'], 'grupo': None, 'orientacao': None, 'espelhar': 0, 'ordem': 0}]
    carac = [dict(c) for c in conn.execute('SELECT id, nome, unidade FROM caracteristica WHERE processo = ? ORDER BY ordem, id', (processo,))]
    campos = []
    for p in pontos:
        for lado in PROCESSOS[processo]['lados']:
            for c in carac:
                spec = regras.limite_vigente(conn, c['id'], v['modelo_codigo'], v['cor_codigo'], p['codigo'], lado, p.get('orientacao'), hoje)
                limite = None
                if spec is not None and (spec['minimo'] is not None or spec['maximo'] is not None):
                    limite = {'minimo': spec['minimo'], 'maximo': spec['maximo'], 'nominal': spec['nominal'], 'provisorio': bool(spec['provisorio'])}
                campos.append({'item': p['codigo'], 'lado': lado, 'caracteristica_id': c['id'], 'limite': limite})
    meta = parametro(conn, PROCESSOS[processo]['meta'])
    return {'processo': processo, **{k: PROCESSOS[processo][k] for k in ('nome', 'desc', 'lados')}, 'meta': meta, 'pontos': pontos,
            'caracteristicas': carac, 'campos': campos, 'paralelismo_max': parametro(conn, 'paralelismo_max', 1)}


def aprovacao(medicoes: list[dict], processo: str, paralelismo_max: float) -> float | None:
    """Padrão do BI: medições dentro do limite ÷ medições com limite; o Gap soma o paralelismo LH × RH de cada ponto."""
    avaliadas = [m for m in medicoes if m['resultado'] in ('OK', 'NOK')]
    ok, total = sum(m['resultado'] == 'OK' for m in avaliadas), len(avaliadas)
    if processo == 'GAP':
        por_item: dict[str, dict] = {}
        for m in medicoes:
            por_item.setdefault(m['item'], {})[m['lado']] = m['valor']
        for lados in por_item.values():
            if 'LH' in lados and 'RH' in lados:
                total += 1
                ok += abs(lados['LH'] - lados['RH']) <= paralelismo_max
    return round(ok / total, 4) if total else None


def historico(conn, veiculo_id: int, processo: str) -> dict:
    _veiculo(conn, veiculo_id)
    linhas = [dict(r) for r in conn.execute(
        'SELECT * FROM v_medicao WHERE veiculo_id = ? AND processo = ? ORDER BY data_medicao DESC, id', (veiculo_id, processo))]
    sessoes: dict[int, dict] = {}
    for m in linhas:
        s = sessoes.setdefault(m['sessao_id'], {'sessao_id': m['sessao_id'], 'data_medicao': m['data_medicao'], 'remedicao': m['remedicao'], 'medicoes': []})
        s['medicoes'].append(m)
    paralelismo = parametro(conn, 'paralelismo_max', 1)
    lista = list(sessoes.values())
    for s in lista:
        s['aprovacao'] = aprovacao(s['medicoes'], processo, paralelismo)
    return {'sessoes': lista, 'meta': parametro(conn, PROCESSOS[processo]['meta']), 'fechada': veiculo_fechado(conn, veiculo_id)}


def resumo_veiculo(conn, veiculo_id: int) -> dict:
    """Quantas sessões por processo e quantos registros de naked test (para os cartões do veículo)."""
    sessoes = {p: 0 for p in PROCESSOS}
    for p, n in conn.execute('SELECT processo, COUNT(*) FROM sessao_medicao WHERE veiculo_id = ? AND ativo = 1 GROUP BY processo', (veiculo_id,)):
        sessoes[p] = n
    return {'sessoes': sessoes, 'naked': conn.execute('SELECT COUNT(*) FROM naked_test WHERE veiculo_id = ? AND ativo = 1', (veiculo_id,)).fetchone()[0]}


def registrar_sessao(conn, veiculo_id: int, processo: str, valores: list, *, remedicao: bool = False, por: str = '') -> int:
    """Grava uma sessão com os valores preenchidos; cada medição recebe o veredito do limite vigente."""
    if processo not in PROCESSOS:
        raise RegraErro('Processo desconhecido.')
    _veiculo(conn, veiculo_id)
    if veiculo_fechado(conn, veiculo_id) and conn.execute(
            'SELECT 1 FROM sessao_medicao WHERE veiculo_id = ? AND processo = ? AND ativo = 1', (veiculo_id, processo)).fetchone():
        raise RegraErro(FECHADA)
    if not isinstance(valores, list) or not valores:
        raise RegraErro('Preencha ao menos um valor.')
    if len(valores) > MAX_VALORES:
        raise RegraErro(f'Envie no máximo {MAX_VALORES} valores por lançamento.')
    validas = {r['id'] for r in conn.execute('SELECT id FROM caracteristica WHERE processo = ?', (processo,))}
    itens = {r['codigo'] for r in conn.execute('SELECT codigo FROM ponto_medicao WHERE processo = ? AND ativo = 1', (processo,))}
    lados = {x for x in PROCESSOS[processo]['lados'] if x}
    limpos = []
    for v in valores:
        try:
            numero = float(v.get('valor'))
            car = int(v.get('caracteristica_id'))
        except (TypeError, ValueError, AttributeError):
            raise RegraErro('Valor inválido.') from None
        item, lado = v.get('item') or None, v.get('lado') or None
        if not math.isfinite(numero) or car not in validas or (itens and item not in itens) or (lado and lado not in lados) or (lados and not lado):
            raise RegraErro('Valor, ponto ou lado fora do cadastro deste teste.')
        limpos.append((car, item, lado, numero))
    sessao = int(conn.execute(
        'INSERT INTO sessao_medicao (veiculo_id, processo, data_medicao, remedicao, origem, criado_por) VALUES (?, ?, ?, ?, ?, ?)',
        (veiculo_id, processo, regras.agora_iso(), 1 if remedicao else 0, 'digitado', por)).lastrowid)
    for car, item, lado, numero in limpos:
        regras.registrar_medicao(conn, sessao, car, numero, item=item, lado=lado)
    return sessao


# --------------------------------------------------------------------------- naked test
def criticidades(conn) -> list[str]:
    texto = parametro(conn, 'criticidades_naked', 'NO ISSUES,BAIXA,MÉDIA,ALTA')
    return [c.strip() for c in str(texto).split(',') if c.strip()]


def listar_naked(conn, veiculo_id: int) -> dict:
    _veiculo(conn, veiculo_id)
    itens = [dict(r) for r in conn.execute('SELECT id, data, problema, criticidade, criado_em FROM naked_test WHERE veiculo_id = ? AND ativo = 1 ORDER BY id DESC', (veiculo_id,))]
    return {'items': itens, 'criticidades': criticidades(conn), 'fechada': veiculo_fechado(conn, veiculo_id)}


def registrar_naked(conn, veiculo_id: int, problema: str, criticidade: str, por: str = '') -> int:
    _veiculo(conn, veiculo_id)
    if veiculo_fechado(conn, veiculo_id) and conn.execute('SELECT 1 FROM naked_test WHERE veiculo_id = ? AND ativo = 1', (veiculo_id,)).fetchone():
        raise RegraErro(FECHADA)
    problema = str(problema or '').strip()
    if not problema or len(problema) > MAX_PROBLEMA:
        raise RegraErro(f'Descreva o problema (até {MAX_PROBLEMA} caracteres).')
    if criticidade not in criticidades(conn):
        raise RegraErro('Escolha a criticidade.')
    return int(conn.execute(
        'INSERT INTO naked_test (veiculo_id, data, problema, criticidade, criado_em, criado_por) VALUES (?, ?, ?, ?, ?, ?)',
        (veiculo_id, regras.agora_iso()[:10], problema, criticidade, regras.agora_iso(), por)).lastrowid)
