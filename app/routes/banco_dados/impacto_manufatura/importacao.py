"""Banco de Dados > Impacto Manufatura: importacao.

Parte do pacote app.routes.banco_dados.impacto_manufatura (dividido do antigo impacto_manufatura.py; URLs e nomes de endpoint inalterados).
"""
from __future__ import annotations

import sys
from app.turnos import turno_from_datetime_text
from openpyxl import load_workbook
from .base import MASTER_COLUMNS, MASTER_DISPOSITIONS, MASTER_EDITABLE_COLUMNS, MASTER_RESPONSIBLE_BUILDINGS, MASTER_TABLE, PARADAS_COLUMNS, PARADAS_TABLE, PARADAS_VALIDATION_COLUMNS, SOURCE_DEDUPE_COLUMN, SOURCE_DEFS, _cell_value, _normalize_header, _normalize_impacto_date_value, _quote, _source_def
from .melhorias import _resolve_improvement_bqr
from .schema import _backfill_unmapped_paint_master, _ensure_paradas_dedupe, _paradas_dedupe_key, _reconcile_fai_paint_master, _source_dedupe_key, _sync_master_row
from app.services.banco_dados.impacto_manufatura import importacao as _servico

_pkg = sys.modules[__package__]   # nomes substituíveis em testes são lidos daqui, em tempo de chamada


def _find_source_header(workbook, source: dict):
    return _servico._find_source_header(workbook, source, _normalize_header=_normalize_header)


def _load_workbook_rows(file_storage, source: dict) -> list[dict[str, str]]:
    return _servico._load_workbook_rows(
        file_storage,
        source,
        _cell_value=_cell_value,
        _find_source_header=_find_source_header,
        _normalize_header=_normalize_header,
        _normalize_impacto_date_value=_normalize_impacto_date_value)


