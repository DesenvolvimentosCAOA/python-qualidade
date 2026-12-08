"""SQE > Reclamações > ID: schema.

Parte do pacote app.routes.sqe.reclamacoes.id (dividido do antigo id.py; URLs e nomes de endpoint inalterados).
"""
import sqlite3
from app.routes import bp, login_required
from app.timezone_utils import brasilia_year
from flask import jsonify
from .base import BQR_SEQUENCE_FLOORS, _get_conn, _migrate_dates
from app.schema import schema_sqe as _schema_sqe
from app.services.sqe.reclamacoes.id.schema import (
    _brand_code_from_text,
    _brand_key_from_text,
    _brand_label_from_key,
    _ddl_id_ckd,
    _ddl_id_subpartes,
    _extract_seq_from_bqr,
    _next_subparte_bqr,
    _smallest_missing_positive,
    _smallest_missing_seq_from,
    _used_existing_id_anos,
    _used_existing_prefix_seqs,
    _used_existing_subparte_prefix_seqs,
)
from app.services.sqe.reclamacoes.id import schema as _servico
from app.web import json_error


def ensure_id_subpartes_table():
    _servico.ensure_id_subpartes_table(_get_conn=_get_conn)


def ensure_id_subpartes_arquivo_table():
    _servico.ensure_id_subpartes_arquivo_table(_get_conn=_get_conn)


def ensure_id_subpartes_tables():
    ensure_id_subpartes_table()
    ensure_id_subpartes_arquivo_table()


def ensure_id_ckd_table():
    _servico.ensure_id_ckd_table(_get_conn=_get_conn, _migrate_dates=_migrate_dates)


def ensure_id_ckd_arquivo_table():
    _servico.ensure_id_ckd_arquivo_table(_get_conn=_get_conn, _migrate_dates=_migrate_dates)


def ensure_id_ckd_tables():
    """Garante a existência de id_ckd e id_ckd_arquivo."""
    ensure_id_ckd_table()
    ensure_id_ckd_arquivo_table()
    ensure_id_ckd_sequence_table()


def ensure_id_ckd_sequence_table():
    # DDL em app/schema/schema_sqe.py
    _schema_sqe.ensure_id_ckd_sequence(connect=_get_conn)


def _bqr_sequence_floor(ano_val: int, full_bqr_prefix: str) -> int:
    normalized_prefix = str(full_bqr_prefix or '').strip().upper()
    return max(int(BQR_SEQUENCE_FLOORS.get((int(ano_val or 0), normalized_prefix), 1) or 1), 1)


def _reserve_next_numbers(cur: sqlite3.Cursor, ano_val: int, full_bqr_prefix: str) -> tuple[int, int]:
    return _servico._reserve_next_numbers(
        cur,
        ano_val,
        full_bqr_prefix,
        _bqr_sequence_floor=_bqr_sequence_floor)


@bp.post('/sqe/reclamacoes/id/migrate')
@login_required
def migrate_id_ckd_table():
    """Endpoint opcional para forçar (re)criação das tabelas id_ckd e id_ckd_arquivo."""
    try:
        ensure_id_ckd_tables()
        ensure_id_subpartes_tables()
        return jsonify({'ok': True})
    except Exception as e:
        return json_error(e, 500)
