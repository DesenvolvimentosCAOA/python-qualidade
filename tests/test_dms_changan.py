import os
import sqlite3
import tempfile
import unittest
from io import BytesIO

from openpyxl import Workbook

from app.routes.banco_dados import tabelas
from app.routes.banco_dados.registro_geral import (
    _import_audit_idms_supplier,
    _normalize_dms_output_row,
)
from app.routes.logistica.administrativo import lista_mestra as lista_mestra_module


class DmsChanganTests(unittest.TestCase):
    def setUp(self):
        handle, self.db_path = tempfile.mkstemp(suffix='.db')
        os.close(handle)
        self.original_db_path = tabelas.DB_PATH
        self.original_master_db_path = lista_mestra_module.BANCO_DADOS_DB_PATH
        tabelas.DB_PATH = self.db_path
        lista_mestra_module.BANCO_DADOS_DB_PATH = self.db_path
        tabelas._AUDIT_TABLE_READY = False

    def tearDown(self):
        tabelas.DB_PATH = self.original_db_path
        lista_mestra_module.BANCO_DADOS_DB_PATH = self.original_master_db_path
        tabelas._AUDIT_TABLE_READY = False
        try:
            os.remove(self.db_path)
        except OSError:
            pass

    def test_ensure_creates_changan_table_with_requested_columns(self):
        tabelas.ensure_audit_idms_table()

        with sqlite3.connect(self.db_path) as connection:
            columns = [
                row[1]
                for row in connection.execute(
                    f'PRAGMA table_info("{tabelas.AUDIT_IDMS_CHANGAN_TABLE}")'
                ).fetchall()
            ]

        self.assertEqual(columns[0], 'row_id')
        self.assertEqual(columns[1:], tabelas.AUDIT_IDMS_CHANGAN_COLUMNS)
        self.assertIn('Issue No.', columns)
        self.assertIn('Process Status', columns)
        self.assertIn('Version', columns)

    def test_changan_import_inserts_and_updates_by_issue_number(self):
        tabelas.ensure_audit_idms_table()
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            first = _import_audit_idms_supplier(
                connection,
                tabelas.AUDIT_IDMS_CHANGAN_TABLE,
                self._workbook([
                    ['Issue No.', 'QR_No', 'KD Part No.', 'Process Status'],
                    ['ISS-001', 'QR-10', 'PN-1', 'Preparing'],
                ]),
            )
            second = _import_audit_idms_supplier(
                connection,
                tabelas.AUDIT_IDMS_CHANGAN_TABLE,
                self._workbook([
                    ['Issue No.', 'QR_No', 'KD Part No.', 'Process Status'],
                    ['ISS-001', 'QR-10', 'PN-2', 'Agreed'],
                    ['ISS-002', 'QR-11', 'PN-3', 'Open'],
                ]),
            )
            rows = connection.execute(
                f'SELECT * FROM "{tabelas.AUDIT_IDMS_CHANGAN_TABLE}" ORDER BY "Issue No."'
            ).fetchall()
        finally:
            connection.close()

        self.assertEqual(first['created'], 1)
        self.assertEqual(second['created'], 1)
        self.assertEqual(second['updated'], 1)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['KD Part No.'], 'PN-2')

    def test_changan_process_status_uses_shared_agreed_rule(self):
        source = {'Issue No.': 'ISS-001', 'Process Status': 'Preparation finished'}

        normalized = _normalize_dms_output_row(source, 'Process Status')

        self.assertEqual(normalized['Process Status'], 'Agreed')
        self.assertEqual(source['Process Status'], 'Preparation finished')

    def test_master_lookup_uses_changan_issue_status_and_terminated_feedback(self):
        tabelas.ensure_audit_idms_table()
        with sqlite3.connect(self.db_path) as connection:
            connection.executemany(
                f'''INSERT INTO "{tabelas.AUDIT_IDMS_CHANGAN_TABLE}"
                    ("Issue No.", "Process Status", "Audit Opinion")
                    VALUES (?, ?, ?)''',
                [
                    ('ISS-COMPLETE', 'Completed', 'Finished'),
                    ('ISS-PROGRESS', 'In Progress', 'Under analysis'),
                    ('ISS-TERMINATED', 'Terminated', 'Supplier claim rejected'),
                ],
            )
            connection.commit()

        result = lista_mestra_module._lookup_audit_map(
            ['ISS-COMPLETE', 'ISS-PROGRESS', 'ISS-TERMINATED']
        )

        self.assertEqual(result['ISS-COMPLETE']['status_dms'], 'Agreed')
        self.assertEqual(result['ISS-PROGRESS']['status_dms'], 'Enviado')
        self.assertEqual(result['ISS-TERMINATED']['status_dms'], 'Terminated')
        self.assertEqual(result['ISS-TERMINATED']['feedback'], 'Supplier claim rejected')
        self.assertEqual(result['ISS-PROGRESS']['feedback'], 'Under analysis')

    @staticmethod
    def _workbook(rows):
        workbook = Workbook()
        worksheet = workbook.active
        for row in rows:
            worksheet.append(row)
        output = BytesIO()
        workbook.save(output)
        output.seek(0)
        output.filename = 'changan.xlsx'
        return output


if __name__ == '__main__':
    unittest.main()
