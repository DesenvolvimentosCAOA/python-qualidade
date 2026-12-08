"""Auditoria veicular: consultas e gravações usadas pelas rotas (sem Flask, sem HTTP).

Recebem uma conexão SQLite aberta (row_factory = sqlite3.Row) e NÃO dão commit; a rota decide a transação.
Erros de regra levantam `RegraErro` (mensagem para o usuário)."""
from __future__ import annotations

import json
import re

from app.services.audit_veicular import regras, responsaveis
from app.services.audit_veicular.regras import RegraErro

FASES = ('PP1', 'PP2', 'PP3', 'SOP')
POR_PAGINA = 20
BARCODE_RE = re.compile(r'[^A-Z0-9-]')
MAX_TEXTO = 600
FECHADA = 'Auditoria fechada: somente consulta.'


def _linhas(cur) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]


def parametro(conn, chave: str, padrao=None):
    row = conn.execute('SELECT valor_num, valor_txt FROM parametro WHERE chave = ?', (chave,)).fetchone()
    if row is None:
        return padrao
    return row['valor_num'] if row['valor_num'] is not None else row['valor_txt']


def cadastros(conn) -> dict:
    """Listas usadas pelos formulários (modelos, cores, fases, departamentos, peças, tipos de defeito, escala de pontos)."""
    escala = [int(x) for x in str(parametro(conn, 'escala_score', '10,30,60,100')).split(',') if x.strip().isdigit()]
    return {
        'modelos': _linhas(conn.execute('SELECT codigo, nome_comercial, marca FROM modelo ORDER BY codigo')),
        'cores': _linhas(conn.execute('SELECT codigo, nome FROM cor ORDER BY codigo')),
        'fases': list(FASES),
        'departamentos': _linhas(conn.execute('SELECT codigo, nome, setor, estacao FROM departamento ORDER BY codigo')),
        'pecas': _linhas(conn.execute(
            'SELECT codigo, nome, regiao, grupo, zona, seq FROM peca_catalogo WHERE ativo = 1 ORDER BY ordem, codigo')),
        'tipos': _linhas(conn.execute('SELECT id, classe, nome FROM defeito_tipo WHERE ativo = 1 ORDER BY classe, ordem')),
        'escala_score': escala,
        'limiar_acao': parametro(conn, 'limiar_acao', regras.LIMIAR_PADRAO),
    }


# --------------------------------------------------------------------------- veículos e auditorias
def listar_auditorias(conn, *, pagina: int = 1, q: str = '', status: str = '') -> dict:
    pagina = max(1, int(pagina or 1))
    onde, params = [], []
    if status in ('ABERTA', 'FECHADA'):
        onde.append('status = ?')
        params.append(status)
    q = BARCODE_RE.sub('', str(q or '').upper())
    if q:
        onde.append('(barcode LIKE ? OR vin LIKE ?)')
        params += [f'%{q}%', f'%{q}%']
    clausula = ('WHERE ' + ' AND '.join(onde)) if onde else ''
    total = conn.execute(f'SELECT COUNT(*) FROM v_auditoria {clausula}', params).fetchone()[0]
    itens = _linhas(conn.execute(
        f'SELECT id, numero, veiculo_id, barcode, vin, modelo_codigo, nome_comercial, cor_codigo, fase, status, score, nota, '
        f'meta_score, qtd_defeitos, data_auditoria, fecha_em, reaberta, rascunhos FROM v_auditoria {clausula} '
        f'ORDER BY id DESC LIMIT ? OFFSET ?', [*params, POR_PAGINA, (pagina - 1) * POR_PAGINA]))
    abertas = conn.execute("SELECT COUNT(*) FROM v_auditoria WHERE status = 'ABERTA'").fetchone()[0]
    todas = conn.execute('SELECT COUNT(*) FROM v_auditoria').fetchone()[0]
    return {'items': itens, 'total': total, 'pagina': pagina, 'por_pagina': POR_PAGINA,
            'resumo': {'todas': todas, 'abertas': abertas, 'fechadas': todas - abertas}}


