import re
import sqlite3
import time
from flask import render_template, request, jsonify, session
from app.routes import bp, login_required
from app.db_sqlite import get_conn, init_sqe
from app.routes.usuarios import bd_usuarios
from app.timezone_utils import brasilia_display_timestamp, brasilia_timestamp


def _ensure_column(cur, table: str, column: str, coltype: str) -> None:
    cur.execute(f"PRAGMA table_info({table})")
    cols = {row[1] for row in cur.fetchall()}
    if column not in cols:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {coltype}")


def _normalize_tempo(raw: str) -> str:
    s = (raw or '').strip()
    if not s:
        return ''

    # Already hh:mm:ss
    m_full = re.fullmatch(r"(\d{1,2}):(\d{1,2}):(\d{1,2})", s)
    if m_full:
        h, m, sec = (int(m_full.group(i)) for i in range(1, 4))
        return f"{h:02d}:{m:02d}:{sec:02d}"

    # mm:ss -> assume hours = 00
    m_mmss = re.fullmatch(r"(\d{1,2}):(\d{1,2})", s)
    if m_mmss:
        m_val, sec = (int(m_mmss.group(i)) for i in range(1, 3))
        return f"00:{m_val:02d}:{sec:02d}"

    # Seconds only -> convert
    m_sec = re.fullmatch(r"\d+", s)
    if m_sec:
        total = int(s)
        h, rem = divmod(total, 3600)
        m_val, sec = divmod(rem, 60)
        return f"{h:02d}:{m_val:02d}:{sec:02d}"

    return s


def _current_timestamp() -> str:
    return brasilia_timestamp()


def _current_timestamp_br() -> str:
    return brasilia_display_timestamp()


def _normalize_for_compare(value) -> str:
    return (value or '').strip().upper()


def _has_matching_launch(cur, table_name: str, criteria: list[tuple[str, str]]) -> bool:
    if not criteria:
        return False

    where_parts: list[str] = []
    params: list[object] = []
    for column, value in criteria:
        where_parts.append(f'UPPER(COALESCE(TRIM({column}), "")) = ?')
        params.append(_normalize_for_compare(value))

    sql = f'SELECT 1 FROM {table_name} WHERE ' + ' AND '.join(where_parts) + ' LIMIT 1'
    cur.execute(sql, tuple(params))
    return cur.fetchone() is not None


def _convert_iso_to_br(val: str) -> str:
    if not val:
        return ''
    s = str(val).strip()
    if '/' in s:
        return s
    try:
        dt = datetime.strptime(s, '%Y-%m-%d %H:%M:%S')
        return dt.strftime('%d/%m/%Y %H:%M')
    except Exception:
        pass
    try:
        dt = datetime.strptime(s, '%Y-%m-%d')
        return dt.strftime('%d/%m/%Y')
    except Exception:
        return s


def _migrate_dates(conn, table: str) -> None:
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT id, data FROM {table} WHERE data IS NOT NULL")
        rows = cur.fetchall()
        updates = []
        for row in rows:
            rid, data = row
            new_val = _convert_iso_to_br(data)
            if new_val != data:
                updates.append((new_val, rid))
        if updates:
            cur.executemany(f"UPDATE {table} SET data = ? WHERE id = ?", updates)
            conn.commit()
    except Exception:
        pass


def _current_colaborador() -> str:
    username = (session.get('username') or '').strip()
    perfil = (session.get('perfil') or '').strip()

    # Tenta buscar no cadastro de usuários (coluna Colaborador = matricula + nome)
    try:
        bd_usuarios.ensure_schema()
        if username.isdigit():
            conn = sqlite3.connect(bd_usuarios.DB_PATH)
            cur = conn.cursor()
            cur.execute("SELECT Colaborador FROM usuarios WHERE Matricula = ? LIMIT 1", (int(username),))
            row = cur.fetchone()
            conn.close()
            if row and row[0]:
                return str(row[0])
    except Exception:
        pass

    if username and perfil:
        return f"{username} - {perfil}"
    return username


