"""Registro Geral: listar, exportar, editar e apagar linhas de qualquer tabela dos bancos (sem HTTP).

Usado pelas rotas em app/routes/banco_dados/registro_geral.py. As permissões (403) ficam na rota.
`validar_tabela(system_key, table_name)` e `conectar(system_key)` vêm da rota (os testes trocam esses nomes lá)."""
from __future__ import annotations

from io import BytesIO
from typing import Any

from openpyxl import Workbook

from app.common.excel import XLSX_MIMETYPE, texto_seguro
from app.dms_status import (
    DMS_AGREED_SOURCE_STATUSES,
    DMS_CHANGAN_AGREED_SOURCE_STATUSES,
    DMS_SENT_SOURCE_STATUSES,
    is_dms_agreed_status,
    is_dms_sent_status,
    normalize_dms_status,
)
from app.services.banco_dados.registro_geral import (
    _exportable_columns,
    _normalize_dms_output_row,
    _quote_identifier,
    _table_columns,
)


def _tabela(system_key: str, table_name: str, validar_tabela):
    """(tabela_segura, None) ou (None, (corpo, status)) quando a tabela não existe ou é inválida."""
    try:
        return validar_tabela(system_key, table_name), None
    except KeyError as exc:
        return None, ({'ok': False, 'error': str(exc)}, 404)
    except ValueError:
        return None, ({'ok': False, 'error': 'Tabela inválida.'}, 400)


def exportar(system_key: str, table_name: str, *, validar_tabela, conectar, eh_fornecedor_dms, DMS_SUPPLIER_TABLES):
    """XLSX com todas as linhas; 200 devolve os argumentos de send_file."""
    safe_table, erro = _tabela(system_key, table_name, validar_tabela)
    if erro:
        return erro
    conn = conectar(system_key)
    try:
        cur = conn.cursor()
        columns = _exportable_columns(_table_columns(cur, safe_table))
        quoted_columns = ', '.join(_quote_identifier(column) for column in columns)
        cur.execute(f'SELECT {quoted_columns} FROM {_quote_identifier(safe_table)} ORDER BY rowid ASC')
        rows = cur.fetchall()
    finally:
        conn.close()

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = safe_table[:31] or 'Sheet1'
    rotulos = DMS_SUPPLIER_TABLES.get(safe_table, {}).get('labels', {}) if eh_fornecedor_dms(system_key, safe_table) else {}
    worksheet.append([rotulos.get(column, column) for column in columns])
    for row in rows:
        worksheet.append([
            texto_seguro(
                normalize_dms_status(row[column])
                if (
                    eh_fornecedor_dms(system_key, safe_table)
                    and column == DMS_SUPPLIER_TABLES[safe_table]['status_column']
                )
                else row[column]
            )
            for column in columns
        ])
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return {
        'path_or_file': output,
        'as_attachment': True,
        'download_name': f'{safe_table}.xlsx',
        'mimetype': XLSX_MIMETYPE,
    }, 200


def listar(system_key: str, table_name: str, args, *, validar_tabela, conectar, eh_fornecedor_dms, DMS_SUPPLIER_TABLES):
    try:
        safe_table = validar_tabela(system_key, table_name)
        limit = max(1, min(int(args.get('limit', 50) or 50), 200))
        offset = max(int(args.get('offset', 0) or 0), 0)
        query = (args.get('q') or '').strip()
    except ValueError:
        return {'ok': False, 'error': 'Parâmetros inválidos.'}, 400
    except KeyError as exc:
        return {'ok': False, 'error': str(exc)}, 404

    conn = conectar(system_key)
    try:
        cur = conn.cursor()
        columns = _table_columns(cur, safe_table)
        where_sql = ''
        params: list[Any] = []
        if query:
            like = f'%{query}%'
            searchable = [f'CAST("{column}" AS TEXT) LIKE ?' for column in columns]
            if searchable:
                conditions = list(searchable)
                params = [like] * len(searchable)
                is_supplier_table = eh_fornecedor_dms(system_key, safe_table)
                aliases = []
                if is_supplier_table and is_dms_agreed_status(query):
                    aliases = [
                        *DMS_AGREED_SOURCE_STATUSES,
                        *DMS_CHANGAN_AGREED_SOURCE_STATUSES,
                        'Agreed',
                    ]
                elif is_supplier_table and is_dms_sent_status(query):
                    aliases = [*DMS_SENT_SOURCE_STATUSES, 'Enviado']
                if aliases:
                    alias_placeholders = ', '.join('?' for _ in aliases)
                    status_column = DMS_SUPPLIER_TABLES[safe_table]['status_column']
                    conditions.append(
                        f'LOWER(TRIM(COALESCE({_quote_identifier(status_column)}, ""))) IN ({alias_placeholders})'
                    )
                    params.extend(value.casefold() for value in aliases)
                where_sql = 'WHERE ' + ' OR '.join(conditions)
        cur.execute(f'SELECT COUNT(1) FROM "{safe_table}" {where_sql}', params)
        total = int(cur.fetchone()[0] or 0)
        cur.execute(
            f'SELECT rowid AS _row_id, * FROM "{safe_table}" {where_sql} ORDER BY rowid DESC LIMIT ? OFFSET ?',
            params + [limit, offset],
        )
        items = [dict(row) for row in cur.fetchall()]
        if eh_fornecedor_dms(system_key, safe_table):
            status_column = DMS_SUPPLIER_TABLES[safe_table]['status_column']
            items = [_normalize_dms_output_row(item, status_column) for item in items]
        return {
            'ok': True,
            'system': system_key,
            'table': safe_table,
            'columns': columns,
            'labels': (DMS_SUPPLIER_TABLES.get(safe_table, {}).get('labels', {}) if eh_fornecedor_dms(system_key, safe_table) else {}),
            'items': items,
            'total': total,
            'limit': limit,
            'offset': offset,
        }, 200
    finally:
        conn.close()


