"""Regras de negocio de sqe > reclamacoes > enviadas (sem HTTP).

Usado pelas rotas em app/routes/sqe/reclamacoes/enviadas.py; pode ser testado sem Flask."""
from __future__ import annotations

import os
import sqlite3

from app.common.capacidades import RECLAMACOES_VER_BASICOS, RECLAMACOES_VER_TODAS, pode
from app.common.dates import extract_iso_date as _extract_iso_date
from app.common.text import normalize_token as _normalize_token
from app.common.reclamacoes import PENDENCIA_TYPE_EVIDENCIA
from app.common.reclamacoes import PENDENCIA_TYPE_INFO
from app.common.reclamacoes import normalize_pendencia_type as _normalize_pendencia_type
from app.common.sql import record_belongs_to_user as _record_belongs_to_user
import unicodedata


EVIDENCE_PREFIX_TO_GROUP = {
    'lote': 'lote',
    'lt': 'lote',
    'label': 'etiquetas',
    'lbl': 'etiquetas',
    'pecaok': 'pecaok',
    'pcok': 'pecaok',
    'pecang': 'pecang',
    'pcng': 'pecang',
    'evidence': 'evidencias',
    'evd': 'evidencias',
    'sp': 'evidencias',
}


def _is_subparte_tipo(tipo_id: object) -> bool:
    return 'SUB' in str(tipo_id or '').strip().upper()


def _normalize_filter_date(value: object) -> str:
    return _extract_iso_date(value)


def _apply_reclamacao_filters(items: list[dict], tipo_filter: str = '', marca_filter: str = '', date_filter: str = '',
                              pendencia_filter: str = '') -> tuple[list[dict], dict]:
    tipo_query = str(tipo_filter or '').strip().casefold()
    marca_query = str(marca_filter or '').strip().casefold()
    date_query = _normalize_filter_date(date_filter)
    pendencia_query = str(pendencia_filter or '').strip().upper()

    tipo_options: set[str] = set()
    marca_options: set[str] = set()
    # Contagem por situação da pendência com os demais filtros aplicados (barra de status da tela).
    pendencia_counts = {'ABERTA': 0, 'FECHADA': 0, 'SEM': 0}
    filtered: list[dict] = []

    for item in items:
        tipo_value = str(item.get('tipo_id') or '').strip()
        marca_value = str(item.get('marca') or '').strip()
        if tipo_value:
            tipo_options.add(tipo_value)
        if marca_value:
            marca_options.add(marca_value)

        if tipo_query and tipo_query not in tipo_value.casefold():
            continue
        if marca_query and marca_query not in marca_value.casefold():
            continue
        if date_query:
            item_date = _extract_iso_date(item.get('data'))
            if item_date != date_query:
                continue
        pendencia_value = str(item.get('pendencia_status') or '').strip().upper()
        pendencia_key = pendencia_value if pendencia_value in {'ABERTA', 'FECHADA'} else 'SEM'
        pendencia_counts[pendencia_key] += 1
        if pendencia_query in pendencia_counts and pendencia_key != pendencia_query:
            continue

        filtered.append(item)

    return filtered, {
        'tipos': sorted(tipo_options, key=str.casefold),
        'marcas': sorted(marca_options, key=str.casefold),
        'pendencia_counts': {**pendencia_counts, 'TODOS': sum(pendencia_counts.values())},
    }


def _can_view_all_records(profile: dict) -> bool:
    return pode(profile, RECLAMACOES_VER_TODAS)


def _can_view_basic_user_records(profile: dict) -> bool:
    if _can_view_all_records(profile):
        return False
    return pode(profile, RECLAMACOES_VER_BASICOS)


def _normalize_matricula_token(value: object) -> str:
    raw = str(value or '').strip()
    if not raw:
        return ''
    digits = ''.join(ch for ch in raw if ch.isdigit())
    if not digits:
        return ''
    try:
        return f'{int(digits):07d}'
    except Exception:
        return digits.zfill(7)


def _normalize_identity_token(value: object) -> str:
    return ' '.join(str(value or '').strip().casefold().split())


def _record_belongs_to_basic_user(row: sqlite3.Row, basic_identities: dict[str, set[str]]) -> bool:
    created_by = _normalize_matricula_token(row['created_by'] if 'created_by' in row.keys() else '')
    if created_by and created_by in basic_identities.get('matriculas', set()):
        return True

    owner_name = _normalize_identity_token(row['colaborador'] if 'colaborador' in row.keys() else '')
    if owner_name and owner_name in basic_identities.get('colaboradores', set()):
        return True
    if owner_name and owner_name in basic_identities.get('nomes', set()):
        return True
    return False


