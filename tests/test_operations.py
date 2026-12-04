from contextlib import closing, contextmanager
import json
import logging
from pathlib import Path
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from flask import Flask
from app.operations import OperationalFormatter, configure, register
from scripts.release_qapp import package, verify_release
from scripts.restore_qapp_drill import restore
from scripts.backup_qapp import backup
from scripts.deploy_qapp_code import install, rollback, code_path
from scripts.backup_retention import retain
from scripts.secondary_qapp_backup import copy_secondary


class OperationsTest(unittest.TestCase):
    @contextmanager
    def directory(self):
        with tempfile.TemporaryDirectory() as directory:
            try:
                yield directory
            finally:
                self.tearDown()

    def test_log_redacts_message_arguments_and_exception_text(self):
        try:
            raise ValueError('password=private-secret')
        except ValueError:
            import sys
            record = logging.LogRecord('app', logging.ERROR, __file__, 1,
                                       'token=%s', ('secret-token',), sys.exc_info())
        result = OperationalFormatter().format(record)
        self.assertNotIn('private-secret', result)
        self.assertNotIn('secret-token', result)
        self.assertEqual(json.loads(result)['exception_type'], 'ValueError')

    def test_config_falls_back_without_breaking_legacy_sessions(self):
        with self.directory() as directory, patch.dict(os.environ, {'QAPP_ENV': 'production', 'QAPP_SECRET_KEY': 'short'}, clear=True):
            root = Path(directory)
            (root / 'config').mkdir()
            (root / 'config/operations.production.json').write_text('{"QAPP_PORT": -1}')
            app = Flask('operations-test')
            app.secret_key = 'legacy-existing'
            configure(app, root)
            self.assertEqual(app.secret_key, 'legacy-existing')
            self.assertEqual(app.config['QAPP_PORT'], 8000)

    def test_readiness_is_local_and_does_not_create_missing_database(self):
        with self.directory() as directory, patch.dict(os.environ, {}, clear=True):
            root = Path(directory)
            app = Flask('operations-health-test')
            configure(app, root)
            path = root / 'missing.db'
            register(app, [path])
            client = app.test_client()
            self.assertEqual(client.get('/health/live').status_code, 200)
            self.assertEqual(client.get('/health/ready').status_code, 503)
            self.assertFalse(path.exists())
            self.assertEqual(client.get('/health/ready', environ_overrides={'REMOTE_ADDR': '10.0.0.1'}, headers={'X-Forwarded-For': '127.0.0.1'}).status_code, 403)
            with closing(sqlite3.connect(path)) as conn:
                conn.execute('CREATE TABLE test(id INTEGER)')
                conn.commit()
            response = client.get('/health/ready?token=secret-token')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            self.assertEqual(len(response.headers['X-QAPP-Request-ID']), 32)
            log = (root / 'logs/operations.jsonl').read_text()
            self.assertNotIn('secret-token', log)

    def test_code_release_has_no_database_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'source/app').mkdir(parents=True)
            (root / 'source/app/test.py').write_text('pass')
            (root / 'source/dbfiles').mkdir()
            (root / 'source/dbfiles/data.db').write_text('database')
            folder = package(root / 'source', root / 'releases')
            self.assertEqual(len(verify_release(folder)['files']), 1)
            self.assertFalse((folder / 'dbfiles').exists())
            (folder / 'app/test.py').write_text('changed')
            with self.assertRaises(ValueError):
                verify_release(folder)

    def test_restore_is_isolated_and_cannot_overwrite_existing_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'source').mkdir()
            (root / 'source/file.txt').write_text('original')
            folder = backup({'destination': str(root / 'backup'), 'sources': [
                {'name': 'application', 'path': str(root / 'source')}]})
            restored = restore(folder, root / 'restore')
            self.assertEqual((restored / 'application/file.txt').read_text(), 'original')
            with self.assertRaises(ValueError):
                restore(folder, root / 'restore')

    def test_deploy_rollback_preserves_databases_and_rejects_new_user_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'source/app').mkdir(parents=True)
            (root / 'source/app/test.py').write_text('new code')
            (root / 'target/app').mkdir(parents=True)
            (root / 'target/app/test.py').write_text('old code')
            (root / 'target/dbfiles').mkdir()
            (root / 'target/dbfiles/data.db').write_bytes(b'preserved')
            release = package(root / 'source', root / 'releases')
            journal = install(release, root / 'target', root / 'journal')
            self.assertEqual((root / 'target/app/test.py').read_text(), 'new code')
            rollback(journal)
            self.assertEqual((root / 'target/app/test.py').read_text(), 'old code')
            self.assertEqual((root / 'target/dbfiles/data.db').read_bytes(), b'preserved')
            journal = install(release, root / 'target', root / 'journal2')
            (root / 'target/app/test.py').write_text('user changed code')
            with self.assertRaises(ValueError):
                rollback(journal)
            with self.assertRaises(ValueError):
                code_path(root / 'target', 'app/../dbfiles/data.txt')

    def test_retention_preview_never_removes_unowned_or_partial_backups(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for number in range(5):
                folder = root / f'QAPP_20261008T01000{number}_000000Z'
                folder.mkdir()
                (folder / 'manifest.json').write_text(json.dumps({'creator': 'qapp-backup/v1',
                    'status': 'verified', 'completed_at': f'2026-10-08T01:00:0{number}+00:00'}))
            old = root / 'QAPP_20261007T010000_000000Z'
            old.mkdir()
            (old / 'manifest.json').write_text('{"status":"verified"}')
            partial = root / 'QAPP_20261006T010000_000000Z.partial'
            partial.mkdir()
            self.assertEqual(len(retain(root, keep=2)), 3)
            self.assertEqual(len(list(root.iterdir())), 7)
            retain(root, keep=2, apply=True)
            self.assertEqual(len(list(root.iterdir())), 4)
            self.assertTrue(old.exists())
            self.assertTrue(partial.exists())

    def test_secondary_copy_is_verified_and_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'source').mkdir()
            (root / 'source/data.txt').write_text('preserved')
            folder = backup({'destination': str(root / 'backup'), 'sources': [
                {'name': 'application', 'path': str(root / 'source')}]})
            secondary = copy_secondary(folder, root / 'external')
            self.assertEqual((secondary / 'application/data.txt').read_text(), 'preserved')
            with self.assertRaises(FileExistsError):
                copy_secondary(folder, root / 'external')

    def tearDown(self):
        # Windows cannot remove temporary directories with open rotating log files.
        logger = logging.getLogger('qapp.operations')
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
            logging.getLogger().removeHandler(handler)
            handler.close()


if __name__ == '__main__':
    unittest.main()
