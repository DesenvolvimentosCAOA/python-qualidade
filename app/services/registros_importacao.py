"""Registros > Importação de planilha: leitura dos cabeçalhos e localização da linha existente (sem HTTP).

Compartilhado por SQE e Logística; cada sistema entrega os seus apelidos de cabeçalho."""
from __future__ import annotations

import sqlite3
from io import BytesIO

from openpyxl import load_workbook

from app.common.text import int_or_default as _coerce_int, normalize_key as _normalize_key


def carregar_planilha(file_storage, aliases: dict) -> tuple[list[str], list[tuple]]:
    """(campo de cada coluna, linhas). `aliases` traduz o texto do cabeçalho (normalizado) para o nome do campo."""
    workbook = load_workbook(filename=BytesIO(file_storage.read()), read_only=True, data_only=True)
    rows_iter = workbook.worksheets[0].iter_rows(values_only=True)
    headers = next(rows_iter, None)
    if not headers:
        raise ValueError('Planilha vazia.')
    header_keys = [aliases.get(_normalize_key(header)) or '' for header in headers]
    if not any(header_keys):
        raise ValueError('Cabeçalhos incompatíveis com a importação de registros.')
    return header_keys, list(rows_iter)


def localizar_linha_existente(cur: sqlite3.Cursor, table_name: str, normalized: dict) -> int | None:
    """Id da linha já gravada: pelo `id` informado ou, senão, pelo BQR."""
    explicit_id = _coerce_int(normalized.get('id'), 0)
    if explicit_id > 0:
        row = cur.execute(f'SELECT id FROM {table_name} WHERE id=?', (explicit_id,)).fetchone()
        if row:
            return int(row[0])
    bqr = str(normalized.get('bqr') or '').strip()
    if bqr:
        row = cur.execute(f'SELECT id FROM {table_name} WHERE UPPER(TRIM(bqr)) = UPPER(TRIM(?)) ORDER BY id DESC LIMIT 1', (bqr,)).fetchone()
        if row:
            return int(row[0])
    return None
