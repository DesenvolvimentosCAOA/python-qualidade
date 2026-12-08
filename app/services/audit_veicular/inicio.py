"""Auditoria › Início: o painel do dia (meta do ano, auditorias abertas, ações, medições fora do limite e gráficos). Sem Flask."""
from __future__ import annotations

from datetime import date, timedelta

from app.services.audit_veicular import consultas, responsaveis


def _media(valores) -> float | None:
    lista = [v for v in valores if v is not None]
    return sum(lista) / len(lista) if lista else None


def painel(conn, hoje: date, setor, estacoes, matricula) -> dict:
    ano, mes = hoje.year, hoje.month
    aud = [dict(r) for r in conn.execute(
        'SELECT id, veiculo_id, barcode, modelo_codigo, status, score, nota, meta_score, data_auditoria, numero FROM v_auditoria '
        'WHERE data_auditoria >= ? ORDER BY id DESC', (f'{ano}-01-01',))]
    acoes = [dict(r) for r in conn.execute(
        'SELECT id, status, atrasada, setor, estacao, responsavel, prazo, peca_nome, defeito_descricao, score, barcode, aging FROM v_acao')]
    nok = [dict(r) for r in conn.execute(
        "SELECT veiculo_id, barcode, processo FROM v_medicao WHERE resultado = 'NOK' AND data_medicao >= ?",
        ((hoje - timedelta(days=30)).isoformat(),))]
    meta = conn.execute('SELECT volume_producao * taxa_auditoria AS n FROM meta_anual WHERE ano = ?', (ano,)).fetchone()
    meta_ano = round(meta['n']) if meta and meta['n'] else None
    do_mes = [a for a in aud if int(a['data_auditoria'][5:7]) == mes]
    abertas = [a for a in acoes if a['status'] != 'CONCLUÍDA']
    veic_nok: dict = {}
    for m in nok:
        veic_nok.setdefault(m['veiculo_id'], {'veiculo_id': m['veiculo_id'], 'barcode': m['barcode'], 'processos': set()})['processos'].add(m['processo'])
    tem_setor = any(responsaveis.pertence(setor, estacoes, pares) for pares in responsaveis.mapa_departamentos(conn).values())
    ids = consultas.ids_minhas(conn, setor, estacoes, matricula)
    minhas = [dict(r) for r in conn.execute(
        f"SELECT id, status, atrasada, setor, estacao, responsavel, prazo, peca_nome, defeito_descricao, barcode, aging FROM v_acao "
        f"WHERE id IN ({', '.join('?' for _ in ids)}) ORDER BY atrasada DESC, prazo LIMIT 10", ids)] if ids else []
    return {
        'ano': ano, 'mes': mes, 'meta_ano': meta_ano, 'realizados': len({a['veiculo_id'] for a in aud}),
        'auditorias_abertas': [a for a in aud if a['status'] == 'ABERTA'],
        'no_mes': len(do_mes), 'nota_mes': _media([a['nota'] for a in do_mes]),
        'acoes_abertas': len(abertas), 'acoes_atrasadas': len([a for a in acoes if a['atrasada']]),
        'acoes_concluidas': len([a for a in acoes if a['status'] == 'CONCLUÍDA']),
        'acima_do_teto': len([a for a in aud if a['score'] > a['meta_score']]),
        'nok': [{**v, 'processos': sorted(v['processos'])} for v in veic_nok.values()],
        'por_mes': [len([a for a in aud if int(a['data_auditoria'][5:7]) == i]) for i in range(1, mes + 1)],
        'ultimas': [{'rotulo': f"{a['barcode']} · {a['modelo_codigo']}", 'valor': a['score'], 'acima': a['score'] > a['meta_score']} for a in aud[:8]],
        'atrasadas': [a for a in acoes if a['atrasada']][:3], 'minhas': minhas, 'tem_setor': tem_setor,
    }
