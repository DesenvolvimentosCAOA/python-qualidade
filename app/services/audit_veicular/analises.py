"""Auditoria veicular: análises (resultados, tendências, Pareto, pontos de medição, defeitos por peça, plano de ação) e relatório do veículo.

Sem Flask; só leitura. As agregações são feitas aqui para a tela receber os números prontos."""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from app.services.audit_veicular import regras
from app.services.audit_veicular.cadastros_admin import META_FASE
from app.services.audit_veicular.consultas import defeitos_ordenados, parametro
from app.services.audit_veicular.medicoes import PROCESSOS, aprovacao

PERIODOS = ('3', '6', '12', 'ano', 'tudo')
MESES = ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez']
FAIXAS_AGING = [('até 7 dias', 0, 7), ('8 a 15', 8, 15), ('16 a 30', 16, 30), ('31 a 60', 31, 60), ('mais de 60', 61, 10**9)]


def _media(valores):
    v = [x for x in valores if x is not None]
    return sum(v) / len(v) if v else None


def inicio_periodo(periodo: str, hoje: date) -> date:
    if periodo == 'ano':
        return date(hoje.year, 1, 1)
    if periodo == 'tudo':
        return date(2000, 1, 1)
    n = int(periodo) if periodo in PERIODOS else 6
    mes = hoje.year * 12 + hoje.month - 1 - (n - 1)
    return date(mes // 12, mes % 12 + 1, 1)


def meses_do_periodo(ini: date, hoje: date) -> list[str]:
    if ini.year == 2000:
        ini = date(hoje.year, 1, 1)
    saida, ano, mes = [], ini.year, ini.month
    while (ano, mes) <= (hoje.year, hoje.month):
        saida.append(f'{ano}-{mes:02d}')
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return saida


def _teto(dep: dict, fase: str):
    return dep['teto_score'] if fase == 'SOP' else (dep.get(f'teto_{fase.lower()}') or dep['teto_score'])


def analisar(conn, *, periodo: str = '6', marca: str = '', modelo: str = '') -> dict:
    hoje = date.fromisoformat(regras.agora_iso()[:10])
    ini = inicio_periodo(periodo, hoje)
    meses = meses_do_periodo(ini, hoje)
    filtro = lambda r: (not marca or r['marca'] == marca) and (not modelo or r['modelo_codigo'] == modelo)  # noqa: E731
    aud = [dict(r) for r in conn.execute('SELECT * FROM v_auditoria WHERE data_auditoria >= ?', (ini.isoformat(),)) if filtro(r)]
    ids = {a['id'] for a in aud}
    defs = [dict(r) for r in conn.execute('SELECT * FROM v_defeito WHERE data_auditoria >= ?', (ini.isoformat(),)) if filtro(r)]
    meds = [dict(r) for r in conn.execute('SELECT * FROM v_medicao WHERE data >= ?', (ini.isoformat(),)) if filtro(r)]
    acoes = [dict(r) for r in conn.execute('SELECT * FROM v_acao') if filtro(r)]
    paralelismo = parametro(conn, 'paralelismo_max', 1)
    deps = [dict(r) for r in conn.execute('SELECT * FROM departamento ORDER BY codigo')]
    mes_de = lambda r, campo: str(r[campo])[:7]  # noqa: E731

    # ---- resultados
    por_proc = {p: [m for m in meds if m['processo'] == p] for p in PROCESSOS}
    ap_proc = [{'processo': p, 'nome': PROCESSOS[p]['nome'], 'valor': aprovacao(l, p, paralelismo), 'meta': parametro(conn, PROCESSOS[p]['meta'])}
               for p, l in por_proc.items() if aprovacao(l, p, paralelismo) is not None]
    modelos = sorted({a['modelo_codigo'] for a in aud})
    quadro = []
    for m in modelos:
        lista = [a for a in aud if a['modelo_codigo'] == m]
        quadro.append({'modelo': m, 'meses': [round(_media([a['nota'] for a in lista if mes_de(a, 'data_auditoria') == k])) if any(mes_de(a, 'data_auditoria') == k for a in lista) else None for k in meses],
                       'acumulado': round(_media([a['nota'] for a in lista]))})
    ano = hoje.year
    meta_ano = conn.execute('SELECT volume_producao * taxa_auditoria AS n FROM meta_anual WHERE ano = ?', (ano,)).fetchone()
    meses_ano = [f'{ano}-{i:02d}' for i in range(1, hoje.month + 1)]
    acum, real = 0, []
    for k in meses_ano:
        acum += len({a['veiculo_id'] for a in aud if a['data_auditoria'].startswith(k)})
        real.append(acum)
    dem_dep = []
    for d in deps:
        tetos = [_teto(d, a['fase']) for a in aud]
        dem_dep.append({'codigo': d['codigo'], 'nome': d['nome'], 'teto': round(_media(tetos) * 10) / 10 if tetos else d['teto_score'],
                        'media': round(sum(x['score'] for x in defs if x['departamento_codigo'] == d['codigo'] and x['auditoria_id'] in ids) / (len(aud) or 1), 1)})
    resultados = {
        'veiculos': len({a['veiculo_id'] for a in aud}), 'nota_media': _media([a['nota'] for a in aud]), 'score_medio': _media([a['score'] for a in aud]),
        'defeitos_por_veiculo': len(defs) / len(aud) if aud else None, 'aprovacao_processo': ap_proc, 'quadro': quadro,
        'metas_fase': {f: parametro(conn, c) for f, c in META_FASE.items()},
        'realizado_vs_meta': {'meses': meses_ano, 'realizado': real,
                              'meta': [round(meta_ano['n'] / 12 * (i + 1)) if meta_ano else None for i in range(len(meses_ano))], 'ano': ano},
        'demerito_departamento': dem_dep,
    }

    # ---- tendências
    aud_mes = [len([a for a in aud if mes_de(a, 'data_auditoria') == k]) for k in meses]
    classe = lambda c: [(len([x for x in defs if mes_de(x, 'data_auditoria') == k and (x['classe'] or None) == c]) / aud_mes[i]) if aud_mes[i] else None for i, k in enumerate(meses)]  # noqa: E731
    tendencias = {
        'meses': meses, 'nota': [_media([a['nota'] for a in aud if mes_de(a, 'data_auditoria') == k]) for k in meses],
        'score': [_media([a['score'] for a in aud if mes_de(a, 'data_auditoria') == k]) for k in meses],
        'meta_score': _media([a['meta_score'] for a in aud]), 'auditorias_mes': aud_mes,
        'defeitos_classe': {'aparencia': classe('APARÊNCIA'), 'funcional': classe('FUNCIONAL'), 'sem_classe': classe(None)},
        'processos': [{'processo': p, 'nome': PROCESSOS[p]['nome'], 'valores': [aprovacao([m for m in l if str(m['data'])[:7] == k], p, paralelismo) for k in meses], 'meta': parametro(conn, PROCESSOS[p]['meta'])}
                      for p, l in por_proc.items() if l],
    }

    # ---- Pareto (o cliente escolhe a dimensão e a medida)
    nome_dep = {d['codigo']: f"{d['codigo']} {d['nome']}" for d in deps}
    pareto = {}
    for dim in ('peca_nome', 'descricao', 'departamento_codigo', 'classe', 'modelo_codigo'):
        grupos: dict[str, list] = defaultdict(list)
        for x in defs:
            grupos[str(x[dim] or '(sem)')].append(x['score'])
        pareto[dim] = [{'rotulo': nome_dep.get(k, k) if dim == 'departamento_codigo' else k, 'n': len(v), 'pts': sum(v)} for k, v in grupos.items()]

    # ---- pontos de medição
    pontos = []
    for p, l in por_proc.items():
        if not l:
            continue
        linhas = []
        for chave in sorted({(m['item'], m['lado']) for m in l}, key=lambda c: (str(c[0]), str(c[1]))):
            ml = [m for m in l if (m['item'], m['lado']) == chave]
            av = [m for m in ml if m['resultado'] in ('OK', 'NOK')]
            linhas.append({'item': chave[0], 'lado': chave[1], 'n': len(ml), 'nok': sum(m['resultado'] == 'NOK' for m in ml),
                           'taxa': (sum(m['resultado'] == 'OK' for m in av) / len(av)) if av else None, 'media': _media([m['valor'] for m in ml])})
        por_car = defaultdict(list)
        for m in l:
            por_car[m['caracteristica']].append(m)
        nomes = {r['codigo']: r['nome'] for r in conn.execute('SELECT codigo, nome FROM ponto_medicao WHERE processo = ?', (p,))}
        for x in linhas:
            x['nome'] = nomes.get(x['item'], x['item'] or PROCESSOS[p]['nome'])
        pontos.append({'processo': p, 'nome': PROCESSOS[p]['nome'], 'meta': parametro(conn, PROCESSOS[p]['meta']), 'aprovacao': aprovacao(l, p, paralelismo),
                       'criticos': sorted([x for x in linhas if x['taxa'] is not None], key=lambda x: x['taxa'])[:12],
                       'por_caracteristica': [{'rotulo': c, 'valor': aprovacao(ml, 'X', paralelismo)} for c, ml in por_car.items()]})

    # ---- defeitos por peça
    por_peca: dict[str, list] = defaultdict(list)
    for x in defs:
        por_peca[x['peca_nome']].append(x['score'])
    pecas = sorted(({'rotulo': k, 'n': len(v), 'pts': sum(v)} for k, v in por_peca.items()), key=lambda x: -x['n'])[:12]

    # ---- plano de ação
    fechadas = [a for a in acoes if a['concluido_em']]
    no_prazo = [a for a in fechadas if a['prazo'] and str(a['concluido_em'])[:10] <= a['prazo']]
    abertas = [a for a in acoes if a['status'] in ('ABERTA', 'EM ANDAMENTO')]
    tempos = []
    for a in fechadas:
        try:
            tempos.append((date.fromisoformat(str(a['concluido_em'])[:10]) - date.fromisoformat(str(a['criado_em'])[:10])).days)
        except ValueError:
            pass
    for a in acoes:
        a['local'] = ' · '.join(x for x in (a['setor'], a['estacao']) if x) or '(sem setor)'
    locais_acao = sorted({a['local'] for a in acoes})
    plano = {
        'abertas': len(abertas), 'tempo_medio_dias': _media(tempos), 'no_prazo': (len(no_prazo) / len(fechadas)) if fechadas else None,
        'aging_medio': _media([a['aging'] for a in abertas]),
        'por_local': [{'local': g, 'abertas': len([a for a in abertas if a['local'] == g]), 'atrasadas': len([a for a in acoes if a['local'] == g and a['atrasada']]),
                       'concluidas': len([a for a in acoes if a['local'] == g and a['status'] == 'CONCLUÍDA']), 'total': len([a for a in acoes if a['local'] == g])} for g in locais_acao],
        'aging': [{'rotulo': r, 'valor': len([a for a in abertas if lo <= (a['aging'] or 0) <= hi]), 'critico': lo > 30, 'atencao': lo > 15} for r, lo, hi in FAIXAS_AGING],
    }
    defeitos_carro = [{k: x[k] for k in ('id', 'peca_nome', 'peca_codigo', 'descricao', 'score', 'classe', 'ponto_x', 'ponto_y', 'ponto_z', 'foto_caminho', 'modelo_codigo', 'barcode')}
                      for x in defs if x['ponto_x'] is not None]
    return {'periodo': periodo, 'inicio': ini.isoformat(), 'defeitos_carro': defeitos_carro, 'defeitos_total': len(defs), 'resultados': resultados, 'tendencias': tendencias, 'pareto': pareto, 'pontos': pontos, 'pecas': pecas, 'plano': plano,
            'filtros': {'marcas': [r[0] for r in conn.execute('SELECT DISTINCT marca FROM modelo ORDER BY marca')],
                        'modelos': [dict(r) for r in conn.execute('SELECT codigo, nome_comercial, marca FROM modelo ORDER BY codigo')]}}


def relatorio_veiculo(conn, veiculo_id: int) -> dict | None:
    """Dados do relatório de impressão de um veículo: resultado, demérito por departamento, naked test, defeitos e ações, medições fora do limite."""
    aud = conn.execute('SELECT * FROM v_auditoria WHERE veiculo_id = ? ORDER BY id LIMIT 1', (veiculo_id,)).fetchone()
    veic = conn.execute('SELECT v.*, m.nome_comercial, m.marca FROM veiculo v JOIN modelo m ON m.codigo = v.modelo_codigo WHERE v.id = ?', (veiculo_id,)).fetchone()
    if veic is None:
        return None
    paralelismo = parametro(conn, 'paralelismo_max', 1)
    defs = defeitos_ordenados(conn, 'veiculo_id', veiculo_id)
    acoes = {a['defeito_id']: dict(a) for a in conn.execute('SELECT * FROM v_acao WHERE veiculo_id = ?', (veiculo_id,))}
    for d in defs:
        d['acao'] = acoes.get(d['id'])
    deps = []
    for r in conn.execute('SELECT * FROM departamento ORDER BY codigo'):
        pts = sum(d['score'] for d in defs if d['departamento_codigo'] == r['codigo'])
        if pts or r['tipo'] == 'interno':
            deps.append({'codigo': r['codigo'], 'nome': r['nome'], 'pts': pts, 'teto': _teto(dict(r), veic['fase'])})
    teste = []
    for p in PROCESSOS:
        linhas = [dict(r) for r in conn.execute('SELECT * FROM v_medicao WHERE veiculo_id = ? AND processo = ? ORDER BY data_medicao DESC, id', (veiculo_id, p))]
        if not linhas:
            continue
        ultima = [m for m in linhas if m['sessao_id'] == linhas[0]['sessao_id']]
        teste.append({'processo': p, 'nome': PROCESSOS[p]['nome'], 'data': linhas[0]['data'], 'aprovacao': aprovacao(ultima, p, paralelismo), 'meta': parametro(conn, PROCESSOS[p]['meta']),
                      'fora': [m for m in ultima if m['resultado'] == 'NOK']})
    naked = [dict(r) for r in conn.execute('SELECT * FROM v_naked WHERE veiculo_id = ? ORDER BY id DESC', (veiculo_id,))]
    return {'veiculo': dict(veic), 'auditoria': dict(aud) if aud else None, 'defeitos': defs, 'departamentos': deps, 'testes': teste, 'naked': naked,
            'limiar': parametro(conn, 'limiar_acao', regras.LIMIAR_PADRAO)}
