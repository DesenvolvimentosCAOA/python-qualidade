from __future__ import annotations

import math
import os
import sqlite3
import unicodedata
from datetime import date, datetime
from io import BytesIO

from flask import abort, jsonify, render_template, request, send_file
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from app.access_control import get_profile_and_permissions, user_can_access
from app.routes import bp, login_required


DB_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "../../../../dbfiles/logistica/app.db")
)
TABLE_NAME = "bd_log_lotescaoa"
MODEL_CONFIG = {
    "t1e": {"label": "T1E", "brand": "Chery", "table": "bd_log_lotescaoa_t1e"},
    "t19": {"label": "T19", "brand": "Chery", "table": "bd_log_lotescaoa_t19"},
    "t18": {"label": "T18", "brand": "Chery", "table": "bd_log_lotescaoa_t18"},
    "s202": {"label": "S202", "brand": "Changan", "table": "bd_log_lotescaoa_s202"},
    "c928": {"label": "C928", "brand": "Changan", "table": "bd_log_lotescaoa_c928"},
    "c655": {"label": "C655", "brand": "Changan", "table": "bd_log_lotescaoa_c655"},
}
MODEL_TABLES = tuple(item["table"] for item in MODEL_CONFIG.values())
COLUMNS = (
    "lotes",
    "qtd_lotes",
    "pedido_carro",
    "pedido_kits",
    "navio",
    "data_etd",
    "data_eta",
    "data_montadora",
    "ctnr_mar",
    "ctnr_santos",
    "ctnr_transporte",
    "ctnr_portoseco",
    "ctnr_caoa",
    "ctnr_ttl",
    "saldo_transito",
    "observacao",
    "mudancas_eng",
    "nacionalizacao",
    "data_barcode",
    "triagem_ttl",
    "prod_body",
    "prod_paint",
    "prod_trim",
)
NUMERIC_COLUMNS = (
    "qtd_lotes",
    "pedido_carro",
    "pedido_kits",
    "ctnr_mar",
    "ctnr_santos",
    "ctnr_transporte",
    "ctnr_portoseco",
    "ctnr_caoa",
    "ctnr_ttl",
    "saldo_transito",
)
DATE_COLUMNS = ("data_etd", "data_eta", "data_montadora", "data_barcode")
COLUMN_LABELS = {
    "lotes": "Lotes",
    "qtd_lotes": "Qtd. Lotes",
    "pedido_carro": "Pedido Carro",
    "pedido_kits": "Pedido Kits",
    "navio": "Navio",
    "data_etd": "Data ETD",
    "data_eta": "Data ETA",
    "data_montadora": "Data Montadora",
    "ctnr_mar": "CTNR Mar",
    "ctnr_santos": "CTNR Santos",
    "ctnr_transporte": "CTNR Transporte",
    "ctnr_portoseco": "CTNR Porto Seco",
    "ctnr_caoa": "CTNR CAOA",
    "ctnr_ttl": "CTNR TTL",
    "saldo_transito": "Saldo Transito",
    "observacao": "Observacao",
    "mudancas_eng": "Mudancas Eng",
    "nacionalizacao": "Nacionalizacao",
    "data_barcode": "Data Barcode",
    "triagem_ttl": "Triagem TTL",
    "prod_body": "Prod Body",
    "prod_paint": "Prod Paint",
    "prod_trim": "Prod Trim",
}
COLUMN_DEFINITIONS = {
    column: ("INTEGER NOT NULL DEFAULT 0" if column in NUMERIC_COLUMNS else "TEXT")
    for column in COLUMNS
}


