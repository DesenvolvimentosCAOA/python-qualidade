from __future__ import annotations

import mimetypes
import os
import re
import unicodedata
import uuid
from typing import Iterable

from app.db_sqlite import get_conn, init_sqe
from app.timezone_utils import brasilia_isoformat


ASSET_TABLE = 'sqe_operational_assets'
DEFAULT_ASSET_STORAGE_ROOT = r'D:\Arquivo\Registro de Atividades'
LEGACY_ASSET_STORAGE_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..', 'instance', 'sqe', 'atividades_operacionais')
)
ASSET_STORAGE_ROOT = os.path.abspath(os.getenv('SQE_OPERATIONAL_ASSET_ROOT') or DEFAULT_ASSET_STORAGE_ROOT)
ASSET_KIND_CONFIG = {
    'it': {
        'label': 'IT',
        'subdir': 'IT',
        'extensions': {'.xlsx', '.xls', '.xlsm', '.pptx', '.ppt'},
    },
    'video_rep': {
        'label': 'Video Rep.',
        'subdir': 'VIDEO',
        'extensions': {'.mp4', '.mov', '.webm', '.avi', '.mkv', '.m4v', '.3gp'},
    },
}


def normalize_operational_asset_kind(kind: object) -> str:
    normalized = str(kind or '').strip().lower()
    return normalized if normalized in ASSET_KIND_CONFIG else ''


def ensure_operational_asset_schema() -> None:
    init_sqe()
    try:
        os.makedirs(ASSET_STORAGE_ROOT, exist_ok=True)
    except OSError:
        pass
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            CREATE TABLE IF NOT EXISTS {ASSET_TABLE} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                original_name TEXT NOT NULL DEFAULT '',
                stored_name TEXT NOT NULL DEFAULT '',
                relative_path TEXT NOT NULL DEFAULT '',
                mime_type TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT '',
                created_by TEXT NOT NULL DEFAULT ''
            )
            '''
        )
        cur.execute(f'CREATE INDEX IF NOT EXISTS idx_{ASSET_TABLE}_kind ON {ASSET_TABLE}(kind)')
        cur.execute(f'CREATE INDEX IF NOT EXISTS idx_{ASSET_TABLE}_title ON {ASSET_TABLE}(title)')
        conn.commit()
    finally:
        conn.close()


def _row_to_asset(row) -> dict:
    kind = str(row['kind'] or '').strip().lower()
    return {
        'id': int(row['id']),
        'kind': kind,
        'kind_label': ASSET_KIND_CONFIG.get(kind, {}).get('label', kind.upper()),
        'title': str(row['title'] or '').strip(),
        'original_name': str(row['original_name'] or '').strip(),
        'stored_name': str(row['stored_name'] or '').strip(),
        'relative_path': str(row['relative_path'] or '').replace('\\', '/').strip('/'),
        'mime_type': str(row['mime_type'] or '').strip(),
        'created_at': str(row['created_at'] or '').strip(),
        'created_by': str(row['created_by'] or '').strip(),
    }


def _normalize_asset_title(value: object) -> str:
    text = unicodedata.normalize('NFD', str(value or '').strip())
    text = text.encode('ascii', 'ignore').decode('ascii')
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def _asset_storage_dir(kind: str) -> str:
    config = ASSET_KIND_CONFIG[kind]
    path = os.path.join(ASSET_STORAGE_ROOT, config['subdir'])
    os.makedirs(path, exist_ok=True)
    return path


def _safe_asset_slug(value: object) -> str:
    text = _normalize_asset_title(value).lower()
    text = re.sub(r'[^a-z0-9]+', '-', text)
    return re.sub(r'-{2,}', '-', text).strip('-')


def _normalize_relative_path(path: object) -> str:
    return str(path or '').replace('\\', '/').strip('/').strip()


def _asset_abs_path(relative_path: object) -> str:
    normalized = _normalize_relative_path(relative_path)
    primary_path = os.path.abspath(os.path.join(ASSET_STORAGE_ROOT, normalized))
    if os.path.isfile(primary_path):
        return primary_path
    legacy_path = os.path.abspath(os.path.join(LEGACY_ASSET_STORAGE_ROOT, normalized))
    if os.path.isfile(legacy_path):
        return legacy_path
    return primary_path


def list_operational_assets(kind: object = '', query: object = '') -> list[dict]:
    ensure_operational_asset_schema()
    kind_norm = normalize_operational_asset_kind(kind)
    text_query = str(query or '').strip()
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        where_parts: list[str] = []
        params: list[object] = []
        if kind_norm:
            where_parts.append('kind = ?')
            params.append(kind_norm)
        if text_query:
            like = f'%{text_query}%'
            where_parts.append('(' + ' OR '.join([
                'UPPER(COALESCE(title, "")) LIKE UPPER(?)',
                'UPPER(COALESCE(original_name, "")) LIKE UPPER(?)',
                'UPPER(COALESCE(created_by, "")) LIKE UPPER(?)',
            ]) + ')')
            params.extend([like, like, like])
        where_clause = f"WHERE {' AND '.join(where_parts)}" if where_parts else ''
        cur.execute(
            f'''
            SELECT id, kind, title, original_name, stored_name, relative_path, mime_type, created_at, created_by
            FROM {ASSET_TABLE}
            {where_clause}
            ORDER BY id DESC
            ''',
            params,
        )
        return [_row_to_asset(row) for row in cur.fetchall() or []]
    finally:
        conn.close()


def get_operational_asset(asset_id: object) -> dict | None:
    ensure_operational_asset_schema()
    try:
        target_id = int(asset_id)
    except Exception:
        return None
    if target_id <= 0:
        return None
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT id, kind, title, original_name, stored_name, relative_path, mime_type, created_at, created_by
            FROM {ASSET_TABLE}
            WHERE id = ?
            LIMIT 1
            ''',
            (target_id,),
        )
        row = cur.fetchone()
        return _row_to_asset(row) if row else None
    finally:
        conn.close()


