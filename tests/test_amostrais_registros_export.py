import unittest
from unittest.mock import patch
from io import BytesIO

from flask import Flask
from openpyxl import load_workbook

from app.routes.sqe.registros import amostrais as amostrais_module
from app.routes.sqe.registros.amostrais import (
    _build_amostrais_workbook,
    _filter_amostrais,
)
from app import nav


class AmostraisRegistrosExportTests(unittest.TestCase):
    def setUp(self):
        self.items = [
            {
                'id': 1,
                'data': '2026-09-10 08:30:00',
                'data_br': '10/09/2026 08:30',
                'turno': '1o Turno',
                'part_number': 'PN-001',
                'part_name': 'Painel dianteiro',
                'predio': 'BODY SHOP',
                'qtd': '12',
                'qtd_ng': '2',
                'lote': 'L-100',
                'lote_case': 'CASE-1',
                'problema': '=HYPERLINK("unsafe")',
                'tipo': 'Amostral',
                'colaborador': 'Pessoa A',
            },
            {
                'id': 2,
                'data': '2026-09-15 16:10:00',
                'data_br': '15/09/2026 16:10',
                'turno': '2o Turno',
                'part_number': 'PN-002',
                'part_name': 'Porta traseira',
                'predio': 'PAINT SHOP',
                'qtd': '8',
                'qtd_ng': '0',
                'lote': 'L-200',
                'lote_case': '',
                'problema': 'Risco superficial',
                'tipo': 'Retrabalho',
                'colaborador': 'Pessoa B',
            },
        ]

    def test_filters_match_the_visible_table_controls(self):
        filtered = _filter_amostrais(
            self.items,
            {
                'search': 'porta',
                'predio': 'PAINT SHOP',
                'turno': '2o Turno',
                'tipo': 'Retrabalho',
                'date_start': '2026-09-01',
                'date_end': '2026-09-30',
            },
        )
        self.assertEqual([item['id'] for item in filtered], [2])
        self.assertEqual(filtered[0]['trabalho_label'], 'Retrabalho')

    def test_workbook_has_table_format_numbers_and_formula_protection(self):
        rows = _filter_amostrais(self.items, {})
        workbook = load_workbook(_build_amostrais_workbook(rows))
        worksheet = workbook['Registros Amostrais']

        self.assertEqual(worksheet.freeze_panes, 'A2')
        self.assertEqual(worksheet.max_row, 3)
        self.assertEqual(worksheet['H2'].value, 12)
        self.assertEqual(worksheet['I2'].value, 2)
        self.assertEqual(worksheet['L2'].value, "'=HYPERLINK(\"unsafe\")")
        self.assertEqual(len(worksheet.tables), 1)

    def test_export_endpoint_inherits_page_access(self):
        self.assertEqual(
            nav.ENDPOINT_ACCESS['main.sq_registros_amostrais_export'],
            nav.ENDPOINT_ACCESS['main.sq_registros_amostrais_registros'],
        )

    def test_export_response_contains_only_filtered_rows(self):
        app = Flask(__name__)
        with app.test_request_context(
            '/sqe/registros/amostrais/exportar?predio=PAINT+SHOP&tipo=Retrabalho'
        ), patch.object(amostrais_module, 'ensure_amostrais_table'), patch.object(
            amostrais_module, '_fetch_amostrais', return_value=self.items
        ):
            response = amostrais_module.sq_registros_amostrais_export.__wrapped__()

        self.assertEqual(response.status_code, 200)
        self.assertIn('amostrais_registros_', response.headers['Content-Disposition'])
        response.direct_passthrough = False
        workbook = load_workbook(BytesIO(response.get_data()))
        worksheet = workbook['Registros Amostrais']
        self.assertEqual(worksheet.max_row, 2)
        self.assertEqual(worksheet['E2'].value, 'PN-002')


if __name__ == '__main__':
    unittest.main()