def _get_conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_lotes_table_schema(conn: sqlite3.Connection, table_name: str) -> None:
    table_exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    definitions = ", ".join(
        f"{column} {COLUMN_DEFINITIONS[column]}" for column in COLUMNS
    )

    if not table_exists:
        conn.execute(f"CREATE TABLE {table_name} ({definitions})")
    else:
        current_columns = [
            row["name"]
            for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        ]
        if current_columns != list(COLUMNS):
            migration_table = f"{table_name}__migration"
            conn.execute(f"DROP TABLE IF EXISTS {migration_table}")
            conn.execute(f"CREATE TABLE {migration_table} ({definitions})")
            common_columns = [column for column in COLUMNS if column in current_columns]
            if common_columns:
                column_list = ", ".join(common_columns)
                conn.execute(
                    f"INSERT INTO {migration_table} ({column_list}) "
                    f"SELECT {column_list} FROM {table_name}"
                )
            conn.execute(f"DROP TABLE {table_name}")
            conn.execute(f"ALTER TABLE {migration_table} RENAME TO {table_name}")

    conn.execute(
        f"CREATE INDEX IF NOT EXISTS idx_{table_name}_lotes "
        f"ON {table_name} (lotes)"
    )
    conn.execute(
        f"CREATE INDEX IF NOT EXISTS idx_{table_name}_data_barcode "
        f"ON {table_name} (data_barcode)"
    )
    conn.execute(
        f"CREATE INDEX IF NOT EXISTS idx_{table_name}_data_eta "
        f"ON {table_name} (data_eta)"
    )


def ensure_lotes_table() -> None:
    with _get_conn() as conn:
        for table_name in (TABLE_NAME, *MODEL_TABLES):
            _ensure_lotes_table_schema(conn, table_name)


def rebuild_lotes_master_from_models() -> dict:
    ensure_lotes_table()
    columns_sql = ", ".join(COLUMNS)
    counts: dict[str, int] = {}
    with _get_conn() as conn:
        conn.execute(f"DELETE FROM {TABLE_NAME}")
        for source_table in MODEL_TABLES:
            source_total = int(
                conn.execute(f"SELECT COUNT(*) FROM {source_table}").fetchone()[0]
            )
            counts[source_table] = source_total
            if source_total:
                conn.execute(
                    f"INSERT INTO {TABLE_NAME} ({columns_sql}) "
                    f"SELECT {columns_sql} FROM {source_table}"
                )
        total = int(conn.execute(f"SELECT COUNT(*) FROM {TABLE_NAME}").fetchone()[0])
    return {"total": total, "tables": counts}


def _build_exact_match(row: dict) -> tuple[str, list]:
    clauses: list[str] = []
    params: list = []
    for column in COLUMNS:
        value = row.get(column)
        if value is None:
            clauses.append(f"{column} IS NULL")
        else:
            clauses.append(f"{column} = ?")
            params.append(value)
    return " AND ".join(clauses), params


def _sync_master_update_to_model_tables(
    conn: sqlite3.Connection, old_row: dict, new_row: dict
) -> dict:
    where_sql, where_params = _build_exact_match(old_row)
    assignments = ", ".join(f"{column} = ?" for column in COLUMNS)
    values = [new_row[column] for column in COLUMNS]
    synced_tables: list[str] = []
    synced_rows = 0
    for source_table in MODEL_TABLES:
        cursor = conn.execute(
            f"UPDATE {source_table} SET {assignments} WHERE {where_sql}",
            [*values, *where_params],
        )
        changed = int(cursor.rowcount or 0)
        if changed:
            synced_rows += changed
            synced_tables.append(source_table)
    return {"rows": synced_rows, "tables": synced_tables}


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


def _clean_text(value) -> str:
    return str(value or "").strip()


def _normalize_header(value) -> str:
    text = unicodedata.normalize("NFKD", _clean_text(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return "_".join(text.lower().replace("/", " ").replace("-", " ").split())


HEADER_MAP = {
    _normalize_header(header): column
    for column in COLUMNS
    for header in (column, COLUMN_LABELS[column])
}


def _resolve_model(model: str) -> tuple[str, dict]:
    key = _clean_text(model).lower()
    metadata = MODEL_CONFIG.get(key)
    if not metadata:
        raise ValueError("Modelo de lote inválido.")
    return key, metadata


def _normalize_date(value, label: str) -> str:
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    text = _clean_text(value)
    if not text:
        return ""
    for source_format in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text[:10], source_format).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"{label} inválida.")


