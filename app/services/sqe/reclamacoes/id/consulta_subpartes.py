"""SQE > Reclamações > ID: consulta do cadastro de sub-partes de um Part Number (sem HTTP)."""
from __future__ import annotations

_BUSCA = ('(UPPER(COALESCE(sub_number, "")) LIKE UPPER(?) OR UPPER(COALESCE(sub_name, "")) LIKE UPPER(?) '
          'OR UPPER(COALESCE(modelo, "")) LIKE UPPER(?))')


def limite_e_inicio(limit, offset) -> tuple[int, int]:
    """Limite entre 1 e 200 (padrão 50) e início nunca negativo; valores inválidos usam o padrão."""
    try:
        limite = max(min(int(limit or 50), 200), 1)
    except Exception:
        limite = 50
    try:
        inicio = max(int(offset or 0), 0)
    except Exception:
        inicio = 0
    return limite, inicio


def listar(part_number: str, *, marca: str, busca: str, limite: int, inicio: int, connect, chave_da_marca) -> tuple[list[dict], int]:
    """(itens da página, total). `marca` já é o rótulo cadastrado; vazio não filtra."""
    where = ['UPPER(COALESCE(part_number, "")) = UPPER(?)']
    params: list[object] = [part_number]
    if marca:
        where.append('UPPER(COALESCE(marca, "")) = UPPER(?)')
        params.append(marca)
    if busca:
        where.append(_BUSCA)
        params.extend([f'%{busca}%'] * 3)
    where_sql = 'WHERE ' + ' AND '.join(where)
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(1) FROM bd_subpartes {where_sql}', params)
        total = int((cur.fetchone() or [0])[0] or 0)
        cur.execute(
            'SELECT rowid AS rid, part_number, part_name, sub_number, sub_name, modelo, marca '
            f'FROM bd_subpartes {where_sql} '
            "ORDER BY UPPER(COALESCE(sub_number, '')), UPPER(COALESCE(sub_name, '')) LIMIT ? OFFSET ?",
            [*params, limite, inicio])
        linhas = cur.fetchall()
    finally:
        conn.close()
    return [_item(linha, chave_da_marca) for linha in linhas or []], total


def _item(linha, chave_da_marca) -> dict:
    item = {campo: (linha[campo] or '').strip()
            for campo in ('part_number', 'part_name', 'sub_number', 'sub_name', 'modelo', 'marca')}
    chave = chave_da_marca(item['marca'])
    foto = f"/sqe/sub-partes/foto?marca={chave}&sub_number={item['sub_number']}" if chave and item['sub_number'] else ''
    return {'id': int(linha['rid'] or 0), **item, 'foto_url': foto}
