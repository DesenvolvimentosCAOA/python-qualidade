"""Regras de negocio de usuarios > chamados (sem HTTP).

Usado pelas rotas em app/routes/usuarios/chamados.py; pode ser testado sem Flask."""
from __future__ import annotations

import os
import re
import sqlite3
from datetime import date

from app.db_sqlite import get_conn
from app.timezone_utils import brasilia_isoformat
from app.schema.schema_chamados import BIND, HISTORY_TABLE, READ_TABLE, TABLE, ensure_chamados
from app.timezone_utils import brasilia_date


_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


# --------------------------------------------------------------------------- schema
def ensure_schema() -> None:
    ensure_chamados(get_conn)


# --------------------------------------------------------------------------- helpers
def _clean(value: object) -> str:
    return re.sub(r'[ \t]+', ' ', str(value or '').replace('\r', '')).strip()


def _is_valid_date(text: str) -> bool:
    if not _DATE_RE.match(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _log(conn: sqlite3.Connection, chamado_id: int, evento: str, detalhe: str, por: str) -> int:
    cur = conn.execute(
        f'INSERT INTO {HISTORY_TABLE} (chamado_id, evento, detalhe, por, em) VALUES (?, ?, ?, ?, ?)',
        (chamado_id, evento, detalhe, por, brasilia_isoformat()),
    )
    return int(cur.lastrowid)


def _is_participant(row, user_id: str) -> bool:
    """Solicitante (quem recebe o atendimento) ou quem abriu o chamado em nome dele."""
    return bool(user_id) and user_id in (row['solicitante'], row['aberto_por'] or row['solicitante'])


def _unread_ids(conn: sqlite3.Connection, user_id: str, admin: bool) -> set[int]:
    """Chamados com evento de OUTRA pessoa que este usuário ainda não viu (base das notificações)."""
    if not user_id:
        return set()
    scope = "c.status <> 'FINALIZADO'" if admin else "(c.solicitante = ? OR c.aberto_por = ?)"
    params: list = ([] if admin else [user_id, user_id]) + [user_id, user_id]   # escopo, autor diferente, leitura
    rows = conn.execute(
        f'''
        SELECT c.id FROM {TABLE} c
         WHERE {scope}
           AND EXISTS (
                SELECT 1 FROM {HISTORY_TABLE} h
                 WHERE h.chamado_id = c.id AND h.por <> ?
                   AND h.id > COALESCE((SELECT MAX(l.visto_ate) FROM {READ_TABLE} l
                                         WHERE l.chamado_id = c.id AND l.usuario IN (?, '*')), 0))
        ''',
        params,
    ).fetchall()
    return {int(r['id']) for r in rows}


def _mark_seen(conn: sqlite3.Connection, chamado_id: int, user_id: str) -> None:
    conn.execute(
        f'''
        INSERT INTO {READ_TABLE} (chamado_id, usuario, visto_ate)
        VALUES (?, ?, COALESCE((SELECT MAX(id) FROM {HISTORY_TABLE} WHERE chamado_id = ?), 0))
        ON CONFLICT(chamado_id, usuario) DO UPDATE SET visto_ate = excluded.visto_ate
        ''',
        (chamado_id, user_id, chamado_id),
    )


def count_unread(user_id: str, admin: bool) -> int:
    """Quantidade de chamados com novidade para o usuário (usada no sino de notificações)."""
    ensure_schema()
    conn = get_conn(BIND)
    try:
        return len(_unread_ids(conn, user_id, admin))
    finally:
        conn.close()


def _safe_display_name(name: str) -> str:
    base = os.path.basename(str(name or '').replace('\\', '/'))
    base = re.sub(r'[\x00-\x1f]', '', base).strip()
    return base[:120] or 'arquivo'

TIPOS = {'MELHORIA_APP': 'Melhoria App','MELHORIA_IND': 'Melhoria Indicador', 'BUG': 'Correção de falhas', 'DESENVOLVIMENTO_APP': 'Desenvolvimento App', 'DESENVOLVIMENTO_IND': 'Desenvolvimento Indicador', 'OUTRO': 'Outro'}

PRIORIDADES = {'BAIXA': 'Baixa', 'MEDIA': 'Média', 'ALTA': 'Alta', 'URGENTE': 'Urgente', 'GESTAO': 'Solicitação da Gestão'}

WAITING = 'AGUARDANDO_INFO'

MAX_ANEXOS = 5

ANEXO_TIPOS = {
    '.jpg': (b'\xff\xd8\xff',),
    '.jpeg': (b'\xff\xd8\xff',),
    '.png': (b'\x89PNG\r\n\x1a\n',),
    '.gif': (b'GIF87a', b'GIF89a'),
    '.webp': (b'RIFF',),
    '.pdf': (b'%PDF',),
}


def _serialize(row: sqlite3.Row, history: list[dict] | None = None, unread: set[int] | None = None, *, STATUS) -> dict:
    item = dict(row)
    today = brasilia_date()
    previsao = item.get('previsao_fim') or ''
    item['tipo_label'] = TIPOS.get(item['tipo'], item['tipo'])
    item['prioridade_label'] = PRIORIDADES.get(item['prioridade'], item['prioridade'])
    item['status_label'] = STATUS.get(item['status'], item['status'])
    item['atrasado'] = bool(previsao and item['status'] != 'FINALIZADO' and previsao < today)
    item['aguardando_usuario'] = item['status'] == WAITING
    item['respondido'] = bool(item.get('respondido_em')) and item['status'] != 'FINALIZADO'
    item['aberto_por'] = item.get('aberto_por') or item['solicitante']
    item['aberto_por_nome'] = item.get('aberto_por_nome') or item['solicitante_nome']
    item['para_terceiro'] = item['aberto_por'] != item['solicitante']
    item['nao_lido'] = bool(unread and int(item['id']) in unread)
    if history is not None:
        item['historico'] = history
    return item


def _options(*, STATUS) -> dict:
    return {
        'tipos': [{'value': k, 'label': v} for k, v in TIPOS.items()],
        'prioridades': [{'value': k, 'label': v} for k, v in PRIORIDADES.items()],
        'status': [{'value': k, 'label': v} for k, v in STATUS.items()],
    }


def _read_valid_attachments(files, *, MAX_ANEXO_BYTES) -> tuple[list[dict], str]:
    """Valida TODOS os arquivos antes de gravar qualquer um. Retorna (lista, erro)."""
    chosen = [f for f in files if f and (f.filename or '').strip()]
    if len(chosen) > MAX_ANEXOS:
        return [], f'Envie no máximo {MAX_ANEXOS} arquivos por resposta.'
    valid: list[dict] = []
    for storage in chosen:
        display = _safe_display_name(storage.filename)
        ext = os.path.splitext(display)[1].lower()
        if ext not in ANEXO_TIPOS:
            return [], f'Arquivo "{display}" não permitido. Use imagem (JPG, PNG, GIF, WEBP) ou PDF.'
        data = storage.read(MAX_ANEXO_BYTES + 1)
        if not data:
            return [], f'Arquivo "{display}" está vazio.'
        if len(data) > MAX_ANEXO_BYTES:
            return [], f'Arquivo "{display}" passa de {MAX_ANEXO_BYTES // (1024 * 1024)} MB.'
        if not any(data.startswith(sig) for sig in ANEXO_TIPOS[ext]) or (ext == '.webp' and data[8:12] != b'WEBP'):
            return [], f'Arquivo "{display}" não parece ser um {ext[1:].upper()} válido.'
        valid.append({'nome': display, 'ext': ext, 'data': data})
    return valid, ''