def _normalize_integer(value, label: str) -> int:
    if value is None or not _clean_text(value):
        return 0
    try:
        numeric = float(str(value).replace(",", "."))
        if not numeric.is_integer():
            raise ValueError
        number = int(numeric)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} deve ser um número inteiro.") from exc
    if number < 0:
        raise ValueError(f"{label} não pode ser negativo.")
    return number


def _payload_values(payload: dict) -> dict[str, str | int]:
    values = {column: _clean_text(payload.get(column)) for column in COLUMNS}
    date_labels = {
        "data_etd": "Data ETD",
        "data_eta": "Data ETA",
        "data_montadora": "Data montadora",
        "data_barcode": "Data do barcode",
    }
    numeric_labels = {
        "qtd_lotes": "Quantidade de lotes",
        "pedido_carro": "Pedido de carros",
        "pedido_kits": "Pedido de kits",
        "ctnr_mar": "CTNR no mar",
        "ctnr_santos": "CTNR em Santos",
        "ctnr_transporte": "CTNR em transporte",
        "ctnr_portoseco": "CTNR no Porto Seco",
        "ctnr_caoa": "CTNR na CAOA",
        "ctnr_ttl": "CTNR total",
        "saldo_transito": "Saldo em trânsito",
    }
    for column in DATE_COLUMNS:
        values[column] = _normalize_date(payload.get(column), date_labels[column])
    for column in NUMERIC_COLUMNS:
        values[column] = _normalize_integer(payload.get(column), numeric_labels[column])
    if not values["lotes"]:
        raise ValueError("Informe o lote.")
    return values


def _where_clause(args) -> tuple[str, list[str]]:
    clauses: list[str] = []
    params: list[str] = []
    search = _clean_text(args.get("q"))
    if search:
        like = f"%{search}%"
        clauses.append(
            "("
            + " OR ".join(
                f"CAST(IFNULL({column}, '') AS TEXT) LIKE ?" for column in COLUMNS
            )
            + ")"
        )
        params.extend([like] * len(COLUMNS))

    date_from = _clean_text(args.get("date_from"))
    date_to = _clean_text(args.get("date_to"))
    if date_from:
        clauses.append("date(data_barcode) >= date(?)")
        params.append(date_from)
    if date_to:
        clauses.append("date(data_barcode) <= date(?)")
        params.append(date_to)

    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def _stats(
    conn: sqlite3.Connection,
    where_sql: str,
    params: list[str],
    table_name: str = TABLE_NAME,
) -> dict:
    row = conn.execute(
        f"""
        SELECT
            COUNT(*) AS total,
            SUM(IFNULL(qtd_lotes, 0)) AS qtd_lotes,
            SUM(IFNULL(ctnr_caoa, 0)) AS ctnr_caoa,
            SUM(IFNULL(saldo_transito, 0)) AS saldo_transito
        FROM {table_name}
        {where_sql}
        """,
        params,
    ).fetchone()
    return {
        "total": int(row["total"] or 0),
        "qtd_lotes": int(row["qtd_lotes"] or 0),
        "ctnr_caoa": int(row["ctnr_caoa"] or 0),
        "saldo_transito": int(row["saldo_transito"] or 0),
    }


def _export_cell_value(column: str, value):
    if column in DATE_COLUMNS and value:
        try:
            return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
        except ValueError:
            return value
    return value


