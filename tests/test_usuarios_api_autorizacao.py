"""APIs de gestão de usuários exigem a página Usuários › Gestão › Acessos (auditoria 16/11/2026).

Antes bastava estar logado (o registro é público) para listar, editar, excluir e se promover a administrador.
Bancos temporários; nunca abre dbfiles/.
"""
from scripts.preview_system_ui import app  # noqa: F401,I001  (deve vir primeiro: bancos temporários)

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from flask import Flask

from app.routes import bp
from app.routes.usuarios import bd_usuarios, index as usuarios_index

ROOT = Path(__file__).resolve().parents[1]
ACESSOS = {'sistema': 'usuarios', 'menu': 'Gestão', 'pagina': 'Acessos'}
BASE_PUT = {'Nome': 'Ana', 'Setor': 'QUALIDADE QA', 'Cargo': 'INSPETOR'}


class UsuariosApiAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / 'core.db')
        self.patches = [mock.patch.object(bd_usuarios, 'DB_PATH', self.db),
                        mock.patch.object(bd_usuarios, '_SCHEMA_READY', False),
                        mock.patch.object(usuarios_index, 'DB_PATH', self.db)]
        for patch in self.patches:
            patch.start()
        bd_usuarios.ensure_schema()
        with closing(sqlite3.connect(self.db)) as conn:
            conn.executemany(
                'INSERT INTO usuarios (Nome, Matricula, Senha, Setor, Cargo, Nivel_User) VALUES (?,?,?,?,?,?)',
                [('Ana', 1001, 'h', 'QUALIDADE QA', 'INSPETOR', 'basico'),
                 ('Bruno', 1002, 'h', 'LOGISTICA', 'LIDER', 'lideranca'),
                 ('Chefe', 1003, 'h', 'QUALIDADE QA', 'GERENTE', 'administrador')])
            conn.commit()
        self.app = Flask(__name__, template_folder=str(ROOT / 'templates'))
        self.app.secret_key = 'test-only'
        self.app.register_blueprint(bp)

    def tearDown(self):
        for patch in reversed(self.patches):
            patch.stop()
        self.tmp.cleanup()

    def client_as(self, username):
        client = self.app.test_client()
        with client.session_transaction() as sess:
            sess.update(user_id=1, username=username)
        return client

    def nivel(self, matricula):
        with closing(sqlite3.connect(self.db)) as conn:
            row = conn.execute('SELECT Nivel_User FROM usuarios WHERE Matricula = ?', (matricula,)).fetchone()
        return row[0] if row else None

    def test_anonymous_is_redirected(self):
        client = self.app.test_client()
        # enforce_page_access roda antes do login_required: 403 (ou 302 para o login), nunca dados.
        self.assertIn(client.get('/usuarios/api/list').status_code, (302, 403))
        self.assertIn(client.put('/usuarios/api/1001', json={**BASE_PUT, 'Nivel_User': 'administrador'}).status_code,
                      (302, 403))
        self.assertEqual(self.nivel(1001), 'basico')

    def test_logged_user_without_acessos_is_blocked(self):
        client = self.client_as('0001001')
        for method, url, kwargs in (
            ('get', '/usuarios/api/list', {}),
            ('get', '/usuarios/api/catalog', {}),
            ('get', '/usuarios/api/access/1002', {}),
            ('get', '/usuarios/api/access-summary/1002', {}),
            ('get', '/usuarios/api/access-level/basico', {}),
            ('get', '/usuarios/api/access-scope?setor=LOGISTICA&nivel=basico', {}),
            ('put', '/usuarios/api/1001', {'json': {**BASE_PUT, 'Nivel_User': 'administrador'}}),
            ('delete', '/usuarios/api/1002', {}),
            ('post', '/usuarios/api/access/1001', {'json': {'items': [{**ACESSOS, 'visualizar': 1, 'interagir': 1}]}}),
            ('post', '/usuarios/api/access-level/basico', {'json': {'items': []}}),
            ('post', '/usuarios/api/access-scope', {'json': {'setor': 'LOGISTICA', 'nivel': 'basico', 'items': []}}),
        ):
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(client, method)(url, **kwargs).status_code, 403)
        self.assertEqual(self.nivel(1001), 'basico')
        self.assertEqual(self.nivel(1002), 'lideranca')
        self.assertEqual(bd_usuarios.get_user_access(1001), [])

    def test_view_only_cannot_write(self):
        bd_usuarios.save_user_access(1001, [{**ACESSOS, 'visualizar': 1, 'interagir': 0}])
        client = self.client_as('0001001')
        self.assertEqual(client.get('/usuarios/api/list').status_code, 200)
        self.assertEqual(client.put('/usuarios/api/1002', json={**BASE_PUT, 'Nome': 'X'}).status_code, 403)
        self.assertEqual(client.delete('/usuarios/api/1002').status_code, 403)

    def test_manager_cannot_grant_or_touch_admin(self):
        bd_usuarios.save_user_access(1001, [{**ACESSOS, 'visualizar': 1, 'interagir': 1}])
        client = self.client_as('0001001')
        # Pode editar usuário comum.
        ok = client.put('/usuarios/api/1002', json={'Nome': 'Bruno', 'Setor': 'LOGISTICA', 'Cargo': 'LIDER',
                                                    'Nivel_User': 'basico'})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.nivel(1002), 'basico')
        # Não pode se promover nem promover terceiros.
        self.assertEqual(client.put('/usuarios/api/1001', json={**BASE_PUT, 'Nivel_User': 'administrador'}).status_code, 403)
        self.assertEqual(client.put('/usuarios/api/1002', json={'Nome': 'Bruno', 'Setor': 'LOGISTICA', 'Cargo': 'LIDER',
                                                                'Nivel_User': ' Administrador '}).status_code, 403)
        self.assertEqual(self.nivel(1001), 'basico')
        self.assertEqual(self.nivel(1002), 'basico')
        # Não pode rebaixar nem excluir administrador.
        self.assertEqual(client.put('/usuarios/api/1003', json={'Nome': 'Chefe', 'Setor': 'QUALIDADE QA',
                                                                'Cargo': 'GERENTE', 'Nivel_User': 'basico'}).status_code, 403)
        self.assertEqual(client.delete('/usuarios/api/1003').status_code, 403)
        self.assertEqual(self.nivel(1003), 'administrador')

    def test_admin_keeps_full_control(self):
        client = self.client_as('0001003')
        ok = client.put('/usuarios/api/1002', json={'Nome': 'Bruno', 'Setor': 'LOGISTICA', 'Cargo': 'LIDER',
                                                    'Nivel_User': 'administrador'})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self.nivel(1002), 'administrador')
        self.assertEqual(client.delete('/usuarios/api/1002').status_code, 200)
        self.assertIsNone(self.nivel(1002))


if __name__ == '__main__':
    unittest.main()
