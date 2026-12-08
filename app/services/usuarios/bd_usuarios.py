"""Regras de negocio de usuarios > bd_usuarios (sem HTTP).

Usado pelas rotas em app/routes/usuarios/bd_usuarios.py; pode ser testado sem Flask."""
from __future__ import annotations

import sqlite3
from datetime import datetime

from app.common import catalogo_usuarios as _catalogo
from app.common import estacoes as _estacoes
from app.schema import schema_usuarios as _schema_usuarios
from app.timezone_utils import BRASILIA_TZ
from typing import Dict
from typing import Optional
import os


ONLINE_ACTIVE_WINDOW_SECONDS = 90

SETOR_VALUE_ALIASES = {
    'QUALIDADE': 'QUALIDADE QA',
    'QUALIDADE QA': 'QUALIDADE QA',
    'FAI': 'FAI/PDI',
    'PDI': 'FAI/PDI',
    'FAI/PDI': 'FAI/PDI',
    'MANUTENÇÃO': 'MANUTENCAO',
}

CARGO_VALUE_ALIASES = {
    'TEMPORÁRIO': 'TEMPORARIO',
}

# Turnos aceitos (valor gravado = rótulo exibido). Variações comuns são normalizadas em _normalize_turno.
TURNO_OPTIONS = ('1°', '2°', '3°', 'ADM', '12*36')

TURNO_VALUE_ALIASES = {
    '1': '1°', '1°': '1°', '1º': '1°', '1O': '1°', '1°TURNO': '1°', '1ºTURNO': '1°', '1TURNO': '1°', 'PRIMEIRO': '1°',
    '2': '2°', '2°': '2°', '2º': '2°', '2O': '2°', '2°TURNO': '2°', '2ºTURNO': '2°', '2TURNO': '2°', 'SEGUNDO': '2°',
    '3': '3°', '3°': '3°', '3º': '3°', '3O': '3°', '3°TURNO': '3°', '3ºTURNO': '3°', '3TURNO': '3°', 'TERCEIRO': '3°',
    'ADM': 'ADM', 'ADMINISTRATIVO': 'ADM',
    '12*36': '12*36', '12X36': '12*36', '12/36': '12*36', '12POR36': '12*36',
}

# Páginas renomeadas na navegação: (sistema, menu, nome antigo) -> nome novo.
# As permissões continuam gravadas com o nome antigo até a próxima vez que forem salvas;
# na leitura são tratadas como da página nova, então ninguém perde acesso com a troca de nome.
PAGE_RENAMES = {
    ('sqe', 'Registros', 'Cadastro'): 'Cadastro - Atividades',
}


def _canonical_access_items(items: list[dict]) -> list[dict]:
    """Aplica PAGE_RENAMES e une linhas que passam a ter a mesma página (OR das permissões)."""
    merged: dict[tuple[str, str, str], dict] = {}
    for item in items:
        key = (item['sistema'], item['menu'], item['pagina'])
        pagina = PAGE_RENAMES.get(key, item['pagina'])
        target_key = (item['sistema'], item['menu'], pagina)
        current = merged.get(target_key)
        if current is None:
            merged[target_key] = {**item, 'pagina': pagina}
            continue
        current['visualizar'] = max(int(current.get('visualizar') or 0), int(item.get('visualizar') or 0))
        current['interagir'] = max(int(current.get('interagir') or 0), int(item.get('interagir') or 0))
    return list(merged.values())


SCHEMA_META_TABLE = '_usuarios_meta'


def _presence_meta(last_seen_at: datetime | None, now: datetime) -> tuple[int | None, str, str]:
    if last_seen_at is None:
        return None, 'offline', 'Sem sinal recente'

    age_seconds = max(int((now - last_seen_at).total_seconds()), 0)
    if age_seconds <= ONLINE_ACTIVE_WINDOW_SECONDS:
        return age_seconds, 'online', 'Ativo agora'
    return age_seconds, 'recent', 'Atividade recente'


