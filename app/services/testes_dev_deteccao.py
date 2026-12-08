"""Regras de negocio de testes_dev_deteccao (sem HTTP).

Usado pelas rotas em app/routes/testes_dev_deteccao.py; pode ser testado sem Flask."""
from __future__ import annotations

import json

from app import detection_engine as engine

FEEDBACK_TABLE = 'testes_dev_detection_feedback'


def _feedback_for(index: engine.DetectionIndex, signature: str, *, _ensure_feedback_table, get_conn) -> dict[str, str]:
    """Último veredito por BQR comparado, convertido para as chaves das ocorrências."""
    conn = get_conn('core')
    try:
        _ensure_feedback_table(conn)
        conn.commit()
        rows = conn.execute(
            f'SELECT match_bqr, verdict FROM {FEEDBACK_TABLE} WHERE query_signature = ? ORDER BY id', (signature,),
        ).fetchall()
    finally:
        conn.close()
    result: dict[str, str] = {}
    for match_bqr, verdict in (tuple(row) for row in rows):
        for occ in index.by_bqr.get(engine.norm_text(match_bqr), []):
            result[occ.key] = verdict
    return result


def registrar_feedback(payload: dict, usuario: str, *, get_conn, ensure_feedback_table, indice, agora):
    """Grava o feedback "é / não é reincidência" de uma ocorrência comparada. Devolve (corpo, status)."""
    verdict = str(payload.get('verdict') or '').strip().lower()
    if verdict not in {'reincidencia', 'nao_reincidencia'}:
        return {'ok': False, 'error': 'Classificação inválida.'}, 400
    signature = str(payload.get('signature') or '').strip()
    if len(signature) != 24 or any(ch not in '0123456789abcdef' for ch in signature):
        return {'ok': False, 'error': 'Contexto da análise inválido. Refaça a análise.'}, 400
    index = indice()
    match = index.by_key.get(str(payload.get('match_key') or ''))
    if match is None or not match.bqr:
        return {'ok': False, 'error': 'Ocorrência comparada não encontrada.'}, 404
    notes = str(payload.get('notes') or '').strip()[:500]
    conn = get_conn('core')
    try:
        ensure_feedback_table(conn)
        conn.execute(
            f'''INSERT INTO {FEEDBACK_TABLE}
                (created_at, username, query_signature, query_bqr, match_bqr, match_source, score, verdict, notes, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (agora().isoformat(), str(usuario or ''), signature,
             str(payload.get('query_bqr') or '')[:60], match.bqr, match.source,
             int(payload.get('score') or 0), verdict, notes,
             json.dumps({'versao': 2, 'match_key': match.key}, ensure_ascii=False)),
        )
        conn.commit()
    finally:
        conn.close()
    label = 'Marcado como reincidência.' if verdict == 'reincidencia' else 'Marcado como não reincidência.'
    return {'ok': True, 'message': label, 'verdict': verdict}, 200