def get_operational_asset_map(asset_ids: Iterable[object]) -> dict[int, dict]:
    ensure_operational_asset_schema()
    normalized_ids = sorted({int(value) for value in (asset_ids or []) if str(value or '').strip().isdigit() and int(value) > 0})
    if not normalized_ids:
        return {}
    placeholders = ','.join('?' for _ in normalized_ids)
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT id, kind, title, original_name, stored_name, relative_path, mime_type, created_at, created_by
            FROM {ASSET_TABLE}
            WHERE id IN ({placeholders})
            ''',
            normalized_ids,
        )
        return {int(row['id']): _row_to_asset(row) for row in cur.fetchall() or []}
    finally:
        conn.close()


def update_operational_asset_title(asset_id: object, title: object) -> dict:
    ensure_operational_asset_schema()
    try:
        target_id = int(asset_id)
    except Exception as exc:
        raise ValueError('Arquivo inválido.') from exc
    if target_id <= 0:
        raise ValueError('Arquivo inválido.')

    safe_title = _normalize_asset_title(title)
    if not safe_title:
        raise ValueError('Informe um título válido.')

    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(f'UPDATE {ASSET_TABLE} SET title = ? WHERE id = ?', (safe_title, target_id))
        if cur.rowcount <= 0:
            raise ValueError('Arquivo não encontrado.')
        conn.commit()
    finally:
        conn.close()

    return get_operational_asset(target_id) or {}


def save_operational_asset_upload(kind: object, file_storage, created_by: object = '', title: object = '') -> dict:
    ensure_operational_asset_schema()
    kind_norm = normalize_operational_asset_kind(kind)
    if not kind_norm:
        raise ValueError('Tipo de arquivo operacional inválido.')
    original_name = os.path.basename(str(getattr(file_storage, 'filename', '') or '').strip())
    if not original_name:
        raise ValueError('Selecione um arquivo para upload.')

    ext = os.path.splitext(original_name)[1].lower()
    allowed = ASSET_KIND_CONFIG[kind_norm]['extensions']
    if ext not in allowed:
        raise ValueError(f'Extensão inválida para {ASSET_KIND_CONFIG[kind_norm]["label"]}.')

    base_name = os.path.splitext(original_name)[0]
    safe_title = _normalize_asset_title(title) or _normalize_asset_title(base_name) or original_name
    safe_slug = _safe_asset_slug(base_name) or kind_norm
    stored_name = f'{kind_norm}_{uuid.uuid4().hex[:12]}_{safe_slug}{ext}'
    storage_dir = _asset_storage_dir(kind_norm)
    abs_path = os.path.join(storage_dir, stored_name)
    file_storage.save(abs_path)

    relative_path = os.path.relpath(abs_path, ASSET_STORAGE_ROOT).replace('\\', '/')
    mime_type = mimetypes.guess_type(original_name)[0] or ''
    created_at = brasilia_isoformat()
    created_by_text = str(created_by or '').strip()

    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            INSERT INTO {ASSET_TABLE} (kind, title, original_name, stored_name, relative_path, mime_type, created_at, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (kind_norm, safe_title, original_name, stored_name, relative_path, mime_type, created_at, created_by_text),
        )
        asset_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()

    return get_operational_asset(asset_id) or {}


def delete_operational_asset(asset_id: object) -> bool:
    ensure_operational_asset_schema()
    asset = get_operational_asset(asset_id)
    if not asset:
        return False
    abs_path = _asset_abs_path(asset.get('relative_path'))
    conn = get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute(f'DELETE FROM {ASSET_TABLE} WHERE id = ?', (int(asset['id']),))
        conn.commit()
    finally:
        conn.close()
    if os.path.isfile(abs_path):
        try:
            os.remove(abs_path)
        except OSError:
            pass
    return True


def resolve_operational_asset_path(asset: dict | None) -> str:
    if not asset:
        return ''
    return _asset_abs_path(asset.get('relative_path'))
