"""Banco de Nacionais no projeto (bind 'nacionais'): caminho, consumidores e script de migração."""
from scripts.preview_system_ui import app  # noqa: I001,F401  (deve vir primeiro: bancos temporários)

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from app import db_sqlite
from scripts import migrate_nacionais_db as migrate


def _make_db(path: Path, rows: int = 3) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute('CREATE TABLE job_nacionais (id INTEGER PRIMARY KEY, part_number TEXT)')
        conn.execute('CREATE TABLE bd_triagem_nacional (id INTEGER PRIMARY KEY, obs TEXT)')
        conn.executemany('INSERT INTO job_nacionais (part_number) VALUES (?)', [(f'PN{i}',) for i in range(rows)])
        conn.execute("INSERT INTO bd_triagem_nacional (obs) VALUES ('x')")
        conn.commit()


class BindPathTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.db_root = base / 'QAPP' / 'dbfiles'
        self.project = self.db_root / 'nacionais' / 'app.db'
        self.legacy = base / 'dbfiles' / 'nacionais' / 'app.db'
        self.patches = [
            mock.patch.object(db_sqlite, '_DB_ROOT', str(self.db_root)),
            mock.patch.object(db_sqlite, 'LEGACY_NACIONAIS_DB_PATH', str(self.legacy)),
            mock.patch.dict(os.environ, {}, clear=False),
        ]
        for patch in self.patches:
            patch.start()
        os.environ.pop('QAPP_NACIONAIS_DB_PATH', None)

    def tearDown(self):
        for patch in reversed(self.patches):
            patch.stop()
        self.tmp.cleanup()

    def test_project_file_is_default_when_nothing_exists(self):
        self.assertEqual(db_sqlite._nacionais_db_path(), str(self.project))

    def test_falls_back_to_legacy_while_project_file_is_empty(self):
        _make_db(self.legacy)
        self.project.parent.mkdir(parents=True)
        self.project.touch()  # arquivo de 0 bytes, como hoje em produção
        self.assertEqual(db_sqlite._nacionais_db_path(), str(self.legacy))

    def test_project_file_wins_once_migrated(self):
        _make_db(self.legacy)
        _make_db(self.project)
        self.assertEqual(db_sqlite._nacionais_db_path(), str(self.project))

    def test_env_override_wins(self):
        _make_db(self.project)
        os.environ['QAPP_NACIONAIS_DB_PATH'] = str(self.legacy)
        self.assertEqual(db_sqlite._nacionais_db_path(), str(self.legacy))


class ConsumerTests(unittest.TestCase):
    def test_legacy_path_points_outside_project_but_preview_isolates_it(self):
        source = Path(db_sqlite.__file__).read_text(encoding='utf-8')
        self.assertIn("os.path.join(os.path.dirname(_ROOT_DIR), 'dbfiles', 'nacionais', 'app.db')", source)
        # No preview/testes o recuo também é redirecionado: nunca abre C:\dbfiles real.
        self.assertNotIn(os.path.abspath(r'C:\dbfiles'), os.path.abspath(db_sqlite.LEGACY_NACIONAIS_DB_PATH))

    def test_every_consumer_uses_the_bind(self):
        from app.routes.banco_dados import api
        from app.routes.nacionais import banco_dados
        from app.routes.sqe.reclamacoes import id as reclamacoes_id, pecas

        expected = os.path.abspath(db_sqlite.get_db_path('nacionais'))
        self.assertNotIn(os.path.abspath(r'C:\dbfiles'), expected)  # preview: temporário
        self.assertEqual(os.path.abspath(banco_dados.DB_PATH), expected)
        self.assertEqual(os.path.abspath(reclamacoes_id.DB_PATH_NACIONAIS), expected)
        self.assertEqual(pecas._nacionais_db_path(), expected)
        for opener in (banco_dados._get_conn, api._get_nacionais_conn):
            with closing(opener()) as conn:
                path = conn.execute('PRAGMA database_list').fetchone()[2]
            self.assertEqual(os.path.abspath(path), expected)

    def test_no_relative_nacionais_paths_left(self):
        root = Path(__file__).resolve().parents[1] / 'app'
        offenders = [str(p.relative_to(root)) for p in root.rglob('*.py')
                     if '../dbfiles/nacionais' in p.read_text(encoding='utf-8', errors='ignore')]
        self.assertEqual(offenders, [])



