"""Regras de negocio de sqe > reclamacoes > pendencias (sem HTTP).

Usado pelas rotas em app/routes/sqe/reclamacoes/pendencias.py; pode ser testado sem Flask."""
from __future__ import annotations

from app.common.text import normalize_token as _normalize_token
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
    'pecaok': 'Peça OK',
    'pecang': 'Peça NG',
    'lote': 'Lote',
    'etiquetas': 'Etiqueta',
    'evidencias': 'Evidências',
}

PENDENCIA_FIELD_ITEMS = {
    # Part Number: corrigido em Pendências pelo fluxo Marca › Carro › Versão › Peça (app/bqr_corrections.py).
    'part_number': 'Part Number',
    'qtde': 'Quantidade',
    'lote': 'Lote',
    'lote_case': 'Case',
    'origem': 'Origem',
    'descricao_problema': 'Descrição',
    'diferenca_okng': 'DIF OK NG',
    'teste_aba_resultado': 'Teste e Resultado ABA',
}


def _item_options_for_type(tipo_pendencia: str) -> dict[str, str]:
    tipo = _normalize_pendencia_type(tipo_pendencia)
    if tipo == PENDENCIA_TYPE_EVIDENCIA:
        return PENDENCIA_EVIDENCE_ITEMS
    if tipo == PENDENCIA_TYPE_INFO:
        return PENDENCIA_FIELD_ITEMS
    return {}


def _pendencia_item_label(tipo_pendencia: str, item_pendencia: str) -> str:
    t = _normalize_pendencia_type(tipo_pendencia)
    key = _normalize_token(item_pendencia)
    if t == PENDENCIA_TYPE_EVIDENCIA:
        return PENDENCIA_EVIDENCE_ITEMS.get(key, item_pendencia or '')
    if t == PENDENCIA_TYPE_INFO:
        return PENDENCIA_FIELD_ITEMS.get(key, item_pendencia or '')
    return item_pendencia or ''


def _apply_source_pendencia_constraints(entries: list[dict], source_table: str) -> list[dict]:
    source = str(source_table or '').strip().lower()
    if source != 'id_subpartes':
        return entries

    constrained: list[dict] = []
    for entry in entries or []:
        tipo = _normalize_pendencia_type(entry.get('tipo_pendencia') or '')
        itens = list(entry.get('itens_pendencia') or [])
        if tipo == PENDENCIA_TYPE_EVIDENCIA:
            itens = [item for item in itens if _normalize_token(item) != 'etiquetas']
            if not itens:
                raise ValueError('Pendência de Subparte não aceita o item Etiqueta. Selecione ao menos um item válido.')
        constrained.append({'tipo_pendencia': tipo, 'itens_pendencia': itens})
    return constrained


def _load_current_record(*, rid=None, bqr=None, source=None, _get_conn, ensure_id_ckd_tables, ensure_id_subpartes_tables):
    ensure_id_ckd_tables()
    ensure_id_subpartes_tables()
    source_name = str(source or '').strip().lower()
    if source_name not in {'', 'id_ckd', 'id_subpartes'}:
        return None

    conn = _get_conn()
    try:
        cur = conn.cursor()
        if source_name in {'', 'id_ckd'}:
            if rid is not None:
                cur.execute("SELECT *, 'id_ckd' AS source_table FROM id_ckd WHERE id=?", (rid,))
            else:
                cur.execute("SELECT *, 'id_ckd' AS source_table FROM id_ckd WHERE bqr=?", (bqr,))
            row = cur.fetchone()
            if row:
                return row
            if source_name == 'id_ckd':
                return None

        if rid is not None:
            cur.execute(
                '''
                SELECT id,
                       COALESCE("BQR", '') AS bqr,
                       'SUB-PARTES' AS tipo_id,
                       COALESCE("Data", '') AS data,
                       COALESCE("Colaborador", '') AS colaborador,
                       COALESCE(created_by, '') AS created_by,
                       COALESCE("Marca", '') AS marca,
                       COALESCE("Modelo", '') AS modelo,
                       COALESCE("part_number", '') AS part_number,
                       COALESCE("part_name", '') AS part_name,
                       COALESCE(status_registro, 'ATIVO') AS status_registro,
                       'id_subpartes' AS source_table
                  FROM id_subpartes
                 WHERE id=?
                ''',
                (rid,),
            )
        else:
            cur.execute(
                '''
                SELECT id,
                       COALESCE("BQR", '') AS bqr,
                       'SUB-PARTES' AS tipo_id,
                       COALESCE("Data", '') AS data,
                       COALESCE("Colaborador", '') AS colaborador,
                       COALESCE(created_by, '') AS created_by,
                       COALESCE("Marca", '') AS marca,
                       COALESCE("Modelo", '') AS modelo,
                       COALESCE("part_number", '') AS part_number,
                       COALESCE("part_name", '') AS part_name,
                       COALESCE(status_registro, 'ATIVO') AS status_registro,
                       'id_subpartes' AS source_table
                  FROM id_subpartes
                 WHERE "BQR"=?
                ''',
                (bqr,),
            )
        return cur.fetchone()
    finally:
        conn.close()


def _record_snapshot(row, *, _get_conn) -> dict:
    """Dados atuais do registro mostrados na correção (Sub-partes guardam a quantidade em Qtd_Subparte)."""
    if not row:
        return {}
    source = str(row['source_table'] or 'id_ckd')
    qtde = row['qtde'] if 'qtde' in row.keys() else None
    if source == 'id_subpartes':
        conn = _get_conn()
        try:
            found = conn.execute('SELECT "Qtd_Subparte" FROM id_subpartes WHERE id=?', (row['id'],)).fetchone()
            qtde = found[0] if found else None
        finally:
            conn.close()
    return {
        'source_table': source,
        'tipo_id': row['tipo_id'] or '',
        'marca': row['marca'] or '',
        'modelo': row['modelo'] or '',
        'part_number': row['part_number'] or '',
        'part_name': row['part_name'] or '',
        'qtde': qtde,
    }
