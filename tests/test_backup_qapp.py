import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from scripts.backup_qapp import backup, verify


class BackupTest(unittest.TestCase):
    def test_backup_restores_database_and_detects_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            source.mkdir()
            (source / 'photo.jpg').write_bytes(b'test-photo')
            (source / 'node_modules').mkdir()
            (source / 'node_modules' / 'ignored.txt').write_text('ignored')
            with closing(sqlite3.connect(source / 'app.db')) as conn:
                conn.execute('CREATE TABLE stock (id INTEGER, qty INTEGER)')
                conn.execute('INSERT INTO stock VALUES (1, 12)')
                conn.commit()
            config = {'destination': str(root / 'backup'), 'sources': [
                {'name': 'application', 'path': str(source), 'application': True}]}
            folder = backup(config)
            self.assertEqual(verify(folder), 2)
            self.assertFalse((folder / 'application' / 'node_modules').exists())
            with closing(sqlite3.connect(folder / 'application' / 'app.db')) as conn:
                self.assertEqual(conn.execute('SELECT qty FROM stock').fetchone()[0], 12)
            self.assertEqual(json.loads((folder / 'manifest.json').read_text())['status'], 'verified')
            (folder / 'application' / 'photo.jpg').write_bytes(b'corrupted')
            with self.assertRaises(ValueError):
                verify(folder)

    def test_missing_source_and_overlapping_destination_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(FileNotFoundError):
                backup({'destination': str(root / 'backup'), 'sources': [
                    {'name': 'source', 'path': str(root / 'missing')}]})
            with self.assertRaises(ValueError):
                backup({'destination': str(root / 'backup'), 'sources': [
                    {'name': 'source', 'path': str(root)}]})

    def test_committed_wal_data_is_in_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            source.mkdir()
            with closing(sqlite3.connect(source / 'app.db')) as conn:
                conn.execute('PRAGMA journal_mode=WAL')
                conn.execute('CREATE TABLE events (id INTEGER)')
                conn.execute('INSERT INTO events VALUES (42)')
                conn.commit()
                folder = backup({'destination': str(root / 'backup'), 'sources': [
                    {'name': 'application', 'path': str(source), 'application': True}]})
                self.assertFalse((folder / 'application' / 'app.db-wal').exists())
                with closing(sqlite3.connect(folder / 'application' / 'app.db')) as restored:
                    self.assertEqual(restored.execute('SELECT id FROM events').fetchone()[0], 42)

    def test_copy_failure_is_not_marked_as_completed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            source.mkdir()
            (source / 'photo.jpg').write_bytes(b'photo')
            with patch('scripts.backup_qapp.shutil.copy2', side_effect=OSError('disk error')):
                with self.assertRaises(OSError):
                    backup({'destination': str(root / 'backup'), 'sources': [
                        {'name': 'source', 'path': str(source)}]})
            folders = list((root / 'backup').iterdir())
            self.assertEqual(len(folders), 1)
            self.assertTrue(folders[0].name.endswith('.partial'))
            self.assertEqual(json.loads((folders[0] / 'manifest.json').read_text())['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
