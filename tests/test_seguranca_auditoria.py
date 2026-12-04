"""Correções da auditoria de segurança de 16/11/2026 (bancos temporários; nunca abre dbfiles/).

1. Registro_Geral não expõe credenciais e exige permissão de página.
2. Toda rota de escrita tem permissão de página/ação (teste de regressão para rotas novas).
3. Registro público pendente e troca obrigatória da senha padrão.
4. CSRF por Origin/Referer, limite de tentativas de login e teto de upload configurável.
"""
from scripts.preview_system_ui import app as preview_app, PREVIEW_DB_DIR  # noqa: I001  (primeiro: bancos temporários)

import inspect
import os
import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from flask import Flask
from werkzeug.security import generate_password_hash

from app import db_sqlite, nav
from app.auth_security import LOGIN_THROTTLE, LoginThrottle
from app.routes import _ACCESS_ALLOWLIST, bp
from app.routes.banco_dados import registro_geral
from app.routes.usuarios import bd_usuarios

ROOT = Path(__file__).resolve().parents[1]
STRONG = 'SenhaPessoal#2026'


def _page(endpoint):
    rule = nav.ENDPOINT_ACCESS[endpoint]
    return {'sistema': rule['sistema'], 'menu': rule['menu'], 'pagina': rule['pagina']}


def _make_app():
    test_app = Flask(__name__, template_folder=str(ROOT / 'templates'), static_folder=str(ROOT / 'static'))
    test_app.secret_key = 'test-only'
    test_app.register_blueprint(bp)

    @test_app.context_processor
    def _shell():  # o create_app real injeta estes nomes no base.html
        return {'NAV_CONFIG': nav.NAV_CONFIG, 'SYSTEM_TITLES': nav.SYSTEM_TITLES, 'USER_PROFILE': {},
                'USER_PERMISSIONS': {}, 'CURRENT_ROUTE_META': {}}
    return test_app


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_sqlite.init_core()
        bd_usuarios.ensure_schema()

    def setUp(self):
        self.app = _make_app()
        LOGIN_THROTTLE._failures.clear()

    def add_user(self, matricula, nivel='basico', password=STRONG, reset_required=0):
        username = f'{matricula:07d}'
        password_hash = generate_password_hash(password)
        with closing(db_sqlite.get_conn('core')) as conn:
            conn.execute('DELETE FROM users WHERE username = ?', (username,))
            conn.execute('INSERT INTO users (username, password_hash, password_reset_required) VALUES (?, ?, ?)',
                         (username, password_hash, reset_required))
            conn.commit()
        with closing(sqlite3.connect(bd_usuarios.DB_PATH)) as conn:
            conn.execute('DELETE FROM usuarios WHERE Matricula = ?', (matricula,))
            conn.execute('DELETE FROM usuario_acessos WHERE matricula = ?', (matricula,))
            conn.execute('INSERT INTO usuarios (Nome, Matricula, Senha, Setor, Cargo, Nivel_User) VALUES (?,?,?,?,?,?)',
                         (f'Teste {matricula}', matricula, password_hash, 'QUALIDADE QA', 'INSPETOR', nivel))
            conn.commit()
        return username

    def client_as(self, username):
        client = self.app.test_client()
        with client.session_transaction() as sess:
            sess.update(user_id=1, username=username)
        return client


