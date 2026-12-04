# Deve vir primeiro: o preview aponta todos os bancos (binds e caminhos fixos) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask, get_flashed_messages, render_template, session
from werkzeug.security import check_password_hash, generate_password_hash

from app import db_sqlite
from app.nav import NAV_CONFIG, SYSTEM_TITLES
from app.routes import bp
from app.routes.usuarios import bd_usuarios
from app.routes.usuarios import index as usuarios

ROOT = Path(__file__).resolve().parents[1]
_REAL_ROOTS = [str((ROOT / 'dbfiles').resolve()).lower(), str((ROOT.parent / 'dbfiles').resolve()).lower()]
FORM = {'nome': 'Teste Registro', 'matricula': '1234567', 'senha': 'SenhaPessoal9', 'setor': 'QUALIDADE QA',
        'cargo': 'ANALISTA', 'turno': '2°', 'estacao': 'trim 05'}


def _is_real(path) -> bool:
    return any(str(Path(path).resolve()).lower().startswith(root) for root in _REAL_ROOTS)


def _render_with_shell(template, **context):
    shell = dict(NAV_CONFIG={}, SYSTEM_TITLES=SYSTEM_TITLES, USER_PERMISSIONS={}, USER_PROFILE={}, CURRENT_ROUTE_META={})
    return render_template(template, **{**shell, **context})


class UsuariosRegistroTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(_is_real(db_sqlite._BINDS['core']))
        self.assertFalse(_is_real(bd_usuarios.DB_PATH))
        self.assertFalse(_is_real(usuarios.DB_PATH))
        db_sqlite.ensure_dirs()
        db_sqlite.init_core()
        bd_usuarios.ensure_schema()
        conn = sqlite3.connect(usuarios.DB_PATH)
        try:
            conn.execute('DELETE FROM usuarios')
            conn.execute("DELETE FROM users WHERE username != '0000000'")
            conn.execute('DELETE FROM password_resets')
            conn.commit()
        finally:
            conn.close()
        self.app = Flask(__name__, template_folder=str(ROOT / 'templates'), static_folder=str(ROOT / 'static'))
        self.app.secret_key = 'test'
        self.app.register_blueprint(bp)
        render = patch.object(usuarios, 'render_template', side_effect=_render_with_shell)
        render.start()
        self.addCleanup(render.stop)

    def _post_registro(self, data):
        with self.app.test_request_context('/usuarios/registro', method='POST', data=data):
            response = usuarios.usuarios_registro()
            flashes = get_flashed_messages(with_categories=True)
        return response, flashes

    def _login(self, username):
        return db_sqlite.get_user_by_username(username)

    def _usuario(self, matricula):
        return bd_usuarios.get_user_by_matricula(matricula)

    def test_new_registration_creates_pending_account(self):
        response, flashes = self._post_registro(FORM)
        self.assertEqual(response.status_code, 302, flashes)
        self.assertEqual(self._usuario(1234567)['Nivel_User'], usuarios.PENDING_LEVEL)
        self.assertTrue(check_password_hash(self._login('1234567')['password_hash'], FORM['senha']))

    def test_validation_error_keeps_typed_values_and_shows_password_rule(self):
        response, flashes = self._post_registro({**FORM, 'senha': 'curta'})
        self.assertIsInstance(response, str)
        self.assertIn('pelo menos 8 caracteres', flashes[0][1])
        self.assertIn('value="Teste Registro"', response)
        self.assertIn('value="1234567"', response)
        self.assertIn('<option value="ANALISTA" selected>', response)
        self.assertIn('<option value="2°" selected>', response)
        self.assertIn('Mínimo de 8 caracteres', response)
        self.assertIn('minlength="8"', response)
        self.assertNotIn('curta', response)
        self.assertIn('Criar Conta', response)  # erro de senha mantém o cabeçalho do registro público
        self.assertIsNone(self._usuario(1234567))

    def test_active_account_is_never_overwritten(self):
        self.assertEqual(self._post_registro(FORM)[0].status_code, 302)
        response, flashes = self._post_registro({**FORM, 'senha': 'OutraSenha99'})
        self.assertIsInstance(response, str)
        self.assertIn('Matrícula indisponível', flashes[0][1])
        self.assertTrue(check_password_hash(self._login('1234567')['password_hash'], FORM['senha']))

    def test_orphan_login_from_deleted_user_can_register_again(self):
        conn = db_sqlite.get_conn('core')
        try:
            conn.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', ('1234567', generate_password_hash('Antiga123')))
            conn.commit()
        finally:
            conn.close()
        response, flashes = self._post_registro(FORM)
        self.assertEqual(response.status_code, 302, flashes)
        login = self._login('1234567')
        self.assertTrue(check_password_hash(login['password_hash'], FORM['senha']))
        self.assertFalse(check_password_hash(login['password_hash'], 'Antiga123'))
        self.assertEqual(self._usuario(1234567)['Nivel_User'], usuarios.PENDING_LEVEL)

    def test_delete_revokes_login_and_frees_matricula(self):
        self.assertEqual(self._post_registro(FORM)[0].status_code, 302)
        login_id = self._login('1234567')['id']
        conn = db_sqlite.get_conn('core')
        try:
            conn.execute("INSERT INTO password_resets (user_id, token, expires_at, created_at) VALUES (?, 'tok', '2099-01-01', '2026-12-01')", (login_id,))
            conn.commit()
        finally:
            conn.close()
        with self.app.test_request_context('/usuarios/api/1234567', method='DELETE'), \
             patch.object(usuarios, '_can_manage_access_policies', return_value=True), \
             patch.object(usuarios, '_actor_is_admin', return_value=True):
            session['username'] = '0000000'
            response = usuarios.usuarios_api_delete.__wrapped__('1234567')
        self.assertTrue(response.get_json()['ok'])
        self.assertIsNone(self._usuario(1234567))
        login = self._login('1234567')
        self.assertEqual(login['id'], login_id)  # linha mantida para o histórico
        self.assertFalse(check_password_hash(login['password_hash'], FORM['senha']))
        conn = db_sqlite.get_conn('core')
        try:
            self.assertIsNotNone(conn.execute('SELECT used_at FROM password_resets WHERE user_id = ?', (login_id,)).fetchone()[0])
        finally:
            conn.close()
        response, flashes = self._post_registro({**FORM, 'senha': 'NovaSenha2026'})
        self.assertEqual(response.status_code, 302, flashes)
        self.assertTrue(check_password_hash(self._login('1234567')['password_hash'], 'NovaSenha2026'))

    def test_internal_cadastro_still_creates_basic_user(self):
        with self.app.test_request_context('/usuarios/cadastro', method='POST', data={**FORM, 'matricula': '7654321'}):
            session['username'] = '0000000'
            response = usuarios.usuarios_cadastro.__wrapped__()
            flashes = get_flashed_messages(with_categories=True)
        self.assertEqual(response.status_code, 302, flashes)
        self.assertEqual(self._usuario(7654321)['Nivel_User'], 'basico')
        self.assertTrue(check_password_hash(self._login('7654321')['password_hash'], FORM['senha']))


if __name__ == '__main__':
    unittest.main()