@bp.route('/sqe/registros/lancamento')
@login_required
def sq_registros_lancamento():
    return render_template('sqe/registros/lancamento.html', system_name='sqe')


@bp.post('/sqe/registros/lancamento/retrabalho')
@login_required
def sq_registros_lancamento_retrabalho_save():
    """Cria um registro de retrabalho em bd_inputdados_retrabalho."""
    try:
        ensure_input_retrabalho_table()
        payload = request.get_json(silent=True) or {}
        data = _current_timestamp_br()
        part_number = (payload.get('part_number') or '').strip()
        part_name = (payload.get('part_name') or '').strip()
        qtd = (payload.get('qtd') or '').strip()
        prob = (payload.get('prob') or '').strip()
        tempo = (payload.get('tempo') or '').strip()
        code = (payload.get('code') or '').strip()
        colaborador = _current_colaborador()
        lote = (payload.get('lote') or '').strip()
        lote_case = (payload.get('lote_case') or '').strip()
        predio = (payload.get('predio') or '').strip()
        modelo = (payload.get('modelo') or '').strip()
        marca = (payload.get('marca') or '').strip().upper()

        if not data:
            return jsonify({'ok': False, 'error': 'Data é obrigatória.'}), 400
        if not part_number or not part_name:
            return jsonify({'ok': False, 'error': 'Part number e part name são obrigatórios.'}), 400
        if not qtd:
            return jsonify({'ok': False, 'error': 'Quantidade é obrigatória.'}), 400
        if not code:
            return jsonify({'ok': False, 'error': 'Código é obrigatório.'}), 400

        tempo = _normalize_tempo(tempo)
        created_at_epoch = int(time.time())

        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            cur.execute('BEGIN IMMEDIATE')
            duplicate_criteria = [
                ('selected_id', payload.get('selected_id') or ''),
                ('code', code),
                ('part_number', part_number),
                ('lote', lote),
                ('lote_case', lote_case),
            ]
            if _has_matching_launch(cur, 'bd_inputdados_retrabalho', duplicate_criteria):
                conn.rollback()
                return jsonify({'ok': False, 'error': 'Já existe um lançamento de retrabalho para este item com o mesmo lote e case. Para lançar novamente, informe uma case diferente.'}), 409

            cur.execute(
                """
                INSERT INTO bd_inputdados_retrabalho (data, part_number, part_name, modelo, marca, qtd, prob, tempo, code, colaborador, lote, lote_case, predio, selected_id, created_at_epoch)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (data, part_number, part_name, modelo, marca, qtd, prob, tempo, code, colaborador, lote, lote_case, predio, payload.get('selected_id') or '', created_at_epoch),
            )
            conn.commit()
        finally:
            conn.close()

        return jsonify({'ok': True})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@bp.post('/sqe/registros/lancamento/inspecao')
@login_required
def sq_registros_lancamento_inspecao_save():
    """Cria um registro de inspeção em bd_inputdados_inspecao."""
    try:
        ensure_input_inspecao_table()
        payload = request.get_json(silent=True) or {}
        data = _current_timestamp_br()
        part_number = (payload.get('part_number') or '').strip()
        part_name = (payload.get('part_name') or '').strip()
        qtd_ok = (payload.get('qtd_ok') or '').strip()
        qtd_ng = (payload.get('qtd_ng') or '').strip()
        qtd_ttl = (payload.get('qtd_ttl') or '').strip()
        tempo = (payload.get('tempo') or '').strip()
        prob = (payload.get('prob') or '').strip()
        code = (payload.get('code') or '').strip()
        colaborador = _current_colaborador()
        lote = (payload.get('lote') or '').strip()
        lote_case = (payload.get('lote_case') or '').strip()
        predio = (payload.get('predio') or '').strip()
        modelo = (payload.get('modelo') or '').strip()
        marca = (payload.get('marca') or '').strip().upper()

        if not data:
            return jsonify({'ok': False, 'error': 'Data é obrigatória.'}), 400
        if not part_number or not part_name:
            return jsonify({'ok': False, 'error': 'Part number e part name são obrigatórios.'}), 400
        if not code:
            return jsonify({'ok': False, 'error': 'Código é obrigatório.'}), 400
        if qtd_ok == '' or qtd_ng == '':
            return jsonify({'ok': False, 'error': 'Quantidade OK e NG são obrigatórias.'}), 400

        # Calcula total se vier vazio
        if not qtd_ttl:
            try:
                ok_val = int(qtd_ok or 0)
                ng_val = int(qtd_ng or 0)
                qtd_ttl = str(ok_val + ng_val)
            except Exception:
                qtd_ttl = ''

        tempo = _normalize_tempo(tempo)
        created_at_epoch = int(time.time())

        conn = get_conn('sqe')
        try:
            cur = conn.cursor()
            cur.execute('BEGIN IMMEDIATE')
            duplicate_criteria = [
                ('selected_id', payload.get('selected_id') or ''),
                ('code', code),
                ('part_number', part_number),
                ('lote', lote),
                ('lote_case', lote_case),
            ]
            if _has_matching_launch(cur, 'bd_inputdados_inspecao', duplicate_criteria):
                conn.rollback()
                return jsonify({'ok': False, 'error': 'Já existe um lançamento de inspeção para este item com o mesmo lote e case. Para lançar novamente, informe uma case diferente.'}), 409

            cur.execute(
                """
                INSERT INTO bd_inputdados_inspecao (data, part_number, part_name, modelo, marca, qtd_ok, qtd_ng, qtd_ttl, tempo, prob, code, colaborador, lote, lote_case, predio, selected_id, created_at_epoch)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (data, part_number, part_name, modelo, marca, qtd_ok, qtd_ng, qtd_ttl, tempo, prob, code, colaborador, lote, lote_case, predio, payload.get('selected_id') or '', created_at_epoch),
            )
            conn.commit()
        finally:
            conn.close()

        return jsonify({'ok': True})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500