def _build_model_workbook(table_name: str, model_label: str) -> BytesIO:
    with _get_conn() as conn:
        rows = conn.execute(
            f"SELECT {', '.join(COLUMNS)} FROM {table_name} ORDER BY ROWID"
        ).fetchall()

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = f"Lotes {model_label}"[:31]
    worksheet.append([COLUMN_LABELS[column] for column in COLUMNS])
    for row in rows:
        worksheet.append(
            [_export_cell_value(column, row[column]) for column in COLUMNS]
        )

    header_fill = PatternFill("solid", fgColor="312E81")
    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center")
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    worksheet.row_dimensions[1].height = 26

    for index, column in enumerate(COLUMNS, start=1):
        values = [COLUMN_LABELS[column], *(row[column] for row in rows[:250])]
        width = min(42, max(12, max(len(str(value or "")) for value in values) + 2))
        worksheet.column_dimensions[get_column_letter(index)].width = width
        if column in DATE_COLUMNS:
            for cell in worksheet[get_column_letter(index)][1:]:
                cell.number_format = "DD/MM/YYYY"

    if rows:
        table = Table(displayName="TabelaLotes", ref=worksheet.dimensions)
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2",
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        worksheet.add_table(table)

    output = BytesIO()
    workbook.save(output)
    workbook.close()
    output.seek(0)
    return output


