"""Regras de negocio de nacionais > banco_dados (sem HTTP).

Usado pelas rotas em app/routes/nacionais/banco_dados.py; pode ser testado sem Flask."""
from __future__ import annotations
import sqlite3
from io import BytesIO
from typing import Any, List

from app.common.excel import XLSX_MIMETYPE, texto_seguro

JOB_COLUMNS = ('part_number', 'part_name', 'unidade', 'fornecedor_item', 'fonte', 'estrutura_media', 'lote_minimo', 'valor_unitario')


def get_nacionais_part_numbers(part_numbers: List[str], *, _get_conn, _normalize_part_number, ensure_job_nacionais_table) -> set[str]:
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


def resolve_marca_nacional(part_number: str | None, marca: str | None, *, _normalize_part_number, get_nacionais_part_numbers) -> str:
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


def annotate_nacionais_parts(items: List[dict], part_key: str = 'part_number', *, _normalize_part_number, get_nacionais_part_numbers) -> List[dict]:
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


def listar_colunas(*, get_conn):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("PRAGMA table_info(job_nacionais)")
        cols = [r[1] for r in cur.fetchall() if r[1] != 'id']
    finally:
        conn.close()
    return {'table': 'job_nacionais', 'columns': cols}, 200


def listar(args, *, get_conn):
    try:
        limit = int(args.get('limit') or 50)
        limit = max(0, min(5000, limit))
        offset = max(int(args.get('offset') or 0), 0)
        q = (args.get('q') or '').strip()
    except Exception:
        return {'error': 'Parâmetros inválidos'}, 400
    columns = list(JOB_COLUMNS)
    conn = get_conn()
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
    return {'table': 'job_nacionais', 'total': total, 'items': items, 'limit': limit, 'offset': offset}, 200


def criar(data: dict, *, get_conn):
    payload = {k: data.get(k) for k in JOB_COLUMNS if k in data}
    if not payload:
        return {'error': 'Sem dados válidos'}, 400
    conn = get_conn()
    try:
        cur = conn.cursor()
        keys = list(payload.keys())
        placeholders = ','.join(['?']*len(keys))
        cur.execute(f"INSERT INTO job_nacionais ({', '.join(keys)}) VALUES ({placeholders})", [payload[k] for k in keys])
        conn.commit()
        rid = cur.lastrowid
    finally:
        conn.close()
    return {'ok': True, 'id': rid}, 201


def atualizar(row_id: int, data: dict, *, get_conn):
    fields = []
    params: List[Any] = []
    for k, v in data.items():
        if k in JOB_COLUMNS:
            fields.append(f"{k} = ?")
            params.append(v)
    if not fields:
        return {'error': 'Sem campos válidos'}, 400
    conn = get_conn()
    try:
        cur = conn.cursor()
        params.append(row_id)
        cur.execute(f"UPDATE job_nacionais SET {', '.join(fields)} WHERE id = ?", params)
        conn.commit()
        changed = cur.rowcount
    finally:
        conn.close()
    if changed == 0:
        return {'error': 'not found'}, 404
    return {'ok': True}, 200


def excluir(row_id: int, *, get_conn):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM job_nacionais WHERE id = ?", (row_id,))
        conn.commit()
        deleted = cur.rowcount
    finally:
        conn.close()
    if deleted == 0:
        return {'error': 'not found'}, 404
    return {'ok': True}, 200


def importar(arquivos, replace: bool, *, get_conn):
    if 'file' not in arquivos:
        return {'error': 'Arquivo não enviado (file)'}, 400
    f = arquivos['file']
    if not f or not f.filename:
        return {'error': 'Arquivo inválido'}, 400
    try:
        from openpyxl import load_workbook
    except Exception:
        return {'error': 'openpyxl não instalado'}, 500
    try:
        wb = load_workbook(f, data_only=True)
    except Exception as e:
        return {'error': f'Falha ao ler XLSX: {e}'}, 400
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration:
        return {'error': 'Planilha vazia'}, 400
    header = [str(h).strip() for h in header if h is not None]
    cols = [c for c in header if c in JOB_COLUMNS]
    if not cols:
        return {'error': 'Cabeçalhos incompatíveis'}, 400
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

    conn = get_conn()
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
    return {'ok': True, 'imported': count, 'replaced': replace}, 200


def limpar(confirm, *, get_conn):
    if confirm != '1':
        return {'error': 'Confirmação necessária (?confirm=1)'}, 400
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM job_nacionais")
        conn.commit()
        deleted = cur.rowcount
    except Exception as e:
        conn.rollback()
        return {'error': str(e)}, 500
    finally:
        conn.close()
    return {'ok': True, 'deleted': deleted}, 200


def exportar(*, get_conn):
    """XLSX do Job Allotment Nacional; devolve os argumentos de send_file."""
    from openpyxl import Workbook

    columns = list(JOB_COLUMNS)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT {', '.join(columns)} FROM job_nacionais ORDER BY part_number ASC")
        rows = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()
    wb = Workbook()
    ws = wb.active
    ws.title = 'job_nacionais'
    ws.append(columns)
    for r in rows:
        ws.append([texto_seguro(r.get(c)) for c in columns])
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return {
        'path_or_file': buf,
        'as_attachment': True,
        'download_name': 'job_nacionais.xlsx',
        'mimetype': XLSX_MIMETYPE,
    }, 200