def _normalize_setor(value: str | None) -> str:
    normalized = str(value or '').strip().upper()
    return SETOR_VALUE_ALIASES.get(normalized, normalized)


def _normalize_estacao_unica(value: str | None) -> str:
    """Uma única estação (a das regras por estação); ValueError se não existir."""
    lista = _estacoes.normalizar(value)
    if len(lista) != 1:
        raise ValueError('Estação inválida.')
    return lista[0]


def _normalize_cargo(value: str | None) -> str:
    normalized = str(value or '').strip().upper()
    return CARGO_VALUE_ALIASES.get(normalized, normalized)


def _normalize_turno(value: str | None) -> str:
    """Retorna um dos TURNO_OPTIONS, '' para vazio; ValueError para valor fora da lista."""
    raw = str(value or '').strip()
    if not raw:
        return ''
    token = ''.join(raw.upper().split())
    turno = TURNO_VALUE_ALIASES.get(token) or TURNO_VALUE_ALIASES.get(token.replace('TURNO', ''))
    if not turno:
        raise ValueError(f"Turno inválido: {raw}. Use {', '.join(TURNO_OPTIONS)}.")
    return turno


def _normalize_estacoes(value) -> str:
    """Lista (ou texto) de estações -> texto gravado em usuarios.Estacao ('BODY, TRIM'). ValueError se alguma não existir."""
    return _estacoes.juntar(_estacoes.normalizar(value))


def _migrate_text_values(cur, table: str, column: str, source_values: tuple[str, ...], target_value: str) -> None:
    placeholders = ', '.join('?' for _ in source_values)
    cur.execute(
        f"""
        UPDATE {table}
           SET {column} = ?
         WHERE UPPER(TRIM(COALESCE({column}, ''))) IN ({placeholders})
        """,
        (target_value, *source_values),
    )


def _migrate_scope_setores(cur, source_values: tuple[str, ...], target_value: str) -> None:
    for source_value in source_values:
        cur.execute(
            """
            INSERT INTO setor_cargo_acessos (setor, cargo, sistema, menu, pagina, visualizar, interagir)
            SELECT ?, cargo, sistema, menu, pagina, visualizar, interagir
              FROM setor_cargo_acessos
             WHERE UPPER(TRIM(COALESCE(setor, ''))) = ?
            ON CONFLICT(setor, cargo, sistema, menu, pagina) DO UPDATE SET
                visualizar = MAX(visualizar, excluded.visualizar),
                interagir = MAX(interagir, excluded.interagir)
            """,
            (target_value, source_value),
        )

    placeholders = ', '.join('?' for _ in source_values)
    cur.execute(
        f"DELETE FROM setor_cargo_acessos WHERE UPPER(TRIM(COALESCE(setor, ''))) IN ({placeholders})",
        source_values,
    )


def _ensure_schema_meta_table(cur) -> None:
    # DDL em app/schema/schema_usuarios.py
    _schema_usuarios.ensure_meta_table(cur, SCHEMA_META_TABLE)


def _get_schema_meta_value(cur, key: str) -> str:
    cur.execute(f'SELECT value FROM {SCHEMA_META_TABLE} WHERE key = ? LIMIT 1', (key,))
    row = cur.fetchone()
    if not row:
        return ''
    return str(row['value'] if isinstance(row, sqlite3.Row) else row[0] or '').strip()


def _set_schema_meta_value(cur, key: str, value: str) -> None:
    cur.execute(
        f'''
        INSERT INTO {SCHEMA_META_TABLE} (key, value)
        VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        ''',
        (key, value),
    )


def _run_schema_migrations(cur) -> None:
    _migrate_text_values(cur, 'usuarios', 'Setor', ('QUALIDADE',), 'QUALIDADE QA')
    _migrate_text_values(cur, 'usuarios', 'Setor', ('FAI', 'PDI'), 'FAI/PDI')
    _migrate_text_values(cur, 'user_sessions', 'setor', ('QUALIDADE',), 'QUALIDADE QA')
    _migrate_text_values(cur, 'user_sessions', 'setor', ('FAI', 'PDI'), 'FAI/PDI')
    _migrate_scope_setores(cur, ('QUALIDADE',), 'QUALIDADE QA')
    _migrate_scope_setores(cur, ('FAI', 'PDI'), 'FAI/PDI')


