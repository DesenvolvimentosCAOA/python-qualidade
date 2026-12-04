"""Nacionais › Fechamento IDF: cálculo do pré-fechamento mensal (Fase 2). Somente leitura do bind nacionais.

Regras conferidas contra os valores já lançados nas planilhas oficiais F0803002 (snapshot de 08/10/2026):
- Peças produzidas = soma, por PN da BOM do fornecedor, de (maior qtd/veículo entre as versões da família) ×
  veículos da família no mês, só famílias Chery (T19, T1E, T1A). Junho/2026 bate exatamente com o oficial; o
  arquivo de comando de 14/10 somava UNI-T/C928 (Changan), que fica só como informação.
- Peças com NC = soma da Qtt Reclamada da Frequência no mês, para as RNC/AQ do ano atribuídas ao fornecedor no
  Registro (aba IDF - CHERY, colunas W:Z da planilha de fechamento).
- IRNC do mês recebe o acumulado (AC) de janeiro até o mês: Não respondida / Em processo / Encerrada, só categoria
  RNC, com o status atual (o oficial cresce mês a mês: Saint Gobain 0/23/0 em mar → 66/1/0 em ago).
  "Em processo" mensal é calculado de verdade (a planilha repetia o AC).
- ISG = 100. Com IATF 16949 ou ISO 9001 válida no cadastro, a origem é a certificação; sem certificação localizada
  ou vencida, mantém 100 pela prática das planilhas oficiais (decisão do usuário em 10/11/2026) e registra uma
  observação (não bloqueia a validação).
- Retorno de campo e parada de linha não têm fonte: ficam 0 e a tela avisa.
Fórmulas da planilha: IQ% = (1 − (NC + Retorno)/Produzidas) × 100; IRNC% = (0·NR + 0,5·EP + 1·Enc)/Total × 100,
× 0,75 com parada de linha, 100 sem RNC.
"""
from __future__ import annotations

import calendar
from collections import Counter, defaultdict
from datetime import date
from typing import Any

from openpyxl.utils import get_column_letter

from app import idf_nacional as base
from app.db_sqlite import get_conn

REGRA_VERSAO = 'IDF-NAC-2026.11-F2'
FAMILIAS_CHERY = tuple(f for f in base.FAMILIAS if base.FAMILIA_MARCA[f] == 'CHERY')
FAMILIAS_CHANGAN = tuple(f for f in base.FAMILIAS if base.FAMILIA_MARCA[f] == 'CHANGAN')
STATUS_NR, STATUS_EP, STATUS_ENC = 'Não Respondido', 'Em Andamento', 'Concluído'
CERT_ISG = ('IATF 16949', 'ISO 9001')


# --------------------------------------------------------------------------------------------- fórmulas

def iq_percent(produzidas: float | None, nc: float, retorno: float = 0) -> float | None:
    if not produzidas:
        return None
    return (1 - ((nc or 0) + (retorno or 0)) / produzidas) * 100


def irnc_percent(nao_respondida: int, em_processo: int, encerrada: int, parada_linha: int = 0) -> float:
    total = nao_respondida + em_processo + encerrada
    if total == 0:
        return 100.0
    score = (nao_respondida * 0 + em_processo * 0.5 + encerrada * 1) / total
    return score * (0.75 if parada_linha > 0 else 1) * 100


def celulas_do_mes(mes: int) -> dict[str, str]:
    """Células de entrada da planilha F0803002 para o mês (1–12)."""
    if not 1 <= mes <= 12:
        raise ValueError('Mês inválido.')
    iq = get_column_letter(3 + mes - 1)          # C (jan) … N (dez)
    irnc = 3 + 3 * (mes - 1)                       # C:E (jan) … AA:AC (set) … AJ:AL (dez)
    isg = get_column_letter(2 + mes - 1)          # B (jan) … M (dez)
    return {
        'pecas_produzidas': f'IQ!{iq}4', 'pecas_nc': f'IQ!{iq}5', 'retorno_campo': f'IQ!{iq}6',
        'irnc_nao_respondida': f'IRNC!{get_column_letter(irnc)}5', 'irnc_em_processo': f'IRNC!{get_column_letter(irnc + 1)}5',
        'irnc_encerrada': f'IRNC!{get_column_letter(irnc + 2)}5', 'parada_linha': f'IRNC!{get_column_letter(irnc)}7',
        'isg': f'ISG!{isg}3',
    }


