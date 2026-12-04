from __future__ import annotations

import os
import sqlite3
from typing import Any, List

from flask import render_template, jsonify, request
from app.db_sqlite import get_conn, get_db_path
from app.routes import bp, login_required


# ---------- DB helpers (Nacionais) ----------
# Banco do projeto (bind 'nacionais' em app/db_sqlite.py): dbfiles/nacionais/app.db.
DB_PATH = get_db_path('nacionais')


def _get_conn():
    # Mesma conexão dos demais bancos: Row, busy_timeout e journal PERSIST.
    return get_conn('nacionais')


def ensure_job_nacionais_table():
    ddl = """
    CREATE TABLE IF NOT EXISTS job_nacionais (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        part_number TEXT,
        part_name TEXT,
        unidade TEXT,
        fornecedor_item TEXT,
        fonte TEXT,
        estrutura_media REAL,
        lote_minimo INTEGER,
        valor_unitario REAL
    );
    """
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(ddl)
        conn.commit()
    finally:
        conn.close()


def _normalize_part_number(part_number: str | None) -> str:
    return str(part_number or '').strip().upper()


def get_nacionais_part_numbers(part_numbers: List[str]) -> set[str]:
    normalized = sorted({_normalize_part_number(pn) for pn in (part_numbers or []) if _normalize_part_number(pn)})
    if not normalized:
        return set()

    ensure_job_nacionais_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("CREATE TEMP TABLE IF NOT EXISTS temp_job_nacionais_lookup (part_number TEXT PRIMARY KEY)")
        cur.execute("DELETE FROM temp_job_nacionais_lookup")
        cur.executemany(
            "INSERT OR IGNORE INTO temp_job_nacionais_lookup (part_number) VALUES (?)",
            [(pn,) for pn in normalized],
        )
        cur.execute(
            """
            SELECT DISTINCT UPPER(TRIM(j.part_number))
              FROM job_nacionais j
              JOIN temp_job_nacionais_lookup t
                ON UPPER(TRIM(j.part_number)) = t.part_number
            """
        )
        return {str(row[0] or '').strip().upper() for row in cur.fetchall() if row and row[0] is not None}
    finally:
        conn.close()


def resolve_marca_nacional(part_number: str | None, marca: str | None) -> str:
    """PN do Job Allotment Nacional vira marca NACIONAL, venha ele do JOB oficial ou das peças
    não cadastradas (job_nc_*). Os demais mantêm a marca informada."""
    pn = _normalize_part_number(part_number)
    if pn:
        try:
            if pn in get_nacionais_part_numbers([pn]):
                return 'NACIONAL'
        except sqlite3.Error:
            pass
    return str(marca or '').strip()


def annotate_nacionais_parts(items: List[dict], part_key: str = 'part_number') -> List[dict]:
    if not items:
        return items

    nacionais = get_nacionais_part_numbers([item.get(part_key) for item in items if isinstance(item, dict)])
    for item in items:
        if not isinstance(item, dict):
            continue
        pn = _normalize_part_number(item.get(part_key))
        is_nacional = pn in nacionais if pn else False
        item['is_nacional'] = is_nacional
        item['isNacional'] = is_nacional
        if is_nacional:
            item['brand_key'] = 'nacional'
            item['brand_name'] = 'Nacional'
    return items


# ---------- Páginas ----------
@bp.route('/nacionais/banco-dados/job-allotment')
@login_required
def nacionais_job_allotment():
    # garante a existência da tabela ao abrir a página
    try:
        ensure_job_nacionais_table()
    except Exception:
        pass
    return render_template('nacionais/banco_dados/job_allotment.html', system_name='nacionais')


# ---------- API: job_nacionais ----------
@bp.get('/nacionais/api/job_nacionais/columns')
@login_required
def api_nac_job_columns():
    ensure_job_nacionais_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("PRAGMA table_info(job_nacionais)")
        cols = [r[1] for r in cur.fetchall() if r[1] != 'id']
    finally:
        conn.close()
    return jsonify({'table': 'job_nacionais', 'columns': cols})


