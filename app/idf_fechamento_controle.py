"""Nacionais › Fechamento IDF: controle do fechamento mensal (Fase 3).

Fluxo por mês (ano, mês):
- ABERTO: o pré-fechamento é calculado na hora a partir das Bases IDF, com os ajustes manuais ativos aplicados.
  Ajustes exigem justificativa e ficam auditados (quem, quando, valor calculado × valor ajustado); remover um ajuste
  também fica registrado.
- VALIDADO: "Validar" congela uma versão (itens, células, memória de cálculo, entradas usadas). Só é possível com
  todos os fornecedores PRONTO; pendências podem ser aceitas com justificativa (ajuste "aceite").
- PUBLICADO: o manifesto do executor VBA voltou com todas as células gravadas e relidas iguais ao comando.
- Reabrir exige motivo, volta para ABERTO e preserva as versões anteriores.

O QAPP não grava nas planilhas oficiais: gera o comando célula a célula (com checagem do cabeçalho do mês) e o
executor VBA (scripts/vba/IDF_QAPP_Executor.bas) aplica na estação do usuário, com snapshot antes.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from typing import Any

from app import idf_fechamento as fech
from app import idf_nacional as base
from app.db_sqlite import get_conn, get_schema_lock

ABERTO, VALIDADO, PUBLICADO = 'ABERTO', 'VALIDADO', 'PUBLICADO'
# Campos que vão para a planilha oficial e podem ser ajustados manualmente.
CAMPOS_AJUSTAVEIS = {
    'pecas_produzidas': 'Peças produzidas', 'pecas_nc': 'Peças com NC', 'retorno_campo': 'Retorno de campo',
    'nr_ac': 'IRNC Não respondida (AC)', 'ep_ac': 'IRNC Em processo (AC)', 'enc_ac': 'IRNC Encerrada (AC)',
    'parada_linha': 'Parada de linha/Recall', 'isg': 'ISG',
}
ACEITE = 'aceite'
# Campo do item → campo da célula (app/idf_fechamento.celulas_do_mes).
CELULA_DO_CAMPO = {
    'pecas_produzidas': 'pecas_produzidas', 'pecas_nc': 'pecas_nc', 'retorno_campo': 'retorno_campo',
    'nr_ac': 'irnc_nao_respondida', 'ep_ac': 'irnc_em_processo', 'enc_ac': 'irnc_encerrada',
    'parada_linha': 'parada_linha', 'isg': 'isg',
}
# Pendência resolvida por um ajuste do campo (as demais só com aceite justificado).
PENDENCIA_RESOLVIDA_POR = {'pecas': 'pecas_produzidas'}
MESES_ABREV = ('Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez')
COMANDO_COLUNAS = ('Ano', 'Mes', 'Versao', 'Fornecedor', 'Planilha', 'Caminho', 'Aba', 'Celula', 'Campo', 'Valor',
                   'Verificacao')
# Caminho = arquivo efetivamente gravado pelo executor; no "teste em cópia" ele difere do comando e não publica.
MANIFESTO_COLUNAS = ('Ano', 'Mes', 'Versao', 'Fornecedor', 'Planilha', 'Caminho', 'Aba', 'Celula', 'Valor_anterior',
                     'Valor_novo', 'Valor_relido', 'Status', 'Mensagem')
MIN_JUSTIFICATIVA = 10
VALUE_LIMIT = 1e12


class FechamentoErro(ValueError):
    """Erro de regra (mensagem para o usuário); status HTTP sugerido em .status."""

    def __init__(self, message: str, status: int = 400, detalhes: Any = None):
        super().__init__(message)
        self.status = status
        self.detalhes = detalhes


# ------------------------------------------------------------------------------------------------ schema

def ensure_tables() -> None:
    base.ensure_idf_tables()
    with get_schema_lock(base.BIND):
        conn = get_conn(base.BIND)
        try:
            conn.executescript('''
            CREATE TABLE IF NOT EXISTS idf_fechamento (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ano INTEGER NOT NULL, mes INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'ABERTO', versao_atual INTEGER, criado_em TEXT, criado_por TEXT,
                atualizado_em TEXT, UNIQUE (ano, mes));
            CREATE TABLE IF NOT EXISTS idf_fechamento_ajuste (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fechamento_id INTEGER NOT NULL, chave TEXT NOT NULL,
                campo TEXT NOT NULL, valor REAL, valor_calculado REAL, justificativa TEXT NOT NULL,
                criado_em TEXT, criado_por TEXT, removido_em TEXT, removido_por TEXT, motivo_remocao TEXT);
            CREATE INDEX IF NOT EXISTS ix_idf_fechamento_ajuste_ativo ON idf_fechamento_ajuste (fechamento_id, removido_em);
            CREATE TABLE IF NOT EXISTS idf_fechamento_versao (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fechamento_id INTEGER NOT NULL, numero INTEGER NOT NULL,
                validado_em TEXT, validado_por TEXT, regra_versao TEXT, entradas TEXT, avisos TEXT, observacao TEXT,
                reaberto_em TEXT, reaberto_por TEXT, motivo_reabertura TEXT,
                comando_gerado_em TEXT, comando_gerado_por TEXT, comando_sha256 TEXT,
                publicado_em TEXT, publicado_por TEXT, manifesto TEXT, UNIQUE (fechamento_id, numero));
            CREATE TABLE IF NOT EXISTS idf_fechamento_item (
                versao_id INTEGER NOT NULL, chave TEXT NOT NULL, nome TEXT, arquivo TEXT, caminho TEXT,
                dados TEXT NOT NULL, celulas TEXT NOT NULL, memoria TEXT, PRIMARY KEY (versao_id, chave));
            CREATE TABLE IF NOT EXISTS idf_fechamento_evento (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fechamento_id INTEGER NOT NULL, versao_id INTEGER,
                tipo TEXT NOT NULL, detalhe TEXT, em TEXT, por TEXT);
            CREATE INDEX IF NOT EXISTS ix_idf_fechamento_evento ON idf_fechamento_evento (fechamento_id, id);
            ''')
            conn.commit()
        finally:
            conn.close()


def _header(conn, ano: int, mes: int, create: bool = False, user: str = '', now: str = '') -> dict | None:
    row = conn.execute('SELECT * FROM idf_fechamento WHERE ano = ? AND mes = ?', (ano, mes)).fetchone()
    if row or not create:
        return dict(row) if row else None
    conn.execute('''INSERT INTO idf_fechamento (ano, mes, status, criado_em, criado_por, atualizado_em)
                    VALUES (?, ?, 'ABERTO', ?, ?, ?)''', (ano, mes, now, user, now))
    return dict(conn.execute('SELECT * FROM idf_fechamento WHERE ano = ? AND mes = ?', (ano, mes)).fetchone())


def _event(conn, fechamento_id: int, tipo: str, detalhe: Any, user: str, now: str, versao_id: int | None = None) -> None:
    conn.execute('INSERT INTO idf_fechamento_evento (fechamento_id, versao_id, tipo, detalhe, em, por) VALUES (?,?,?,?,?,?)',
                 (fechamento_id, versao_id, tipo, json.dumps(detalhe, ensure_ascii=False, default=str), now, user))


def _active_adjustments(conn, fechamento_id: int | None) -> list[dict]:
    if not fechamento_id:
        return []
    return [dict(row) for row in conn.execute(
        '''SELECT id, chave, campo, valor, valor_calculado, justificativa, criado_em, criado_por
           FROM idf_fechamento_ajuste WHERE fechamento_id = ? AND removido_em IS NULL ORDER BY id''', (fechamento_id,))]


# ------------------------------------------------------------------------------------------- ajustes

def aplicar_ajustes(resultado: dict, ajustes: list[dict]) -> dict:
    """Aplica os ajustes ativos sobre o cálculo (altera os itens do resultado e devolve o próprio resultado)."""
    by_key: dict[str, dict[str, dict]] = {}
    for ajuste in ajustes:
        by_key.setdefault(ajuste['chave'], {})[ajuste['campo']] = ajuste
    for item in resultado['itens']:
        item['ajustes'] = {}
        item['calculado'] = {campo: item.get(campo) for campo in CAMPOS_AJUSTAVEIS}
        mine = by_key.get(item['chave'], {})
        for campo, ajuste in mine.items():
            if campo in CAMPOS_AJUSTAVEIS:
                item[campo] = ajuste['valor']
            item['ajustes'][campo] = {key: ajuste[key] for key in ('id', 'valor', 'valor_calculado', 'justificativa',
                                                                  'criado_em', 'criado_por')}
        if mine:
            if 'isg' in mine:
                item['isg_origem'] = 'ajuste'
            item['total_ano'] = int((item['nr_ac'] or 0) + (item['ep_ac'] or 0) + (item['enc_ac'] or 0))
            item['iq'] = fech.iq_percent(item['pecas_produzidas'], item['pecas_nc'] or 0, item['retorno_campo'] or 0)
            item['irnc'] = fech.irnc_percent(int(item['nr_ac'] or 0), int(item['ep_ac'] or 0), int(item['enc_ac'] or 0),
                                             int(item['parada_linha'] or 0))
        remaining, codes, accepted = [], [], []
        for codigo, texto in zip(item.get('pendencia_codigos') or [], item['pendencias']):
            resolver = PENDENCIA_RESOLVIDA_POR.get(codigo)
            if resolver and resolver in mine:
                continue
            if ACEITE in mine:
                accepted.append(texto)
                continue
            remaining.append(texto)
            codes.append(codigo)
        item['pendencias'], item['pendencia_codigos'], item['pendencias_aceitas'] = remaining, codes, accepted
        item['validacao'] = 'VALIDAR' if remaining else 'PRONTO'
    itens = resultado['itens']
    resultado['resumo'].update(prontos=sum(1 for i in itens if i['validacao'] == 'PRONTO'),
                               validar=sum(1 for i in itens if i['validacao'] == 'VALIDAR'),
                               ajustados=sum(1 for i in itens if i['ajustes']))
    return resultado


def _parse_value(campo: str, raw: Any) -> float:
    value = base.parse_number(raw)
    if value is None or math.isnan(value) or math.isinf(value):
        raise FechamentoErro('Informe um valor numérico.')
    if value < 0 or value > VALUE_LIMIT:
        raise FechamentoErro('Valor fora do intervalo permitido.')
    if campo in ('nr_ac', 'ep_ac', 'enc_ac', 'parada_linha') and not float(value).is_integer():
        raise FechamentoErro('Contagens de RNC e parada de linha devem ser números inteiros.')
    if campo == 'isg' and value > 100:
        raise FechamentoErro('ISG deve estar entre 0 e 100.')
    return float(value)


def salvar_ajuste(ano: int, mes: int, chave: str, campo: str, valor: Any, justificativa: str, user: str, now: str) -> None:
    justificativa = base.text(justificativa)
    if campo not in CAMPOS_AJUSTAVEIS and campo != ACEITE:
        raise FechamentoErro('Campo não pode ser ajustado.')
    if len(justificativa) < MIN_JUSTIFICATIVA:
        raise FechamentoErro(f'Justificativa obrigatória (mínimo {MIN_JUSTIFICATIVA} caracteres).')
    parsed = None if campo == ACEITE else _parse_value(campo, valor)
    ensure_tables()
    resultado = fech.calcular(ano, mes)
    item = next((i for i in resultado['itens'] if i['chave'] == chave), None)
    if item is None:
        raise FechamentoErro('Fornecedor não está na carteira.', 404)
    if campo == ACEITE and not item['pendencias']:
        raise FechamentoErro('Fornecedor sem pendências para aceitar.')
    calculado = item.get(campo) if campo != ACEITE else None
    conn = get_conn(base.BIND)
    try:
        conn.execute('BEGIN IMMEDIATE')
        header = _header(conn, ano, mes, create=True, user=user, now=now)
        if header['status'] != ABERTO:
            raise FechamentoErro('Fechamento validado: reabra o mês para ajustar.', 409)
        conn.execute('''UPDATE idf_fechamento_ajuste SET removido_em = ?, removido_por = ?, motivo_remocao = 'substituído'
                        WHERE fechamento_id = ? AND chave = ? AND campo = ? AND removido_em IS NULL''',
                     (now, user, header['id'], chave, campo))
        conn.execute('''INSERT INTO idf_fechamento_ajuste (fechamento_id, chave, campo, valor, valor_calculado, justificativa,
                            criado_em, criado_por) VALUES (?,?,?,?,?,?,?,?)''',
                     (header['id'], chave, campo, parsed, calculado, justificativa, now, user))
        _event(conn, header['id'], 'ajuste', {'chave': chave, 'campo': campo, 'valor': parsed, 'calculado': calculado,
                                              'justificativa': justificativa}, user, now)
        conn.execute('UPDATE idf_fechamento SET atualizado_em = ? WHERE id = ?', (now, header['id']))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def remover_ajuste(ano: int, mes: int, ajuste_id: int, motivo: str, user: str, now: str) -> None:
    ensure_tables()
    conn = get_conn(base.BIND)
    try:
        conn.execute('BEGIN IMMEDIATE')
        header = _header(conn, ano, mes)
        if not header:
            raise FechamentoErro('Fechamento não encontrado.', 404)
        if header['status'] != ABERTO:
            raise FechamentoErro('Fechamento validado: reabra o mês para alterar ajustes.', 409)
        row = conn.execute('''SELECT * FROM idf_fechamento_ajuste WHERE id = ? AND fechamento_id = ?
                              AND removido_em IS NULL''', (ajuste_id, header['id'])).fetchone()
        if not row:
            raise FechamentoErro('Ajuste não encontrado.', 404)
        conn.execute('UPDATE idf_fechamento_ajuste SET removido_em = ?, removido_por = ?, motivo_remocao = ? WHERE id = ?',
                     (now, user, base.text(motivo) or 'removido', ajuste_id))
        _event(conn, header['id'], 'ajuste_removido', {'chave': row['chave'], 'campo': row['campo'], 'valor': row['valor']},
               user, now)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ------------------------------------------------------------------------------------- estado do mês

def _celulas(resultado: dict, item: dict) -> list[dict]:
    cells = resultado['celulas']
    out = []
    for campo, cell_field in CELULA_DO_CAMPO.items():
        aba, celula = cells[cell_field].split('!')
        out.append({'campo': campo, 'rotulo': CAMPOS_AJUSTAVEIS[campo], 'aba': aba, 'celula': celula,
                    'valor': item.get(campo), 'calculado': item['calculado'].get(campo),
                    'ajustado': campo in item['ajustes']})
    return out


def _versions(conn, fechamento_id: int) -> list[dict]:
    return [{key: row[key] for key in ('id', 'numero', 'validado_em', 'validado_por', 'regra_versao', 'reaberto_em',
                                       'reaberto_por', 'motivo_reabertura', 'comando_gerado_em', 'comando_gerado_por',
                                       'publicado_em', 'publicado_por')}
            for row in conn.execute('SELECT * FROM idf_fechamento_versao WHERE fechamento_id = ? ORDER BY numero DESC',
                                    (fechamento_id,))]


def _events(conn, fechamento_id: int) -> list[dict]:
    return [{'tipo': row['tipo'], 'detalhe': json.loads(row['detalhe'] or 'null'), 'em': row['em'], 'por': row['por'],
             'versao_id': row['versao_id']}
            for row in conn.execute('SELECT * FROM idf_fechamento_evento WHERE fechamento_id = ? ORDER BY id DESC LIMIT 200',
                                    (fechamento_id,))]


def estado(ano: int, mes: int) -> dict:
    """Situação do mês: itens (ao vivo com ajustes, ou da versão congelada), versões e eventos."""
    ensure_tables()
    conn = get_conn(base.BIND)
    try:
        header = _header(conn, ano, mes)
        ajustes = _active_adjustments(conn, header and header['id'])
        versions = _versions(conn, header['id']) if header else []
        events = _events(conn, header['id']) if header else []
        frozen = None
        if header and header['status'] in (VALIDADO, PUBLICADO):
            version = conn.execute('SELECT * FROM idf_fechamento_versao WHERE fechamento_id = ? AND numero = ?',
                                   (header['id'], header['versao_atual'])).fetchone()
            rows = conn.execute('SELECT * FROM idf_fechamento_item WHERE versao_id = ? ORDER BY nome COLLATE NOCASE',
                                (version['id'],)).fetchall()
            frozen = {'versao': dict(version), 'itens': [json.loads(row['dados']) for row in rows],
                      'celulas': {row['chave']: json.loads(row['celulas']) for row in rows},
                      'memoria': {row['chave']: json.loads(row['memoria'] or 'null') for row in rows}}
    finally:
        conn.close()
    live = aplicar_ajustes(fech.calcular(ano, mes), ajustes)
    status = header['status'] if header else ABERTO
    info = {'status': status, 'versao_atual': header['versao_atual'] if header else None, 'versoes': versions,
            'eventos': events, 'ajustes_ativos': len(ajustes)}
    if frozen:
        version = frozen['versao']
        entradas = json.loads(version['entradas'] or '{}')
        live_cells = {item['chave']: _celulas(live, item) for item in live['itens']}
        divergencias = []
        for chave, cells in frozen['celulas'].items():
            current = {c['campo']: c['valor'] for c in live_cells.get(chave, [])}
            for cell in cells:
                if not _same(cell['valor'], current.get(cell['campo'])):
                    divergencias.append({'chave': chave, 'campo': cell['campo'], 'congelado': cell['valor'],
                                         'atual': current.get(cell['campo'])})
        resultado = {key: value for key, value in live.items() if key != '_memoria'}
        resultado.update(itens=frozen['itens'], avisos=json.loads(version['avisos'] or '[]'),
                         veiculos=entradas.get('veiculos', resultado['veiculos']),
                         veiculos_chery=entradas.get('veiculos_chery', resultado['veiculos_chery']),
                         ultima_producao=entradas.get('ultima_producao'), bom_versao=entradas.get('bom_versao'),
                         regra_versao=version['regra_versao'])
        resultado['resumo'] = _resumo(frozen['itens'])
        info.update(versao=version['numero'], validado_em=version['validado_em'], validado_por=version['validado_por'],
                    publicado_em=version['publicado_em'], publicado_por=version['publicado_por'],
                    comando_gerado_em=version['comando_gerado_em'], divergencias=divergencias)
        return {'fechamento': info, 'resultado': resultado, '_celulas': frozen['celulas'], '_memoria': frozen['memoria']}
    info['divergencias'] = []
    return {'fechamento': info, 'resultado': live, '_celulas': None, '_memoria': None, '_live': live}


def _resumo(itens: list[dict]) -> dict:
    return {'fornecedores': len(itens), 'prontos': sum(1 for i in itens if i['validacao'] == 'PRONTO'),
            'validar': sum(1 for i in itens if i['validacao'] == 'VALIDAR'),
            'com_rnc': sum(1 for i in itens if i['rnc']), 'com_aq': sum(1 for i in itens if i['aq']),
            'isg_pratica': sum(1 for i in itens if i.get('isg_origem') == 'pratica'),
            'ajustados': sum(1 for i in itens if i.get('ajustes'))}


def _same(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)))


def detalhe(state: dict, chave: str) -> dict | None:
    """Detalhe do fornecedor: memória congelada (validado) ou atual (aberto), com células e ajustes."""
    resultado = state['resultado']
    item = next((i for i in resultado['itens'] if i['chave'] == chave), None)
    if item is None:
        return None
    if state['_memoria'] is not None:
        memoria = state['_memoria'].get(chave) or {}
        celulas = state['_celulas'].get(chave) or []
    else:
        live = state['_live']
        memoria = fech.memoria(live, chave)
        celulas = _celulas(live, item)
    return {'item': item, 'rncs': memoria.get('rncs', []), 'pecas': memoria.get('pecas', []),
            'frequencia': memoria.get('frequencia', []), 'celulas': celulas}


# ------------------------------------------------------------------------------------ validar / reabrir

def validar(ano: int, mes: int, observacao: str, user: str, now: str) -> dict:
    ensure_tables()
    conn = get_conn(base.BIND)
    try:
        header = _header(conn, ano, mes)
        ajustes = _active_adjustments(conn, header and header['id'])
    finally:
        conn.close()
    if header and header['status'] != ABERTO:
        raise FechamentoErro('O mês já está validado. Reabra para validar uma nova versão.', 409)
    resultado = aplicar_ajustes(fech.calcular(ano, mes), ajustes)
    pending = [{'fornecedor': i['nome'], 'pendencias': i['pendencias']} for i in resultado['itens'] if i['pendencias']]
    if pending:
        raise FechamentoErro(f'{len(pending)} fornecedor(es) ainda com pendências. Resolva ou aceite com justificativa.',
                             409, pending)
    if not resultado['itens']:
        raise FechamentoErro('Carteira vazia: importe a LISTA_IDF.', 409)
    missing = [i['nome'] for i in resultado['itens'] if not i['caminho']]
    if missing:
        raise FechamentoErro('Fornecedores sem caminho da planilha oficial: ' + ', '.join(missing), 409)
    conn = get_conn(base.BIND)
    try:
        conn.execute('BEGIN IMMEDIATE')
        header = _header(conn, ano, mes, create=True, user=user, now=now)
        if header['status'] != ABERTO:  # outra validação concorrente venceu
            raise FechamentoErro('O mês já está validado.', 409)
        numero = (conn.execute('SELECT MAX(numero) FROM idf_fechamento_versao WHERE fechamento_id = ?',
                               (header['id'],)).fetchone()[0] or 0) + 1
        lotes = {row[0]: row[1] for row in conn.execute(
            "SELECT base, MAX(id) FROM idf_import_lote WHERE status = 'ok' GROUP BY base")}
        entradas = {'veiculos': resultado['veiculos'], 'veiculos_chery': resultado['veiculos_chery'],
                    'ultima_producao': resultado['ultima_producao'], 'bom_versao': resultado['bom_versao'],
                    'lotes': lotes, 'ajustes': ajustes}
        version_id = conn.execute(
            '''INSERT INTO idf_fechamento_versao (fechamento_id, numero, validado_em, validado_por, regra_versao, entradas,
                   avisos, observacao) VALUES (?,?,?,?,?,?,?,?)''',
            (header['id'], numero, now, user, resultado['regra_versao'], json.dumps(entradas, ensure_ascii=False, default=str),
             json.dumps(resultado['avisos'], ensure_ascii=False), base.text(observacao))).lastrowid
        for item in resultado['itens']:
            conn.execute('''INSERT INTO idf_fechamento_item (versao_id, chave, nome, arquivo, caminho, dados, celulas, memoria)
                            VALUES (?,?,?,?,?,?,?,?)''',
                         (version_id, item['chave'], item['nome'], item['arquivo'], item['caminho'],
                          json.dumps(item, ensure_ascii=False, default=str),
                          json.dumps(_celulas(resultado, item), ensure_ascii=False, default=str),
                          json.dumps(fech.memoria(resultado, item['chave']), ensure_ascii=False, default=str)))
        conn.execute('UPDATE idf_fechamento SET status = ?, versao_atual = ?, atualizado_em = ? WHERE id = ?',
                     (VALIDADO, numero, now, header['id']))
        _event(conn, header['id'], 'validado', {'versao': numero, 'fornecedores': len(resultado['itens']),
                                                'ajustes': len(ajustes), 'observacao': base.text(observacao)},
               user, now, version_id)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {'versao': numero}


def reabrir(ano: int, mes: int, motivo: str, user: str, now: str) -> None:
    motivo = base.text(motivo)
    if len(motivo) < MIN_JUSTIFICATIVA:
        raise FechamentoErro(f'Motivo obrigatório (mínimo {MIN_JUSTIFICATIVA} caracteres).')
    ensure_tables()
    conn = get_conn(base.BIND)
    try:
        conn.execute('BEGIN IMMEDIATE')
        header = _header(conn, ano, mes)
        if not header or header['status'] == ABERTO:
            raise FechamentoErro('O mês não está validado.', 409)
        version = conn.execute('SELECT id FROM idf_fechamento_versao WHERE fechamento_id = ? AND numero = ?',
                               (header['id'], header['versao_atual'])).fetchone()
        conn.execute('''UPDATE idf_fechamento_versao SET reaberto_em = ?, reaberto_por = ?, motivo_reabertura = ?
                        WHERE id = ?''', (now, user, motivo, version['id']))
        conn.execute('UPDATE idf_fechamento SET status = ?, atualizado_em = ? WHERE id = ?', (ABERTO, now, header['id']))
        _event(conn, header['id'], 'reaberto', {'versao': header['versao_atual'], 'status_anterior': header['status'],
                                                'motivo': motivo}, user, now, version['id'])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# --------------------------------------------------------------------------------- comando e manifesto

def _number_text(value: Any) -> str:
    """Número com ponto decimal e sem notação científica (o VBA lê com Val())."""
    text_value = f'{float(value):.6f}'.rstrip('0').rstrip('.')
    return text_value or '0'


def _current_version(conn, ano: int, mes: int) -> tuple[dict, dict]:
    header = _header(conn, ano, mes)
    if not header or header['status'] not in (VALIDADO, PUBLICADO):
        raise FechamentoErro('Valide o mês antes de gerar o comando.', 409)
    version = conn.execute('SELECT * FROM idf_fechamento_versao WHERE fechamento_id = ? AND numero = ?',
                           (header['id'], header['versao_atual'])).fetchone()
    return header, dict(version)


def comando_linhas(conn, ano: int, mes: int) -> tuple[dict, dict, list[list[str]]]:
    header, version = _current_version(conn, ano, mes)
    abrev = MESES_ABREV[mes - 1]
    rows = []
    for item in conn.execute('SELECT * FROM idf_fechamento_item WHERE versao_id = ? ORDER BY nome COLLATE NOCASE',
                             (version['id'],)):
        for cell in json.loads(item['celulas']):
            if cell['valor'] is None:
                raise FechamentoErro(f'{item["nome"]}: {cell["rotulo"]} sem valor.', 409)
            rows.append([str(ano), str(mes), str(version['numero']), item['nome'], item['arquivo'], item['caminho'],
                         cell['aba'], cell['celula'], cell['campo'], _number_text(cell['valor']),
                         _verificacao(cell['aba'], cell['celula'], mes, abrev)])
    return header, version, rows


def _verificacao(aba: str, celula: str, mes: int, abrev: str) -> str:
    """Célula do cabeçalho que precisa conter o mês: impede gravar em layout diferente do esperado."""
    from openpyxl.utils import get_column_letter
    if aba == 'IQ':
        return f'IQ!{get_column_letter(3 + mes - 1)}3={abrev}'
    if aba == 'IRNC':
        return f'IRNC!{get_column_letter(3 + 3 * (mes - 1))}3={abrev}'
    if aba == 'ISG':
        return f'ISG!{get_column_letter(2 + mes - 1)}2={abrev}'
    raise FechamentoErro(f'Aba sem verificação: {aba}')


def gerar_comando(ano: int, mes: int, user: str, now: str) -> tuple[bytes, str]:
    ensure_tables()
    conn = get_conn(base.BIND)
    try:
        conn.execute('BEGIN IMMEDIATE')
        header, version, rows = comando_linhas(conn, ano, mes)
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=';', lineterminator='\r\n', quoting=csv.QUOTE_ALL)
        writer.writerow(COMANDO_COLUNAS)
        writer.writerows(rows)
        content = ('﻿' + buffer.getvalue()).encode('utf-8')
        digest = hashlib.sha256(content).hexdigest()
        conn.execute('''UPDATE idf_fechamento_versao SET comando_gerado_em = ?, comando_gerado_por = ?, comando_sha256 = ?
                        WHERE id = ?''', (now, user, digest, version['id']))
        _event(conn, header['id'], 'comando_gerado', {'versao': version['numero'], 'celulas': len(rows), 'sha256': digest},
               user, now, version['id'])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    filename = f'IDF_QAPP_COMANDO_{ano}_{mes:02d}_v{version["numero"]}.csv'
    return content, filename


def _path_key(value: str) -> str:
    return str(value or '').strip().replace('/', '\\').rstrip('\\').casefold()


def registrar_manifesto(ano: int, mes: int, content: bytes, user: str, now: str) -> dict:
    """Confere o manifesto do executor VBA contra a versão congelada; tudo OK → PUBLICADO."""
    ensure_tables()
    try:
        rows = list(csv.DictReader(io.StringIO(base.decode_bytes(content)), delimiter=';'))
    except Exception as exc:
        raise FechamentoErro(f'Manifesto ilegível: {exc}')
    if not rows or not set(MANIFESTO_COLUNAS) <= set(rows[0].keys()):
        raise FechamentoErro('Arquivo não é um manifesto do executor IDF QAPP (colunas esperadas: '
                             + ', '.join(MANIFESTO_COLUNAS) + ').')
    conn = get_conn(base.BIND)
    try:
        conn.execute('BEGIN IMMEDIATE')
        header, version, expected = comando_linhas(conn, ano, mes)
        if header['status'] == PUBLICADO:
            raise FechamentoErro('Versão já publicada.', 409)
        by_cell = {}
        for row in rows:
            key = (base.hkey(row['Planilha']), row['Aba'].strip().upper(), row['Celula'].strip().upper())
            by_cell[key] = row
        problemas = []
        simulacao = False
        for exp in expected:
            key = (base.hkey(exp[4]), exp[6].upper(), exp[7].upper())
            row = by_cell.get(key)
            label = f'{exp[3]} {exp[6]}!{exp[7]}'
            if row is None:
                problemas.append(f'{label}: ausente no manifesto.')
                continue
            if (row['Ano'].strip(), row['Mes'].strip(), row['Versao'].strip()) != (exp[0], exp[1], exp[2]):
                problemas.append(f'{label}: manifesto de outro mês/versão ({row["Mes"]}/{row["Ano"]} v{row["Versao"]}).')
                continue
            if _path_key(row['Caminho']) != _path_key(exp[5]):
                problemas.append(f'{label}: gravado em {row["Caminho"].strip()} (teste em cópia?), não na planilha oficial.')
                continue
            status = row['Status'].strip().upper()
            if status == 'SIMULADO':
                simulacao = True
                continue
            if status != 'OK':
                problemas.append(f'{label}: {status} {row.get("Mensagem", "").strip()}'.strip())
                continue
            relido = base.parse_number(row['Valor_relido'])
            if relido is None or not _same(float(exp[9]), relido):
                problemas.append(f'{label}: relido {row["Valor_relido"]} ≠ comando {exp[9]}.')
        if simulacao and not problemas:
            problemas.append('Manifesto de SIMULAÇÃO: nada foi gravado. Envie o manifesto da aplicação.')
        result = {'celulas': len(expected), 'problemas': problemas[:200], 'total_problemas': len(problemas)}
        if problemas:
            _event(conn, header['id'], 'manifesto_recusado', {'versao': version['numero'], 'problemas': len(problemas)},
                   user, now, version['id'])
            conn.commit()
            result['publicado'] = False
            return result
        conn.execute('''UPDATE idf_fechamento_versao SET publicado_em = ?, publicado_por = ?, manifesto = ? WHERE id = ?''',
                     (now, user, json.dumps(rows, ensure_ascii=False), version['id']))
        conn.execute('UPDATE idf_fechamento SET status = ?, atualizado_em = ? WHERE id = ?', (PUBLICADO, now, header['id']))
        _event(conn, header['id'], 'publicado', {'versao': version['numero'], 'celulas': len(expected)}, user, now,
               version['id'])
        conn.commit()
        result['publicado'] = True
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