# ------------------------------------------------------------------------------------------------ carga

def _fmt_date(iso: str | None) -> str:
    if not iso:
        return ''
    year, month, day = iso[:10].split('-')
    return f'{day}/{month}/{year}'


def _load(conn, ano: int, mes: int) -> dict:
    carteira = [dict(row) for row in conn.execute(
        'SELECT chave, nome, arquivo, caminho FROM idf_fornecedor WHERE ativo = 1 ORDER BY nome COLLATE NOCASE')]
    keys = [item['chave'] for item in carteira]
    aliases = base.load_aliases(conn)
    cache: dict[str, tuple[str, str]] = {}

    def resolve(name: str) -> tuple[str, str]:
        if name not in cache:
            cache[name] = base.resolver_fornecedor(name, keys, aliases)
        return cache[name]

    registro = [dict(row) for row in conn.execute(
        '''SELECT rnc_aq, id_app, data, ano, mes, categoria, fornecedor, part_number, part_name, qtd_reclamada,
                  status_idf FROM idf_rnc_registro WHERE ano = ? AND duplicado = 0 ORDER BY data, rnc_aq''', (ano,))]
    frequencia = [dict(row) for row in conn.execute(
        '''SELECT rnc_aq, data, ano, mes, fornecedor, part_number, part_name, modelo, qtd_reclamada
           FROM idf_rnc_frequencia WHERE ano = ? AND mes = ? ORDER BY data''', (ano, mes))]
    veiculos = Counter({row[0]: row[1] for row in conn.execute(
        "SELECT COALESCE(familia, ''), COUNT(*) FROM idf_producao_vin WHERE ano = ? AND mes = ? GROUP BY familia",
        (ano, mes))})
    ultima_producao = conn.execute('SELECT MAX(data) FROM idf_producao_vin').fetchone()[0]
    versao = conn.execute('SELECT id, vigente_desde, itens FROM idf_bom_versao ORDER BY id DESC LIMIT 1').fetchone()
    bom_items: list[dict] = []
    if versao:
        quantities: dict[int, dict[str, dict]] = defaultdict(dict)
        for item_id, versao_col, familia, qtd in conn.execute(
                '''SELECT q.item_id, q.versao, q.familia, q.qtd FROM idf_bom_qtd q JOIN idf_bom_item i ON i.id = q.item_id
                   WHERE i.versao_id = ?''', (versao['id'],)):
            current = quantities[item_id].get(familia)
            if current is None or qtd > current['qtd']:
                quantities[item_id][familia] = {'qtd': qtd, 'versao': versao_col}
        for row in conn.execute('''SELECT id, part_number, descricao, unidade, fornecedor FROM idf_bom_item
                                   WHERE versao_id = ? ORDER BY linha''', (versao['id'],)):
            bom_items.append({**dict(row), 'familias': quantities.get(row['id'], {})})
    certs = [dict(row) for row in conn.execute(
        '''SELECT fornecedor, nome_fantasia, tipo, possui, valido_ate FROM idf_fornecedor_cert''')]
    return {'carteira': carteira, 'resolve': resolve, 'registro': registro, 'frequencia': frequencia,
            'veiculos': veiculos, 'ultima_producao': ultima_producao, 'versao': dict(versao) if versao else None,
            'bom_items': bom_items, 'certs': certs}


# ---------------------------------------------------------------------------------------------- cálculo

ISG_PRATICA = 100  # Decisão do usuário (10/11/2026): sem certificação válida no cadastro, manter 100 como nas planilhas.


