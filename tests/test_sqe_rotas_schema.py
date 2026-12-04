import sqlite3
import unittest
from unittest.mock import patch

from app import db_sqlite


class NonClosingConnection:
    def __init__(self, wrapped):
        self.wrapped = wrapped

    def __getattr__(self, name):
        return getattr(self.wrapped, name)

    def close(self):
        pass


class SqeRotasSchemaTest(unittest.TestCase):
    def _columns(self, connection, table_name):
        return [row[1] for row in connection.execute(f'PRAGMA table_info("{table_name}")')]

    def test_tables_are_created_idempotently(self):
        connection = sqlite3.connect(':memory:')
        with patch.object(db_sqlite, 'get_conn', return_value=NonClosingConnection(connection)):
            db_sqlite.init_sqe_rotas()
            db_sqlite.init_sqe_rotas()

        self.assertEqual(
            self._columns(connection, db_sqlite.SQE_ROTAS_REGISTRO_TABLE),
            list(db_sqlite.SQE_ROTAS_REGISTRO_COLUMNS),
        )
        self.assertEqual(
            self._columns(connection, db_sqlite.SQE_ROTAS_ATIVIDADES_TABLE),
            list(db_sqlite.SQE_ROTAS_ATIVIDADES_COLUMNS),
        )

        connection.execute(
            'INSERT INTO bd_rotas_registro_sqe (id_rota, part_number) VALUES (?, ?)',
            ('ROTA-001', 'PN-1'),
        )
        with self.assertRaises(sqlite3.IntegrityError):
            connection.execute(
                'INSERT INTO bd_rotas_registro_sqe (id_rota) VALUES (?)', ('ROTA-001',)
            )

        connection.execute(
            'INSERT INTO bd_rotas_atividades_sqe (id_rota, turno) VALUES (?, ?)',
            ('ROTA-001', '1º'),
        )
        connection.execute(
            'INSERT INTO bd_rotas_atividades_sqe (id_rota, turno) VALUES (?, ?)',
            ('ROTA-001', '2º'),
        )
        rows = connection.execute(
            'SELECT id, qtd_ok, qtd_ng FROM bd_rotas_atividades_sqe ORDER BY id'
        ).fetchall()
        self.assertEqual(rows, [(1, 0, 0), (2, 0, 0)])
        with self.assertRaises(sqlite3.IntegrityError):
            connection.execute('INSERT INTO bd_rotas_atividades_sqe (turno) VALUES (?)', ('1º',))

        indexes = {
            row[1] for row in connection.execute(
                'PRAGMA index_list("bd_rotas_atividades_sqe")'
            )
        }
        self.assertIn('idx_bd_rotas_atividades_sqe_id_rota', indexes)
        self.assertIn('idx_bd_rotas_atividades_sqe_data', indexes)
        connection.close()

    def test_missing_columns_are_added_preserving_rows(self):
        connection = sqlite3.connect(':memory:')
        connection.execute('CREATE TABLE bd_rotas_atividades_sqe (id_rota TEXT)')
        connection.execute(
            'INSERT INTO bd_rotas_atividades_sqe (id_rota) VALUES (?)', ('ROTA-001',)
        )
        with patch.object(db_sqlite, 'get_conn', return_value=NonClosingConnection(connection)):
            db_sqlite.init_sqe_rotas()

        columns = self._columns(connection, db_sqlite.SQE_ROTAS_ATIVIDADES_TABLE)
        self.assertEqual(set(columns), set(db_sqlite.SQE_ROTAS_ATIVIDADES_COLUMNS))
        self.assertEqual(
            connection.execute(
                'SELECT id_rota, qtd_ok, qtd_ng FROM bd_rotas_atividades_sqe'
            ).fetchall(),
            [('ROTA-001', 0, 0)],
        )
        connection.close()


if __name__ == '__main__':
    unittest.main()