def abrir_veiculo(conn, dados: dict, por: str = '') -> dict:
    """Abre (se já existe) ou cadastra o veículo e sua auditoria única. Devolve {'veiculo_id', 'auditoria_id', 'novo'}."""
    codigo = BARCODE_RE.sub('', str(dados.get('barcode') or '').upper())
    if not codigo:
        raise RegraErro('Informe o BARCODE do veículo.')
    existente = conn.execute('SELECT id FROM veiculo WHERE barcode = ? OR vin = ?', (codigo, codigo)).fetchone()
    if existente:
        aud = conn.execute('SELECT id FROM auditoria WHERE veiculo_id = ? AND ativo = 1 ORDER BY id LIMIT 1', (existente['id'],)).fetchone()
        return {'veiculo_id': existente['id'], 'auditoria_id': aud['id'] if aud else None, 'novo': False}
    modelo = str(dados.get('modelo_codigo') or '').strip()
    if not conn.execute('SELECT 1 FROM modelo WHERE codigo = ?', (modelo,)).fetchone():
        raise RegraErro('Escolha o modelo do veículo.')
    cor = str(dados.get('cor_codigo') or '').strip() or None
    if cor and not conn.execute('SELECT 1 FROM cor WHERE codigo = ?', (cor,)).fetchone():
        raise RegraErro('Cor inválida.')
    fase = str(dados.get('fase') or 'SOP').strip().upper()
    if fase not in FASES:
        raise RegraErro('Fase inválida (PP1, PP2, PP3 ou SOP).')
    vin = BARCODE_RE.sub('', str(dados.get('vin') or '').upper()) or None
    if vin and len(vin) != 17:
        raise RegraErro('O VIN deve ter 17 caracteres.')
    cur = conn.execute(
        'INSERT INTO veiculo (barcode, vin, modelo_codigo, cor_codigo, fase, criado_em, criado_por) VALUES (?, ?, ?, ?, ?, ?, ?)',
        (codigo, vin, modelo, cor, fase, regras.agora_iso(), por))
    veiculo_id = int(cur.lastrowid)
    return {'veiculo_id': veiculo_id, 'auditoria_id': regras.criar_auditoria(conn, veiculo_id, por), 'novo': True}


def defeitos_ordenados(conn, campo: str, valor: int) -> list[dict]:
    """Defeitos de uma auditoria ou veículo (`campo`): primeiro os que atingem o limiar de ação (30 pts), depois os demais;
    em cada grupo, pelo n° da peça no catálogo (zona.seq). Sem peça no catálogo fica no fim do grupo."""
    return _linhas(conn.execute(
        f'SELECT d.* FROM v_defeito d LEFT JOIN peca_catalogo pc ON pc.codigo = d.peca_codigo WHERE d.{campo} = ? '
        'ORDER BY d.score >= ? DESC, pc.zona IS NULL, pc.zona, pc.seq, d.id',
        (valor, parametro(conn, 'limiar_acao', regras.LIMIAR_PADRAO))))


def detalhe_veiculo(conn, veiculo_id: int) -> dict | None:
    aud = conn.execute('SELECT * FROM v_auditoria WHERE veiculo_id = ? ORDER BY id LIMIT 1', (veiculo_id,)).fetchone()
    if aud is None:
        return None
    defeitos = defeitos_ordenados(conn, 'auditoria_id', aud['id'])
    acoes = {a['defeito_id']: a for a in _linhas(conn.execute(
        'SELECT id, defeito_id, status, setor, estacao, responsavel, qualidade_nome, prazo, atrasada FROM v_acao WHERE auditoria_id = ?', (aud['id'],)))}
    for d in defeitos:
        d['acao'] = acoes.get(d['id'])
    return {'auditoria': dict(aud), 'defeitos': defeitos, 'rascunhos': listar_rascunhos(conn, aud['id'])}


def _coordenada(valor):
    """Coordenada do ponto marcado no carro 3D (opcional); texto vazio vira None."""
    if valor in (None, ''):
        return None
    try:
        n = float(valor)
    except (TypeError, ValueError):
        raise RegraErro('Ponto marcado no carro inválido.') from None
    if n != n or abs(n) > 100:
        raise RegraErro('Ponto marcado no carro inválido.')
    return n


