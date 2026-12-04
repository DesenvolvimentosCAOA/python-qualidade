# Deve vir primeiro: o preview aponta todos os bancos (binds e caminhos fixos) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from flask import Flask
from werkzeug.security import check_password_hash, generate_password_hash

from app import db_sqlite
from app.auth_security import migrate_credentials, password_error
from app.routes import auth
from app.routes.usuarios.index import user_perfil_change_password
from app.routes.usuarios import index as users_routes


ROOT = Path(__file__).resolve().parents[1]


class AuthHardeningTest(unittest.TestCase):
    def setUp(self):
        self.path = f'file:auth-test-{uuid4().hex}?mode=memory&cache=shared'
        self.connections = []
        self.anchor = self.connect()
        self.addCleanup(lambda: [conn.close() for conn in self.connections])
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {}, clear=True).start()
        patch.object(db_sqlite, 'get_conn', side_effect=self.connect).start()
        db_sqlite.init_core()
        self.app = Flask(__name__)
        self.app.secret_key = 'test-only-secret-not-used-in-production'
        self.app.testing = True
        self.app.add_url_rule('/login', 'main.login', auth.login, methods=['GET', 'POST'])
        self.app.add_url_rule('/systems', 'main.select_system', lambda: 'systems')
        self.app.add_url_rule('/profile', 'main.user_perfil', lambda: 'profile')
        self.app.add_url_rule('/change', 'main.user_perfil_change_password', user_perfil_change_password, methods=['POST'])
        self.app.add_url_rule('/reset/<token>', 'main.reset_password', auth.reset_password, methods=['POST'])
        self.app.add_url_rule('/forgot', 'main.forgot_password', lambda: 'forgot')
        self.app.add_url_rule('/decision/<int:request_id>', 'decision', users_routes.usuarios_api_password_reset_request_decision, methods=['POST'])
        self.app.add_url_rule('/admin-reset/<matricula>', 'admin_reset', users_routes.usuarios_api_reset_password, methods=['POST'])
        self.client = self.app.test_client()

    def connect(self, *args):
        conn = sqlite3.connect(self.path, uri=True)
        conn.row_factory = sqlite3.Row
        self.connections.append(conn)
        return conn

    def add_user(self, username, password):
        with self.connect() as conn:
            cursor = conn.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', (username, generate_password_hash(password)))
            return cursor.lastrowid

    def test_no_default_accounts_are_created(self):
        with self.connect() as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM users').fetchone()[0], 0)

    def test_bootstrap_is_explicit_and_never_overwrites_existing_password(self):
        with patch.dict(os.environ, {'QAPP_BOOTSTRAP_ADMIN_PASSWORD': 'Unique-initial-secret-456'}):
            db_sqlite.init_core()
        before = db_sqlite.get_user_by_username('0000000')
        with patch.dict(os.environ, {'QAPP_BOOTSTRAP_ADMIN_PASSWORD': 'Another-secret-987654'}):
            db_sqlite.init_core()
        self.assertEqual(before, db_sqlite.get_user_by_username('0000000'))
        self.assertTrue(check_password_hash(before['password_hash'], 'Unique-initial-secret-456'))
        self.assertIsNone(db_sqlite.get_user_by_username('admin'))

    def test_migration_preserves_all_accounts_hashes_and_ids(self):
        for username, password in [('admin', 'password'), ('0000000', 'admin'), ('1234567', 'caoa2025@'), ('7654321', 'personal-existing')]:
            self.add_user(username, password)
        with self.connect() as conn:
            before = [tuple(row) for row in conn.execute('SELECT id, username, password_hash FROM users')]
            migrate_credentials(conn)
            after = [tuple(row) for row in conn.execute('SELECT id, username, password_hash FROM users')]
            self.assertEqual(before, after)
            self.assertEqual([row[0] for row in conn.execute('SELECT password_reset_required FROM users ORDER BY id')], [1, 1, 1, 0])
            with patch('app.auth_security.is_legacy_hash') as verify:
                migrate_credentials(conn)
                verify.assert_not_called()

    def test_migration_upgrades_original_schema(self):
        conn = sqlite3.connect(':memory:')
        self.addCleanup(conn.close)
        conn.execute('CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, password_hash TEXT)')
        original = generate_password_hash('admin')
        conn.execute('INSERT INTO users VALUES (42, ?, ?)', ('0000000', original))
        migrate_credentials(conn)
        self.assertEqual(conn.execute('SELECT id, password_hash, password_reset_required FROM users').fetchone(), (42, original, 1))

    def test_legacy_login_still_succeeds_and_clears_previous_session(self):
        user_id = self.add_user('1234567', 'caoa2025@')
        with self.client.session_transaction() as session:
            session['perfil'] = 'Administrador'
            session['unrelated_old_value'] = True
        result = self.client.post('/login', data={'username': '1234567', 'password': 'caoa2025@'})
        self.assertEqual(result.status_code, 302)
        # Senha legada: login funciona, mas exige troca antes de usar o sistema (decisão de 16/11/2026).
        self.assertTrue(result.location.endswith('/profile'))  # main.user_perfil neste app de teste
        with self.client.session_transaction() as session:
            self.assertEqual(session['user_id'], user_id)
            self.assertTrue(session['password_change_required'])
            self.assertNotIn('perfil', session)
            self.assertNotIn('unrelated_old_value', session)
        self.assertEqual(db_sqlite.get_user_by_id(user_id)['password_reset_required'], 1)

    def test_existing_short_personal_password_still_logs_in(self):
        self.add_user('1234567', 'abcd')
        self.assertEqual(self.client.post('/login', data={'username': '1234567', 'password': 'abcd'}).status_code, 302)

    def test_invalid_login_does_not_authenticate(self):
        self.add_user('1234567', 'personal-existing')
        with patch.object(auth, 'render_template', return_value='login'):
            self.client.post('/login', data={'username': '1234567'})
        with self.client.session_transaction() as session:
            self.assertNotIn('user_id', session)

    def test_temporary_password_notice_survives_migration_and_clears_on_change(self):
        user_id = self.add_user('1234567', 'admin')
        db_sqlite.update_user_password(user_id, generate_password_hash('temporary-unique-123'), temporary=True)
        db_sqlite.init_core()
        self.assertEqual(db_sqlite.get_user_by_id(user_id)['password_reset_required'], 1)
        with self.client.session_transaction() as session:
            session['user_id'] = user_id
            session['username'] = '1234567'
        with patch('app.routes.usuarios.index._sync_usuario_password'):
            result = self.client.post('/change', data={'current_password': 'temporary-unique-123', 'new_password': 'My-personal-secret-456', 'confirm_password': 'My-personal-secret-456'})
        self.assertEqual(result.status_code, 302)
        user = db_sqlite.get_user_by_id(user_id)
        self.assertEqual(user['password_reset_required'], 0)
        self.assertTrue(check_password_hash(user['password_hash'], 'My-personal-secret-456'))

    def test_new_password_policy_rejects_defaults(self):
        for value in ('admin', 'password', 'caoa2025@', '1234'):
            self.assertIsNotNone(password_error(value))
        self.assertIsNone(password_error('A-personal-secret-123'))

    def test_wrong_current_password_cannot_clear_notice(self):
        user_id = self.add_user('1234567', 'admin')
        db_sqlite.init_core()
        before = db_sqlite.get_user_by_id(user_id)
        with self.client.session_transaction() as session:
            session.update(user_id=user_id, username='1234567')
        self.client.post('/change', data={'current_password': 'wrong', 'new_password': 'Personal-password-123', 'confirm_password': 'Personal-password-123'})
        self.assertEqual(before, db_sqlite.get_user_by_id(user_id))

    def test_temporary_password_notice_is_not_rendered_globally(self):
        template = (ROOT / 'templates' / 'base.html').read_text(encoding='utf-8')
        self.assertNotIn('PASSWORD_RESET_REQUIRED', template)
        self.assertNotIn('Sua conta utiliza uma senha inicial ou temporária', template)

    def test_token_reset_clears_notice_and_token_cannot_be_reused(self):
        user_id = self.add_user('1234567', 'admin')
        db_sqlite.init_core()
        expires = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        db_sqlite.create_password_reset(user_id, 'test-token', expires)
        with patch.object(auth, '_sync_usuarios_password'):
            result = self.client.post('/reset/test-token', data={'password': 'Personal-secret-456', 'confirm': 'Personal-secret-456'})
        self.assertTrue(result.location.endswith('/login'))
        self.assertEqual(db_sqlite.get_user_by_id(user_id)['password_reset_required'], 0)
        result = self.client.post('/reset/test-token', data={'password': 'Another-secret-456', 'confirm': 'Another-secret-456'})
        self.assertTrue(result.location.endswith('/forgot'))
        self.assertTrue(check_password_hash(db_sqlite.get_user_by_id(user_id)['password_hash'], 'Personal-secret-456'))

    def test_random_reset_is_unique_and_marks_warning(self):
        user_id = self.add_user('1234567', 'personal-existing')
        with self.client.session_transaction() as session:
            session.update(user_id=user_id, username='1234567')
        passwords = []
        with patch.object(users_routes, '_can_manage_password_reset_requests', return_value=True), patch.object(users_routes, 'get_password_reset_request', return_value={'status': 'PENDENTE', 'requester_user_id': user_id, 'requester_username': '1234567'}), patch.object(users_routes, '_sync_usuario_password'), patch.object(users_routes, 'update_password_reset_request_decision'):
            for _ in range(2):
                result = self.client.post('/decision/1', json={'action': 'reset_default'})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.headers['Cache-Control'], 'no-store')
                password = result.json['temporary_password']
                passwords.append(password)
                self.assertGreaterEqual(len(password), 24)
                self.assertTrue(check_password_hash(db_sqlite.get_user_by_id(user_id)['password_hash'], password))
                self.assertEqual(db_sqlite.get_user_by_id(user_id)['password_reset_required'], 1)
        self.assertNotEqual(*passwords)

    def test_admin_reset_uses_default_caoa_year_password(self):
        from app.auth_security import default_reset_password
        self.assertEqual(default_reset_password(2026), 'Caoa2026@')
        self.assertIsNotNone(password_error('Caoa2026@'))  # não pode ser escolhida como senha pessoal
        user_id = self.add_user('1234567', 'personal-existing')
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        usuarios_path = str(Path(tmp.name) / 'usuarios.db')
        with closing(sqlite3.connect(usuarios_path)) as conn:
            conn.execute('CREATE TABLE usuarios (Matricula INTEGER, Senha TEXT)')
            conn.execute("INSERT INTO usuarios VALUES (1234567, 'old')")
            conn.commit()
        with self.client.session_transaction() as session:
            session['user_id'] = 1
        fake_now = datetime(2027, 1, 2, 8, 0, tzinfo=timezone.utc)
        with patch.object(users_routes, '_can_manage_access_policies', return_value=True), \
             patch.object(users_routes, 'ensure_schema'), \
             patch('app.timezone_utils.brasilia_now', return_value=fake_now), \
             patch.object(users_routes, 'DB_PATH', usuarios_path), \
             patch.object(users_routes, 'get_conn', side_effect=self.connect):
            result = self.client.post('/admin-reset/1234567')
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json['temporary_password'], 'Caoa2027@')
        self.assertEqual(result.headers['Cache-Control'], 'no-store')
        user = db_sqlite.get_user_by_id(user_id)
        self.assertTrue(check_password_hash(user['password_hash'], 'Caoa2027@'))
        self.assertEqual(user['password_reset_required'], 1)
        with closing(sqlite3.connect(usuarios_path)) as conn:
            self.assertTrue(check_password_hash(conn.execute('SELECT Senha FROM usuarios').fetchone()[0], 'Caoa2027@'))
        self.assertEqual(self.client.post('/login', data={'username': '1234567', 'password': 'Caoa2027@'}).status_code, 302)

    def test_admin_reset_requires_write_permission(self):
        with self.client.session_transaction() as session:
            session['user_id'] = 1
        with patch.object(users_routes, '_can_manage_access_policies', return_value=False), patch.object(users_routes, 'ensure_schema') as schema:
            self.assertEqual(self.client.post('/admin-reset/1234567').status_code, 403)
            schema.assert_not_called()


if __name__ == '__main__':
    unittest.main()
