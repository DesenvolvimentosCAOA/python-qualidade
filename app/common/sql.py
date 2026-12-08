"""Pequenos utilitários SQLite compartilhados.

Cópia única das funções que antes estavam repetidas em vários módulos.
"""
import re
import sqlite3


def record_belongs_to_user(row: sqlite3.Row, username: str, colaborador: str) -> bool:
    created_by = str(row['created_by'] or '').strip()
    owner_name = str(row['colaborador'] or '').strip()
    if username and created_by and created_by.casefold() == username.casefold():
        return True
    if colaborador and owner_name and owner_name.casefold() == colaborador.casefold():
        return True
    return False


def table_exists(cur: sqlite3.Cursor, table_name: str) -> bool:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1", (table_name,))
    return cur.fetchone() is not None


def reset_table_sequence(cur: sqlite3.Cursor, table_name: str) -> None:
    cur.execute(f'SELECT IFNULL(MAX(id),0) FROM {table_name}')
    new_max = cur.fetchone()[0]
    if new_max == 0:
        cur.execute('DELETE FROM sqlite_sequence WHERE name=?', (table_name,))
    else:
        cur.execute('UPDATE sqlite_sequence SET seq=? WHERE name=?', (new_max, table_name))


def delete_from_table_if_exists(cur: sqlite3.Cursor, table_name: str, where_clause: str, params: tuple) -> None:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    if not cur.fetchone():
        return
    cur.execute(f'DELETE FROM {table_name} WHERE {where_clause}', params)


def quote_identifier(name) -> str:
    """Nome de tabela/coluna entre aspas duplas (aspas internas dobradas). Só para identificadores, nunca para valores.

    Rótulo legado de coluna (com espaço, acento, '.', '/' ou parênteses, ex.: 'Part Number', 'Peça') vira o nome
    real da coluna no padrão `nome_coluna` (ver app/schema/normalizar_colunas.py). Nomes com hífen (tabelas job_*) não mudam."""
    return '"' + coluna_db(name).replace('"', '""') + '"'


_ROTULO_LEGADO = re.compile(r'[\s./()]|[^\x00-\x7f]')


def coluna_db(name) -> str:
    """'Part Number' -> 'part_number'; nomes já no padrão (ou de tabela) voltam iguais."""
    texto = str(name or '')
    if _ROTULO_LEGADO.search(texto):
        from app.schema.normalizar_colunas import nome_padrao
        return nome_padrao(texto)
    return texto


class LinhaRotulada(sqlite3.Row):
    """sqlite3.Row que também aceita o rótulo de tela da coluna: linha['Peça'] lê a coluna `peca`."""

    def __getitem__(self, key):
        try:
            return super().__getitem__(key)
        except (IndexError, KeyError):
            if isinstance(key, str) and coluna_db(key) != key:
                return super().__getitem__(coluna_db(key))
            raise


def rotular_linha(item: dict, rotulos) -> dict:
    """Troca no dicionário as chaves `nome_coluna` pelos rótulos de tela informados (ex.: 'peca' -> 'Peça')."""
    for rotulo in rotulos:
        real = coluna_db(rotulo)
        if real != rotulo and real in item:
            item[rotulo] = item.pop(real)
    return item


def coluna_select(name) -> str:
    """Item de SELECT que devolve a coluna com o rótulo de tela como chave: '"part_number" AS "Part Number"'."""
    real = coluna_db(name)
    if real == str(name or ''):
        return quote_identifier(name)
    return quote_identifier(real) + ' AS "' + str(name).replace('"', '""') + '"'
