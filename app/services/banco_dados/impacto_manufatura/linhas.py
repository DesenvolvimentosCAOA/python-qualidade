"""Banco de Dados > Impacto Manufatura: ações sobre linhas (sem HTTP).

Usado pelas rotas em app/routes/banco_dados/impacto_manufatura/rotas_sgq.py e rotas_paradas.py. Permissões (403) e
`ensure_impacto_tables` ficam na rota; `connect` e os auxiliares do pacote vêm da rota (os testes trocam esses nomes lá)."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any

from app.common.sql import rotular_linha

from app.services.banco_dados.impacto_manufatura.base import (
    IMPACTO_JOB_VERSIONS,
    MASTER_DISPOSITIONS,
    MASTER_EDITABLE_COLUMNS,
    MASTER_FILTER_COLUMNS,
    MASTER_RESPONSIBLE_BUILDINGS,
    MASTER_TABLE,
    MASTER_UNEVALUATED_LABEL,
    PARADAS_COLUMNS,
    PARADAS_TABLE,
    SOURCE_DEDUPE_COLUMN,
    SOURCE_FILTER_COLUMNS,
    _cell_value,
    _format_impacto_datetime,
    _normalize_header,
    _quote,
)
from app.services.banco_dados.impacto_manufatura.consultas import _safe_job_image_url
from app.services.banco_dados.impacto_manufatura.schema import _column_by_normalized


def listar_linhas(table_key: str, args, *, connect, resolver_tabela, sincronizar_melhorias):
    """Linhas paginadas das tabelas do Impacto (fontes SGQ e Master) com filtros e opções. Devolve (corpo, status)."""
    try:
        table_name, columns, editable = resolver_tabela(table_key)
        page = max(1, int(args.get('page', 1) or 1))
        per_page = max(10, min(100, int(args.get('per_page', 25) or 25)))
    except KeyError as exc:
        return {'ok': False, 'error': str(exc)}, 404
    except ValueError:
        return {'ok': False, 'error': 'Parâmetros inválidos.'}, 400

    is_master = str(table_key or '').strip().lower() == 'master'
    date_column = next(
        (column for column in columns if _normalize_header(column) in {'data', 'userdata'}),
        None,
    )
    sort_by = str(args.get('sort_by') or 'rowid').strip().lower()
    sort_dir = str(args.get('sort_dir') or 'desc').strip().lower()
    if sort_by not in {'rowid', 'data'} or sort_dir not in {'asc', 'desc'}:
        return {'ok': False, 'error': 'Ordenação inválida.'}, 400
    if sort_by == 'data' and not date_column:
        sort_by = 'rowid'

    include_filters = str(args.get('include_filters', '1') or '1').strip().lower() not in {
        '0', 'false', 'nao', 'não',
    }
    if is_master:
        sincronizar_melhorias()
    query = str(args.get('q') or '').strip()
    clauses: list[str] = []
    params: list[Any] = []
    if query:
        clauses.append('(' + ' OR '.join(f'CAST({_quote(column)} AS TEXT) LIKE ?' for column in columns) + ')')
        params = [f'%{query}%'] * len(columns)
    if is_master and 'Data' in columns:
        date_filter = str(args.get('date') or '').strip()
        if date_filter:
            try:
                parsed_date = datetime.strptime(date_filter, '%Y-%m-%d')
            except ValueError:
                return {'ok': False, 'error': 'Data de filtro inválida.'}, 400
            clauses.append(
                f'(SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 1, 10)=? OR '
                f'SUBSTR(TRIM(COALESCE({_quote("Data")}, "")), 1, 10)=?)'
            )
            params.extend([parsed_date.strftime('%Y-%m-%d'), parsed_date.strftime('%d/%m/%Y')])
    if is_master:
        for parameter, column in MASTER_FILTER_COLUMNS.items():
            value = str(args.get(parameter) or '').strip()
            if not value:
                continue
            if parameter == 'status_melhoria' and _normalize_header(value) == 'naoavaliado':
                clauses.append(f'TRIM(COALESCE({_quote(column)}, ""))=""')
            else:
                clauses.append(f'COALESCE({_quote(column)}, "")=?')
                params.append(value)
    else:
        if date_column:
            date_expression = (
                f'CASE '
                f'WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 5, 1) = "-" '
                f'THEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 1, 10) '
                f'WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 3, 1) = "/" '
                f'THEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 7, 4) || "-" || '
                f'SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 4, 2) || "-" || '
                f'SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 1, 2) '
                f'ELSE "" END'
            )
            for parameter, operator in (('date_start', '>='), ('date_end', '<=')):
                value = str(args.get(parameter) or '').strip()
                if not value:
                    continue
                try:
                    parsed_date = datetime.strptime(value, '%Y-%m-%d').strftime('%Y-%m-%d')
                except ValueError:
                    return {'ok': False, 'error': 'Período de filtro inválido.'}, 400
                clauses.append(f'({date_expression}) {operator} ?')
                params.append(parsed_date)
        for parameter, column in SOURCE_FILTER_COLUMNS.items():
            actual_column = _column_by_normalized(columns, _normalize_header(column))
            if not actual_column:
                continue
            value = str(args.get(parameter) or '').strip()
            if not value:
                continue
            clauses.append(f'COALESCE({_quote(actual_column)}, "")=?')
            params.append(value)
    where_sql = 'WHERE ' + ' AND '.join(clauses) if clauses else ''
    sort_direction_sql = 'ASC' if sort_dir == 'asc' else 'DESC'
    if sort_by == 'data' and date_column:
        normalized_date_sql = (
            f'CASE '
            f'WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 5, 1) = "-" '
            f'THEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 1, 10) || '
            f'CASE WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 11, 1) IN (" ", "T") '
            f'THEN " " || SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 12, 8) ELSE "" END '
            f'WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 3, 1) = "/" '
            f'THEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 7, 4) || "-" || '
            f'SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 4, 2) || "-" || '
            f'SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 1, 2) || '
            f'CASE WHEN SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 11, 1) IN (" ", "T") '
            f'THEN " " || SUBSTR(TRIM(COALESCE({_quote(date_column)}, "")), 12, 8) ELSE "" END '
            f'ELSE "" END'
        )
        order_sql = (
            f'CASE WHEN TRIM(COALESCE({_quote(date_column)}, "")) = "" THEN 1 ELSE 0 END ASC, '
            f'{normalized_date_sql} {sort_direction_sql}, rowid {sort_direction_sql}'
        )
    else:
        order_sql = f'rowid {sort_direction_sql}'

    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM {_quote(table_name)} {where_sql}', params)
        total = int(cur.fetchone()[0] or 0)
        evaluation_summary = {}
        if is_master:
            status_expression = f'TRIM(COALESCE({_quote("status_melhoria")}, ""))'
            cur.execute(
                f'''
                SELECT
                    COUNT(1) AS total,
                    SUM(CASE WHEN {status_expression} <> '' THEN 1 ELSE 0 END) AS evaluated,
                    SUM(CASE
                        WHEN {status_expression} <> ''
                         AND LOWER({status_expression}) <> 'sem tratativa'
                        THEN 1 ELSE 0
                    END) AS treated
                FROM {_quote(table_name)}
                {where_sql}
                ''',
                params,
            )
            summary_row = cur.fetchone()
            evaluation_summary = {
                'total': int(summary_row['total'] or 0) if summary_row else 0,
                'evaluated': int(summary_row['evaluated'] or 0) if summary_row else 0,
                'treated': int(summary_row['treated'] or 0) if summary_row else 0,
            }
        pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, pages)
        offset = (page - 1) * per_page
        cur.execute(
            f'SELECT rowid AS "_row_id", * FROM {_quote(table_name)} {where_sql} '
            f'ORDER BY {order_sql} LIMIT ? OFFSET ?',
            params + [per_page, offset],
        )
        items = [rotular_linha(dict(row), columns) for row in cur.fetchall()]
        display_date_column = next(
            (column for column in columns if _normalize_header(column) in {'data', 'userdata'}),
            None,
        )
        if display_date_column:
            for item in items:
                item[display_date_column] = _format_impacto_datetime(item.get(display_date_column))
        filter_options = {}
        if include_filters and is_master:
            for parameter, column in MASTER_FILTER_COLUMNS.items():
                cur.execute(
                    f'SELECT DISTINCT {_quote(column)} FROM {_quote(MASTER_TABLE)} '
                    f'WHERE TRIM(COALESCE({_quote(column)}, "")) <> "" ORDER BY {_quote(column)} ASC'
                )
                filter_options[parameter] = [str(row[0]) for row in cur.fetchall()]
                if parameter == 'status_melhoria':
                    filter_options[parameter].insert(0, MASTER_UNEVALUATED_LABEL)
        elif include_filters:
            for parameter, column in SOURCE_FILTER_COLUMNS.items():
                actual_column = _column_by_normalized(columns, _normalize_header(column))
                if not actual_column:
                    continue
                cur.execute(
                    f'SELECT DISTINCT {_quote(actual_column)} FROM {_quote(table_name)} '
                    f'WHERE TRIM(COALESCE({_quote(actual_column)}, "")) <> "" '
                    f'ORDER BY {_quote(actual_column)} ASC'
                )
                filter_options[parameter] = [str(row[0]) for row in cur.fetchall()]
    finally:
        conn.close()

    return {
        'ok': True,
        'table': table_name,
        'columns': columns,
        'editable': editable,
        'items': items,
        'total': total,
        'page': min(page, pages),
        'pages': pages,
        'per_page': per_page,
        'sort_by': sort_by,
        'sort_dir': sort_dir,
        'counts': {},
        'evaluation_summary': evaluation_summary,
        'filters': filter_options,
        'filters_included': include_filters,
        'filter_columns': list(MASTER_FILTER_COLUMNS if is_master else SOURCE_FILTER_COLUMNS),
    }, 200


def listar_pecas_job(args, *, connect, catalogo_cte):
    """Peças dos JOBs por versão (catálogo CTE), com busca e paginação. Devolve (corpo, status)."""

    version = str(args.get('version') or '').strip().upper()
    if version and version not in IMPACTO_JOB_VERSIONS:
        return {'ok': False, 'error': 'Versão de JOB inválida.'}, 400
    try:
        page = max(1, int(args.get('page', 1) or 1))
        per_page = max(12, min(60, int(args.get('per_page', 24) or 24)))
    except ValueError:
        return {'ok': False, 'error': 'Paginação inválida.'}, 400

    selected_versions = [version] if version else list(IMPACTO_JOB_VERSIONS)
    include_nc = str(args.get('include_nc') or '').strip().lower() in {
        '1', 'true', 'yes', 'sim',
    }
    query = str(args.get('q') or '').strip()
    search_sql = ''
    search_params: list[str] = []
    if query:
        search_sql = (
            'WHERE part_number LIKE ? OR part_name LIKE ? OR '
            'part_name_eng LIKE ? OR job_versions LIKE ?'
        )
        search_params = [f'%{query}%'] * 4

    conn = connect()
    try:
        cur = conn.cursor()
        cte, cte_params = catalogo_cte(cur, selected_versions, include_nc=include_nc)
        cur.execute(
            f'{cte} SELECT COUNT(1) FROM job_parts {search_sql}',
            cte_params + search_params,
        )
        total = int(cur.fetchone()[0] or 0)
        pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, pages)
        offset = (page - 1) * per_page
        cur.execute(
            f'''
            {cte}
            SELECT version, part_number, part_name, part_name_eng, image_url, job_versions
            FROM job_parts
            {search_sql}
            ORDER BY version, part_number COLLATE NOCASE
            LIMIT ? OFFSET ?
            ''',
            cte_params + search_params + [per_page, offset],
        )
        items = []
        for row in cur.fetchall():
            item = dict(row)
            item['image_url'] = _safe_job_image_url(item.get('image_url'))
            item['job_versions'] = [
                token.strip()
                for token in str(item.get('job_versions') or '').split(',')
                if token.strip()
            ]
            items.append(item)
    finally:
        conn.close()

    return {
        'ok': True,
        'items': items,
        'versions': list(IMPACTO_JOB_VERSIONS),
        'selected_version': version,
        'include_nc': include_nc,
        'total': total,
        'page': page,
        'pages': pages,
        'per_page': per_page,
    }, 200


def atualizar_master(row_id: int, payload: dict, *, connect, resolver_bqr, truthy):
    """Classifica/edita uma linha da Master (BQR, Status Melhoria, BP). Devolve (corpo, status)."""
    updates = {column: _cell_value(payload.get(column)) for column in MASTER_EDITABLE_COLUMNS if column in payload}
    classification = _normalize_header(payload.get('classification'))
    if classification:
        classification = {
            'melhoria': 'melhoria',
            'improcedente': 'improcedente',
            'outroresponsavel': 'outro_responsavel',
            'falhapontual': 'falha_pontual',
            'liberacaoqa': 'liberacao_qa',
        }.get(classification, '')
        if classification not in MASTER_DISPOSITIONS:
            return {'ok': False, 'error': 'Classifica\u00e7\u00e3o inv\u00e1lida.'}, 400

        if classification == 'improcedente':
            updates['BQR'] = 'Improcedente'
            updates['Status Melhoria'] = 'Improcedente'
            updates['BP'] = ''
        elif classification == 'falha_pontual':
            updates['BQR'] = 'Falha Pontual'
            updates['Status Melhoria'] = 'Sem Tratativa'
            updates['BP'] = ''
        elif classification == 'liberacao_qa':
            updates['BQR'] = 'Liberação (QA)'
            updates['Status Melhoria'] = 'Liberação c/ Critério'
            updates['BP'] = ''
        elif classification == 'outro_responsavel':
            building_token = _normalize_header(payload.get('responsible_building'))
            building = next(
                (item for item in MASTER_RESPONSIBLE_BUILDINGS if _normalize_header(item) == building_token),
                '',
            )
            if not building:
                return {
                    'ok': False,
                    'error': 'Selecione um pr\u00e9dio respons\u00e1vel v\u00e1lido.',
                }, 400
            updates['BQR'] = 'Outro Respons\u00e1vel'
            updates['Status Melhoria'] = 'Problema Processo'
            updates['BP'] = building
        elif not updates.get('BQR'):
            return {'ok': False, 'error': 'Selecione o BQR de melhoria.'}, 400
    if not updates:
        return {'ok': False, 'error': 'Nenhum campo editável foi informado.'}, 400
    if 'BQR' in updates and classification not in {
        'improcedente', 'outro_responsavel', 'falha_pontual', 'liberacao_qa',
    }:
        if not updates['BQR']:
            updates['Status Melhoria'] = ''
            updates['BP'] = ''
        else:
            part_number = updates.get('Part Number', '')
            stored_bqr = ''
            lookup_conn = connect()
            try:
                lookup_cur = lookup_conn.cursor()
                lookup_cur.execute(
                    f'SELECT {_quote("part_number")}, {_quote("BQR")} FROM {_quote(MASTER_TABLE)} WHERE rowid=?',
                    (row_id,),
                )
                lookup_row = lookup_cur.fetchone()
                if lookup_row:
                    stored_bqr = str(lookup_row['BQR'] or '').strip()
                    if not part_number:
                        part_number = str(lookup_row['Part Number'] or '').strip()
            finally:
                lookup_conn.close()
            manual = truthy(payload.get('manual_bqr'))
            selected_bqr, is_manual = resolver_bqr(
                updates['BQR'], part_number, manual=manual, current_bqr=stored_bqr,
            )
            if not selected_bqr:
                return {
                    'ok': False,
                    'error': (
                        'O BQR selecionado não está nas listas de melhoria.' if manual
                        else 'O BQR selecionado não corresponde ao Part Number informado.'
                    ),
                }, 400
            if is_manual and 'Part Number' in updates and not updates['Part Number']:
                updates['Part Number'] = selected_bqr.get('part_number', '')
            updates['BQR'] = selected_bqr['bqr']
            updates['Status Melhoria'] = selected_bqr['status_melhoria']
            updates['BP'] = selected_bqr['bp']
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f'UPDATE {_quote(MASTER_TABLE)} SET {", ".join(f"{_quote(column)}=?" for column in updates)} WHERE rowid=?',
            list(updates.values()) + [row_id],
        )
        conn.commit()
        if cur.rowcount == 0:
            return {'ok': False, 'error': 'Registro Master não encontrado.'}, 404
        return {'ok': True, 'row_id': row_id, 'updated': updates}, 200
    finally:
        conn.close()


def criar_parada(payload: dict, *, connect, paradas_payload, classificar, chave_dedupe):
    """Cadastra uma parada de linha. Devolve (corpo, status)."""
    values = paradas_payload(payload)
    values, error = classificar(
        values,
        payload,
        part_column='Part_Number',
        part_name_column='Part_Name',
        status_column='Status_Melhoria',
    )
    if error:
        return {'ok': False, 'error': error}, 400
    conn = connect()
    try:
        cur = conn.cursor()
        dedupe_key = chave_dedupe(values)
        cur.execute(
            f'INSERT INTO {_quote(PARADAS_TABLE)} '
            f'({", ".join(_quote(column) for column in PARADAS_COLUMNS)}, {_quote(SOURCE_DEDUPE_COLUMN)}) '
            f'VALUES ({", ".join("?" for _ in PARADAS_COLUMNS)}, ?)',
            [values[column] for column in PARADAS_COLUMNS] + [dedupe_key],
        )
        row_id = int(cur.lastrowid)
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        return {'ok': False, 'error': 'Esta parada de linha já está cadastrada.'}, 409
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {'ok': True, 'row_id': row_id, 'message': 'Parada de linha cadastrada com sucesso.'}, 200


def atualizar_parada(row_id: int, payload: dict, *, connect, paradas_payload, classificar, bqr_atual, chave_dedupe):
    """Atualiza uma parada de linha. Devolve (corpo, status)."""
    if row_id < 1:
        return {'ok': False, 'error': 'Linha inválida.'}, 400
    values = paradas_payload(payload)
    values, error = classificar(
        values,
        payload,
        part_column='Part_Number',
        part_name_column='Part_Name',
        status_column='Status_Melhoria',
        current_bqr=bqr_atual(PARADAS_TABLE, row_id),
    )
    if error:
        return {'ok': False, 'error': error}, 400
    conn = connect()
    try:
        cur = conn.cursor()
        dedupe_key = chave_dedupe(values)
        cur.execute(
            f'UPDATE {_quote(PARADAS_TABLE)} '
            f'SET {", ".join(f"{_quote(column)}=?" for column in PARADAS_COLUMNS)}, '
            f'{_quote(SOURCE_DEDUPE_COLUMN)}=? '
            f'WHERE rowid=?',
            [values[column] for column in PARADAS_COLUMNS] + [dedupe_key, row_id],
        )
        if int(cur.rowcount or 0) != 1:
            conn.rollback()
            return {'ok': False, 'error': 'Registro não encontrado.'}, 404
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        return {'ok': False, 'error': 'A alteração criaria uma parada de linha duplicada.'}, 409
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {'ok': True, 'row_id': row_id, 'message': 'Parada de linha atualizada com sucesso.'}, 200


def excluir_parada(row_id: int, *, connect):
    """Remove uma parada de linha. Devolve (corpo, status)."""
    if row_id < 1:
        return {'ok': False, 'error': 'Linha inválida.'}, 400
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(f'DELETE FROM {_quote(PARADAS_TABLE)} WHERE rowid=?', (row_id,))
        if int(cur.rowcount or 0) != 1:
            conn.rollback()
            return {'ok': False, 'error': 'Registro não encontrado.'}, 404
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {'ok': True, 'message': 'Parada de linha removida com sucesso.'}, 200
