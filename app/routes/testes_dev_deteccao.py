"""Testes DEV › Motor de Detecção (v2): alertas automáticos e análise de reincidência.

A regra fica em app/detection_engine.py (somente leitura dos bancos sqe e banco_dados).
Única gravação: o feedback "é / não é reincidência" em testes_dev_detection_feedback (core).
"""
from __future__ import annotations

import hashlib
import json

from flask import jsonify, render_template, request, session

from app import detection_engine as engine
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.timezone_utils import brasilia_now

FEEDBACK_TABLE = 'testes_dev_detection_feedback'
WINDOWS = (7, 30, 90)


def _ensure_feedback_table(conn) -> None:
    # Mesma tabela da versão anterior do motor: o feedback já registrado é preservado.
    conn.execute(f'''
        CREATE TABLE IF NOT EXISTS {FEEDBACK_TABLE} (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, username TEXT,
            query_signature TEXT NOT NULL, query_bqr TEXT, match_bqr TEXT, match_source TEXT,
            score INTEGER, verdict TEXT NOT NULL, notes TEXT, payload_json TEXT)''')
    conn.execute(f'CREATE INDEX IF NOT EXISTS idx_detection_feedback_pair ON {FEEDBACK_TABLE}(query_signature, match_bqr)')


def query_signature(query: engine.Occurrence) -> str:
    basis = f'bqr:{engine.norm_text(query.bqr)}' if query.bqr else (
        f'manual:{query.pn}|{query.modo}|{" ".join(sorted(set(query.tokens)))}')
    return hashlib.sha256(basis.encode('utf-8')).hexdigest()[:24]


def _feedback_for(index: engine.DetectionIndex, signature: str) -> dict[str, str]:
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


def _window() -> int:
    try:
        value = int(request.args.get('janela') or 30)
    except ValueError:
        value = 30
    return value if value in WINDOWS else 30


@bp.get('/testes-dev/motor-deteccao')
@login_required
def testes_dev_motor_deteccao():
    return render_template('testes_dev/motor_deteccao.html', system_name='testes-dev', windows=WINDOWS,
                           weights=engine.WEIGHTS, factor_labels=engine.FACTOR_LABELS)


@bp.get('/testes-dev/motor-deteccao/api/resumo')
@login_required
def testes_dev_motor_deteccao_resumo():
    return jsonify({'ok': True, **engine.get_index().stats()})


@bp.get('/testes-dev/motor-deteccao/api/alertas')
@login_required
def testes_dev_motor_deteccao_alertas():
    sources = engine.SOURCE_GROUPS.get(str(request.args.get('fonte') or '').strip().lower())
    today = brasilia_now().date()
    result = engine.detect_alerts(engine.get_index(), today=today, window_days=_window(), sources=sources)
    return jsonify({'ok': True, **result})


@bp.get('/testes-dev/motor-deteccao/api/buscar')
@login_required
def testes_dev_motor_deteccao_buscar():
    return jsonify({'ok': True, 'items': engine.search(engine.get_index(), request.args.get('q') or '')})


@bp.get('/testes-dev/motor-deteccao/api/analisar')
@login_required
def testes_dev_motor_deteccao_analisar():
    index = engine.get_index()
    payload = {key: request.args.get(key) for key in (
        'key', 'bqr', 'part_number', 'part_name', 'modo_falha', 'descricao', 'modelo', 'lote', 'local', 'data')}
    query, error = engine.query_from_payload(index, payload)
    if query is None:
        return jsonify({'ok': False, 'error': error}), 400
    signature = query_signature(query)
    result = engine.analyze(index, query, _feedback_for(index, signature))
    return jsonify({'ok': True, 'signature': signature, **result})


@bp.post('/testes-dev/motor-deteccao/api/feedback')
@login_required
def testes_dev_motor_deteccao_feedback():
    payload = request.get_json(silent=True) or {}
    verdict = str(payload.get('verdict') or '').strip().lower()
    if verdict not in {'reincidencia', 'nao_reincidencia'}:
        return jsonify({'ok': False, 'error': 'Classificação inválida.'}), 400
    signature = str(payload.get('signature') or '').strip()
    if len(signature) != 24 or any(ch not in '0123456789abcdef' for ch in signature):
        return jsonify({'ok': False, 'error': 'Contexto da análise inválido. Refaça a análise.'}), 400
    index = engine.get_index()
    match = index.by_key.get(str(payload.get('match_key') or ''))
    if match is None or not match.bqr:
        return jsonify({'ok': False, 'error': 'Ocorrência comparada não encontrada.'}), 404
    notes = str(payload.get('notes') or '').strip()[:500]
    conn = get_conn('core')
    try:
        _ensure_feedback_table(conn)
        conn.execute(
            f'''INSERT INTO {FEEDBACK_TABLE}
                (created_at, username, query_signature, query_bqr, match_bqr, match_source, score, verdict, notes, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (brasilia_now().isoformat(), str(session.get('username') or ''), signature,
             str(payload.get('query_bqr') or '')[:60], match.bqr, match.source,
             int(payload.get('score') or 0), verdict, notes,
             json.dumps({'versao': 2, 'match_key': match.key}, ensure_ascii=False)),
        )
        conn.commit()
    finally:
        conn.close()
    label = 'Marcado como reincidência.' if verdict == 'reincidencia' else 'Marcado como não reincidência.'
    return jsonify({'ok': True, 'message': label, 'verdict': verdict})