def _read_model_workbook(file_storage) -> tuple[list[dict], int]:
    filename = _clean_text(file_storage.filename)
    if not filename.lower().endswith(".xlsx"):
        raise ValueError("Selecione uma planilha no formato .xlsx.")
    try:
        workbook = load_workbook(
            filename=BytesIO(file_storage.read()), read_only=True, data_only=True
        )
    except Exception as exc:
        raise ValueError("Não foi possível ler a planilha XLSX.") from exc

    worksheet = workbook.worksheets[0]
    rows = worksheet.iter_rows(values_only=True)
    raw_headers = next(rows, None)
    if not raw_headers:
        workbook.close()
        raise ValueError("A planilha está vazia.")

    mapped_headers = [HEADER_MAP.get(_normalize_header(value)) for value in raw_headers]
    recognized = [header for header in mapped_headers if header]
    if "lotes" not in recognized:
        workbook.close()
        raise ValueError("A planilha precisa ter a coluna Lotes.")
    if len(recognized) != len(set(recognized)):
        workbook.close()
        raise ValueError("A planilha possui colunas reconhecidas em duplicidade.")

    imported_rows: list[dict] = []
    blank_rows = 0
    for excel_row, raw_values in enumerate(rows, start=2):
        if excel_row > 25001:
            workbook.close()
            raise ValueError("A importação aceita no máximo 25.000 linhas por arquivo.")
        payload = {
            column: raw_values[index] if index < len(raw_values) else None
            for index, column in enumerate(mapped_headers)
            if column
        }
        if not any(_clean_text(value) for value in payload.values()):
            blank_rows += 1
            continue
        try:
            imported_rows.append(_payload_values(payload))
        except ValueError as exc:
            workbook.close()
            raise ValueError(f"Linha {excel_row}: {exc}") from exc

    workbook.close()
    if not imported_rows:
        raise ValueError("Nenhum lote válido foi encontrado na planilha.")
    return imported_rows, blank_rows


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
    try:
        model_key, metadata = _resolve_model(request.args.get("modelo") or "")
        page = max(1, int(request.args.get("page", 1)))
        page_size = min(100, max(10, int(request.args.get("page_size", 20))))
    except (TypeError, ValueError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    table_name = metadata["table"]
    where_sql, params = _where_clause(request.args)
    with _get_conn() as conn:
        total = int(
            conn.execute(
                f"SELECT COUNT(*) FROM {table_name}{where_sql}", params
            ).fetchone()[0]
        )
        total_pages = max(1, math.ceil(total / page_size))
        page = min(page, total_pages)
        rows = conn.execute(
            f"""
            SELECT ROWID AS rowid, {", ".join(COLUMNS)}
            FROM {table_name}
            {where_sql}
            ORDER BY
                CASE WHEN TRIM(IFNULL(data_eta, '')) = '' THEN 1 ELSE 0 END,
                date(data_eta) DESC,
                ROWID DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, (page - 1) * page_size],
        ).fetchall()
        stats = _stats(conn, where_sql, params, table_name)

    return jsonify(
        {
            "ok": True,
            "model": {"key": model_key, **metadata},
            "rows": [dict(row) for row in rows],
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
            },
            "stats": stats,
        }
    )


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
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@bp.post("/logistica/embarques/cadastro-lotes/importar")
@login_required
def logistica_embarques_cadastro_lotes_importar():
    _require_access(interact=True, page="Cadastro de Lotes")
    ensure_lotes_table()
    try:
        model_key, metadata = _resolve_model(request.form.get("modelo") or "")
        file_storage = request.files.get("file")
        if not file_storage:
            raise ValueError("Selecione uma planilha XLSX.")
        imported_rows, blank_rows = _read_model_workbook(file_storage)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    table_name = metadata["table"]
    assignments = ", ".join(f"{column} = ?" for column in COLUMNS)
    placeholders = ", ".join("?" for _ in COLUMNS)
    inserted = 0
    updated = 0
    with _get_conn() as conn:
        existing = {
            _clean_text(row["lotes"]).upper(): int(row["rowid"])
            for row in conn.execute(
                f"SELECT ROWID AS rowid, lotes FROM {table_name} ORDER BY ROWID"
            ).fetchall()
            if _clean_text(row["lotes"])
        }
        for values in imported_rows:
            lote_key = _clean_text(values["lotes"]).upper()
            rowid = existing.get(lote_key)
            row_values = [values[column] for column in COLUMNS]
            if rowid:
                conn.execute(
                    f"UPDATE {table_name} SET {assignments} WHERE ROWID = ?",
                    [*row_values, rowid],
                )
                updated += 1
            else:
                cursor = conn.execute(
                    f"INSERT INTO {table_name} ({', '.join(COLUMNS)}) "
                    f"VALUES ({placeholders})",
                    row_values,
                )
                existing[lote_key] = int(cursor.lastrowid)
                inserted += 1

    master_result = rebuild_lotes_master_from_models()
    return jsonify(
        {
            "ok": True,
            "model": model_key,
            "inserted": inserted,
            "updated": updated,
            "skipped": blank_rows,
            "master_total": master_result["total"],
            "message": (
                f"Importação concluída: {inserted} novo(s), "
                f"{updated} atualizado(s) e {blank_rows} linha(s) vazia(s) ignorada(s)."
            ),
        }
    )


@bp.post("/logistica/embarques/cadastro-lotes/save")
@login_required
def logistica_embarques_cadastro_lotes_save():
    _require_access(interact=True, page="Cadastro de Lotes")
    ensure_lotes_table()
    payload = request.get_json(silent=True) or {}
    try:
        model_key, metadata = _resolve_model(payload.get("modelo") or "")
        values = _payload_values(payload)
        rowid = int(payload.get("rowid") or 0)
    except (TypeError, ValueError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    table_name = metadata["table"]
    with _get_conn() as conn:
        if rowid:
            exists = conn.execute(
                f"SELECT 1 FROM {table_name} WHERE ROWID = ?", (rowid,)
            ).fetchone()
            if not exists:
                return jsonify({"ok": False, "error": "Lote não encontrado."}), 404
            assignments = ", ".join(f"{column} = ?" for column in COLUMNS)
            conn.execute(
                f"UPDATE {table_name} SET {assignments} WHERE ROWID = ?",
                [*(values[column] for column in COLUMNS), rowid],
            )
            message = f"Lote {metadata['label']} atualizado com sucesso."
        else:
            placeholders = ", ".join("?" for _ in COLUMNS)
            cursor = conn.execute(
                f"INSERT INTO {table_name} ({', '.join(COLUMNS)}) "
                f"VALUES ({placeholders})",
                [values[column] for column in COLUMNS],
            )
            rowid = int(cursor.lastrowid)
            message = f"Lote {metadata['label']} cadastrado com sucesso."

    master_result = rebuild_lotes_master_from_models()
    return jsonify(
        {
            "ok": True,
            "rowid": rowid,
            "model": model_key,
            "master_total": master_result["total"],
            "message": message,
        }
    )


@bp.delete("/logistica/embarques/cadastro-lotes/<model>/<int:rowid>")
@login_required
def logistica_embarques_cadastro_lotes_delete(model: str, rowid: int):
    _require_access(interact=True, page="Cadastro de Lotes")
    ensure_lotes_table()
    try:
        _model_key, metadata = _resolve_model(model)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    table_name = metadata["table"]
    with _get_conn() as conn:
        cursor = conn.execute(f"DELETE FROM {table_name} WHERE ROWID = ?", (rowid,))
        if cursor.rowcount == 0:
            return jsonify({"ok": False, "error": "Lote não encontrado."}), 404

    master_result = rebuild_lotes_master_from_models()
    return jsonify(
        {
            "ok": True,
            "master_total": master_result["total"],
            "message": "Registro removido e Master atualizada.",
        }
    )


@bp.get("/logistica/embarques/lotes/data")
@login_required
def logistica_embarques_lotes_data():
    _require_access()
    ensure_lotes_table()

    try:
        page = max(1, int(request.args.get("page", 1)))
        page_size = min(100, max(10, int(request.args.get("page_size", 20))))
    except (TypeError, ValueError):
        page, page_size = 1, 20

    where_sql, params = _where_clause(request.args)
    with _get_conn() as conn:
        total = int(
            conn.execute(
                f"SELECT COUNT(*) FROM {TABLE_NAME}{where_sql}", params
            ).fetchone()[0]
        )
        total_pages = max(1, math.ceil(total / page_size))
        page = min(page, total_pages)
        rows = conn.execute(
            f"""
            SELECT ROWID AS rowid, {", ".join(COLUMNS)}
            FROM {TABLE_NAME}
            {where_sql}
            ORDER BY
                CASE WHEN TRIM(IFNULL(data_barcode, '')) = '' THEN 1 ELSE 0 END,
                date(data_barcode) DESC,
                ROWID DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, (page - 1) * page_size],
        ).fetchall()
        stats = _stats(conn, where_sql, params)

    return jsonify(
        {
            "ok": True,
            "rows": [dict(row) for row in rows],
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": total_pages,
            },
            "stats": stats,
        }
    )


