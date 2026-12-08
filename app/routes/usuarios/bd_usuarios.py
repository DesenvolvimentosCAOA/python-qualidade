from __future__ import annotations

import os
import sqlite3
import threading
from typing import Optional, List, Dict
from datetime import datetime, timedelta
from app.timezone_utils import BRASILIA_TZ, brasilia_now, brasilia_timestamp
from app.schema import schema_usuarios as _schema_usuarios
from app.services.usuarios.bd_usuarios import (
    PAGE_RENAMES,
    TURNO_OPTIONS,
    _canonical_access_items,
    _ensure_schema_meta_table,
    _get_schema_meta_value,
    _normalize_estacoes,
    _normalize_setor,
    _normalize_turno,
    _presence_meta,
    _record_access,
    _run_schema_migrations,
    _set_schema_meta_value,
)
from app import paths
from app.services.usuarios import bd_usuarios as _servico
from app.services.usuarios import cargo_notificacoes as _cargo_servico
from app.services.usuarios.bd_usuarios import (
    SQLITE_TIMEOUT_SECONDS,
    _parse_brasilia_db_timestamp,
)


# Caminho do banco de dados de usuários (área core)
DB_PATH = paths.CORE_DB

ONLINE_WINDOW_MINUTES = 3

SQLITE_BUSY_TIMEOUT_MS = int(SQLITE_TIMEOUT_SECONDS * 1000)
SCHEMA_META_KEY = 'schema_version'
SCHEMA_META_VERSION = '1'

_SCHEMA_LOCK = threading.Lock()
_SCHEMA_READY = False


def _get_conn() -> sqlite3.Connection:
    return _servico._get_conn(DB_PATH=DB_PATH, SQLITE_BUSY_TIMEOUT_MS=SQLITE_BUSY_TIMEOUT_MS)


def ensure_schema() -> None:
    """Cria a tabela de usuários e triggers de manutenção do campo Colaborador.

    Campos:
      - Nome TEXT
      - Matricula INTEGER (única)
      - Senha TEXT
      - Setor TEXT
      - Cargo TEXT
      - Colaborador TEXT (ex.: "000123 - Marcos Costa")
      - Turno TEXT (1°, 2°, 3°, ADM ou 12*36; vazio quando não informado)
      - Estacao TEXT (estações separadas por vírgula; ADMINISTRADOR = acesso total, PENDENTE = aguardando aprovação)
      - Email TEXT (destino do link de recuperação de senha)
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

            _schema_usuarios.create_usuarios_tables(cur)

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
    'get_estacao_access',
    'save_estacao_access',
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
    return _servico.ensure_admin_user(_get_conn=_get_conn, ensure_schema=ensure_schema)


def list_user_filters() -> dict:
    return _servico.list_user_filters(_get_conn=_get_conn, ensure_schema=ensure_schema)


def list_users_page(
    page: int = 1,
    per_page: int = 20,
    q: str = '',
    setor: str = '',
    cargo: str = '',
    turno: str = '',
    estacao: str = '',
) -> dict:
    return _servico.list_users_page(
        page,
        per_page,
        q,
        setor,
        cargo,
        turno,
        estacao,
        _get_conn=_get_conn,
        ensure_schema=ensure_schema,
        list_user_filters=list_user_filters)


def list_all_users() -> list[dict]:
    return _servico.list_all_users(_get_conn=_get_conn, ensure_schema=ensure_schema)


def get_global_access() -> list[dict]:
    return _servico.get_global_access(_get_conn=_get_conn, ensure_schema=ensure_schema)


def save_global_access(itens: list[dict]) -> None:
    _servico.save_global_access(itens, _get_conn=_get_conn, ensure_schema=ensure_schema)


def get_scope_access(setor: str, cargo: str) -> list[dict]:
    return _servico.get_scope_access(setor, cargo, _get_conn=_get_conn, ensure_schema=ensure_schema)


def save_scope_access(setor: str, cargo: str, itens: list[dict]) -> None:
    _servico.save_scope_access(setor, cargo, itens, _get_conn=_get_conn, ensure_schema=ensure_schema)


def get_user_by_matricula(matricula: int) -> Optional[dict]:
    return _servico.get_user_by_matricula(matricula, _get_conn=_get_conn, ensure_schema=ensure_schema)


def get_colaborador_labels(matriculas) -> dict[str, str]:
    return _servico.get_colaborador_labels(matriculas, _get_conn=_get_conn)


def get_user_access(matricula: int) -> list[dict]:
    return _servico.get_user_access(matricula, _get_conn=_get_conn, ensure_schema=ensure_schema)


def save_user_access(matricula: int, itens: list[dict]) -> None:
    _servico.save_user_access(matricula, itens, _get_conn=_get_conn, ensure_schema=ensure_schema)


def get_estacao_access(estacao: str) -> list[dict]:
    return _servico.get_estacao_access(estacao, _get_conn=_get_conn, ensure_schema=ensure_schema)


def save_estacao_access(estacao: str, itens: list[dict]) -> None:
    _servico.save_estacao_access(estacao, itens, _get_conn=_get_conn, ensure_schema=ensure_schema)


def get_cargo_access(cargo: str) -> list[dict]:
    return _cargo_servico.get_cargo_access(cargo, _get_conn=_get_conn, ensure_schema=ensure_schema)


def save_cargo_access(cargo: str, itens: list[dict]) -> None:
    _cargo_servico.save_cargo_access(cargo, itens, _get_conn=_get_conn, ensure_schema=ensure_schema)


def get_disabled_notifications(matricula: int) -> set[str]:
    return _cargo_servico.get_disabled_notifications(matricula, _get_conn=_get_conn, ensure_schema=ensure_schema)


def set_notification_enabled(matricula: int, chave: str, ativa: bool) -> None:
    _cargo_servico.set_notification_enabled(matricula, chave, ativa, _get_conn=_get_conn, ensure_schema=ensure_schema)


def touch_online_user(
    matricula: int,
    info: Dict[str, str],
    ip: str = '-',
    *,
    sistema: str = '',
    pagina: str = '',
    caminho: str = '',
) -> None:
    _servico.touch_online_user(
        matricula,
        info,
        ip,
        sistema=sistema,
        pagina=pagina,
        caminho=caminho,
        _get_conn=_get_conn,
        brasilia_timestamp=brasilia_timestamp,
        ensure_schema=ensure_schema)


def record_login(matricula: int) -> None:
    return _servico.record_login(
        matricula,
        _get_conn=_get_conn,
        brasilia_timestamp=brasilia_timestamp,
        ensure_schema=ensure_schema)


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
                   estacao AS Estacao, since, last_seen, ip, sistema, pagina, caminho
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
                    'Estacao': r['Estacao'] or '',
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