def _isg(certs: list[dict], referencia: date) -> dict:
    """ISG do mês. 'origem' = certificacao (IATF/ISO 9001 válida no cadastro) ou pratica (mantido em 100)."""
    result = _isg_cadastro(certs, referencia)
    if result['valor'] is None:
        result.update(valor=ISG_PRATICA, origem='pratica',
                      motivo=f'Mantido em {ISG_PRATICA} (prática das planilhas oficiais). Cadastro: {result["motivo"]}')
    else:
        result['origem'] = 'certificacao'
    return result


def _isg_cadastro(certs: list[dict], referencia: date) -> dict:
    if not certs:
        return {'valor': None, 'motivo': 'fornecedor não localizado no cadastro de certificações.', 'certificacoes': []}
    valid, expired = [], []
    for cert in certs:
        if cert['possui'] != 'SIM' or cert['tipo'] not in CERT_ISG:
            continue
        if cert['valido_ate'] and cert['valido_ate'] < referencia.isoformat():
            expired.append(f"{cert['tipo']} (venceu em {_fmt_date(cert['valido_ate'])})")
        else:
            valid.append(cert['tipo'] + (f" até {_fmt_date(cert['valido_ate'])}" if cert['valido_ate'] else ' (sem validade informada)'))
    if valid:
        return {'valor': 100, 'motivo': 'Certificação: ' + '; '.join(valid) + '.', 'certificacoes': valid}
    if expired:
        return {'valor': None, 'motivo': 'certificação vencida: ' + '; '.join(expired) + '.', 'certificacoes': []}
    return {'valor': None, 'motivo': 'sem IATF 16949 / ISO 9001 informada.', 'certificacoes': []}