class RegistroGeralTests(_Base):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(registro_geral, 'DBFILES_DIR', str(PREVIEW_DB_DIR))
        patch.start()
        self.addCleanup(patch.stop)

    def test_credential_tables_hidden_even_for_admin(self):
        self.assertIn('core', registro_geral._system_db_paths())
        names = {item['name'] for item in registro_geral._list_tables('core')}
        self.assertFalse(names & {'users', 'usuarios', 'password_resets', 'usuario_acessos', 'user_sessions'})
        admin = self.client_as('0000000')
        self.assertEqual(admin.get('/banco-dados/api/registro-geral/core/users/rows').status_code, 404)
        resp = admin.patch('/banco-dados/api/registro-geral/core/usuarios/rows/1', json={'Nivel_User': 'administrador'})
        self.assertEqual(resp.status_code, 404)

    def test_logged_user_without_page_is_blocked(self):
        client = self.client_as(self.add_user(2101))
        self.assertEqual(client.get('/banco-dados/api/registro-geral/catalog').status_code, 403)
        self.assertEqual(client.get('/banco-dados/api/registro-geral/core/job_carros/rows').status_code, 403)
        self.assertEqual(client.patch('/banco-dados/api/registro-geral/core/job_carros/rows/1',
                                      json={'x': 1}).status_code, 403)

    def test_view_only_reads_but_cannot_edit(self):
        username = self.add_user(2102)
        bd_usuarios.save_user_access(2102, [{**_page('main.bd_registro_geral'), 'visualizar': 1, 'interagir': 0}])
        client = self.client_as(username)
        self.assertEqual(client.get('/banco-dados/api/registro-geral/catalog').status_code, 200)
        self.assertEqual(client.patch('/banco-dados/api/registro-geral/core/job_carros/rows/1',
                                      json={'x': 1}).status_code, 403)

    def test_dms_page_reads_only_dms_tables(self):
        username = self.add_user(2103)
        bd_usuarios.save_user_access(2103, [{**_page('main.bd_dms_fornecedores'), 'visualizar': 1, 'interagir': 0}])
        client = self.client_as(username)
        table = next(iter(registro_geral.DMS_SUPPLIER_TABLES))
        self.assertTrue(registro_geral._is_audit_idms_supplier('banco_dados', table))
        allowed = client.get(f'/banco-dados/api/registro-geral/banco_dados/{table}/rows')
        self.assertNotEqual(allowed.status_code, 403)
        self.assertEqual(client.get('/banco-dados/api/registro-geral/core/job_carros/rows').status_code, 403)


INLINE = re.compile(r'user_can_access|_can_[a-z_]+\(|is_admin|_require_[a-z_]+|abort\(403\)|, 403|_guard|'
                    r'require_admin|_is_admin')


class WriteRouteCoverageTests(_Base):
    def test_every_write_route_has_permission(self):
        """Falha se surgir rota de escrita que só exige login. Mapear em nav._WRITE_ROUTE_PAGES."""
        missing = []
        for rule in preview_app.url_map.iter_rules():
            ep = rule.endpoint
            if not ep.startswith('main.') or not (set(rule.methods) & {'POST', 'PUT', 'PATCH', 'DELETE'}):
                continue
            if ep in nav.ENDPOINT_ACCESS or ep in _ACCESS_ALLOWLIST or ep in nav.PUBLIC_OR_SELF_WRITE_ENDPOINTS:
                continue
            src = inspect.getsource(inspect.unwrap(preview_app.view_functions[ep]))
            if not INLINE.search(src):
                missing.append(f'{ep} {rule.rule}')
        self.assertEqual(missing, [])

    def test_every_route_has_permission_or_justification(self):
        """Leitura também: rota nova precisa de página (nav) ou motivo em LOGGED_IN_READ_ENDPOINTS."""
        missing = []
        for rule in preview_app.url_map.iter_rules():
            ep = rule.endpoint
            if not ep.startswith('main.'):
                continue
            if (ep in nav.ENDPOINT_ACCESS or ep in _ACCESS_ALLOWLIST or ep in nav.PUBLIC_OR_SELF_WRITE_ENDPOINTS
                    or ep in nav.LOGGED_IN_READ_ENDPOINTS):
                continue
            src = inspect.getsource(inspect.unwrap(preview_app.view_functions[ep]))
            if not INLINE.search(src):
                missing.append(f'{ep} {rule.rule}')
        self.assertEqual(missing, [])

    def test_read_route_requires_view_permission(self):
        username = self.add_user(2204)
        client = self.client_as(username)
        url = '/financeiro/custos-nao-qualidade/custom-clearance/data'
        self.assertEqual(client.get(url, headers={'Accept': 'application/json'}).status_code, 403)
        bd_usuarios.save_user_access(2204, [{**_page('main.financeiro_custos_custom_clearance'),
                                             'visualizar': 1, 'interagir': 0}])
        self.assertNotEqual(self.client_as(username).get(url, headers={'Accept': 'application/json'}).status_code, 403)

    def test_any_of_accepts_second_page_and_blocks_without_access(self):
        rule = nav.ENDPOINT_ACCESS['main.sq_registros_archive']
        self.assertEqual(len(rule['any_of']), 2)
        username = self.add_user(2201)
        client = self.client_as(username)
        denied = client.post('/sqe/administrativo/registros/999999/archive', headers={'Accept': 'application/json'})
        self.assertEqual(denied.status_code, 403)
        self.assertIn('sem permissão', denied.get_json()['error'])
        bd_usuarios.save_user_access(2201, [{**_page('main.sq_relatorios'), 'visualizar': 1, 'interagir': 1}])
        passed = self.client_as(username).post('/sqe/administrativo/registros/999999/archive',
                                               headers={'Accept': 'application/json'})
        body = passed.get_json(silent=True) or {}
        self.assertFalse(passed.status_code == 403 and 'sem permissão' in str(body.get('error')))

    def test_view_only_cannot_write(self):
        username = self.add_user(2202)
        bd_usuarios.save_user_access(2202, [{**_page('main.financeiro_custos_custom_clearance'),
                                             'visualizar': 1, 'interagir': 0}])
        resp = self.client_as(username).put('/financeiro/custos-nao-qualidade/custom-clearance/dollar-rate',
                                            json={'rate': 1})
        self.assertEqual(resp.status_code, 403)

    def test_admin_only_routes(self):
        username = self.add_user(2203, nivel='avancado')
        bd_usuarios.save_user_access(2203, [{**_page('main.bd_dados_marcas'), 'visualizar': 1, 'interagir': 1}])
        resp = self.client_as(username).post('/banco-dados/admin/drop-legacy', json={'tables': ['qualquer']})
        self.assertEqual(resp.status_code, 403)


