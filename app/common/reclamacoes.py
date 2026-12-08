"""Regras compartilhadas de reclamacoes (SQE e Logistica)."""
from __future__ import annotations

import re
import unicodedata

from app.common.dates import extract_iso_date
from app.common.text import normalize_token

CANCEL_ACTION_CANCELAR = 'CANCELAR'
CANCEL_ACTION_RETORNAR_PRODUCAO = 'RETORNAR_PRODUCAO'
CANCEL_ACTION_RETRABALHO = 'RETRABALHO'

CANCEL_ACTION_LABELS = {
    CANCEL_ACTION_CANCELAR: 'Cancelar',
    CANCEL_ACTION_RETORNAR_PRODUCAO: 'Retornar a produção',
    CANCEL_ACTION_RETRABALHO: 'Retrabalho',
}
# texto gravado nos campos do registro quando a ação é aplicada
CANCEL_ACTION_FIELD_VALUES = {
    CANCEL_ACTION_CANCELAR: 'Cancelado',
    CANCEL_ACTION_RETORNAR_PRODUCAO: 'Retornar a produção',
    CANCEL_ACTION_RETRABALHO: 'Retrabalho',
}
PENDENCIA_TYPE_EVIDENCIA = 'FALTA_EVIDENCIA'
PENDENCIA_TYPE_INFO = 'INFO_INCORRETA'


def normalize_cancel_action(value: object) -> str:
    raw = str(value or '').strip()
    if not raw:
        return CANCEL_ACTION_CANCELAR
    normalized = unicodedata.normalize('NFKD', raw)
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    normalized = re.sub(r'[^A-Za-z0-9]+', '_', normalized).strip('_').upper()
    if normalized == CANCEL_ACTION_CANCELAR:
        return CANCEL_ACTION_CANCELAR
    if normalized in {'RETORNAR_PRODUCAO', 'RETORNAR_A_PRODUCAO'}:
        return CANCEL_ACTION_RETORNAR_PRODUCAO
    if normalized == CANCEL_ACTION_RETRABALHO:
        return CANCEL_ACTION_RETRABALHO
    raise ValueError('Ação de cancelamento inválida.')


def normalize_pendencia_type(value: str) -> str:
    token = normalize_token(value)
    if token in {'faltaevidencia', 'evidenciafaltante'}:
        return PENDENCIA_TYPE_EVIDENCIA
    if token in {'infoincorreta', 'informacaoincorreta', 'informacoesincoerentes', 'informacoesincoerenteserradas'}:
        return PENDENCIA_TYPE_INFO
    return ''


def filtrar_reclamacoes(items: list[dict], tipo_filter: str = '', marca_filter: str = '', date_filter: str = '',
                        status_filter: str | None = None) -> tuple[list[dict], dict]:
    """Filtra a lista das telas de reclamações por tipo, marca, data e (se `status_filter` não for None) status da pendência.

    Devolve (itens filtrados, opções dos filtros): tipos e marcas existentes na lista inteira e, com status,
    os status e a contagem por status (ABERTA, FECHADA, SEM pendência, TODOS) já com os demais filtros aplicados.
    `status_filter='SEM'` mostra só quem não tem pendência."""
    tipo_query = str(tipo_filter or '').strip().casefold()
    marca_query = str(marca_filter or '').strip().casefold()
    date_query = extract_iso_date(date_filter)
    com_status = status_filter is not None
    status_query = str(status_filter or '').strip().upper()
    status_validos = ('ABERTA', 'FECHADA')

    tipos: set[str] = set()
    marcas: set[str] = set()
    statuses: set[str] = set(status_validos)
    contagem = {'ABERTA': 0, 'FECHADA': 0, 'SEM': 0}
    filtrados: list[dict] = []
    for item in items:
        tipo = str(item.get('tipo_id') or '').strip()
        marca = str(item.get('marca') or '').strip()
        status = str(item.get('pendencia_status') or '').strip().upper()
        if tipo:
            tipos.add(tipo)
        if marca:
            marcas.add(marca)
        if status in status_validos:
            statuses.add(status)

        if tipo_query and tipo_query not in tipo.casefold():
            continue
        if marca_query and marca_query not in marca.casefold():
            continue
        if date_query and extract_iso_date(item.get('data')) != date_query:
            continue
        chave = status if status in status_validos else 'SEM'
        contagem[chave] += 1
        if com_status and status_query in status_validos and status != status_query:
            continue
        if com_status and status_query == 'SEM' and chave != 'SEM':
            continue
        filtrados.append(item)

    opcoes = {'tipos': sorted(tipos, key=str.casefold), 'marcas': sorted(marcas, key=str.casefold)}
    if com_status:
        opcoes['statuses'] = [s for s in status_validos if s in statuses]
        opcoes['status_counts'] = {**contagem, 'TODOS': sum(contagem.values())}
    return filtrados, opcoes


def filtrar_pendencias(items: list[dict], tipo_filter: str = '', marca_filter: str = '', date_filter: str = '',
                       status_filter: str = '') -> tuple[list[dict], dict]:
    """`filtrar_reclamacoes` da tela de Pendências: sempre com o filtro e a contagem por status."""
    return filtrar_reclamacoes(items, tipo_filter, marca_filter, date_filter, status_filter)
