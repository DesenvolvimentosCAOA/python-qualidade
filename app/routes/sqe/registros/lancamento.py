from datetime import datetime
import re
import sqlite3
import time
from flask import render_template, request, jsonify, session
from app.common.bancos import uma_vez_por_banco
from app.routes import bp, login_required
from app.db_sqlite import get_conn, init_sqe
from app.routes.nacionais.banco_dados import resolve_marca_nacional
from app.routes.usuarios import bd_usuarios
from app.timezone_utils import brasilia_display_timestamp, brasilia_timestamp
from app.schema import schema_sqe as _schema_sqe
from app.services.sqe.registros.lancamento import (
    _normalize_tempo,
)
from app.services.sqe.registros import lancamento as _servico_lancamento
from app.web import responder


def _current_timestamp() -> str:
    return brasilia_timestamp()


def _current_timestamp_br() -> str:
    return brasilia_display_timestamp()


def _current_colaborador() -> str:
    username = (session.get('username') or '').strip()
    perfil = (session.get('perfil') or '').strip()

    # Tenta buscar no cadastro de usuários (coluna Colaborador = matricula + nome)
    try:
        bd_usuarios.ensure_schema()
        if username.isdigit():
            conn = sqlite3.connect(bd_usuarios.DB_PATH)
            cur = conn.cursor()
            cur.execute("SELECT Colaborador FROM usuarios WHERE Matricula = ? LIMIT 1", (int(username),))
            row = cur.fetchone()
            conn.close()
            if row and row[0]:
                return str(row[0])
    except Exception:
        pass

    if username and perfil:
        return f"{username} - {perfil}"
    return username


@bp.route('/sqe/registros/lancamento')
@login_required
def sq_registros_lancamento():
    return render_template('sqe/registros/lancamento.html', system_name='sqe')


@bp.post('/sqe/registros/lancamento/retrabalho')
@login_required
def sq_registros_lancamento_retrabalho_save():
    """Cria um registro de retrabalho em bd_inputdados_retrabalho."""
    corpo, status = _servico_lancamento.lancamento_retrabalho_save(
        corpo_json=request.get_json(silent=True),
        _current_colaborador=_current_colaborador,
        _current_timestamp_br=_current_timestamp_br,
        _normalize_tempo=_normalize_tempo,
        ensure_input_retrabalho_table=ensure_input_retrabalho_table,
        get_conn=get_conn,
        resolve_marca_nacional=resolve_marca_nacional)
    return responder(corpo, status)


@bp.post('/sqe/registros/lancamento/inspecao')
@login_required
def sq_registros_lancamento_inspecao_save():
    """Cria um registro de inspeção em bd_inputdados_inspecao."""
    corpo, status = _servico_lancamento.lancamento_inspecao_save(
        corpo_json=request.get_json(silent=True),
        _current_colaborador=_current_colaborador,
        _current_timestamp_br=_current_timestamp_br,
        _normalize_tempo=_normalize_tempo,
        ensure_input_inspecao_table=ensure_input_inspecao_table,
        get_conn=get_conn,
        resolve_marca_nacional=resolve_marca_nacional)
    return responder(corpo, status)

def ensure_input_retrabalho_table() -> None:
    # DDL em app/schema/schema_sqe.py
    uma_vez_por_banco('input_retrabalho', 'sqe', lambda: _schema_sqe.ensure_input_retrabalho(connect=lambda: get_conn('sqe')))
def ensure_input_inspecao_table() -> None:
    # DDL em app/schema/schema_sqe.py
    uma_vez_por_banco('input_inspecao', 'sqe', lambda: _schema_sqe.ensure_input_inspecao(connect=lambda: get_conn('sqe')))
# Ensure tables on import
ensure_input_retrabalho_table()
ensure_input_inspecao_table()
