"""Local, read-only UI preview. Does not initialize or access QAPP databases."""
from pathlib import Path
import sys

from flask import Flask, render_template, request, jsonify, session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.nav import NAV_CONFIG, SYSTEM_TITLES
from app.routes import bp
from app.routes.sqe.galpao.dashboard_estoque import _build_disposal_monthly
from datetime import date

app = Flask(__name__, template_folder=str(ROOT / 'templates'), static_folder=str(ROOT / 'static'))
app.secret_key = 'local-preview-not-production'
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.register_blueprint(bp)


@app.before_request
def preview_only():
    if request.endpoint == 'static':
        return None
    if request.path == '/usuarios/solicitacoes-senha':
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        return render_template('usuarios/password_reset_requests.html', system_name='usuarios',
            can_manage_requests=True, NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'ADMINISTRADOR', 'is_admin': True}, USER_PERMISSIONS={}, CURRENT_ROUTE_META={})
    if request.path == '/usuarios/api/password-reset-requests':
        if request.method != 'GET':
            return jsonify(ok=False, error='Previa somente leitura'), 403
        rows = [dict(id=1, protocol_code='SEN-001-26', requester_name='Colaborador demonstrativo',
            requester_username='1234567', requester_setor='QUALIDADE QA', requester_nivel='basico',
            requested_at='2026-10-07T08:00:00-03:00', status='PENDENTE', request_reason='Esqueci minha senha de acesso.'),
            dict(id=2, protocol_code='SEN-002-26', requester_name='Outro colaborador', requester_username='7654321',
            requester_setor='LOGISTICA', requested_at='2026-10-06T14:00:00-03:00', status='LINK_GERADO',
            reset_expires_at='2026-10-06T18:00:00-03:00', reset_token='preview-only'),
            dict(id=3, protocol_code='SEN-003-26', requester_name='Exemplo atendido', requester_username='4567890',
            requester_setor='QUALIDADE QA', requested_at='2026-10-05T08:00:00-03:00', status='CONCLUIDO',
            decided_by_username='0000000', decided_at='2026-10-05T09:00:00-03:00')]
        scope = request.args.get('scope', 'open')
        q = request.args.get('q', '').lower()
        status = request.args.get('status', '')
        rows = [row for row in rows if (row['status'] in ('PENDENTE', 'LINK_GERADO')) == (scope == 'open')
            and (not status or row['status'] == status) and (not q or q in str(row).lower())]
        return jsonify(ok=True, items=rows, total=len(rows), page=1, pages=1, can_manage=True,
            summary={'total': 3, 'pending': 1, 'link_generated': 1, 'completed': 1})
    if request.path == '/usuarios/acessos':
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        return render_template('usuarios/acessos.html', system_name='usuarios',
                               nav_config=NAV_CONFIG, system_titles=SYSTEM_TITLES,
                               NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
                               USER_PROFILE={'nome': 'ADMINISTRADOR', 'is_admin': True},
                               USER_PERMISSIONS={}, CURRENT_ROUTE_META={})
    if request.path.startswith('/usuarios/api/') and request.path != '/usuarios/api/presence':
        # Synthetic read-only responses: preview never persists permissions or users.
        if request.method != 'GET':
            return jsonify(ok=False, error='Previa somente leitura'), 403
        users = [dict(Matricula='1234567', Nome='Usuario demonstrativo', Setor='QUALIDADE QA',
                      Cargo='INSPETOR', Nivel_User='basico')]
        if 'access-summary' in request.path:
            return jsonify(ok=True, user=users[0], cards={'active_pages': 3, 'global_rules': 1},
                           groups=[], scope={'setor': 'QUALIDADE QA', 'nivel': 'basico'})
        return jsonify(ok=True, items=users if request.path.endswith(('catalog', 'list')) else [],
                       total=1, pages=1, summary={'filtered': 1, 'total_users': 1, 'setor_count': 1, 'scope_count': 1},
                       filters={'setores': ['QUALIDADE QA'], 'niveis': ['basico'], 'cargos': ['INSPETOR']})
    if request.path == '/sqe/dashboards/estoque':
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        return render_template('dashboards/sqe/estoque.html', system_name='dashboards',
                               NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
                               USER_PROFILE={'nome': 'ADMINISTRADOR', 'is_admin': True},
                               USER_PERMISSIONS={}, CURRENT_ROUTE_META={})
    if request.path == '/sqe/dashboards/estoque/data':
        stock = [dict(qtde=45, bqr='CH-BQRC-001-26', origem='REPOSICAO', status_ap='Agreed',
                      status_registro='ATIVO', coletado='SIM', data_coleta='01/01/2026')]
        exits = [dict(stock[0], qtde=20, tipo_saida='Descarte', data_saida='15/08/2026'),
                 dict(stock[0], qtde=8, tipo_saida='Descarte', data_saida='20/09/2026', status_ap='Reject')]
        return jsonify(ok=True, items=[], summary={}, generated_at='05/10/2026 09:00:00',
                       disposal_monthly=_build_disposal_monthly(stock, exits, date(2026, 10, 5)))
    if request.path in ('/', '/select_system'):
        session.update(user_id=1, username='ui_preview', perfil='Administrador')
        systems = list(NAV_CONFIG) if 'limited' not in request.args else ['sqe', 'fqe']
        return render_template(
            'system_selector.html', systems=systems,
            NAV_CONFIG={key: NAV_CONFIG[key] for key in systems},
            SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'ADMINISTRADOR', 'is_admin': 'limited' not in request.args},
            USER_PERMISSIONS={}, CURRENT_ROUTE_META={},
        )
    if request.path.startswith('/system/') or request.path == '/banco-dados':
        name = request.path.rsplit('/', 1)[-1]
        return render_template(
            'system/index.html', system_name=name, system_title=SYSTEM_TITLES.get(name, name),
            NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
            USER_PROFILE={'nome': 'ADMINISTRADOR', 'is_admin': True},
            USER_PERMISSIONS={}, CURRENT_ROUTE_META={},
        )
    return jsonify(notifications=[], unread_count=0, ok=True)


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=int(sys.argv[1]) if len(sys.argv) > 1 else 5025, debug=False, use_reloader=False)