def _auditoria_aberta(conn, auditoria_id: int):
    row = conn.execute('SELECT id, status FROM auditoria WHERE id = ? AND ativo = 1', (auditoria_id,)).fetchone()
    if row is None:
        raise RegraErro('Auditoria não encontrada.')
    if row['status'] != 'ABERTA':
        raise RegraErro(FECHADA)
    return row


def _responsaveis_do_defeito(conn, dados: dict, departamento: str, usuarios: list[dict] | None) -> dict:
    """Turno (obrigatório, escolhido pelo auditor), responsável do setor (obrigatório se o grupo tem usuários) e da Qualidade (opcional)."""
    turno = str(dados.get('turno') or '').strip()
    if turno not in responsaveis.TURNOS:
        raise RegraErro('Escolha o turno em que o defeito foi encontrado.')
    saida = {'turno': turno, 'responsavel_matricula': None, 'responsavel_nome': None, 'qualidade_matricula': None, 'qualidade_nome': None}
    if usuarios is None:
        return saida
    opcoes = responsaveis.listas(conn, usuarios, departamento, turno)
    achado = lambda lista, mat: next((m for m in lista if str(m['matricula']) == str(mat)), None)  # noqa: E731
    setor = achado(opcoes['setor'], dados.get('responsavel_matricula'))
    if str(dados.get('responsavel_matricula') or '').strip() and setor is None:
        raise RegraErro('O responsável do setor precisa ser do setor ou da estação do departamento.')
    if setor is None and opcoes['setor']:
        raise RegraErro('Escolha o responsável do setor.')
    qualidade = achado(opcoes['qualidade'], dados.get('qualidade_matricula'))
    if str(dados.get('qualidade_matricula') or '').strip() and qualidade is None:
        raise RegraErro('O responsável da Qualidade precisa ser da Qualidade, da estação do departamento.')
    if setor:
        saida.update(responsavel_matricula=setor['matricula'], responsavel_nome=setor['nome'])
    if qualidade:
        saida.update(qualidade_matricula=qualidade['matricula'], qualidade_nome=qualidade['nome'])
    return saida


def adicionar_defeito(conn, auditoria_id: int, dados: dict, foto_caminho: str, por: str = '', usuarios: list[dict] | None = None) -> int:
    """Grava um defeito na auditoria aberta. `foto_caminho` (obrigatória) já foi salva pela rota.

    `usuarios` (cadastro do QAPP) valida os responsáveis; sem ele, só o turno é conferido."""
    _auditoria_aberta(conn, auditoria_id)
    if not foto_caminho:
        raise RegraErro('Todo defeito exige foto (envie a foto antes de salvar).')
    campos = _campos_defeito(conn, dados, usuarios)
    rascunho = None
    if str(dados.get('rascunho_id') or '').strip():
        rascunho = conn.execute("SELECT id FROM rascunho_defeito WHERE id = ? AND auditoria_id = ? AND status = 'PENDENTE'",
                                (dados.get('rascunho_id'), auditoria_id)).fetchone()
        if rascunho is None:
            raise RegraErro('O defeito falado não está mais pendente nesta auditoria.')
    campos.update(auditoria_id=auditoria_id, foto_caminho=foto_caminho, criado_em=regras.agora_iso(), criado_por=por,
                  **{f'ponto_{k}': _coordenada(dados.get(f'ponto_{k}')) for k in 'xyz'})
    cur = conn.execute(f"INSERT INTO defeito ({', '.join(campos)}) VALUES ({', '.join('?' for _ in campos)})", list(campos.values()))
    novo = int(cur.lastrowid)
    if rascunho is not None:
        conn.execute("UPDATE rascunho_defeito SET status = 'COMPLETO', defeito_id = ? WHERE id = ?", (novo, rascunho['id']))
    return novo