def _record_access(cur, matricula: int, now_iso: str, *, login: bool = False) -> None:
    """Soma um acesso do dia (login ou sinal de presença) no histórico diário."""
    cur.execute(
        """
        INSERT INTO user_access_daily (matricula, dia, logins, hits, first_seen, last_seen)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(matricula, dia) DO UPDATE SET
            logins = user_access_daily.logins + excluded.logins,
            hits = user_access_daily.hits + excluded.hits,
            last_seen = excluded.last_seen
        """,
        (matricula, now_iso[:10], 1 if login else 0, 0 if login else 1, now_iso, now_iso),
    )

SQLITE_TIMEOUT_SECONDS = 30.0


def _get_conn(*, DB_PATH, SQLITE_BUSY_TIMEOUT_MS) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=SQLITE_TIMEOUT_SECONDS)
    conn.row_factory = sqlite3.Row
    conn.execute(f'PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}')
    return conn


def _parse_brasilia_db_timestamp(value: str | None) -> datetime | None:
    raw = str(value or '').strip()
    if not raw:
        return None

    candidate = raw[:-1] + '+00:00' if raw.endswith('Z') else raw
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        try:
            parsed = datetime.strptime(raw, '%Y-%m-%d %H:%M:%S')
        except ValueError:
            return None

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=BRASILIA_TZ)
    return parsed.astimezone(BRASILIA_TZ)


