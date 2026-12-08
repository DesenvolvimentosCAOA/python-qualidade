"""Logistica > Embarques > Lotes: listagem, gravacao e exclusao dos lotes (sem HTTP).

Usado por app/routes/logistica/embarques/lotes.py. Cada funcao devolve (corpo, status).
O Cadastro de Lotes grava nas tabelas por modelo e reconstroi a Master; a tela de Lotes grava direto na Master."""
from __future__ import annotations

import math
from contextlib import contextmanager

from app.services.logistica.embarques.lotes import (
    COLUMNS,
    TABLE_NAME,
    _clean_text,
    _payload_values,
    _read_model_workbook,
    _resolve_model,
    _stats,
    _sync_master_update_to_model_tables,
    _where_clause,
)

NAO_ENCONTRADO = ({'ok': False, 'error': 'Lote não encontrado.'}, 404)


@contextmanager
def _sessao(connect):
    """Confirma ao sair sem erro (como `with conn:`) e sempre fecha a conexão."""
    conn = connect()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _erro(exc) -> tuple[dict, int]:
    return {'ok': False, 'error': str(exc)}, 400


def _inserir(conn, tabela: str, valores: dict) -> int:
    cur = conn.execute(f"INSERT INTO {tabela} ({', '.join(COLUMNS)}) VALUES ({', '.join('?' for _ in COLUMNS)})",
                       [valores[c] for c in COLUMNS])
    return int(cur.lastrowid)


def _atualizar(conn, tabela: str, valores: dict, rowid: int) -> None:
    conn.execute(f"UPDATE {tabela} SET {', '.join(f'{c} = ?' for c in COLUMNS)} WHERE ROWID = ?",
                 [*(valores[c] for c in COLUMNS), rowid])