class RegistrationAndPasswordTests(_Base):
    def login(self, client, username, password):
        return client.post('/login', data={'username': username, 'password': password})

    def test_public_registration_is_pending_and_cannot_login(self):
        client = self.app.test_client()
        with closing(db_sqlite.get_conn('core')) as conn:
            conn.execute("DELETE FROM users WHERE username = '0002301'")
            conn.commit()
        with closing(sqlite3.connect(bd_usuarios.DB_PATH)) as conn:
            conn.execute('DELETE FROM usuarios WHERE Matricula = 2301')
            conn.commit()
        form = {'nome': 'Nova Pessoa', 'matricula': '2301', 'senha': STRONG, 'setor': 'QUALIDADE QA',
                'cargo': 'INSPETOR'}
        self.assertEqual(client.post('/usuarios/registro', data=form).status_code, 302)
        self.assertEqual(bd_usuarios.get_user_by_matricula(2301)['Nivel_User'], 'pendente')
        resp = self.login(self.app.test_client(), '2301', STRONG)
        self.assertEqual(resp.status_code, 403)
        self.assertIn('aguardando aprovação', resp.get_data(as_text=True))
        # Aprovado (nível alterado em Acessos): passa a logar.
        with closing(sqlite3.connect(bd_usuarios.DB_PATH)) as conn:
            conn.execute("UPDATE usuarios SET Nivel_User = 'basico' WHERE Matricula = 2301")
            conn.commit()
        self.assertEqual(self.login(self.app.test_client(), '2301', STRONG).status_code, 302)

    def test_reset_password_forces_change_before_anything_else(self):
        self.add_user(2302, password='Caoa2026@', reset_required=1)
        client = self.app.test_client()
        resp = self.login(client, '2302', 'Caoa2026@')
        self.assertTrue(resp.headers['Location'].endswith('/user/perfil'))
        page = client.get('/select_system', headers={'Accept': 'text/html'})
        self.assertEqual(page.status_code, 302)
        self.assertTrue(page.headers['Location'].endswith('/user/perfil'))
        api = client.get('/usuarios/api/list', headers={'Accept': 'application/json'})
        self.assertEqual(api.status_code, 403)
        self.assertIn('Troque a senha', api.get_json()['error'])
        changed = client.post('/user/perfil/change-password', data={
            'current_password': 'Caoa2026@', 'new_password': STRONG, 'confirm_password': STRONG})
        self.assertEqual(changed.status_code, 302)
        with client.session_transaction() as sess:
            self.assertNotIn('password_change_required', sess)
        user = db_sqlite.get_user_by_username('0002302')
        self.assertEqual(user['password_reset_required'], 0)

    def test_normal_login_not_affected(self):
        self.add_user(2303)
        resp = self.login(self.app.test_client(), '2303', STRONG)
        self.assertEqual(resp.status_code, 302)
        self.assertNotIn('/user/perfil', resp.headers['Location'])