def ensure_admin_user(*, _get_conn, ensure_schema) -> None:
    """Garante o registro do Administrador (matrícula 0000000) na tabela usuarios.
    Não altera senha existente; utiliza o hash da conta core, quando existente.
    """
    ensure_schema()
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute("SELECT rowid FROM usuarios WHERE Matricula = ?", (0,))
    row = cur.fetchone()
    if row is None:
        from app.db_sqlite import get_user_by_username
        admin = get_user_by_username('0000000')
        if not admin:
            conn.close()
            return
        senha_val = admin['password_hash']
        cur.execute(
            """
            INSERT INTO usuarios (Nome, Matricula, Senha, Setor, Cargo, Estacao)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ('Administrador', 0, senha_val, 'QUALIDADE QA', 'GERENTE', _estacoes.ADMINISTRADOR)
        )
        conn.commit()
    conn.close()


def list_user_filters(*, _get_conn, ensure_schema) -> dict:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()

        def _distinct(column: str) -> list[str]:
            cur.execute(
                f"""
                SELECT DISTINCT TRIM(COALESCE({column}, '')) AS value
                  FROM usuarios
                 WHERE TRIM(COALESCE({column}, '')) <> ''
                 ORDER BY value
                """
            )
            return [str(row['value']) for row in cur.fetchall()]

        return {
            'setores': sorted({*_distinct('Setor'), *(v for v, _r in _catalogo.setores())}),
            'cargos': sorted({*_distinct('Cargo'), *(v for v, _r in _catalogo.cargos())}),
            'turnos': list(TURNO_OPTIONS),
            'estacoes': list(_estacoes.ESTACOES_DE_TRABALHO) + [_estacoes.ADMINISTRADOR],
            'estacoes_por_setor': {setor: list(lista) for setor, lista in _estacoes.ESTACOES_POR_SETOR.items()},
        }
    finally:
        conn.close()


def list_users_page(
    page: int = 1,
    per_page: int = 20,
    q: str = '',
    setor: str = '',
    cargo: str = '',
    turno: str = '',
    estacao: str = '', *, _get_conn, ensure_schema, list_user_filters) -> dict:
    ensure_schema()
    page = max(1, int(page or 1))
    per_page = min(100, max(5, int(per_page or 20)))
    offset = (page - 1) * per_page
    q = str(q or '').strip()
    setor = str(setor or '').strip()
    cargo = str(cargo or '').strip()
    turno = str(turno or '').strip()
    estacao = str(estacao or '').strip()

    conn = _get_conn()
    try:
        cur = conn.cursor()
        where_parts: list[str] = []
        params: list[object] = []

        if q:
            like = f"%{q}%"
            where_parts.append(
                "(" 
                "Nome LIKE ? OR "
                "Colaborador LIKE ? OR "
                "printf('%07d', Matricula) LIKE ? OR "
                "Cargo LIKE ? OR "
                "Setor LIKE ? OR "
                "Estacao LIKE ?"
                ")"
            )
            params.extend([like, like, like, like, like, like])
        if setor:
            where_parts.append("UPPER(TRIM(COALESCE(Setor,''))) = UPPER(TRIM(?))")
            params.append(setor)
        if cargo:
            where_parts.append("UPPER(TRIM(COALESCE(Cargo,''))) = UPPER(TRIM(?))")
            params.append(cargo)
        if turno == 'SEM':
            where_parts.append("TRIM(COALESCE(Turno,'')) = ''")
        elif turno:
            where_parts.append("TRIM(COALESCE(Turno,'')) = ?")
            params.append(turno)
        if estacao == 'SEM':
            where_parts.append("TRIM(COALESCE(Estacao,'')) = ''")
        elif estacao:
            where_parts.append("(',' || REPLACE(UPPER(COALESCE(Estacao,'')), ' ', '') || ',') LIKE ?")
            params.append(f"%,{estacao.upper().replace(' ', '')},%")

        where_clause = f"WHERE {' AND '.join(where_parts)}" if where_parts else ''

        cur.execute(f"SELECT COUNT(*) AS total FROM usuarios {where_clause}", params)
        total = int(cur.fetchone()['total'] or 0)

        cur.execute(
            f"""
            SELECT Nome, Matricula, Setor, Cargo, Colaborador, Turno, Estacao, Email
              FROM usuarios
              {where_clause}
             ORDER BY Matricula
             LIMIT ? OFFSET ?
            """,
            params + [per_page, offset],
        )
        items = [dict(r) for r in cur.fetchall()]

        cur.execute("SELECT COUNT(*) AS total_users FROM usuarios")
        total_users = int(cur.fetchone()['total_users'] or 0)

        filters = list_user_filters()
        setor_count = len(filters.get('setores') or [])
        cargo_count = len(filters.get('cargos') or [])
        return {
            'items': items,
            'total': total,
            'page': page,
            'per_page': per_page,
            'pages': max(1, (total + per_page - 1) // per_page) if total else 1,
            'summary': {
                'filtered': total,
                'total_users': total_users,
                'setor_count': setor_count,
                'cargo_count': cargo_count,
                'scope_count': setor_count * cargo_count,
                'page_count': len(items),
            },
            'filters': filters,
        }
    finally:
        conn.close()


def list_all_users(*, _get_conn, ensure_schema) -> list[dict]:
    """Retorna todos os usuários com campos básicos."""
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT Nome, Matricula, Setor, Cargo, Colaborador, Turno, Estacao, Email
            FROM usuarios
            ORDER BY Matricula
            """
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def get_global_access(*, _get_conn, ensure_schema) -> list[dict]:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT sistema, menu, pagina, visualizar, interagir
              FROM global_acessos
             ORDER BY sistema, menu, pagina
            """
        )
        return _canonical_access_items([
            {
                'sistema': row['sistema'],
                'menu': row['menu'],
                'pagina': row['pagina'],
                'visualizar': int(row['visualizar'] or 0),
                'interagir': int(row['interagir'] or 0),
            }
            for row in cur.fetchall()
        ])
    finally:
        conn.close()


def save_global_access(itens: list[dict], *, _get_conn, ensure_schema) -> None:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM global_acessos")
        if itens:
            cur.executemany(
                """
                INSERT INTO global_acessos
                    (sistema, menu, pagina, visualizar, interagir)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        item['sistema'],
                        item['menu'],
                        item['pagina'],
                        1 if item.get('visualizar') else 0,
                        1 if item.get('interagir') else 0,
                    )
                    for item in itens
                ],
            )
        conn.commit()
    finally:
        conn.close()


