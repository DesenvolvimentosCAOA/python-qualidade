from flask import request, jsonify
from app.routes import bp, login_required
from app.db_sqlite import get_conn, init_sqe
import sqlite3


@bp.route('/api/sqe/reclamacao/<string:external_id>')
@login_required
def api_get_reclamacao_by_external_id(external_id):
    init_sqe()
    conn = get_conn('sqe')
    cur = conn.cursor()
    cur.execute("SELECT id, external_id, title, description, system, created_at FROM reclamacoes WHERE external_id = ? AND system = 'sqe'", (external_id,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return jsonify({'error': 'not found'}), 404
    return jsonify(dict(row))


@bp.route('/api/sqe/reclamacao/int/<int:rid>')
@login_required
def api_get_reclamacao_by_id(rid):
    init_sqe()
    conn = get_conn('sqe')
    cur = conn.cursor()
    cur.execute("SELECT id, external_id, title, description, system, created_at FROM reclamacoes WHERE id = ? AND system = 'sqe'", (rid,))
    row = cur.fetchone()
    conn.close()
    if not row:
        return jsonify({'error': 'not found'}), 404
    return jsonify(dict(row))


@bp.route('/api/sqe/reclamacoes')
@login_required
def api_list_reclamacoes():
    q = request.args.get('q', '').strip()
    try:
        page = int(request.args.get('page', 1))
    except ValueError:
        page = 1
    try:
        per_page = int(request.args.get('per_page', 20))
    except ValueError:
        per_page = 20

    init_sqe()
    conn = get_conn('sqe')
    cur = conn.cursor()
    base_sql = "SELECT id, external_id, title, description, system, created_at FROM reclamacoes WHERE system = 'sqe'"
    params = []
    if q:
        base_sql += " AND (external_id LIKE ? OR title LIKE ?)"
        like = f"%{q}%"
        params.extend([like, like])
    count_sql = f"SELECT COUNT(1) FROM ({base_sql})"
    cur.execute(count_sql, params)
    total = cur.fetchone()[0]
    base_sql += " ORDER BY datetime(created_at) DESC, id DESC LIMIT ? OFFSET ?"
    params.extend([per_page, (page - 1) * per_page])
    cur.execute(base_sql, params)
    items = [dict(r) for r in cur.fetchall()]
    conn.close()
    return jsonify({'items': items, 'page': page, 'per_page': per_page, 'total': total})


@bp.route('/api/sqe/reclamacao', methods=['POST'])
@login_required
def api_create_reclamacao():
    data = request.get_json(silent=True) or {}
    external_id = data.get('external_id')
    title = data.get('title')
    description = data.get('description', '')
    if not external_id or not title:
        return jsonify({'error': 'external_id and title are required'}), 400

    init_sqe()
    conn = get_conn('sqe')
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO reclamacoes (external_id, title, description, system) VALUES (?, ?, ?, 'sqe')",
        (external_id, title, description),
    )
    conn.commit()
    rid = cur.lastrowid
    cur.execute("SELECT id, external_id, title, description, system, created_at FROM reclamacoes WHERE id = ?", (rid,))
    row = cur.fetchone()
    conn.close()
    return jsonify(dict(row)), 201


@bp.route('/api/sqe/reclamacao/<int:rid>', methods=['PUT'])
@login_required
def api_update_reclamacao(rid):
    init_sqe()
    conn = get_conn('sqe')
    cur = conn.cursor()
    cur.execute("SELECT id FROM reclamacoes WHERE id = ? AND system = 'sqe'", (rid,))
    if not cur.fetchone():
        conn.close()
        return jsonify({'error': 'not found'}), 404
    data = request.get_json(silent=True) or {}
    fields = []
    params = []
    for key in ('external_id', 'title', 'description'):
        if key in data:
            fields.append(f"{key} = ?")
            params.append(data[key])
    if fields:
        params.append(rid)
        cur.execute(f"UPDATE reclamacoes SET {', '.join(fields)} WHERE id = ?", params)
        conn.commit()
    cur.execute("SELECT id, external_id, title, description, system, created_at FROM reclamacoes WHERE id = ?", (rid,))
    row = cur.fetchone()
    conn.close()
    return jsonify(dict(row))


@bp.route('/api/sqe/reclamacao/<int:rid>', methods=['DELETE'])
@login_required
def api_delete_reclamacao(rid):
    init_sqe()
    conn = get_conn('sqe')
    cur = conn.cursor()
    cur.execute("DELETE FROM reclamacoes WHERE id = ? AND system = 'sqe'", (rid,))
    conn.commit()
    deleted = cur.rowcount
    conn.close()
    if deleted == 0:
        return jsonify({'error': 'not found'}), 404
    return jsonify({'status': 'deleted'})