def editar_defeito(conn, defeito_id: int, dados: dict, foto_caminho: str = '', por: str = '', usuarios: list[dict] | None = None) -> None:
    """Altera um defeito de auditoria aberta. Sem foto nova, mantém a atual. Um ponto novo marcado no carro (ponto_x/y/z) substitui o
    anterior; trocar a peça sem marcar ponto novo apaga o ponto antigo (ele era da outra peça).

    Cada campo alterado fica no histórico (a foto anterior continua em disco)."""
    atual = conn.execute('SELECT * FROM defeito WHERE id = ? AND ativo = 1', (defeito_id,)).fetchone()
    if atual is None:
        raise RegraErro('Defeito não encontrado.')
    _auditoria_aberta(conn, atual['auditoria_id'])
    campos = _campos_defeito(conn, dados, usuarios)
    if foto_caminho:
        campos['foto_caminho'] = foto_caminho
    novo_ponto = {f'ponto_{k}': _coordenada(dados.get(f'ponto_{k}')) for k in 'xyz'}
    if all(v is not None for v in novo_ponto.values()):
        campos.update(novo_ponto)
    elif campos['peca_codigo'] != atual['peca_codigo']:
        campos.update(ponto_x=None, ponto_y=None, ponto_z=None)
    mudou = {c: v for c, v in campos.items() if v != atual[c]}
    if not mudou:
        return
    conn.execute(f"UPDATE defeito SET {', '.join(f'{c} = ?' for c in mudou)} WHERE id = ?", [*mudou.values(), defeito_id])
    for campo, valor in mudou.items():
        regras.registrar_historico(conn, 'defeito', defeito_id, 'alteração', campo=campo, antes=atual[campo], depois=valor, usuario=por)


def _campos_defeito(conn, dados: dict, usuarios: list[dict] | None) -> dict:
    """Confere o formulário do defeito e devolve as colunas a gravar."""
    peca = conn.execute('SELECT codigo, nome FROM peca_catalogo WHERE codigo = ? AND ativo = 1', (dados.get('peca_codigo'),)).fetchone()
    if peca is None:
        raise RegraErro('Escolha a peça.')
    tipo = conn.execute('SELECT id, classe, nome FROM defeito_tipo WHERE id = ? AND ativo = 1', (dados.get('tipo_id'),)).fetchone()
    if tipo is None:
        raise RegraErro('Escolha o tipo do defeito.')
    dep = conn.execute('SELECT codigo FROM departamento WHERE codigo = ?', (dados.get('departamento_codigo'),)).fetchone()
    if dep is None:
        raise RegraErro('Escolha o departamento responsável.')
    try:
        score = int(dados.get('score'))
    except (TypeError, ValueError):
        raise RegraErro('Informe a pontuação.') from None
    if score not in cadastros(conn)['escala_score']:
        raise RegraErro('Pontuação fora da escala cadastrada.')
    resp = _responsaveis_do_defeito(conn, dados, dep['codigo'], usuarios)
    descricao = str(dados.get('descricao') or '').strip() or tipo['nome']
    nota = str(dados.get('nota') or '').strip()[:MAX_TEXTO] or None
    if len(descricao) > MAX_TEXTO:
        raise RegraErro(f'A descrição aceita até {MAX_TEXTO} caracteres.')
    return {'peca': peca['nome'], 'peca_codigo': peca['codigo'], 'descricao': descricao, 'score': score,
            'departamento_codigo': dep['codigo'], 'nota': nota, 'classe': tipo['classe'], 'tipo_id': tipo['id'],
            'posicao': str(dados.get('posicao') or '').strip()[:80] or None, **resp}


def desativar_defeito(conn, defeito_id: int, por: str = '') -> None:
    """O sistema desativa em vez de apagar (como no original)."""
    row = conn.execute('SELECT d.auditoria_id FROM defeito d WHERE d.id = ? AND d.ativo = 1', (defeito_id,)).fetchone()
    if row is None:
        raise RegraErro('Defeito não encontrado.')
    _auditoria_aberta(conn, row['auditoria_id'])
    conn.execute('UPDATE defeito SET ativo = 0 WHERE id = ?', (defeito_id,))
    regras.registrar_historico(conn, 'defeito', defeito_id, 'alteração', campo='ativo', antes=1, depois=0, usuario=por)


