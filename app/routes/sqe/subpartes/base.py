"""SQE > Sub-Partes: base.

Parte do pacote app.routes.sqe.subpartes (dividido do antigo subpartes.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
import os
from app import paths
from app.access_control import user_can_access
from app.common.bancos import uma_vez_por_banco
from app.db_sqlite import get_conn
from flask import jsonify, request, session, url_for
from pathlib import Path
from app.schema.schema_sqe_galpao import TABELA_SUBPARTES, TABELA_SUBPARTES_ESTOQUE, TABELA_SUBPARTES_MOVIMENTACAO, TABELA_SUBPARTES_PEDIDOS, TABELA_SUBPARTES_EXCLUSOES, LEGACY_COMPONENT_TABLES, MOVIMENTACAO_COLUMNS
from app.schema import schema_sqe_galpao as _schema_sqe_galpao
from app.services.sqe.subpartes.base import (
    BRAND_BY_LABEL,
    BRAND_LABELS,
    PEDIDO_STATUS_RESERVA,
    _brand_key_from_any,
    _brand_label,
    _build_table_name,
    _can_manage_pedidos,
    _can_view_all_pedidos,
    _ensure_table,
    _friendly_model,
    _friendly_version,
    _insert_movimentacao,
    _key_sql,
    _next_sequential_sub_number,
    _normalize_brand_key,
    _normalize_level_token,
    _normalize_text,
    _parse_version_table,
    _pedido_history_append,
    _pedido_status_sql,
    _quote_identifier,
    _reserva_join,
    _reserved_qty,
    _safe_file_stem,
    _safe_int,
    _safe_token,
    _status_list_sql,
    _stock_qty,
    _subpartes_bqr_date_expr,
    _subpartes_bqr_filters,
    _subpartes_bqr_query_parts,
)

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


PHOTO_BASE_DIR = Path(os.environ.get('QAPP_SUBPART_PHOTO_DIR') or paths.SUBPART_PHOTO_DIR)


# Decisão ainda possível pelo gestor (aprovar, aguardar, negar).
PEDIDO_STATUS_OPEN = {
    'PENDENTE',
    'AGUARDANDO_ESTOQUE',
}


# Status aceitos em filtros; ENTREGUE só é atribuído pela saída vinculada ao pedido.
PEDIDO_STATUS_ALLOWED = {
    'PENDENTE',
    'APROVADO',
    'NEGADO',
    'AGUARDANDO_ESTOQUE',
    'ENTREGUE',
}


PEDIDO_STATUS_MANUAL = PEDIDO_STATUS_ALLOWED - {'ENTREGUE'}


def _session_colaborador_label() -> str:
    username = _normalize_text(session.get('username'))
    if username.isdigit():
        try:
            from app.routes.usuarios.bd_usuarios import get_user_by_matricula

            user = get_user_by_matricula(int(username))
            if user:
                label = _normalize_text(user.get('Colaborador'))
                if label:
                    return label
        except Exception:
            pass
    return username or 'sistema'


def _is_basic_user() -> bool:
    profile, _perms = _pkg.get_profile_and_permissions()
    return not _can_view_all_pedidos(profile)   # quem não tem a regra de Sub-Partes na matriz é usuário básico


def _require_admin_json():
    profile, _perms = _pkg.get_profile_and_permissions()
    if profile.get('is_admin'):
        return None
    return jsonify({'ok': False, 'error': 'Apenas administrador pode executar esta ação.'}), 403


def _require_subcomponentes_interact_json():
    profile, perms = _pkg.get_profile_and_permissions()
    if user_can_access(profile, perms, 'sqe', 'Sub-Partes', 'Subcomponentes', True):
        return None
    return jsonify({'ok': False, 'error': 'Sem permissão para alterar subcomponentes.'}), 403


def _get_conn():
    conn = get_conn('sqe')
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def _resolve_component_photo_path(brand_key: str, sub_number: str) -> Path | None:
    safe_brand = _brand_key_from_any(brand_key)
    safe_sub = _safe_file_stem(sub_number)
    if not safe_brand or not safe_sub:
        return None

    brand_label = BRAND_LABELS.get(safe_brand, safe_brand.title())
    target_dir = _pkg.PHOTO_BASE_DIR / brand_label
    if not target_dir.exists():
        return None

    preferred = ('.jpg', '.jpeg', '.png', '.webp')
    for ext in preferred:
        candidate = target_dir / f'{safe_sub}{ext}'
        if candidate.exists() and candidate.is_file():
            return candidate

    candidates = sorted(target_dir.glob(f'{safe_sub}.*'))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _component_photo_url(brand_value: str, sub_number: str) -> str:
    brand_key = _brand_key_from_any(brand_value)
    sub_token = _normalize_text(sub_number)
    if not brand_key or not sub_token:
        return ''
    return url_for('main.sq_subpartes_foto', marca=brand_key, sub_number=sub_token)


def _save_photo_file(upload, brand_key: str, sub_number: str) -> str:
    if upload is None or not getattr(upload, 'filename', ''):
        return ''

    brand_label = BRAND_LABELS.get(brand_key, brand_key.title())
    target_dir = _pkg.PHOTO_BASE_DIR / brand_label
    target_dir.mkdir(parents=True, exist_ok=True)

    ext = Path(str(upload.filename or '')).suffix.lower()
    if not ext or len(ext) > 10:
        ext = '.jpg'

    file_stem = _safe_file_stem(sub_number)
    for existing_file in target_dir.glob(f'{file_stem}.*'):
        if existing_file.is_file():
            try:
                existing_file.unlink()
            except OSError:
                pass

    filename = f'{file_stem}{ext}'
    target_path = target_dir / filename
    upload.save(target_path)
    return str(target_path)


def ensure_bd_subpartes_tables() -> None:
    # DDL em app/schema/schema_sqe_galpao.py
    uma_vez_por_banco('subpartes', 'sqe', lambda: _schema_sqe_galpao.ensure_subpartes(connect=_get_conn))


def _context(page_title: str) -> dict:
    ensure_bd_subpartes_tables()
    profile, _perms = _pkg.get_profile_and_permissions()
    active_brands = {
        str(item.get('key') or '').strip().lower(): item
        for item in (_pkg.get_job_process_availability().get('brands') or [])
        if item.get('enabled') and any(
            car.get('enabled') and any(version.get('enabled') for version in (car.get('versions') or []))
            for car in (item.get('cars') or [])
        )
    }
    return {
        'system_name': 'sqe',
        'page_title': page_title,
        'table_subpartes': TABELA_SUBPARTES,
        'table_subpartes_estoque': TABELA_SUBPARTES_ESTOQUE,
        'table_subpartes_movimentacao': TABELA_SUBPARTES_MOVIMENTACAO,
        'table_subpartes_pedidos': TABELA_SUBPARTES_PEDIDOS,
        'is_admin_user': bool(profile.get('is_admin')),
        'can_manage_subcomponentes': user_can_access(profile, _perms, 'sqe', 'Sub-Partes', 'Subcomponentes', True),
        'is_basic_user': not _can_view_all_pedidos(profile),
        'can_view_all_pedidos': _can_view_all_pedidos(profile),
        'can_manage_pedidos': _can_manage_pedidos(profile),
        'brand_options': [
            {'key': key, 'label': label}
            | {
                'status': active_brands[key].get('status'),
                'status_label': active_brands[key].get('status_label'),
            }
            for key, label in BRAND_LABELS.items()
            if key in active_brands
        ],
    }


def _ensure_subpartes_bqr_tables() -> None:
    from app.routes.sqe.reclamacoes.id import ensure_id_subpartes_tables
    from app.routes.sqe.reclamacoes.pendencias import ensure_pendencias_table

    ensure_id_subpartes_tables()
    ensure_pendencias_table()


def _wants_json() -> bool:
    return request.accept_mimetypes.best_match(['application/json', 'text/html']) == 'application/json'
