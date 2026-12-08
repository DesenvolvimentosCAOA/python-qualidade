"""Regras de negocio de banco_dados > impacto_manufatura > consultas (sem HTTP).

Usado pelas rotas em app/routes/banco_dados/impacto_manufatura/consultas.py; pode ser testado sem Flask."""
from __future__ import annotations

import re
from typing import Any
import sqlite3


def _parse_duration_seconds(value: Any) -> int:
    text = str(value or '').strip()
    if not text:
        return 0
    compact = text.replace(',', '.')
    if re.fullmatch(r'\d+(?:\.\d+)?', compact):
        return int(round(float(compact) * 3600))
    parts = [part.strip() for part in text.split(':')]
    if len(parts) in {2, 3} and all(re.fullmatch(r'\d+(?:[.,]\d+)?', part or '') for part in parts):
        hours = int(float(parts[0].replace(',', '.')))
        minutes = int(float(parts[1].replace(',', '.')))
        seconds = int(float(parts[2].replace(',', '.'))) if len(parts) == 3 else 0
        return max(0, hours * 3600 + minutes * 60 + seconds)
    hours_match = re.search(r'(\d+(?:[.,]\d+)?)\s*h', text, flags=re.IGNORECASE)
    minutes_match = re.search(r'(\d+(?:[.,]\d+)?)\s*m', text, flags=re.IGNORECASE)
    total = 0
    if hours_match:
        total += int(round(float(hours_match.group(1).replace(',', '.')) * 3600))
    if minutes_match:
        total += int(round(float(minutes_match.group(1).replace(',', '.')) * 60))
    return total


def _format_duration_hhhmmss(total_seconds: int) -> str:
    seconds = max(0, int(total_seconds or 0))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f'{hours:03d}:{minutes:02d}:{seconds:02d}'


def _safe_job_image_url(value: Any) -> str:
    url = str(value or '').strip()
    if url.lower() in {'', '-', 'none', 'null'}:
        return ''
    if url.startswith(('https://', 'http://', '/static/')):
        return url
    return ''


def _job_catalog_cte(
    cur: sqlite3.Cursor,
    selected_versions: list[str],
    include_nc: bool = False, *, IMPACTO_JOB_TABLE_PREFIXES, IMPACTO_NC_JOB_SOURCES, _quote) -> tuple[str, list[str]]:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    available_tables = [str(row[0] or '') for row in cur.fetchall()]
    selects = []
    params = []
    for version in selected_versions:
        prefix = IMPACTO_JOB_TABLE_PREFIXES[version]
        matching_tables = sorted(
            table_name
            for table_name in available_tables
            if table_name.lower().startswith(prefix)
        )
        for table_name in matching_tables:
            selects.append(
                f'''
                SELECT
                    ? AS family_version,
                    TRIM(COALESCE(part_number, '')) AS part_number,
                    TRIM(COALESCE(part_name, '')) AS part_name,
                    TRIM(COALESCE(part_name_eng, '')) AS part_name_eng,
                    TRIM(COALESCE(versao, '')) AS job_version,
                    CASE
                        WHEN LOWER(TRIM(COALESCE(imagem_url, ''))) IN ('', '-', 'none', 'null')
                        THEN ''
                        ELSE TRIM(imagem_url)
                    END AS image_url
                FROM {_quote(table_name)}
                '''
            )
            params.append(version)

        nc_table, nc_car = IMPACTO_NC_JOB_SOURCES.get(version, ('', ''))
        if include_nc and nc_table in available_tables:
            selects.append(
                f'''
                SELECT
                    ? AS family_version,
                    TRIM(COALESCE(part_number, '')) AS part_number,
                    TRIM(COALESCE(part_name, '')) AS part_name,
                    TRIM(COALESCE(part_name_eng, '')) AS part_name_eng,
                    TRIM(COALESCE(versao, '')) AS job_version,
                    CASE
                        WHEN LOWER(TRIM(COALESCE(imagem_url, ''))) IN ('', '-', 'none', 'null')
                        THEN ''
                        ELSE TRIM(imagem_url)
                    END AS image_url
                FROM {_quote(nc_table)}
                WHERE LOWER(TRIM(COALESCE(carro, ''))) = ?
                   OR UPPER(TRIM(COALESCE(versao, ''))) LIKE ?
                '''
            )
            params.extend([version, nc_car, f'{version}%'])

    if not selects:
        selects.append(
            """
            SELECT '' AS family_version, '' AS part_number, '' AS part_name,
                   '' AS part_name_eng, '' AS job_version, '' AS image_url
            WHERE 0
            """
        )

    cte = (
        'WITH job_rows AS (' + ' UNION ALL '.join(selects) + '''),
        job_parts AS (
            SELECT
                family_version AS version,
                MAX(part_number) AS part_number,
                COALESCE(
                    MAX(NULLIF(part_name, '')),
                    MAX(NULLIF(part_name_eng, '')),
                    ''
                ) AS part_name,
                MAX(NULLIF(part_name_eng, '')) AS part_name_eng,
                COALESCE(MAX(NULLIF(image_url, '')), '') AS image_url,
                COALESCE(GROUP_CONCAT(DISTINCT NULLIF(job_version, '')), '') AS job_versions
            FROM job_rows
            WHERE part_number <> ''
            GROUP BY family_version, UPPER(part_number)
        )
        '''
    )
    return cte, params
