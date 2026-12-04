from __future__ import annotations

import json
import hashlib
import math
import os
import re
import sqlite3
import threading
import unicodedata
from calendar import monthrange
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from flask import jsonify, render_template, request, session

from app.dms_status import normalize_dms_status

from . import bp, login_required


VESSEL_API_KEY_ENV = 'VESSELFINDER_AIS_API_KEY'
CONTAINER_API_KEY_ENV = 'VESSELFINDER_CONTAINER_API_KEY'
CONTAINER_PATTERN = re.compile(r'^[A-Z]{4}\d{7}$')
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SQE_DB_PATH = os.path.join(PROJECT_ROOT, 'dbfiles', 'sqe', 'app.db')
BANCO_DADOS_DB_PATH = os.path.join(PROJECT_ROOT, 'dbfiles', 'banco_dados', 'app.db')
CORE_DB_PATH = os.path.join(PROJECT_ROOT, 'dbfiles', 'core', 'app.db')
DETECTION_HISTORY_LOCK = threading.Lock()
DETECTION_HISTORY_CACHE: dict[str, object] = {'signature': None, 'records': []}
DETECTION_FACTOR_LABELS = {
    'part_number': 'Part Number',
}


def _fetch_json(url: str) -> tuple[int, object]:
    api_request = Request(url, headers={'Accept': 'application/json', 'User-Agent': 'QAPP/1.0'})
    try:
        with urlopen(api_request, timeout=15) as response:
            return int(response.status or 200), json.loads(response.read().decode('utf-8'))
    except HTTPError as exc:
        body = exc.read().decode('utf-8', errors='replace')
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = {'error': body or str(exc)}
        return int(exc.code or 500), payload
    except (URLError, TimeoutError) as exc:
        raise RuntimeError('O provedor maritimo nao respondeu dentro do tempo esperado.') from exc


def _number(value, default=0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _timestamp_from_epoch(value) -> str:
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return ''


def _normalize_detection_text(value) -> str:
    raw = str(value or '').strip().upper()
    if not raw:
        return ''
    ascii_text = unicodedata.normalize('NFKD', raw).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9]+', ' ', ascii_text)).strip()


def _normalize_detection_part_number(value) -> str:
    raw = str(value or '').strip().upper()
    if not raw:
        return ''
    ascii_text = unicodedata.normalize('NFKD', raw).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'\s+', ' ', ascii_text).strip()


def _parse_detection_date(value) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = str(value or '').strip()
    if not raw:
        return None
    match = re.match(r'^\s*(\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4})', raw)
    if not match:
        return None
    candidate = match.group(1).replace('.', '/')
    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%Y/%m/%d'):
        try:
            return datetime.strptime(candidate, fmt).date()
        except ValueError:
            continue
    return None


def _format_detection_date(value) -> str:
    parsed = _parse_detection_date(value)
    return parsed.strftime('%d/%m/%Y') if parsed else str(value or '').strip()


def _safe_detection_number(value, default=0.0) -> float:
    try:
        return float(str(value or '').strip().replace(',', '.'))
    except (TypeError, ValueError):
        return float(default)


def _detection_table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND lower(name)=lower(?) LIMIT 1",
        (table_name,),
    ).fetchone() is not None


def _load_detection_improvement_map(conn: sqlite3.Connection) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for table_name in ('bd_sqe_lm_melhoria_arquivo', 'bd_sqe_lm_melhoria'):
        if not _detection_table_exists(conn, table_name):
            continue
        rows = conn.execute(
            f'''
            SELECT
                COALESCE("BQR", '') AS bqr,
                COALESCE("Causa Raiz", '') AS causa_raiz,
                COALESCE("Acoes Contencao", '') AS acoes_contencao,
                COALESCE("Acoes Definitivas", '') AS acoes_definitivas,
                COALESCE("Status Melhoria", '') AS status_melhoria,
                COALESCE("BreakPoint", '') AS breakpoint
            FROM "{table_name}"
            WHERE TRIM(COALESCE("BQR", '')) <> ''
            '''
        ).fetchall()
        for row in rows:
            key = _normalize_detection_text(row['bqr'])
            if not key:
                continue
            result[key] = {
                'causa_raiz': str(row['causa_raiz'] or '').strip(),
                'acoes_contencao': str(row['acoes_contencao'] or '').strip(),
                'acoes_definitivas': str(row['acoes_definitivas'] or '').strip(),
                'status_melhoria': str(row['status_melhoria'] or '').strip(),
                'breakpoint': str(row['breakpoint'] or '').strip(),
            }
    return result


def _prepare_detection_record(record: dict) -> dict:
    record['bqr'] = str(record.get('bqr') or '').strip()
    record['data'] = _format_detection_date(record.get('data'))
    record['qtde'] = max(0.0, _safe_detection_number(record.get('qtde'), 1))
    raw_unit_cost = record.get('custo_unitario')
    record['custo_unitario'] = (
        max(0.0, _safe_detection_number(raw_unit_cost))
        if raw_unit_cost not in (None, '') else None
    )
    searchable_fields = (
        'bqr', 'marca', 'modelo', 'part_number', 'part_name', 'lote', 'modo_falha',
        'descricao_problema', 'causa_raiz', 'estacao', 'processo',
    )
    record['_norm'] = {
        field: _normalize_detection_text(record.get(field))
        for field in searchable_fields
    }
    record['_part_number_key'] = _normalize_detection_part_number(record.get('part_number'))
    record['_date'] = _parse_detection_date(record.get('data'))
    return record


