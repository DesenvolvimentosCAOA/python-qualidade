"""API de reclamacoes do SQE (regra e SQL, sem HTTP).

Usado por app/routes/sqe/api/reclamacao.py; cada funcao devolve (corpo, status)."""
from __future__ import annotations

COLUNAS = "id, external_id, title, description, system, created_at"
CAMPOS_EDITAVEIS = ('external_id', 'title', 'description')
NAO_ENCONTRADO = ({'error': 'not found'}, 404)


def _inteiro(valor, padrao: int) -> int:
    try:
        return int(valor if valor is not None else padrao)
    except ValueError:
        return padrao


def _um(conn, where: str, param):
    row = conn.execute(f"SELECT {COLUNAS} FROM reclamacoes WHERE {where}", (param,)).fetchone()
    return (dict(row), 200) if row else NAO_ENCONTRADO


def buscar_por_external_id(external_id, *, get_conn):
    conn = get_conn()
    try:
        return _um(conn, "external_id = ? AND system = 'sqe'", external_id)
    finally:
        conn.close()


def buscar_por_id(rid, *, get_conn):
    conn = get_conn()
    try:
        return _um(conn, "id = ? AND system = 'sqe'", rid)
    finally:
        conn.close()


def listar(q, page, per_page, *, get_conn):
    """`page` e `per_page` chegam como texto da query string."""
    q = (q or '').strip()
    page = _inteiro(page, 1)
    per_page = _inteiro(per_page, 20)
    where = "system = 'sqe'"
    params: list = []
    if q:
        where += " AND (external_id LIKE ? OR title LIKE ?)"
        params += [f"%{q}%", f"%{q}%"]
    conn = get_conn()
    try:
        total = conn.execute(f"SELECT COUNT(1) FROM reclamacoes WHERE {where}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT {COLUNAS} FROM reclamacoes WHERE {where} "
            "ORDER BY datetime(created_at) DESC, id DESC LIMIT ? OFFSET ?",
            params + [per_page, (page - 1) * per_page],
        ).fetchall()
    finally:
        conn.close()
    return {'items': [dict(r) for r in rows], 'page': page, 'per_page': per_page, 'total': total}, 200


def criar(dados, *, get_conn):
    external_id = dados.get('external_id')
    title = dados.get('title')
    if not external_id or not title:
        return {'error': 'external_id and title are required'}, 400
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO reclamacoes (external_id, title, description, system) VALUES (?, ?, ?, 'sqe')",
            (external_id, title, dados.get('description', '')),
        )
        conn.commit()
        return _um(conn, "id = ?", cur.lastrowid)[0], 201
    finally:
        conn.close()


def atualizar(rid, dados, *, get_conn):
    conn = get_conn()
    try:
        if not conn.execute("SELECT id FROM reclamacoes WHERE id = ? AND system = 'sqe'", (rid,)).fetchone():
            return NAO_ENCONTRADO
        campos = [k for k in CAMPOS_EDITAVEIS if k in dados]
        if campos:
            conn.execute(
                f"UPDATE reclamacoes SET {', '.join(f'{k} = ?' for k in campos)} WHERE id = ?",
                [dados[k] for k in campos] + [rid],
            )
            conn.commit()
        return _um(conn, "id = ?", rid)
    finally:
        conn.close()


def excluir(rid, *, get_conn):
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM reclamacoes WHERE id = ? AND system = 'sqe'", (rid,))
        conn.commit()
        return ({'status': 'deleted'}, 200) if cur.rowcount else NAO_ENCONTRADO
    finally:
        conn.close()