@bp.get('/nacionais/api/job_nacionais/rows')
@login_required
def api_nac_job_list():
    ensure_job_nacionais_table()
    try:
        limit = int(request.args.get('limit') or 50)
        limit = max(0, min(5000, limit))
        offset = max(int(request.args.get('offset') or 0), 0)
        q = (request.args.get('q') or '').strip()
    except Exception:
        return jsonify({'error': 'Parâmetros inválidos'}), 400
    columns = ['part_number','part_name','unidade','fornecedor_item','fonte','estrutura_media','lote_minimo','valor_unitario']
    conn = _get_conn()
    try:
        cur = conn.cursor()
        where = ''
        params: List[Any] = []
        if q:
            like = f"%{q}%"
            ors = ' OR '.join([f"CAST({c} AS TEXT) LIKE ?" for c in columns])
            where = f"WHERE {ors}"
            params = [like] * len(columns)
        cur.execute(f"SELECT COUNT(1) FROM job_nacionais {where}", params)
        total = cur.fetchone()[0]
        sql = f"SELECT id, {', '.join(columns)} FROM job_nacionais {where} ORDER BY part_number ASC"
        if limit > 0:
            sql += " LIMIT ? OFFSET ?"
            params2 = params + [limit, offset]
        else:
            params2 = params
        cur.execute(sql, params2)
        items = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()
    return jsonify({'table': 'job_nacionais', 'total': total, 'items': items, 'limit': limit, 'offset': offset})


@bp.post('/nacionais/api/job_nacionais/rows')
@login_required
def api_nac_job_create():
    ensure_job_nacionais_table()
    data = request.get_json(silent=True) or {}
    cols = ['part_number','part_name','unidade','fornecedor_item','fonte','estrutura_media','lote_minimo','valor_unitario']
    payload = {k: data.get(k) for k in cols if k in data}
    if not payload:
        return jsonify({'error': 'Sem dados válidos'}), 400
    conn = _get_conn()
    try:
        cur = conn.cursor()
        keys = list(payload.keys())
        placeholders = ','.join(['?']*len(keys))
        cur.execute(f"INSERT INTO job_nacionais ({', '.join(keys)}) VALUES ({placeholders})", [payload[k] for k in keys])
        conn.commit()
        rid = cur.lastrowid
    finally:
        conn.close()
    return jsonify({'ok': True, 'id': rid}), 201


@bp.patch('/nacionais/api/job_nacionais/rows/<int:row_id>')
@login_required
def api_nac_job_update(row_id: int):
    ensure_job_nacionais_table()
    data = request.get_json(silent=True) or {}
    cols = ['part_number','part_name','unidade','fornecedor_item','fonte','estrutura_media','lote_minimo','valor_unitario']
    fields = []
    params: List[Any] = []
    for k, v in data.items():
        if k in cols:
            fields.append(f"{k} = ?")
            params.append(v)
    if not fields:
        return jsonify({'error': 'Sem campos válidos'}), 400
    conn = _get_conn()
    try:
        cur = conn.cursor()
        params.append(row_id)
        cur.execute(f"UPDATE job_nacionais SET {', '.join(fields)} WHERE id = ?", params)
        conn.commit()
        changed = cur.rowcount
    finally:
        conn.close()
    if changed == 0:
        return jsonify({'error': 'not found'}), 404
    return jsonify({'ok': True})


@bp.delete('/nacionais/api/job_nacionais/rows/<int:row_id>')
@login_required
def api_nac_job_delete(row_id: int):
    ensure_job_nacionais_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM job_nacionais WHERE id = ?", (row_id,))
        conn.commit()
        deleted = cur.rowcount
    finally:
        conn.close()
    if deleted == 0:
        return jsonify({'error': 'not found'}), 404
    return jsonify({'ok': True})


# ---------- Export / Import XLSX ----------
@bp.get('/nacionais/api/job_nacionais/export')
@login_required
def api_nac_job_export():
    ensure_job_nacionais_table()
    columns = ['part_number','part_name','unidade','fornecedor_item','fonte','estrutura_media','lote_minimo','valor_unitario']
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT {', '.join(columns)} FROM job_nacionais ORDER BY part_number ASC")
        rows = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()
    try:
        from openpyxl import Workbook
    except Exception:
        return jsonify({'error': 'openpyxl não instalado'}), 500
    wb = Workbook()
    ws = wb.active
    ws.title = 'job_nacionais'
    ws.append(columns)
    for r in rows:
        ws.append([r.get(c) for c in columns])
    import io
    buf = io.BytesIO()
    wb.save(buf)
    xlsx = buf.getvalue()
    from flask import Response
    return Response(xlsx, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', headers={
        'Content-Disposition': 'attachment; filename="job_nacionais.xlsx"'
    })


