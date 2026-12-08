from __future__ import annotations

import sqlite3

from app.common.sql import LinhaRotulada
from datetime import date
from typing import Any

from flask import render_template, request

from app.routes import bp, login_required
from app.web import responder
from app.routes.banco_dados.impacto_manufatura import (
    DB_PATH,
    MASTER_TABLE,
    _normalize_impacto_date_value,
    ensure_impacto_tables,
    sync_impacto_master_improvements,
)
from app.services.dashboards import impacto_manufatura as _servico


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute('PRAGMA busy_timeout = 30000')
    conn.row_factory = LinhaRotulada
    return conn


def _parse_date(value: Any) -> date | None:
    return _servico._parse_date(value, _normalize_impacto_date_value=_normalize_impacto_date_value)


def _filter_options(conn: sqlite3.Connection) -> dict[str, Any]:
    return _servico._filter_options(conn, MASTER_TABLE=MASTER_TABLE, _parse_date=_parse_date)


def _build_filters() -> tuple[str, list[Any]]:
    return _servico.build_filters(request.args)


# Grupo das falhas sem tratativa ou não avaliadas: exibido como "Monitoramento" (antes "Não tratado").
def _build_payload(rows: list[dict[str, Any]], options: dict[str, Any]) -> dict[str, Any]:
    return _servico._build_payload(rows, options, _parse_date=_parse_date)


@bp.get('/dashboards/kpis/impacto-manufatura')
@login_required
def dashboards_impacto_manufatura():
    ensure_impacto_tables()
    return render_template(
        'dashboards/kpis/impacto_manufatura.html',
        system_name='dashboards',
    )


@bp.get('/dashboards/kpis/impacto-manufatura/data')
@login_required
def dashboards_impacto_manufatura_data():
    ensure_impacto_tables()
    sync_impacto_master_improvements()
    return responder(*_servico.dados(
        request.args, connect=_connect, filter_options=_filter_options, build_payload=_build_payload))