class NacionaisScopeTests(unittest.TestCase):
    """Out/2026: Nacionais recomeçou do zero (IDs NBR seguem gerados em SQE/LOG).

    23/10/2026: a pedido do usuário, Controle › Registros de BQR voltou como consulta somente leitura dos NBR.
    10/11/2026: a pedido do usuário, entrou Fechamento IDF › Bases IDF e Pré-fechamento IDF (Fases 1 e 2 do IDF nacional).
    As demais páginas removidas (Reclamações, Pendências, RNC/AQ, Triagem, Registro de Fornecedor) seguem fora.
    """

    def test_only_job_allotment_and_bqr_records(self):
        from app.nav import NAV_CONFIG
        endpoints = [item['endpoint'] for group in NAV_CONFIG['nacionais'] for item in group['items']]
        self.assertEqual(endpoints, ['main.nacionais_job_allotment', 'main.nacionais_controle_registros_bqr',
                                     'main.nacionais_idf_bases', 'main.nacionais_idf_pre_fechamento'])
        pages = {rule.rule for rule in app.url_map.iter_rules() if rule.rule.startswith('/nacionais')}
        self.assertIn('/nacionais/banco-dados/job-allotment', pages)
        controle = sorted(page for page in pages if page.startswith('/nacionais/controle'))
        self.assertEqual(controle, sorted([
            '/nacionais/controle/registros-bqr', '/nacionais/controle/registros-bqr/data',
            '/nacionais/controle/registros-bqr/export', '/nacionais/controle/registros-bqr/<bqr>/detail',
            '/nacionais/controle/registros-bqr/<bqr>/evidencias', '/nacionais/controle/registros-bqr/<bqr>/evidencias.zip',
            '/nacionais/controle/registros-bqr/<bqr>/evidencias/<path:filename>',
        ]))
        self.assertFalse([page for page in pages if 'registro-fornecedor' in page])
        controle_methods = {method for rule in app.url_map.iter_rules() if rule.rule.startswith('/nacionais/controle')
                            for method in rule.methods}
        self.assertFalse(controle_methods & {'POST', 'PUT', 'PATCH', 'DELETE'})

    def test_nbr_prefix_still_generated_outside_nacionais(self):
        source = (Path(__file__).resolve().parents[1] / 'app/routes/sqe/reclamacoes/id.py').read_text(encoding='utf-8')
        self.assertIn("'nacional': 'NBR'", source)


class MigrationScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.source = base / 'old' / 'app.db'
        self.target = base / 'QAPP' / 'dbfiles' / 'nacionais' / 'app.db'
        self.backups = base / 'backups'
        _make_db(self.source, rows=5)
        self.target.parent.mkdir(parents=True)
        self.target.touch()
        self.source_sha = migrate.digest(self.source)

    def tearDown(self):
        self.tmp.cleanup()

    def run_migration(self, apply=True, running=False):
        with mock.patch.object(migrate, 'service_running', return_value=running):
            return migrate.run(self.source, self.target, self.backups, apply, False, 8000)

    def test_check_mode_writes_nothing(self):
        report = self.run_migration(apply=False)
        self.assertEqual(report['status'], 'check-ok')
        self.assertEqual(self.target.stat().st_size, 0)
        self.assertFalse(self.backups.exists())

    def test_apply_copies_everything_and_keeps_backup(self):
        report = self.run_migration()
        self.assertEqual(report['status'], 'migrated')
        self.assertEqual(migrate.inspect(self.target)['tables'], {'bd_triagem_nacional': 1, 'job_nacionais': 5})
        folder = next(self.backups.iterdir())
        self.assertTrue((folder / 'origem_app.db').exists())
        self.assertTrue((folder / 'destino_vazio_anterior.db').exists())
        self.assertTrue((folder / 'relatorio.json').exists())
        self.assertFalse(self.target.with_name('app.db.migrating').exists())
        self.assertEqual(migrate.digest(self.source), self.source_sha)  # origem intacta

    def test_refuses_when_service_is_running(self):
        with self.assertRaisesRegex(RuntimeError, 'porta 8000'):
            self.run_migration(running=True)
        self.assertEqual(self.target.stat().st_size, 0)
        self.assertFalse(self.backups.exists())

    def test_refuses_second_run_over_populated_target(self):
        self.run_migration()
        with self.assertRaisesRegex(RuntimeError, 'Destino já tem tabelas'):
            self.run_migration()

    def test_refuses_empty_source(self):
        self.source.unlink()
        self.source.touch()
        with self.assertRaises(FileNotFoundError):
            self.run_migration(apply=False)


if __name__ == '__main__':
    unittest.main()
