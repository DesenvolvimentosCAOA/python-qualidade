"""SQE > Galpão > Coleta: coleta de vários IDs de uma vez (sem HTTP)."""
from __future__ import annotations

from app.common.text import normalize_text


def chaves_unicas(brutas, *, interpretar) -> list:
    """Remove vazias e repetidas e interpreta cada chave de seleção."""
    unicas = dict.fromkeys(token for token in (normalize_text(bruta) for bruta in brutas) if token)
    chaves = [interpretar(token) for token in unicas]
    if not chaves:
        raise ValueError('Selecione ao menos um ID para coleta.')
    return chaves


def conferir(chaves, *, buscar_item, bqrs_no_estoque: set, bqrs_com_saida: set, origem_movimentacao) -> list[dict]:
    """Valida o lote inteiro antes de gravar qualquer item."""
    itens = []
    for sistema, origem, row_id in chaves:
        item = buscar_item(sistema, origem, row_id)
        bqr = normalize_text(item.get('bqr')).upper()
        rotulo = f"{item.get('source_system')} ID {item.get('source_id')}" if bqr else ''
        movimentacao = sistema == origem_movimentacao
        if bqr and bqr in bqrs_com_saida:
            raise ValueError(f'{rotulo} ja possui saida registrada e nao pode voltar para coleta.')
        if not movimentacao and bqr and bqr in bqrs_no_estoque:
            raise ValueError(f'{rotulo} já foi coletado para o estoque.')
        itens.append(item)
        if not movimentacao and bqr:
            bqrs_no_estoque.add(bqr)
    return itens
