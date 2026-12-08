"""Testes DEV › Motor de Detecção (v2): alertas automáticos e análise de reincidência.

A regra fica em app/detection_engine.py (somente leitura dos bancos sqe e banco_dados).
Única gravação: o feedback "é / não é reincidência" em testes_dev_detection_feedback (core).
"""
from __future__ import annotations

import hashlib

from flask import jsonify, render_template, request, session

from app import detection_engine as engine
from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.web import responder
from app.timezone_utils import brasilia_now
from app.schema import schema_testes_dev as _schema_testes_dev
from app.services import testes_dev_deteccao as _servico

WINDOWS = (7, 30, 90)


def _ensure_feedback_table(conn) -> None:
    # DDL em app/schema/schema_testes_dev.py
    _schema_testes_dev.ensure_feedback_table(conn)


def query_signature(query: engine.Occurrence) -> str:
    basis = f'bqr:{engine.norm_text(query.bqr)}' if query.bqr else (
        f'manual:{query.pn}|{query.modo}|{" ".join(sorted(set(query.tokens)))}')
    return hashlib.sha256(basis.encode('utf-8')).hexdigest()[:24]


def _feedback_for(index: engine.DetectionIndex, signature: str) -> dict[str, str]:
    return _servico._feedback_for(
        index,
        signature,
        _ensure_feedback_table=_ensure_feedback_table,
        get_conn=get_conn)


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
    return responder(*_servico.registrar_feedback(
        request.get_json(silent=True) or {}, session.get('username'),
        get_conn=get_conn, ensure_feedback_table=_ensure_feedback_table,
        indice=engine.get_index, agora=brasilia_now))