# --------------------------------------------------------------------------- defeitos falados (rascunhos)
MAX_RASCUNHOS = 20


def listar_rascunhos(conn, auditoria_id: int) -> list[dict]:
    return _linhas(conn.execute(
        'SELECT id, texto, peca_codigo, classe, tipo_id, status, defeito_id, criado_em FROM rascunho_defeito WHERE auditoria_id = ? '
        "AND status IN ('PENDENTE', 'EXPIRADO') ORDER BY id", (auditoria_id,)))


def criar_rascunhos(conn, auditoria_id: int, itens: list, por: str = '') -> int:
    """Grava os defeitos falados para completar depois (só em auditoria aberta). Peça, classe e tipo reconhecidos são opcionais."""
    _auditoria_aberta(conn, auditoria_id)
    if not isinstance(itens, list) or not 0 < len(itens) <= MAX_RASCUNHOS:
        raise RegraErro(f'Grave de 1 a {MAX_RASCUNHOS} defeitos falados de uma vez.')
    pecas = {r[0] for r in conn.execute('SELECT codigo FROM peca_catalogo')}
    tipos = {r['id']: r['classe'] for r in conn.execute('SELECT id, classe FROM defeito_tipo')}
    for i in itens:
        texto = str((i or {}).get('texto') or '').strip()
        if not 0 < len(texto) <= MAX_TEXTO:
            raise RegraErro(f'O texto do defeito falado deve ter de 1 a {MAX_TEXTO} caracteres.')
        peca = i.get('peca_codigo') if i.get('peca_codigo') in pecas else None
        tipo_id = i.get('tipo_id') if i.get('tipo_id') in tipos else None
        conn.execute('INSERT INTO rascunho_defeito (auditoria_id, texto, peca_codigo, classe, tipo_id, criado_em, criado_por) VALUES (?, ?, ?, ?, ?, ?, ?)',
                     (auditoria_id, texto, peca, tipos.get(tipo_id), tipo_id, regras.agora_iso(), por))
    return len(itens)


def _rascunho_pendente(conn, rascunho_id: int):
    row = conn.execute('SELECT r.id, r.status, a.status AS auditoria FROM rascunho_defeito r JOIN auditoria a ON a.id = r.auditoria_id WHERE r.id = ?', (rascunho_id,)).fetchone()
    if row is None:
        raise RegraErro('Defeito falado não encontrado.')
    if row['auditoria'] != 'ABERTA' or row['status'] != 'PENDENTE':
        raise RegraErro(FECHADA)
    return row


def editar_rascunho(conn, rascunho_id: int, texto: str) -> None:
    _rascunho_pendente(conn, rascunho_id)
    texto = str(texto or '').strip()
    if not 0 < len(texto) <= MAX_TEXTO:
        raise RegraErro(f'O texto do defeito falado deve ter de 1 a {MAX_TEXTO} caracteres.')
    conn.execute('UPDATE rascunho_defeito SET texto = ? WHERE id = ?', (texto, rascunho_id))


def descartar_rascunho(conn, rascunho_id: int) -> None:
    _rascunho_pendente(conn, rascunho_id)
    conn.execute("UPDATE rascunho_defeito SET status = 'DESCARTADO' WHERE id = ?", (rascunho_id,))


# --------------------------------------------------------------------------- plano de ação
def ids_minhas(conn, setor, estacoes, matricula, *, so_abertas: bool = True) -> list[int]:
    """Ações do meu setor/estação (o do departamento do defeito) ou com a minha matrícula, da mais recente para a mais antiga."""
    onde = "WHERE status != 'CONCLUÍDA'" if so_abertas else ''
    return [r['id'] for r in conn.execute(f'SELECT id, setor, estacao, responsavel_matricula FROM v_acao {onde} ORDER BY id DESC')       # onde é fixo
            if (matricula and r['responsavel_matricula'] == matricula)
            or responsaveis.pertence(setor, estacoes, [(str(r['setor'] or '').strip(), str(r['estacao'] or '').strip())])]


