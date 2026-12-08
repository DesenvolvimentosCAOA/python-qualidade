"""Regras de negocio de logistica > reclamacoes > pendencias (sem HTTP).

Usado pelas rotas em app/routes/logistica/reclamacoes/pendencias.py; pode ser testado sem Flask."""
from __future__ import annotations

from app.common.reclamacoes import normalize_pendencia_type as _normalize_pendencia_type, PENDENCIA_TYPE_EVIDENCIA, PENDENCIA_TYPE_INFO
from app.services.pendencias_entradas import (  # noqa: F401
    _normalize_pendencia_item_for_type,
    _normalize_pendencias_payload,
    _serialize_pendencia_entries,
    _load_pendencia_entries_from_row,
    _pendencia_entries_summary,
    _pendencia_status_payload_from_row,
)
from app.common.reclamacoes import filtrar_pendencias as _apply_reclamacao_filters  # noqa: F401


PENDENCIA_EVIDENCE_ITEMS = {
    'pack_list': 'Pack List',
    'embalagem': 'Embalagem',
    'evidencias': 'Evidências',
}

PENDENCIA_FIELD_ITEMS = {
    # Part Number: corrigido em Pendências pelo fluxo Marca › Carro › Versão › Peça (app/bqr_corrections.py).
    'part_number': 'Part Number',
    'qtde': 'Quantidade',
    'lote': 'Lote',
    'lote_case': 'Case',
    'origem': 'Origem',
    'modo_falha': 'Tipo do Problema',
    'predio': 'Onde Encontrou',
    'descricao_problema': 'Descrição',
}


def _item_options_for_type(tipo_pendencia: str) -> dict[str, str]:
    tipo = _normalize_pendencia_type(tipo_pendencia)
    if tipo == PENDENCIA_TYPE_EVIDENCIA:
        return PENDENCIA_EVIDENCE_ITEMS
    if tipo == PENDENCIA_TYPE_INFO:
        return PENDENCIA_FIELD_ITEMS
    return {}


def _record_snapshot(row) -> dict:
    """Dados atuais do registro mostrados na correção."""
    if not row:
        return {}
    return {
        'source_table': 'id_logistica',
        'tipo_id': row['tipo_id'] or '',
        'marca': row['marca'] or '',
        'modelo': row['modelo'] or '',
        'part_number': row['part_number'] or '',
        'part_name': row['part_name'] or '',
        'qtde': row['qtde'],
    }


def _load_current_record(*, rid=None, bqr=None, _get_conn, ensure_id_logistica_tables):
    ensure_id_logistica_tables()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        if rid is not None:
            cur.execute('SELECT * FROM id_logistica WHERE id=?', (rid,))
        else:
            cur.execute('SELECT * FROM id_logistica WHERE bqr=?', (bqr,))
        return cur.fetchone()
    finally:
        conn.close()
