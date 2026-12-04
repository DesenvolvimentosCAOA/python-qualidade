"""Trilha de auditoria (25/11/2026): quem fez login, baixou, visualizou, editou ou excluiu. Bancos temporários."""
from scripts.preview_system_ui import PREVIEW_DB_DIR  # noqa: I001  (primeiro: bancos temporários)

import io
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from flask import Flask, send_file
from werkzeug.security import generate_password_hash

from app import audit_log, db_sqlite, nav
from app.auth_security import LOGIN_THROTTLE
from app.routes import bp
from app.routes.banco_dados import registro_geral
from app.routes.usuarios import bd_usuarios

ROOT = Path(__file__).resolve().parents[1]
SENHA = 'SenhaTeste#2026'
PNG = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89'
       b'\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82')


class AuditoriaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db_sqlite.init_core()
        bd_usuarios.ensure_schema()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.db = str(Path(self.tmp.name) / 'auditoria' / 'audit.db')
        for patch in (mock.patch.object(audit_log, 'AUDIT_DB_PATH', self.db),
                      mock.patch.object(audit_log, '_schema_ready_for', None)):
            patch.start()
            self.addCleanup(patch.stop)
        audit_log._view_seen.clear()
        LOGIN_THROTTLE._failures.clear()
        app = Flask(__name__, template_folder=str(ROOT / 'templates'), static_folder=str(ROOT / 'static'))
        app.secret_key = 'test-only'
        app.register_blueprint(bp)

        @app.context_processor
        def _shell():
            return {'NAV_CONFIG': nav.NAV_CONFIG, 'SYSTEM_TITLES': nav.SYSTEM_TITLES, 'USER_PROFILE': {},
                    'USER_PERMISSIONS': {}, 'CURRENT_ROUTE_META': {}}

        @app.get('/teste/foto/<nome>')
        def foto(nome):
            return send_file(io.BytesIO(PNG), mimetype='image/png')

        @app.get('/teste/json')
        def dados():
            return {'ok': True}
        self.app = app
        self.add_user(3001, 'administrador')
        self.add_user(3002, 'basico')

    def add_user(self, mat, nivel):
        h = generate_password_hash(SENHA)
        with closing(db_sqlite.get_conn('core')) as c:
            c.execute('DELETE FROM users WHERE username = ?', (f'{mat:07d}',))
            c.execute('INSERT INTO users (username, password_hash, password_reset_required) VALUES (?,?,0)', (f'{mat:07d}', h))
            c.commit()
        with closing(sqlite3.connect(bd_usuarios.DB_PATH)) as c:
            c.execute('DELETE FROM usuarios WHERE Matricula = ?', (mat,))
            c.execute('DELETE FROM usuario_acessos WHERE matricula = ?', (mat,))
            c.execute('INSERT INTO usuarios (Nome, Matricula, Senha, Setor, Cargo, Nivel_User) VALUES (?,?,?,?,?,?)',
                      (f'Pessoa {mat}', mat, h, 'QUALIDADE QA', 'INSPETOR', nivel))
            c.commit()

    def client_as(self, mat):
        client = self.app.test_client()
        with client.session_transaction() as s:
            s.update(user_id=1, username=f'{mat:07d}')
        return client

    def events(self):
        if not Path(self.db).exists():
            return []
        with closing(sqlite3.connect(self.db)) as c:
            c.row_factory = sqlite3.Row
            return [dict(r) for r in c.execute('SELECT * FROM audit_eventos ORDER BY id')]

    def test_login_falha_sucesso_logout(self):
        client = self.app.test_client()
        client.post('/login', data={'username': '3002', 'password': 'errada'})
        client.post('/login', data={'username': '3002', 'password': SENHA})
        client.get('/logout')
        ev = self.events()
        self.assertEqual([e['categoria'] for e in ev], ['login_falha', 'login', 'logout'])
        self.assertEqual({e['matricula'] for e in ev}, {'0003002'})
        self.assertEqual(ev[0]['resultado'], 'falha')
        dump = repr(ev)
        self.assertNotIn(SENHA, dump)
        self.assertNotIn('errada', dump)

    def test_escrita_negada_e_permissao(self):
        self.client_as(3002).put('/usuarios/api/0003002', json={'Nome': 'x', 'Nivel_User': 'administrador'},
                                 headers={'Accept': 'application/json'})
        self.client_as(3001).put('/usuarios/api/0003002', json={'Nome': 'Pessoa 3002', 'Setor': 'QUALIDADE QA',
                                                               'Cargo': 'INSPETOR', 'Nivel_User': 'basico'})
        ev = self.events()
        self.assertEqual((ev[0]['categoria'], ev[0]['resultado'], ev[0]['matricula']), ('acesso_negado', 'negado', '0003002'))
        self.assertEqual((ev[1]['categoria'], ev[1]['resultado'], ev[1]['matricula']), ('permissao', 'sucesso', '0003001'))

    def test_download_e_visualizacao_com_deduplicacao(self):
        admin = self.client_as(3001)
        resp = admin.get('/usuarios/auditoria/export')
        self.assertEqual(resp.status_code, 200)
        admin.get('/teste/foto/bqr1.png')
        admin.get('/teste/foto/bqr1.png')  # repetida em menos de 10 min: não duplica
        admin.get('/teste/foto/bqr2.png')
        admin.get('/teste/json')           # dados JSON não são auditados
        ev = self.events()
        self.assertEqual([e['categoria'] for e in ev], ['download', 'visualizacao', 'visualizacao'])
        self.assertTrue(ev[0]['detalhe'].startswith('auditoria_qapp_'))
        self.assertEqual(ev[1]['caminho'], '/teste/foto/bqr1.png')

    def test_nao_registra_anonimo_nem_ruido(self):
        self.app.test_client().get('/teste/foto/a.png')  # sem login
        self.client_as(3001).post('/usuarios/api/presence', json={})
        self.assertEqual(self.events(), [])

    def test_query_sensivel_removida(self):
        self.client_as(3001).get('/teste/foto/x.png?bqr=CH-1&token=abc&senha=123')
        ev = self.events()[0]
        self.assertIn('bqr=CH-1', ev['consulta'])
        self.assertNotIn('token', ev['consulta'])
        self.assertNotIn('123', ev['consulta'])

    def test_tela_somente_admin_e_dados_com_nome(self):
        basico = self.client_as(3002)
        for url in ('/usuarios/auditoria', '/usuarios/api/auditoria', '/usuarios/auditoria/export'):
            self.assertEqual(basico.get(url, headers={'Accept': 'application/json'}).status_code, 403, url)
        # mesmo liberando a página para o usuário, continua só admin
        rule = nav.ENDPOINT_ACCESS['main.usuarios_auditoria']
        bd_usuarios.save_user_access(3002, [{'sistema': rule['sistema'], 'menu': rule['menu'], 'pagina': rule['pagina'],
                                             'visualizar': 1, 'interagir': 1}])
        self.assertEqual(self.client_as(3002).get('/usuarios/api/auditoria').status_code, 403)
        admin = self.client_as(3001)
        page = admin.get('/usuarios/auditoria')
        self.assertEqual(page.status_code, 200)
        self.assertIn('audit-root', page.get_data(as_text=True))
        data = admin.get('/usuarios/api/auditoria?usuario=3002&categoria=acesso_negado').get_json()
        self.assertTrue(data['ok'])
        self.assertGreaterEqual(data['total'], 1)
        self.assertEqual(data['items'][0]['nome'], 'Pessoa 3002')
        self.assertRegex(data['items'][0]['data_hora'], r'^\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}$')

    def test_falha_no_banco_nao_derruba_requisicao(self):
        with mock.patch.object(audit_log, '_connect', side_effect=sqlite3.OperationalError('disco cheio')):
            resp = self.client_as(3001).get('/teste/foto/z.png')
        self.assertEqual(resp.status_code, 200)

    def test_chave_de_retorno_desliga_gravacao(self):
        with mock.patch.dict('os.environ', {'QAPP_AUDIT': '0'}):
            resp = self.client_as(3001).get('/teste/foto/off.png')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.events(), [])

    def test_banco_de_auditoria_fora_do_registro_geral(self):
        with mock.patch.object(registro_geral, 'DBFILES_DIR', str(Path(self.tmp.name))):
            self.client_as(3001).get('/teste/foto/y.png')
            self.assertTrue(Path(self.db).exists())
            self.assertNotIn('auditoria', registro_geral._system_db_paths())

    def test_sem_rota_de_edicao_de_eventos(self):
        from scripts.preview_system_ui import app as preview
        rotas = [r for r in preview.url_map.iter_rules() if 'auditoria' in r.rule]
        self.assertTrue(rotas)
        for r in rotas:
            self.assertFalse(set(r.methods) & {'POST', 'PUT', 'PATCH', 'DELETE'}, r.rule)
        self.assertTrue(str(audit_log.AUDIT_DB_PATH).startswith(self.tmp.name))
        self.assertNotIn(str((Path(__file__).resolve().parents[1] / 'dbfiles')).lower(), str(PREVIEW_DB_DIR).lower())


if __name__ == '__main__':
    unittest.main()
