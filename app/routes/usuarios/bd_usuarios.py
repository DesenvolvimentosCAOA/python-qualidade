from __future__ import annotations

import os
import sqlite3
import threading
from typing import Optional, List, Dict
from datetime import datetime, timedelta
from app.timezone_utils import BRASILIA_TZ, brasilia_now, brasilia_timestamp


# Caminho do banco de dados de usuários (área core)
DB_PATH = os.path.join(
    os.path.dirname(__file__),
    '../../../dbfiles/core/app.db'
)

ONLINE_ACTIVE_WINDOW_SECONDS = 90
ONLINE_WINDOW_MINUTES = 3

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
ESTACAO_MAX_LENGTH = 60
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

SQLITE_TIMEOUT_SECONDS = 30.0
SQLITE_BUSY_TIMEOUT_MS = int(SQLITE_TIMEOUT_SECONDS * 1000)
SCHEMA_META_TABLE = '_usuarios_meta'
SCHEMA_META_KEY = 'schema_version'
SCHEMA_META_VERSION = '1'

_SCHEMA_LOCK = threading.Lock()
_SCHEMA_READY = False


def _get_conn() -> sqlite3.Connection:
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


def _normalize_nivel(value: str | None) -> str:
    return str(value or '').strip().lower()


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


def _normalize_estacao(value: str | None) -> str:
    """Texto livre (como nas demais telas de estação), sem espaços duplicados e em maiúsculas."""
    normalized = ' '.join(str(value or '').split()).upper()
    if len(normalized) > ESTACAO_MAX_LENGTH:
        raise ValueError(f'Estação deve ter no máximo {ESTACAO_MAX_LENGTH} caracteres.')
    return normalized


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
            INSERT INTO setor_nivel_acessos (setor, nivel, sistema, menu, pagina, visualizar, interagir)
            SELECT ?, nivel, sistema, menu, pagina, visualizar, interagir
              FROM setor_nivel_acessos
             WHERE UPPER(TRIM(COALESCE(setor, ''))) = ?
            ON CONFLICT(setor, nivel, sistema, menu, pagina) DO UPDATE SET
                visualizar = MAX(visualizar, excluded.visualizar),
                interagir = MAX(interagir, excluded.interagir)
            """,
            (target_value, source_value),
        )

    placeholders = ', '.join('?' for _ in source_values)
    cur.execute(
        f"DELETE FROM setor_nivel_acessos WHERE UPPER(TRIM(COALESCE(setor, ''))) IN ({placeholders})",
        source_values,
    )


def _ensure_schema_meta_table(cur) -> None:
    cur.execute(
        f'''
        CREATE TABLE IF NOT EXISTS {SCHEMA_META_TABLE} (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL DEFAULT ''
        )
        '''
    )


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


def ensure_schema() -> None:
    """Cria a tabela de usuários e triggers de manutenção do campo Colaborador.

    Campos:
      - Nome TEXT
      - Matricula INTEGER (única)
      - Senha TEXT
      - Setor TEXT
      - Cargo TEXT
      - Nivel_User TEXT
      - Colaborador TEXT (ex.: "000123 - Marcos Costa")
      - Turno TEXT (1°, 2°, 3°, ADM ou 12*36; vazio quando não informado)
      - Estacao TEXT
    """
    global _SCHEMA_READY

    if _SCHEMA_READY:
        return

    with _SCHEMA_LOCK:
        if _SCHEMA_READY:
            return

        conn = _get_conn()
        try:
            cur = conn.cursor()

            # Tabela principal de usuários
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS usuarios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    Nome TEXT,
                    Matricula INTEGER UNIQUE,
                    Senha TEXT,
                    Setor TEXT,
                    Cargo TEXT,
                    Nivel_User TEXT,
                    Colaborador TEXT
                )
                """
            )

            # Colunas adicionadas depois da criação da tabela (out/2026): incrementais, valores atuais ficam vazios.
            cur.execute("PRAGMA table_info(usuarios)")
            usuario_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
            for column in ('Turno', 'Estacao'):
                if column.lower() not in usuario_columns:
                    cur.execute(f'ALTER TABLE usuarios ADD COLUMN {column} TEXT')

            # Trigger: após INSERT, garantir Colaborador no formato 0000000 - Nome
            cur.execute(
                """
                CREATE TRIGGER IF NOT EXISTS trg_usuarios_set_colaborador_after_insert
                AFTER INSERT ON usuarios
                BEGIN
                    UPDATE usuarios
                       SET Colaborador = printf('%07d', NEW.Matricula) || ' - ' || COALESCE(NEW.Nome, '')
                     WHERE rowid = NEW.rowid;
                END;
                """
            )

            # Trigger: após UPDATE de Nome/Matricula, manter Colaborador sincronizado
            cur.execute(
                """
                CREATE TRIGGER IF NOT EXISTS trg_usuarios_set_colaborador_after_update
                AFTER UPDATE OF Nome, Matricula ON usuarios
                BEGIN
                    UPDATE usuarios
                       SET Colaborador = printf('%07d', NEW.Matricula) || ' - ' || COALESCE(NEW.Nome, '')
                     WHERE rowid = NEW.rowid;
                END;
                """
            )

            # Permissões por usuário
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS usuario_acessos (
                    matricula INTEGER NOT NULL,
                    sistema TEXT NOT NULL,
                    menu TEXT NOT NULL,
                    pagina TEXT NOT NULL,
                    visualizar INTEGER DEFAULT 0,
                    interagir INTEGER DEFAULT 0,
                    PRIMARY KEY (matricula, sistema, menu, pagina)
                )
                """
            )

            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_usuario_acessos_matricula
                    ON usuario_acessos(matricula)
                """
            )

            # Permissões por nível de usuário
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS nivel_acessos (
                    nivel TEXT NOT NULL,
                    sistema TEXT NOT NULL,
                    menu TEXT NOT NULL,
                    pagina TEXT NOT NULL,
                    visualizar INTEGER DEFAULT 0,
                    interagir INTEGER DEFAULT 0,
                    PRIMARY KEY (nivel, sistema, menu, pagina)
                )
                """
            )

            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_nivel_acessos_nivel
                    ON nivel_acessos(nivel)
                """
            )

            # Permissões por combinação Setor + Nível
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS setor_nivel_acessos (
                    setor TEXT NOT NULL,
                    nivel TEXT NOT NULL,
                    sistema TEXT NOT NULL,
                    menu TEXT NOT NULL,
                    pagina TEXT NOT NULL,
                    visualizar INTEGER DEFAULT 0,
                    interagir INTEGER DEFAULT 0,
                    PRIMARY KEY (setor, nivel, sistema, menu, pagina)
                )
                """
            )

            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_setor_nivel_acessos_scope
                    ON setor_nivel_acessos(setor, nivel)
                """
            )

            # Permissões mínimas para todos os usuários, independentemente do escopo.
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS global_acessos (
                    sistema TEXT NOT NULL,
                    menu TEXT NOT NULL,
                    pagina TEXT NOT NULL,
                    visualizar INTEGER DEFAULT 0,
                    interagir INTEGER DEFAULT 0,
                    PRIMARY KEY (sistema, menu, pagina)
                )
                """
            )

            # Sessões/atividade online
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS user_sessions (
                    matricula INTEGER PRIMARY KEY,
                    nome TEXT,
                    setor TEXT,
                    cargo TEXT,
                    nivel TEXT,
                    since TEXT,
                    last_seen TEXT,
                    ip TEXT,
                    sistema TEXT,
                    pagina TEXT,
                    caminho TEXT
                )
                """
            )

            cur.execute("PRAGMA table_info(user_sessions)")
            session_columns = {str(row[1] or '').strip().lower() for row in cur.fetchall()}
            for column in ('sistema', 'pagina', 'caminho'):
                if column not in session_columns:
                    cur.execute(f'ALTER TABLE user_sessions ADD COLUMN {column} TEXT')

            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_user_sessions_last_seen
                    ON user_sessions(last_seen)
                """
            )

            # Histórico diário de acessos (out/2026). user_sessions guarda só o último acesso.
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS user_access_daily (
                    matricula INTEGER NOT NULL,
                    dia TEXT NOT NULL,
                    logins INTEGER NOT NULL DEFAULT 0,
                    hits INTEGER NOT NULL DEFAULT 0,
                    first_seen TEXT,
                    last_seen TEXT,
                    PRIMARY KEY (matricula, dia)
                )
                """
            )
            cur.execute('CREATE INDEX IF NOT EXISTS idx_user_access_daily_dia ON user_access_daily(dia)')

            _ensure_schema_meta_table(cur)
            if _get_schema_meta_value(cur, SCHEMA_META_KEY) != SCHEMA_META_VERSION:
                _run_schema_migrations(cur)
                _set_schema_meta_value(cur, SCHEMA_META_KEY, SCHEMA_META_VERSION)

            conn.commit()
            _SCHEMA_READY = True
        finally:
            conn.close()


