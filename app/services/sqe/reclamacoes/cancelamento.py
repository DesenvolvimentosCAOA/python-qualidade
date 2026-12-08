"""Regras de negocio de sqe > reclamacoes > cancelamento (sem HTTP).

Usado pelas rotas em app/routes/sqe/reclamacoes/cancelamento.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.common.reclamacoes import filtrar_reclamacoes as _apply_reclamacao_filters  # noqa: F401


def _load_current_record(identifier, source_table: str = '', *, _get_conn, ensure_id_ckd_tables, ensure_id_subpartes_tables):
    ensure_id_ckd_tables()
    ensure_id_subpartes_tables()
    source = (source_table or '').strip().lower()
    if source not in {'', 'id_ckd', 'id_subpartes'}:
        return None

    conn = _get_conn()
    try:
        cur = conn.cursor()
        if source == 'id_subpartes':
            if isinstance(identifier, int):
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
                           COALESCE("Qtd_Subparte", 0) AS qtde,
                           COALESCE(status_registro, 'ATIVO') AS status_registro,
                           COALESCE(cancelado_em, '') AS cancelado_em,
                           COALESCE(cancelado_por, '') AS cancelado_por,
                           'id_subpartes' AS source_table
                      FROM id_subpartes
                     WHERE id=?
                    ''',
                    (identifier,),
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
                           COALESCE("Qtd_Subparte", 0) AS qtde,
                           COALESCE(status_registro, 'ATIVO') AS status_registro,
                           COALESCE(cancelado_em, '') AS cancelado_em,
                           COALESCE(cancelado_por, '') AS cancelado_por,
                           'id_subpartes' AS source_table
                      FROM id_subpartes
                     WHERE "BQR"=?
                    ''',
                    (identifier,),
                )
        elif source == 'id_ckd':
            if isinstance(identifier, int):
                cur.execute("SELECT *, 'id_ckd' AS source_table FROM id_ckd WHERE id=?", (identifier,))
            else:
                cur.execute("SELECT *, 'id_ckd' AS source_table FROM id_ckd WHERE bqr=?", (identifier,))
        else:
            if isinstance(identifier, int):
                cur.execute("SELECT *, 'id_ckd' AS source_table FROM id_ckd WHERE id=?", (identifier,))
                row = cur.fetchone()
                if row:
                    return row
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
                           COALESCE("Qtd_Subparte", 0) AS qtde,
                           COALESCE(status_registro, 'ATIVO') AS status_registro,
                           COALESCE(cancelado_em, '') AS cancelado_em,
                           COALESCE(cancelado_por, '') AS cancelado_por,
                           'id_subpartes' AS source_table
                      FROM id_subpartes
                     WHERE id=?
                    ''',
                    (identifier,),
                )
            else:
                cur.execute("SELECT *, 'id_ckd' AS source_table FROM id_ckd WHERE bqr=?", (identifier,))
                row = cur.fetchone()
                if row:
                    return row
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
                           COALESCE("Qtd_Subparte", 0) AS qtde,
                           COALESCE(status_registro, 'ATIVO') AS status_registro,
                           COALESCE(cancelado_em, '') AS cancelado_em,
                           COALESCE(cancelado_por, '') AS cancelado_por,
                           'id_subpartes' AS source_table
                      FROM id_subpartes
                     WHERE "BQR"=?
                    ''',
                    (identifier,),
                )
        return cur.fetchone()
    finally:
        conn.close()