def get_scope_access(setor: str, cargo: str, *, _get_conn, ensure_schema) -> list[dict]:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT sistema, menu, pagina, visualizar, interagir
              FROM setor_cargo_acessos
             WHERE setor = ? AND cargo = ?
             ORDER BY sistema, menu, pagina
            """,
            (_normalize_setor(setor), _normalize_cargo(cargo)),
        )
        return _canonical_access_items([
            {
                'sistema': r['sistema'],
                'menu': r['menu'],
                'pagina': r['pagina'],
                'visualizar': int(r['visualizar'] or 0),
                'interagir': int(r['interagir'] or 0),
            }
            for r in cur.fetchall()
        ])
    finally:
        conn.close()


def save_scope_access(setor: str, cargo: str, itens: list[dict], *, _get_conn, ensure_schema) -> None:
    ensure_schema()
    setor_norm = _normalize_setor(setor)
    cargo_norm = _normalize_cargo(cargo)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM setor_cargo_acessos WHERE setor = ? AND cargo = ?",
            (setor_norm, cargo_norm),
        )
        if itens:
            cur.executemany(
                """
                INSERT INTO setor_cargo_acessos (setor, cargo, sistema, menu, pagina, visualizar, interagir)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        setor_norm,
                        cargo_norm,
                        i['sistema'],
                        i['menu'],
                        i['pagina'],
                        1 if i.get('visualizar') else 0,
                        1 if i.get('interagir') else 0,
                    )
                    for i in itens
                ]
            )
        conn.commit()
    finally:
        conn.close()


def get_user_by_matricula(matricula: int, *, _get_conn, ensure_schema) -> Optional[dict]:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT Nome, Matricula, Setor, Cargo, Colaborador, Turno, Estacao, Email
              FROM usuarios
             WHERE Matricula = ?
             LIMIT 1
            """,
            (matricula,)
        )
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_colaborador_labels(matriculas, *, _get_conn) -> dict[str, str]:
    """Matrícula (texto) -> rótulo 'Colaborador' em uma única consulta somente leitura."""
    numbers = sorted({int(str(value).strip()) for value in (matriculas or []) if str(value or '').strip().isdigit()})
    if not numbers:
        return {}
    conn = _get_conn()
    try:
        labels: dict[str, str] = {}
        for start in range(0, len(numbers), 500):
            chunk = numbers[start:start + 500]
            rows = conn.execute(
                f"SELECT Matricula, Colaborador FROM usuarios WHERE Matricula IN ({','.join('?' * len(chunk))})",
                chunk,
            ).fetchall()
            for row in rows:
                label = str(row['Colaborador'] or '').strip()
                if label:
                    labels[str(row['Matricula'])] = label
        return labels
    finally:
        conn.close()


def get_user_access(matricula: int, *, _get_conn, ensure_schema) -> list[dict]:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT sistema, menu, pagina, visualizar, interagir
              FROM usuario_acessos
             WHERE matricula = ?
             ORDER BY sistema, menu, pagina
            """,
            (matricula,)
        )
        return _canonical_access_items([
            {
                'sistema': r['sistema'],
                'menu': r['menu'],
                'pagina': r['pagina'],
                'visualizar': int(r['visualizar'] or 0),
                'interagir': int(r['interagir'] or 0),
            }
            for r in cur.fetchall()
        ])
    finally:
        conn.close()


