import sqlite3
import unittest
from unittest.mock import patch

from app import db_sqlite


class SalvageSchemaTest(unittest.TestCase):
    def test_tables_are_created_and_existing_rows_preserved(self):
        connection = sqlite3.connect(':memory:')
        connection.execute('CREATE TABLE bd_svg_arquivo (bqr TEXT)')
        connection.execute('INSERT INTO bd_svg_arquivo (bqr) VALUES (?)', ('BQR-001',))

        class NonClosingConnection:
            def __init__(self, wrapped):
                self.wrapped = wrapped

            def __getattr__(self, name):
                return getattr(self.wrapped, name)

            def close(self):
                pass

        with patch.object(db_sqlite, 'get_conn', return_value=NonClosingConnection(connection)):
            db_sqlite.init_salvage()
            db_sqlite.init_salvage()

        for table_name in db_sqlite.SALVAGE_TABLES:
            columns = [
                row[1] for row in connection.execute(f'PRAGMA table_info("{table_name}")')
            ]
            self.assertEqual(columns, list(db_sqlite.SALVAGE_COLUMNS))
        self.assertEqual(
            connection.execute('SELECT bqr FROM bd_svg_arquivo').fetchall(),
            [('BQR-001',)],
        )
        self.assertLess(columns.index('defeito'), columns.index('status_peça'))
        connection.close()


if __name__ == '__main__':
    unittest.main()
