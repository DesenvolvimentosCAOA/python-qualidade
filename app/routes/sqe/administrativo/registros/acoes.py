"""SQE > Administrativo > Registros: acoes.

Parte do pacote app.routes.sqe.administrativo.registros (dividido do antigo registros.py; URLs e nomes de endpoint inalterados).
"""
import sys
import sqlite3
from app.common.sql import delete_from_table_if_exists as _delete_from_table_if_exists, reset_table_sequence as _reset_table_sequence
from flask import jsonify
from .base import TABLE_LABELS
from .normalizacao import _remove_evidence_tree
from app.services.sqe.administrativo.registros.acoes import (
    _archive_record,
)

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


def _require_admin_json():
    profile, _perms = _pkg.get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return jsonify({'ok': False, 'error': 'Apenas Administrador pode usar esta ferramenta.'}), 403


def _clear_records_table(table_name: str) -> dict:
    if table_name not in TABLE_LABELS:
        raise ValueError('Tabela inválida.')

    conn = _pkg._get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT id, bqr, tipo_id FROM {table_name}')
        rows = cur.fetchall()

        deleted_ids: list[int] = []
        bqrs: list[str] = []
        folders_removed = 0

        for row in rows:
            rid = int((row['id'] if isinstance(row, sqlite3.Row) else row[0]) or 0)
            bqr = str((row['bqr'] if isinstance(row, sqlite3.Row) else row[1]) or '').strip()
            tipo_id = str((row['tipo_id'] if isinstance(row, sqlite3.Row) else row[2]) or '').strip()
            if rid > 0:
                deleted_ids.append(rid)
            if bqr:
                bqrs.append(bqr)
            folder_removed, _folder_path = _remove_evidence_tree(bqr, tipo_id)
            if folder_removed:
                folders_removed += 1

        cur.execute(f'DELETE FROM {table_name}')

        for bqr in sorted(set(bqrs)):
            _delete_from_table_if_exists(cur, 'pendencias_sqe', 'bqr=?', (bqr,))

        if bqrs:
            try:
                from app.routes.sqe.administrativo.lista_mestra import delete_master_rows_by_bqrs

                delete_master_rows_by_bqrs(cur, bqrs)
            except Exception:
                pass

        if table_name == 'id_ckd' and deleted_ids:
            placeholders = ','.join(['?'] * len(deleted_ids))
            _delete_from_table_if_exists(cur, 'relatorios_status', f'rid IN ({placeholders})', tuple(deleted_ids))

        _reset_table_sequence(cur, table_name)
        conn.commit()
        return {
            'ok': True,
            'table': table_name,
            'label': TABLE_LABELS.get(table_name, table_name),
            'deleted_count': len(rows),
            'folders_removed': folders_removed,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
