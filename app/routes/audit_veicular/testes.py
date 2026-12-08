"""Auditoria › testes técnicos do veículo: medições por processo e naked test."""
from __future__ import annotations

from flask import jsonify, render_template, request

from app.routes import bp, login_required
from app.services.audit_veicular import medicoes
from app.services.audit_veicular.regras import RegraErro

from . import base


@bp.route('/auditoria/veiculo/<int:veiculo_id>/testes')
@login_required
def auditoria_testes(veiculo_id: int):
    return render_template('audit_veicular/testes.html', system_name='auditoria', veiculo_id=veiculo_id,
                           processos=[{'codigo': k, 'nome': v['nome'], 'desc': v['desc']} for k, v in medicoes.PROCESSOS.items()])


def _ler(funcao):
    conn = base.conexao()
    try:
        return jsonify({'ok': True, **funcao(conn)})
    except RegraErro as exc:
        return base.erro(exc, 404 if 'não encontrado' in str(exc) else 400)
    finally:
        conn.close()


def _gravar(funcao):
    conn = base.conexao()
    try:
        corpo = funcao(conn)
        conn.commit()
        return jsonify({'ok': True, **corpo}), 201
    except RegraErro as exc:
        conn.rollback()
        return base.erro(exc)
    finally:
        conn.close()


@bp.get('/auditoria/api/testes/<int:veiculo_id>')
@login_required
def auditoria_api_testes_resumo(veiculo_id: int):
    return _ler(lambda conn: medicoes.resumo_veiculo(conn, veiculo_id))


@bp.get('/auditoria/api/testes/<int:veiculo_id>/estrutura')
@login_required
def auditoria_api_testes_estrutura(veiculo_id: int):
    return _ler(lambda conn: medicoes.estrutura(conn, veiculo_id, request.args.get('processo') or ''))


@bp.get('/auditoria/api/testes/<int:veiculo_id>/historico')
@login_required
def auditoria_api_testes_historico(veiculo_id: int):
    return _ler(lambda conn: medicoes.historico(conn, veiculo_id, request.args.get('processo') or ''))


@bp.post('/auditoria/api/testes/<int:veiculo_id>/medicoes')
@login_required
def auditoria_api_testes_gravar(veiculo_id: int):
    corpo = request.get_json(silent=True) or {}
    matricula, _nome = base.usuario()
    return _gravar(lambda conn: {'sessao_id': medicoes.registrar_sessao(
        conn, veiculo_id, str(corpo.get('processo') or ''), corpo.get('valores'), remedicao=bool(corpo.get('remedicao')), por=matricula)})


@bp.get('/auditoria/api/testes/<int:veiculo_id>/naked')
@login_required
def auditoria_api_naked(veiculo_id: int):
    return _ler(lambda conn: medicoes.listar_naked(conn, veiculo_id))


@bp.post('/auditoria/api/testes/<int:veiculo_id>/naked')
@login_required
def auditoria_api_naked_gravar(veiculo_id: int):
    corpo = request.get_json(silent=True) or {}
    matricula, _nome = base.usuario()
    return _gravar(lambda conn: {'id': medicoes.registrar_naked(conn, veiculo_id, corpo.get('problema'), corpo.get('criticidade'), matricula)})
