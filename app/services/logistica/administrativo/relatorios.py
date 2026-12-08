"""Regras de negocio de logistica > administrativo > relatorios (sem HTTP).

Usado pelas rotas em app/routes/logistica/administrativo/relatorios.py; pode ser testado sem Flask."""
from __future__ import annotations

import unicodedata

from app.services.sqe.administrativo.relatorios import _translate_batch
from app.timezone_utils import brasilia_timestamp
import os


def _canonical_log_tipo(value: str) -> str:
    raw = unicodedata.normalize('NFKD', str(value or '')).encode('ascii', 'ignore').decode('ascii').strip().lower()
    if raw in {'log i', 'logi'} or raw.startswith('melh') or raw.startswith('improv'):
        return 'LOG I'
    if raw in {'log c', 'logc'} or raw.startswith('repo') or raw.startswith('claim'):
        return 'LOG C'
    if raw.startswith('cancel'):
        return 'CANCELADO'
    return str(value or '').strip().upper()


def _translate_text_or_original(value: str, source: str = 'auto', target: str = 'en') -> str:
    text = str(value or '').strip()
    if not text:
        return ''
    try:
        translated = _translate_batch([text], source=source, target=target)
        return str((translated or [text])[0] or text)
    except Exception:
        return text


def _normalize_report_scope(value: str) -> str:
    raw = unicodedata.normalize('NFKD', str(value or '')).encode('ascii', 'ignore').decode('ascii').strip().lower()
    if raw in {'enviados', 'gerados', 'sent'}:
        return 'enviados'
    if raw in {'pendencias', 'pendentes', 'pending'}:
        return 'pendencias'
    return 'todos'

STATUS_TABLE = 'relatorios_status_logistica'

REPORT_IMAGE_CELL_MAP = {
    'pack_list': 'C13',
    'embalagem': 'E13',
    'evidencias': 'E14',
}


def _find_template_path(*, TEMPLATE_DIR, TEMPLATE_PATH) -> str:
    try:
        if os.path.isfile(TEMPLATE_PATH):
            return TEMPLATE_PATH
        if not os.path.isdir(TEMPLATE_DIR):
            return ''
        for name in os.listdir(TEMPLATE_DIR):
            normalized = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode('ascii').lower().strip()
            if normalized.startswith('template_logistica'):
                candidate = os.path.abspath(os.path.join(TEMPLATE_DIR, name))
                if os.path.isfile(candidate):
                    return candidate
        return ''
    except Exception:
        return ''


def _report_evidence_dir(bqr: str, tipo_id: str, *, _resolve_evidence_target_dir) -> str:
    try:
        folder_path, _tipo_dir = _resolve_evidence_target_dir(bqr or '', tipo_id or '')
    except Exception:
        return ''
    return folder_path if os.path.isdir(folder_path) else ''


def _collect_report_image_placements(bqr: str, tipo_id: str, *, _log_report_image_event, _report_collect_grid_placements, _report_evidence_dir, _report_image_paths_by_prefix) -> list[dict]:
    evidence_dir = _report_evidence_dir(bqr, tipo_id)
    if not evidence_dir:
        _log_report_image_event('warning', 'Relatorio da Logistica sem pasta de evidencia para o BQR', bqr=bqr, tipo_id=tipo_id)
        return []

    grouped_images = {
        'pack_list': _report_image_paths_by_prefix(evidence_dir, ('pack',)),
        'embalagem': _report_image_paths_by_prefix(evidence_dir, ('package',)),
        'evidencias': _report_image_paths_by_prefix(evidence_dir, ('evidence', 'evidencia', 'evidencias', 'evd')),
    }
    grouped_counts = {group_key: len(paths or []) for group_key, paths in grouped_images.items()}
    _log_report_image_event('info', 'Relatorio da Logistica encontrou imagens de evidencia', bqr=bqr, tipo_id=tipo_id, evidence_dir=evidence_dir, groups=grouped_counts)

    placements: list[dict] = []
    placements.extend(_report_collect_grid_placements(grouped_images['pack_list'], 'C13', 220, 135, 'Pack List', max_cols=2))
    placements.extend(_report_collect_grid_placements(grouped_images['embalagem'], 'E13', 220, 135, 'Embalagem', max_cols=2))
    placements.extend(_report_collect_grid_placements(grouped_images['evidencias'], 'E14', 220, 135, 'Evidencia', max_cols=2))

    placement_prefix_map = {
        'pack_list': 'Pack List',
        'embalagem': 'Embalagem',
        'evidencias': 'Evidencia',
    }

    for group_key, cell_ref in REPORT_IMAGE_CELL_MAP.items():
        name_prefix = placement_prefix_map[group_key]
        _log_report_image_event(
            'info',
            'Relatorio da Logistica preparou imagens para injecao no XLSX',
            bqr=bqr,
            tipo_id=tipo_id,
            group=group_key,
            cell=cell_ref,
            source_count=len(grouped_images.get(group_key) or []),
            placement_count=len([placement for placement in placements if str(placement.get('name') or '').startswith(name_prefix)]),
        )
    return placements


def _mark_relatorio_generated(rid: int, *, _ensure_relatorio_status_table, _get_conn) -> None:
    if not rid:
        return
    _ensure_relatorio_status_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"UPDATE {STATUS_TABLE} SET generated_at=?, generated_count=COALESCE(generated_count,0)+1 WHERE rid=?",
            (brasilia_timestamp(), int(rid)),
        )
        if cur.rowcount == 0:
            cur.execute(
                f"INSERT INTO {STATUS_TABLE} (rid, generated_at, generated_count, downloaded_at, downloaded_count) VALUES (?, ?, 1, '', 0)",
                (int(rid), brasilia_timestamp()),
            )
        conn.commit()
    finally:
        conn.close()


def _mark_relatorio_downloaded(rid: int, *, _ensure_relatorio_status_table, _get_conn) -> None:
    if not rid:
        return
    _ensure_relatorio_status_table()
    conn = _get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            f"UPDATE {STATUS_TABLE} SET downloaded_at=?, downloaded_count=COALESCE(downloaded_count,0)+1 WHERE rid=?",
            (brasilia_timestamp(), int(rid)),
        )
        if cur.rowcount == 0:
            cur.execute(
                f"INSERT INTO {STATUS_TABLE} (rid, generated_at, generated_count, downloaded_at, downloaded_count) VALUES (?, '', 0, ?, 1)",
                (int(rid), brasilia_timestamp()),
            )
        conn.commit()
    finally:
        conn.close()
