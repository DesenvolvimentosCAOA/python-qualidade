from io import BytesIO
import unittest
from unittest.mock import patch

from flask import Flask
from openpyxl import load_workbook

from app.routes.sqe.galpao import estoque


class GalpaoEstoqueExportTest(unittest.TestCase):
    def test_export_includes_validation_and_vehicle_without_pagination(self):
        app = Flask(__name__)
        items = [
            {'id': 1, 'bqr': 'CH-BQRC-1-26', 'approval_status_label': 'Aprovado',
             'modelo_versao': 'T1E MY ADAS', 'qtde': 3},
            {'id': 2, 'bqr': 'CG-BQRC-2-26', 'approval_status_label': 'Aguardando',
             'modelo_versao': 'S202 LV4', 'qtde': 5},
            {'id': 3, 'bqr': 'UNKNOWN', 'qtde': 1},
        ]
        args = {'marca': 'chery', 'page': '2', 'per_page': '1'}
        with app.test_request_context('/export'), patch.object(
            estoque, '_query_rows', return_value={'items': items}
        ) as query:
            response = estoque._export_workbook(args)
            response.direct_passthrough = False
            payload = response.get_data()
            self.assertIn('filtrado.xlsx', response.headers['Content-Disposition'])
            response.close()
        query.assert_called_once_with(args, paginate=False)
        workbook = load_workbook(BytesIO(payload))
        self.addCleanup(workbook.close)
        rows = list(workbook.active.values)
        self.assertEqual(rows[0], tuple(estoque.EXPORT_HEADERS[key] for key in estoque.EXPORT_COLUMNS))
        self.assertEqual(rows[1][:4], (1, 'CH-BQRC-1-26', 'Aprovado', 'T1E MY ADAS'))
        self.assertEqual(rows[2][:4], (2, 'CG-BQRC-2-26', 'Aguardando', 'S202 LV4'))
        self.assertEqual(rows[3][:4], (3, 'UNKNOWN', None, None))
        self.assertEqual(rows[1][6], 3)
        self.assertNotIn('modelo_versao', estoque.LIST_COLUMNS)

    def test_empty_export_keeps_new_headers(self):
        app = Flask(__name__)
        with app.test_request_context('/export'), patch.object(
            estoque, '_query_rows', return_value={'items': []}
        ):
            response = estoque._export_workbook({})
            response.direct_passthrough = False
            workbook = load_workbook(BytesIO(response.get_data()))
            self.addCleanup(workbook.close)
            self.assertEqual(workbook.active.max_row, 1)
            self.assertEqual(workbook.active.cell(1, 3).value, 'Valida\u00e7\u00e3o BQR')
            self.assertEqual(workbook.active.cell(1, 4).value, 'Modelo/Vers\u00e3o')
            self.assertIn('todos.xlsx', response.headers['Content-Disposition'])
            response.close()