class PasswordRuleTests(unittest.TestCase):
    def test_minimum_eight_and_default_patterns_blocked(self):
        from app.auth_security import default_reset_password, password_error
        self.assertIsNone(password_error('Abc12345'))           # 8 caracteres: aceita
        self.assertIsNotNone(password_error('Abc1234'))         # 7: recusa
        self.assertIn('8 caracteres', password_error('curta'))
        for padrao in (default_reset_password(2026), 'caoa2027@', 'CAOA2030@', 'Caoa2025@', 'password'):
            self.assertIsNotNone(password_error(padrao), padrao)

    def test_forms_show_eight(self):
        perfil = (ROOT / 'templates/user/perfil.html').read_text(encoding='utf-8')
        reset = (ROOT / 'templates/reset_password.html').read_text(encoding='utf-8')
        self.assertIn('minlength="8"', perfil)
        self.assertIn('Pelo menos 8 caracteres', perfil)
        self.assertIn('next.value.length >= 8', perfil)
        self.assertIn('minlength="8"', reset)
        self.assertNotIn('12', ''.join(line for line in perfil.splitlines() if 'minlength' in line))


class LoginThrottleTests(_Base):
    def test_blocks_after_five_failures_per_ip_and_user(self):
        self.add_user(2401)
        client = self.app.test_client()
        for _ in range(5):
            self.assertEqual(client.post('/login', data={'username': '2401', 'password': 'errada'}).status_code, 200)
        blocked = client.post('/login', data={'username': '2401', 'password': STRONG})
        self.assertEqual(blocked.status_code, 429)
        self.assertIn('Muitas tentativas', blocked.get_data(as_text=True))
        # Outra matrícula do mesmo IP segue liberada (abaixo do teto por IP).
        self.add_user(2402)
        self.assertEqual(client.post('/login', data={'username': '2402', 'password': STRONG}).status_code, 302)

    def test_window_expires_and_success_resets(self):
        now = [0.0]
        throttle = LoginThrottle(per_user=2, per_ip=10, window_seconds=60, clock=lambda: now[0])
        throttle.fail('ip', 'u')
        throttle.fail('ip', 'u')
        self.assertGreater(throttle.retry_after('ip', 'u'), 0)
        now[0] = 61
        self.assertEqual(throttle.retry_after('ip', 'u'), 0)
        throttle.fail('ip', 'u')
        throttle.success('ip', 'u')
        throttle.fail('ip', 'u')
        self.assertEqual(throttle.retry_after('ip', 'u'), 0)
        for _ in range(10):
            throttle.fail('ip', f'outro{_}')
        self.assertGreater(throttle.retry_after('ip', 'novo'), 0)  # teto por IP


class OriginCheckTests(_Base):
    def test_cross_site_write_rejected_same_site_and_headerless_allowed(self):
        client = self.app.test_client()
        evil = client.post('/login', data={'username': 'x', 'password': 'y'}, headers={'Origin': 'http://evil.example'})
        self.assertEqual(evil.status_code, 403)
        evil_ref = client.post('/login', data={'username': 'x', 'password': 'y'},
                               headers={'Referer': 'http://evil.example/form'})
        self.assertEqual(evil_ref.status_code, 403)
        self.assertEqual(client.post('/login', data={'username': 'x', 'password': 'y'},
                                     headers={'Origin': 'null'}).status_code, 403)
        same = client.post('/login', data={'username': 'x', 'password': 'y'}, headers={'Origin': 'http://localhost'})
        self.assertEqual(same.status_code, 200)
        self.assertEqual(client.post('/login', data={'username': 'x', 'password': 'y'}).status_code, 200)
        self.assertEqual(client.get('/login', headers={'Origin': 'http://evil.example'}).status_code, 200)

    def test_trusted_origins_env(self):
        with mock.patch.dict(os.environ, {'QAPP_TRUSTED_ORIGINS': 'qapp.empresa.local'}):
            resp = self.app.test_client().post('/login', data={'username': 'x', 'password': 'y'},
                                               headers={'Origin': 'https://qapp.empresa.local'})
        self.assertEqual(resp.status_code, 200)