@bp.post('/nacionais/api/job_nacionais/import')
@login_required
def api_nac_job_import():
    ensure_job_nacionais_table()
    replace = (request.args.get('replace') == '1')
    if 'file' not in request.files:
        return jsonify({'error': 'Arquivo não enviado (file)'}), 400
    f = request.files['file']
    if not f or not f.filename:
        return jsonify({'error': 'Arquivo inválido'}), 400
    try:
        from openpyxl import load_workbook
    except Exception:
        return jsonify({'error': 'openpyxl não instalado'}), 500
    try:
        wb = load_workbook(f, data_only=True)
    except Exception as e:
        return jsonify({'error': f'Falha ao ler XLSX: {e}'}), 400
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration:
        return jsonify({'error': 'Planilha vazia'}), 400
    all_cols = ['part_number','part_name','unidade','fornecedor_item','fonte','estrutura_media','lote_minimo','valor_unitario']
    header = [str(h).strip() for h in header if h is not None]
    cols = [c for c in header if c in all_cols]
    if not cols:
        return jsonify({'error': 'Cabeçalhos incompatíveis'}), 400
    def _parse_decimal(val):
        """Parse decimal coming from XLSX where decimal separator may be comma or dot.
        - If numeric, return float(val).
        - If string with both '.' and ',', assume '.' is thousand separator and ',' is decimal.
        - If only ',', replace by '.'
        - If only '.', keep it.
        """
        try:
            if val is None or val == '':
                return None
            if isinstance(val, (int, float)):
                return float(val)
            s = str(val).strip()
            if ',' in s and '.' in s:
                s = s.replace('.', '').replace(',', '.')
            elif ',' in s:
                s = s.replace(',', '.')
            # else: keep s as-is (e.g., '6.4333333')
            return float(s)
        except Exception:
            return None

    conn = _get_conn()
    try:
        cur = conn.cursor()
        if replace:
            cur.execute("DELETE FROM job_nacionais")
        placeholders = ','.join(['?']*len(cols))
        sql = f"INSERT INTO job_nacionais ({', '.join(cols)}) VALUES ({placeholders})"
        count = 0
        for row in rows_iter:
            row_map = dict(zip(header, row))
            values = []
            for c in cols:
                v = row_map.get(c)
                # normalize numeric
                if c in ('estrutura_media','valor_unitario'):
                    values.append(_parse_decimal(v))
                elif c == 'lote_minimo':
                    try:
                        v2 = None if v in (None, '') else int(v)
                    except Exception:
                        v2 = None
                    values.append(v2)
                else:
                    values.append(v if v != '' else None)
            cur.execute(sql, values)
            count += 1
        conn.commit()
    finally:
        conn.close()
    return jsonify({'ok': True, 'imported': count, 'replaced': replace})


@bp.delete('/nacionais/api/job_nacionais/clear')
@login_required
def api_nac_job_clear():
    ensure_job_nacionais_table()
    if request.args.get('confirm') != '1':
        return jsonify({'error': 'Confirmação necessária (?confirm=1)'}), 400
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM job_nacionais")
        conn.commit()
        deleted = cur.rowcount
    except Exception as e:
        conn.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()
    return jsonify({'ok': True, 'deleted': deleted})


# ---------- Lookup: PN é nacional? ----------
@bp.get('/nacionais/api/job_nacionais/is_nacional')
@login_required
def api_nac_is_nacional():
    pn = (request.args.get('pn') or '').strip()
    if not pn:
        return jsonify({'is_nacional': False, 'pn': pn})
    nacionais = get_nacionais_part_numbers([pn])
    normalized = _normalize_part_number(pn)
    return jsonify({'is_nacional': normalized in nacionais, 'pn': pn})
