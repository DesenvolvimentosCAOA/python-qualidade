"""Regras de negocio de fqe > importados: Job CBUs, controle de pedidos e solicitação de peças (sem HTTP).

Usado pelas rotas em app/routes/fqe/importados.py; pode ser testado sem Flask.
`get_conn`, `garantir_schema`, `hoje`, `require_table` e os auxiliares do pacote vêm da rota (os testes trocam esses nomes lá).
Cada função devolve (corpo, status); as exportações devolvem os argumentos de send_file."""
from __future__ import annotations

from datetime import datetime
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from app.common.excel import XLSX_MIMETYPE, texto_seguro
from app.common.text import cell_text as _text
from app.db_sqlite import FQE_JOB_TABLES
from app.services.fqe.importados import (
    JOB_COLUMNS,
    MASTER_TABLE,
    REQUEST_COLUMNS,
    _excel_text,
    _format_fqe_date,
    _insert_rows,
    _prepare_request_item,
    _qtd,
    _quote,
    _read_import_rows,
    _request_query_parts,
    _require_request_version,
    _row_identity,
    _validated_part,
)

SOURCE_TABLES = tuple(table for table in FQE_JOB_TABLES if table != MASTER_TABLE)
TABLE_LABELS = {
    MASTER_TABLE: 'Master FQE',
    'job_fqe_t1e_24lphev': 'T1E 24L PHEV',
    'job_fqe_t18_fl4phev': 'T18 FL4 PHEV',
    'job_fqe_m1d_cbu': 'M1D CBU',
    'job_fqe_avatr_cbu': 'AVATR CBU',
    'job_fqe_c655_phev': 'C655 PHEV',
}


def importar_job(table_name: str, arquivo, modo, *, get_conn, garantir_schema, require_table, rebuild_master, table_counts):
    try:
        table_name = require_table(table_name, source_only=True)
        file_storage = arquivo
        if not file_storage:
            return {'ok': False, 'error': 'Arquivo nao enviado.'}, 400
        mode = _text(modo).lower()
        if mode not in {'replace', 'append'}:
            mode = 'replace'
        rows, skipped = _read_import_rows(file_storage)
        garantir_schema()
        conn = get_conn('fqe')
        try:
            cur = conn.cursor()
            cur.execute('BEGIN IMMEDIATE')
            inserted = 0
            updated = 0
            if mode == 'replace':
                cur.execute(f'DELETE FROM {_quote(table_name)}')
                _insert_rows(cur, table_name, rows)
                inserted = len(rows)
            else:
                columns_sql = ', '.join(_quote(column) for column in JOB_COLUMNS)
                cur.execute(f'SELECT rowid AS _row_id, {columns_sql} FROM {_quote(table_name)}')
                existing = {_row_identity(dict(row)): int(row['_row_id']) for row in cur.fetchall()}
                for row in rows:
                    key = _row_identity(row)
                    row_id = existing.get(key)
                    if row_id:
                        assignments = ', '.join(f'{_quote(column)}=?' for column in JOB_COLUMNS)
                        cur.execute(
                            f'UPDATE {_quote(table_name)} SET {assignments} WHERE rowid=?',
                            [row[column] for column in JOB_COLUMNS] + [row_id],
                        )
                        updated += 1
                    else:
                        _insert_rows(cur, table_name, [row])
                        inserted += 1
            master_total = rebuild_master(cur)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return {
            'ok': True,
            'inserted': inserted,
            'updated': updated,
            'skipped': skipped,
            'master_total': master_total,
            'counts': table_counts(),
        }, 200
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}, 500


def exportar_job(table_name: str, *, get_conn, garantir_schema, require_table):
    try:
        table_name = require_table(table_name)
        garantir_schema()
        conn = get_conn('fqe')
        try:
            cur = conn.cursor()
            columns_sql = ', '.join(_quote(column) for column in JOB_COLUMNS)
            cur.execute(f'SELECT {columns_sql} FROM {_quote(table_name)} ORDER BY rowid')
            rows = cur.fetchall()
        finally:
            conn.close()
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = table_name[:31]
        worksheet.append(list(JOB_COLUMNS))
        for row in rows:
            worksheet.append([texto_seguro(_excel_text(row[column])) for column in JOB_COLUMNS])
        worksheet.freeze_panes = 'A2'
        output = BytesIO()
        workbook.save(output)
        output.seek(0)
        return {
            'path_or_file': output,
            'as_attachment': True,
            'download_name': f'{table_name}.xlsx',
            'mimetype': XLSX_MIMETYPE,
        }, 200
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400