class UploadLimitTests(unittest.TestCase):
    def test_configurable_limit(self):
        from app import operations
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            for env, expected in (({'QAPP_MAX_UPLOAD_MB': ''}, 1024), ({'QAPP_MAX_UPLOAD_MB': '200'}, 200),
                                  ({'QAPP_MAX_UPLOAD_MB': 'abc'}, 1024)):
                test_app = Flask(__name__)
                with mock.patch.dict(os.environ, {'QAPP_OPERATIONS_CONFIG': str(Path(tmp) / 'nao_existe.json'),
                                                  **env}):
                    operations.configure(test_app, Path(tmp))
                self.assertEqual(test_app.config['MAX_CONTENT_LENGTH'], expected * 1024 * 1024, env)


class SecurityHeadersTests(unittest.TestCase):
    def _app(self, env=None):
        from app import operations
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        test_app = Flask(__name__)
        with mock.patch.dict(os.environ, {'QAPP_OPERATIONS_CONFIG': str(Path(self.tmp.name) / 'x.json'),
                                          'QAPP_BEHIND_PROXY': '', **(env or {})}):
            operations.configure(test_app, Path(self.tmp.name))
        operations.register(test_app, ())

        @test_app.get('/pagina')
        def pagina():
            from flask import request as req
            return {'ip': req.remote_addr, 'secure': req.is_secure}

        @test_app.get('/midia')
        def midia():
            from flask import Response
            resp = Response(b'x', mimetype='image/png')
            resp.headers['Content-Security-Policy'] = "sandbox; default-src 'none'"
            return resp
        return test_app

    def test_headers_on_every_response(self):
        resp = self._app().test_client().get('/pagina')
        h = resp.headers
        self.assertEqual(h['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(h['X-Frame-Options'], 'SAMEORIGIN')
        self.assertEqual(h['Referrer-Policy'], 'same-origin')
        self.assertIn("frame-ancestors 'self'", h['Content-Security-Policy'])
        self.assertIn("object-src 'none'", h['Content-Security-Policy'])
        self.assertIn('report-uri /csp-report', h['Content-Security-Policy-Report-Only'])
        self.assertIn('camera=()', h['Permissions-Policy'])
        self.assertEqual(h['Cache-Control'], 'no-store')
        self.assertNotIn('Strict-Transport-Security', h)  # HTTP puro: sem HSTS

    def test_route_specific_csp_is_kept(self):
        resp = self._app().test_client().get('/midia')
        self.assertEqual(resp.headers['Content-Security-Policy'], "sandbox; default-src 'none'")
        self.assertNotEqual(resp.headers.get('Cache-Control'), 'no-store')

    def test_hsts_only_on_https(self):
        resp = self._app().test_client().get('/pagina', base_url='https://localhost')
        self.assertEqual(resp.headers['Strict-Transport-Security'], 'max-age=31536000')

    def test_proxy_headers_ignored_unless_enabled(self):
        headers = {'X-Forwarded-For': '10.1.2.3', 'X-Forwarded-Proto': 'https'}
        direct = self._app().test_client().get('/pagina', headers=headers).get_json()
        self.assertEqual(direct, {'ip': '127.0.0.1', 'secure': False})
        proxied_app = self._app({'QAPP_BEHIND_PROXY': '1'})
        self.assertTrue(proxied_app.config['SESSION_COOKIE_SECURE'])
        resp = proxied_app.test_client().get('/pagina', headers=headers)
        self.assertEqual(resp.get_json(), {'ip': '10.1.2.3', 'secure': True})
        self.assertIn('Strict-Transport-Security', resp.headers)

    def test_csp_report_endpoint_logs_once(self):
        test_app = self._app()
        client = test_app.test_client()
        report = {'csp-report': {'document-uri': 'http://localhost/sqe/x?token=abc', 'blocked-uri': 'https://evil.example/a.js',
                                 'effective-directive': 'script-src-elem'}}
        logger = test_app.extensions['qapp_operations_logger']
        with mock.patch.object(logger, 'warning') as warn:
            for _ in range(3):
                self.assertEqual(client.post('/csp-report', json=report).status_code, 204)
        self.assertEqual(warn.call_count, 1)
        extra = warn.call_args.kwargs['extra']
        self.assertEqual((extra['csp_directive'], extra['csp_blocked_host'], extra['csp_document_path']),
                         ('script-src-elem', 'evil.example', '/sqe/x'))


if __name__ == '__main__':
    unittest.main()