def _load_sqe_detection_records() -> list[dict]:
    if not os.path.exists(SQE_DB_PATH):
        return []
    conn = sqlite3.connect(SQE_DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        improvement_map = _load_detection_improvement_map(conn)
        records: list[dict] = []
        for table_name, source in (
            ('id_ckd', 'SQE atual'),
            ('id_ckd_arquivo', 'SQE legado'),
        ):
            if not _detection_table_exists(conn, table_name):
                continue
            rows = conn.execute(
                f'''
                SELECT
                    id,
                    COALESCE(bqr, '') AS bqr,
                    COALESCE(data, '') AS data,
                    COALESCE(marca, '') AS marca,
                    COALESCE(modelo, '') AS modelo,
                    COALESCE(part_number, '') AS part_number,
                    COALESCE(part_name, '') AS part_name,
                    COALESCE(qtde, 0) AS qtde,
                    COALESCE(lote, '') AS lote,
                    COALESCE(modo_falha, '') AS modo_falha,
                    COALESCE(descricao_problema, '') AS descricao_problema,
                    COALESCE(local_problema, '') AS estacao,
                    COALESCE(predio, origem, '') AS processo,
                    COALESCE(contencao, '') AS contencao,
                    COALESCE(reparo, '') AS reparo,
                    COALESCE(status_registro, '') AS status_registro
                FROM "{table_name}"
                WHERE UPPER(TRIM(COALESCE(status_registro, ''))) <> 'CANCELADO'
                '''
            ).fetchall()
            for row in rows:
                bqr_key = _normalize_detection_text(row['bqr'])
                improvement = improvement_map.get(bqr_key, {})
                records.append(_prepare_detection_record({
                    'source': source,
                    'source_id': row['id'],
                    'bqr': row['bqr'],
                    'data': row['data'],
                    'marca': row['marca'],
                    'modelo': row['modelo'],
                    'part_number': row['part_number'],
                    'part_name': row['part_name'],
                    'qtde': row['qtde'],
                    'lote': row['lote'],
                    'modo_falha': row['modo_falha'],
                    'descricao_problema': row['descricao_problema'],
                    'estacao': row['estacao'],
                    'processo': row['processo'],
                    'causa_raiz': improvement.get('causa_raiz', ''),
                    'acoes_contencao': improvement.get('acoes_contencao') or row['contencao'],
                    'acoes_definitivas': improvement.get('acoes_definitivas', ''),
                    'reparo': row['reparo'],
                    'status_melhoria': improvement.get('status_melhoria', ''),
                    'breakpoint': improvement.get('breakpoint', ''),
                }))
        return records
    finally:
        conn.close()


def _load_manufacturing_detection_records() -> list[dict]:
    if not os.path.exists(BANCO_DADOS_DB_PATH):
        return []
    conn = sqlite3.connect(BANCO_DADOS_DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        records: list[dict] = []
        if _detection_table_exists(conn, 'BD_Impacto_Master'):
            rows = conn.execute(
                '''
                SELECT
                    rowid AS source_id,
                    COALESCE("BQR", '') AS bqr,
                    COALESCE("Data", '') AS data,
                    COALESCE("Origem", '') AS origem,
                    COALESCE("Modelo", '') AS modelo,
                    COALESCE("Versão", '') AS versao,
                    COALESCE("Part Number", '') AS part_number,
                    COALESCE("Part Name", "Peça", '') AS part_name,
                    COALESCE("Problema", '') AS descricao_problema,
                    COALESCE("Estação", '') AS estacao,
                    COALESCE("Barreira", '') AS barreira,
                    COALESCE("Status Melhoria", '') AS status_melhoria,
                    COALESCE("BP", '') AS breakpoint
                FROM "BD_Impacto_Master"
                '''
            ).fetchall()
            for row in rows:
                records.append(_prepare_detection_record({
                    'source': 'Impacto Manufatura',
                    'source_id': row['source_id'],
                    'bqr': row['bqr'],
                    'data': row['data'],
                    'marca': '',
                    'modelo': row['versao'] or row['modelo'],
                    'part_number': row['part_number'],
                    'part_name': row['part_name'],
                    'qtde': 1,
                    'lote': '',
                    'modo_falha': row['descricao_problema'],
                    'descricao_problema': row['descricao_problema'],
                    'estacao': row['estacao'],
                    'processo': row['origem'] or row['barreira'],
                    'causa_raiz': '',
                    'acoes_contencao': '',
                    'acoes_definitivas': '',
                    'status_melhoria': row['status_melhoria'],
                    'breakpoint': row['breakpoint'],
                }))
        if _detection_table_exists(conn, 'bd_impacto_paradas_linha'):
            rows = conn.execute(
                '''
                SELECT
                    rowid AS source_id,
                    COALESCE("BQR", '') AS bqr,
                    COALESCE("Data", '') AS data,
                    COALESCE("Modelo", '') AS modelo,
                    COALESCE("Part_Number", '') AS part_number,
                    COALESCE("Part_Name", '') AS part_name,
                    COALESCE("Descricao", '') AS descricao_problema,
                    COALESCE("Estacao", '') AS estacao,
                    COALESCE("Linha", '') AS linha,
                    COALESCE("Status_Melhoria", '') AS status_melhoria,
                    COALESCE("BP", '') AS breakpoint
                FROM "bd_impacto_paradas_linha"
                '''
            ).fetchall()
            for row in rows:
                records.append(_prepare_detection_record({
                    'source': 'Parada de Linha',
                    'source_id': row['source_id'],
                    'bqr': row['bqr'],
                    'data': row['data'],
                    'marca': '',
                    'modelo': row['modelo'],
                    'part_number': row['part_number'],
                    'part_name': row['part_name'],
                    'qtde': 1,
                    'lote': '',
                    'modo_falha': row['descricao_problema'],
                    'descricao_problema': row['descricao_problema'],
                    'estacao': row['estacao'],
                    'processo': row['linha'],
                    'causa_raiz': '',
                    'acoes_contencao': '',
                    'acoes_definitivas': '',
                    'status_melhoria': row['status_melhoria'],
                    'breakpoint': row['breakpoint'],
                }))
        return records
    finally:
        conn.close()


def _detection_history_signature() -> tuple:
    signature = []
    for path in (SQE_DB_PATH, BANCO_DADOS_DB_PATH):
        try:
            stat = os.stat(path)
            signature.append((path, stat.st_mtime_ns, stat.st_size))
        except OSError:
            signature.append((path, 0, 0))
    return tuple(signature)


def _get_detection_history() -> list[dict]:
    signature = _detection_history_signature()
    if DETECTION_HISTORY_CACHE.get('signature') == signature:
        return DETECTION_HISTORY_CACHE.get('records') or []
    with DETECTION_HISTORY_LOCK:
        if DETECTION_HISTORY_CACHE.get('signature') == signature:
            return DETECTION_HISTORY_CACHE.get('records') or []
        records = _load_sqe_detection_records() + _load_manufacturing_detection_records()
        records.sort(
            key=lambda item: (
                item.get('_date') or date.min,
                str(item.get('source') or '') == 'SQE atual',
                int(item.get('source_id') or 0),
            ),
            reverse=True,
        )
        DETECTION_HISTORY_CACHE['signature'] = signature
        DETECTION_HISTORY_CACHE['records'] = records
        return records


def _public_detection_record(record: dict) -> dict:
    return {
        key: value for key, value in record.items()
        if not key.startswith('_')
    }


def _build_detection_query(payload: dict, _history: list[dict]) -> dict:
    query = {
        'bqr': payload.get('bqr'),
        'part_number': payload.get('part_number'),
        'qtde': 1,
    }
    return _prepare_detection_record(query)


def _summarize_detection_actions(relevant: list[dict], history: list[dict]) -> list[dict]:
    grouped: dict[str, dict] = {}
    for item in relevant:
        action = str(item.get('acoes_definitivas') or item.get('acoes_contencao') or '').strip()
        if not action:
            continue
        key = _normalize_detection_text(action)
        if not key:
            continue
        bucket = grouped.setdefault(key, {
            'action': action,
            'occurrences': 0,
            'concluded': 0,
            'statuses': set(),
            'part_numbers': set(),
            'last_action_date': None,
        })
        bucket['occurrences'] += 1
        if item['_part_number_key']:
            bucket['part_numbers'].add(item['_part_number_key'])
        item_date = item.get('_date')
        if item_date and (not bucket['last_action_date'] or item_date > bucket['last_action_date']):
            bucket['last_action_date'] = item_date
        status = str(item.get('status_melhoria') or '').strip()
        if status:
            bucket['statuses'].add(status)
        if 'CONCLUID' in _normalize_detection_text(status):
            bucket['concluded'] += 1
    ordered_buckets = sorted(
        grouped.values(),
        key=lambda item: (item['occurrences'], item['concluded']),
        reverse=True,
    )[:6]
    actions = []
    for bucket in ordered_buckets:
        occurrences = bucket['occurrences']
        concluded = bucket['concluded']
        last_action_date = bucket['last_action_date']
        recurrences_after = 0
        latest_recurrence = None
        if last_action_date and bucket['part_numbers']:
            for record in history:
                record_date = record.get('_date')
                if (
                    record_date
                    and record_date > last_action_date
                    and record['_part_number_key'] in bucket['part_numbers']
                ):
                    recurrences_after += 1
                    if latest_recurrence is None or record_date > latest_recurrence:
                        latest_recurrence = record_date
        effectiveness = (
            0 if recurrences_after
            else 100 if concluded
            else None
        )
        reference_date = latest_recurrence or last_action_date
        actions.append({
            'action': bucket['action'],
            'occurrences': occurrences,
            'concluded': concluded,
            'effectiveness': effectiveness,
            'statuses': sorted(bucket['statuses']),
            'recurrences_after': recurrences_after,
            'days_without_recurrence': (
                max(0, (date.today() - reference_date).days)
                if reference_date and not recurrences_after else 0
            ),
            'effectiveness_basis': (
                'Houve reincidencia posterior'
                if recurrences_after else
                'Concluida sem reincidencia posterior'
                if concluded else
                'Ainda sem validacao suficiente'
            ),
        })
    return actions


def _filter_detection_history(query: dict, history: list[dict], options: dict) -> list[dict]:
    source_filter = str(options.get('source') or 'all').strip().lower()
    brand_scope = str(options.get('brand_scope') or 'all').strip().lower()
    model_scope = str(options.get('model_scope') or 'all').strip().lower()
    process_scope = str(options.get('process_scope') or 'all').strip().lower()
    try:
        period_days = max(0, int(options.get('period_days') or 0))
    except (TypeError, ValueError):
        period_days = 0
    reference_date = query.get('_date') or date.today()
    source_mapping = {
        'sqe': {'SQE atual', 'SQE legado'},
        'impacto': {'Impacto Manufatura'},
        'paradas': {'Parada de Linha'},
    }
    allowed_sources = source_mapping.get(source_filter)
    filtered = []
    for record in history:
        if allowed_sources and record.get('source') not in allowed_sources:
            continue
        if (
            brand_scope == 'same'
            and query['_norm']['marca']
            and record['_norm']['marca'] != query['_norm']['marca']
        ):
            continue
        if (
            model_scope == 'same'
            and query['_norm']['modelo']
            and record['_norm']['modelo'] != query['_norm']['modelo']
        ):
            continue
        if (
            process_scope == 'same'
            and query['_norm']['processo']
            and record['_norm']['processo'] != query['_norm']['processo']
        ):
            continue
        if period_days:
            record_date = record.get('_date')
            if not record_date or abs((reference_date - record_date).days) > period_days:
                continue
        filtered.append(record)
    return filtered


def _build_detection_comparison(query: dict, match: dict) -> list[dict]:
    return [{
        'field': 'part_number',
        'label': 'Part Number',
        'current': str(query.get('part_number') or '').strip(),
        'historical': str(match.get('part_number') or '').strip(),
        'similarity': 100,
        'status': 'match',
    }]


def _analyze_detection_history(query: dict, history: list[dict], options: dict | None = None) -> dict:
    options = options or {}
    candidate_history = _filter_detection_history(query, history, options)
    query_part = query['_part_number_key']
    query_bqr = query['_norm']['bqr']
    exact_history = [
        candidate
        for candidate in candidate_history
        if query_part
        and candidate['_part_number_key'] == query_part
        and (not query_bqr or candidate['_norm']['bqr'] != query_bqr)
    ]
    exact_history.sort(
        key=lambda item: item.get('_date') or date.min,
        reverse=True,
    )
    query_date = query.get('_date')
    last_dates = [
        item.get('_date') for item in exact_history
        if item.get('_date') and (not query_date or item.get('_date') <= query_date)
    ]
    reference_date = query_date or date.today()
    days_since_last = (
        max(0, (reference_date - max(last_dates)).days)
        if last_dates else None
    )
    total_rejected = round(sum(item.get('qtde') or 0 for item in exact_history))
    actions = _summarize_detection_actions(exact_history, history)
    effectiveness_values = [
        action['effectiveness'] for action in actions
        if action['effectiveness'] is not None
    ]
    effectiveness = (
        round(sum(effectiveness_values) / len(effectiveness_values))
        if effectiveness_values else None
    )

    top_matches = []
    for item in exact_history[:12]:
        record = _public_detection_record(item)
        record['score'] = 100
        record['reasons'] = ['Mesmo Part Number']
        record['factor_scores'] = {'part_number': 100}
        record['factor_contributions'] = {'part_number': 100}
        top_matches.append(record)

    top = top_matches[0] if top_matches else None
    comparison = _build_detection_comparison(query, top) if top else []
    explanation = ''
    if top:
        explanation = (
            f"Foram encontradas {len(exact_history)} ocorrencia(s) anterior(es) "
            f"com o Part Number exatamente igual a {query.get('part_number', '')}."
        )
        action = str(top.get('acoes_definitivas') or top.get('acoes_contencao') or '').strip()
        if action:
            explanation += f" A acao do registro mais recente foi: {action[:240]}."

    unit_cost = query.get('custo_unitario')
    distinct_lots = {
        item['_norm']['lote'] for item in exact_history if item['_norm']['lote']
    }
    distinct_models = {
        item['_norm']['modelo'] for item in exact_history if item['_norm']['modelo']
    }
    distinct_stations = {
        item['_norm']['estacao'] for item in exact_history if item['_norm']['estacao']
    }
    distinct_processes = {
        item['_norm']['processo'] for item in exact_history if item['_norm']['processo']
    }
    return {
        'ok': True,
        'query': _public_detection_record(query),
        'history_size': len(history),
        'searched_size': len(exact_history),
        'top_match': top,
        'explanation': explanation,
        'matches': top_matches,
        'comparison': comparison,
        'factor_labels': DETECTION_FACTOR_LABELS,
        'applied_filters': options,
        'metrics': {
            'same_part': len(exact_history),
            'same_defect_other_parts': 0,
            'same_root_other_processes': 0,
            'same_lot': len(distinct_lots),
            'same_model': len(distinct_models),
            'same_station': len(distinct_stations),
            'same_period': len(distinct_processes),
            'days_since_last': days_since_last,
            'total_rejected': total_rejected,
            'accumulated_cost': round(total_rejected * unit_cost, 2) if unit_cost is not None else None,
            'cost_available': unit_cost is not None,
            'cost_estimated': unit_cost is not None,
            'action_effectiveness': effectiveness,
        },
        'actions': actions,
    }


def _detection_search_item(record: dict) -> dict:
    return {
        'bqr': record.get('bqr', ''),
        'data': record.get('data', ''),
        'source': record.get('source', ''),
        'marca': record.get('marca', ''),
        'modelo': record.get('modelo', ''),
        'part_number': record.get('part_number', ''),
        'part_name': record.get('part_name', ''),
        'qtde': record.get('qtde', 0),
        'lote': record.get('lote', ''),
        'modo_falha': record.get('modo_falha', ''),
        'descricao_problema': record.get('descricao_problema', ''),
        'estacao': record.get('estacao', ''),
        'processo': record.get('processo', ''),
        'causa_raiz': record.get('causa_raiz', ''),
    }


def _detection_query_signature(query: dict) -> str:
    basis = query.get('_part_number_key', '')
    return hashlib.sha256(basis.encode('utf-8')).hexdigest()[:24]


def _ensure_detection_feedback_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        '''
        CREATE TABLE IF NOT EXISTS testes_dev_detection_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            username TEXT,
            query_signature TEXT NOT NULL,
            query_bqr TEXT,
            match_bqr TEXT,
            match_source TEXT,
            score INTEGER,
            verdict TEXT NOT NULL,
            notes TEXT,
            payload_json TEXT
        )
        '''
    )
    conn.execute(
        '''
        CREATE INDEX IF NOT EXISTS idx_detection_feedback_pair
        ON testes_dev_detection_feedback(query_signature, match_bqr)
        '''
    )


def _detection_feedback_summary(query_signature: str, match_bqr: str) -> dict:
    if not query_signature:
        return {'confirmations': 0, 'rejections': 0}
    os.makedirs(os.path.dirname(CORE_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(CORE_DB_PATH, timeout=30)
    try:
        _ensure_detection_feedback_table(conn)
        conn.commit()
        row = conn.execute(
            '''
            SELECT
                SUM(CASE WHEN verdict='reincidencia' THEN 1 ELSE 0 END) AS confirmations,
                SUM(CASE WHEN verdict='nao_reincidencia' THEN 1 ELSE 0 END) AS rejections
            FROM testes_dev_detection_feedback
            WHERE query_signature=? AND COALESCE(match_bqr, '')=COALESCE(?, '')
            ''',
            (query_signature, match_bqr),
        ).fetchone()
        return {
            'confirmations': int((row or [0, 0])[0] or 0),
            'rejections': int((row or [0, 0])[1] or 0),
        }
    finally:
        conn.close()


def _detection_duration_seconds(value) -> int:
    raw = str(value or '').strip()
    if not raw:
        return 0
    try:
        parts = [float(part.replace(',', '.')) for part in raw.split(':')]
    except (TypeError, ValueError):
        return 0
    if len(parts) == 3:
        hours, minutes, seconds = parts
    elif len(parts) == 2:
        hours, minutes, seconds = 0, parts[0], parts[1]
    else:
        hours, minutes, seconds = parts[0], 0, 0
    return max(0, round((hours * 3600) + (minutes * 60) + seconds))


def _detection_kpi_bucket(buckets: dict[str, dict], part_number, part_name='') -> dict | None:
    key = _normalize_detection_part_number(part_number)
    if not key:
        return None
    bucket = buckets.setdefault(key, {
        'part_number': str(part_number or '').strip(),
        'part_name': '',
        'brand': '',
        'reposicao_bqrs': 0,
        'reposicao_qtde': 0,
        'sqe_ocorrencias': 0,
        'sqe_qtde': 0,
        'melhoria_bqrs': 0,
        'melhoria_qtde': 0,
        'melhoria_atual': 0,
        'melhoria_legado': 0,
        'melhoria_concluida': 0,
        'impactos': 0,
        'impactos_avaliados': 0,
        'impactos_tratados': 0,
        'paradas': 0,
        'paradas_avaliadas': 0,
        'parada_seconds': 0,
    })
    if not bucket['part_name'] and str(part_name or '').strip():
        bucket['part_name'] = str(part_name).strip()
    return bucket


def _build_detection_kpi() -> dict:
    started_at = perf_counter()
    buckets: dict[str, dict] = {}

    if os.path.exists(SQE_DB_PATH):
        conn = sqlite3.connect(SQE_DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            if _detection_table_exists(conn, 'bd_sqe_lm_reposicao'):
                rows = conn.execute(
                    '''
                    SELECT
                        COALESCE("Part Number", '') AS part_number,
                        COALESCE("Part Name", '') AS part_name,
                        COALESCE("Marca", '') AS brand,
                        COALESCE("BQR", '') AS bqr,
                        COALESCE("Qtde", 0) AS quantity
                    FROM "bd_sqe_lm_reposicao"
                    WHERE TRIM(COALESCE("Part Number", '')) <> ''
                    '''
                ).fetchall()
                seen_bqrs: dict[str, set[str]] = {}
                for row in rows:
                    bucket = _detection_kpi_bucket(
                        buckets,
                        row['part_number'],
                        row['part_name'],
                    )
                    if bucket is None:
                        continue
                    key = _normalize_detection_part_number(row['part_number'])
                    bqr = _normalize_detection_text(row['bqr'])
                    if bqr and bqr not in seen_bqrs.setdefault(key, set()):
                        bucket['reposicao_bqrs'] += 1
                        seen_bqrs[key].add(bqr)
                    bucket['reposicao_qtde'] += max(0, round(_safe_detection_number(row['quantity'])))
                    if not bucket['brand'] and str(row['brand'] or '').strip():
                        bucket['brand'] = str(row['brand']).strip()

            seen_improvements: dict[str, set[str]] = {}
            for table_name, scope in (
                ('bd_sqe_lm_melhoria', 'atual'),
                ('bd_sqe_lm_melhoria_arquivo', 'legado'),
            ):
                if not _detection_table_exists(conn, table_name):
                    continue
                rows = conn.execute(
                    f'''
                    SELECT
                        ROWID AS source_rowid,
                        COALESCE("Part Number", '') AS part_number,
                        COALESCE("Part Name", '') AS part_name,
                        COALESCE("Marca", '') AS brand,
                        COALESCE("BQR", '') AS bqr,
                        COALESCE("Qtde", 0) AS quantity,
                        COALESCE("Status Melhoria", '') AS improvement_status
                    FROM "{table_name}"
                    WHERE TRIM(COALESCE("Part Number", '')) <> ''
                    '''
                ).fetchall()
                for row in rows:
                    bucket = _detection_kpi_bucket(
                        buckets,
                        row['part_number'],
                        row['part_name'],
                    )
                    if bucket is None:
                        continue
                    key = _normalize_detection_part_number(row['part_number'])
                    bqr = _normalize_detection_text(row['bqr'])
                    identity = bqr or f'{table_name}:{row["source_rowid"]}'
                    if identity in seen_improvements.setdefault(key, set()):
                        continue
                    seen_improvements[key].add(identity)
                    bucket['melhoria_bqrs'] += 1
                    bucket['melhoria_qtde'] += max(
                        0,
                        round(_safe_detection_number(row['quantity'])),
                    )
                    bucket[f'melhoria_{scope}'] += 1
                    if 'CONCLUID' in _normalize_detection_text(row['improvement_status']):
                        bucket['melhoria_concluida'] += 1
                    if not bucket['brand'] and str(row['brand'] or '').strip():
                        bucket['brand'] = str(row['brand']).strip()

            if _detection_table_exists(conn, 'id_ckd'):
                rows = conn.execute(
                    '''
                    SELECT
                        COALESCE(part_number, '') AS part_number,
                        COALESCE(part_name, '') AS part_name,
                        COALESCE(marca, '') AS brand,
                        COALESCE(qtde, 0) AS quantity
                    FROM id_ckd
                    WHERE TRIM(COALESCE(part_number, '')) <> ''
                      AND UPPER(TRIM(COALESCE(status_registro, 'ATIVO'))) <> 'CANCELADO'
                    '''
                ).fetchall()
                for row in rows:
                    bucket = _detection_kpi_bucket(
                        buckets,
                        row['part_number'],
                        row['part_name'],
                    )
                    if bucket is None:
                        continue
                    bucket['sqe_ocorrencias'] += 1
                    bucket['sqe_qtde'] += max(0, round(_safe_detection_number(row['quantity'])))
                    if not bucket['brand'] and str(row['brand'] or '').strip():
                        bucket['brand'] = str(row['brand']).strip()
        finally:
            conn.close()

    if os.path.exists(BANCO_DADOS_DB_PATH):
        conn = sqlite3.connect(BANCO_DADOS_DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            if _detection_table_exists(conn, 'BD_Impacto_Master'):
                rows = conn.execute(
                    '''
                    SELECT
                        COALESCE("Part Number", '') AS part_number,
                        COALESCE("Part Name", '') AS part_name,
                        COALESCE("Status Melhoria", '') AS improvement_status
                    FROM "BD_Impacto_Master"
                    WHERE TRIM(COALESCE("Part Number", '')) <> ''
                    '''
                ).fetchall()
                treated_statuses = {
                    'CONCLUIDO', 'IMPROCEDENTE', 'PROBLEMA PROCESSO',
                    'VALIDACAO BP', 'ENVIADO',
                }
                for row in rows:
                    bucket = _detection_kpi_bucket(
                        buckets,
                        row['part_number'],
                        row['part_name'],
                    )
                    if bucket is None:
                        continue
                    status = _normalize_detection_text(row['improvement_status'])
                    bucket['impactos'] += 1
                    if status:
                        bucket['impactos_avaliados'] += 1
                    if status in treated_statuses:
                        bucket['impactos_tratados'] += 1

            if _detection_table_exists(conn, 'bd_impacto_paradas_linha'):
                rows = conn.execute(
                    '''
                    SELECT
                        COALESCE("Part_Number", '') AS part_number,
                        COALESCE("Part_Name", '') AS part_name,
                        COALESCE("Tempo", '') AS duration,
                        COALESCE("Status_Melhoria", '') AS improvement_status
                    FROM "bd_impacto_paradas_linha"
                    WHERE TRIM(COALESCE("Part_Number", '')) <> ''
                    '''
                ).fetchall()
                for row in rows:
                    bucket = _detection_kpi_bucket(
                        buckets,
                        row['part_number'],
                        row['part_name'],
                    )
                    if bucket is None:
                        continue
                    bucket['paradas'] += 1
                    bucket['parada_seconds'] += _detection_duration_seconds(row['duration'])
                    if _normalize_detection_text(row['improvement_status']):
                        bucket['paradas_avaliadas'] += 1
        finally:
            conn.close()

    items = list(buckets.values())
    for item in items:
        item['reposicao_qtde'] = round(item['reposicao_qtde'])
        item['sqe_qtde'] = round(item['sqe_qtde'])
        item['melhoria_qtde'] = round(item['melhoria_qtde'])
        item['parada_hours'] = round(item['parada_seconds'] / 3600, 2)
        item['melhoria_concluida_pct'] = round(
            item['melhoria_concluida'] / item['melhoria_bqrs'] * 100
        ) if item['melhoria_bqrs'] else 0
        item['impacto_avaliado_pct'] = round(
            item['impactos_avaliados'] / item['impactos'] * 100
        ) if item['impactos'] else 0
        item['parada_avaliada_pct'] = round(
            item['paradas_avaliadas'] / item['paradas'] * 100
        ) if item['paradas'] else 0
        item['total_eventos'] = (
            item['reposicao_bqrs']
            + item['melhoria_bqrs']
            + item['impactos']
            + item['paradas']
        )

    items.sort(
        key=lambda item: (
            item['total_eventos'],
            item['reposicao_qtde'],
            item['sqe_ocorrencias'],
        ),
        reverse=True,
    )
    totals = {
        'part_numbers': len(items),
        'reposicao_bqrs': sum(item['reposicao_bqrs'] for item in items),
        'reposicao_qtde': sum(item['reposicao_qtde'] for item in items),
        'sqe_ocorrencias': sum(item['sqe_ocorrencias'] for item in items),
        'melhoria_bqrs': sum(item['melhoria_bqrs'] for item in items),
        'melhoria_qtde': sum(item['melhoria_qtde'] for item in items),
        'melhoria_atual': sum(item['melhoria_atual'] for item in items),
        'melhoria_legado': sum(item['melhoria_legado'] for item in items),
        'melhoria_concluida': sum(item['melhoria_concluida'] for item in items),
        'impactos': sum(item['impactos'] for item in items),
        'impactos_avaliados': sum(item['impactos_avaliados'] for item in items),
        'paradas': sum(item['paradas'] for item in items),
        'parada_seconds': sum(item['parada_seconds'] for item in items),
    }
    totals['impacto_avaliado_pct'] = round(
        totals['impactos_avaliados'] / totals['impactos'] * 100
    ) if totals['impactos'] else 0
    totals['melhoria_concluida_pct'] = round(
        totals['melhoria_concluida'] / totals['melhoria_bqrs'] * 100
    ) if totals['melhoria_bqrs'] else 0
    totals['parada_hours'] = round(totals['parada_seconds'] / 3600, 2)
    return {
        'ok': True,
        'generated_at': datetime.now().strftime('%d/%m/%Y %H:%M'),
        'elapsed_ms': round((perf_counter() - started_at) * 1000),
        'totals': totals,
        'items': items,
        'leaders': {
            'reposicao': sorted(
                items,
                key=lambda item: (item['reposicao_qtde'], item['reposicao_bqrs']),
                reverse=True,
            )[:6],
            'impacto': sorted(
                items,
                key=lambda item: (item['impactos'], item['impactos_avaliados']),
                reverse=True,
            )[:6],
            'melhoria': sorted(
                items,
                key=lambda item: (item['melhoria_bqrs'], item['melhoria_qtde']),
                reverse=True,
            )[:6],
            'paradas': sorted(
                items,
                key=lambda item: (item['parada_seconds'], item['paradas']),
                reverse=True,
            )[:6],
        },
        'sources': {
            'reposicao': 'bd_sqe_lm_reposicao',
            'sqe': 'id_ckd',
            'melhoria_atual': 'bd_sqe_lm_melhoria',
            'melhoria_legado': 'bd_sqe_lm_melhoria_arquivo',
            'impacto': 'BD_Impacto_Master',
            'paradas': 'bd_impacto_paradas_linha',
        },
    }


def _build_detection_part_details(part_number) -> dict:
    normalized_part_number = _normalize_detection_part_number(part_number)
    if not normalized_part_number:
        raise ValueError('Informe um Part Number válido.')

    part_identity = {
        'part_number': str(part_number or '').strip(),
        'part_name': '',
        'brand': '',
    }
    groups = {
        'replacement': [],
        'improvement': [],
        'sqe': [],
        'impact': [],
        'stops': [],
    }

    def remember_identity(row: sqlite3.Row):
        if not part_identity['part_number'] and str(row['part_number'] or '').strip():
            part_identity['part_number'] = str(row['part_number']).strip()
        if not part_identity['part_name'] and str(row['part_name'] or '').strip():
            part_identity['part_name'] = str(row['part_name']).strip()
        if 'brand' in row.keys() and not part_identity['brand'] and str(row['brand'] or '').strip():
            part_identity['brand'] = str(row['brand']).strip()

    if os.path.exists(SQE_DB_PATH):
        conn = sqlite3.connect(SQE_DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            if _detection_table_exists(conn, 'bd_sqe_lm_reposicao'):
                rows = conn.execute(
                    '''
                    SELECT
                        ROWID AS source_rowid,
                        COALESCE("BQR", '') AS bqr,
                        COALESCE("Marca", '') AS brand,
                        COALESCE("Tipo", '') AS record_type,
                        COALESCE("Part Number", '') AS part_number,
                        COALESCE("Part Name", '') AS part_name,
                        COALESCE("Qtde", 0) AS quantity,
                        COALESCE("DMS", '') AS dms,
                        COALESCE("Status DMS", '') AS dms_status,
                        COALESCE("Feedback", '') AS feedback
                    FROM "bd_sqe_lm_reposicao"
                    WHERE UPPER(TRIM(COALESCE("Part Number", ''))) = ?
                    ORDER BY ROWID DESC
                    ''',
                    (normalized_part_number,),
                ).fetchall()
                seen_replacements: set[str] = set()
                for row in rows:
                    identity = _normalize_detection_text(row['bqr']) or f'row:{row["source_rowid"]}'
                    if identity in seen_replacements:
                        continue
                    seen_replacements.add(identity)
                    remember_identity(row)
                    groups['replacement'].append({
                        'id': row['source_rowid'],
                        'bqr': str(row['bqr'] or '').strip(),
                        'type': str(row['record_type'] or '').strip(),
                        'quantity': max(0, round(_safe_detection_number(row['quantity']))),
                        'dms': str(row['dms'] or '').strip(),
                        'status': normalize_dms_status(row['dms_status']),
                        'feedback': str(row['feedback'] or '').strip(),
                    })

            seen_improvements: set[str] = set()
            for table_name, scope in (
                ('bd_sqe_lm_melhoria', 'Atual'),
                ('bd_sqe_lm_melhoria_arquivo', 'Legado'),
            ):
                if not _detection_table_exists(conn, table_name):
                    continue
                rows = conn.execute(
                    f'''
                    SELECT
                        ROWID AS source_rowid,
                        COALESCE("BQR", '') AS bqr,
                        COALESCE("Marca", '') AS brand,
                        COALESCE("Tipo", '') AS record_type,
                        COALESCE("Part Number", '') AS part_number,
                        COALESCE("Part Name", '') AS part_name,
                        COALESCE("Qtde", 0) AS quantity,
                        COALESCE("Causa Raiz", '') AS root_cause,
                        COALESCE("Data Email", '') AS email_date,
                        COALESCE("Status Melhoria", '') AS improvement_status,
                        COALESCE("Acoes Contencao", '') AS containment_actions,
                        COALESCE("Acoes Definitivas", '') AS definitive_actions,
                        COALESCE("Observacoes", '') AS notes,
                        COALESCE("BreakPoint", '') AS breakpoint
                    FROM "{table_name}"
                    WHERE UPPER(TRIM(COALESCE("Part Number", ''))) = ?
                    ORDER BY ROWID DESC
                    ''',
                    (normalized_part_number,),
                ).fetchall()
                for row in rows:
                    identity = _normalize_detection_text(row['bqr']) or f'{table_name}:{row["source_rowid"]}'
                    if identity in seen_improvements:
                        continue
                    seen_improvements.add(identity)
                    remember_identity(row)
                    groups['improvement'].append({
                        'id': row['source_rowid'],
                        'scope': scope,
                        'bqr': str(row['bqr'] or '').strip(),
                        'type': str(row['record_type'] or '').strip(),
                        'quantity': max(0, round(_safe_detection_number(row['quantity']))),
                        'date': str(row['email_date'] or '').strip(),
                        'status': str(row['improvement_status'] or '').strip(),
                        'root_cause': str(row['root_cause'] or '').strip(),
                        'containment_actions': str(row['containment_actions'] or '').strip(),
                        'definitive_actions': str(row['definitive_actions'] or '').strip(),
                        'notes': str(row['notes'] or '').strip(),
                        'breakpoint': str(row['breakpoint'] or '').strip(),
                    })

            if _detection_table_exists(conn, 'id_ckd'):
                rows = conn.execute(
                    '''
                    SELECT
                        id,
                        COALESCE(bqr, '') AS bqr,
                        COALESCE(data, '') AS record_date,
                        COALESCE(marca, '') AS brand,
                        COALESCE(modelo, '') AS model,
                        COALESCE(part_number, '') AS part_number,
                        COALESCE(part_name, '') AS part_name,
                        COALESCE(qtde, 0) AS quantity,
                        COALESCE(lote, '') AS batch,
                        COALESCE(grupo_falha, '') AS failure_group,
                        COALESCE(modo_falha, '') AS failure_mode,
                        COALESCE(descricao_problema, '') AS problem,
                        COALESCE(predio, '') AS building,
                        COALESCE(status_registro, '') AS record_status
                    FROM id_ckd
                    WHERE UPPER(TRIM(COALESCE(part_number, ''))) = ?
                      AND UPPER(TRIM(COALESCE(status_registro, 'ATIVO'))) <> 'CANCELADO'
                    ORDER BY id DESC
                    ''',
                    (normalized_part_number,),
                ).fetchall()
                for row in rows:
                    remember_identity(row)
                    groups['sqe'].append({
                        'id': row['id'],
                        'bqr': str(row['bqr'] or '').strip(),
                        'date': str(row['record_date'] or '').strip(),
                        'model': str(row['model'] or '').strip(),
                        'quantity': max(0, round(_safe_detection_number(row['quantity']))),
                        'batch': str(row['batch'] or '').strip(),
                        'failure_group': str(row['failure_group'] or '').strip(),
                        'failure_mode': str(row['failure_mode'] or '').strip(),
                        'problem': str(row['problem'] or '').strip(),
                        'building': str(row['building'] or '').strip(),
                        'status': str(row['record_status'] or '').strip(),
                    })
        finally:
            conn.close()

    if os.path.exists(BANCO_DADOS_DB_PATH):
        conn = sqlite3.connect(BANCO_DADOS_DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            if _detection_table_exists(conn, 'BD_Impacto_Master'):
                rows = conn.execute(
                    '''
                    SELECT
                        ROWID AS source_rowid,
                        COALESCE("Origem", '') AS origin,
                        COALESCE("Data", '') AS record_date,
                        COALESCE("Turno", '') AS shift,
                        COALESCE("Barreira", '') AS barrier,
                        COALESCE("Modelo", '') AS model,
                        COALESCE("Problema", '') AS problem,
                        COALESCE("Posição", '') AS position,
                        COALESCE("Estação", '') AS station,
                        COALESCE("Criticidade", '') AS criticality,
                        COALESCE("Status", '') AS record_status,
                        COALESCE("Versão", '') AS version,
                        COALESCE("Part Number", '') AS part_number,
                        COALESCE("Part Name", '') AS part_name,
                        COALESCE("BQR", '') AS bqr,
                        COALESCE("Status Melhoria", '') AS improvement_status,
                        COALESCE("BP", '') AS breakpoint
                    FROM "BD_Impacto_Master"
                    WHERE UPPER(TRIM(COALESCE("Part Number", ''))) = ?
                    ORDER BY ROWID DESC
                    ''',
                    (normalized_part_number,),
                ).fetchall()
                for row in rows:
                    remember_identity(row)
                    groups['impact'].append({
                        'id': row['source_rowid'],
                        'origin': str(row['origin'] or '').strip(),
                        'date': str(row['record_date'] or '').strip(),
                        'shift': str(row['shift'] or '').strip(),
                        'barrier': str(row['barrier'] or '').strip(),
                        'model': str(row['model'] or '').strip(),
                        'version': str(row['version'] or '').strip(),
                        'problem': str(row['problem'] or '').strip(),
                        'position': str(row['position'] or '').strip(),
                        'station': str(row['station'] or '').strip(),
                        'criticality': str(row['criticality'] or '').strip(),
                        'record_status': str(row['record_status'] or '').strip(),
                        'bqr': str(row['bqr'] or '').strip(),
                        'status': str(row['improvement_status'] or '').strip(),
                        'breakpoint': str(row['breakpoint'] or '').strip(),
                    })

            if _detection_table_exists(conn, 'bd_impacto_paradas_linha'):
                rows = conn.execute(
                    '''
                    SELECT
                        ROWID AS source_rowid,
                        COALESCE("Tipo", '') AS record_type,
                        COALESCE("Data", '') AS record_date,
                        COALESCE("Turno", '') AS shift,
                        COALESCE("Horário", '') AS record_time,
                        COALESCE("Estacao", '') AS station,
                        COALESCE("Linha", '') AS line,
                        COALESCE("Tempo", '') AS duration,
                        COALESCE("Responsável", '') AS responsible,
                        COALESCE("Líder", '') AS leader,
                        COALESCE("Descricao", '') AS problem,
                        COALESCE("Status", '') AS record_status,
                        COALESCE("Modelo", '') AS model,
                        COALESCE("Part_Number", '') AS part_number,
                        COALESCE("Part_Name", '') AS part_name,
                        COALESCE("BQR", '') AS bqr,
                        COALESCE("Status_Melhoria", '') AS improvement_status,
                        COALESCE("BP", '') AS breakpoint
                    FROM "bd_impacto_paradas_linha"
                    WHERE UPPER(TRIM(COALESCE("Part_Number", ''))) = ?
                    ORDER BY ROWID DESC
                    ''',
                    (normalized_part_number,),
                ).fetchall()
                for row in rows:
                    remember_identity(row)
                    duration = str(row['duration'] or '').strip()
                    groups['stops'].append({
                        'id': row['source_rowid'],
                        'type': str(row['record_type'] or '').strip(),
                        'date': str(row['record_date'] or '').strip(),
                        'shift': str(row['shift'] or '').strip(),
                        'time': str(row['record_time'] or '').strip(),
                        'station': str(row['station'] or '').strip(),
                        'line': str(row['line'] or '').strip(),
                        'duration': duration,
                        'duration_seconds': _detection_duration_seconds(duration),
                        'responsible': str(row['responsible'] or '').strip(),
                        'leader': str(row['leader'] or '').strip(),
                        'problem': str(row['problem'] or '').strip(),
                        'record_status': str(row['record_status'] or '').strip(),
                        'model': str(row['model'] or '').strip(),
                        'bqr': str(row['bqr'] or '').strip(),
                        'status': str(row['improvement_status'] or '').strip(),
                        'breakpoint': str(row['breakpoint'] or '').strip(),
                    })
        finally:
            conn.close()

    group_config = (
        ('replacement', 'Reposição', 'Solicitações vinculadas ao PN'),
        ('improvement', 'Melhorias', 'Tratativas atuais e de legado'),
        ('sqe', 'Registros SQE', 'Ocorrências operacionais cadastradas'),
        ('impact', 'Impacto Manufatura', 'Registros avaliados na master'),
        ('stops', 'Paradas de Linha', 'Eventos com tempo de parada'),
    )
    slides = [
        {
            'key': key,
            'label': label,
            'description': description,
            'total': len(groups[key]),
            'records': groups[key],
        }
        for key, label, description in group_config
        if groups[key]
    ]
    return {
        'ok': True,
        **part_identity,
        'total_links': sum(len(records) for records in groups.values()),
        'slides': slides,
    }


FORECAST_SOURCE_META = {
    'replacement': {
        'label': 'Reposição',
        'description': 'BQRs da lista mestra de reposição',
        'color': '#6246d8',
    },
    'improvement': {
        'label': 'Melhorias',
        'description': 'Tratativas atuais e de legado',
        'color': '#0b9870',
    },
    'sqe': {
        'label': 'Outros registros SQE',
        'description': 'Ocorrências não representadas nas listas mestras',
        'color': '#2780d9',
    },
    'impact': {
        'label': 'Impacto Manufatura',
        'description': 'Registros da master de impacto',
        'color': '#d79708',
    },
    'stops': {
        'label': 'Paradas de Linha',
        'description': 'Eventos com indisponibilidade de linha',
        'color': '#d84b57',
    },
}
FORECAST_MONTH_NAMES = (
    'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
    'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro',
)


def _forecast_month_key(reference: date, offset: int = 0) -> str:
    absolute_month = (reference.year * 12) + reference.month - 1 + offset
    year, month_index = divmod(absolute_month, 12)
    return f'{year:04d}-{month_index + 1:02d}'


def _forecast_month_label(month_key: str, compact: bool = True) -> str:
    year, month = (int(part) for part in month_key.split('-', 1))
    name = FORECAST_MONTH_NAMES[month - 1]
    return f'{name[:3].title()}/{str(year)[-2:]}' if compact else f'{name.title()} de {year}'


def _weibull_forecast(history: list[float], periods: int = 3) -> dict:
    """Fit a Weibull power-law process to monthly recurrent-event counts."""
    values = [max(0.0, float(value or 0)) for value in history[-12:]]
    periods = max(1, int(periods or 1))
    total = sum(values)
    if not values or total <= 0:
        return {
            'forecast': [0 for _ in range(periods)],
            'beta': 1.0,
            'eta': 0.0,
            'fit_pct': 0,
            'trend': 'Sem histórico',
            'probability_next': 0,
            'history_total': 0,
            'active_months': 0,
        }

    # Start the exposure window at the first observed event. This prevents
    # months preceding the availability of a source from being interpreted as
    # genuine zero-failure operation.
    first_observed = next(index for index, value in enumerate(values) if value > 0)
    values = values[first_observed:]
    horizon = len(values)

    # Events are grouped by month, so their times are approximated at each
    # interval midpoint. This is the grouped-data MLE for a Crow-AMSAA
    # (non-homogeneous Poisson) Weibull process.
    observation_end = float(horizon)
    denominator = sum(
        count * math.log(observation_end / (index + 0.5))
        for index, count in enumerate(values)
        if count > 0
    )
    raw_beta = total / denominator if denominator > 1e-9 else 1.0
    active_months = sum(1 for value in values if value > 0)

    # Sparse PNs produce unstable shape estimates. Shrinking beta toward 1
    # preserves Weibull behavior while avoiding explosive projections.
    support = min(1.0, total / 30.0) * min(1.0, active_months / 6.0)
    beta = 1.0 + ((raw_beta - 1.0) * support)
    beta = max(0.35, min(3.0, beta))
    eta = observation_end / math.pow(total, 1.0 / beta)

    def cumulative_intensity(time_value: float) -> float:
        return math.pow(max(0.0, time_value) / eta, beta)

    forecast = []
    for offset in range(periods):
        start = observation_end + offset
        end = start + 1
        expected = cumulative_intensity(end) - cumulative_intensity(start)
        forecast.append(max(0, round(expected)))

    fitted = [
        cumulative_intensity(index + 1) - cumulative_intensity(index)
        for index in range(horizon)
    ]
    absolute_error = sum(abs(actual - expected) for actual, expected in zip(values, fitted))
    fit_pct = round(max(0.0, min(100.0, (1.0 - absolute_error / max(total, 1.0)) * 100)))
    next_expected = cumulative_intensity(observation_end + 1) - cumulative_intensity(observation_end)
    probability_next = round((1.0 - math.exp(-max(0.0, next_expected))) * 100)

    if beta > 1.08:
        trend = 'Crescente'
    elif beta < 0.92:
        trend = 'Decrescente'
    else:
        trend = 'Estável'

    return {
        'forecast': forecast,
        'beta': round(beta, 4),
        'eta': round(eta, 4),
        'fit_pct': fit_pct,
        'trend': trend,
        'probability_next': probability_next,
        'history_total': round(total),
        'active_months': active_months,
    }


def _build_detection_forecast() -> dict:
    started_at = perf_counter()
    reference_date = date.today()
    events: list[dict] = []
    quality = {'candidates': 0, 'dated': 0, 'future_ignored': 0}
    linked_bqrs: set[str] = set()

    def add_event(
        source: str,
        part_number,
        part_name,
        brand,
        raw_date,
        *,
        quantity=1,
        status='',
        duration_seconds=0,
    ):
        quality['candidates'] += 1
        parsed_date = _parse_detection_date(raw_date)
        normalized_part_number = _normalize_detection_part_number(part_number)
        if not parsed_date or not normalized_part_number:
            return
        if parsed_date > reference_date:
            quality['future_ignored'] += 1
            return
        quality['dated'] += 1
        events.append({
            'source': source,
            'part_number': str(part_number or '').strip(),
            'part_key': normalized_part_number,
            'part_name': str(part_name or '').strip(),
            'brand': str(brand or '').strip(),
            'date': parsed_date,
            'month': parsed_date.strftime('%Y-%m'),
            'quantity': max(0, round(_safe_detection_number(quantity))),
            'status': str(status or '').strip(),
            'duration_seconds': max(0, int(duration_seconds or 0)),
        })

    if os.path.exists(SQE_DB_PATH):
        conn = sqlite3.connect(SQE_DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            id_rows = []
            if _detection_table_exists(conn, 'id_ckd'):
                id_rows = conn.execute(
                    '''
                    SELECT
                        id,
                        COALESCE(bqr, '') AS bqr,
                        COALESCE(data, '') AS record_date,
                        COALESCE(marca, '') AS brand,
                        COALESCE(part_number, '') AS part_number,
                        COALESCE(part_name, '') AS part_name,
                        COALESCE(qtde, 0) AS quantity
                    FROM id_ckd
                    WHERE TRIM(COALESCE(part_number, '')) <> ''
                      AND UPPER(TRIM(COALESCE(status_registro, 'ATIVO'))) <> 'CANCELADO'
                    '''
                ).fetchall()
            id_by_bqr: dict[str, sqlite3.Row] = {}
            for row in id_rows:
                bqr_key = _normalize_detection_text(row['bqr'])
                if bqr_key and bqr_key not in id_by_bqr:
                    id_by_bqr[bqr_key] = row

            if _detection_table_exists(conn, 'bd_sqe_lm_reposicao'):
                rows = conn.execute(
                    '''
                    SELECT
                        ROWID AS source_rowid,
                        COALESCE("BQR", '') AS bqr,
                        COALESCE("Marca", '') AS brand,
                        COALESCE("Part Number", '') AS part_number,
                        COALESCE("Part Name", '') AS part_name,
                        COALESCE("Qtde", 0) AS quantity,
                        COALESCE("Status DMS", '') AS record_status
                    FROM "bd_sqe_lm_reposicao"
                    WHERE TRIM(COALESCE("Part Number", '')) <> ''
                    ORDER BY ROWID DESC
                    '''
                ).fetchall()
                seen_replacements: set[tuple[str, str]] = set()
                for row in rows:
                    part_key = _normalize_detection_part_number(row['part_number'])
                    bqr_key = _normalize_detection_text(row['bqr'])
                    identity = (part_key, bqr_key or f'row:{row["source_rowid"]}')
                    if identity in seen_replacements:
                        continue
                    seen_replacements.add(identity)
                    if bqr_key:
                        linked_bqrs.add(bqr_key)
                    id_row = id_by_bqr.get(bqr_key)
                    add_event(
                        'replacement',
                        row['part_number'],
                        row['part_name'],
                        row['brand'],
                        id_row['record_date'] if id_row else '',
                        quantity=row['quantity'],
                        status=normalize_dms_status(row['record_status']),
                    )

            seen_improvements: set[tuple[str, str]] = set()
            for table_name, has_archive_date in (
                ('bd_sqe_lm_melhoria', False),
                ('bd_sqe_lm_melhoria_arquivo', True),
            ):
                if not _detection_table_exists(conn, table_name):
                    continue
                fallback_date = 'COALESCE("Data", \'\')' if has_archive_date else "''"
                rows = conn.execute(
                    f'''
                    SELECT
                        ROWID AS source_rowid,
                        COALESCE("BQR", '') AS bqr,
                        COALESCE("Marca", '') AS brand,
                        COALESCE("Part Number", '') AS part_number,
                        COALESCE("Part Name", '') AS part_name,
                        COALESCE("Qtde", 0) AS quantity,
                        COALESCE("Data Email", '') AS email_date,
                        {fallback_date} AS fallback_date,
                        COALESCE("Status Melhoria", '') AS improvement_status
                    FROM "{table_name}"
                    WHERE TRIM(COALESCE("Part Number", '')) <> ''
                    ORDER BY ROWID DESC
                    '''
                ).fetchall()
                for row in rows:
                    part_key = _normalize_detection_part_number(row['part_number'])
                    bqr_key = _normalize_detection_text(row['bqr'])
                    identity = (part_key, bqr_key or f'{table_name}:{row["source_rowid"]}')
                    if identity in seen_improvements:
                        continue
                    seen_improvements.add(identity)
                    if bqr_key:
                        linked_bqrs.add(bqr_key)
                    add_event(
                        'improvement',
                        row['part_number'],
                        row['part_name'],
                        row['brand'],
                        row['email_date'] or row['fallback_date'],
                        quantity=row['quantity'],
                        status=row['improvement_status'],
                    )

            for row in id_rows:
                bqr_key = _normalize_detection_text(row['bqr'])
                if bqr_key and bqr_key in linked_bqrs:
                    continue
                add_event(
                    'sqe',
                    row['part_number'],
                    row['part_name'],
                    row['brand'],
                    row['record_date'],
                    quantity=row['quantity'],
                )
        finally:
            conn.close()

    if os.path.exists(BANCO_DADOS_DB_PATH):
        conn = sqlite3.connect(BANCO_DADOS_DB_PATH, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            if _detection_table_exists(conn, 'BD_Impacto_Master'):
                rows = conn.execute(
                    '''
                    SELECT
                        COALESCE("Part Number", '') AS part_number,
                        COALESCE("Part Name", '') AS part_name,
                        COALESCE("Data", '') AS record_date,
                        COALESCE("Status Melhoria", '') AS improvement_status
                    FROM "BD_Impacto_Master"
                    WHERE TRIM(COALESCE("Part Number", '')) <> ''
                    '''
                ).fetchall()
                for row in rows:
                    add_event(
                        'impact',
                        row['part_number'],
                        row['part_name'],
                        '',
                        row['record_date'],
                        status=row['improvement_status'],
                    )

            if _detection_table_exists(conn, 'bd_impacto_paradas_linha'):
                rows = conn.execute(
                    '''
                    SELECT
                        COALESCE("Part_Number", '') AS part_number,
                        COALESCE("Part_Name", '') AS part_name,
                        COALESCE("Data", '') AS record_date,
                        COALESCE("Tempo", '') AS duration,
                        COALESCE("Status_Melhoria", '') AS improvement_status
                    FROM "bd_impacto_paradas_linha"
                    WHERE TRIM(COALESCE("Part_Number", '')) <> ''
                    '''
                ).fetchall()
                for row in rows:
                    add_event(
                        'stops',
                        row['part_number'],
                        row['part_name'],
                        '',
                        row['record_date'],
                        status=row['improvement_status'],
                        duration_seconds=_detection_duration_seconds(row['duration']),
                    )
        finally:
            conn.close()

    history_keys = [_forecast_month_key(reference_date, offset) for offset in range(-11, 1)]
    future_keys = [_forecast_month_key(reference_date, offset) for offset in range(1, 4)]
    all_keys = history_keys + future_keys
    monthly_source: dict[str, defaultdict[str, float]] = {
        source: defaultdict(float) for source in FORECAST_SOURCE_META
    }
    monthly_replacement_quantity: defaultdict[str, float] = defaultdict(float)
    monthly_stop_seconds: defaultdict[str, float] = defaultdict(float)
    part_monthly: dict[str, defaultdict[str, float]] = defaultdict(lambda: defaultdict(float))
    part_metadata: dict[str, dict] = {}
    part_source_all: dict[str, defaultdict[str, int]] = defaultdict(lambda: defaultdict(int))
    part_source_recent: dict[str, defaultdict[str, int]] = defaultdict(lambda: defaultdict(int))
    part_unresolved: defaultdict[str, int] = defaultdict(int)
    part_stop_seconds: defaultdict[str, int] = defaultdict(int)
    recent_start = reference_date - timedelta(days=90)
    previous_start = reference_date - timedelta(days=180)
    resolved_statuses = {
        'CONCLUIDO', 'IMPROCEDENTE', 'PROBLEMA PROCESSO', 'ENVIADO',
    }

    for event in events:
        source = event['source']
        month_key = event['month']
        monthly_source[source][month_key] += 1
        if source == 'replacement':
            monthly_replacement_quantity[month_key] += event['quantity']
        if source == 'stops':
            monthly_stop_seconds[month_key] += event['duration_seconds']
        part_key = event['part_key']
        part_monthly[part_key][month_key] += 1
        part_source_all[part_key][source] += 1
        metadata = part_metadata.setdefault(part_key, {
            'part_number': event['part_number'],
            'part_name': '',
            'brand': '',
            'last_date': event['date'],
            'recent_events': 0,
            'previous_events': 0,
        })
        if not metadata['part_name'] and event['part_name']:
            metadata['part_name'] = event['part_name']
        if not metadata['brand'] and event['brand']:
            metadata['brand'] = event['brand']
        if event['date'] > metadata['last_date']:
            metadata['last_date'] = event['date']
        if event['date'] >= recent_start:
            metadata['recent_events'] += 1
            part_source_recent[part_key][source] += 1
            normalized_status = _normalize_detection_text(event['status'])
            if source in {'improvement', 'impact', 'stops'} and normalized_status not in resolved_statuses:
                part_unresolved[part_key] += 1
            if source == 'stops':
                part_stop_seconds[part_key] += event['duration_seconds']
        elif event['date'] >= previous_start:
            metadata['previous_events'] += 1

    elapsed_days = max(1, reference_date.day)
    days_in_current_month = monthrange(reference_date.year, reference_date.month)[1]

    def projected_history(month_map: defaultdict[str, float]) -> tuple[list[int], int]:
        observed = [round(month_map[key]) for key in history_keys]
        projected_current = round(observed[-1] / elapsed_days * days_in_current_month)
        model_history = observed[:-1] + [projected_current]
        return observed, projected_current

    source_payload = []
    source_forecasts: dict[str, list[int]] = {}
    source_models: dict[str, dict] = {}
    total_observed = [0 for _ in history_keys]
    total_projected_current = 0
    for source, meta in FORECAST_SOURCE_META.items():
        observed, projected_current = projected_history(monthly_source[source])
        model = _weibull_forecast(observed[:-1] + [projected_current])
        forecast = model['forecast']
        source_forecasts[source] = forecast
        source_models[source] = model
        total_observed = [total + value for total, value in zip(total_observed, observed)]
        total_projected_current += projected_current
        previous_month = observed[-2] if len(observed) > 1 else 0
        delta_pct = round((forecast[0] - previous_month) / max(previous_month, 1) * 100)
        source_payload.append({
            'key': source,
            **meta,
            'observed': observed,
            'projected_current': projected_current,
            'forecast': forecast,
            'next_month': forecast[0],
            'quarter': sum(forecast),
            'previous_month': previous_month,
            'delta_pct': delta_pct,
            'weibull': {
                key: value for key, value in model.items() if key != 'forecast'
            },
        })

    replacement_quantity_observed, replacement_quantity_current = projected_history(
        monthly_replacement_quantity
    )
    replacement_quantity_model = _weibull_forecast(
        replacement_quantity_observed[:-1] + [replacement_quantity_current]
    )
    replacement_quantity_forecast = replacement_quantity_model['forecast']
    stop_seconds_observed, stop_seconds_current = projected_history(monthly_stop_seconds)
    stop_seconds_model = _weibull_forecast(
        stop_seconds_observed[:-1] + [stop_seconds_current]
    )
    stop_seconds_forecast = stop_seconds_model['forecast']
    total_forecast = [
        sum(source_forecasts[source][index] for source in source_forecasts)
        for index in range(3)
    ]
    aggregate_model = _weibull_forecast(
        total_observed[:-1] + [total_projected_current]
    )
    previous_complete = total_observed[-2] if len(total_observed) > 1 else 0
    next_month_delta = round(
        (total_forecast[0] - previous_complete) / max(previous_complete, 1) * 100
    )

    risk_items = []
    risk_distribution = {'Crítico': 0, 'Alto': 0, 'Moderado': 0, 'Baixo': 0}
    for part_key, metadata in part_metadata.items():
        observed = [round(part_monthly[part_key][key]) for key in history_keys]
        projected_current = round(observed[-1] / elapsed_days * days_in_current_month)
        model = _weibull_forecast(observed[:-1] + [projected_current])
        forecast = model['forecast']
        active_months = sum(1 for key in history_keys if part_monthly[part_key][key] > 0)
        recent = metadata['recent_events']
        previous = metadata['previous_events']
        previous_complete_part = observed[-2] if len(observed) > 1 else 0
        trend_ratio = (forecast[0] - previous_complete_part) / max(previous_complete_part, 1)
        weibull_growth = model['beta'] - 1.0
        volume_score = min(35, recent * 3.5)
        trend_score = max(
            0,
            min(18, (weibull_growth * 12) + (4 if forecast[0] > previous_complete_part else 0)),
        )
        recurrence_score = min(20, active_months * 4)
        severity_score = min(
            17,
            (part_source_recent[part_key]['stops'] * 5)
            + (part_source_recent[part_key]['impact'] * 1.2)
            + (part_stop_seconds[part_key] / 3600 * 2),
        )
        pending_score = min(10, part_unresolved[part_key] * 2)
        risk_score = round(min(
            100,
            volume_score + trend_score + recurrence_score + severity_score + pending_score,
        ))
        if risk_score >= 75:
            risk_level = 'Crítico'
        elif risk_score >= 55:
            risk_level = 'Alto'
        elif risk_score >= 35:
            risk_level = 'Moderado'
        else:
            risk_level = 'Baixo'
        risk_distribution[risk_level] += 1
        probability = model['probability_next']
        source_signal = (
            part_source_recent[part_key]
            if sum(part_source_recent[part_key].values())
            else part_source_all[part_key]
        )
        primary_source = max(
            FORECAST_SOURCE_META,
            key=lambda source: source_signal[source],
        )
        risk_items.append({
            'part_number': metadata['part_number'],
            'part_name': metadata['part_name'],
            'brand': metadata['brand'],
            'risk_score': risk_score,
            'risk_level': risk_level,
            'probability': probability,
            'forecast_next': forecast[0],
            'forecast_quarter': sum(forecast),
            'recent_events': recent,
            'previous_events': previous,
            'trend_pct': round(trend_ratio * 100),
            'active_months': active_months,
            'unresolved': part_unresolved[part_key],
            'stop_hours': round(part_stop_seconds[part_key] / 3600, 2),
            'last_occurrence': metadata['last_date'].strftime('%d/%m/%Y'),
            'primary_source': FORECAST_SOURCE_META[primary_source]['label'],
            'sources': dict(part_source_recent[part_key]),
            'weibull': {
                key: value for key, value in model.items() if key != 'forecast'
            },
        })
    risk_items.sort(
        key=lambda item: (
            item['risk_score'],
            item['forecast_next'],
            item['recent_events'],
        ),
        reverse=True,
    )

    quality_pct = round(quality['dated'] / max(quality['candidates'], 1) * 100)
    active_history_months = sum(
        1 for index in range(len(history_keys))
        if any(monthly_source[source][history_keys[index]] for source in monthly_source)
    )
    fitted_models = [
        model for model in source_models.values() if model['history_total'] > 0
    ]
    model_weight = sum(model['history_total'] for model in fitted_models)
    model_fit_pct = round(
        sum(model['fit_pct'] * model['history_total'] for model in fitted_models)
        / max(model_weight, 1)
    )
    history_coverage_pct = round(active_history_months / max(len(history_keys), 1) * 100)
    confidence = round(min(
        97,
        (model_fit_pct * .55) + (quality_pct * .30) + (history_coverage_pct * .15),
    ))
    chart_actual = total_observed + [None, None, None]
    chart_forecast = [None] * (len(history_keys) - 1)
    chart_forecast.extend([total_projected_current, *total_forecast])
    high_risk_count = risk_distribution['Crítico'] + risk_distribution['Alto']

    return {
        'ok': True,
        'generated_at': datetime.now().strftime('%d/%m/%Y %H:%M'),
        'elapsed_ms': round((perf_counter() - started_at) * 1000),
        'reference_date': reference_date.strftime('%d/%m/%Y'),
        'next_month_label': _forecast_month_label(future_keys[0], compact=False),
        'summary': {
            'forecast_next': total_forecast[0],
            'forecast_quarter': sum(total_forecast),
            'previous_complete': previous_complete,
            'next_month_delta_pct': next_month_delta,
            'replacement_bqrs_next': source_forecasts['replacement'][0],
            'replacement_quantity_next': replacement_quantity_forecast[0],
            'replacement_quantity_quarter': sum(replacement_quantity_forecast),
            'improvements_next': source_forecasts['improvement'][0],
            'impacts_next': source_forecasts['impact'][0],
            'stops_next': source_forecasts['stops'][0],
            'stop_hours_next': round(stop_seconds_forecast[0] / 3600, 1),
            'stop_hours_quarter': round(sum(stop_seconds_forecast) / 3600, 1),
            'high_risk_parts': high_risk_count,
            'confidence': confidence,
            'quality_pct': quality_pct,
            'monitored_parts': len(part_metadata),
        },
        'timeline': {
            'keys': all_keys,
            'labels': [_forecast_month_label(key) for key in all_keys],
            'actual': chart_actual,
            'forecast': chart_forecast,
            'current_month_projection': total_projected_current,
            'forecast_values': total_forecast,
        },
        'sources': source_payload,
        'risk': {
            'distribution': risk_distribution,
            'items': risk_items,
            'total_parts': len(risk_items),
        },
        'quality': {
            **quality,
            'quality_pct': quality_pct,
            'history_months': active_history_months,
            'history_window_months': len(history_keys),
            'history_coverage_pct': history_coverage_pct,
            'model_fit_pct': model_fit_pct,
        },
        'weibull': {
            'model': 'Crow-AMSAA',
            'distribution': 'Weibull',
            'aggregate': {
                key: value for key, value in aggregate_model.items() if key != 'forecast'
            },
            'source_parameters': {
                source: {
                    key: value for key, value in model.items() if key != 'forecast'
                }
                for source, model in source_models.items()
            },
            'replacement_quantity': {
                key: value
                for key, value in replacement_quantity_model.items()
                if key != 'forecast'
            },
            'stop_seconds': {
                key: value for key, value in stop_seconds_model.items() if key != 'forecast'
            },
        },
        'methodology': {
            'title': 'Processo Weibull de recorrência (Crow-AMSAA)',
            'description': (
                'A projeção ajusta os parâmetros β (forma) e η (escala) ao histórico '
                'acumulado dos últimos 12 meses. O mês atual é corrigido pelos dias '
                'transcorridos e os próximos períodos são calculados pela diferença da '
                'intensidade acumulada Weibull. β acima de 1 indica recorrência crescente; '
                'abaixo de 1, recorrência decrescente.'
            ),
        },
    }


@bp.get('/testes-dev/houshou-marine')
@login_required
def testes_dev_houshou_marine():
    return render_template('testes_dev/houshou_marine.html', system_name='testes-dev')


@bp.get('/testes-dev/dungeons-and-dragons')
@login_required
def testes_dev_dungeons_and_dragons():
    return render_template('testes_dev/dungeons_and_dragons.html', system_name='testes-dev')


@bp.get('/testes-dev/apis')
@login_required
def testes_dev_apis():
    base_url = request.url_root.rstrip('/')
    return render_template(
        'testes_dev/apis.html',
        system_name='testes-dev',
        bi_base_url=f'{base_url}/api/bi/sqe/galpao',
        bi_token_required=bool((os.environ.get('QAPP_BI_TOKEN') or '').strip()),
    )


@bp.get('/testes-dev/motor-deteccao')
@login_required
def testes_dev_motor_deteccao():
    return render_template(
        'testes_dev/motor_deteccao.html',
        system_name='testes-dev',
    )


@bp.get('/testes-dev/motor-deteccao/api/kpi')
@login_required
def testes_dev_motor_deteccao_kpi():
    return jsonify(_build_detection_kpi())


@bp.get('/testes-dev/motor-deteccao/api/pn-detalhes')
@login_required
def testes_dev_motor_deteccao_part_details():
    try:
        return jsonify(_build_detection_part_details(request.args.get('part_number')))
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400


@bp.get('/testes-dev/kpi-previsao')
@login_required
def testes_dev_kpi_previsao():
    return render_template(
        'testes_dev/kpi_previsao.html',
        system_name='testes-dev',
    )


@bp.get('/testes-dev/kpi-previsao/api/dados')
@login_required
def testes_dev_kpi_previsao_data():
    return jsonify(_build_detection_forecast())


@bp.get('/testes-dev/motor-deteccao/api/ocorrencias')
@login_required
def testes_dev_motor_deteccao_ocorrencias():
    started_at = perf_counter()
    query = _normalize_detection_text(request.args.get('q'))
    limit = max(1, min(30, int(request.args.get('limit') or 12)))
    history = _get_detection_history()
    if query:
        matching = [
            record for record in history
            if any(
                query in record['_norm'].get(field, '')
                for field in (
                    'bqr', 'part_number', 'part_name', 'modo_falha',
                    'descricao_problema', 'modelo', 'lote',
                )
            )
        ]
        matching.sort(
            key=lambda record: (
                record['_norm']['bqr'] == query,
                record['_norm']['part_number'] == query,
                record.get('_date') or date.min,
            ),
            reverse=True,
        )
    else:
        matching = [
            record for record in history
            if record.get('source') == 'SQE atual' and record.get('bqr')
        ]
    return jsonify({
        'ok': True,
        'items': [_detection_search_item(record) for record in matching[:limit]],
        'history_size': len(history),
        'elapsed_ms': round((perf_counter() - started_at) * 1000),
    })


@bp.post('/testes-dev/motor-deteccao/api/analisar')
@login_required
def testes_dev_motor_deteccao_analisar():
    started_at = perf_counter()
    payload = request.get_json(silent=True) or {}
    history = _get_detection_history()
    query = _build_detection_query(payload, history)
    if not query['_part_number_key']:
        return jsonify({
            'ok': False,
            'error': 'Informe um Part Number para consultar o historico.',
        }), 400
    options = payload.get('filters') if isinstance(payload.get('filters'), dict) else {}
    result = _analyze_detection_history(query, history, options)
    top_match = result.get('top_match') or {}
    query_signature = _detection_query_signature(query)
    result['feedback_context'] = {
        'query_signature': query_signature,
        'query_bqr': query.get('bqr', ''),
        'match_bqr': top_match.get('bqr', ''),
        'match_source': top_match.get('source', ''),
        'score': top_match.get('score', 0),
    }
    result['feedback_summary'] = _detection_feedback_summary(
        query_signature,
        str(top_match.get('bqr') or ''),
    )
    result['elapsed_ms'] = round((perf_counter() - started_at) * 1000)
    return jsonify(result)


@bp.post('/testes-dev/motor-deteccao/api/feedback')
@login_required
def testes_dev_motor_deteccao_feedback():
    payload = request.get_json(silent=True) or {}
    verdict = str(payload.get('verdict') or '').strip().lower()
    if verdict not in {'reincidencia', 'nao_reincidencia'}:
        return jsonify({'ok': False, 'error': 'Classificacao de feedback invalida.'}), 400
    query_signature = str(payload.get('query_signature') or '').strip()
    if not re.fullmatch(r'[a-f0-9]{24}', query_signature):
        return jsonify({'ok': False, 'error': 'Contexto da analise invalido.'}), 400
    os.makedirs(os.path.dirname(CORE_DB_PATH), exist_ok=True)
    conn = sqlite3.connect(CORE_DB_PATH, timeout=30)
    try:
        _ensure_detection_feedback_table(conn)
        conn.execute(
            '''
            INSERT INTO testes_dev_detection_feedback (
                created_at, username, query_signature, query_bqr, match_bqr,
                match_source, score, verdict, notes, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''',
            (
                datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                str(session.get('username') or '').strip(),
                query_signature,
                str(payload.get('query_bqr') or '').strip(),
                str(payload.get('match_bqr') or '').strip(),
                str(payload.get('match_source') or '').strip(),
                int(payload.get('score') or 0),
                verdict,
                str(payload.get('notes') or '').strip()[:500],
                json.dumps(payload.get('analysis') or {}, ensure_ascii=False)[:20000],
            ),
        )
        conn.commit()
        summary = _detection_feedback_summary(
            query_signature,
            str(payload.get('match_bqr') or '').strip(),
        )
        return jsonify({'ok': True, 'summary': summary})
    finally:
        conn.close()


def _demo_tracking(kind: str) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    if kind == 'container':
        return {
            'ok': True,
            'demo': True,
            'kind': 'container',
            'identifier': 'DEMO-CONTAINER',
            'title': 'Lote CBU - Demonstracao',
            'subtitle': 'Container em transito para o Porto de Santos',
            'status': 'Em transito maritimo',
            'progress': 72,
            'position': {'latitude': -19.724, 'longitude': -31.641},
            'vessel': {'name': 'QAPP OCEAN', 'imo': '9876543', 'mmsi': '710000001'},
            'speed': 15.4,
            'course': 231,
            'updated_at': now,
            'origin': {'name': 'Shanghai', 'country': 'CN', 'latitude': 31.2304, 'longitude': 121.4737},
            'destination': {'name': 'Santos', 'country': 'BR', 'latitude': -23.9608, 'longitude': -46.3336},
            'route': [
                {'name': 'Shanghai', 'latitude': 31.2304, 'longitude': 121.4737, 'actual': True},
                {'name': 'Singapore', 'latitude': 1.264, 'longitude': 103.84, 'actual': True},
                {'name': 'Cape Town', 'latitude': -33.91, 'longitude': 18.42, 'actual': True},
                {'name': 'Posicao atual', 'latitude': -19.724, 'longitude': -31.641, 'actual': True},
                {'name': 'Santos', 'latitude': -23.9608, 'longitude': -46.3336, 'actual': False},
            ],
            'events': [
                {'label': 'Carregado no navio', 'location': 'Shanghai', 'actual': True},
                {'label': 'Transbordo concluido', 'location': 'Singapore', 'actual': True},
                {'label': 'Passagem registrada', 'location': 'Cape Town', 'actual': True},
                {'label': 'Chegada estimada', 'location': 'Santos', 'actual': False},
            ],
            'source': 'Demonstracao QAPP',
        }
    return {
        'ok': True,
        'demo': True,
        'kind': 'vessel',
        'identifier': 'IMO 9876543',
        'title': 'QAPP OCEAN',
        'subtitle': 'Navio de carga / AIS demonstrativo',
        'status': 'Em navegacao',
        'position': {'latitude': -16.238, 'longitude': -27.714},
        'vessel': {'name': 'QAPP OCEAN', 'imo': '9876543', 'mmsi': '710000001'},
        'speed': 16.1,
        'course': 228,
        'heading': 229,
        'updated_at': now,
        'destination': {'name': 'Santos', 'country': 'BR', 'latitude': -23.9608, 'longitude': -46.3336},
        'route': [
            {'name': 'Ultimo porto', 'latitude': -33.91, 'longitude': 18.42, 'actual': True},
            {'name': 'Posicao atual', 'latitude': -16.238, 'longitude': -27.714, 'actual': True},
            {'name': 'Santos', 'latitude': -23.9608, 'longitude': -46.3336, 'actual': False},
        ],
        'source': 'Demonstracao QAPP',
    }


def _normalize_vessel(payload: object, identifier: str) -> dict:
    if isinstance(payload, dict) and payload.get('error'):
        raise ValueError(str(payload.get('error')))
    rows = payload if isinstance(payload, list) else []
    if not rows or not isinstance(rows[0], dict):
        raise LookupError('Nenhuma posicao AIS foi encontrada para este navio.')
    row = rows[0]
    ais = row.get('AIS') if isinstance(row.get('AIS'), dict) else row
    voyage = row.get('VOYAGE') if isinstance(row.get('VOYAGE'), dict) else {}
    latitude = _number(ais.get('LATITUDE'), None)
    longitude = _number(ais.get('LONGITUDE'), None)
    if latitude is None or longitude is None:
        raise LookupError('O navio foi localizado, mas nao possui coordenadas AIS disponiveis.')
    destination_name = str(ais.get('DESTINATION') or '').strip()
    route = []
    if voyage.get('LASTPORT'):
        route.append({'name': str(voyage['LASTPORT']), 'actual': True})
    route.append({'name': 'Posicao atual', 'latitude': latitude, 'longitude': longitude, 'actual': True})
    return {
        'ok': True,
        'demo': False,
        'kind': 'vessel',
        'identifier': identifier,
        'title': str(ais.get('NAME') or identifier),
        'subtitle': f"IMO {ais.get('IMO') or '-'} / MMSI {ais.get('MMSI') or '-'}",
        'status': 'Posicao AIS recebida',
        'position': {'latitude': latitude, 'longitude': longitude},
        'vessel': {'name': ais.get('NAME'), 'imo': ais.get('IMO'), 'mmsi': ais.get('MMSI')},
        'speed': _number(ais.get('SPEED')),
        'course': _number(ais.get('COURSE')),
        'heading': _number(ais.get('HEADING')),
        'updated_at': str(ais.get('TIMESTAMP') or ''),
        'destination': {'name': destination_name, 'locode': ais.get('LOCODE')} if destination_name else {},
        'eta': str(ais.get('ETA') or ais.get('ETA_AIS') or ''),
        'zone': str(ais.get('ZONE') or ''),
        'route': route,
        'source': 'VesselFinder AIS',
    }


def _normalize_container(payload: object, identifier: str, http_status: int) -> dict:
    data = payload if isinstance(payload, dict) else {}
    status = str(data.get('status') or '').lower()
    if http_status == 202 or status in {'queued', 'processing'}:
        return {
            'ok': True,
            'pending': True,
            'kind': 'container',
            'identifier': identifier,
            'status': 'Consulta em processamento',
            'message': 'O provedor esta consultando a companhia maritima. Atualize apos 60 segundos.',
            'source': 'VesselFinder Container Tracking',
        }
    if http_status >= 400 or status == 'error':
        raise ValueError(str(data.get('errorDescription') or data.get('error') or 'Falha ao rastrear o container.'))
    general = data.get('general') if isinstance(data.get('general'), dict) else {}
    current = general.get('currentLocation') if isinstance(general.get('currentLocation'), dict) else {}
    vessel = current.get('vessel') if isinstance(current.get('vessel'), dict) else {}
    latitude = _number(vessel.get('latitude'), None)
    longitude = _number(vessel.get('longitude'), None)
    origin = general.get('origin') if isinstance(general.get('origin'), dict) else {}
    destination = general.get('destination') if isinstance(general.get('destination'), dict) else {}
    schedule = data.get('schedule') if isinstance(data.get('schedule'), list) else []
    route = []
    events = []
    for stop in schedule:
        if not isinstance(stop, dict):
            continue
        stop_events = [event for event in stop.get('events', []) if isinstance(event, dict)]
        route.append({
            'name': stop.get('name') or stop.get('locode') or 'Parada',
            'latitude': _number(stop.get('latitude'), None),
            'longitude': _number(stop.get('longitude'), None),
            'actual': any(bool(event.get('actual')) for event in stop_events),
        })
        for event in stop_events:
            events.append({
                'label': event.get('description') or event.get('code') or 'Evento',
                'location': stop.get('name') or stop.get('locode') or '',
                'actual': bool(event.get('actual')),
                'date': _timestamp_from_epoch(event.get('date')),
            })
    if latitude is not None and longitude is not None:
        route.append({'name': 'Posicao atual', 'latitude': latitude, 'longitude': longitude, 'actual': True})
    position = {'latitude': latitude, 'longitude': longitude} if latitude is not None and longitude is not None else None
    return {
        'ok': True,
        'demo': False,
        'kind': 'container',
        'identifier': general.get('containerNumber') or identifier,
        'title': general.get('containerNumber') or identifier,
        'subtitle': str(general.get('carrier') or 'Container maritimo'),
        'status': 'Em acompanhamento',
        'progress': _number(general.get('progress')),
        'position': position,
        'vessel': {'name': vessel.get('name'), 'imo': vessel.get('imo'), 'mmsi': vessel.get('mmsi')},
        'speed': _number(vessel.get('speed')),
        'course': _number(vessel.get('course')),
        'updated_at': _timestamp_from_epoch(vessel.get('aisTimestamp') or general.get('updatedAt')),
        'origin': origin,
        'destination': destination,
        'route': route,
        'events': events[-8:],
        'source': 'VesselFinder Container Tracking',
    }


@bp.get('/testes-dev/acompanhamento-maritimo')
@login_required
def testes_dev_acompanhamento_maritimo():
    return render_template(
        'testes_dev/acompanhamento_maritimo.html',
        system_name='testes-dev',
        vessel_provider_ready=bool(os.getenv(VESSEL_API_KEY_ENV)),
        container_provider_ready=bool(os.getenv(CONTAINER_API_KEY_ENV)),
    )


@bp.get('/testes-dev/acompanhamento-maritimo/api/rastrear')
@login_required
def testes_dev_acompanhamento_maritimo_track():
    demo_kind = str(request.args.get('demo') or '').strip().lower()
    if demo_kind in {'vessel', 'container'}:
        return jsonify(_demo_tracking(demo_kind))

    raw_query = str(request.args.get('q') or '').strip().upper()
    identifier = re.sub(r'\s+', '', raw_query)
    if not identifier or len(identifier) > 30 or not re.fullmatch(r'[A-Z0-9-]+', identifier):
        return jsonify({'ok': False, 'error': 'Informe um IMO, MMSI ou numero de container valido.'}), 400

    if CONTAINER_PATTERN.fullmatch(identifier):
        api_key = os.getenv(CONTAINER_API_KEY_ENV, '').strip()
        if not api_key:
            return jsonify({
                'ok': False,
                'code': 'provider_not_configured',
                'error': 'O rastreamento real de containers ainda nao possui credencial configurada.',
            }), 503
        url = (
            'https://container.vesselfinder.com/api/1.0/container/'
            f'{quote(api_key, safe="")}/{quote(identifier, safe="")}/AUTO'
        )
        try:
            status, payload = _fetch_json(url)
            return jsonify(_normalize_container(payload, identifier, status))
        except (ValueError, LookupError, RuntimeError) as exc:
            return jsonify({'ok': False, 'error': str(exc)}), 502

    vessel_number = identifier[3:] if identifier.startswith('IMO') else identifier
    if not vessel_number.isdigit() or len(vessel_number) not in {7, 9}:
        return jsonify({'ok': False, 'error': 'Use um numero IMO de 7 digitos, MMSI de 9 digitos ou container de 11 caracteres.'}), 400
    api_key = os.getenv(VESSEL_API_KEY_ENV, '').strip()
    if not api_key:
        return jsonify({
            'ok': False,
            'code': 'provider_not_configured',
            'error': 'O rastreamento AIS real ainda nao possui credencial configurada.',
        }), 503
    query_param = 'imo' if len(vessel_number) == 7 else 'mmsi'
    url = 'https://api.vesselfinder.com/vessels?' + urlencode({
        'userkey': api_key,
        query_param: vessel_number,
        'format': 'json',
        'extradata': 'voyage',
        'errormode': 409,
    })
    try:
        _, payload = _fetch_json(url)
        return jsonify(_normalize_vessel(payload, identifier))
    except (ValueError, LookupError, RuntimeError) as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 502
