"""SQE > Reclamações > ID: base.

Parte do pacote app.routes.sqe.reclamacoes.id (dividido do antigo id.py; URLs e nomes de endpoint inalterados).
"""
import sys
import os
import sqlite3
from app.common.dates import convert_iso_to_br as _convert_iso_to_br
from app.db_sqlite import get_db_path as _get_db_path
from app.timezone_utils import BRASILIA_TZ
from datetime import datetime
from flask import session
from app import paths
from app.services.sqe.reclamacoes.id import base as _servico
from app.services.sqe.reclamacoes.id.base import (
    _migrate_dates,
    _parse_any_datetime,
)
from app.common.sql import quote_identifier as _quote_identifier
from app.web import logged_username as _get_logged_username

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


DB_PATH = paths.SQE_DB


LEGACY_DB_PATH = paths.BANCO_DADOS_DB


DB_PATH_NACIONAIS = _get_db_path('nacionais')


EVIDENCIAS_BASE_DIR = os.environ.get('QAPP_SQE_EVIDENCE_DIR') or paths.SQE_EVIDENCE_DIR


SQE_MIGRATION_TABLES = (
    'id_ckd',
    'id_ckd_arquivo',
    'id_ckd_sequence',
    'id_subpartes',
    'id_subpartes_arquivo',
    'bd_sqe_lm_reposicao',
    'bd_sqe_lm_reposicao_arquivo',
    'relatorios_status',
    'pendencias_sqe',
)


_SQE_DB_READY = False


VIDEO_UPLOAD_EXTENSIONS = {'.mp4', '.mov', '.webm', '.avi', '.mkv', '.m4v', '.3gp'}


VIDEO_TRANSCODE_TIMEOUT_SECONDS = 300


REPORT_DIARIO_ALLOWED_RANGES = {'24h', '7d', '30d', 'between'}


REPORT_DIARIO_DEFAULT_RANGE = '24h'


REPORT_DIARIO_DEFAULT_PER_PAGE = 20


REPORT_DIARIO_ALLOWED_PER_PAGE = {20, 50, 100}


REPORT_DIARIO_EXCEL_DATETIME_FORMAT = 'dd/mm/yyyy hh:mm'


BQR_SEQUENCE_FLOORS: dict[tuple[int, str], int] = {
    (2026, 'CH-BQRI'): 109,
}


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1", (table_name,))
    return cur.fetchone() is not None


def _copy_table_data(src_conn: sqlite3.Connection, dst_conn: sqlite3.Connection, table_name: str) -> None:
    return _servico._copy_table_data(
        src_conn,
        dst_conn,
        table_name,
        _quote_identifier=_quote_identifier,
        _table_exists=_table_exists)


def _ensure_sqe_db_ready() -> None:
    global _SQE_DB_READY
    if _SQE_DB_READY:
        return

    os.makedirs(os.path.dirname(_pkg.DB_PATH), exist_ok=True)
    if os.path.abspath(_pkg.DB_PATH) == os.path.abspath(_pkg.LEGACY_DB_PATH) or not os.path.exists(_pkg.LEGACY_DB_PATH):
        _SQE_DB_READY = True
        return

    dst_conn = sqlite3.connect(_pkg.DB_PATH)
    dst_conn.row_factory = sqlite3.Row
    try:
        src_conn = sqlite3.connect(_pkg.LEGACY_DB_PATH)
        src_conn.row_factory = sqlite3.Row
        try:
            for table_name in SQE_MIGRATION_TABLES:
                if not _table_exists(src_conn, table_name):
                    continue
                _copy_table_data(src_conn, dst_conn, table_name)
            dst_conn.commit()
        except sqlite3.OperationalError as exc:
            if 'readonly' not in str(exc).lower() or not os.path.exists(_pkg.DB_PATH):
                raise
        finally:
            src_conn.close()
    finally:
        dst_conn.close()

    _SQE_DB_READY = True


def _get_conn():
    _ensure_sqe_db_ready()
    conn = sqlite3.connect(_pkg.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _get_logged_user_colaborador(username: str | None = None) -> str:
    colaborador = ''
    try:
        uname = (username or _get_logged_username() or '').strip()
        mat = int(uname) if uname.isdigit() else None
        if mat is not None:
            from app.routes.usuarios.bd_usuarios import ensure_schema as _ensure_user_schema, DB_PATH as _USERS_DB
            _ensure_user_schema()
            _c = sqlite3.connect(_USERS_DB)
            try:
                cur = _c.cursor()
                cur.execute("SELECT Colaborador FROM usuarios WHERE Matricula = ? LIMIT 1", (mat,))
                row = cur.fetchone()
                colaborador = ((row[0] if row else '') or '').strip()
            finally:
                _c.close()
        if not colaborador:
            colaborador = uname
    except Exception:
        colaborador = (username or _get_logged_username() or '').strip()
    return colaborador


def _format_datetime_br(val: datetime | None) -> str:
    if val is None:
        return ''
    return val.astimezone(BRASILIA_TZ).strftime('%d/%m/%Y %H:%M')


def _is_pn_nacional(pn: str) -> bool:
    try:
        pn = (pn or '').strip()
        if not pn:
            return False
        try:
            from app.routes.nacionais.banco_dados import ensure_job_nacionais_table as _ensure_nac, DB_PATH as _NAC_PATH
            _ensure_nac()
            db_path = _NAC_PATH
        except Exception:
            db_path = _pkg.DB_PATH_NACIONAIS
        conn = sqlite3.connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='job_nacionais'")
            if not cur.fetchone():
                return False
            cur.execute("SELECT 1 FROM job_nacionais WHERE UPPER(TRIM(part_number))=UPPER(TRIM(?)) LIMIT 1", (pn,))
            return cur.fetchone() is not None
        finally:
            conn.close()
    except Exception:
        return False
