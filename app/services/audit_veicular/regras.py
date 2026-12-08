"""Regras da Auditoria veicular que no AUDIT_FINAL eram gatilhos do PostgreSQL (sem Flask, sem HTTP).

Todas recebem uma conexão SQLite aberta (com `row_factory = sqlite3.Row`) e NÃO dão commit: quem chama decide a transação.
Datas e horas em texto ISO no horário de Brasília (`app.timezone_utils`)."""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, time, timedelta

from app.services.audit_veicular import responsaveis
from app.timezone_utils import BRASILIA_TZ, brasilia_now

LIMIAR_PADRAO = 30
PRAZO_ACAO_DIAS = 5
STATUS_ACAO = ('ABERTA', 'EM ANDAMENTO', 'CONCLUÍDA')


class RegraErro(ValueError):
    """Regra de negócio violada; a mensagem é mostrada ao usuário."""


def agora_iso() -> str:
    return brasilia_now().strftime('%Y-%m-%dT%H:%M:%S')


def _parse(valor: str | None) -> datetime | None:
    if not valor:
        return None
    return datetime.fromisoformat(str(valor)[:19]).replace(tzinfo=BRASILIA_TZ)


# --------------------------------------------------------------------------- histórico
def registrar_historico(conn, tabela: str, registro_id, operacao: str, *, campo: str | None = None,
                        antes=None, depois=None, usuario: str = '', usuario_nome: str = '') -> None:
    conn.execute(
        'INSERT INTO historico_alteracao (tabela, registro_id, operacao, campo, antes, depois, usuario, usuario_nome, quando) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (tabela, str(registro_id), operacao, campo, None if antes is None else str(antes),
         None if depois is None else str(depois), usuario, usuario_nome, agora_iso()),
    )


# --------------------------------------------------------------------------- ciclo da auditoria
def proxima_quinta(momento: datetime) -> datetime:
    """16h (Brasília) da quinta-feira seguinte; se `momento` já é quinta, a da semana seguinte."""
    dia = momento.astimezone(BRASILIA_TZ).date()
    falta = 7 if dia.isoweekday() == 4 else (4 - dia.isoweekday()) % 7
    return datetime.combine(dia + timedelta(days=falta), time(16, 0), tzinfo=BRASILIA_TZ)


def criar_auditoria(conn, veiculo_id: int, por: str = '') -> int:
    agora = brasilia_now()
    cur = conn.execute(
        'INSERT INTO auditoria (veiculo_id, data_auditoria, status, fecha_em, criado_em, criado_por) VALUES (?, ?, ?, ?, ?, ?)',
        (veiculo_id, agora.date().isoformat(), 'ABERTA', proxima_quinta(agora).strftime('%Y-%m-%dT%H:%M:%S'),
         agora_iso(), por),
    )
    return int(cur.lastrowid)


def _limiar(conn) -> float:
    row = conn.execute("SELECT valor_num FROM parametro WHERE chave = 'limiar_acao'").fetchone()
    return float(row['valor_num']) if row and row['valor_num'] is not None else LIMIAR_PADRAO


def _prazo_inicial(criado_em: str) -> str:
    return ((_parse(criado_em) or brasilia_now()).date() + timedelta(days=PRAZO_ACAO_DIAS)).isoformat()


def abrir_acao(conn, defeito_id: int, comentario: str, sugerir=None) -> int:
    """`sugerir(departamento_codigo, turno)` (opcional) devolve {'nome', 'matricula'} do responsável sugerido para o setor/estação
    do departamento do defeito, ou None."""
    criado = agora_iso()
    d = conn.execute('SELECT departamento_codigo, turno, responsavel_matricula, responsavel_nome, qualidade_matricula, qualidade_nome, criado_em '
                     'FROM defeito WHERE id = ?', (defeito_id,)).fetchone()
    if d is not None and d['responsavel_matricula']:                                # escolhido pelo auditor ao lançar o defeito
        resp = {'matricula': d['responsavel_matricula'], 'nome': d['responsavel_nome']}
    else:                                                                           # defeito sem responsável (setor sem usuários): sugere
        turno = (d['turno'] or responsaveis.turno_de(d['criado_em'])) if d else ''
        resp = (sugerir(d['departamento_codigo'], turno) if sugerir and d else None) or {}
    cur = conn.execute(
        'INSERT INTO acao (defeito_id, responsavel, responsavel_matricula, qualidade_matricula, qualidade_nome, prazo, criado_em) '
        'VALUES (?, ?, ?, ?, ?, ?, ?)',
        (defeito_id, resp.get('nome'), resp.get('matricula'), d['qualidade_matricula'] if d else None,
         d['qualidade_nome'] if d else None, _prazo_inicial(criado), criado),
    )
    acao_id = int(cur.lastrowid)
    conn.execute(
        "INSERT INTO acao_evento (acao_id, tipo, para, comentario, quando) VALUES (?, 'abertura', 'ABERTA', ?, ?)",
        (acao_id, comentario, criado),
    )
    return acao_id