def atualizar(system_key: str, table_name: str, row_id: int, data: dict, *, validar_tabela, conectar):
    safe_table, erro = _tabela(system_key, table_name, validar_tabela)
    if erro:
        return erro
    conn = conectar(system_key)
    try:
        cur = conn.cursor()
        columns = _table_columns(cur, safe_table)
        fields = []
        params: list[Any] = []
        for key, value in data.items():
            if key in columns:
                fields.append(f'"{key}" = ?')
                params.append(value)
        if not fields:
            return {'ok': False, 'error': 'Nenhum campo válido para atualizar.'}, 400
        params.append(row_id)
        cur.execute(f'UPDATE "{safe_table}" SET {", ".join(fields)} WHERE rowid = ?', params)
        conn.commit()
        if cur.rowcount == 0:
            return {'ok': False, 'error': 'Linha não encontrada.'}, 404
        return {'ok': True}, 200
    finally:
        conn.close()


def excluir(system_key: str, table_name: str, row_id: int, *, validar_tabela, conectar):
    safe_table, erro = _tabela(system_key, table_name, validar_tabela)
    if erro:
        return erro
    conn = conectar(system_key)
    try:
        cur = conn.cursor()
        cur.execute(f'DELETE FROM "{safe_table}" WHERE rowid = ?', (row_id,))
        conn.commit()
        if cur.rowcount == 0:
            return {'ok': False, 'error': 'Linha não encontrada.'}, 404
        return {'ok': True}, 200
    finally:
        conn.close()


def excluir_em_lote(system_key: str, table_name: str, payload: dict, *, validar_tabela, conectar):
    safe_table, erro = _tabela(system_key, table_name, validar_tabela)
    if erro:
        return erro
    row_ids: list[int] = []
    for item in payload.get('row_ids') or []:
        try:
            parsed = int(item)
        except Exception:
            continue
        if parsed > 0 and parsed not in row_ids:
            row_ids.append(parsed)
    if not row_ids:
        return {'ok': False, 'error': 'Nenhuma linha válida foi informada.'}, 400

    conn = conectar(system_key)
    try:
        cur = conn.cursor()
        placeholders = ','.join(['?'] * len(row_ids))
        cur.execute(f'DELETE FROM "{safe_table}" WHERE rowid IN ({placeholders})', row_ids)
        deleted = cur.rowcount
        conn.commit()
        return {'ok': True, 'deleted': deleted}, 200
    finally:
        conn.close()


def limpar(system_key: str, table_name: str, *, validar_tabela, conectar):
    safe_table, erro = _tabela(system_key, table_name, validar_tabela)
    if erro:
        return erro
    conn = conectar(system_key)
    try:
        cur = conn.cursor()
        cur.execute(f'DELETE FROM {_quote_identifier(safe_table)}')
        deleted = cur.rowcount
        cur.execute('DELETE FROM sqlite_sequence WHERE name=?', (safe_table,))
        conn.commit()
        return {'ok': True, 'deleted': deleted}, 200
    finally:
        conn.close()
