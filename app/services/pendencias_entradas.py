"""Reclamações > Pendências: leitura e normalização das entradas de pendência (sem HTTP).

Compartilhado por SQE e Logística. Os rótulos e a ordem dos tipos chegam por parâmetro (cada sistema tem os seus)."""
from __future__ import annotations

import json
import sqlite3

from app.common.reclamacoes import PENDENCIA_TYPE_EVIDENCIA, PENDENCIA_TYPE_INFO, normalize_pendencia_type as _normalize_pendencia_type
from app.common.text import normalize_token as _normalize_token


def _normalize_pendencia_item_for_type(item_pendencia: str, tipo_pendencia: str, *, PENDENCIA_EVIDENCE_TOKEN_MAP, PENDENCIA_FIELD_TOKEN_MAP) -> str:
    item = _normalize_token(item_pendencia)
    if _normalize_pendencia_type(tipo_pendencia) == PENDENCIA_TYPE_EVIDENCIA:
        return PENDENCIA_EVIDENCE_TOKEN_MAP.get(item, '')
    if _normalize_pendencia_type(tipo_pendencia) == PENDENCIA_TYPE_INFO:
        return PENDENCIA_FIELD_TOKEN_MAP.get(item, '')
    return ''


def _normalize_pendencias_payload(raw_pendencias, fallback_tipo: str = '', fallback_item: str = '', *, PENDENCIA_TYPE_LABELS, PENDENCIA_TYPE_ORDER, _normalize_pendencia_item_for_type) -> list[dict]:
    pendencias_in = raw_pendencias if isinstance(raw_pendencias, list) else []
    if not pendencias_in and (fallback_tipo or fallback_item):
        pendencias_in = [{
            'tipo_pendencia': fallback_tipo,
            'item_pendencia': fallback_item,
        }]

    grouped_items: dict[str, list[str]] = {}
    for entry in pendencias_in:
        if not isinstance(entry, dict):
            continue

        tipo = _normalize_pendencia_type(entry.get('tipo_pendencia') or entry.get('tipo') or '')
        if not tipo:
            continue

        raw_items = entry.get('itens_pendencia')
        if raw_items is None:
            raw_items = entry.get('items')
        if raw_items is None:
            raw_item = entry.get('item_pendencia') or entry.get('item') or ''
            raw_items = [raw_item] if raw_item else []
        elif isinstance(raw_items, str):
            raw_items = [part.strip() for part in raw_items.split(',') if part.strip()]
        elif not isinstance(raw_items, list):
            raw_items = [raw_items]

        normalized_items: list[str] = []
        for raw_item in raw_items:
            item = _normalize_pendencia_item_for_type(raw_item, tipo)
            if item and item not in normalized_items:
                normalized_items.append(item)

        if not normalized_items:
            raise ValueError(f'Selecione ao menos um item para {PENDENCIA_TYPE_LABELS.get(tipo, tipo)}.')

        grouped_items.setdefault(tipo, [])
        for item in normalized_items:
            if item not in grouped_items[tipo]:
                grouped_items[tipo].append(item)

    ordered_entries = [
        {
            'tipo_pendencia': tipo,
            'itens_pendencia': grouped_items[tipo],
        }
        for tipo in PENDENCIA_TYPE_ORDER
        if grouped_items.get(tipo)
    ]

    if not ordered_entries:
        raise ValueError('Selecione ao menos um tipo de pendência e um ou mais itens para cada tipo selecionado.')

    return ordered_entries


