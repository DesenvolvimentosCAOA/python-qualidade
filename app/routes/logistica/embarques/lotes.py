from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from io import BytesIO

from flask import abort, jsonify, render_template, request, send_file

from app.access_control import get_profile_and_permissions, user_can_access
from app.routes import bp, login_required
from app.services.logistica.embarques.lotes import (
    MODEL_CONFIG,
    MODEL_TABLES,
    TABLE_NAME,
    _ensure_lotes_table_schema,
    _resolve_model,
)
from app import paths
from app.common.bancos import uma_vez_por_banco
from app.services.logistica.embarques import lotes as _servico, lotes_cadastro as _cadastro
from app.web import responder
from app.common.excel import XLSX_MIMETYPE


DB_PATH = paths.LOGISTICA_DB
def _get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def _criar_tabelas_de_lotes() -> None:
    with _get_conn() as conn:
        for table_name in (TABLE_NAME, *MODEL_TABLES):
            _ensure_lotes_table_schema(conn, table_name)


def ensure_lotes_table() -> None:
    uma_vez_por_banco('lotes', 'logistica', _criar_tabelas_de_lotes)


def rebuild_lotes_master_from_models() -> dict:
    return _servico.rebuild_lotes_master_from_models(
        _get_conn=_get_conn,
        ensure_lotes_table=ensure_lotes_table)


def _require_access(*, interact: bool = False, page: str = "Lotes") -> None:
    profile, permissions = get_profile_and_permissions()
    if not user_can_access(
        profile,
        permissions,
        "logistica",
        "Embarques",
        page,
        interact,
    ):
        abort(403)


def _build_model_workbook(table_name: str, model_label: str) -> BytesIO:
    return _servico._build_model_workbook(table_name, model_label, _get_conn=_get_conn)


@bp.get("/logistica/embarques/lotes")
@login_required
def logistica_embarques_lotes():
    ensure_lotes_table()
    return render_template("logistica/embarques/lotes.html", system_name="logistica")


@bp.get("/logistica/embarques/cadastro-lotes")
@login_required
def logistica_embarques_cadastro_lotes():
    ensure_lotes_table()
    model_options = [
        {"key": key, **metadata} for key, metadata in MODEL_CONFIG.items()
    ]
    return render_template(
        "logistica/embarques/cadastro_lotes.html",
        system_name="logistica",
        model_options=model_options,
    )


@bp.get("/logistica/embarques/cadastro-lotes/data")
@login_required
def logistica_embarques_cadastro_lotes_data():
    _require_access(page="Cadastro de Lotes")
    ensure_lotes_table()
    return responder(*_cadastro.listar_cadastro(request.args, connect=_get_conn))


@bp.get("/logistica/embarques/cadastro-lotes/exportar")
@login_required
def logistica_embarques_cadastro_lotes_exportar():
    _require_access(page="Cadastro de Lotes")
    ensure_lotes_table()
    try:
        model_key, metadata = _resolve_model(request.args.get("modelo") or "")
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    output = _build_model_workbook(metadata["table"], metadata["label"])
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    return send_file(
        output,
        as_attachment=True,
        download_name=f"lotes_{model_key}_{stamp}.xlsx",
        mimetype=XLSX_MIMETYPE,
    )


@bp.post("/logistica/embarques/cadastro-lotes/importar")
@login_required
def logistica_embarques_cadastro_lotes_importar():
    _require_access(interact=True, page="Cadastro de Lotes")
    ensure_lotes_table()
    return responder(*_cadastro.importar(
        request.form.get("modelo"), request.files.get("file"),
        connect=_get_conn, reconstruir_master=rebuild_lotes_master_from_models))


@bp.post("/logistica/embarques/cadastro-lotes/save")
@login_required
def logistica_embarques_cadastro_lotes_save():
    _require_access(interact=True, page="Cadastro de Lotes")
    ensure_lotes_table()
    return responder(*_cadastro.salvar_cadastro(
        request.get_json(silent=True) or {}, connect=_get_conn, reconstruir_master=rebuild_lotes_master_from_models))


@bp.delete("/logistica/embarques/cadastro-lotes/<model>/<int:rowid>")
@login_required
def logistica_embarques_cadastro_lotes_delete(model: str, rowid: int):
    _require_access(interact=True, page="Cadastro de Lotes")
    ensure_lotes_table()
    return responder(*_cadastro.excluir_cadastro(
        model, rowid, connect=_get_conn, reconstruir_master=rebuild_lotes_master_from_models))


@bp.get("/logistica/embarques/lotes/data")
@login_required
def logistica_embarques_lotes_data():
    _require_access()
    ensure_lotes_table()
    return responder(*_cadastro.listar_master(request.args, connect=_get_conn))


@bp.post("/logistica/embarques/lotes/save")
@login_required
def logistica_embarques_lotes_save():
    _require_access(interact=True)
    ensure_lotes_table()
    return responder(*_cadastro.salvar_master(request.get_json(silent=True) or {}, connect=_get_conn))


@bp.post("/logistica/embarques/lotes/rebuild-master")
@login_required
def logistica_embarques_lotes_rebuild_master():
    _require_access(interact=True)
    result = rebuild_lotes_master_from_models()
    return jsonify(
        {
            "ok": True,
            **result,
            "message": f"Master atualizada com {result['total']} registro(s).",
        }
    )


@bp.delete("/logistica/embarques/lotes/<int:rowid>")
@login_required
def logistica_embarques_lotes_delete(rowid: int):
    _require_access(interact=True)
    ensure_lotes_table()
    return responder(*_cadastro.excluir_master(rowid, connect=_get_conn))
