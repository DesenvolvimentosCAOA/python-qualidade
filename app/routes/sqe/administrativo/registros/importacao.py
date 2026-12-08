"""SQE > Administrativo > Registros: importacao.

Parte do pacote app.routes.sqe.administrativo.registros (dividido do antigo registros.py; URLs e nomes de endpoint inalterados).
"""
import sys
import sqlite3
from app.common.sql import reset_table_sequence as _reset_table_sequence
from app.common.text import normalize_key as _normalize_key, title_value as _title_value
from flask import jsonify, request
from io import BytesIO
from openpyxl import load_workbook
from .base import HEADER_ALIASES
from .normalizacao import _bqr_tipo_duplicate_key, _coerce_int, _normalize_import_row
from app.services.sqe.administrativo.registros import importacao as _servico

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


def _load_import_rows(file_storage) -> tuple[list[str], list[tuple]]:
    return _servico._load_import_rows(file_storage, HEADER_ALIASES=HEADER_ALIASES)


def _resolve_existing_row_id(cur: sqlite3.Cursor, table_name: str, normalized: dict) -> int | None:
    return _servico._resolve_existing_row_id(cur, table_name, normalized, _coerce_int=_coerce_int)


def _import_into_table(table_name: str):
    file_storage = request.files.get('file')
    if not file_storage:
        return jsonify({'ok': False, 'error': 'Arquivo não enviado.'}), 400

    try:
        headers, data_rows = _load_import_rows(file_storage)
    except Exception as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    conn = _pkg._get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'PRAGMA table_info({table_name})')
        table_cols = [row[1] for row in cur.fetchall() if row[1] != 'id']
        preserve_original_bqr = table_name.endswith('_arquivo')
        known_bqrs: set[str] = set()
        known_bqr_tipo_keys: set[tuple[str, str]] = set()
        if preserve_original_bqr:
            cur.execute(f'SELECT bqr, tipo_id FROM {table_name} WHERE TRIM(COALESCE(bqr, "")) <> ""')
            known_bqr_tipo_keys = {
                _bqr_tipo_duplicate_key(row[0], row[1])
                for row in cur.fetchall()
                if str(row[0] or '').strip()
            }
        else:
            cur.execute(f'SELECT bqr FROM {table_name} WHERE TRIM(COALESCE(bqr, "")) <> ""')
            known_bqrs = {str(row[0] or '').strip().upper() for row in cur.fetchall() if str(row[0] or '').strip()}
        inserted = 0
        ignored = 0
        skipped = 0
        adapted = 0

        for row in data_rows:
            raw_map = {}
            for idx, value in enumerate(row):
                mapped_key = headers[idx] if idx < len(headers) else ''
                if not mapped_key:
                    continue
                raw_map[mapped_key] = value

            normalized, was_adapted = _normalize_import_row(raw_map, preserve_original_bqr=preserve_original_bqr)
            if not normalized or not str(normalized.get('bqr') or '').strip():
                skipped += 1
                continue

            if not normalized.get('tipo_id'):
                normalized['tipo_id'] = 'REPOSIÇÃO'

            normalized_bqr = str(normalized.get('bqr') or '').strip().upper()
            if preserve_original_bqr:
                duplicate_key = _bqr_tipo_duplicate_key(normalized_bqr, normalized.get('tipo_id'))
                if duplicate_key in known_bqr_tipo_keys:
                    ignored += 1
                    continue
            else:
                if normalized_bqr in known_bqrs:
                    ignored += 1
                    continue

            if was_adapted:
                adapted += 1

            row_data = {}
            for col in table_cols:
                if col in normalized:
                    row_data[col] = normalized[col]
            if not row_data.get('tipo_id'):
                row_data['tipo_id'] = 'REPOSIÇÃO'
            if 'qtde' in row_data:
                row_data['qtde'] = _coerce_int(row_data.get('qtde'), 0)
            if not row_data.get('status_registro'):
                row_data['status_registro'] = 'ATIVO'
            row_data['titulo_concatenado'] = _title_value(row_data)

            cols = list(row_data.keys())
            placeholders = ','.join(['?'] * len(cols))
            cur.execute(
                f"INSERT INTO {table_name} ({','.join(cols)}) VALUES ({placeholders})",
                [row_data[col] for col in cols],
            )
            if preserve_original_bqr:
                known_bqr_tipo_keys.add(_bqr_tipo_duplicate_key(normalized_bqr, row_data.get('tipo_id')))
            else:
                known_bqrs.add(normalized_bqr)
            inserted += 1

        _reset_table_sequence(cur, table_name)
        conn.commit()
    except Exception as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 500
    finally:
        conn.close()

    return jsonify({
        'ok': True,
        'inserted': inserted,
        'ignored': ignored,
        'skipped': skipped,
        'adapted': adapted,
    })