def _abrir_acoes_pendentes(conn, auditoria_id: int, sugerir=None) -> int:
    limiar = _limiar(conn)
    criadas = 0
    for d in conn.execute(
        'SELECT f.id, f.score FROM defeito f WHERE f.auditoria_id = ? AND f.ativo = 1 AND f.score >= ? '
        'AND NOT EXISTS (SELECT 1 FROM acao a WHERE a.defeito_id = f.id)', (auditoria_id, limiar),
    ).fetchall():
        abrir_acao(conn, d['id'],
                   f"Aberta ao fechar a auditoria, pelo defeito de {d['score']} pontos", sugerir)
        criadas += 1
    return criadas


def fechar_auditoria(conn, auditoria_id: int, *, automatico: bool = False, sugerir=None) -> int:
    """Fecha a auditoria. Devolve quantas ações nasceram (auditoria reaberta e fechada de novo não cria ações novas)."""
    row = conn.execute('SELECT status, reaberta FROM auditoria WHERE id = ? AND ativo = 1', (auditoria_id,)).fetchone()
    if row is None:
        raise RegraErro('Auditoria não encontrada.')
    if row['status'] != 'ABERTA':
        raise RegraErro('A auditoria já está fechada.')
    if not automatico and conn.execute(
            "SELECT 1 FROM rascunho_defeito WHERE auditoria_id = ? AND status = 'PENDENTE'", (auditoria_id,)).fetchone():
        raise RegraErro('Há defeitos falados ainda para completar. Complete ou descarte antes de fechar a auditoria.')
    conn.execute("UPDATE rascunho_defeito SET status = 'EXPIRADO' WHERE auditoria_id = ? AND status = 'PENDENTE'", (auditoria_id,))
    conn.execute("UPDATE auditoria SET status = 'FECHADA', fechada_em = ? WHERE id = ?", (agora_iso(), auditoria_id))
    return 0 if row['reaberta'] else _abrir_acoes_pendentes(conn, auditoria_id, sugerir)


def reabrir_auditoria(conn, auditoria_id: int) -> None:
    row = conn.execute('SELECT status FROM auditoria WHERE id = ? AND ativo = 1', (auditoria_id,)).fetchone()
    if row is None:
        raise RegraErro('Auditoria não encontrada.')
    if row['status'] == 'ABERTA':
        raise RegraErro('A auditoria já está aberta.')
    conn.execute(
        "UPDATE auditoria SET status = 'ABERTA', reaberta = 1, fechada_em = NULL, fecha_em = ? WHERE id = ?",
        (proxima_quinta(brasilia_now()).strftime('%Y-%m-%dT%H:%M:%S'), auditoria_id),
    )


def fechar_vencidas(conn, sugerir=None, fechadas: list | None = None) -> int:
    """Fecha as auditorias abertas cujo prazo (quinta 16h) passou; defeitos falados pendentes viram EXPIRADO.

    `fechadas` (opcional) recebe os ids fechados, para avisos depois do commit (ex.: WhatsApp)."""
    agora = agora_iso()
    ids = [r['id'] for r in conn.execute(
        "SELECT id FROM auditoria WHERE status = 'ABERTA' AND ativo = 1 AND fecha_em IS NOT NULL AND fecha_em <= ?", (agora,))]
    for auditoria_id in ids:
        fechar_auditoria(conn, auditoria_id, automatico=True, sugerir=sugerir)
    if fechadas is not None:
        fechadas.extend(ids)
    return len(ids)


# --------------------------------------------------------------------------- medição
def limite_vigente(conn, caracteristica_id: int, modelo: str, cor: str | None, item: str | None, lado: str | None,
                   orientacao: str | None, data: str):
    """Limite vigente mais específico (item 16, lado 8, cor 4, orientação 2, modelo 1); None se não houver."""
    return conn.execute(
        '''
        SELECT * FROM especificacao es
         WHERE es.caracteristica_id = :car
           AND (es.modelo_codigo IS NULL OR es.modelo_codigo = :modelo)
           AND (es.cor_codigo IS NULL OR es.cor_codigo = :cor)
           AND (es.item IS NULL OR es.item = :item)
           AND (es.lado IS NULL OR es.lado = :lado)
           AND (es.orientacao IS NULL OR es.orientacao = :orient)
           AND es.vigencia_inicio <= :data AND (es.vigencia_fim IS NULL OR es.vigencia_fim >= :data)
         ORDER BY (es.item IS NOT NULL) * 16 + (es.lado IS NOT NULL) * 8 + (es.cor_codigo IS NOT NULL) * 4
                  + (es.orientacao IS NOT NULL) * 2 + (es.modelo_codigo IS NOT NULL) DESC, es.vigencia_inicio DESC
         LIMIT 1
        ''',
        {'car': caracteristica_id, 'modelo': modelo, 'cor': cor, 'item': item, 'lado': lado, 'orient': orientacao, 'data': data},
    ).fetchone()


