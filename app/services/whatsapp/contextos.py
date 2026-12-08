"""Dados do app entregues aos fluxos de WhatsApp disparados por evento (só leitura).

Cada função devolve (contexto, envolvidos, referencia): contexto = {variável: texto} (ver eventos.py),
envolvidos = matrículas ligadas ao fato, referencia = identificador legível do registro de origem."""
from __future__ import annotations

from app.db_sqlite import get_conn

_MAX_ITENS = 10   # listas longas cortam aqui (WhatsApp não é relatório)


def _data_br(valor: str) -> str:
    v = str(valor or '')
    return f'{v[8:10]}/{v[5:7]}/{v[0:4]}' if len(v) >= 10 and v[4] == '-' else v


def _lista(linhas: list[str]) -> str:
    if not linhas:
        return '(nenhum)'
    extra = len(linhas) - _MAX_ITENS
    return '\n'.join(f'• {t}' for t in linhas[:_MAX_ITENS]) + (f'\n… e mais {extra}' if extra > 0 else '')


def auditoria_fechada(auditoria_id: int, *, automatico: bool = False) -> tuple[dict, list[int], str]:
    conn = get_conn('audit_veicular')
    try:
        a = conn.execute(
            'SELECT a.id, a.data_auditoria, v.vin, v.barcode, v.modelo_codigo FROM auditoria a '
            'JOIN veiculo v ON v.id = a.veiculo_id WHERE a.id = ?', (auditoria_id,)).fetchone()
        if a is None:
            return {}, [], ''
        defeitos = conn.execute(
            'SELECT peca, descricao, score, responsavel_matricula, qualidade_matricula FROM defeito '
            'WHERE auditoria_id = ? AND ativo = 1 ORDER BY score DESC, id', (auditoria_id,)).fetchall()
        acoes = conn.execute(
            'SELECT ac.tipo, ac.responsavel, ac.prazo, ac.status, ac.responsavel_matricula, ac.qualidade_matricula '
            'FROM acao ac JOIN defeito d ON d.id = ac.defeito_id WHERE d.auditoria_id = ? ORDER BY ac.id',
            (auditoria_id,)).fetchall()
    finally:
        conn.close()
    envolvidos: list[int] = []
    for linha in list(defeitos) + list(acoes):
        for campo in ('responsavel_matricula', 'qualidade_matricula'):
            valor = linha[campo]
            if valor is not None and str(valor).strip().isdigit() and int(valor) not in envolvidos:
                envolvidos.append(int(valor))
    contexto = {
        'auditoria_id': str(a['id']),
        'vin': a['vin'] or a['barcode'] or '',
        'modelo': a['modelo_codigo'] or '',
        'data_auditoria': _data_br(a['data_auditoria']),
        'fechamento': 'automático (prazo)' if automatico else 'manual',
        'total_defeitos': str(len(defeitos)),
        'pontuacao': str(sum(int(d['score'] or 0) for d in defeitos)),
        'defeitos': _lista([f"{d['peca']} - {d['descricao']} ({d['score']} pts)" for d in defeitos]),
        'total_acoes': str(len(acoes)),
        'acoes': _lista([f"{ac['tipo'] or 'Ação'} · {ac['responsavel'] or 'sem responsável'} · prazo "
                         f"{_data_br(ac['prazo']) or '-'} · {ac['status']}" for ac in acoes]),
    }
    return contexto, envolvidos, f'Auditoria {a["id"]}'