__all__ = [
    'DB_PATH',
    'ensure_schema',
    'list_all_users',
    'list_users_page',
    'list_user_filters',
    'ensure_admin_user',
    'get_user_access',
    'save_user_access',
    'get_level_access',
    'save_level_access',
    'get_global_access',
    'save_global_access',
    'get_scope_access',
    'save_scope_access',
    'get_user_by_matricula',
    'touch_online_user',
    'list_online_users',
]

if __name__ == '__main__':
    ensure_schema()
    print(f"Esquema de usuários garantido em: {DB_PATH}")

def ensure_admin_user() -> None:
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
            INSERT INTO usuarios (Nome, Matricula, Senha, Setor, Cargo, Nivel_User)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            ('Administrador', 0, senha_val, 'QUALIDADE QA', 'GERENTE', 'Administrador')
        )
        conn.commit()
    conn.close()


def list_user_filters() -> dict:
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
            'setores': _distinct('Setor'),
            'niveis': _distinct('Nivel_User'),
            'cargos': _distinct('Cargo'),
            'turnos': list(TURNO_OPTIONS),
            'estacoes': _distinct('Estacao'),
        }
    finally:
        conn.close()


def list_users_page(
    page: int = 1,
    per_page: int = 20,
    q: str = '',
    setor: str = '',
    nivel: str = '',
    cargo: str = '',
    turno: str = '',
    estacao: str = '',
) -> dict:
    ensure_schema()
    page = max(1, int(page or 1))
    per_page = min(100, max(5, int(per_page or 20)))
    offset = (page - 1) * per_page
    q = str(q or '').strip()
    setor = str(setor or '').strip()
    nivel = str(nivel or '').strip()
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
        if nivel:
            where_parts.append("LOWER(TRIM(COALESCE(Nivel_User,''))) = LOWER(TRIM(?))")
            params.append(nivel)
        if cargo:
            where_parts.append("UPPER(TRIM(COALESCE(Cargo,''))) = UPPER(TRIM(?))")
            params.append(cargo)
        if turno == 'SEM':
            where_parts.append("TRIM(COALESCE(Turno,'')) = ''")
        elif turno:
            where_parts.append("TRIM(COALESCE(Turno,'')) = ?")
            params.append(turno)
        if estacao:
            where_parts.append("UPPER(TRIM(COALESCE(Estacao,''))) = UPPER(TRIM(?))")
            params.append(estacao)

        where_clause = f"WHERE {' AND '.join(where_parts)}" if where_parts else ''

        cur.execute(f"SELECT COUNT(*) AS total FROM usuarios {where_clause}", params)
        total = int(cur.fetchone()['total'] or 0)

        cur.execute(
            f"""
            SELECT Nome, Matricula, Nivel_User, Setor, Cargo, Colaborador, Turno, Estacao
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
        nivel_count = len(filters.get('niveis') or [])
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
                'nivel_count': nivel_count,
                'scope_count': setor_count * nivel_count,
                'page_count': len(items),
            },
            'filters': filters,
        }
    finally:
        conn.close()


def list_all_users() -> list[dict]:
    """Retorna todos os usuários com campos básicos."""
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT Nome, Matricula, Nivel_User, Setor, Cargo, Colaborador, Turno, Estacao
            FROM usuarios
            ORDER BY Matricula
            """
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def get_global_access() -> list[dict]:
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


def save_global_access(itens: list[dict]) -> None:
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


def get_scope_access(setor: str, nivel: str) -> list[dict]:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT sistema, menu, pagina, visualizar, interagir
              FROM setor_nivel_acessos
             WHERE setor = ? AND nivel = ?
             ORDER BY sistema, menu, pagina
            """,
            (_normalize_setor(setor), _normalize_nivel(nivel)),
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


def save_scope_access(setor: str, nivel: str, itens: list[dict]) -> None:
    ensure_schema()
    setor_norm = _normalize_setor(setor)
    nivel_norm = _normalize_nivel(nivel)
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM setor_nivel_acessos WHERE setor = ? AND nivel = ?",
            (setor_norm, nivel_norm),
        )
        if itens:
            cur.executemany(
                """
                INSERT INTO setor_nivel_acessos (setor, nivel, sistema, menu, pagina, visualizar, interagir)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        setor_norm,
                        nivel_norm,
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


def get_user_by_matricula(matricula: int) -> Optional[dict]:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT Nome, Matricula, Nivel_User, Setor, Cargo, Colaborador, Turno, Estacao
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


def get_colaborador_labels(matriculas) -> dict[str, str]:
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


def get_user_access(matricula: int) -> list[dict]:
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


def save_user_access(matricula: int, itens: list[dict]) -> None:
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


def get_level_access(nivel: str) -> list[dict]:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT sistema, menu, pagina, visualizar, interagir
              FROM nivel_acessos
             WHERE nivel = ?
             ORDER BY sistema, menu, pagina
            """,
            (nivel,)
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


def save_level_access(nivel: str, itens: list[dict]) -> None:
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM nivel_acessos WHERE nivel = ?", (nivel,))
        if itens:
            cur.executemany(
                """
                INSERT INTO nivel_acessos (nivel, sistema, menu, pagina, visualizar, interagir)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        nivel,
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
    caminho: str = '',
) -> None:
    """Cria/atualiza presença online para uma matrícula.

    Campos esperados em info: Nome, Setor, Cargo, Nivel_User.
    """
    ensure_schema()
    conn = _get_conn()
    try:
        now_iso = brasilia_timestamp()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO user_sessions (
                matricula, nome, setor, cargo, nivel, since, last_seen, ip,
                sistema, pagina, caminho
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(matricula) DO UPDATE SET
                nome=excluded.nome,
                setor=excluded.setor,
                cargo=excluded.cargo,
                nivel=excluded.nivel,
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
                info.get('Nivel_User') or '',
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


def record_login(matricula: int) -> None:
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


def list_online_users(window_minutes: int = ONLINE_WINDOW_MINUTES) -> List[dict]:
    """Retorna usuários com last_seen dentro da janela de minutos."""
    ensure_schema()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        now = brasilia_now()
        cutoff = now - timedelta(minutes=max(window_minutes, 1))
        cur.execute(
            """
            SELECT nome AS Nome, matricula AS Matricula, setor AS Setor, cargo AS Cargo,
                   nivel AS Nivel_User, since, last_seen, ip, sistema, pagina, caminho
              FROM user_sessions
             WHERE last_seen >= ?
             ORDER BY last_seen DESC
            """,
            (cutoff.strftime('%Y-%m-%d %H:%M:%S'),)
        )
        rows = cur.fetchall() or []
        items: List[dict] = []
        for r in rows:
            since_at = _parse_brasilia_db_timestamp(r['since'])
            last_seen_at = _parse_brasilia_db_timestamp(r['last_seen'])
            last_seen_age_seconds, presence_state, presence_label = _presence_meta(last_seen_at, now)
            items.append(
                {
                    'Nome': r['Nome'],
                    'Matricula': r['Matricula'],
                    'Setor': r['Setor'],
                    'Cargo': r['Cargo'],
                    'Nivel_User': r['Nivel_User'],
                    'since': r['since'],
                    'since_iso': since_at.isoformat() if since_at else '',
                    'since_display': since_at.strftime('%d/%m/%Y %H:%M:%S') if since_at else (r['since'] or ''),
                    'last_seen': r['last_seen'],
                    'last_seen_iso': last_seen_at.isoformat() if last_seen_at else '',
                    'last_seen_display': last_seen_at.strftime('%d/%m/%Y %H:%M:%S') if last_seen_at else (r['last_seen'] or ''),
                    'last_seen_age_seconds': last_seen_age_seconds,
                    'presence_state': presence_state,
                    'presence_label': presence_label,
                    'ip': r['ip'],
                    'sistema': r['sistema'] or '',
                    'pagina': r['pagina'] or '',
                    'caminho': r['caminho'] or '',
                }
            )
        return items
    finally:
        conn.close()
