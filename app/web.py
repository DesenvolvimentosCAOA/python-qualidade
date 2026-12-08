"""
Respostas HTTP repetidas pelas rotas.
"""
from __future__ import annotations

from io import BytesIO

from flask import jsonify, send_file, session

from app.common.excel import XLSX_MIMETYPE


def json_error(message: object, status: int = 400):
    # {'ok': False, 'error': ...} com o status HTTP
    return jsonify({'ok': False, 'error': str(message)}), status


def xlsx_download(workbook, filename: str):
    # Envia Workbook openpyxl como anexo
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return send_file(output, as_attachment=True, download_name=filename, mimetype=XLSX_MIMETYPE)


def responder(corpo, status: int = 200):
    # Resposta JSON serviço 
    resposta = jsonify(corpo)
    resposta.status_code = int(status)
    return resposta


def logged_username() -> str:
    # Login da sessão atual
    return (session.get('username') or '').strip()