def _import_source(source_key: str, file_storage) -> dict[str, int]:
    source = _source_def(source_key)
    rows = _load_workbook_rows(file_storage, source)
    conn = _pkg._connect()
    inserted = 0
    updated = 0
    skipped = 0
    master_created = 0
    try:
        cur = conn.cursor()
        table_name = source['table']
        columns = source['columns']
        seen_dedupe_keys: set[str] = set()
        for payload in rows:
            dedupe_key = _source_dedupe_key(source, payload)
            if dedupe_key in seen_dedupe_keys:
                skipped += 1
                continue
            seen_dedupe_keys.add(dedupe_key)
            if 'ID' in columns:
                source_id = payload['ID']
                cur.execute(
                    f'SELECT rowid, {_quote("ID")} FROM {_quote(table_name)} '
                    f'WHERE {_quote(SOURCE_DEDUPE_COLUMN)}=? LIMIT 1',
                    (dedupe_key,),
                )
                duplicate_row = cur.fetchone()
                if duplicate_row and str(duplicate_row['ID'] or '') != str(source_id or ''):
                    skipped += 1
                    continue
                cur.execute(f'SELECT * FROM {_quote(table_name)} WHERE "ID"=?', (source_id,))
                existing_row = cur.fetchone()
                if existing_row:
                    unchanged = all(_cell_value(existing_row[column]) == payload[column] for column in columns)
                    if unchanged:
                        skipped += 1
                    else:
                        update_columns = [column for column in columns if column != 'ID']
                        cur.execute(
                            f'UPDATE {_quote(table_name)} SET '
                            f'{", ".join(f"{_quote(column)}=?" for column in update_columns)}, '
                            f'{_quote(SOURCE_DEDUPE_COLUMN)}=? WHERE "ID"=?',
                            [payload[column] for column in update_columns] + [dedupe_key, source_id],
                        )
                        updated += 1
                else:
                    insert_columns = [*columns, SOURCE_DEDUPE_COLUMN]
                    cur.execute(
                        f'INSERT INTO {_quote(table_name)} ({", ".join(_quote(column) for column in insert_columns)}) '
                        f'VALUES ({", ".join("?" for _ in insert_columns)})',
                        [payload[column] for column in columns] + [dedupe_key],
                    )
                    inserted += 1
            else:
                cur.execute(
                    f'SELECT rowid FROM {_quote(table_name)} '
                    f'WHERE {_quote(SOURCE_DEDUPE_COLUMN)}=? LIMIT 1',
                    (dedupe_key,),
                )
                existing_row = cur.fetchone()
                if existing_row:
                    source_row_id = int(existing_row[0])
                    skipped += 1
                else:
                    insert_columns = [*columns, SOURCE_DEDUPE_COLUMN]
                    cur.execute(
                        f'INSERT INTO {_quote(table_name)} ({", ".join(_quote(column) for column in insert_columns)}) '
                        f'VALUES ({", ".join("?" for _ in insert_columns)})',
                        [payload[column] for column in columns] + [dedupe_key],
                    )
                    source_row_id = int(cur.lastrowid)
                    inserted += 1
                source_id = f'ROW:{source_row_id}'
            _master_row_id, created = _sync_master_row(cur, source, source_id, payload)
            master_created += int(created)
        if source['label'] in {'FAI', 'Paint'}:
            _reconcile_fai_paint_master(cur)
            if source['label'] == 'FAI':
                _backfill_unmapped_paint_master(cur)
        conn.commit()
        return {
            'inserted': inserted,
            'updated': updated,
            'skipped': skipped,
            'processed': len(rows),
            'master_created': master_created,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _table_counts() -> dict[str, int]:
    conn = _pkg._connect()
    try:
        cur = conn.cursor()
        result = {}
        for key, source in SOURCE_DEFS.items():
            cur.execute(f'SELECT COUNT(1) FROM {_quote(source["table"])}')
            result[key] = int(cur.fetchone()[0] or 0)
        cur.execute(f'SELECT COUNT(1) FROM {_quote(MASTER_TABLE)}')
        result['master'] = int(cur.fetchone()[0] or 0)
        return result
    finally:
        conn.close()


def _resolve_table(table_key: str) -> tuple[str, list[str], list[str]]:
    return _servico._resolve_table(
        table_key,
        MASTER_COLUMNS=MASTER_COLUMNS,
        MASTER_EDITABLE_COLUMNS=MASTER_EDITABLE_COLUMNS,
        MASTER_TABLE=MASTER_TABLE,
        _source_def=_source_def)


def _paradas_payload(payload: dict | None) -> dict[str, str]:
    return _servico._paradas_payload(
        payload,
        PARADAS_COLUMNS=PARADAS_COLUMNS,
        _cell_value=_cell_value,
        _normalize_impacto_date_value=_normalize_impacto_date_value)


def _apply_improvement_classification(
    updates: dict[str, str],
    payload: dict | None,
    *,
    part_column: str,
    part_name_column: str,
    status_column: str,
    current_bqr: str = '',
) -> tuple[dict[str, str], str | None]:
    classification = _normalize_header((payload or {}).get('classification'))
    if not classification:
        return updates, None

    classification = {
        'melhoria': 'melhoria',
        'improcedente': 'improcedente',
        'outroresponsavel': 'outro_responsavel',
        'falhapontual': 'falha_pontual',
        'liberacaoqa': 'liberacao_qa',
    }.get(classification, '')
    if classification not in MASTER_DISPOSITIONS:
        return updates, 'Classifica\u00e7\u00e3o inv\u00e1lida.'

    if classification == 'improcedente':
        updates['BQR'] = 'Improcedente'
        updates[status_column] = 'Improcedente'
        updates['BP'] = ''
    elif classification == 'falha_pontual':
        updates['BQR'] = 'Falha Pontual'
        updates[status_column] = 'Sem Tratativa'
        updates['BP'] = ''
    elif classification == 'liberacao_qa':
        updates['BQR'] = 'Liberação (QA)'
        updates[status_column] = 'Liberação c/ Critério'
        updates['BP'] = ''
    elif classification == 'outro_responsavel':
        building_token = _normalize_header((payload or {}).get('responsible_building'))
        building = next(
            (item for item in MASTER_RESPONSIBLE_BUILDINGS if _normalize_header(item) == building_token),
            '',
        )
        if not building:
            return updates, 'Selecione um pr\u00e9dio respons\u00e1vel v\u00e1lido.'
        updates['BQR'] = 'Outro Respons\u00e1vel'
        updates[status_column] = 'Problema Processo'
        updates['BP'] = building
    elif not updates.get('BQR'):
        return updates, 'Selecione o BQR de melhoria.'

    if 'BQR' in updates and classification not in {
        'improcedente', 'outro_responsavel', 'falha_pontual', 'liberacao_qa',
    }:
        if not updates['BQR']:
            updates[status_column] = ''
            updates['BP'] = ''
        else:
            manual = _truthy((payload or {}).get('manual_bqr'))
            selected_bqr, is_manual = _resolve_improvement_bqr(
                updates['BQR'], updates.get(part_column, ''), manual=manual, current_bqr=current_bqr,
            )
            if not selected_bqr:
                if manual:
                    return updates, 'O BQR selecionado n\u00e3o est\u00e1 nas listas de melhoria.'
                return updates, 'O BQR selecionado n\u00e3o corresponde ao Part Number informado.'
            if is_manual:
                # Melhoria escolhida manualmente: mantém o Part Number do registro; só preenche se vazio.
                updates[part_column] = updates.get(part_column) or selected_bqr.get('part_number', '')
                updates[part_name_column] = updates.get(part_name_column) or selected_bqr.get('part_name', '')
            else:
                updates[part_column] = selected_bqr.get('part_number') or updates.get(part_column, '')
                updates[part_name_column] = selected_bqr.get('part_name') or updates.get(part_name_column, '')
            updates['BQR'] = selected_bqr['bqr']
            updates[status_column] = selected_bqr['status_melhoria']
            updates['BP'] = selected_bqr['bp']
    return updates, None


def _truthy(value) -> bool:
    return str(value or '').strip().lower() in {'1', 'true', 'yes', 'sim', 'on'}


def _stored_bqr(table_name: str, row_id: int) -> str:
    conn = _pkg._connect()
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT {_quote("BQR")} FROM {_quote(table_name)} WHERE rowid=?', (row_id,))
        row = cur.fetchone()
        return str(row[0] or '').strip() if row else ''
    finally:
        conn.close()


def _load_paradas_workbook_rows(file_storage) -> list[dict[str, str]]:
    filename = str(getattr(file_storage, 'filename', '') or '').lower()
    if not filename.endswith(('.xlsx', '.xlsm')):
        raise ValueError('Envie um arquivo Excel .xlsx ou .xlsm.')
    workbook = load_workbook(file_storage, data_only=True, read_only=True)
    worksheet = workbook.active
    rows = worksheet.iter_rows(values_only=True)
    try:
        raw_headers = next(rows)
    except StopIteration as exc:
        raise ValueError('A planilha est\u00e1 vazia.') from exc

    header_map = {_normalize_header(value): index for index, value in enumerate(raw_headers) if _normalize_header(value)}
    missing = [
        column for column in PARADAS_COLUMNS
        if column not in PARADAS_VALIDATION_COLUMNS
        and _normalize_header(column) not in header_map
    ]
    if missing:
        raise ValueError('Colunas ausentes: ' + ', '.join(missing))

    parsed_rows = []
    for values in rows:
        if not any(value not in (None, '') for value in values):
            continue
        payload = {}
        for column in PARADAS_COLUMNS:
            index = header_map.get(_normalize_header(column))
            payload[column] = _cell_value(values[index] if index is not None and index < len(values) else None)
        parsed_rows.append(_paradas_payload(payload))
    if not parsed_rows:
        raise ValueError('A planilha n\u00e3o possui linhas de dados.')
    return parsed_rows


def _import_paradas(file_storage) -> dict[str, int]:
    rows = _load_paradas_workbook_rows(file_storage)
    conn = _pkg._connect()
    inserted = 0
    skipped = 0
    try:
        cur = conn.cursor()
        _ensure_paradas_dedupe(cur)
        seen_dedupe_keys: set[str] = set()
        for payload in rows:
            dedupe_key = _paradas_dedupe_key(payload)
            if dedupe_key in seen_dedupe_keys:
                skipped += 1
                continue
            seen_dedupe_keys.add(dedupe_key)
            cur.execute(
                f'SELECT rowid FROM {_quote(PARADAS_TABLE)} '
                f'WHERE {_quote(SOURCE_DEDUPE_COLUMN)}=? LIMIT 1',
                (dedupe_key,),
            )
            if cur.fetchone():
                skipped += 1
                continue
            cur.execute(
                f'INSERT INTO {_quote(PARADAS_TABLE)} '
                f'({", ".join(_quote(column) for column in PARADAS_COLUMNS)}, {_quote(SOURCE_DEDUPE_COLUMN)}) '
                f'VALUES ({", ".join("?" for _ in PARADAS_COLUMNS)}, ?)',
                [payload[column] for column in PARADAS_COLUMNS] + [dedupe_key],
            )
            inserted += 1
        conn.commit()
        return {'inserted': inserted, 'skipped': skipped, 'processed': len(rows)}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