def ensure_input_retrabalho_table() -> None:
    init_sqe()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_inputdados_retrabalho (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                part_number TEXT,
                part_name TEXT,
                modelo TEXT,
                marca TEXT,
                qtd TEXT,
                prob TEXT,
                tempo TEXT,
                code TEXT,
                colaborador TEXT,
                lote TEXT,
                lote_case TEXT,
                predio TEXT,
                selected_id TEXT,
                created_at_epoch INTEGER
            )
            """
        )
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'tempo', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'lote', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'lote_case', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'predio', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'selected_id', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'modelo', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'marca', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_retrabalho', 'created_at_epoch', 'INTEGER')
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_inputdados_retrabalho_selected_id '
            'ON bd_inputdados_retrabalho(selected_id)'
        )
        conn.commit()
        _migrate_dates(conn, 'bd_inputdados_retrabalho')
    finally:
        conn.close()
def ensure_input_inspecao_table() -> None:
    init_sqe()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_inputdados_inspecao (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                data TEXT,
                part_number TEXT,
                part_name TEXT,
                modelo TEXT,
                marca TEXT,
                qtd_ok TEXT,
                qtd_ng TEXT,
                qtd_ttl TEXT,
                tempo TEXT,
                prob TEXT,
                code TEXT,
                colaborador TEXT,
                lote TEXT,
                lote_case TEXT,
                predio TEXT,
                selected_id TEXT,
                created_at_epoch INTEGER
            )
            """
        )
        _ensure_column(cur, 'bd_inputdados_inspecao', 'tempo', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'lote', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'lote_case', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'predio', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'selected_id', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'modelo', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'marca', 'TEXT')
        _ensure_column(cur, 'bd_inputdados_inspecao', 'created_at_epoch', 'INTEGER')
        cur.execute(
            'CREATE INDEX IF NOT EXISTS idx_inputdados_inspecao_selected_id '
            'ON bd_inputdados_inspecao(selected_id)'
        )
        conn.commit()
        _migrate_dates(conn, 'bd_inputdados_inspecao')
    finally:
        conn.close()
# Ensure tables on import
ensure_input_retrabalho_table()
ensure_input_inspecao_table()
