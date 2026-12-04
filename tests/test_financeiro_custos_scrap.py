from __future__ import annotations

from io import BytesIO
import sqlite3
import unittest
from unittest.mock import patch
from uuid import uuid4

from flask import session
from openpyxl import Workbook
from werkzeug.datastructures import FileStorage

from app import create_app
from app.routes.financeiro import custos_scrap


class FinanceiroCustosScrapTest(unittest.TestCase):
    def setUp(self) -> None:
        token = uuid4().hex
        self.uris = {
            'financeiro': f'file:scrap_fin_{token}?mode=memory&cache=shared',
            'sqe': f'file:scrap_sqe_{token}?mode=memory&cache=shared',
        }
        self.anchors = {
            bind: sqlite3.connect(uri, uri=True)
            for bind, uri in self.uris.items()
        }
        for connection in self.anchors.values():
            connection.row_factory = sqlite3.Row
        self.connection_patch = patch.object(custos_scrap, 'get_conn', self._connect)
        self.connection_patch.start()
        self.app = create_app()
        custos_scrap._ensure_schema()
        self._seed_sources()

    def tearDown(self) -> None:
        self.connection_patch.stop()
        for connection in self.anchors.values():
            connection.close()

    def _connect(self, bind: str) -> sqlite3.Connection:
        connection = sqlite3.connect(self.uris[bind], uri=True)
        connection.row_factory = sqlite3.Row
        return connection

    def _seed_sources(self) -> None:
        sqe = self.anchors['sqe']
        sqe.execute('''
            CREATE TABLE bd_sqe_lm_reposicao (
                BQR TEXT, Marca TEXT, [Part Number] TEXT, [Part Name] TEXT,
                Qtde INTEGER, DMS TEXT
            )
        ''')
        sqe.execute('CREATE TABLE id_ckd (bqr TEXT, modelo TEXT)')
        sqe.execute('CREATE TABLE id_ckd_arquivo (bqr TEXT, modelo TEXT)')
        sqe.execute('''
            CREATE TABLE bd_galpao_saidas (
                id INTEGER PRIMARY KEY, bqr TEXT, part_number TEXT,
                qtde INTEGER, tipo_saida TEXT, data_saida TEXT
            )
        ''')
        sqe.execute(
            'INSERT INTO bd_sqe_lm_reposicao VALUES (?, ?, ?, ?, ?, ?)',
            ('CH-BQRC-10-26', 'Chery', 'PN-001', 'PECA TESTE', 2, 'DMS-100'),
        )
        sqe.execute('INSERT INTO id_ckd VALUES (?, ?)', ('CH-BQRC-10-26', 'T1E'))
        sqe.commit()

        financeiro = self.anchors['financeiro']
        financeiro.execute('CREATE TABLE bd_pecas_sb9 (Produto TEXT, Valor_Unitario REAL)')
        financeiro.execute('CREATE TABLE bd_pecas_sb1 (Produto TEXT, Aliq_IPI REAL)')
        financeiro.execute('INSERT INTO bd_pecas_sb9 VALUES (?, ?)', ('PN-001', 100.0))
        financeiro.execute('INSERT INTO bd_pecas_sb1 VALUES (?, ?)', ('PN-001', 10.0))
        financeiro.execute(
            f'''UPDATE {custos_scrap.SETTINGS_TABLE}
                   SET aliquota_icms=18, aliquota_cofins=7.6, aliquota_pis=1.65,
                       quote_date='2026-03-31', usd_brl_rate=5
                 WHERE brand='CHERY' '''
        )
        financeiro.execute(
            f'''INSERT INTO {custos_scrap.SCRAP_TABLE}
                (bqrc, data_scrap) VALUES (?, ?)''',
            ('CH-BQRC-10-26', '2026-03-31'),
        )
        financeiro.commit()

    @staticmethod
    def _xlsx(rows: list[list[object]]) -> FileStorage:
        workbook = Workbook()
        worksheet = workbook.active
        for row in rows:
            worksheet.append(row)
        output = BytesIO()
        workbook.save(output)
        output.seek(0)
        return FileStorage(stream=output, filename='scrap.xlsx')

    def test_report_calculates_all_taxes_and_conversion(self) -> None:
        report = custos_scrap._build_report(brand='CHERY')
        self.assertEqual(len(report['items']), 1)
        row = report['items'][0]
        self.assertEqual(row['filial'], '2010022001')
        self.assertEqual(row['centro_custo'], '33640177MA')
        self.assertEqual(row['modelo'], 'T1E')
        self.assertAlmostEqual(row['valor_total'], 200.0)
        self.assertAlmostEqual(row['ipi'], 20.0)
        self.assertAlmostEqual(row['icms'], 36.0)
        self.assertAlmostEqual(row['pis'], 3.3)
        self.assertAlmostEqual(row['cofins'], 15.2)
        self.assertAlmostEqual(row['custo_taxas'], 74.5)
        self.assertAlmostEqual(report['summary']['taxes_usd'], 14.9)
        self.assertEqual(row['source'], 'manual')
        self.assertTrue(row['delete_allowed'])

    def test_import_reads_bqrc_in_first_column_and_updates_date(self) -> None:
        file_storage = self._xlsx([
            ['BQRC', 'Data'],
            ['CH-BQRC-10-26', '01/04/2026'],
        ])
        with self.app.test_request_context('/'):
            session['username'] = '0000000'
            result, valid = custos_scrap._read_import(file_storage)
        self.assertEqual(valid, 1)
        self.assertEqual(result['updated'], 1)
        connection = self._connect('financeiro')
        try:
            saved = connection.execute(
                f'SELECT data_scrap FROM {custos_scrap.SCRAP_TABLE} WHERE bqrc=?',
                ('CH-BQRC-10-26',),
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(saved, '2026-04-01')

    def test_warehouse_disposal_with_dms_is_included_automatically(self) -> None:
        sqe = self.anchors['sqe']
        sqe.execute(
            'INSERT INTO bd_sqe_lm_reposicao VALUES (?, ?, ?, ?, ?, ?)',
            ('CH-BQRC-11-26', 'Chery', 'PN-002', 'PECA AUTOMATICA', 8, 'DMS-200'),
        )
        sqe.execute('INSERT INTO id_ckd VALUES (?, ?)', ('CH-BQRC-11-26', 'T19'))
        sqe.execute(
            'INSERT INTO bd_galpao_saidas VALUES (?, ?, ?, ?, ?, ?)',
            (501, 'CH-BQRC-11-26', 'PN-002', 3, 'Descarte', '05/04/2026 14:30'),
        )
        sqe.commit()
        financeiro = self.anchors['financeiro']
        financeiro.execute('INSERT INTO bd_pecas_sb9 VALUES (?, ?)', ('PN-002', 50.0))
        financeiro.execute('INSERT INTO bd_pecas_sb1 VALUES (?, ?)', ('PN-002', 5.0))
        financeiro.commit()

        report = custos_scrap._build_report(brand='CHERY')
        row = next(item for item in report['items'] if item['bqrc'] == 'CH-BQRC-11-26')
        self.assertEqual(row['source'], 'automatico')
        self.assertFalse(row['delete_allowed'])
        self.assertEqual(row['data_iso'], '2026-04-05')
        self.assertEqual(row['quantidade'], 3)
        self.assertAlmostEqual(row['valor_total'], 150.0)
        self.assertEqual(report['summary']['automatic_bqrc'], 1)

    def test_automatic_disposal_supersedes_manual_without_duplicate(self) -> None:
        sqe = self.anchors['sqe']
        sqe.execute(
            'INSERT INTO bd_galpao_saidas VALUES (?, ?, ?, ?, ?, ?)',
            (502, 'CH-BQRC-10-26', 'PN-001', 1, 'Descarte', '06/04/2026 09:15'),
        )
        sqe.commit()

        report = custos_scrap._build_report(brand='CHERY')
        matching = [item for item in report['items'] if item['bqrc'] == 'CH-BQRC-10-26']
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]['source'], 'automatico')
        self.assertEqual(matching[0]['quantidade'], 1)

        sqe.execute('DELETE FROM bd_galpao_saidas WHERE id=?', (502,))
        sqe.commit()
        after_return = custos_scrap._build_report(brand='CHERY')
        restored = [item for item in after_return['items'] if item['bqrc'] == 'CH-BQRC-10-26']
        self.assertEqual(len(restored), 1)
        self.assertEqual(restored[0]['source'], 'manual')

    def test_warehouse_disposal_without_dms_is_ignored(self) -> None:
        sqe = self.anchors['sqe']
        sqe.execute(
            'INSERT INTO bd_sqe_lm_reposicao VALUES (?, ?, ?, ?, ?, ?)',
            ('CH-BQRC-12-26', 'Chery', 'PN-003', 'SEM DMS', 4, ''),
        )
        sqe.execute(
            'INSERT INTO bd_galpao_saidas VALUES (?, ?, ?, ?, ?, ?)',
            (503, 'CH-BQRC-12-26', 'PN-003', 4, 'Descarte', '07/04/2026 08:00'),
        )
        sqe.commit()

        report = custos_scrap._build_report(brand='CHERY')
        self.assertFalse(any(item['bqrc'] == 'CH-BQRC-12-26' for item in report['items']))
        self.assertEqual(report['summary']['automatic_without_dms'], 1)


if __name__ == '__main__':
    unittest.main()
