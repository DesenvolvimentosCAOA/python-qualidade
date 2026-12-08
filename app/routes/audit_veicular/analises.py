"""Auditoria › Análises e relatório de impressão do veículo."""
from __future__ import annotations

from flask import abort, jsonify, render_template, request

from app.routes import bp, login_required
from app.services.audit_veicular import analises

from . import base


@bp.route('/auditoria/analises')
@login_required
def auditoria_analises():
    return render_template('audit_veicular/analises.html', system_name='auditoria')


@bp.get('/auditoria/api/analises')
@login_required
def auditoria_api_analises():
    conn = base.conexao()
    try:
        return jsonify({'ok': True, **analises.analisar(
            conn, periodo=request.args.get('periodo') or '6', marca=request.args.get('marca') or '', modelo=request.args.get('modelo') or '')})
    finally:
        conn.close()


@bp.route('/auditoria/veiculo/<int:veiculo_id>/relatorio')
@login_required
def auditoria_relatorio(veiculo_id: int):
    conn = base.conexao()
    try:
        dados = analises.relatorio_veiculo(conn, veiculo_id)
    finally:
        conn.close()
    if dados is None:
        abort(404)
    return render_template('audit_veicular/relatorio.html', system_name='auditoria', r=dados)
