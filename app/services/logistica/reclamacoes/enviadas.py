"""Regras de negocio de logistica > reclamacoes > enviadas (sem HTTP).

Usado pelas rotas em app/routes/logistica/reclamacoes/enviadas.py; pode ser testado sem Flask."""
from __future__ import annotations

import os
import sqlite3

from app.common.capacidades import RECLAMACOES_VER_TODAS, pode
from app.common.reclamacoes import filtrar_reclamacoes as _apply_reclamacao_filters  # noqa: F401


EVIDENCE_PREFIX_TO_GROUP = {
    'pack': 'pack_list',
    'package': 'embalagem',
    'evidence': 'evidencias',
}


def _can_view_all_records(profile: dict) -> bool:
    return pode(profile, RECLAMACOES_VER_TODAS)


def _detect_evidence_group(file_name: str) -> str:
    stem = os.path.splitext(file_name or '')[0]
    prefix = stem.split('-', 1)[0].strip().lower()
    return EVIDENCE_PREFIX_TO_GROUP.get(prefix, 'evidencias')


def _serialize_record(row: sqlite3.Row) -> dict:
    fields = [
        'id', 'bqr', 'tipo_id', 'id_ano', 'ano', 'data', 'colaborador', 'created_by',
        'marca', 'modelo', 'part_number', 'part_name', 'qtde', 'lote', 'lote_case',
        'origem', 'modo_falha', 'local_problema', 'predio', 'descricao_problema',
        'titulo_concatenado', 'status_registro', 'cancelado_em', 'cancelado_por',
    ]
    row_keys = set(row.keys())
    return {field: row[field] if field in row_keys else '' for field in fields}