def contar_abertas(conn, setor, estacoes, matricula) -> int:
    """Ações ainda não concluídas do meu setor/estação ou com o meu nome. Alimenta o sino."""
    return len(ids_minhas(conn, setor, estacoes, matricula))


def listar_acoes(conn, *, status: str = '', setor: str = '', q: str = '', apenas_atrasadas: bool = False,
                 para_mim: tuple[object, object, object] | None = None) -> dict:
    onde, params = [], []
    if para_mim is not None:
        ids = ids_minhas(conn, *para_mim)
        onde.append(f"id IN ({', '.join('?' for _ in ids)})" if ids else '0')
        params += ids
    if status == 'ATRASADA':
        onde.append('atrasada = 1')
    elif status in regras.STATUS_ACAO:
        onde.append('status = ? AND atrasada = 0')          # atrasada é um status à parte
        params.append(status)
    if setor:
        onde.append('setor = ?')
        params.append(setor)
    if apenas_atrasadas:
        onde.append('atrasada = 1')
    q = str(q or '').strip()
    if q:
        onde.append('(barcode LIKE ? OR peca_nome LIKE ? OR responsavel LIKE ? OR defeito_descricao LIKE ?)')
        params += [f'%{q}%'] * 4
    clausula = ('WHERE ' + ' AND '.join(onde)) if onde else ''
    itens = _linhas(conn.execute(
        f'SELECT * FROM v_acao {clausula} ORDER BY atrasada DESC, prazo, id DESC LIMIT 500', params))
    for a in itens:
        a['evidencia_arquivos'] = json.loads(a['evidencia_arquivos'] or '[]')
        a['progresso'] = {'ABERTA': 0, 'EM ANDAMENTO': 50, 'CONCLUÍDA': 100}.get(a['status'], 0)
    contagem = {s: 0 for s in regras.STATUS_ACAO}
    for s, n in conn.execute('SELECT status, COUNT(*) FROM v_acao WHERE atrasada = 0 GROUP BY status'):
        contagem[s] = n
    atrasadas = conn.execute('SELECT COUNT(*) FROM v_acao WHERE atrasada = 1').fetchone()[0]
    setores = [r[0] for r in conn.execute('SELECT DISTINCT setor FROM v_acao WHERE setor IS NOT NULL AND setor != ? ORDER BY 1', ('',))]
    return {'items': itens, 'resumo': {**contagem, 'atrasadas': atrasadas}, 'setores': setores}


def detalhe_acao(conn, acao_id: int) -> dict | None:
    row = conn.execute('SELECT * FROM v_acao WHERE id = ?', (acao_id,)).fetchone()
    if row is None:
        return None
    item = dict(row)
    item['evidencia_arquivos'] = json.loads(item['evidencia_arquivos'] or '[]')
    item['eventos'] = _linhas(conn.execute('SELECT tipo, de, para, comentario, usuario_nome, quando FROM acao_evento WHERE acao_id = ? ORDER BY id DESC', (acao_id,)))
    foto = conn.execute('SELECT foto_caminho, criado_em, turno FROM defeito WHERE id = ?', (item['defeito_id'],)).fetchone()
    item['foto_caminho'] = foto['foto_caminho'] if foto else None
    item['turno'] = (foto['turno'] or responsaveis.turno_de(foto['criado_em'])) if foto else ''      # escolhido ao lançar o defeito
    return item


def comentar_acao(conn, acao_id: int, texto: str, usuario: str, usuario_nome: str) -> None:
    texto = str(texto or '').strip()
    if not texto or len(texto) > 2000:
        raise RegraErro('Escreva um comentário de até 2000 caracteres.')
    if conn.execute('SELECT 1 FROM acao WHERE id = ?', (acao_id,)).fetchone() is None:
        raise RegraErro('Ação não encontrada.')
    conn.execute("INSERT INTO acao_evento (acao_id, tipo, comentario, usuario, usuario_nome, quando) VALUES (?, 'comentário', ?, ?, ?, ?)",
                 (acao_id, texto, usuario, usuario_nome, regras.agora_iso()))
