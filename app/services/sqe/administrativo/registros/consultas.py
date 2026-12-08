"""Regras de negocio de sqe > administrativo > registros > consultas (sem HTTP).

Usado pelas rotas em app/routes/sqe/administrativo/registros/consultas.py; pode ser testado sem Flask."""
from __future__ import annotations
from app.common.dates import safe_iso_date as _safe_iso_date
from app.common.text import search_terms as _search_terms
from app.common.sql import table_exists as _table_exists
import sqlite3


def _base_rows_sql(table_name: str, cur: sqlite3.Cursor) -> str:
        if table_name == 'id_ckd':
                parts = [
                        '''
                        SELECT
                                id,
                                COALESCE(bqr, '') AS bqr,
                                COALESCE(tipo_id, '') AS tipo_id,
                                COALESCE(data, '') AS data,
                                COALESCE(colaborador, '') AS colaborador,
                                COALESCE(marca, '') AS marca,
                                COALESCE(modelo, '') AS modelo,
                                COALESCE(part_number, '') AS part_number,
                                COALESCE(part_name, '') AS part_name,
                                COALESCE(qtde, 0) AS qtde,
                                COALESCE(teste_aba, '') AS teste_aba,
                                COALESCE(resultado_aba, '') AS resultado_aba,
                                COALESCE(status_registro, '') AS status_registro,
                                COALESCE(id_ano, 0) AS id_ano,
                                COALESCE(ano, 0) AS ano,
                                COALESCE(lote, '') AS lote,
                                COALESCE(lote_case, '') AS lote_case,
                                COALESCE(origem, '') AS origem,
                                COALESCE(grupo_falha, '') AS grupo_falha,
                                COALESCE(modo_falha, '') AS modo_falha,
                                COALESCE(descricao_problema, '') AS descricao_problema,
                                COALESCE(titulo_concatenado, '') AS titulo_concatenado,
                                'id_ckd' AS source_table
                            FROM id_ckd
                        '''
                ]
                if _table_exists(cur, 'id_subpartes'):
                        parts.append(
                                '''
                                SELECT
                                        id,
                                        COALESCE("BQR", '') AS bqr,
                                        'SUB-PARTES' AS tipo_id,
                                        COALESCE("Data", '') AS data,
                                        COALESCE("Colaborador", '') AS colaborador,
                                        COALESCE("Marca", '') AS marca,
                                        COALESCE("Modelo", '') AS modelo,
                                        COALESCE("part_number", '') AS part_number,
                                        COALESCE("part_name", '') AS part_name,
                                        COALESCE("Qtd_Subparte", 0) AS qtde,
                                        '' AS teste_aba,
                                        '' AS resultado_aba,
                                        COALESCE(status_registro, 'ATIVO') AS status_registro,
                                        id AS id_ano,
                                        CASE
                                            WHEN COALESCE("Data", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*'
                                            THEN CAST(substr("Data", 7, 4) AS INTEGER)
                                            WHEN COALESCE("Data", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                                            THEN CAST(substr("Data", 1, 4) AS INTEGER)
                                            ELSE 0
                                        END AS ano,
                                        COALESCE("Lote", '') AS lote,
                                        '' AS lote_case,
                                        '' AS origem,
                                        '' AS grupo_falha,
                                        '' AS modo_falha,
                                        COALESCE("Motivo", '') AS descricao_problema,
                                        (COALESCE("BQR", '') || ' ' || COALESCE("part_number", '') || ' ' || COALESCE("part_name", '')) AS titulo_concatenado,
                                        'id_subpartes' AS source_table
                                    FROM id_subpartes
                                '''
                        )
                return '\nUNION ALL\n'.join(parts)

        if table_name == 'id_ckd_arquivo':
                parts = [
                        '''
                        SELECT
                                id,
                                COALESCE(bqr, '') AS bqr,
                                COALESCE(tipo_id, '') AS tipo_id,
                                COALESCE(data, '') AS data,
                                COALESCE(colaborador, '') AS colaborador,
                                COALESCE(marca, '') AS marca,
                                COALESCE(modelo, '') AS modelo,
                                COALESCE(part_number, '') AS part_number,
                                COALESCE(part_name, '') AS part_name,
                                COALESCE(qtde, 0) AS qtde,
                                COALESCE(teste_aba, '') AS teste_aba,
                                COALESCE(resultado_aba, '') AS resultado_aba,
                                COALESCE(status_registro, '') AS status_registro,
                                COALESCE(id_ano, 0) AS id_ano,
                                COALESCE(ano, 0) AS ano,
                                COALESCE(lote, '') AS lote,
                                COALESCE(lote_case, '') AS lote_case,
                                COALESCE(origem, '') AS origem,
                                COALESCE(grupo_falha, '') AS grupo_falha,
                                COALESCE(modo_falha, '') AS modo_falha,
                                COALESCE(descricao_problema, '') AS descricao_problema,
                                COALESCE(titulo_concatenado, '') AS titulo_concatenado,
                                'id_ckd_arquivo' AS source_table
                            FROM id_ckd_arquivo
                        '''
                ]
                if _table_exists(cur, 'id_subpartes_arquivo'):
                        parts.append(
                                '''
                                SELECT
                                        id,
                                        COALESCE("BQR", '') AS bqr,
                                        'SUB-PARTES' AS tipo_id,
                                        COALESCE("Data", '') AS data,
                                        COALESCE("Colaborador", '') AS colaborador,
                                        COALESCE("Marca", '') AS marca,
                                        COALESCE("Modelo", '') AS modelo,
                                        COALESCE("part_number", '') AS part_number,
                                        COALESCE("part_name", '') AS part_name,
                                        COALESCE("Qtd_Subparte", 0) AS qtde,
                                        '' AS teste_aba,
                                        '' AS resultado_aba,
                                        COALESCE(status_registro, 'ATIVO') AS status_registro,
                                        id AS id_ano,
                                        CASE
                                            WHEN COALESCE("Data", '') GLOB '[0-9][0-9]/[0-9][0-9]/[0-9][0-9][0-9][0-9]*'
                                            THEN CAST(substr("Data", 7, 4) AS INTEGER)
                                            WHEN COALESCE("Data", '') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]*'
                                            THEN CAST(substr("Data", 1, 4) AS INTEGER)
                                            ELSE 0
                                        END AS ano,
                                        COALESCE("Lote", '') AS lote,
                                        '' AS lote_case,
                                        '' AS origem,
                                        '' AS grupo_falha,
                                        '' AS modo_falha,
                                        COALESCE("Motivo", '') AS descricao_problema,
                                        (COALESCE("BQR", '') || ' ' || COALESCE("part_number", '') || ' ' || COALESCE("part_name", '')) AS titulo_concatenado,
                                        'id_subpartes_arquivo' AS source_table
                                    FROM id_subpartes_arquivo
                                '''
                        )
                return '\nUNION ALL\n'.join(parts)

        raise ValueError('Tabela inválida para listagem de registros.')


