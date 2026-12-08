"""Banco de Dados > Impacto Manufatura: melhorias.

Parte do pacote app.routes.banco_dados.impacto_manufatura (dividido do antigo impacto_manufatura.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
from .base import MASTER_TABLE, _normalize_header, _quote
from app.services.banco_dados.impacto_manufatura import melhorias as _servico

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


MANUAL_IMPROVEMENT_LIMIT = 60


_IMPROVEMENT_LIST_TABLES = ('bd_sqe_lm_melhoria', 'bd_sqe_lm_melhoria_arquivo')


def _list_improvement_bqrs(part_number: str, query: str = '') -> list[dict[str, str]]:
    return _servico._list_improvement_bqrs(
        part_number,
        query,
        _collect_improvement_bqrs=_collect_improvement_bqrs)


def _list_any_improvement_bqrs(query: str = '', limit: int = MANUAL_IMPROVEMENT_LIMIT) -> list[dict[str, str]]:
    """Seleção manual: qualquer melhoria das listas mestras SQE (ativa e arquivo), sem filtro de Part Number."""
    token = str(query or '').strip()
    if not token:
        return _collect_improvement_bqrs('1=1', [], '', limit)
    like = f'%{token}%'
    return _collect_improvement_bqrs(
        "(BQR LIKE ? OR part_number LIKE ? OR part_name LIKE ? OR BreakPoint LIKE ? "
        "OR status_melhoria LIKE ? OR Observacoes LIKE ? OR causa_raiz LIKE ?)",
        [like] * 7,
        '',
        limit,
    )


def _find_improvement_bqr(bqr: str) -> dict[str, str] | None:
    return _servico._find_improvement_bqr(bqr, _collect_improvement_bqrs=_collect_improvement_bqrs)


def _resolve_improvement_bqr(
    bqr: str,
    part_number: str,
    *,
    manual: bool = False,
    current_bqr: str = '',
) -> tuple[dict[str, str] | None, bool]:
    return _servico._resolve_improvement_bqr(
        bqr,
        part_number,
        manual=manual,
        current_bqr=current_bqr,
        _find_improvement_bqr=_find_improvement_bqr,
        _list_improvement_bqrs=_list_improvement_bqrs)


def _collect_improvement_bqrs(
    where_sql: str,
    where_params: list[str],
    query: str = '',
    limit: int | None = None,
) -> list[dict[str, str]]:
    conn = _pkg.get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        existing_tables = {str(row[0] or '') for row in cur.fetchall()}
        items_by_bqr: dict[str, dict[str, str]] = {}
        sql_limit = f' LIMIT {int(limit) * 3}' if limit else ''
        for table_name in _IMPROVEMENT_LIST_TABLES:
            if table_name not in existing_tables:
                continue
            cur.execute(
                f'''
                SELECT
                    TRIM(COALESCE(BQR, '')) AS bqr,
                    TRIM(COALESCE(part_number, '')) AS part_number,
                    TRIM(COALESCE(part_name, '')) AS part_name,
                    TRIM(COALESCE(status_melhoria, '')) AS status_melhoria,
                    TRIM(COALESCE(BreakPoint, '')) AS bp,
                    TRIM(COALESCE(Observacoes, '')) AS observacoes,
                    TRIM(COALESCE(causa_raiz, '')) AS causa_raiz
                FROM {_quote(table_name)}
                WHERE {where_sql}
                  AND TRIM(COALESCE(BQR, '')) <> ''
                ORDER BY row_ID DESC{sql_limit}
                ''',
                list(where_params),
            )
            for row in cur.fetchall():
                bqr = str(row['bqr'] or '').strip()
                key = bqr.upper()
                if not key or key in items_by_bqr:
                    continue
                items_by_bqr[key] = {
                    'bqr': bqr,
                    'part_number': str(row['part_number'] or '').strip(),
                    'part_name': str(row['part_name'] or '').strip(),
                    'status_melhoria': str(row['status_melhoria'] or '').strip(),
                    'bp': str(row['bp'] or '').strip(),
                    'descricao_problema': '',
                    '_fallback_description': (
                        str(row['observacoes'] or '').strip()
                        or str(row['causa_raiz'] or '').strip()
                    ),
                }

        if items_by_bqr:
            bqr_keys = list(items_by_bqr)
            for table_name in ('id_ckd', 'id_ckd_arquivo'):
                if table_name not in existing_tables:
                    continue
                for start in range(0, len(bqr_keys), 500):
                    batch = bqr_keys[start:start + 500]
                    placeholders = ', '.join('?' for _ in batch)
                    cur.execute(
                        f'''
                        SELECT
                            UPPER(TRIM(COALESCE(bqr, ''))) AS bqr_key,
                            TRIM(COALESCE(part_name, '')) AS part_name,
                            TRIM(COALESCE(descricao_problema, '')) AS descricao_problema
                        FROM {_quote(table_name)}
                        WHERE UPPER(TRIM(COALESCE(bqr, ''))) IN ({placeholders})
                        ''',
                        batch,
                    )
                    for detail in cur.fetchall():
                        item = items_by_bqr.get(str(detail['bqr_key'] or '').strip().upper())
                        if not item:
                            continue
                        if not item['part_name']:
                            item['part_name'] = str(detail['part_name'] or '').strip()
                        if not item['descricao_problema']:
                            item['descricao_problema'] = str(detail['descricao_problema'] or '').strip()

        items = []
        query_token = str(query or '').strip().casefold()
        for item in items_by_bqr.values():
            fallback_description = item.pop('_fallback_description', '')
            item['descricao_problema'] = item['descricao_problema'] or fallback_description
            searchable = ' '.join([
                item['bqr'],
                item['part_number'],
                item['part_name'],
                item['descricao_problema'],
                item['status_melhoria'],
                item['bp'],
            ]).casefold()
            if query_token and query_token not in searchable:
                continue
            items.append(item)
        items.sort(key=lambda item: item['bqr'].casefold(), reverse=True)
        return items[:limit] if limit else items
    finally:
        conn.close()


def _improvement_status_map(bqr_keys: list[str]) -> dict[str, dict[str, str]]:
    normalized_keys = sorted({str(value or '').strip().upper() for value in bqr_keys if str(value or '').strip()})
    if not normalized_keys:
        return {}

    conn = _pkg.get_conn('sqe')
    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
        existing_tables = {str(row[0] or '') for row in cur.fetchall()}
        result: dict[str, dict[str, str]] = {}
        for table_name in ('bd_sqe_lm_melhoria', 'bd_sqe_lm_melhoria_arquivo'):
            if table_name not in existing_tables:
                continue
            for start in range(0, len(normalized_keys), 500):
                batch = normalized_keys[start:start + 500]
                placeholders = ', '.join('?' for _ in batch)
                cur.execute(
                    f'''
                    SELECT
                        UPPER(TRIM(COALESCE(BQR, ''))) AS bqr_key,
                        TRIM(COALESCE(status_melhoria, '')) AS status_melhoria,
                        TRIM(COALESCE(BreakPoint, '')) AS bp
                    FROM {_quote(table_name)}
                    WHERE UPPER(TRIM(COALESCE(BQR, ''))) IN ({placeholders})
                    ORDER BY row_ID DESC
                    ''',
                    batch,
                )
                for row in cur.fetchall():
                    key = str(row['bqr_key'] or '').strip().upper()
                    if not key or key in result:
                        continue
                    result[key] = {
                        'status_melhoria': str(row['status_melhoria'] or '').strip(),
                        'bp': str(row['bp'] or '').strip(),
                    }
        return result
    finally:
        conn.close()


def sync_impacto_master_improvements() -> int:
    _pkg.ensure_impacto_tables()
    conn = _pkg._connect()
    try:
        cur = conn.cursor()
        cur.execute(
            f'''
            SELECT rowid, {_quote("BQR")}, {_quote("status_melhoria")}, {_quote("BP")}
            FROM {_quote(MASTER_TABLE)}
            '''
        )
        rows = cur.fetchall()
        status_map = _improvement_status_map([row['BQR'] for row in rows])
        updates = []
        for row in rows:
            bqr_key = str(row['BQR'] or '').strip().upper()
            normalized_bqr = _normalize_header(row['BQR'])
            if normalized_bqr == 'liberacaoqa':
                expected_status = 'Liberação c/ Critério'
                current_status = str(row['Status Melhoria'] or '').strip()
                current_bp = str(row['BP'] or '').strip()
                if current_status != expected_status or current_bp:
                    updates.append((expected_status, '', int(row['rowid'])))
                continue
            if normalized_bqr in {'improcedente', 'outroresponsavel', 'falhapontual'}:
                continue
            dynamic = status_map.get(bqr_key, {})
            status = str(dynamic.get('status_melhoria') or '')
            bp = str(dynamic.get('bp') or '')
            if status == str(row['Status Melhoria'] or '') and bp == str(row['BP'] or ''):
                continue
            updates.append((status, bp, int(row['rowid'])))
        if updates:
            cur.executemany(
                f'''
                UPDATE {_quote(MASTER_TABLE)}
                SET {_quote("status_melhoria")}=?, {_quote("BP")}=?
                WHERE rowid=?
                ''',
                updates,
            )
            conn.commit()
        return len(updates)
    finally:
        conn.close()
