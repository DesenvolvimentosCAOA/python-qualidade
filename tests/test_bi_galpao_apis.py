import sqlite3
import unittest
from unittest.mock import patch

from flask import Flask

from app.routes.api import bi


class GalpaoBiApiTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(TESTING=True, SECRET_KEY='test')
        self.app.add_url_rule('/entradas', view_func=bi.api_bi_sqe_galpao_entradas)
        self.app.add_url_rule('/saidas', view_func=bi.api_bi_sqe_galpao_saidas)
        self.app.add_url_rule('/registros', view_func=bi.api_bi_sqe_administrativo_registros)
        self.client = self.app.test_client()

    @staticmethod
    def _connection(schema, rows):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        conn.execute(schema)
        for statement, values in rows:
            conn.execute(statement, values)
        conn.commit()
        return conn

    def test_entradas_returns_flat_rows_and_filters_brand(self):
        conn = self._connection(
            '''CREATE TABLE bd_galpao_idmov (
                id INTEGER, bqrmov TEXT, tipo TEXT, part_number TEXT, part_name TEXT,
                modelo TEXT, predio TEXT, qtd INTEGER, data TEXT, marca TEXT,
                colaborador TEXT, motivo TEXT
            )''',
            [
                ('INSERT INTO bd_galpao_idmov VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                 (1, 'CH-MOV-1-26', 'MOVIMENTACAO', 'PN-1', 'PECA 1', 'T1E', 'P11', 2, '23/09/2026', 'Chery', 'Ana', 'Entrada')),
                ('INSERT INTO bd_galpao_idmov VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                 (2, 'CG-MOV-2-26', 'MOVIMENTACAO', 'PN-2', 'PECA 2', 'C928', 'P11', 1, '23/09/2026', 'Changan', 'Bia', 'Entrada')),
            ],
        )
        with patch.dict('os.environ', {'QAPP_BI_TOKEN': ''}), \
             patch.object(bi.sqe_entradas, 'ensure_bd_galpao_idmov_table'), \
             patch.object(bi.sqe_entradas, '_get_conn', return_value=conn):
            response = self.client.get('/entradas?marca=Chery')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json), 1)
        self.assertEqual(response.json[0]['bqrmov'], 'CH-MOV-1-26')
        self.assertEqual(set(response.json[0]), set(bi.sqe_entradas.TABLE_COLUMNS))

    def test_saidas_requires_configured_token_and_filters_type(self):
        with patch.dict('os.environ', {'QAPP_BI_TOKEN': 'secret-token'}):
            denied = self.client.get('/saidas')
        self.assertEqual(denied.status_code, 401)

        conn = self._connection(
            '''CREATE TABLE bd_galpao_saidas (
                id INTEGER, bqr TEXT, part_number TEXT, part_name TEXT, qtde INTEGER,
                tipo_saida TEXT, obs TEXT, data_saida TEXT, endereco TEXT, id_estoque INTEGER
            )''',
            [
                ('INSERT INTO bd_galpao_saidas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                 (8, 'CH-BQRC-8-26', 'PN-8', 'PECA 8', 1, 'Descarte', '', '23/09/2026 10:00', 'A-01', 8)),
                ('INSERT INTO bd_galpao_saidas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                 (9, 'CH-BQRC-9-26', 'PN-9', 'PECA 9', 1, 'Reparo', '', '23/09/2026 11:00', 'A-02', 9)),
            ],
        )
        with patch.dict('os.environ', {'QAPP_BI_TOKEN': 'secret-token'}), \
             patch.object(bi.sqe_saidas, 'ensure_bd_galpao_saidas_table'), \
             patch.object(bi.sqe_saidas, '_get_conn', return_value=conn):
            response = self.client.get('/saidas?tipo_saida=Descarte', headers={'X-QAPP-BI-Token': 'secret-token'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.json], [8])

    def test_registros_returns_current_or_archived_rows_without_pagination(self):
        current_payload = {
            'items': [{'id': 10, 'bqr': 'CH-BQRC-10-26', 'source_table': 'id_ckd'}],
        }
        with patch.dict('os.environ', {'QAPP_BI_TOKEN': ''}), \
             patch.object(bi.sqe_registros, '_query_table_rows', return_value=current_payload) as query:
            response = self.client.get('/registros?marca=Chery')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json[0]['arquivo'])
        query.assert_called_once()
        self.assertEqual(query.call_args.args[0], 'id_ckd')
        self.assertFalse(query.call_args.kwargs['include_pagination'])

        archived_payload = {
            'items': [{'id': 11, 'bqr': 'CH-BQRC-11-25', 'source_table': 'id_ckd_arquivo'}],
        }
        with patch.dict('os.environ', {'QAPP_BI_TOKEN': ''}), \
             patch.object(bi.sqe_registros, '_query_table_rows', return_value=archived_payload) as query:
            response = self.client.get('/registros?arquivo=1')
        self.assertTrue(response.json[0]['arquivo'])
        self.assertEqual(query.call_args.args[0], 'id_ckd_arquivo')


if __name__ == '__main__':
    unittest.main()