def _build_where_clause(args, *, DATE_SQL_EXPR, _canonical_tipo) -> tuple[str, list]:
    where_parts = []
    params: list = []
    query = (args.get('q') or '').strip()
    tipo = _canonical_tipo(args.get('tipo') or '')
    marca = (args.get('marca') or '').strip()
    colaborador = (args.get('colaborador') or '').strip()
    status_registro = (args.get('status') or '').strip()
    date_from = _safe_iso_date(args.get('date_from') or '')
    date_to = _safe_iso_date(args.get('date_to') or '')

    if query:
        for term in _search_terms(query):
            like = f'%{term}%'
            term_parts = [
                'bqr LIKE ?',
                'part_number LIKE ?',
                'part_name LIKE ?',
                'modelo LIKE ?',
                'marca LIKE ?',
                'colaborador LIKE ?',
                'lote LIKE ?',
                'lote_case LIKE ?',
                'grupo_falha LIKE ?',
                'modo_falha LIKE ?',
                'descricao_problema LIKE ?',
                'titulo_concatenado LIKE ?',
            ]
            term_params = [like] * len(term_parts)
            if term.isdigit():
                term_parts.extend(['CAST(id AS TEXT)=?', 'CAST(IFNULL(id_ano, 0) AS TEXT)=?'])
                term_params.extend([term, term])
            where_parts.append('(' + ' OR '.join(term_parts) + ')')
            params.extend(term_params)

    if tipo and tipo != 'TODOS':
        where_parts.append('tipo_id = ?')
        params.append(tipo)
    if marca:
        where_parts.append('UPPER(COALESCE(marca, "")) = UPPER(?)')
        params.append(marca)
    if colaborador:
        where_parts.append('UPPER(COALESCE(colaborador, "")) = UPPER(?)')
        params.append(colaborador)
    if status_registro:
        where_parts.append('UPPER(COALESCE(status_registro, "")) = UPPER(?)')
        params.append(status_registro)
    if date_from:
        where_parts.append(f'{DATE_SQL_EXPR} >= ?')
        params.append(date_from)
    if date_to:
        where_parts.append(f'{DATE_SQL_EXPR} <= ?')
        params.append(date_to)

    where = ('WHERE ' + ' AND '.join(where_parts)) if where_parts else ''
    return where, params


def _order_clause(args, *, SORT_COLUMNS) -> str:
    sort_by = (args.get('sort_by') or 'id').strip().lower()
    sort_dir = (args.get('sort_dir') or 'desc').strip().lower()
    if sort_dir not in ('asc', 'desc'):
        sort_dir = 'desc'
    sort_expr = SORT_COLUMNS.get(sort_by, SORT_COLUMNS['id'])
    return f'ORDER BY {sort_expr} {sort_dir.upper()}, id DESC'


def _fetch_filter_options(cur: sqlite3.Cursor, base_sql: str, *, CANONICAL_TYPES) -> dict:
    def distinct_values(column_name: str) -> list[str]:
        cur.execute(
            f"""
            SELECT DISTINCT {column_name}
              FROM ({base_sql}) src
             WHERE COALESCE(TRIM({column_name}), '') <> ''
             ORDER BY UPPER({column_name}) ASC
            """
        )
        return [str(row[0]).strip() for row in cur.fetchall() if row[0] is not None and str(row[0]).strip()]

    cur.execute(f"SELECT DISTINCT ano FROM ({base_sql}) src WHERE IFNULL(ano, 0) > 0 ORDER BY ano DESC")
    anos = [int(row[0]) for row in cur.fetchall() if row[0]]
    tipos = [item for item in distinct_values('tipo_id') if item]
    ordered_tipos = [tipo for tipo in CANONICAL_TYPES if tipo in tipos] + [tipo for tipo in tipos if tipo not in CANONICAL_TYPES]
    return {
        'tipos': ordered_tipos,
        'marcas': distinct_values('marca'),
        'colaboradores': distinct_values('colaborador'),
        'statuses': distinct_values('status_registro'),
        'anos': anos,
    }