def veredito(conn, sessao_id: int, caracteristica_id: int, item: str | None, lado: str | None, valor: float) -> dict:
    """Resultado OK/NOK/SEM LIMITE pelo limite vigente mais específico."""
    ctx = conn.execute(
        'SELECT ve.modelo_codigo, ve.cor_codigo, substr(s.data_medicao, 1, 10) AS data, s.processo '
        'FROM sessao_medicao s JOIN veiculo ve ON ve.id = s.veiculo_id WHERE s.id = ?', (sessao_id,)).fetchone()
    if ctx is None:
        raise RegraErro('Sessão de medição não encontrada.')
    ponto = conn.execute('SELECT orientacao FROM ponto_medicao WHERE processo = ? AND codigo = ?', (ctx['processo'], item)).fetchone()
    spec = limite_vigente(conn, caracteristica_id, ctx['modelo_codigo'], ctx['cor_codigo'], item, lado,
                          ponto['orientacao'] if ponto else None, ctx['data'])
    if spec is not None and (spec['minimo'] is not None or spec['maximo'] is not None):
        nok = (spec['minimo'] is not None and valor < spec['minimo']) or (spec['maximo'] is not None and valor > spec['maximo'])
        return {'especificacao_id': spec['id'], 'minimo': spec['minimo'], 'maximo': spec['maximo'],
                'nominal': spec['nominal'], 'resultado': 'NOK' if nok else 'OK'}
    return {'especificacao_id': None, 'minimo': None, 'maximo': None, 'nominal': None, 'resultado': 'SEM LIMITE'}


def registrar_medicao(conn, sessao_id: int, caracteristica_id: int, valor: float, *, item: str | None = None,
                      lado: str | None = None) -> int:
    v = veredito(conn, sessao_id, caracteristica_id, item, lado, valor)
    cur = conn.execute(
        'INSERT INTO medicao (sessao_id, caracteristica_id, item, lado, valor, minimo, maximo, nominal, resultado, especificacao_id) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
        (sessao_id, caracteristica_id, item, lado, valor, v['minimo'], v['maximo'], v['nominal'], v['resultado'],
         v['especificacao_id']),
    )
    return int(cur.lastrowid)


# --------------------------------------------------------------------------- plano de ação
def atualizar_acao(conn, acao_id: int, campos: dict, *, usuario: str = '', usuario_nome: str = '') -> dict:
    """Aplica as mudanças do plano de ação. O prazo é fixo (5 dias após a entrada) e não pode ser editado.

    O status é automático: ABERTA (em aberto) sem o RPN; EM ANDAMENTO com S, O e D; CONCLUÍDA com RPN, contenção e ação
    definitiva preenchidas. Atraso não é gravado: vem do prazo (`v_acao.atrasada`)."""
    atual = conn.execute('SELECT * FROM acao WHERE id = ?', (acao_id,)).fetchone()
    if atual is None:
        raise RegraErro('Ação não encontrada.')
    permitidos = {'tipo', 'descricao', 's', 'o', 'd', 'responsavel', 'responsavel_matricula', 'qualidade_matricula', 'qualidade_nome', 'contencao', 'evidencia',
                  'evidencia_arquivos'}
    novo = {k: v for k, v in campos.items() if k in permitidos}
    if atual['status'] == 'CONCLUÍDA' and novo:
        raise RegraErro('Ação concluída não pode ser alterada.')
    if 'evidencia_arquivos' in novo:
        novo['evidencia_arquivos'] = json.dumps(list(novo['evidencia_arquivos'] or []), ensure_ascii=False)
    final = {**dict(atual), **novo}
    s, o, d = final['s'], final['o'], final['d']
    rpn = s * o * d if s is not None and o is not None and d is not None else None
    if novo:
        novo['rpn'] = rpn
        if rpn is None:
            novo['status'] = 'ABERTA'
        elif all(str(final[c] or '').strip() for c in ('contencao', 'descricao')):
            novo['status'], novo['concluido_em'] = 'CONCLUÍDA', agora_iso()
        else:
            novo['status'] = 'EM ANDAMENTO'
    if not novo:
        return dict(atual)
    colunas = ', '.join(f'{c} = ?' for c in novo)                       # colunas só vêm do conjunto `permitidos`
    conn.execute(f'UPDATE acao SET {colunas} WHERE id = ?', [*novo.values(), acao_id])
    if 'status' in novo and novo['status'] != atual['status']:
        conn.execute('INSERT INTO acao_evento (acao_id, tipo, de, para, usuario, usuario_nome, quando) VALUES (?, ?, ?, ?, ?, ?, ?)',
                     (acao_id, 'status', atual['status'], novo['status'], usuario, usuario_nome, agora_iso()))
    for campo, valor in novo.items():
        if campo not in ('status', 'rpn', 'concluido_em', 'validado_em') and str(valor) != str(atual[campo]):
            registrar_historico(conn, 'acao', acao_id, 'alteração', campo=campo, antes=atual[campo], depois=valor,
                                usuario=usuario, usuario_nome=usuario_nome)
    return dict(conn.execute('SELECT * FROM acao WHERE id = ?', (acao_id,)).fetchone())
