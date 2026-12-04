from __future__ import annotations

from io import BytesIO
import sqlite3
import unittest
from unittest.mock import patch
from uuid import uuid4

from openpyxl import load_workbook

from app import create_app
from app.routes.fqe import importados


class FqeControlePedidosExportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.uri = f'file:fqe_orders_export_{uuid4().hex}?mode=memory&cache=shared'
        self.anchor = sqlite3.connect(self.uri, uri=True)
        self.anchor.row_factory = sqlite3.Row
        self.connection_patch = patch.object(importados, 'get_conn', self._connect)
        self.init_patch = patch.object(importados, 'init_fqe', return_value=None)
        self.date_patch = patch.object(importados, 'brasilia_date', return_value='2026-08-06')
        self.connection_patch.start()
        self.init_patch.start()
        self.date_patch.start()
        self._seed()
        self.app = create_app()
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session['user_id'] = 1
            session['username'] = '0000000'
            session['perfil'] = 'Administrador'

    def tearDown(self) -> None:
        self.date_patch.stop()
        self.init_patch.stop()
        self.connection_patch.stop()
        self.anchor.close()

    def _connect(self, _bind: str) -> sqlite3.Connection:
        connection = sqlite3.connect(self.uri, uri=True)
        connection.row_factory = sqlite3.Row
        return connection

    def _seed(self) -> None:
        definitions = ', '.join(f'"{column}" TEXT' for column in importados.REQUEST_COLUMNS)
        self.anchor.execute(f'CREATE TABLE solicitacao_pecas_cbu ({definitions})')
        columns = ', '.join(f'"{column}"' for column in importados.REQUEST_COLUMNS)
        placeholders = ', '.join('?' for _ in importados.REQUEST_COLUMNS)
        first = {column: '' for column in importados.REQUEST_COLUMNS}
        first.update({
            'part_number': 'PN-001', 'part_name': 'PECA 1', 'quantidade': 2,
            'versao': 'T18_FL4PHEV', 'model_cbu': 'Tiggo 8 PHEV', 'vin_cbu': 'VIN001',
            'pedido_no': 'PED-1', 'status_pedido': 'Solicitado', 'data_solicitacao': '2026-08-01 10:00:00',
        })
        second = {column: '' for column in importados.REQUEST_COLUMNS}
        second.update({
            'part_number': 'PN-002', 'part_name': 'PECA 2', 'quantidade': 3,
            'versao': 'T1E_24LPHEV', 'model_cbu': 'Tiggo 7 PHEV', 'vin_cbu': 'VIN002',
            'pedido_no': 'PED-2', 'nota_fiscal': 'NF-2', 'status_pedido': 'Recebido',
            'data_solicitacao': '02/08/2026', 'data_chegada_pedido': '2026-08-05',
        })
        self.anchor.executemany(
            f'INSERT INTO solicitacao_pecas_cbu ({columns}) VALUES ({placeholders})',
            [[row[column] for column in importados.REQUEST_COLUMNS] for row in (first, second)],
        )
        self.anchor.commit()

    def test_export_contains_every_row_and_column(self) -> None:
        response = self.client.get('/fqe/importados/controle-pedidos/exportar')
        self.assertEqual(response.status_code, 200)
        self.assertIn('pedidos_cbu_20260806.xlsx', response.headers['Content-Disposition'])
        workbook = load_workbook(BytesIO(response.data), data_only=True)
        worksheet = workbook['Pedidos CBU']
        self.assertEqual([cell.value for cell in worksheet[1]], list(importados.REQUEST_COLUMNS))
        self.assertEqual(worksheet.max_row, 3)
        self.assertEqual(worksheet.freeze_panes, 'A2')
        self.assertIn('PedidosCBU', worksheet.tables)

        exported = {
            worksheet.cell(row=row, column=1).value: [worksheet.cell(row=row, column=column).value for column in range(1, worksheet.max_column + 1)]
            for row in range(2, worksheet.max_row + 1)
        }
        solicitation_date_index = list(importados.REQUEST_COLUMNS).index('data_solicitacao')
        arrival_date_index = list(importados.REQUEST_COLUMNS).index('data_chegada_pedido')
        quantity_index = list(importados.REQUEST_COLUMNS).index('quantidade')
        self.assertEqual(exported['PN-001'][solicitation_date_index], '01/08/2026')
        self.assertEqual(exported['PN-002'][arrival_date_index], '05/08/2026')
        self.assertEqual(exported['PN-002'][quantity_index], 3)

    def test_page_exposes_export_button(self) -> None:
        response = self.client.get('/fqe/importados/controle-pedidos')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Exportar XLSX', response.data)
        self.assertIn(b'/fqe/importados/controle-pedidos/exportar', response.data)


if __name__ == '__main__':
    unittest.main()
