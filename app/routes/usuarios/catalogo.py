"""Usuários › Gestão › Catálogo: setores, cargos e estações (somente administrador)."""
from __future__ import annotations

from flask import jsonify, render_template, request

from app.db_sqlite import get_conn
from app.routes import bp, login_required
from app.schema import schema_usuarios
from app.services.usuarios import catalogo as _servico


def _conexao():
    schema_usuarios.ensure_all()
    return get_conn('core')


@bp.route('/usuarios/catalogo')
@login_required
def usuarios_catalogo():
    return render_template('usuarios/catalogo.html', system_name='usuarios')


@bp.get('/usuarios/api/catalogo')
@login_required
def usuarios_api_catalogo():
    conn = _conexao()
    try:
        return jsonify({'ok': True, **_servico.ler(conn)})
    finally:
        conn.close()


@bp.post('/usuarios/api/catalogo/excluir')
@login_required
def usuarios_api_catalogo_excluir():
    conn = _conexao()
    try:
        total = _servico.excluir_estacoes(conn, request.get_json(silent=True) or {})
        conn.commit()
        _servico.carregar(conn)
        return jsonify({'ok': True, 'excluidas': total, **_servico.ler(conn)})
    except (_servico.CatalogoErro, ValueError) as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 400
    finally:
        conn.close()


@bp.post('/usuarios/api/catalogo')
@login_required
def usuarios_api_catalogo_salvar():
    conn = _conexao()
    try:
        _servico.salvar(conn, request.get_json(silent=True) or {})
        conn.commit()
        _servico.carregar(conn)                  # formulários e validação passam a usar já
        return jsonify({'ok': True, **_servico.ler(conn)})
    except (_servico.CatalogoErro, ValueError) as exc:
        conn.rollback()
        return jsonify({'ok': False, 'error': str(exc)}), 400
    finally:
        conn.close()