def save_user_access(matricula: int, itens: list[dict], *, _get_conn, ensure_schema) -> None:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM usuario_acessos WHERE matricula = ?", (matricula,))
        if itens:
            cur.executemany(
                """
                INSERT INTO usuario_acessos (matricula, sistema, menu, pagina, visualizar, interagir)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        matricula,
                        i['sistema'],
                        i['menu'],
                        i['pagina'],
                        1 if i.get('visualizar') else 0,
                        1 if i.get('interagir') else 0,
                    )
                    for i in itens
                ]
            )
        conn.commit()
    finally:
        conn.close()


def get_estacao_access(estacao: str, *, _get_conn, ensure_schema) -> list[dict]:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT sistema, menu, pagina, visualizar, interagir
              FROM estacao_acessos
             WHERE estacao = ?
             ORDER BY sistema, menu, pagina
            """,
            (_normalize_estacao_unica(estacao),)
        )
        return _canonical_access_items([
            {
                'sistema': r['sistema'],
                'menu': r['menu'],
                'pagina': r['pagina'],
                'visualizar': int(r['visualizar'] or 0),
                'interagir': int(r['interagir'] or 0),
            }
            for r in cur.fetchall()
        ])
    finally:
        conn.close()


def save_estacao_access(estacao: str, itens: list[dict], *, _get_conn, ensure_schema) -> None:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        estacao = _normalize_estacao_unica(estacao)
        cur.execute("DELETE FROM estacao_acessos WHERE estacao = ?", (estacao,))
        if itens:
            cur.executemany(
                """
                INSERT INTO estacao_acessos (estacao, sistema, menu, pagina, visualizar, interagir)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        estacao,
                        i['sistema'],
                        i['menu'],
                        i['pagina'],
                        1 if i.get('visualizar') else 0,
                        1 if i.get('interagir') else 0,
                    )
                    for i in itens
                ]
            )
        conn.commit()
    finally:
        conn.close()


def touch_online_user(
    matricula: int,
    info: Dict[str, str],
    ip: str = '-',
    *,
    sistema: str = '',
    pagina: str = '',
    caminho: str = '', _get_conn, brasilia_timestamp, ensure_schema) -> None:
    """Cria/atualiza presença online para uma matrícula.

    Campos esperados em info: Nome, Setor, Cargo, Estacao.
    """
    ensure_schema()
    conn = _get_conn()
    try:
        now_iso = brasilia_timestamp()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO user_sessions (
                matricula, nome, setor, cargo, estacao, since, last_seen, ip,
                sistema, pagina, caminho
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(matricula) DO UPDATE SET
                nome=excluded.nome,
                setor=excluded.setor,
                cargo=excluded.cargo,
                estacao=excluded.estacao,
                last_seen=excluded.last_seen,
                ip=excluded.ip,
                sistema=CASE
                    WHEN TRIM(COALESCE(excluded.sistema, '')) <> '' THEN excluded.sistema
                    ELSE user_sessions.sistema
                END,
                pagina=CASE
                    WHEN TRIM(COALESCE(excluded.pagina, '')) <> '' THEN excluded.pagina
                    ELSE user_sessions.pagina
                END,
                caminho=CASE
                    WHEN TRIM(COALESCE(excluded.caminho, '')) <> '' THEN excluded.caminho
                    ELSE user_sessions.caminho
                END
            """,
            (
                matricula,
                info.get('Nome') or '',
                info.get('Setor') or '',
                info.get('Cargo') or '',
                info.get('Estacao') or '',
                now_iso,
                now_iso,
                ip or '-',
                str(sistema or '').strip()[:120],
                str(pagina or '').strip()[:180],
                str(caminho or '').strip()[:500],
            )
        )
        try:
            _record_access(cur, matricula, now_iso)
        except sqlite3.Error:
            pass  # o histórico de acessos nunca bloqueia a presença
        conn.commit()
    finally:
        conn.close()


def record_login(matricula: int, *, _get_conn, brasilia_timestamp, ensure_schema) -> None:
    """Conta um login no histórico diário. Nunca deve impedir o login: falhas são ignoradas."""
    try:
        ensure_schema()
        conn = _get_conn()
        try:
            _record_access(conn.cursor(), int(matricula), brasilia_timestamp(), login=True)
            conn.commit()
        finally:
            conn.close()
    except Exception:
        return
