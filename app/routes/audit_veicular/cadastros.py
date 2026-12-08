"""Auditoria › Cadastros: metas, parâmetros, departamentos, tipos de defeito, peças, pontos e limites, e histórico de alterações."""
from __future__ import annotations

from flask import jsonify, render_template, request

from app.access_control import get_profile_and_permissions
from app.common import catalogo_usuarios
from app.routes import bp, login_required
from app.services.audit_veicular import cadastros_admin
from app.services.audit_veicular.regras import RegraErro

from . import base


@bp.route('/auditoria/cadastros')
@login_required
def auditoria_cadastros():
    return render_template('audit_veicular/cadastros.html', system_name='auditoria')


@bp.get('/auditoria/api/cadastros-admin')
@login_required
def auditoria_api_cadastros_admin():
    conn = base.conexao()
    try:
        dados = cadastros_admin.ler(conn, request.args.get('aba') or 'metas', request.args.get('processo') or 'GAP')
        if 'departamentos' in dados:        # setores que existem no cadastro de usuários do QAPP
            dados['setores'] = sorted({str(u.get('Setor') or '').strip() for u in base.usuarios_qapp()} - {''} | {v for v, _r in catalogo_usuarios.setores()})
        dados['pode_nome'] = bool(get_profile_and_permissions()[0].get('is_admin'))      # criar departamento e renomear: administrador
        return jsonify({'ok': True, **dados})
    except RegraErro as exc:
        return base.erro(exc)
    finally:
        conn.close()


@bp.post('/auditoria/api/cadastros-admin')
@login_required
def auditoria_api_cadastros_admin_gravar():
    corpo = request.get_json(silent=True) or {}
    matricula, nome = base.usuario()
    acao = str(corpo.get('acao') or '')
    muda_nome = acao == 'departamentos_lote' and any(isinstance(i, dict) and 'nome' in i for i in (corpo.get('itens') or []))
    if (acao == 'departamento_criar' or muda_nome or (acao == 'departamento' and 'nome' in corpo)) and not get_profile_and_permissions()[0].get('is_admin'):
        return base.erro('Somente administrador cria departamentos ou altera o nome.', 403)
    conn = base.conexao()
    try:
        cadastros_admin.executar(conn, str(corpo.get('acao') or ''), corpo, matricula, nome)
        conn.commit()
        return jsonify({'ok': True})
    except RegraErro as exc:
        conn.rollback()
        return base.erro(exc)
    finally:
        conn.close()
