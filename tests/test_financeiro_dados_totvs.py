from __future__ import annotations

from io import BytesIO
import sqlite3
import unittest
from unittest.mock import patch
from uuid import uuid4

from openpyxl import Workbook
from werkzeug.datastructures import FileStorage

from app.routes.financeiro import dados_totvs


class FinanceiroDadosTotvsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.db_uri = f'file:totvs_{uuid4().hex}?mode=memory&cache=shared'
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.anchor.row_factory = sqlite3.Row
        self.connection_patch = patch.object(dados_totvs, 'get_conn', self._connect)
        self.connection_patch.start()
        dados_totvs._ensure_schema()

    def tearDown(self) -> None:
        self.connection_patch.stop()
        self.anchor.close()

    def _connect(self, _bind: str) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_uri, uri=True)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _workbook_file(headers: list[str], rows: list[list[object]]) -> FileStorage:
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.append(headers)
        for row in rows:
            worksheet.append(row)
        output = BytesIO()
        workbook.save(output)
        output.seek(0)
        return FileStorage(stream=output, filename='totvs.xlsx')

    def test_schema_uses_requested_columns(self) -> None:
        connection = self._connect('financeiro')
        try:
            sb1 = [row[1] for row in connection.execute('PRAGMA table_info(bd_pecas_sb1)')]
            sb9 = [row[1] for row in connection.execute('PRAGMA table_info(bd_pecas_sb9)')]
        finally:
            connection.close()
        self.assertEqual(sb1, list(dados_totvs.TABLES['sb1']['columns']))
        self.assertEqual(sb9, list(dados_totvs.TABLES['sb9']['columns']))

    def test_import_inserts_updates_and_ignores_identical_rows(self) -> None:
        config = dados_totvs.TABLES['sb9']
        first = self._workbook_file(
            ['Produto', 'Valor_Unitario'],
            [['000123', '10,50'], ['000456', 20]],
        )
        result = dados_totvs._import_workbook(first, config)
        self.assertEqual(result['inserted'], 2)
        self.assertEqual(result['updated'], 0)

        second = self._workbook_file(
            ['Produto', 'Valor Unitario'],
            [['000123', '12,75'], ['000456', 20]],
        )
        result = dados_totvs._import_workbook(second, config)
        self.assertEqual(result['inserted'], 0)
        self.assertEqual(result['updated'], 1)
        self.assertEqual(result['unchanged'], 1)

        connection = self._connect('financeiro')
        try:
            row = connection.execute(
                'SELECT Produto, Valor_Unitario FROM bd_pecas_sb9 WHERE Produto = ?',
                ('000123',),
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(row['Produto'], '000123')
        self.assertAlmostEqual(row['Valor_Unitario'], 12.75)


if __name__ == '__main__':
    unittest.main()
