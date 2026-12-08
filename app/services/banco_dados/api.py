"""Regras de negocio de banco_dados > api (sem HTTP).

Usado pelas rotas em app/routes/banco_dados/api.py; pode ser testado sem Flask."""
from __future__ import annotations

from typing import Any, Dict, List
from app.common.sql import quote_identifier as _quote_identifier


def _get_nacionais_conn():
    # Banco de Nacionais do projeto (bind 'nacionais').
    from app.db_sqlite import get_conn
    return get_conn('nacionais')


def _is_job_table(tablename: str) -> bool:
    return str(tablename or '').startswith('job_')


def _column_list_sql(columns: List[str]) -> str:
    return ', '.join(_quote_identifier(column) for column in columns)


def _allowed_tables(*, _get_conn) -> List[str]:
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


def _table_columns(tablename: str, *, _get_conn) -> List[str]:
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute(f"PRAGMA table_info({_quote_identifier(tablename)})")
    cols = [row[1] for row in cur.fetchall()]  # name is index 1
    conn.close()
    return cols


# ---------------------------------------------------------------------------
# Linhas das tabelas permitidas (Banco de Dados > API). As rotas checam a tabela (404) e o login;
# `get_conn`, `tabelas_permitidas` e `anotar_marca` vêm da rota (os testes trocam esses nomes lá).
# ---------------------------------------------------------------------------
_MASTER = ('pecas_master', 'Master')


def _colunas_sem_id(tablename: str, get_conn) -> List[str]:
    return [c for c in _table_columns(tablename, _get_conn=get_conn) if c != 'id']


def exportar(tablename: str, *, get_conn, tabelas_permitidas):
    """XLSX da tabela (Master = união das tabelas de marca/versão); 200 devolve os argumentos de send_file."""
    from io import BytesIO
    from openpyxl import Workbook
    from app.common.excel import XLSX_MIMETYPE, texto_seguro

    columns = _colunas_sem_id(tablename, get_conn)
    columns_sql = _column_list_sql(columns)
    rows = []
    conn = get_conn()
    cur = conn.cursor()
    if tablename in _MASTER:
        for t in tabelas_permitidas():
            if t in _MASTER or t.endswith('_nc'):
                continue
            try:
                cur.execute(f"SELECT {columns_sql} FROM {_quote_identifier(t)}")
                for r in cur.fetchall():
                    rows.append({col: r[col] for col in columns})
            except Exception:
                continue
    else:
        cur.execute(f"SELECT {columns_sql} FROM {_quote_identifier(tablename)}")
        for r in cur.fetchall():
            rows.append({col: r[col] for col in columns})
    conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = tablename[:31] if tablename else 'Sheet1'
    ws.append(columns)
    for r in rows:
        ws.append([texto_seguro(r.get(col)) for col in columns])
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return {
        'path_or_file': buf,
        'as_attachment': True,
        'download_name': f'{tablename}.xlsx',
        'mimetype': XLSX_MIMETYPE,
    }, 200