def adicionar_peca(table_name: str, payload: dict, *, get_conn, garantir_schema, require_table, rebuild_master, table_counts):
    try:
        table_name = require_table(table_name, source_only=True)
        part = _validated_part(payload)
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400
    garantir_schema()
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('BEGIN IMMEDIATE')
        columns_sql = ', '.join(_quote(column) for column in JOB_COLUMNS)
        cur.execute(f'SELECT {columns_sql} FROM {_quote(table_name)}')
        identity = _row_identity(part)
        if any(_row_identity(dict(row)) == identity for row in cur.fetchall()):
            conn.rollback()
            return {
                'ok': False,
                'error': f"A peça {part['part_number']} já está cadastrada neste job para o mesmo carro, versão e marca.",
            }, 409
        _insert_rows(cur, table_name, [part])
        master_total = rebuild_master(cur)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {
        'ok': True,
        'part': part,
        'master_total': master_total,
        'counts': table_counts(),
        'message': f"Peça {part['part_number']} cadastrada em {TABLE_LABELS.get(table_name, table_name)}.",
    }, 201


def excluir_linha_job(table_name: str, row_id: int, *, get_conn, garantir_schema, require_table, rebuild_master, table_counts):
    try:
        table_name = require_table(table_name, source_only=True)
        garantir_schema()
        conn = get_conn('fqe')
        try:
            cur = conn.cursor()
            cur.execute('BEGIN IMMEDIATE')
            cur.execute(f'DELETE FROM {_quote(table_name)} WHERE rowid=?', (row_id,))
            deleted = max(int(cur.rowcount or 0), 0)
            master_total = rebuild_master(cur) if deleted else 0
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        if not deleted:
            return {'ok': False, 'error': 'Registro nao encontrado.'}, 404
        return {'ok': True, 'deleted': deleted, 'master_total': master_total, 'counts': table_counts()}, 200
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400


def limpar_job(table_name: str, *, get_conn, garantir_schema, require_table, rebuild_master, table_counts):
    try:
        table_name = require_table(table_name, source_only=True)
        garantir_schema()
        conn = get_conn('fqe')
        try:
            cur = conn.cursor()
            cur.execute('BEGIN IMMEDIATE')
            cur.execute(f'DELETE FROM {_quote(table_name)}')
            deleted = max(int(cur.rowcount or 0), 0)
            master_total = rebuild_master(cur)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return {'ok': True, 'deleted': deleted, 'master_total': master_total, 'counts': table_counts()}, 200
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400