def _lista(conn, tabela: str, coluna_data: str, args, page: int, page_size: int, **extra) -> dict:
    """Uma pagina da tabela, com filtro `q`, ordenada pela data (vazias por ultimo) e totais."""
    where_sql, params = _where_clause(args)
    total = int(conn.execute(f"SELECT COUNT(*) FROM {tabela}{where_sql}", params).fetchone()[0])
    total_pages = max(1, math.ceil(total / page_size))
    page = min(page, total_pages)
    rows = conn.execute(
        f"""
        SELECT ROWID AS rowid, {", ".join(COLUMNS)}
        FROM {tabela}
        {where_sql}
        ORDER BY
            CASE WHEN TRIM(IFNULL({coluna_data}, '')) = '' THEN 1 ELSE 0 END,
            date({coluna_data}) DESC,
            ROWID DESC
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, (page - 1) * page_size],
    ).fetchall()
    return {
        'ok': True,
        **extra,
        'rows': [dict(row) for row in rows],
        'pagination': {'page': page, 'page_size': page_size, 'total': total, 'total_pages': total_pages},
        'stats': _stats(conn, where_sql, params, tabela),
    }


def listar_cadastro(args, *, connect):
    try:
        chave, metadata = _resolve_model(args.get('modelo') or '')
        page = max(1, int(args.get('page', 1)))
        page_size = min(100, max(10, int(args.get('page_size', 20))))
    except (TypeError, ValueError) as exc:
        return _erro(exc)
    with _sessao(connect) as conn:
        return _lista(conn, metadata['table'], 'data_eta', args, page, page_size, model={'key': chave, **metadata}), 200


def listar_master(args, *, connect):
    try:
        page = max(1, int(args.get('page', 1)))
        page_size = min(100, max(10, int(args.get('page_size', 20))))
    except (TypeError, ValueError):
        page, page_size = 1, 20
    with _sessao(connect) as conn:
        return _lista(conn, TABLE_NAME, 'data_barcode', args, page, page_size), 200


def importar(modelo, arquivo, *, connect, reconstruir_master):
    """Cria ou atualiza (pelo nome do lote) as linhas da planilha na tabela do modelo e reconstroi a Master."""
    try:
        chave, metadata = _resolve_model(modelo or '')
        if not arquivo:
            raise ValueError('Selecione uma planilha XLSX.')
        linhas, vazias = _read_model_workbook(arquivo)
    except ValueError as exc:
        return _erro(exc)
    tabela = metadata['table']
    novos = atualizados = 0
    with _sessao(connect) as conn:
        existentes = {
            _clean_text(row['lotes']).upper(): int(row['rowid'])
            for row in conn.execute(f"SELECT ROWID AS rowid, lotes FROM {tabela} ORDER BY ROWID").fetchall()
            if _clean_text(row['lotes'])
        }
        for valores in linhas:
            lote = _clean_text(valores['lotes']).upper()
            if existentes.get(lote):
                _atualizar(conn, tabela, valores, existentes[lote])
                atualizados += 1
            else:
                existentes[lote] = _inserir(conn, tabela, valores)
                novos += 1
    master = reconstruir_master()
    return {
        'ok': True, 'model': chave, 'inserted': novos, 'updated': atualizados, 'skipped': vazias,
        'master_total': master['total'],
        'message': f'Importação concluída: {novos} novo(s), {atualizados} atualizado(s) e {vazias} linha(s) vazia(s) ignorada(s).',
    }, 200


def salvar_cadastro(payload, *, connect, reconstruir_master):
    try:
        chave, metadata = _resolve_model(payload.get('modelo') or '')
        valores = _payload_values(payload)
        rowid = int(payload.get('rowid') or 0)
    except (TypeError, ValueError) as exc:
        return _erro(exc)
    tabela = metadata['table']
    with _sessao(connect) as conn:
        if rowid:
            if not conn.execute(f"SELECT 1 FROM {tabela} WHERE ROWID = ?", (rowid,)).fetchone():
                return NAO_ENCONTRADO
            _atualizar(conn, tabela, valores, rowid)
            mensagem = f"Lote {metadata['label']} atualizado com sucesso."
        else:
            rowid = _inserir(conn, tabela, valores)
            mensagem = f"Lote {metadata['label']} cadastrado com sucesso."
    master = reconstruir_master()
    return {'ok': True, 'rowid': rowid, 'model': chave, 'master_total': master['total'], 'message': mensagem}, 200


def excluir_cadastro(modelo, rowid, *, connect, reconstruir_master):
    try:
        _chave, metadata = _resolve_model(modelo)
    except ValueError as exc:
        return _erro(exc)
    with _sessao(connect) as conn:
        if conn.execute(f"DELETE FROM {metadata['table']} WHERE ROWID = ?", (rowid,)).rowcount == 0:
            return NAO_ENCONTRADO
    master = reconstruir_master()
    return {'ok': True, 'master_total': master['total'], 'message': 'Registro removido e Master atualizada.'}, 200


def salvar_master(payload, *, connect):
    try:
        valores = _payload_values(payload)
        rowid = int(payload.get('rowid') or 0)
    except (TypeError, ValueError) as exc:
        return _erro(exc)
    sincronia = {'rows': 0, 'tables': []}
    with _sessao(connect) as conn:
        if rowid:
            antes = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM {TABLE_NAME} WHERE ROWID = ?", (rowid,)).fetchone()
            if not antes:
                return NAO_ENCONTRADO
            _atualizar(conn, TABLE_NAME, valores, rowid)
            sincronia = _sync_master_update_to_model_tables(conn, {c: antes[c] for c in COLUMNS}, valores)
            mensagem = 'Lote atualizado com sucesso.'
        else:
            rowid = _inserir(conn, TABLE_NAME, valores)
            mensagem = 'Lote cadastrado com sucesso.'
    return {'ok': True, 'rowid': rowid, 'message': mensagem,
            'synced_rows': sincronia['rows'], 'synced_tables': sincronia['tables']}, 200


def excluir_master(rowid, *, connect):
    with _sessao(connect) as conn:
        if conn.execute(f"DELETE FROM {TABLE_NAME} WHERE ROWID = ?", (rowid,)).rowcount == 0:
            return NAO_ENCONTRADO
    return {'ok': True, 'message': 'Lote removido com sucesso.'}, 200
