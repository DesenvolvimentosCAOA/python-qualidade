from __future__ import annotations

import os
import re
import sqlite3
import zipfile
from io import BytesIO

from flask import abort, jsonify, render_template, request, send_file
from openpyxl import Workbook, load_workbook

from app.access_control import get_profile_and_permissions, user_can_access
from app.routes import bp, login_required
from app.routes.sqe.reclamacoes.id import (
    DB_PATH as SQE_DB_PATH,
    _bqr_slug_for_filename,
    _resolve_evidence_target_dir,
    ensure_id_ckd_tables,
    ensure_id_subpartes_tables,
)
from app.timezone_utils import brasilia_now

# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

_NACIONAIS_DB_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '../../../../dbfiles/nacionais/app.db')
)


def _get_nac_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(_NACIONAIS_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(_NACIONAIS_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _get_sqe_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(SQE_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------------------
# Table initialisation
# ---------------------------------------------------------------------------

_NEW_RNC_COLS = {'rnc_aq', 'bqr', 'data', 'modelo', 'fornecedor', 'part_number',
                 'part_name', 'descricao', 'colaborador', 'origem', 'modo_falha',
                 'qtd', 'marca'}
_OLD_ONLY_COL = 'nf_reposicao_envio'  # present only in old schema


def ensure_rnc_aq_table() -> None:
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        # Detect old schema and drop+recreate if needed
        cur.execute("PRAGMA table_info(bd_nacionais_rnc_aq)")
        existing = {r[1] for r in cur.fetchall()}
        if existing and _OLD_ONLY_COL in existing:
            cur.execute("DROP TABLE bd_nacionais_rnc_aq")
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_nacionais_rnc_aq (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                rnc_aq      TEXT,
                bqr         TEXT,
                data        TEXT,
                modelo      TEXT,
                fornecedor  TEXT,
                part_number TEXT,
                part_name   TEXT,
                descricao   TEXT,
                colaborador TEXT,
                origem      TEXT,
                modo_falha  TEXT,
                qtd         INTEGER,
                marca       TEXT
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def ensure_rnc_aq_registro_table() -> None:
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_nacionais_rnc_aq_registro (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                rnc_aq      TEXT UNIQUE,
                qtd_total   INTEGER,
                fornecedor  TEXT,
                part_number TEXT,
                part_name   TEXT,
                defeito     TEXT,
                created_at  TEXT
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def ensure_triagem_nacional_table() -> None:
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS bd_triagem_nacional (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                bqr         TEXT UNIQUE,
                data        TEXT,
                part_number TEXT,
                part_name   TEXT,
                qtd         INTEGER,
                descricao   TEXT,
                marca       TEXT,
                modo_falha  TEXT,
                colaborador TEXT,
                triagem_nac TEXT,
                tipo        TEXT,
                status      TEXT
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def _normalize_rnc_key(value: str | None) -> str:
    return str(value or '').strip().upper()


def _coalesce_text(*values) -> str:
    for value in values:
        text = str(value or '').strip()
        if text:
            return text
    return ''


def _safe_int(value) -> int:
    try:
        text = str(value or '').strip().replace(',', '.')
        if not text:
            return 0
        return int(float(text))
    except Exception:
        return 0


def _normalize_date_sort_key(value: str | None) -> str:
    text = str(value or '').strip()
    if not text:
        return ''

    iso_match = re.match(r'^(\d{4})-(\d{2})-(\d{2})', text)
    if iso_match:
        return f"{iso_match.group(1)}-{iso_match.group(2)}-{iso_match.group(3)}"

    br_match = re.match(r'^(\d{2})/(\d{2})/(\d{4})', text)
    if br_match:
        return f"{br_match.group(3)}-{br_match.group(2)}-{br_match.group(1)}"

    return text


def _format_date_br(value: str | None) -> str:
    text = str(value or '').strip()
    if not text:
        return ''

    iso_match = re.match(r'^(\d{4})-(\d{2})-(\d{2})(?:[ T].*)?$', text)
    if iso_match:
        return f"{iso_match.group(3)}/{iso_match.group(2)}/{iso_match.group(1)}"

    br_match = re.match(r'^(\d{2})/(\d{2})/(\d{4})(?:[ T].*)?$', text)
    if br_match:
        return f"{br_match.group(1)}/{br_match.group(2)}/{br_match.group(3)}"

    return text


def _derive_rnc_summary(items: list[dict], registro_row: dict | None = None, default_rnc: str = '') -> dict | None:
    registro = dict(registro_row or {})
    if not items and not registro:
        return None

    summary = {
        'rnc_aq': _coalesce_text(registro.get('rnc_aq'), default_rnc),
        'qtd_total': 0,
        'fornecedor': _coalesce_text(registro.get('fornecedor')),
        'part_number': _coalesce_text(registro.get('part_number')),
        'part_name': _coalesce_text(registro.get('part_name')),
        'defeito': _coalesce_text(registro.get('defeito')),
        'created_at': _coalesce_text(registro.get('created_at')),
    }

    earliest_date_sort = _normalize_date_sort_key(summary['created_at']) if summary['created_at'] else ''
    earliest_date_display = summary['created_at']

    for item in items:
        summary['rnc_aq'] = _coalesce_text(summary['rnc_aq'], item.get('rnc_aq'))
        summary['fornecedor'] = _coalesce_text(summary['fornecedor'], item.get('fornecedor'))
        summary['part_number'] = _coalesce_text(summary['part_number'], item.get('part_number'))
        summary['part_name'] = _coalesce_text(summary['part_name'], item.get('part_name'))
        summary['defeito'] = _coalesce_text(summary['defeito'], item.get('descricao'))
        summary['qtd_total'] += _safe_int(item.get('qtd'))

        item_date_display = str(item.get('data') or '').strip()
        item_date_sort = _normalize_date_sort_key(item_date_display)
        if item_date_display and (not earliest_date_sort or item_date_sort < earliest_date_sort):
            earliest_date_sort = item_date_sort
            earliest_date_display = item_date_display

    if not summary['created_at']:
        summary['created_at'] = earliest_date_display

    if str(registro.get('qtd_total') or '').strip():
        summary['qtd_total'] = _safe_int(registro.get('qtd_total'))

    return summary


def _list_unique_rnc_registros(search: str = '') -> list[dict]:
    ensure_rnc_aq_table()
    ensure_rnc_aq_registro_table()

    conditions: list[str] = []
    params: list[str] = []
    conditions.append("TRIM(COALESCE(rnc_aq, '')) != ''")
    if search:
        like = f'%{search}%'
        search_columns = (
            'rnc_aq',
            'bqr',
            'data',
            'fornecedor',
            'part_number',
            'part_name',
            'descricao',
        )
        conditions.append('(' + ' OR '.join(f"COALESCE({column}, '') LIKE ?" for column in search_columns) + ')')
        params.extend([like] * len(search_columns))

    where_sql = ('WHERE ' + ' AND '.join(conditions)) if conditions else ''
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT id, rnc_aq, data, fornecedor, part_number, part_name, descricao, qtd
            FROM bd_nacionais_rnc_aq
            {where_sql}
            ORDER BY {_RNC_AQ_DATE_SORT_SQL} DESC, id DESC
            """,
            params,
        )
        rows = [dict(row) for row in cur.fetchall()]

        cur.execute(
            """
            SELECT rnc_aq, qtd_total, fornecedor, part_number, part_name, defeito, created_at
            FROM bd_nacionais_rnc_aq_registro
            WHERE TRIM(COALESCE(rnc_aq, '')) != ''
            """
        )
        registro_map = {
            _normalize_rnc_key(row['rnc_aq']): dict(row)
            for row in cur.fetchall()
            if _normalize_rnc_key(row['rnc_aq'])
        }
    finally:
        conn.close()

    grouped_rows: dict[str, list[dict]] = {}
    for row in rows:
        key = _normalize_rnc_key(row.get('rnc_aq'))
        if not key:
            continue
        grouped_rows.setdefault(key, []).append(row)

    summaries = []
    for key, grouped_items in grouped_rows.items():
        summary = _derive_rnc_summary(grouped_items, registro_map.get(key), grouped_items[0].get('rnc_aq') or '')
        if not summary:
            continue
        summary['_sort_key'] = _normalize_date_sort_key(summary.get('created_at'))
        summaries.append(summary)

    for key, registro in registro_map.items():
        if key in grouped_rows:
            continue
        summary = _derive_rnc_summary([], registro, registro.get('rnc_aq') or '')
        if not summary:
            continue
        summary['_sort_key'] = _normalize_date_sort_key(summary.get('created_at'))
        summaries.append(summary)

    summaries.sort(key=lambda item: (item.get('_sort_key') or '', _normalize_rnc_key(item.get('rnc_aq'))), reverse=True)
    for item in summaries:
        item.pop('_sort_key', None)
        item['created_at_display'] = _format_date_br(item.get('created_at')) or '-'
    return summaries


def _find_sqe_record_by_bqr(bqr: str) -> dict | None:
    normalized_bqr = str(bqr or '').strip().upper()
    if not normalized_bqr:
        return None

    ensure_id_ckd_tables()
    ensure_id_subpartes_tables()

    conn = _get_sqe_conn()
    try:
        cur = conn.cursor()
        queries = (
            (
                """
                SELECT 'atual' AS source, id, bqr, COALESCE(tipo_id, '') AS tipo_id,
                       COALESCE(part_name, '') AS part_name, COALESCE(part_number, '') AS part_number
                FROM id_ckd
                WHERE UPPER(TRIM(COALESCE(bqr, ''))) = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (normalized_bqr,),
            ),
            (
                """
                SELECT 'arquivo' AS source, id, bqr, COALESCE(tipo_id, '') AS tipo_id,
                       COALESCE(part_name, '') AS part_name, COALESCE(part_number, '') AS part_number
                FROM id_ckd_arquivo
                WHERE UPPER(TRIM(COALESCE(bqr, ''))) = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (normalized_bqr,),
            ),
            (
                '''
                SELECT 'subparte' AS source, id, COALESCE("BQR", '') AS bqr, 'SUB-PARTES' AS tipo_id,
                       COALESCE("Part Name", '') AS part_name, COALESCE("Part number", '') AS part_number
                FROM id_subpartes
                WHERE UPPER(TRIM(COALESCE("BQR", ''))) = ?
                ORDER BY id DESC
                LIMIT 1
                ''',
                (normalized_bqr,),
            ),
            (
                '''
                SELECT 'subparte-arquivo' AS source, id, COALESCE("BQR", '') AS bqr, 'SUB-PARTES' AS tipo_id,
                       COALESCE("Part Name", '') AS part_name, COALESCE("Part number", '') AS part_number
                FROM id_subpartes_arquivo
                WHERE UPPER(TRIM(COALESCE("BQR", ''))) = ?
                ORDER BY id DESC
                LIMIT 1
                ''',
                (normalized_bqr,),
            ),
        )

        for sql, params in queries:
            cur.execute(sql, params)
            row = cur.fetchone()
            if row:
                return dict(row)
    finally:
        conn.close()

    return None


def _collect_evidence_files_for_bqr(bqr: str) -> tuple[dict | None, list[tuple[str, str]]]:
    record = _find_sqe_record_by_bqr(bqr)
    if not record:
        return None, []

    folder_path, _tipo_dir = _resolve_evidence_target_dir(record.get('bqr') or bqr, record.get('tipo_id') or '')
    if not os.path.isdir(folder_path):
        return record, []

    files_to_zip: list[tuple[str, str]] = []
    for file_name in sorted(os.listdir(folder_path), key=str.lower):
        safe_name = os.path.basename(file_name or '')
        if safe_name != file_name:
            continue
        file_path = os.path.join(folder_path, safe_name)
        if os.path.isfile(file_path):
            files_to_zip.append((safe_name, file_path))

    return record, files_to_zip


def _evidence_not_found_response():
    return jsonify({'ok': False, 'error': 'Evidências não Encontradas'}), 404


def _build_evidence_zip_buffer(files_to_zip: list[tuple[str, str]]) -> BytesIO:
    zip_buffer = BytesIO()
    with zipfile.ZipFile(zip_buffer, mode='w', compression=zipfile.ZIP_DEFLATED) as archive:
        for safe_name, file_path in files_to_zip:
            archive.write(file_path, arcname=safe_name)
    zip_buffer.seek(0)
    return zip_buffer


# ---------------------------------------------------------------------------
# Sync helper
# ---------------------------------------------------------------------------

def _sync_triagem_from_nbr() -> None:
    """Insert any NBR BQRs from id_ckd/id_ckd_arquivo that are not yet in bd_triagem_nacional."""
    ensure_id_ckd_tables()
    ensure_triagem_nacional_table()

    sqe_conn = _get_sqe_conn()
    try:
        sqe_cur = sqe_conn.cursor()
        sqe_cur.execute(
            """
            SELECT bqr,
                   data,
                   part_number,
                   part_name,
                   qtde,
                   descricao_problema,
                   marca,
                   modo_falha,
                   colaborador
              FROM id_ckd
             WHERE UPPER(TRIM(COALESCE(bqr, ''))) LIKE 'NBR%'
            UNION ALL
            SELECT bqr,
                   data,
                   part_number,
                   part_name,
                   qtde,
                   descricao_problema,
                   marca,
                   modo_falha,
                   colaborador
              FROM id_ckd_arquivo
             WHERE UPPER(TRIM(COALESCE(bqr, ''))) LIKE 'NBR%'
            """
        )
        nbr_rows = sqe_cur.fetchall()
    finally:
        sqe_conn.close()

    if not nbr_rows:
        return

    nac_conn = _get_nac_conn()
    try:
        nac_cur = nac_conn.cursor()
        for row in nbr_rows:
            nac_cur.execute(
                """
                INSERT OR IGNORE INTO bd_triagem_nacional
                    (bqr, data, part_number, part_name, qtd, descricao, marca, modo_falha, colaborador, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Aguardando')
                """,
                (
                    row['bqr'],
                    row['data'],
                    row['part_number'],
                    row['part_name'],
                    row['qtde'],
                    row['descricao_problema'],
                    row['marca'],
                    row['modo_falha'],
                    row['colaborador'],
                ),
            )
        nac_conn.commit()
    finally:
        nac_conn.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_RNC_AQ_COLUMNS = [
    ('rnc_aq',      'RNC_AQ'),
    ('bqr',         'BQR'),
    ('data',        'Data'),
    ('modelo',      'Modelo'),
    ('fornecedor',  'Fornecedor'),
    ('part_number', 'Part_number'),
    ('part_name',   'Part_name'),
    ('descricao',   'Descricao'),
    ('colaborador', 'Colaborador'),
    ('origem',      'Origem'),
    ('modo_falha',  'Modo_falha'),
    ('qtd',         'Qtd'),
    ('marca',       'Marca'),
]

_RNC_AQ_DATE_SORT_SQL = (
    "CASE "
    "WHEN TRIM(COALESCE(data, '')) GLOB '????-??-??*' "
    "THEN SUBSTR(TRIM(COALESCE(data, '')), 1, 10) "
    "WHEN TRIM(COALESCE(data, '')) GLOB '??/??/????*' "
    "THEN SUBSTR(TRIM(COALESCE(data, '')), 7, 4) || '-' || SUBSTR(TRIM(COALESCE(data, '')), 4, 2) || '-' || SUBSTR(TRIM(COALESCE(data, '')), 1, 2) "
    "ELSE TRIM(COALESCE(data, '')) END"
)

_RNC_AQ_SORT_SQL = {
    'rnc_aq': [
        (
            "CASE "
            "WHEN INSTR(COALESCE(rnc_aq, ''), '-') > 0 "
            "THEN CAST(TRIM(SUBSTR(COALESCE(rnc_aq, ''), 5, INSTR(COALESCE(rnc_aq, ''), '-') - 5)) AS INTEGER) "
            "ELSE NULL END"
        ),
        "UPPER(COALESCE(rnc_aq, ''))",
    ],
    'bqr': ["UPPER(COALESCE(bqr, ''))"],
    'data': [_RNC_AQ_DATE_SORT_SQL],
    'qtd': ["CAST(REPLACE(TRIM(COALESCE(qtd, '0')), ',', '.') AS REAL)"],
}


def _normalize_rnc_aq_sort(sort_by: str | None, sort_dir: str | None) -> tuple[str | None, str]:
    normalized_by = str(sort_by or '').strip().lower()
    if normalized_by not in _RNC_AQ_SORT_SQL:
        return None, 'desc'

    normalized_dir = str(sort_dir or '').strip().lower()
    return normalized_by, ('asc' if normalized_dir == 'asc' else 'desc')


def _build_rnc_aq_order_sql(sort_by: str | None, sort_dir: str) -> str:
    if not sort_by:
        return 'ORDER BY id DESC'

    direction = 'ASC' if sort_dir == 'asc' else 'DESC'
    clauses = [f'{expression} {direction}' for expression in _RNC_AQ_SORT_SQL[sort_by]]
    clauses.append('id DESC')
    return 'ORDER BY ' + ', '.join(clauses)


def _is_admin() -> bool:
    profile, _perms = get_profile_and_permissions()
    return bool(profile.get('is_admin'))


def _can_access_controle_rncs() -> bool:
    profile, perms = get_profile_and_permissions()
    return user_can_access(profile, perms, 'nacionais', 'Controle', "Controle de RNC's", False)


def _get_rnc_registro_detail(rnc_aq: str) -> dict | None:
    normalized_rnc = str(rnc_aq or '').strip()
    if not normalized_rnc:
        return None

    ensure_rnc_aq_registro_table()
    ensure_rnc_aq_table()

    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                rnc_aq,
                qtd_total,
                fornecedor,
                part_number,
                part_name,
                defeito,
                created_at
            FROM bd_nacionais_rnc_aq_registro
            WHERE UPPER(TRIM(COALESCE(rnc_aq, ''))) = UPPER(TRIM(?))
            LIMIT 1
            """,
            (normalized_rnc,),
        )
        summary_row = cur.fetchone()

        db_cols = [col for col, _label in _RNC_AQ_COLUMNS]
        cur.execute(
            f"""
            SELECT id, {', '.join(db_cols)}
            FROM bd_nacionais_rnc_aq
            WHERE UPPER(TRIM(COALESCE(rnc_aq, ''))) = UPPER(TRIM(?))
            ORDER BY {_RNC_AQ_DATE_SORT_SQL} DESC, id DESC
            """,
            (normalized_rnc,),
        )
        items = [dict(row) for row in cur.fetchall()]

        summary = _derive_rnc_summary(items, dict(summary_row) if summary_row else None, normalized_rnc)
        if not summary and not items:
            return None

        return {
            'summary': summary,
            'items': items,
        }
    finally:
        conn.close()


def _list_rnc_summaries_for_part_number(cur, part_number: str, exclude_bqr: str = '') -> list[dict]:
    normalized_part_number = _normalize_rnc_key(part_number)
    if not normalized_part_number:
        return []

    normalized_exclude_bqr = _normalize_rnc_key(exclude_bqr)
    summaries: dict[str, dict] = {}
    ordered_keys: list[str] = []
    rnc_with_same_bqr: set[str] = set()

    cur.execute(
        """
        SELECT id, rnc_aq, qtd_total, part_number, part_name
          FROM bd_nacionais_rnc_aq_registro
         WHERE UPPER(TRIM(COALESCE(part_number, ''))) = ?
         ORDER BY id DESC
        """,
        (normalized_part_number,),
    )
    for row in cur.fetchall():
        item = dict(row)
        normalized_rnc = _normalize_rnc_key(item.get('rnc_aq'))
        if not normalized_rnc:
            continue
        if normalized_rnc not in summaries:
            ordered_keys.append(normalized_rnc)
            summaries[normalized_rnc] = {
                'rnc_aq': item.get('rnc_aq') or '',
                'qtd_total': _safe_int(item.get('qtd_total')),
                'part_number': item.get('part_number') or '',
                'part_name': item.get('part_name') or '',
                '_aq_total': 0,
            }

    cur.execute(
        """
        SELECT id, rnc_aq, bqr, part_number, part_name, qtd
          FROM bd_nacionais_rnc_aq
         WHERE UPPER(TRIM(COALESCE(part_number, ''))) = ?
         ORDER BY id DESC
        """,
        (normalized_part_number,),
    )
    for row in cur.fetchall():
        item = dict(row)
        normalized_rnc = _normalize_rnc_key(item.get('rnc_aq'))
        if not normalized_rnc:
            continue
        if normalized_exclude_bqr and _normalize_rnc_key(item.get('bqr')) == normalized_exclude_bqr:
            rnc_with_same_bqr.add(normalized_rnc)
        if normalized_rnc not in summaries:
            ordered_keys.append(normalized_rnc)
            summaries[normalized_rnc] = {
                'rnc_aq': item.get('rnc_aq') or '',
                'qtd_total': 0,
                'part_number': item.get('part_number') or '',
                'part_name': item.get('part_name') or '',
                '_aq_total': 0,
            }
        summaries[normalized_rnc]['part_number'] = _coalesce_text(
            summaries[normalized_rnc].get('part_number'),
            item.get('part_number'),
        )
        summaries[normalized_rnc]['part_name'] = _coalesce_text(
            summaries[normalized_rnc].get('part_name'),
            item.get('part_name'),
        )
        summaries[normalized_rnc]['_aq_total'] += _safe_int(item.get('qtd'))

    results = []
    for normalized_rnc in ordered_keys:
        if normalized_rnc in rnc_with_same_bqr:
            continue
        summary = dict(summaries[normalized_rnc])
        if not summary.get('qtd_total'):
            summary['qtd_total'] = summary.get('_aq_total', 0)
        summary.pop('_aq_total', None)
        results.append(summary)

    return results


def _ensure_rnc_registro_summary(cur, rnc_aq: str) -> dict | None:
    normalized_rnc = _normalize_rnc_key(rnc_aq)
    if not normalized_rnc:
        return None

    cur.execute(
        """
        SELECT rnc_aq, qtd_total, fornecedor, part_number, part_name, defeito, created_at
          FROM bd_nacionais_rnc_aq_registro
         WHERE UPPER(TRIM(COALESCE(rnc_aq, ''))) = ?
         LIMIT 1
        """,
        (normalized_rnc,),
    )
    existing_row = cur.fetchone()
    if existing_row:
        return dict(existing_row)

    db_cols = [col for col, _label in _RNC_AQ_COLUMNS]
    cur.execute(
        f"""
        SELECT {', '.join(db_cols)}
          FROM bd_nacionais_rnc_aq
         WHERE UPPER(TRIM(COALESCE(rnc_aq, ''))) = ?
         ORDER BY {_RNC_AQ_DATE_SORT_SQL} DESC, id DESC
        """,
        (normalized_rnc,),
    )
    items = [dict(row) for row in cur.fetchall()]
    summary = _derive_rnc_summary(items, None, rnc_aq)
    if not summary:
        return None

    created_at = summary.get('created_at') or brasilia_now().strftime('%Y-%m-%d')
    cur.execute(
        """
        INSERT INTO bd_nacionais_rnc_aq_registro
            (rnc_aq, qtd_total, fornecedor, part_number, part_name, defeito, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            summary.get('rnc_aq') or rnc_aq,
            _safe_int(summary.get('qtd_total')),
            summary.get('fornecedor') or '',
            summary.get('part_number') or '',
            summary.get('part_name') or '',
            summary.get('defeito') or '',
            created_at,
        ),
    )
    summary['created_at'] = created_at
    return summary


def _next_rnc_number() -> str:
    """Generate next sequential RNC number: 'RNC X-YY'."""
    ensure_rnc_aq_registro_table()
    yy = brasilia_now().strftime('%y')
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT rnc_aq FROM bd_nacionais_rnc_aq_registro WHERE rnc_aq LIKE ?", (f'RNC %-{yy}',))
        rows = cur.fetchall()
    finally:
        conn.close()

    max_seq = 0
    pattern = re.compile(r'^RNC\s+(\d+)-\d{2}$', re.IGNORECASE)
    for row in rows:
        m = pattern.match(str(row[0] or ''))
        if m:
            max_seq = max(max_seq, int(m.group(1)))

    return f'RNC {max_seq + 1}-{yy}'


def _lookup_fornecedor(part_number: str) -> str:
    """Look up fornecedor_item from job_nacionais by part_number (case-insensitive)."""
    if not part_number:
        return ''
    pn_norm = str(part_number).strip().upper()
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT fornecedor_item FROM job_nacionais WHERE UPPER(TRIM(part_number)) = ? LIMIT 1",
            (pn_norm,),
        )
        row = cur.fetchone()
        return str(row[0] or '') if row else ''
    finally:
        conn.close()


def _get_bqr_detail_from_sqe(bqr: str) -> dict | None:
    """Fetch record from id_ckd for a given BQR."""
    ensure_id_ckd_tables()
    conn = sqlite3.connect(SQE_DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT bqr, data, colaborador, origem, modo_falha,
                   descricao_problema, part_number, part_name,
                   marca, modelo, qtde
              FROM id_ckd
             WHERE UPPER(TRIM(COALESCE(bqr,''))) = ?
               AND UPPER(COALESCE(TRIM(status_registro),'ATIVO')) = 'ATIVO'
             LIMIT 1
            """,
            (str(bqr).strip().upper(),),
        )
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Routes — RNC/AQ
# ---------------------------------------------------------------------------

@bp.route('/nacionais/controle/rnc-aq')
@login_required
def nacionais_controle_rnc_aq():
    ensure_rnc_aq_table()
    return render_template(
        'nacionais/controle/rnc_aq.html',
        system_name='nacionais',
        is_admin=_is_admin(),
    )


@bp.route('/nacionais/controle/controle-rncs')
@login_required
def nacionais_controle_rncs():
    search = str(request.args.get('q') or '').strip()
    rows = _list_unique_rnc_registros(search)
    return render_template(
        'nacionais/controle/controle_rncs.html',
        system_name='nacionais',
        search=search,
        rows=rows,
        total=len(rows),
    )


@bp.get('/nacionais/controle/controle-rncs/detail')
@login_required
def nacionais_controle_rncs_detail():
    if not _can_access_controle_rncs():
        abort(403)

    rnc_aq = str(request.args.get('rnc_aq') or '').strip()
    if not rnc_aq:
        return jsonify({'ok': False, 'error': 'RNC não informada.'}), 400

    payload = _get_rnc_registro_detail(rnc_aq)
    if not payload:
        return jsonify({'ok': False, 'error': f'RNC {rnc_aq} não encontrada.'}), 404

    return jsonify({
        'ok': True,
        'summary': payload['summary'],
        'items': payload['items'],
        'items_count': len(payload['items']),
    })


@bp.get('/nacionais/controle/controle-rncs/evidence-zip')
@login_required
def nacionais_controle_rncs_evidence_zip():
    if not _can_access_controle_rncs():
        abort(403)

    bqr = str(request.args.get('bqr') or '').strip()
    if not bqr:
        return jsonify({'ok': False, 'error': 'BQR não informado.'}), 400

    record, files_to_zip = _collect_evidence_files_for_bqr(bqr)
    if not record or not files_to_zip:
        return _evidence_not_found_response()

    zip_buffer = _build_evidence_zip_buffer(files_to_zip)
    bqr_token = _bqr_slug_for_filename(record.get('bqr') or bqr) or 'evidencias'
    return send_file(
        zip_buffer,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f'{bqr_token}-evidencias.zip',
    )


@bp.get('/nacionais/controle/controle-rncs/evidence-zip-all')
@login_required
def nacionais_controle_rncs_evidence_zip_all():
    if not _can_access_controle_rncs():
        abort(403)

    rnc_aq = str(request.args.get('rnc_aq') or '').strip()
    if not rnc_aq:
        return jsonify({'ok': False, 'error': 'RNC não informada.'}), 400

    payload = _get_rnc_registro_detail(rnc_aq)
    if not payload:
        return jsonify({'ok': False, 'error': f'RNC {rnc_aq} não encontrada.'}), 404

    seen_bqrs: set[str] = set()
    bundles: list[tuple[str, bytes]] = []
    for item in payload.get('items') or []:
        bqr = str(item.get('bqr') or '').strip()
        if not bqr:
            continue
        bqr_key = bqr.upper()
        if bqr_key in seen_bqrs:
            continue
        seen_bqrs.add(bqr_key)

        record, files_to_zip = _collect_evidence_files_for_bqr(bqr)
        if not record or not files_to_zip:
            continue

        inner_zip = _build_evidence_zip_buffer(files_to_zip)
        bundle_name = f"{_bqr_slug_for_filename(record.get('bqr') or bqr) or 'evidencias'}.zip"
        bundles.append((bundle_name, inner_zip.getvalue()))

    if not bundles:
        return _evidence_not_found_response()

    outer_zip = BytesIO()
    with zipfile.ZipFile(outer_zip, mode='w', compression=zipfile.ZIP_DEFLATED) as archive:
        for bundle_name, bundle_bytes in bundles:
            archive.writestr(bundle_name, bundle_bytes)
    outer_zip.seek(0)

    rnc_token = _bqr_slug_for_filename(rnc_aq) or 'rnc'
    return send_file(
        outer_zip,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f'{rnc_token}-todos-os-zips-de-evidencia.zip',
    )


@bp.get('/nacionais/controle/rnc-aq/data')
@login_required
def nacionais_controle_rnc_aq_data():
    ensure_rnc_aq_table()
    q = str(request.args.get('q') or '').strip()
    sort_by, sort_dir = _normalize_rnc_aq_sort(request.args.get('sort_by'), request.args.get('sort_dir'))
    try:
        page = max(1, int(request.args.get('page') or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        per_page = min(200, max(10, int(request.args.get('per_page') or 25)))
    except (TypeError, ValueError):
        per_page = 25

    db_cols = [col for col, _label in _RNC_AQ_COLUMNS]
    conditions: list[str] = []
    params: list = []
    if q:
        like = f'%{q}%'
        conditions.append(
            '(' + ' OR '.join(f"COALESCE({c},'') LIKE ?" for c in db_cols) + ')'
        )
        params.extend([like] * len(db_cols))

    where_sql = ('WHERE ' + ' AND '.join(conditions)) if conditions else ''
    order_sql = _build_rnc_aq_order_sql(sort_by, sort_dir)
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT COUNT(*) FROM bd_nacionais_rnc_aq {where_sql}', params)
        total = cur.fetchone()[0]
        offset = (page - 1) * per_page
        cur.execute(
            f"SELECT id, {', '.join(db_cols)} FROM bd_nacionais_rnc_aq {where_sql}"
            f" {order_sql} LIMIT ? OFFSET ?",
            params + [per_page, offset],
        )
        rows = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()

    total_pages = max(1, (total + per_page - 1) // per_page)
    start = (page - 1) * per_page + 1 if total > 0 else 0
    end = min(page * per_page, total)
    return jsonify({
        'ok': True, 'items': rows,
        'total': total, 'page': page, 'total_pages': total_pages,
        'per_page': per_page, 'start': start, 'end': end,
        'sort_by': sort_by or '', 'sort_dir': sort_dir if sort_by else '',
    })


@bp.post('/nacionais/controle/rnc-aq/abrir-rnc')
@login_required
def nacionais_controle_rnc_aq_abrir():
    """Create a new RNC from a selected NBR BQR."""
    payload = request.get_json(silent=True) or {}
    bqr = str(payload.get('bqr') or '').strip()
    defeito = str(payload.get('defeito') or '').strip()

    if not bqr:
        return jsonify({'ok': False, 'error': 'BQR não informado'}), 400
    if not bqr.upper().startswith('NBR'):
        return jsonify({'ok': False, 'error': 'Apenas BQR Nacionais (NBR) são aceitos'}), 400

    detail = _get_bqr_detail_from_sqe(bqr)
    if not detail:
        return jsonify({'ok': False, 'error': f'BQR {bqr} não encontrado em id_ckd'}), 404

    fornecedor = _lookup_fornecedor(detail.get('part_number') or '')
    rnc_number = _next_rnc_number()
    now_iso = brasilia_now().strftime('%Y-%m-%d')

    ensure_rnc_aq_table()
    ensure_rnc_aq_registro_table()

    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        # Save to registro table
        cur.execute(
            """
            INSERT INTO bd_nacionais_rnc_aq_registro
                (rnc_aq, qtd_total, fornecedor, part_number, part_name, defeito, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rnc_number,
                detail.get('qtde'),
                fornecedor,
                detail.get('part_number'),
                detail.get('part_name'),
                defeito,
                now_iso,
            ),
        )
        # Save to main rnc_aq table
        cur.execute(
            """
            INSERT INTO bd_nacionais_rnc_aq
                (rnc_aq, bqr, data, modelo, fornecedor,
                 part_number, part_name, descricao, colaborador,
                 origem, modo_falha, qtd, marca)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rnc_number,
                detail.get('bqr'),
                detail.get('data') or now_iso,
                detail.get('modelo'),
                fornecedor,
                detail.get('part_number'),
                detail.get('part_name'),
                detail.get('descricao_problema'),
                detail.get('colaborador'),
                detail.get('origem'),
                detail.get('modo_falha'),
                detail.get('qtde'),
                detail.get('marca'),
            ),
        )
        # Update triagem table for this BQR
        cur.execute(
            """
            UPDATE bd_triagem_nacional
               SET triagem_nac = ?,
                   tipo        = 'RNC',
                   status      = 'Triado'
             WHERE UPPER(TRIM(bqr)) = UPPER(TRIM(?))
            """,
            (rnc_number, detail.get('bqr') or bqr),
        )
        conn.commit()
    finally:
        conn.close()

    return jsonify({'ok': True, 'rnc_aq': rnc_number})


@bp.get('/nacionais/controle/rnc-aq/rncs-by-pn')
@login_required
def nacionais_controle_rnc_aq_rncs_by_pn():
    """Return existing RNCs that share the part_number of the given BQR.
    Excludes RNCs where the BQR is already linked (BQR uniqueness)."""
    bqr = str(request.args.get('bqr') or '').strip()
    if not bqr:
        return jsonify({'ok': False, 'error': 'BQR não informado'}), 400

    detail = _get_bqr_detail_from_sqe(bqr)
    if not detail:
        return jsonify({'ok': False, 'error': f'BQR {bqr} não encontrado'}), 404

    part_number = str(detail.get('part_number') or '').strip().upper()
    qtd_bqr = int(detail.get('qtde') or 0)
    if not part_number:
        return jsonify({'ok': True, 'rncs': [], 'qtd_bqr': qtd_bqr})

    ensure_rnc_aq_registro_table()
    ensure_rnc_aq_table()

    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        rncs = _list_rnc_summaries_for_part_number(cur, part_number, exclude_bqr=bqr)
    finally:
        conn.close()

    return jsonify({'ok': True, 'rncs': rncs, 'qtd_bqr': qtd_bqr})


@bp.post('/nacionais/controle/rnc-aq/atualizar-rnc')
@login_required
def nacionais_controle_rnc_aq_atualizar():
    """Add an existing NBR BQR to an existing RNC, summing quantities."""
    payload = request.get_json(silent=True) or {}
    bqr = str(payload.get('bqr') or '').strip()
    rnc_aq = str(payload.get('rnc_aq') or '').strip()

    if not bqr:
        return jsonify({'ok': False, 'error': 'BQR não informado'}), 400
    if not rnc_aq:
        return jsonify({'ok': False, 'error': 'RNC não informada'}), 400

    detail = _get_bqr_detail_from_sqe(bqr)
    if not detail:
        return jsonify({'ok': False, 'error': f'BQR {bqr} não encontrado em id_ckd'}), 404

    fornecedor = _lookup_fornecedor(detail.get('part_number') or '')
    now_iso = brasilia_now().strftime('%Y-%m-%d')

    ensure_rnc_aq_table()
    ensure_rnc_aq_registro_table()

    conn = _get_nac_conn()
    try:
        cur = conn.cursor()

        # Enforce BQR uniqueness in bd_nacionais_rnc_aq
        cur.execute(
            "SELECT id FROM bd_nacionais_rnc_aq WHERE UPPER(TRIM(COALESCE(bqr,''))) = ?",
            (bqr.upper(),),
        )
        if cur.fetchone():
            return jsonify({'ok': False, 'error': f'BQR {bqr} já está vinculado a uma RNC'}), 409

        # Confirm RNC exists
        if not _ensure_rnc_registro_summary(cur, rnc_aq):
            return jsonify({'ok': False, 'error': f'RNC {rnc_aq} não encontrada'}), 404

        bqr_qtd = int(detail.get('qtde') or 0)

        # Insert BQR row into bd_nacionais_rnc_aq
        cur.execute(
            """
            INSERT INTO bd_nacionais_rnc_aq
                (rnc_aq, bqr, data, modelo, fornecedor,
                 part_number, part_name, descricao, colaborador,
                 origem, modo_falha, qtd, marca)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rnc_aq,
                detail.get('bqr'),
                detail.get('data') or now_iso,
                detail.get('modelo'),
                fornecedor,
                detail.get('part_number'),
                detail.get('part_name'),
                detail.get('descricao_problema'),
                detail.get('colaborador'),
                detail.get('origem'),
                detail.get('modo_falha'),
                bqr_qtd,
                detail.get('marca'),
            ),
        )

        # Add BQR quantity to the RNC total
        cur.execute(
            "UPDATE bd_nacionais_rnc_aq_registro SET qtd_total = COALESCE(qtd_total, 0) + ? WHERE rnc_aq = ?",
            (bqr_qtd, rnc_aq),
        )

        # Update triagem for this BQR
        cur.execute(
            """
            UPDATE bd_triagem_nacional
               SET triagem_nac = ?,
                   tipo        = 'RNC',
                   status      = 'Triado'
             WHERE UPPER(TRIM(bqr)) = UPPER(TRIM(?))
            """,
            (rnc_aq, bqr),
        )
        conn.commit()
    finally:
        conn.close()

    return jsonify({'ok': True, 'rnc_aq': rnc_aq})


@bp.get('/nacionais/controle/rnc-aq/export')
@login_required
def nacionais_controle_rnc_aq_export():
    ensure_rnc_aq_table()
    db_cols = [col for col, _label in _RNC_AQ_COLUMNS]
    labels = [label for _col, label in _RNC_AQ_COLUMNS]
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT {', '.join(db_cols)} FROM bd_nacionais_rnc_aq ORDER BY id ASC")
        rows = [dict(zip(db_cols, row)) for row in cur.fetchall()]
    finally:
        conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = 'RNC_AQ'
    ws.append(labels)
    for row in rows:
        ws.append([row.get(col) for col in db_cols])

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name='rnc_aq_nacionais.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@bp.post('/nacionais/controle/rnc-aq/import')
@login_required
def nacionais_controle_rnc_aq_import():
    if not _is_admin():
        abort(403)
    ensure_rnc_aq_table()
    if 'file' not in request.files:
        return jsonify({'ok': False, 'error': 'Arquivo não enviado'}), 400
    f = request.files['file']
    if not f or not f.filename:
        return jsonify({'ok': False, 'error': 'Arquivo inválido'}), 400

    try:
        wb = load_workbook(f, data_only=True)
    except Exception as exc:
        return jsonify({'ok': False, 'error': f'Falha ao ler XLSX: {exc}'}), 400

    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        raw_header = next(rows_iter)
    except StopIteration:
        return jsonify({'ok': False, 'error': 'Planilha vazia'}), 400

    # Map spreadsheet labels → db column names (case-insensitive)
    label_to_col = {label.strip().lower(): col for col, label in _RNC_AQ_COLUMNS}
    header = [str(h or '').strip() for h in raw_header]
    col_map = []  # list of db column names aligned with spreadsheet columns
    for h in header:
        col_map.append(label_to_col.get(h.lower(), None))

    valid_cols = [c for c in col_map if c]
    if not valid_cols:
        return jsonify({'ok': False, 'error': 'Cabeçalho não corresponde às colunas da tabela'}), 400

    inserted = 0
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        for values in rows_iter:
            row_dict = {}
            for idx, col_name in enumerate(col_map):
                if col_name and idx < len(values):
                    row_dict[col_name] = values[idx]
            if not any(v is not None and str(v).strip() for v in row_dict.values()):
                continue
            cols_sql = ', '.join(row_dict.keys())
            placeholders = ', '.join('?' for _ in row_dict)
            cur.execute(
                f"INSERT INTO bd_nacionais_rnc_aq ({cols_sql}) VALUES ({placeholders})",
                list(row_dict.values()),
            )
            inserted += 1
        conn.commit()
    finally:
        conn.close()

    return jsonify({'ok': True, 'inserted': inserted})


@bp.post('/nacionais/controle/rnc-aq/delete-all')
@login_required
def nacionais_controle_rnc_aq_delete_all():
    if not _is_admin():
        abort(403)
    ensure_rnc_aq_table()
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM bd_nacionais_rnc_aq")
        deleted = cur.rowcount
        conn.commit()
    finally:
        conn.close()
    return jsonify({'ok': True, 'deleted': deleted})


# ---------------------------------------------------------------------------
# Routes — Triagem
# ---------------------------------------------------------------------------

@bp.get('/nacionais/controle/triagem/bqr-list')
@login_required
def nacionais_controle_triagem_bqr_list():
    """Return all un-triaged BQRs (Aguardando) for the Abrir-RNC modal."""
    _sync_triagem_from_nbr()
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT t.bqr, t.part_number, t.part_name, t.qtd
              FROM bd_triagem_nacional t
             WHERE NOT EXISTS (
                 SELECT 1 FROM bd_nacionais_rnc_aq a
                  WHERE UPPER(TRIM(COALESCE(a.bqr,''))) = UPPER(TRIM(COALESCE(t.bqr,'')))
             )
             ORDER BY t.id DESC
            """
        )
        items = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()
    return jsonify({'ok': True, 'items': items})


@bp.route('/nacionais/controle/triagem')
@login_required
def nacionais_controle_triagem():
    _sync_triagem_from_nbr()
    return render_template(
        'nacionais/controle/triagem.html',
        system_name='nacionais',
    )


@bp.get('/nacionais/controle/triagem/data')
@login_required
def nacionais_controle_triagem_data():
    _sync_triagem_from_nbr()
    q = str(request.args.get('q') or '').strip()

    _T_COLS = ['bqr', 'data', 'part_number', 'part_name', 'descricao',
               'marca', 'modo_falha', 'colaborador', 'triagem_nac', 'tipo']
    conditions: list[str] = []
    params: list = []
    if q:
        like = f'%{q}%'
        conditions.append(
            '(' + ' OR '.join(f"COALESCE(t.{c},'') LIKE ?" for c in _T_COLS) + ')'
        )
        params.extend([like] * len(_T_COLS))

    where_sql = ('WHERE ' + ' AND '.join(conditions)) if conditions else ''
    conn = _get_nac_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT t.id, t.bqr, t.data, t.part_number, t.part_name, t.qtd,
                   t.descricao, t.marca, t.modo_falha, t.colaborador,
                   t.triagem_nac, t.tipo,
                   CASE
                                         WHEN NULLIF(TRIM(COALESCE(t.triagem_nac, '')), '') IS NOT NULL THEN 'Triado'
                                         WHEN EXISTS (
                                             SELECT 1 FROM bd_nacionais_rnc_aq a
                                              WHERE UPPER(TRIM(COALESCE(a.bqr,''))) = UPPER(TRIM(COALESCE(t.bqr,'')))
                                         ) THEN 'Triado'
                                         WHEN EXISTS (
                                             SELECT 1 FROM bd_nacionais_rnc_aq_registro r
                                              WHERE UPPER(TRIM(COALESCE(r.part_number, ''))) = UPPER(TRIM(COALESCE(t.part_number, '')))
                                         )
                                           OR EXISTS (
                                             SELECT 1 FROM bd_nacionais_rnc_aq a2
                                              WHERE UPPER(TRIM(COALESCE(a2.part_number, ''))) = UPPER(TRIM(COALESCE(t.part_number, '')))
                                         ) THEN 'RNC existente'
                                         ELSE COALESCE(NULLIF(TRIM(COALESCE(t.status, '')), ''), 'Aguardando')
                                     END AS status,
                                     CASE
                                         WHEN NULLIF(TRIM(COALESCE(t.triagem_nac, '')), '') IS NOT NULL THEN 1
                                         WHEN EXISTS (
                                             SELECT 1 FROM bd_nacionais_rnc_aq a
                                                WHERE UPPER(TRIM(COALESCE(a.bqr,''))) = UPPER(TRIM(COALESCE(t.bqr,'')))
                                         ) THEN 1
                                         ELSE 0
                                     END AS is_triaged,
                                     CASE
                                         WHEN EXISTS (
                                             SELECT 1 FROM bd_nacionais_rnc_aq_registro r
                                                                                                WHERE UPPER(TRIM(COALESCE(r.part_number, ''))) = UPPER(TRIM(COALESCE(t.part_number, '')))
                                                                                 )
                                                                                     OR EXISTS (
                                                                                         SELECT 1 FROM bd_nacionais_rnc_aq a2
                                                                                            WHERE UPPER(TRIM(COALESCE(a2.part_number, ''))) = UPPER(TRIM(COALESCE(t.part_number, '')))
                                         ) THEN 1
                                         ELSE 0
                                     END AS has_matching_rnc
              FROM bd_triagem_nacional t
             {where_sql}
             ORDER BY t.id DESC
            """,
            params,
        )
        rows = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()

    total = len(rows)
    start = 1 if total > 0 else 0
    end = total
    return jsonify({
        'ok': True, 'items': rows,
        'total': total, 'page': 1, 'total_pages': 1,
        'per_page': total, 'start': start, 'end': end,
    })