def calcular(ano: int, mes: int) -> dict:
    """Pré-fechamento de todos os fornecedores da carteira, com memória de cálculo por fornecedor."""
    if not 1 <= mes <= 12:
        raise ValueError('Mês inválido.')
    base.ensure_idf_tables()
    referencia = date(ano, mes, calendar.monthrange(ano, mes)[1])
    conn = get_conn(base.BIND)
    try:
        data = _load(conn, ano, mes)
    finally:
        conn.close()
    resolve = data['resolve']
    cells = celulas_do_mes(mes)

    per: dict[str, dict] = {item['chave']: {
        'chave': item['chave'], 'nome': item['nome'], 'arquivo': item['arquivo'], 'caminho': item['caminho'],
        'rncs': [], 'frequencia': [], 'pecas': [], 'certs': [], 'nomes': {}} for item in data['carteira']}
    unmatched: dict[str, Counter] = defaultdict(Counter)

    def attach(name: str, origin: str) -> str:
        chave, tipo = resolve(name)
        if chave in per:
            if tipo in ('auto', 'alias') and base.hkey(name) != chave:
                per[chave]['nomes'][name] = tipo
            return chave
        unmatched[origin][name or '(vazio)'] += 1
        return ''

    rnc_owner: dict[str, str] = {}
    for row in data['registro']:
        chave = attach(row['fornecedor'], 'registro')
        if chave:
            rnc_owner[row['rnc_aq']] = chave
            if row['mes'] and row['mes'] <= mes:
                per[chave]['rncs'].append(row)
    for row in data['frequencia']:
        chave = rnc_owner.get(row['rnc_aq'])
        if chave:
            per[chave]['frequencia'].append(row)
    for item in data['bom_items']:
        chave = attach(item['fornecedor'], 'bom')
        if chave:
            per[chave]['pecas'].append(item)
    for cert in data['certs']:
        chave = attach(cert['fornecedor'], 'fornecedor')
        if chave:
            per[chave]['certs'].append(cert)

    veiculos = data['veiculos']
    itens = []
    for chave, info in per.items():
        rncs_mes = [r for r in info['rncs'] if r['mes'] == mes]
        rnc_ac = [r for r in info['rncs'] if r['categoria'] == 'RNC']
        rnc_m = [r for r in rncs_mes if r['categoria'] == 'RNC']
        count = lambda rows, status: sum(1 for r in rows if r['status_idf'] == status)  # noqa: E731
        nr_ac, ep_ac, enc_ac = count(rnc_ac, STATUS_NR), count(rnc_ac, STATUS_EP), count(rnc_ac, STATUS_ENC)
        chery = changan = 0.0
        for item in info['pecas']:
            for familia, detail in item['familias'].items():
                value = detail['qtd'] * veiculos.get(familia, 0)
                if familia in FAMILIAS_CHERY:
                    chery += value
                elif familia in FAMILIAS_CHANGAN:
                    changan += value
        pecas_nc = sum(r['qtd_reclamada'] or 0 for r in info['frequencia'])
        isg = _isg(info['certs'], referencia)
        retorno, parada = 0, 0

        # (código, texto): o código diz qual ajuste resolve a pendência (ver app/idf_fechamento_controle.py).
        coded: list[tuple[str, str]] = []
        if not info['pecas']:
            coded.append(('pecas', 'Fornecedor sem itens na BOM: peças produzidas = 0.'))
        elif chery == 0:
            coded.append(('pecas', 'Itens na BOM, mas nenhum veículo Chery das famílias desses itens no mês.'))
        observacoes = []  # não bloqueiam: informação para conferência
        if isg['origem'] == 'pratica':
            observacoes.append('ISG ' + isg['motivo'])
        for name, tipo in sorted(info['nomes'].items()):
            if tipo == 'auto':
                coded.append(('correspondencia', f'Correspondência automática não conferida: "{name}".'))
        if not info['arquivo']:
            coded.append(('planilha', 'Planilha IDF não informada na LISTA_IDF.'))
        pendencias = [texto for _, texto in coded]

        itens.append({
            'chave': chave, 'nome': info['nome'], 'arquivo': info['arquivo'], 'caminho': info['caminho'],
            'aq': sum(1 for r in rncs_mes if r['categoria'] == 'AQ'), 'rnc': len(rnc_m),
            'nr_mes': count(rnc_m, STATUS_NR), 'nr_ac': nr_ac, 'ep_mes': count(rnc_m, STATUS_EP), 'ep_ac': ep_ac,
            'enc_mes': count(rnc_m, STATUS_ENC), 'enc_ac': enc_ac, 'parada_linha': parada,
            'total_ano': nr_ac + ep_ac + enc_ac,
            'pecas_produzidas': round(chery, 6), 'pecas_changan': round(changan, 6), 'pecas_nc': pecas_nc,
            'retorno_campo': retorno, 'isg': isg['valor'], 'isg_motivo': isg['motivo'], 'isg_origem': isg['origem'],
            'observacoes': observacoes,
            'iq': iq_percent(chery, pecas_nc, retorno), 'irnc': irnc_percent(nr_ac, ep_ac, enc_ac, parada),
            'validacao': 'VALIDAR' if pendencias else 'PRONTO', 'pendencias': pendencias,
            'pendencia_codigos': [codigo for codigo, _ in coded],
            'nomes': [{'nome': name, 'tipo': tipo} for name, tipo in sorted(info['nomes'].items())],
            'itens_bom': len(info['pecas']),
        })

    avisos = []
    chery_total = sum(veiculos.get(f, 0) for f in FAMILIAS_CHERY)
    if not chery_total:
        avisos.append('Nenhum veículo Chery produzido no mês nas bases importadas.')
    if data['ultima_producao'] and data['ultima_producao'] < referencia.isoformat():
        avisos.append(f'Produção importada até {_fmt_date(data["ultima_producao"])}; o mês pode estar incompleto.')
    if not data['versao']:
        avisos.append('BOM não importada.')
    elif data['versao']['vigente_desde'] > referencia.isoformat():
        avisos.append(f'BOM aplicada: versão importada em {_fmt_date(data["versao"]["vigente_desde"])} (posterior ao mês).')
    for name, total in unmatched['registro'].most_common():
        avisos.append(f'RNC/AQ de {ano} sem fornecedor da carteira: "{name}" ({total}). Confira em Bases IDF › Correspondência.')
    avisos.append('Retorno de campo e parada de linha não têm fonte nas bases: considerados 0.')

    return {
        'ano': ano, 'mes': mes, 'mes_nome': base.MESES[mes - 1], 'referencia': referencia.isoformat(),
        'regra_versao': REGRA_VERSAO, 'celulas': cells,
        'veiculos': {familia: veiculos.get(familia, 0) for familia in base.FAMILIAS},
        'veiculos_chery': chery_total, 'bom_versao': data['versao'], 'ultima_producao': data['ultima_producao'],
        'itens': itens, 'avisos': avisos,
        'resumo': {'fornecedores': len(itens), 'prontos': sum(1 for i in itens if i['validacao'] == 'PRONTO'),
                   'validar': sum(1 for i in itens if i['validacao'] == 'VALIDAR'),
                   'com_rnc': sum(1 for i in itens if i['rnc']), 'com_aq': sum(1 for i in itens if i['aq']),
                   'isg_pratica': sum(1 for i in itens if i['isg_origem'] == 'pratica')},
        '_memoria': per,
    }


