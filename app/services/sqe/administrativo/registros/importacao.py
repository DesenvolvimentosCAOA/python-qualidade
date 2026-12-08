"""Regras de negocio de sqe > administrativo > registros > importacao (sem HTTP).

Usado pelas rotas em app/routes/sqe/administrativo/registros/importacao.py; pode ser testado sem Flask."""
from __future__ import annotations
import sqlite3
from app.services.registros_importacao import carregar_planilha, localizar_linha_existente


def _load_import_rows(file_storage, *, HEADER_ALIASES) -> tuple[list[str], list[tuple]]:
    return carregar_planilha(file_storage, HEADER_ALIASES)


def _resolve_existing_row_id(cur: sqlite3.Cursor, table_name: str, normalized: dict, *, _coerce_int) -> int | None:
    return localizar_linha_existente(cur, table_name, normalized)
