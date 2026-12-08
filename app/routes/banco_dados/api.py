from __future__ import annotations

import logging
from typing import Any, Dict, List
import sqlite3

from flask import jsonify, request, send_file
from app.job_carros_model import get_job_process_availability

from app.routes import bp, login_required
from app.services.banco_dados.api import _get_nacionais_conn  # noqa: F401 (usado pelos testes)
from app import paths
from app.services.banco_dados import api as _servico
from app.web import responder


DB_PATH = paths.BANCO_DADOS_DB


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _allowed_tables() -> List[str]:
    return _servico._allowed_tables(_get_conn=_get_conn)


def _annotate_items_with_nacional_brand(items: List[Dict[str, Any]], part_key: str = 'part_number') -> List[Dict[str, Any]]:
    if not items:
        return items
    if not any(isinstance(item, dict) and part_key in item for item in items):
        return items
    try:
        from app.routes.nacionais.banco_dados import annotate_nacionais_parts
        return annotate_nacionais_parts(items, part_key=part_key)
    except Exception:
        return items


@bp.post('/banco-dados/api/check-nacionais')
@login_required
def api_check_nacionais():
    # Import inside function to avoid circular imports at startup
    from app.routes.nacionais.banco_dados import ensure_job_nacionais_table, get_nacionais_part_numbers
    ensure_job_nacionais_table()  # garante que a tabela existe
    logging.info("--- Iniciando verificação de peças nacionais ---")
    
    data = request.get_json(silent=True) or {}
    part_numbers = data.get('part_numbers', [])
    logging.info(f"Recebidos {len(part_numbers)} part numbers para verificação.")
    
    valid_part_numbers = [pn for pn in part_numbers if pn]
    if not valid_part_numbers:
        logging.info("Nenhum part number válido para verificar. Retornando lista vazia.")
        return jsonify({'nacionais': []})

    try:
        nacionais_pns = get_nacionais_part_numbers(valid_part_numbers)
        logging.info(f"Consulta concluída. Encontrados {len(nacionais_pns)} part numbers nacionais.")
        logging.info(f"Part numbers nacionais encontrados: {list(nacionais_pns)}")
        logging.info("--- Fim da verificação ---")
        return jsonify({'nacionais': list(nacionais_pns)})

    except sqlite3.OperationalError as e:
        logging.error(f"Erro operacional do SQLite: {e}")
        if 'no such table' in str(e):
            logging.warning("A tabela 'job_nacionais' não existe no banco de dados 'nacionais'.")
            return jsonify({'nacionais': []})
        return jsonify({'error': f'Database error: {e}'}), 500
    except Exception as e:
        logging.error(f"Erro inesperado na verificação de peças nacionais: {e}")
        return jsonify({'error': str(e)}), 500


def _table_columns(tablename: str) -> List[str]:
    return _servico._table_columns(tablename, _get_conn=_get_conn)


@bp.get('/banco-dados/api/tables')
@login_required
def api_list_tables():
    tables = _allowed_tables()
    return jsonify({'tables': tables})


@bp.get('/banco-dados/api/job-process-availability')
@login_required
def api_job_process_availability():
    return jsonify({'ok': True, **get_job_process_availability()})


@bp.get('/banco-dados/api/tabela/<string:tablename>/columns')
@login_required
def api_table_columns(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    cols = [c for c in _table_columns(tablename) if c != 'id']
    return jsonify({'table': tablename, 'columns': cols})


@bp.get('/banco-dados/api/tabela/<string:tablename>/export')
@login_required
def api_export_xlsx(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    corpo, status = _servico.exportar(tablename, get_conn=_get_conn, tabelas_permitidas=_allowed_tables)
    return send_file(**corpo) if status == 200 else responder(corpo, status)


@bp.post('/banco-dados/api/tabela/<string:tablename>/import')
@login_required
def api_import_xlsx(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    return responder(*_servico.importar(tablename, request.files, get_conn=_get_conn))


@bp.get('/banco-dados/api/tabela/<string:tablename>/rows')
@login_required
def api_list_rows(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    return responder(*_servico.listar_linhas(
        tablename, request.args, get_conn=_get_conn,
        tabelas_permitidas=_allowed_tables, anotar_marca=_annotate_items_with_nacional_brand))


@bp.post('/banco-dados/api/tabela/<string:tablename>/rows')
@login_required
def api_create_row(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    return responder(*_servico.criar_linha(tablename, request.get_json(silent=True) or {}, get_conn=_get_conn))


@bp.patch('/banco-dados/api/tabela/<string:tablename>/rows/<int:row_id>')
@login_required
def api_update_row(tablename: str, row_id: int):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    return responder(*_servico.atualizar_linha(
        tablename, row_id, request.get_json(silent=True) or {}, get_conn=_get_conn))


@bp.delete('/banco-dados/api/tabela/<string:tablename>/rows/<int:row_id>')
@login_required
def api_delete_row(tablename: str, row_id: int):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    return responder(*_servico.excluir_linha(tablename, row_id, get_conn=_get_conn))


@bp.delete('/banco-dados/api/tabela/<string:tablename>/rows')
@login_required
def api_clear_table(tablename: str):
    if tablename not in _allowed_tables():
        return jsonify({'error': 'Tabela não permitida'}), 404
    return responder(*_servico.limpar_tabela(tablename, request.args.get('confirm'), get_conn=_get_conn))