def exportar_pedidos(args, *, get_conn, garantir_schema, hoje):
    garantir_schema()
    where_sql, params = _request_query_parts(args)
    conn = get_conn('fqe')
    try:
        columns_sql = ', '.join(_quote(column) for column in REQUEST_COLUMNS)
        rows = conn.execute(
            f'''SELECT {columns_sql}
                  FROM solicitacao_pecas_cbu
                  {where_sql}
                 ORDER BY rowid DESC''',
            params,
        ).fetchall()
    finally:
        conn.close()

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Pedidos CBU'
    worksheet.freeze_panes = 'A2'
    worksheet.sheet_view.showGridLines = False
    worksheet.append(list(REQUEST_COLUMNS))

    date_columns = {'data_solicitacao', 'data_chegada_pedido'}
    for row in rows:
        values = []
        for column in REQUEST_COLUMNS:
            value = row[column]
            if column in date_columns:
                value = _format_fqe_date(value)
            elif column == 'quantidade':
                value = _qtd(value)
            else:
                value = _excel_text(value)
            values.append(value)
        worksheet.append([texto_seguro(value) for value in values])

    header_fill = PatternFill('solid', fgColor='1F2937')
    header_font = Font(color='FFFFFF', bold=True)
    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
    worksheet.row_dimensions[1].height = 24

    if rows:
        table_ref = f'A1:{get_column_letter(len(REQUEST_COLUMNS))}{len(rows) + 1}'
        excel_table = Table(displayName='PedidosCBU', ref=table_ref)
        excel_table.tableStyleInfo = TableStyleInfo(
            name='TableStyleMedium2',
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        worksheet.add_table(excel_table)
    else:
        worksheet.auto_filter.ref = f'A1:{get_column_letter(len(REQUEST_COLUMNS))}1'

    for index, column in enumerate(REQUEST_COLUMNS, start=1):
        maximum = len(column)
        for cells in worksheet.iter_cols(min_col=index, max_col=index, min_row=2, values_only=True):
            maximum = max([maximum, *(len(str(value or '')) for value in cells)])
        worksheet.column_dimensions[get_column_letter(index)].width = min(max(maximum + 2, 12), 38)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return {
        'path_or_file': output,
        'as_attachment': True,
        'download_name': f'pedidos_cbu_{hoje().replace("-", "")}.xlsx',
        'mimetype': XLSX_MIMETYPE,
    }, 200


def atualizar_pedido(row_id: int, payload: dict, *, get_conn):
    arrival_date = _text(payload.get('data_chegada_pedido'))
    if arrival_date:
        try:
            arrival_date = datetime.strptime(arrival_date[:10], '%Y-%m-%d').strftime('%Y-%m-%d')
        except ValueError:
            return {'ok': False, 'error': 'Data de chegada invalida.'}, 400

    values = {
        'pedido_no': _text(payload.get('pedido_no')),
        'nota_fiscal': _text(payload.get('nota_fiscal')),
        'data_chegada_pedido': arrival_date,
        REQUEST_COLUMNS[-1]: _text(payload.get('observacao')),
        'status_pedido': _text(payload.get('status_pedido')) or 'Solicitado',
    }
    conn = get_conn('fqe')
    try:
        cur = conn.cursor()
        cur.execute('SELECT 1 FROM solicitacao_pecas_cbu WHERE rowid = ?', (row_id,))
        if not cur.fetchone():
            return {'ok': False, 'error': 'Solicitacao nao encontrada.'}, 404
        assignments = ', '.join(f'{_quote(column)} = ?' for column in values)
        cur.execute(
            f'UPDATE solicitacao_pecas_cbu SET {assignments} WHERE rowid = ?',
            [*values.values(), row_id],
        )
        conn.commit()
        columns_sql = ', '.join(_quote(column) for column in REQUEST_COLUMNS)
        cur.execute(
            f'SELECT rowid AS _row_id, {columns_sql} FROM solicitacao_pecas_cbu WHERE rowid = ?',
            (row_id,),
        )
        item = _prepare_request_item(cur.fetchone())
        return {'ok': True, 'item': item, 'message': 'Pedido atualizado com sucesso.'}, 200
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def salvar_solicitacao(payload, *, get_job_part, insert_request, hoje):
    try:
        version_key = _text(payload.get('version_key')).lower()
        version = _require_request_version(version_key)
        part_number = _text(payload.get('part_number'))
        quantidade = _qtd(payload.get('quantidade'))
        vin_cbu = _text(payload.get('vin_cbu')).upper()
        descricao_problema = _text(payload.get('descricao_problema'))

        if not part_number:
            return {'ok': False, 'error': 'Selecione uma peca.'}, 400
        if quantidade <= 0:
            return {'ok': False, 'error': 'Informe uma quantidade maior que zero.'}, 400
        if not vin_cbu:
            return {'ok': False, 'error': 'Informe o VIN/Barcode do carro.'}, 400
        if not descricao_problema:
            return {'ok': False, 'error': 'Informe a descricao do problema.'}, 400

        part = get_job_part(version_key, part_number)
        if not part:
            return {'ok': False, 'error': 'Peca nao encontrada no JOB selecionado.'}, 404

        request_id = insert_request({
            'part_number': _text(part.get('part_number')),
            'part_name': _text(part.get('part_name')),
            'part_name_eng': _text(part.get('part_name_eng')),
            'quantidade': quantidade,
            'versao': version['label'],
            'model_cbu': version['model_cbu'],
            'vin_cbu': vin_cbu,
            'pedido_no': '',
            'nota_fiscal': '',
            'descricao_problema': descricao_problema,
            'status_pedido': 'Solicitado',
            'data_solicitacao': hoje(),
            'data_chegada_pedido': '',
            'observacao': '',
        })
        return {'ok': True, 'id': request_id, 'message': 'Solicitacao salva com sucesso.'}, 200
    except ValueError as exc:
        return {'ok': False, 'error': str(exc)}, 400
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}, 500