@bp.post("/logistica/embarques/lotes/save")
@login_required
def logistica_embarques_lotes_save():
    _require_access(interact=True)
    ensure_lotes_table()
    payload = request.get_json(silent=True) or {}
    try:
        values = _payload_values(payload)
        rowid = int(payload.get("rowid") or 0)
    except (TypeError, ValueError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    sync_result = {"rows": 0, "tables": []}
    with _get_conn() as conn:
        if rowid:
            exists = conn.execute(
                f"SELECT {', '.join(COLUMNS)} FROM {TABLE_NAME} WHERE ROWID = ?",
                (rowid,),
            ).fetchone()
            if not exists:
                return jsonify({"ok": False, "error": "Lote não encontrado."}), 404
            old_values = {column: exists[column] for column in COLUMNS}
            assignments = ", ".join(f"{column} = ?" for column in COLUMNS)
            conn.execute(
                f"UPDATE {TABLE_NAME} SET {assignments} WHERE ROWID = ?",
                [*(values[column] for column in COLUMNS), rowid],
            )
            sync_result = _sync_master_update_to_model_tables(conn, old_values, values)
            message = "Lote atualizado com sucesso."
        else:
            placeholders = ", ".join("?" for _ in COLUMNS)
            cursor = conn.execute(
                f"""
                INSERT INTO {TABLE_NAME} ({", ".join(COLUMNS)})
                VALUES ({placeholders})
                """,
                [values[column] for column in COLUMNS],
            )
            rowid = int(cursor.lastrowid)
            message = "Lote cadastrado com sucesso."

    return jsonify(
        {
            "ok": True,
            "rowid": rowid,
            "message": message,
            "synced_rows": sync_result["rows"],
            "synced_tables": sync_result["tables"],
        }
    )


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
    with _get_conn() as conn:
        cursor = conn.execute(f"DELETE FROM {TABLE_NAME} WHERE ROWID = ?", (rowid,))
        if cursor.rowcount == 0:
            return jsonify({"ok": False, "error": "Lote não encontrado."}), 404
    return jsonify({"ok": True, "message": "Lote removido com sucesso."})
