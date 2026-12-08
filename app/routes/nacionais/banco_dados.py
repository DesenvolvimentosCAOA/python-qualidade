from __future__ import annotations

from typing import List

from flask import jsonify, render_template, request, send_file
from app.db_sqlite import get_conn, get_db_path
from app.routes import bp, login_required
from app.schema import schema_nacionais as _schema_nacionais
from app.services.nacionais import banco_dados as _servico
from app.web import responder


# ---------- DB helpers (Nacionais) ----------
# Banco do projeto (bind 'nacionais' em app/db_sqlite.py): dbfiles/nacionais/app.db.
DB_PATH = get_db_path('nacionais')


def _get_conn():
    # Mesma conexão dos demais bancos: Row, busy_timeout e journal PERSIST.
    return get_conn('nacionais')


def ensure_job_nacionais_table():
    # DDL em app/schema/schema_nacionais.py
    _schema_nacionais.ensure_job_nacionais(connect=_get_conn)


def _normalize_part_number(part_number: str | None) -> str:
    return str(part_number or '').strip().upper()


def get_nacionais_part_numbers(part_numbers: List[str]) -> set[str]:
    return _servico.get_nacionais_part_numbers(
        part_numbers,
        _get_conn=_get_conn,
        _normalize_part_number=_normalize_part_number,
        ensure_job_nacionais_table=ensure_job_nacionais_table)


def resolve_marca_nacional(part_number: str | None, marca: str | None) -> str:
    return _servico.resolve_marca_nacional(
        part_number,
        marca,
        _normalize_part_number=_normalize_part_number,
        get_nacionais_part_numbers=get_nacionais_part_numbers)


def annotate_nacionais_parts(items: List[dict], part_key: str = 'part_number') -> List[dict]:
    return _servico.annotate_nacionais_parts(
        items,
        part_key,
        _normalize_part_number=_normalize_part_number,
        get_nacionais_part_numbers=get_nacionais_part_numbers)


# ---------- Páginas ----------
@bp.route('/nacionais/banco-dados/job-allotment')
@login_required
def nacionais_job_allotment():
    # garante a existência da tabela ao abrir a página
    try:
        ensure_job_nacionais_table()
    except Exception:
        pass
    return render_template('nacionais/banco_dados/job_allotment.html', system_name='nacionais')


# ---------- API: job_nacionais ----------
@bp.get('/nacionais/api/job_nacionais/columns')
@login_required
def api_nac_job_columns():
    ensure_job_nacionais_table()
    return responder(*_servico.listar_colunas(get_conn=_get_conn))


@bp.get('/nacionais/api/job_nacionais/rows')
@login_required
def api_nac_job_list():
    ensure_job_nacionais_table()
    return responder(*_servico.listar(request.args, get_conn=_get_conn))


@bp.post('/nacionais/api/job_nacionais/rows')
@login_required
def api_nac_job_create():
    ensure_job_nacionais_table()
    return responder(*_servico.criar(request.get_json(silent=True) or {}, get_conn=_get_conn))


@bp.patch('/nacionais/api/job_nacionais/rows/<int:row_id>')
@login_required
def api_nac_job_update(row_id: int):
    ensure_job_nacionais_table()
    return responder(*_servico.atualizar(row_id, request.get_json(silent=True) or {}, get_conn=_get_conn))


@bp.delete('/nacionais/api/job_nacionais/rows/<int:row_id>')
@login_required
def api_nac_job_delete(row_id: int):
    ensure_job_nacionais_table()
    return responder(*_servico.excluir(row_id, get_conn=_get_conn))


# ---------- Export / Import XLSX ----------
@bp.get('/nacionais/api/job_nacionais/export')
@login_required
def api_nac_job_export():
    ensure_job_nacionais_table()
    corpo, status = _servico.exportar(get_conn=_get_conn)
    return send_file(**corpo) if status == 200 else responder(corpo, status)


@bp.post('/nacionais/api/job_nacionais/import')
@login_required
def api_nac_job_import():
    ensure_job_nacionais_table()
    return responder(*_servico.importar(request.files, request.args.get('replace') == '1', get_conn=_get_conn))


@bp.delete('/nacionais/api/job_nacionais/clear')
@login_required
def api_nac_job_clear():
    ensure_job_nacionais_table()
    return responder(*_servico.limpar(request.args.get('confirm'), get_conn=_get_conn))


# ---------- Lookup: PN é nacional? ----------
@bp.get('/nacionais/api/job_nacionais/is_nacional')
@login_required
def api_nac_is_nacional():
    pn = (request.args.get('pn') or '').strip()
    if not pn:
        return jsonify({'is_nacional': False, 'pn': pn})
    nacionais = get_nacionais_part_numbers([pn])
    normalized = _normalize_part_number(pn)
    return jsonify({'is_nacional': normalized in nacionais, 'pn': pn})