def importar(tablename: str, arquivos, *, get_conn):
    """Importa XLSX (cabeçalho = nomes de coluna) com upsert por `seq`; reconstrói o Master ao final."""
    from openpyxl import load_workbook
    from app.job_carros_model import rebuild_master_from_versions, resolve_job_row_identity

    if tablename in _MASTER:
        return {'error': 'Importação no Master não é suportada. Selecione uma marca/versão.'}, 400
    columns = _table_columns(tablename, _get_conn=get_conn)
    if 'file' not in arquivos:
        return {'error': 'Arquivo não enviado (campo "file")'}, 400
    f = arquivos['file']
    if not f.filename:
        return {'error': 'Nome de arquivo inválido'}, 400
    try:
        wb = load_workbook(f, data_only=True)
    except Exception as e:
        return {'error': f'Falha ao ler XLSX: {e}'}, 400

    rows_iter = wb.active.iter_rows(values_only=True)
    try:
        header = next(rows_iter)
    except StopIteration:
        return {'error': 'Arquivo XLSX vazio'}, 400

    valid_cols = set(columns)
    header = [h for h in header if h is not None]
    header = [h for h in header if h in valid_cols and h != 'id']  # a coluna técnica id é ignorada

    created = 0
    updated = 0
    errors: List[Dict[str, Any]] = []
    table_sql = _quote_identifier(tablename)

    for idx, row in enumerate(rows_iter, start=2):  # a linha 1 é o cabeçalho
        try:
            data = {}
            for k, v in zip(header, row):
                if k in valid_cols:
                    data[k] = v if v is not None and v != '' else None
            if 'origem' in valid_cols and not data.get('origem'):
                data['origem'] = tablename
            if _is_job_table(tablename):
                data = {k: v for k, v in resolve_job_row_identity(data, table_name=tablename).items() if k in valid_cols}

            seq_val = data.get('seq')
            conn = get_conn()
            cur = conn.cursor()
            existing = None
            if seq_val is not None and str(seq_val).strip() != '':
                cur.execute(f"SELECT rowid FROM {table_sql} WHERE {_quote_identifier('seq')} = ?", (str(seq_val),))
                existing = cur.fetchone()
            cols = [k for k in data.keys() if k in valid_cols and k != 'id']
            if existing:
                sets = ', '.join(f"{_quote_identifier(k)} = ?" for k in cols)
                cur.execute(f"UPDATE {table_sql} SET {sets} WHERE rowid = ?", [data[k] for k in cols] + [existing[0]])
                updated += 1
            elif cols:
                placeholders = ','.join(['?'] * len(cols))
                cur.execute(
                    f"INSERT INTO {table_sql} ({_column_list_sql(cols)}) VALUES ({placeholders})",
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

    try:
        total = rebuild_master_from_versions()
    except Exception:
        total = None
    return {'ok': True, 'created': created, 'updated': updated, 'errors': errors, 'master_total': total}, 200


def listar_linhas(tablename: str, args, *, get_conn, tabelas_permitidas, anotar_marca):
    from app.job_carros_model import resolve_job_row_identity

    columns = _colunas_sem_id(tablename, get_conn)
    try:
        limit = int(args.get('limit', '50'))
        if limit < 0:
            limit = 0
        if limit > 0:
            limit = min(limit, 5000)  # páginas grandes, com teto por requisição
        offset = max(int(args.get('offset', 0)), 0)
        q = (args.get('q') or '').strip()
    except ValueError:
        return {'error': 'Parâmetros inválidos'}, 400

    if tablename == 'pecas_master':
        all_items = []
        conn = get_conn()
        cur = conn.cursor()
        for t in tabelas_permitidas():
            if t == 'pecas_master':
                continue
            try:
                cur.execute(f"SELECT {_column_list_sql(columns)} FROM {_quote_identifier(t)}")
                for r in cur.fetchall():
                    all_items.append({k: r[k] for k in columns})
            except Exception:
                continue
        conn.close()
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
        all_items.sort(key=lambda x: '' if x.get('seq') is None else str(x.get('seq')))
        total = len(all_items)
        items = all_items[offset: offset + limit] if limit and limit > 0 else all_items
    else:
        conn = get_conn()
        cur = conn.cursor()
        where = ""
        params: List[Any] = []
        if q:
            ors = " OR ".join([f"CAST({_quote_identifier(c)} AS TEXT) LIKE ?" for c in columns])
            where = f"WHERE {ors}"
            params = [f"%{q}%"] * len(columns)
        table_sql = _quote_identifier(tablename)
        cur.execute(f"SELECT COUNT(1) FROM {table_sql} {where}", params)
        total = cur.fetchone()[0]
        order = f"ORDER BY {_quote_identifier('seq')} ASC" if 'seq' in columns else ""
        limit_sql = ""
        params2 = params
        if limit and limit > 0:
            limit_sql = " LIMIT ? OFFSET ?"
            params2 = params + [limit, offset]
        cur.execute(
            f"SELECT {_column_list_sql(columns)}, rowid AS {_quote_identifier('_row_id')} "
            f"FROM {table_sql} {where} {order}{limit_sql}",
            params2,
        )
        items = [dict(r) for r in cur.fetchall()]
        conn.close()
        if _is_job_table(tablename):
            items = [resolve_job_row_identity(item, table_name=tablename) for item in items]
    items = anotar_marca(items)
    return {'table': tablename, 'total': total, 'items': items, 'limit': limit, 'offset': offset}, 200


def criar_linha(tablename: str, data: dict, *, get_conn):
    from app.job_carros_model import resolve_job_row_identity

    cols = _colunas_sem_id(tablename, get_conn)
    payload = {k: v for k, v in data.items() if k in cols}
    if 'origem' in cols and not payload.get('origem'):
        payload['origem'] = tablename
    if _is_job_table(tablename):
        payload = {k: v for k, v in resolve_job_row_identity(payload, table_name=tablename).items() if k in cols}
    if not payload:
        return {'error': 'Sem dados válidos'}, 400
    conn = get_conn()
    cur = conn.cursor()
    keys = list(payload.keys())
    cur.execute(
        f"INSERT INTO {_quote_identifier(tablename)} ({_column_list_sql(keys)}) VALUES ({','.join(['?'] * len(keys))})",
        [payload[k] for k in keys],
    )
    conn.commit()
    rid = cur.lastrowid
    conn.close()
    return {'ok': True, 'id': rid}, 201


def _atualizar_master(row_id: int, data: dict):
    from app.job_carros_model import JOB_COLUMNS, get_master_row, update_master_row

    existing = get_master_row(row_id)
    if not existing:
        return {'error': 'not found'}, 404
    master_payload = {k: v for k, v in data.items() if k in JOB_COLUMNS}
    if not master_payload:
        return {'error': 'Sem campos válidos'}, 400
    merged = {col: (master_payload[col] if col in master_payload else existing.get(col)) for col in JOB_COLUMNS}
    result = update_master_row(row_id, merged)
    if int(result.get('updated_master') or 0) == 0:
        return {'error': 'not found'}, 404
    return {
        'ok': True,
        'synced_rows': int(result.get('synced_rows') or 0),
        'synced_tables': list(result.get('synced_tables') or []),
    }, 200


def atualizar_linha(tablename: str, row_id: int, data: dict, *, get_conn):
    from app.job_carros_model import resolve_job_row_identity

    if tablename == 'Master':
        return _atualizar_master(row_id, data)
    cols = _colunas_sem_id(tablename, get_conn)
    if _is_job_table(tablename):
        normalized = resolve_job_row_identity(data, table_name=tablename)
        data = {**data, 'marca': normalized.get('marca'), 'carro': normalized.get('carro'), 'versao': normalized.get('versao')}
    fields = []
    params: List[Any] = []
    for k, v in data.items():
        if k in cols:
            fields.append(f"{_quote_identifier(k)} = ?")
            params.append(v)
    if not fields:
        return {'error': 'Sem campos válidos'}, 400
    conn = get_conn()
    cur = conn.cursor()
    params.append(row_id)
    cur.execute(f"UPDATE {_quote_identifier(tablename)} SET {', '.join(fields)} WHERE rowid = ?", params)
    conn.commit()
    changed = cur.rowcount
    conn.close()
    if changed == 0:
        return {'error': 'not found'}, 404
    return {'ok': True}, 200


def excluir_linha(tablename: str, row_id: int, *, get_conn):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(f"DELETE FROM {_quote_identifier(tablename)} WHERE rowid = ?", (row_id,))
    conn.commit()
    deleted = cur.rowcount
    conn.close()
    if deleted == 0:
        return {'error': 'not found'}, 404
    return {'ok': True}, 200


def limpar_tabela(tablename: str, confirmar, *, get_conn):
    if tablename == 'pecas_master':
        return {'error': 'Limpeza no Master não é suportada.'}, 400
    if not confirmar:
        return {'error': 'Confirmação necessária (?confirm=1)'}, 400
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute(f"DELETE FROM {_quote_identifier(tablename)}")
        conn.commit()
        return {'ok': True, 'deleted': cur.rowcount}, 200
    except Exception as e:
        conn.rollback()
        return {'error': str(e)}, 500
    finally:
        conn.close()
