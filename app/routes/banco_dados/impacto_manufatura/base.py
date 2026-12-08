"""Banco de Dados > Impacto Manufatura: base.

Parte do pacote app.routes.banco_dados.impacto_manufatura (dividido do antigo impacto_manufatura.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
import os
import sqlite3
from app.access_control import user_can_access
from app.common.capacidades import PARADAS_EXCLUIR, pode
from datetime import date
from flask import jsonify
from app.common.text import cell_text as _cell_value
from app.services.banco_dados.impacto_manufatura.base import (
    MENU_NAME,
    PAGE_NAME,
    PARADAS_PAGE_NAME,
    MASTER_TABLE,
    MASTER_MAP_TABLE,
    PARADAS_TABLE,
    SOURCE_DEDUPE_COLUMN,
    MASTER_COLUMNS,
    MASTER_SYNC_COLUMNS,
    MASTER_EDITABLE_COLUMNS,
    PARADAS_COLUMNS,
    PARADAS_VALIDATION_COLUMNS,
    PARADAS_IDENTITY_COLUMNS,
    MASTER_DISPOSITIONS,
    MASTER_RESPONSIBLE_BUILDINGS,
    MASTER_FILTER_COLUMNS,
    MASTER_UNEVALUATED_LABEL,
    SOURCE_FILTER_COLUMNS,
    IMPACTO_JOB_VERSIONS,
    IMPACTO_JOB_TABLE_PREFIXES,
    IMPACTO_NC_JOB_SOURCES,
    SOURCE_DEFS,
    _format_impacto_datetime,
    _impacto_version_from_model,
    _normalize_header,
    _normalize_impacto_date_value,
    _quote,
    _source_def,
)
from app import paths
from app.common.sql import LinhaRotulada

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


DB_PATH = paths.BANCO_DADOS_DB


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_pkg.DB_PATH, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 30000')
    conn.execute('PRAGMA journal_mode = PERSIST')
    conn.row_factory = LinhaRotulada  # aceita linha['Peça'] para a coluna peca
    return conn


def _has_access(require_interact: bool = False, page_name: str = PAGE_NAME) -> bool:
    profile, perms = _pkg.get_profile_and_permissions()
    return user_can_access(profile, perms, 'banco-dados', MENU_NAME, page_name, require_interact)


def _guard_json(require_interact: bool = False, page_name: str = PAGE_NAME):
    if _has_access(require_interact, page_name):
        return None
    return jsonify({'ok': False, 'error': 'Você não possui permissão para esta operação.'}), 403


def _can_delete_paradas() -> bool:
    profile, perms = _pkg.get_profile_and_permissions()
    if user_can_access(profile, perms, 'banco-dados', MENU_NAME, PARADAS_PAGE_NAME, True):
        return True
    return pode(profile, PARADAS_EXCLUIR) and user_can_access(profile, perms, 'banco-dados', MENU_NAME, PARADAS_PAGE_NAME, False)