def _detect_evidence_group(file_name: str) -> str:
    stem = os.path.splitext(file_name or '')[0]
    prefix = stem.split('-', 1)[0].strip().lower()
    return EVIDENCE_PREFIX_TO_GROUP.get(prefix, 'evidencias')


def _serialize_record(row: sqlite3.Row) -> dict:
    fields = [
        'id', 'bqr', 'tipo_id', 'id_ano', 'ano', 'data', 'colaborador', 'created_by',
        'marca', 'modelo', 'part_number', 'part_name', 'qtde', 'lote', 'lote_case',
        'origem', 'grupo_falha', 'modo_falha', 'local_problema', 'predio',
        'descricao_problema', 'diferenca_okng', 'impacto', 'teste_aba', 'resultado_aba',
        'contencao', 'reparo', 'titulo_concatenado',
    ]
    return {field: row[field] if field in row.keys() else '' for field in fields}

SOURCE_TABLES = {
    'atual': 'id_ckd',
    'subparte': 'id_subpartes',
}


def _download_filename_token(value: object, *, _sanitize_windows_folder_name) -> str:
    normalized = unicodedata.normalize('NFD', str(value or '').strip())
    normalized = normalized.encode('ascii', 'ignore').decode('ascii')
    safe = _sanitize_windows_folder_name(normalized)
    safe = '_'.join(part for part in safe.split())
    return safe.strip('._- ')


def _normalize_pendencia_item(value: str, expected_type: str, *, PENDENCIA_EVIDENCE_TOKEN_MAP, PENDENCIA_FIELD_TOKEN_MAP) -> str:
    token = _normalize_token(value)
    if expected_type == PENDENCIA_TYPE_EVIDENCIA:
        return PENDENCIA_EVIDENCE_TOKEN_MAP.get(token, '')
    if expected_type == PENDENCIA_TYPE_INFO:
        return PENDENCIA_FIELD_TOKEN_MAP.get(token, '')
    return ''


def _can_edit_corrections_for_row(row: sqlite3.Row, *, _can_manage_all_current_ids, _get_logged_user_colaborador, _get_logged_username) -> bool:
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    if _record_belongs_to_user(row, username, colaborador):
        return True
    return _can_manage_all_current_ids()


def _can_edit_info_fields_for_row(row: sqlite3.Row, source: str, *, _get_logged_user_colaborador, _get_logged_username) -> bool:
    source_key = (source or '').strip().lower()
    if source_key != 'atual':
        return False
    username = _get_logged_username()
    colaborador = _get_logged_user_colaborador(username)
    return _record_belongs_to_user(row, username, colaborador)


def _get_pending_items_for_type(pendencia: dict | None, target_type: str, *, _normalize_pendencia_item_for_type) -> list[str]:
    items: list[str] = []
    if not pendencia:
        return items
    for entry in pendencia.get('pendencias') or []:
        if _normalize_pendencia_type(entry.get('tipo_pendencia') or '') != target_type:
            continue
        for item in entry.get('itens_pendencia') or []:
            normalized = _normalize_pendencia_item_for_type(item, target_type)
            if normalized and normalized not in items:
                items.append(normalized)
    return items


def _record_visible_for_profile(
    row: sqlite3.Row,
    profile: dict,
    username: str,
    colaborador: str,
    can_view_all: bool | None = None,
    basic_identities: dict[str, set[str]] | None = None, *, _load_basic_user_identity_sets) -> bool:
    resolved_can_view_all = _can_view_all_records(profile) if can_view_all is None else can_view_all
    if resolved_can_view_all:
        return True
    if _record_belongs_to_user(row, username, colaborador):
        return True
    if _can_view_basic_user_records(profile):
        identities = basic_identities if basic_identities is not None else _load_basic_user_identity_sets()
        return _record_belongs_to_basic_user(row, identities)
    return False


def _table_exists_for_read(table_name: str, *, _get_conn) -> bool:
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1", (table_name,))
        return cur.fetchone() is not None
    finally:
        conn.close()


def _ensure_record_tables_for_read(source_key: str = '', *, _is_readonly_db_error, _table_exists_for_read, ensure_id_ckd_tables, ensure_id_subpartes_tables) -> None:
    try:
        ensure_id_ckd_tables()
        ensure_id_subpartes_tables()
    except sqlite3.OperationalError as exc:
        if not _is_readonly_db_error(exc):
            raise
        source_table = SOURCE_TABLES.get((source_key or '').strip().lower())
        required_tables = [source_table] if source_table else ['id_ckd', 'id_subpartes']
        if not all(_table_exists_for_read(table_name) for table_name in required_tables if table_name):
            raise
