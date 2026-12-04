from __future__ import annotations

import io
import logging
from typing import Any, Dict, List
import sqlite3
import os

from flask import Response, jsonify, request
from .job_carros_model import (
    JOB_COLUMNS,
    get_job_process_availability,
    get_master_row,
    rebuild_master_from_versions,
    resolve_job_row_identity,
    update_master_row,
)

from app.routes import bp, login_required


DB_PATH = os.path.join(os.path.dirname(__file__), '../../../dbfiles/banco_dados/app.db')


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _allowed_tables() -> List[str]:
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    all_tables = [row[0] for row in cur.fetchall()]
    conn.close()
    allowed: List[str] = []
    for t in all_tables:
        if t == 'Master' or t == 'pecas_master':
            allowed.append(t)
        elif t.startswith('job_chery_') or t.startswith('job_hyundai_') or t.startswith('job_changan_'):
            allowed.append(t)
        elif t.startswith('job_nc_'):
            allowed.append(t)
        # Backward compatibility with older naming
        elif t.startswith('chery_') or t.startswith('hyundai_') or t.startswith('changan_'):
            allowed.append(t)
    return sorted(allowed)


def _get_nacionais_conn():
    # Use workspace-root dbfiles path (QAPP/dbfiles/nacionais/app.db)
    db_path = os.path.join(os.path.dirname(__file__), '../../../../dbfiles/nacionais/app.db')
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _annotate_items_with_nacional_brand(items: List[Dict[str, Any]], part_key: str = 'part_number') -> List[Dict[str, Any]]:
    if not items:
        return items
    if not any(isinstance(item, dict) and part_key in item for item in items):
        return items
    try:
        from app.routes.nacionais.banco_dados import annotate_nacionais_parts
        return annotate_nacionais_parts(items, part_key=part_key)
    except Exception:
        return items


def _is_job_table(tablename: str) -> bool:
    return str(tablename or '').startswith('job_')


def _quote_identifier(value: str) -> str:
    return '"' + str(value or '').replace('"', '""') + '"'


def _column_list_sql(columns: List[str]) -> str:
    return ', '.join(_quote_identifier(column) for column in columns)


@bp.post('/banco-dados/api/check-nacionais')
@login_required
def api_check_nacionais():
    # Import inside function to avoid circular imports at startup
    from app.routes.nacionais.banco_dados import ensure_job_nacionais_table, get_nacionais_part_numbers
    ensure_job_nacionais_table()  # garante que a tabela existe
    logging.info("--- Iniciando verificação de peças nacionais ---")
    
    data = request.get_json(silent=True) or {}
    part_numbers = data.get('part_numbers', [])
    logging.info(f"Recebidos {len(part_numbers)} part numbers para verificação.")
    
    valid_part_numbers = [pn for pn in part_numbers if pn]
    if not valid_part_numbers:
        logging.info("Nenhum part number válido para verificar. Retornando lista vazia.")
        return jsonify({'nacionais': []})

    try:
        nacionais_pns = get_nacionais_part_numbers(valid_part_numbers)
        logging.info(f"Consulta concluída. Encontrados {len(nacionais_pns)} part numbers nacionais.")
        logging.info(f"Part numbers nacionais encontrados: {list(nacionais_pns)}")
        logging.info("--- Fim da verificação ---")
        return jsonify({'nacionais': list(nacionais_pns)})

    except sqlite3.OperationalError as e:
        logging.error(f"Erro operacional do SQLite: {e}")
        if 'no such table' in str(e):
            logging.warning("A tabela 'job_nacionais' não existe no banco de dados 'nacionais'.")
            return jsonify({'nacionais': []})
        return jsonify({'error': f'Database error: {e}'}), 500
    except Exception as e:
        logging.error(f"Erro inesperado na verificação de peças nacionais: {e}")
        return jsonify({'error': str(e)}), 500


def _table_columns(tablename: str) -> List[str]:
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute(f"PRAGMA table_info({_quote_identifier(tablename)})")
    cols = [row[1] for row in cur.fetchall()]  # name is index 1
    conn.close()
    return cols


@bp.get('/banco-dados/api/tables')
@login_required
def api_list_tables():
    tables = _allowed_tables()
    return jsonify({'tables': tables})


@bp.get('/banco-dados/api/job-process-availability')
@login_required
def api_job_process_availability():
    return jsonify({'ok': True, **get_job_process_availability()})