def _serialize_pendencia_entries(entries: list[dict], *, PENDENCIA_TYPE_LABELS, _normalize_pendencia_item_for_type, _item_options_for_type) -> list[dict]:
    serialized: list[dict] = []
    for entry in entries:
        tipo = _normalize_pendencia_type(entry.get('tipo_pendencia') or '')
        if not tipo:
            continue
        option_map = _item_options_for_type(tipo)
        itens = []
        for item in entry.get('itens_pendencia') or []:
            normalized = _normalize_pendencia_item_for_type(item, tipo)
            if normalized and normalized not in itens:
                itens.append(normalized)
        if not itens:
            continue
        serialized.append({
            'tipo_pendencia': tipo,
            'tipo_pendencia_label': PENDENCIA_TYPE_LABELS.get(tipo, tipo),
            'itens_pendencia': itens,
            'itens_pendencia_labels': [option_map.get(item, item) for item in itens],
        })
    return serialized


def _load_pendencia_entries_from_row(row: sqlite3.Row | dict | None, *, _normalize_pendencias_payload) -> list[dict]:
    if not row:
        return []

    keys = row.keys() if hasattr(row, 'keys') else row.keys()
    raw_json = row['pendencias_json'] if 'pendencias_json' in keys else ''
    if raw_json:
        try:
            loaded = json.loads(raw_json)
            return _normalize_pendencias_payload(loaded)
        except Exception:
            pass

    fallback_tipo = row['tipo_pendencia'] if 'tipo_pendencia' in keys else ''
    fallback_item = row['item_pendencia'] if 'item_pendencia' in keys else ''
    try:
        return _normalize_pendencias_payload([], fallback_tipo, fallback_item)
    except ValueError:
        return []


def _pendencia_entries_summary(entries: list[dict], *, _serialize_pendencia_entries) -> dict:
    serialized = _serialize_pendencia_entries(entries)
    if not serialized:
        return {
            'pendencias': [],
            'tipo_pendencia': '',
            'tipo_pendencia_label': '',
            'item_pendencia': '',
            'item_pendencia_label': '',
            'tipos_pendencia': [],
            'tipos_pendencia_labels': [],
            'itens_pendencia': [],
            'itens_pendencia_labels': [],
        }

    tipos = [entry['tipo_pendencia'] for entry in serialized]
    tipos_labels = [entry['tipo_pendencia_label'] for entry in serialized]
    itens: list[str] = []
    itens_labels: list[str] = []
    resumo_itens: list[str] = []
    for entry in serialized:
        itens.extend(entry['itens_pendencia'])
        itens_labels.extend(entry['itens_pendencia_labels'])
        resumo_itens.append(f"{entry['tipo_pendencia_label']}: {', '.join(entry['itens_pendencia_labels'])}")

    first_entry = serialized[0]
    first_item = first_entry['itens_pendencia'][0] if first_entry['itens_pendencia'] else ''

    return {
        'pendencias': serialized,
        'tipo_pendencia': first_entry['tipo_pendencia'],
        'tipo_pendencia_label': ' + '.join(tipos_labels),
        'item_pendencia': first_item,
        'item_pendencia_label': ' | '.join(resumo_itens),
        'tipos_pendencia': tipos,
        'tipos_pendencia_labels': tipos_labels,
        'itens_pendencia': itens,
        'itens_pendencia_labels': itens_labels,
    }


def _pendencia_status_payload_from_row(row: sqlite3.Row | dict | None, *, _load_pendencia_entries_from_row, _pendencia_entries_summary) -> dict:
    if not row:
        return {
            'bqr': '',
            'status': '',
            'has_open': False,
            'pendencias': [],
            'resumo': '',
        }

    summary = _pendencia_entries_summary(_load_pendencia_entries_from_row(row))
    serialized_entries = summary['pendencias']
    resumo = ' | '.join(
        f"{entry['tipo_pendencia_label']}: {', '.join(entry['itens_pendencia_labels'])}"
        for entry in serialized_entries
        if entry.get('itens_pendencia_labels')
    )
    status = str(row['status'] or '').strip().upper() if hasattr(row, '__getitem__') else ''
    return {
        'bqr': row['bqr'] if hasattr(row, '__getitem__') else '',
        'status': status,
        'has_open': status == 'ABERTA',
        'pendencias': serialized_entries,
        'resumo': resumo,
    }
