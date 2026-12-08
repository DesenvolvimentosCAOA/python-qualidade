from app.db_sqlite import get_conn, init_sqe
from app.schema import schema_sqe as _schema_sqe
from app.services.sqe.registros import db_takttime as _servico
from app.services.sqe.registros.db_takttime import (
    TABLE_NAME,
)


def ensure_schema() -> None:
    # DDL em app/schema/schema_sqe.py
    _schema_sqe.ensure_takttime(connect=lambda: get_conn('sqe'))


def list_all() -> list[dict]:
    return _servico.list_all(ensure_schema=ensure_schema, get_conn=get_conn)


def next_code(prefix: str) -> str:
    return _servico.next_code(prefix, ensure_schema=ensure_schema, get_conn=get_conn)


def create_entry(prefix: str, tipo: str, item: str, conteudo: str, atividade: str, atividade_eng: str, tempo: str) -> dict:
    return _servico.create_entry(
        prefix,
        tipo,
        item,
        conteudo,
        atividade,
        atividade_eng,
        tempo,
        ensure_schema=ensure_schema,
        next_code=next_code,
        upsert=upsert)


def upsert(
    code: str,
    tipo: str | None = None,
    item: str | None = None,
    conteudo: str | None = None,
    atividade: str | None = None,
    atividade_eng: str | None = None,
    tempo: str | None = None,
) -> None:
    _servico.upsert(
        code,
        tipo,
        item,
        conteudo,
        atividade,
        atividade_eng,
        tempo,
        ensure_schema=ensure_schema,
        get_conn=get_conn)


def delete(code: str) -> bool:
    return _servico.delete(code, ensure_schema=ensure_schema, get_conn=get_conn)


def clear_all() -> None:
    _servico.clear_all(ensure_schema=ensure_schema, get_conn=get_conn)


def bulk_upsert(rows: list[dict]) -> None:
    return _servico.bulk_upsert(rows, ensure_schema=ensure_schema, get_conn=get_conn)


def replace_all(rows: list[dict]) -> None:
    _servico.replace_all(rows, ensure_schema=ensure_schema, get_conn=get_conn)


# Create the table eagerly when this module is imported.
ensure_schema()