def memoria(resultado: dict, chave: str) -> dict | None:
    """Detalhe de um fornecedor: RNC/AQ do ano até o mês, ocorrências do mês e peças por PN × família."""
    info = resultado['_memoria'].get(chave)
    if info is None:
        return None
    item = next(i for i in resultado['itens'] if i['chave'] == chave)
    veiculos = resultado['veiculos']
    pecas = []
    for bom in info['pecas']:
        for familia, detail in sorted(bom['familias'].items()):
            vehicles = veiculos.get(familia, 0)
            pecas.append({'part_number': bom['part_number'], 'descricao': bom['descricao'], 'unidade': bom['unidade'],
                          'familia': familia, 'marca': base.FAMILIA_MARCA.get(familia, ''), 'versao': detail['versao'],
                          'qtd_veiculo': detail['qtd'], 'veiculos': vehicles, 'pecas': detail['qtd'] * vehicles,
                          'entra_idf': familia in FAMILIAS_CHERY})
    occurrences = Counter()
    for row in info['frequencia']:
        occurrences[row['rnc_aq']] += row['qtd_reclamada'] or 0
    rncs = [{'rnc_aq': r['rnc_aq'], 'id_app': r['id_app'], 'data': r['data'], 'categoria': r['categoria'],
             'status_idf': r['status_idf'], 'fornecedor': r['fornecedor'], 'part_number': r['part_number'],
             'part_name': r['part_name'], 'qtd_reclamada': r['qtd_reclamada'], 'no_mes': r['mes'] == resultado['mes'],
             'pecas_nc_mes': occurrences.get(r['rnc_aq'], 0)} for r in sorted(info['rncs'], key=lambda r: r['data'] or '', reverse=True)]
    celulas = [{'campo': campo, 'celula': f"{celula}", 'valor': _cell_value(item, campo)}
               for campo, celula in resultado['celulas'].items()]
    return {'item': item, 'rncs': rncs, 'pecas': pecas, 'frequencia': info['frequencia'], 'celulas': celulas,
            'certificacoes': info['certs']}


def _cell_value(item: dict, campo: str) -> Any:
    return {'pecas_produzidas': item['pecas_produzidas'], 'pecas_nc': item['pecas_nc'],
            'retorno_campo': item['retorno_campo'], 'irnc_nao_respondida': item['nr_ac'],
            'irnc_em_processo': item['ep_ac'], 'irnc_encerrada': item['enc_ac'], 'parada_linha': item['parada_linha'],
            'isg': item['isg']}[campo]


def filtrar(itens: list[dict], args) -> list[dict]:
    validacao = str(args.get('validacao') or '').upper()
    rnc = str(args.get('rnc') or '').upper()
    aq = str(args.get('aq') or '').upper()
    query = base.hkey(args.get('q') or '')
    out = []
    for item in itens:
        if validacao in ('PRONTO', 'VALIDAR') and item['validacao'] != validacao:
            continue
        if rnc == 'COM' and not item['rnc'] or rnc == 'SEM' and item['rnc']:
            continue
        if aq == 'COM' and not item['aq'] or aq == 'SEM' and item['aq']:
            continue
        if query and query not in base.hkey(item['nome']) and query not in base.hkey(item['arquivo']):
            continue
        out.append(item)
    return out
