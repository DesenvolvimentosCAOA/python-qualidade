"""Usuários: colunas Turno e Estação (migração incremental, validação, filtros, API e telas)."""
from scripts.preview_system_ui import app  # noqa: I001  (deve vir primeiro: bancos temporários)

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from app.routes.usuarios import bd_usuarios, index as usuarios_index

ROOT = Path(__file__).resolve().parents[1]
OLD_SCHEMA = """
CREATE TABLE usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT, Nome TEXT, Matricula INTEGER UNIQUE, Senha TEXT,
    Setor TEXT, Cargo TEXT, Nivel_User TEXT, Colaborador TEXT
)"""


class _TempUsersDb(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / 'core.db')
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute(OLD_SCHEMA)
            conn.executemany(
                'INSERT INTO usuarios (Nome, Matricula, Senha, Setor, Cargo, Nivel_User, Colaborador) VALUES (?,?,?,?,?,?,?)',
                [('Ana', 1001, 'h1', 'QUALIDADE QA', 'INSPETOR', 'basico', '0001001 - Ana'),
                 ('Bruno', 1002, 'h2', 'LOGISTICA', 'LIDER', 'lideranca', '0001002 - Bruno')])
            conn.commit()
        self.patches = [mock.patch.object(bd_usuarios, 'DB_PATH', self.db),
                        mock.patch.object(bd_usuarios, '_SCHEMA_READY', False),
                        mock.patch.object(usuarios_index, 'DB_PATH', self.db)]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in reversed(self.patches):
            patch.stop()
        self.tmp.cleanup()

    def rows(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(r) for r in conn.execute('SELECT * FROM usuarios ORDER BY Matricula')]


class MigrationTests(_TempUsersDb):
    def test_adds_columns_without_touching_existing_rows(self):
        before = self.rows()
        bd_usuarios.ensure_schema()
        after = self.rows()
        self.assertEqual(len(after), len(before))
        for old, new in zip(before, after):
            self.assertEqual({k: new[k] for k in old}, old)  # nada existente muda
            self.assertIsNone(new['Turno'])
            self.assertIsNone(new['Estacao'])

    def test_is_idempotent(self):
        bd_usuarios.ensure_schema()
        bd_usuarios._SCHEMA_READY = False
        bd_usuarios.ensure_schema()
        with closing(sqlite3.connect(self.db)) as conn:
            columns = [r[1] for r in conn.execute('PRAGMA table_info(usuarios)')]
        self.assertEqual(columns.count('Turno'), 1)
        self.assertEqual(columns.count('Estacao'), 1)


class NormalizationTests(unittest.TestCase):
    def test_turno_accepts_variations(self):
        cases = {'1°': '1°', '1º': '1°', '1': '1°', '2 turno': '2°', '3º Turno': '3°', 'adm': 'ADM',
                 'Administrativo': 'ADM', '12*36': '12*36', '12x36': '12*36', '12/36': '12*36', '': '', None: ''}
        for raw, expected in cases.items():
            self.assertEqual(bd_usuarios._normalize_turno(raw), expected, raw)

    def test_turno_rejects_unknown(self):
        for raw in ('4°', 'noite', '6x1'):
            with self.assertRaises(ValueError):
                bd_usuarios._normalize_turno(raw)

    def test_estacao_free_text(self):
        self.assertEqual(bd_usuarios._normalize_estacao('  trim   05 '), 'TRIM 05')
        self.assertEqual(bd_usuarios._normalize_estacao(''), '')
        with self.assertRaises(ValueError):
            bd_usuarios._normalize_estacao('X' * 61)


class ListAndApiTests(_TempUsersDb):
    def setUp(self):
        super().setUp()
        bd_usuarios.ensure_schema()
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("UPDATE usuarios SET Turno='2°', Estacao='TRIM 05' WHERE Matricula=1001")
            conn.commit()

    def test_list_filters_and_search(self):
        page = bd_usuarios.list_users_page(turno='2°')
        self.assertEqual([u['Matricula'] for u in page['items']], [1001])
        self.assertEqual(page['items'][0]['Estacao'], 'TRIM 05')
        self.assertEqual([u['Matricula'] for u in bd_usuarios.list_users_page(turno='SEM')['items']], [1002])
        self.assertEqual([u['Matricula'] for u in bd_usuarios.list_users_page(q='trim')['items']], [1001])
        self.assertEqual([u['Matricula'] for u in bd_usuarios.list_users_page(estacao='trim 05')['items']], [1001])
        filters = bd_usuarios.list_user_filters()
        self.assertEqual(filters['turnos'], ['1°', '2°', '3°', 'ADM', '12*36'])
        self.assertEqual(filters['estacoes'], ['TRIM 05'])
        self.assertEqual(bd_usuarios.get_user_by_matricula(1001)['Turno'], '2°')

    def _client(self):
        # App mínimo com o blueprint real (o app de prévia bloqueia escrita em /usuarios/api/).
        from flask import Flask
        from app.routes import bp
        api_app = Flask(__name__, template_folder=str(ROOT / 'templates'))
        api_app.secret_key = 'test-only'
        api_app.register_blueprint(bp)
        client = api_app.test_client()
        with client.session_transaction() as sess:
            sess.update(user_id=1, username='0000000', perfil='Administrador')
        return client

    @mock.patch('app.routes.user_can_access', return_value=True)
    def test_update_validates_and_keeps_fields_when_omitted(self, _allowed):
        client = self._client()
        base = {'Nome': 'Bruno', 'Setor': 'LOGISTICA', 'Cargo': 'LIDER', 'Nivel_User': 'lideranca'}
        bad = client.put('/usuarios/api/1002', json={**base, 'Turno': 'noite'})
        self.assertEqual(bad.status_code, 400)
        ok = client.put('/usuarios/api/1002', json={**base, 'Turno': '12x36', 'Estacao': ' paint  02 '})
        self.assertEqual(ok.get_json(), {'ok': True})
        row = next(r for r in self.rows() if r['Matricula'] == 1002)
        self.assertEqual((row['Turno'], row['Estacao']), ('12*36', 'PAINT 02'))
        # Cliente sem os campos novos não apaga Turno/Estação.
        client.put('/usuarios/api/1002', json={**base, 'Nome': 'Bruno S.'})
        row = next(r for r in self.rows() if r['Matricula'] == 1002)
        self.assertEqual((row['Nome'], row['Turno'], row['Estacao']), ('Bruno S.', '12*36', 'PAINT 02'))


class TemplateTests(unittest.TestCase):
    def test_ui_has_fields(self):
        acessos = (ROOT / 'templates/usuarios/acessos.html').read_text(encoding='utf-8')
        script = (ROOT / 'static/js/usuarios/acessos.js').read_text(encoding='utf-8')
        cadastro = (ROOT / 'templates/usuarios/cadastro.html').read_text(encoding='utf-8')
        for element_id in ('usu-turno', 'usu-edit-turno', 'usu-edit-estacao', 'usu-estacoes'):
            self.assertIn(f'id="{element_id}"', acessos)
            self.assertIn(f"'{element_id}'", script)
        self.assertIn('<th>Turno</th>', acessos)
        self.assertIn('<th>Estação</th>', acessos)
        self.assertIn('name="turno"', cadastro)
        self.assertIn('name="estacao"', cadastro)
        self.assertIn("payload.Turno = ", script)
        self.assertIn("url.searchParams.set('turno'", script)


if __name__ == '__main__':
    unittest.main()
