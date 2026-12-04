from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001  (deve vir primeiro: bancos temporários, nunca dbfiles/)

from io import BytesIO
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from flask import Flask
from openpyxl import load_workbook

from app.routes import bp
from app.routes.api import bi
from app.routes.sqe.galpao.coleta import _entradas_historico_xlsx, _query_entradas_historico


class GalpaoColetaEntradasTest(unittest.TestCase):
    def setUp(self):
        real_connect = sqlite3.connect
        uri = f'file:coleta_entradas_{uuid4().hex}?mode=memory&cache=shared'
        anchor = real_connect(uri, uri=True)
        self.addCleanup(anchor.close)
        anchor.executescript('''
                CREATE TABLE bd_galpao_estoque (
                    id INTEGER PRIMARY KEY, bqr TEXT, part_number TEXT, part_name TEXT,
                    qtde INTEGER, tipo TEXT, coletado TEXT, data_coleta TEXT,
                    endereco TEXT, obs_transferencia TEXT
                );
                CREATE TABLE bd_galpao_saidas (
                    id INTEGER PRIMARY KEY, bqr TEXT, part_number TEXT, part_name TEXT,
                    qtde INTEGER, tipo_saida TEXT, obs TEXT, data_saida TEXT,
                    endereco TEXT, estoque_tipo TEXT, estoque_coletado TEXT,
                    estoque_data_coleta TEXT, estoque_obs_transferencia TEXT
                );
                INSERT INTO bd_galpao_estoque VALUES
                    (1, 'BQR-A', 'PN-A', 'Peça A', 2, 'REPOSIÇÃO', 'SIM', '29/09/2026', 'A01', ''),
                    (2, 'MOV-PENDENTE', 'PN-M', 'Pendente', 1, 'MOVIMENTAÇÃO', 'NAO', '', '', ''),
                    (3, 'BQR-ATUAL', 'PN-B', 'Peça B', 4, 'REPOSIÇÃO', 'SIM', '30/09/2026', 'A02', '');
                INSERT INTO bd_galpao_saidas VALUES
                    (3, 'BQR-ANTIGO', 'PN-C', 'Peça C', 1, 'Descarte', '', '01/09/2026',
                     'B01', 'REPOSIÇÃO', 'SIM', '31/08/2026', ''),
                    (4, 'BQR-LEGADO', 'PN-D', 'Peça D', 3, 'Reparo', '', '02/09/2026',
                     'B02', NULL, NULL, NULL, NULL);
        ''')
        db_patch = patch('app.routes.sqe.galpao.coleta.get_db_path',
                         return_value=str(Path(__file__).resolve().parent / 'unused-sqe.db'))
        connection_patch = patch('app.routes.sqe.galpao.coleta.sqlite3.connect',
                                 side_effect=lambda *_args, **_kwargs: real_connect(uri, uri=True))
        db_patch.start()
        connection_patch.start()
        self.addCleanup(db_patch.stop)
        self.addCleanup(connection_patch.stop)

    def test_lists_current_and_exited_entries_without_losing_reused_ids(self):
        report = _query_entradas_historico({})
        self.assertEqual(report['total'], 4)
        self.assertEqual([row['bqr'] for row in report['items']],
                         ['BQR-LEGADO', 'BQR-ATUAL', 'BQR-ANTIGO', 'BQR-A'])
        self.assertEqual(report['items'][0]['data_entrada'], None)
        self.assertEqual(report['items'][0]['data_saida'], '02/09/2026')
        self.assertEqual({row['situacao'] for row in report['items']}, {'estoque', 'saida'})

    def test_search_status_and_pagination(self):
        stock = _query_entradas_historico({'situacao': 'estoque'})
        self.assertEqual(stock['total'], 2)
        self.assertTrue(all(row['situacao'] == 'estoque' for row in stock['items']))
        exited = _query_entradas_historico({'situacao': 'saida', 'q': 'PN-C'})
        self.assertEqual(exited['total'], 1)
        self.assertEqual(exited['items'][0]['data_entrada'], '31/08/2026')
        second = _query_entradas_historico({'per_page': '1', 'page': '2'})
        self.assertEqual(second['pages'], 4)
        self.assertEqual(second['items'][0]['bqr'], 'BQR-ATUAL')

    def test_authenticated_endpoint_returns_same_history(self):
        app = Flask(__name__)
        app.secret_key = 'test-only-secret'
        app.register_blueprint(bp)
        with patch('app.routes.user_can_access', return_value=True):
            with app.test_client() as client:
                with client.session_transaction() as session:
                    session.update(user_id=1, username='tester')
                response = client.get('/sqe/galpao/coleta/entradas?situacao=saida&per_page=1')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json['ok'])
        self.assertEqual(response.json['total'], 2)
        self.assertEqual(len(response.json['items']), 1)

    def test_xlsx_exports_all_filtered_rows_not_just_one_page(self):
        app = Flask(__name__)
        app.secret_key = 'test-only-secret'
        app.register_blueprint(bp)
        with patch('app.routes.user_can_access', return_value=True):
            with app.test_client() as client:
                with client.session_transaction() as session:
                    session.update(user_id=1, username='tester')
                response = client.get('/sqe/galpao/coleta/entradas/export?situacao=saida&per_page=1')
        self.assertEqual(response.status_code, 200)
        self.assertIn('entradas_galpao.xlsx', response.headers['Content-Disposition'])
        workbook = load_workbook(BytesIO(response.data), read_only=True)
        rows = list(workbook.active.values)
        self.assertEqual(len(rows), 3)
        self.assertEqual({row[2] for row in rows[1:]}, {'BQR-LEGADO', 'BQR-ANTIGO'})
        self.assertTrue(all(row[8] == 'Com saída' for row in rows[1:]))
        workbook.close()

    def test_bi_history_requires_configured_token_and_returns_flat_rows(self):
        app = Flask(__name__)
        app.add_url_rule('/bi', view_func=bi.api_bi_sqe_galpao_entradas_historico)
        with app.test_client() as client, patch.dict('os.environ', {'QAPP_BI_TOKEN': 'secret-token'}):
            denied = client.get('/bi')
            response = client.get('/bi?situacao=saida&per_page=1', headers={'X-QAPP-BI-Token': 'secret-token'})
        self.assertEqual(denied.status_code, 401)
        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.json, list)
        self.assertEqual(len(response.json), 2)
        self.assertTrue(all(row['situacao'] == 'saida' for row in response.json))

    def test_export_keeps_untrusted_spreadsheet_text_as_text(self):
        output = _entradas_historico_xlsx([{'id': 1, 'part_name': '=1+1', 'situacao': 'estoque'}])
        workbook = load_workbook(output)
        self.assertEqual(workbook.active['E2'].value, '=1+1')
        self.assertEqual(workbook.active['E2'].data_type, 's')
        workbook.close()


if __name__ == '__main__':
    unittest.main()