@bp.get('/banco-dados/api/tabela/<string:tablename>/columns')
@login_required
def api_table_columns(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    cols = [c for c in _table_columns(tablename) if c != 'id']
    return jsonify({'table': tablename, 'columns': cols})


@bp.get('/banco-dados/api/tabela/<string:tablename>/export')
@login_required
def api_export_xlsx(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    # Build rows and columns (Master = união de todas as tabelas de marca/versão)
    columns = [c for c in _table_columns(tablename) if c != 'id']
    columns_sql = _column_list_sql(columns)
    rows = []
    if tablename in ('pecas_master', 'Master'):
        # Union across all brand tables: just concatenate
        conn = _get_conn()
        cur = conn.cursor()
        for t in _allowed_tables():
            if t in ('pecas_master', 'Master'):
                continue
            # skip non-cadastradas collections
            if t.endswith('_nc'):
                continue
            try:
                cur.execute(f"SELECT {columns_sql} FROM {_quote_identifier(t)}")
                for r in cur.fetchall():
                    rows.append({col: r[idx] if isinstance(r, tuple) else r[col] for idx, col in enumerate(columns)})
            except Exception:
                continue
        conn.close()
    else:
        conn = _get_conn()
        cur = conn.cursor()
        cur.execute(f"SELECT {columns_sql} FROM {_quote_identifier(tablename)}")
        rs = cur.fetchall()
        for r in rs:
            rows.append({col: r[idx] if isinstance(r, tuple) else r[col] for idx, col in enumerate(columns)})
        conn.close()

    # Build XLSX in-memory (requires openpyxl)
    try:
        from openpyxl import Workbook
    except Exception:
        return jsonify({'error': 'openpyxl não instalado. Adicione openpyxl ao requirements e instale.'}), 500

    wb = Workbook()
    ws = wb.active
    ws.title = tablename[:31] if tablename else 'Sheet1'
    # Header
    ws.append(columns)
    # Rows
    for r in rows:
        if isinstance(r, dict):
            ws.append([r.get(col) for col in columns])
        else:
            ws.append([getattr(r, col) for col in columns])

    # Save to bytes
    buf = io.BytesIO()
    wb.save(buf)
    xlsx = buf.getvalue()
    return Response(
        xlsx,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={
            'Content-Disposition': f'attachment; filename="{tablename}.xlsx"'
        },
    )


@bp.post('/banco-dados/api/tabela/<string:tablename>/import')
@login_required
def api_import_xlsx(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    if tablename in ('pecas_master', 'Master'):
        return jsonify({'error': 'Importação no Master não é suportada. Selecione uma marca/versão.'}), 400
    columns = _table_columns(tablename)

    if 'file' not in request.files:
        return jsonify({'error': 'Arquivo não enviado (campo "file")'}), 400
    f = request.files['file']
    if not f.filename:
        return jsonify({'error': 'Nome de arquivo inválido'}), 400

    # Read XLSX (requires openpyxl)
    try:
        from openpyxl import load_workbook
    except Exception:
        return jsonify({'error': 'openpyxl não instalado. Adicione openpyxl ao requirements e instale.'}), 500

    try:
        wb = load_workbook(f, data_only=True)
    except Exception as e:
        return jsonify({'error': f'Falha ao ler XLSX: {e}'}), 400

    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration:
        return jsonify({'error': 'Arquivo XLSX vazio'}), 400

    header = [h for h in header if h is not None]
    valid_cols = set(columns)
    # Ignore technical id column if present in header
    header = [h for h in header if h in valid_cols and h != 'id']

    created = 0
    updated = 0
    errors: List[Dict[str, Any]] = []

    for idx, row in enumerate(rows_iter, start=2):  # start=2 because header is line 1
        try:
            # Map row tuple to dict using header
            data = {}
            for k, v in zip(header, row):
                if k not in valid_cols:
                    continue
                data[k] = v if v is not None and v != '' else None
            # Ensure origem default
            if 'origem' in valid_cols and not data.get('origem'):
                data['origem'] = tablename
            if _is_job_table(tablename):
                data = {
                    k: v
                    for k, v in resolve_job_row_identity(data, table_name=tablename).items()
                    if k in valid_cols
                }

            # Upsert by natural key: seq (within the same table)
            seq_val = data.get('seq')
            conn = _get_conn()
            cur = conn.cursor()
            if seq_val is not None and str(seq_val).strip() != '':
                cur.execute(
                    f"SELECT rowid FROM {_quote_identifier(tablename)} WHERE {_quote_identifier('seq')} = ?",
                    (str(seq_val),),
                )
                row = cur.fetchone()
            else:
                row = None
            cols = [k for k in data.keys() if k in valid_cols and k != 'id']
            if row:
                # update
                sets = ', '.join(f"{_quote_identifier(k)} = ?" for k in cols)
                cur.execute(
                    f"UPDATE {_quote_identifier(tablename)} SET {sets} WHERE rowid = ?",
                    [data[k] for k in cols] + [row[0]],
                )
                updated += 1
            else:
                # insert
                if cols:
                    placeholders = ','.join(['?'] * len(cols))
                    cur.execute(
                        f"INSERT INTO {_quote_identifier(tablename)} ({_column_list_sql(cols)}) VALUES ({placeholders})",
                        [data[k] for k in cols],
                    )
                    created += 1
            conn.commit()
            conn.close()
        except Exception as e:
            try:
                sample = {k: (row[i] if i < len(row) else None) for i, k in enumerate(header)}
            except Exception:
                sample = {}
            errors.append({'line': idx, 'error': str(e), 'row': sample})

    # Auto rebuild Master after import
    try:
        total = rebuild_master_from_versions()
    except Exception:
        total = None
    return jsonify({'ok': True, 'created': created, 'updated': updated, 'errors': errors, 'master_total': total})


@bp.get('/banco-dados/api/tabela/<string:tablename>/rows')
@login_required
def api_list_rows(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    columns = [c for c in _table_columns(tablename) if c != 'id']

    try:
        limit_param = request.args.get('limit', '50')
        limit = int(limit_param)
        if limit < 0:
            limit = 0
        # allow big pages but clamp to a sane maximum per request when not 'all'
        if limit > 0:
            limit = min(limit, 5000)
        offset = max(int(request.args.get('offset', 0)), 0)
        q = (request.args.get('q') or '').strip()
    except ValueError:
        return jsonify({'error': 'Parâmetros inválidos'}), 400

    if tablename == 'pecas_master':
        # Union of all brand tables
        union_cols = columns
        all_items = []
        conn = _get_conn()
        cur = conn.cursor()
        for t in _allowed_tables():
            if t == 'pecas_master':
                continue
            try:
                cur.execute(
                    f"SELECT {_column_list_sql(union_cols)} FROM {_quote_identifier(t)}"
                )
                for r in cur.fetchall():
                    obj = {k: r[idx] if isinstance(r, tuple) else r[k] for idx, k in enumerate(union_cols)}
                    all_items.append(obj)
            except Exception:
                continue
        conn.close()
        # optional filter (client query)
        if q:
            ql = q.lower()
            def row_matches(obj: dict) -> bool:
                for v in obj.values():
                    if v is None:
                        continue
                    try:
                        if ql in str(v).lower():
                            return True
                    except Exception:
                        continue
                return False
            all_items = [it for it in all_items if row_matches(it)]
        # sort by seq
        def seq_key(x):
            sv = x.get('seq')
            return '' if sv is None else str(sv)
        all_items.sort(key=seq_key)
        total = len(all_items)
        if limit and limit > 0:
            items = all_items[offset: offset + limit]
        else:
            items = all_items  # all results
        items = _annotate_items_with_nacional_brand(items)
        return jsonify({'table': tablename, 'total': total, 'items': items, 'limit': limit, 'offset': offset})
    else:
        # Build filter and pagination manually
        conn = _get_conn()
        cur = conn.cursor()
        where = ""
        params: List[Any] = []
        if q:
            like = f"%{q}%"
            ors = " OR ".join([f"CAST({_quote_identifier(c)} AS TEXT) LIKE ?" for c in columns])
            where = f"WHERE {ors}"
            params = [like] * len(columns)
        table_sql = _quote_identifier(tablename)
        count_sql = f"SELECT COUNT(1) FROM {table_sql} {where}"
        cur.execute(count_sql, params)
        total = cur.fetchone()[0]
        order = f"ORDER BY {_quote_identifier('seq')} ASC" if 'seq' in columns else ""
        limit_sql = ""
        if limit and limit > 0:
            limit_sql = " LIMIT ? OFFSET ?"
            params2 = params + [limit, offset]
        else:
            params2 = params
        select_sql = (
            f"SELECT {_column_list_sql(columns)}, rowid AS {_quote_identifier('_row_id')} "
            f"FROM {table_sql} {where} {order}{limit_sql}"
        )
        cur.execute(select_sql, params2)
        items = [dict(r) for r in cur.fetchall()]
        conn.close()
        if _is_job_table(tablename):
            items = [resolve_job_row_identity(item, table_name=tablename) for item in items]
        items = _annotate_items_with_nacional_brand(items)
        return jsonify({'table': tablename, 'total': total, 'items': items, 'limit': limit, 'offset': offset})


@bp.post('/banco-dados/api/tabela/<string:tablename>/rows')
@login_required
def api_create_row(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    data = request.get_json(silent=True) or {}
    cols = [c for c in _table_columns(tablename) if c != 'id']
    payload = {k: v for k, v in data.items() if k in cols}
    if 'origem' in cols and not payload.get('origem'):
        payload['origem'] = tablename
    if _is_job_table(tablename):
        payload = {
            k: v
            for k, v in resolve_job_row_identity(payload, table_name=tablename).items()
            if k in cols
        }
    if not payload:
        return jsonify({'error': 'Sem dados válidos'}), 400
    conn = _get_conn()
    cur = conn.cursor()
    keys = list(payload.keys())
    placeholders = ','.join(['?'] * len(keys))
    cur.execute(
        f"INSERT INTO {_quote_identifier(tablename)} ({_column_list_sql(keys)}) VALUES ({placeholders})",
        [payload[k] for k in keys],
    )
    conn.commit()
    rid = cur.lastrowid
    conn.close()
    return jsonify({'ok': True, 'id': rid}), 201


@bp.patch('/banco-dados/api/tabela/<string:tablename>/rows/<int:row_id>')
@login_required
def api_update_row(tablename: str, row_id: int):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404

    data = request.get_json(silent=True) or {}
    if tablename == 'Master':
        existing = get_master_row(row_id)
        if not existing:
            return jsonify({'error': 'not found'}), 404
        master_payload = {k: v for k, v in data.items() if k in JOB_COLUMNS}
        if not master_payload:
            return jsonify({'error': 'Sem campos válidos'}), 400

        merged = {
            col: (master_payload[col] if col in master_payload else existing.get(col))
            for col in JOB_COLUMNS
        }
        result = update_master_row(row_id, merged)
        if int(result.get('updated_master') or 0) == 0:
            return jsonify({'error': 'not found'}), 404
        return jsonify({
            'ok': True,
            'synced_rows': int(result.get('synced_rows') or 0),
            'synced_tables': list(result.get('synced_tables') or []),
        })

    cols = [c for c in _table_columns(tablename) if c != 'id']
    if _is_job_table(tablename):
        normalized = resolve_job_row_identity(data, table_name=tablename)
        data = {
            **data,
            'marca': normalized.get('marca'),
            'carro': normalized.get('carro'),
            'versao': normalized.get('versao'),
        }
    fields = []
    params: List[Any] = []
    for k, v in data.items():
        if k in cols:
            fields.append(f"{_quote_identifier(k)} = ?")
            params.append(v)
    if not fields:
        return jsonify({'error': 'Sem campos válidos'}), 400
    conn = _get_conn()
    cur = conn.cursor()
    params.append(row_id)
    cur.execute(
        f"UPDATE {_quote_identifier(tablename)} SET {', '.join(fields)} WHERE rowid = ?",
        params,
    )
    conn.commit()
    changed = cur.rowcount
    conn.close()
    if changed == 0:
        return jsonify({'error': 'not found'}), 404
    return jsonify({'ok': True})


@bp.delete('/banco-dados/api/tabela/<string:tablename>/rows/<int:row_id>')
@login_required
def api_delete_row(tablename: str, row_id: int):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute(f"DELETE FROM {_quote_identifier(tablename)} WHERE rowid = ?", (row_id,))
    conn.commit()
    deleted = cur.rowcount
    conn.close()
    if deleted == 0:
        return jsonify({'error': 'not found'}), 404
    return jsonify({'ok': True})


@bp.delete('/banco-dados/api/tabela/<string:tablename>/rows')
@login_required
def api_clear_table(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    if tablename == 'pecas_master':
        return jsonify({'error': 'Limpeza no Master não é suportada.'}), 400
    confirm = request.args.get('confirm')
    if not confirm:
        return jsonify({'error': 'Confirmação necessária (?confirm=1)'}), 400
    conn = _get_conn()
    cur = conn.cursor()
    try:
        cur.execute(f"DELETE FROM {_quote_identifier(tablename)}")
        conn.commit()
        num = cur.rowcount
        return jsonify({'ok': True, 'deleted': num})
    except Exception as e:
        conn.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()
