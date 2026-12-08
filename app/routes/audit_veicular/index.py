"""Auditoria › Início: painel do dia (meta do ano, auditorias abertas, ações, medições fora do limite)."""
from flask import jsonify, render_template

from app.access_control import get_profile_and_permissions
from app.routes import bp, login_required
from app.services.audit_veicular import inicio
from app.timezone_utils import brasilia_now

from . import base


@bp.route('/auditoria')
@login_required
def auditoria_index():
    profile, _perms = get_profile_and_permissions()
    return render_template('audit_veicular/inicio.html', system_name='auditoria', nome=str(profile.get('nome') or '').split(' ')[0])


@bp.get('/auditoria/api/inicio')
@login_required
def auditoria_api_inicio():
    conn = base.conexao()
    try:
        profile, _perms = get_profile_and_permissions()
        return jsonify({'ok': True, **inicio.painel(conn, brasilia_now().date(), profile.get('setor'), profile.get('estacoes'), profile.get('matricula'))})
    finally:
        conn.close()
