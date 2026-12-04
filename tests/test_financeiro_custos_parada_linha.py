from __future__ import annotations

import sqlite3
import unittest
from unittest.mock import patch
from uuid import uuid4

from app import create_app
from app.routes.financeiro import custos_parada_linha


class FinanceiroCustosParadaLinhaTest(unittest.TestCase):
    def setUp(self) -> None:
        token = uuid4().hex
        self.uris = {
            bind: f'file:line_stop_{bind}_{token}?mode=memory&cache=shared'
            for bind in ('financeiro', 'sqe', 'banco_dados')
        }
        self.anchors = {bind: sqlite3.connect(uri, uri=True) for bind, uri in self.uris.items()}
        for connection in self.anchors.values():
            connection.row_factory = sqlite3.Row
        self.connection_patch = patch.object(custos_parada_linha, 'get_conn', self._connect)
        self.connection_patch.start()
        self.app = create_app()
        custos_parada_linha._ensure_schema()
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
        sqe.execute('CREATE TABLE bd_sqe_lm_melhoria (BQR TEXT, Marca TEXT, [Part Number] TEXT, [Part Name] TEXT)')
        sqe.execute('CREATE TABLE bd_sqe_lm_melhoria_arquivo (BQR TEXT, Marca TEXT, [Part Number] TEXT, [Part Name] TEXT)')
        sqe.execute('CREATE TABLE id_ckd (bqr TEXT, modelo TEXT)')
        sqe.execute('CREATE TABLE id_ckd_arquivo (bqr TEXT, modelo TEXT)')
        sqe.executemany(
            'INSERT INTO bd_sqe_lm_melhoria VALUES (?, ?, ?, ?)',
            [
                ('CH-BQRI-10-26', 'Chery', 'PN-001', 'PECA 1'),
                ('CH-BQRI-11-26', 'Chery', 'PN-002', 'PECA 2'),
                ('CG-BQRI-12-26', 'Changan', 'PN-003', 'PECA 3'),
            ],
        )
        sqe.executemany(
            'INSERT INTO id_ckd VALUES (?, ?)',
            [('CH-BQRI-10-26', 'T1E 48V'), ('CH-BQRI-11-26', 'T19'), ('CG-BQRI-12-26', 'S202 LV4')],
        )
        sqe.commit()

        banco = self.anchors['banco_dados']
        banco.execute('''
            CREATE TABLE bd_impacto_paradas_linha (
                Data TEXT, Tempo TEXT, Modelo TEXT, Part_Number TEXT,
                Part_Name TEXT, BQR TEXT, Status_Melhoria TEXT
            )
        ''')
        banco.executemany(
            'INSERT INTO bd_impacto_paradas_linha VALUES (?, ?, ?, ?, ?, ?, ?)',
            [
                ('10/01/2026', '01:00:00', 'T1E 48V', 'PN-001', 'PECA 1', 'CH-BQRI-10-26', 'Concluido'),
                ('11/01/2026', '00:30:00', 'T19', 'PN-002', 'PECA 2', 'CH-BQRI-11-26', 'Validação BP'),
                ('12/01/2026', '05:00:00', 'T1E', 'PN-X', 'IGNORAR', 'Falha Pontual', 'Sem Tratativa'),
                ('13/01/2026', '02:00:00', 'S202 LV4', 'PN-003', 'PECA 3', 'CG-BQRI-12-26', 'Concluido'),
            ],
        )
        banco.commit()

        financeiro = self.anchors['financeiro']
        financeiro.execute(
            f'''INSERT INTO {custos_parada_linha.INPUT_TABLE}
                (brand, year, month, ggf_cost, mo_cost, ttl_produced,
                 ttl_work_seconds, produce_meta, updated_at, updated_by)
                VALUES ('CHERY', 2026, 1, 1000, 2000, 100, 36000, 120, '', '')'''
        )
        financeiro.execute(
            f'''INSERT INTO {custos_parada_linha.FX_TABLE}
                (quote_date, usd_brl_rate, updated_at, updated_by)
                VALUES ('2026-01-31', 5, '', '')'''
        )
        financeiro.commit()

    def test_report_filters_real_improvement_bqri_and_calculates_costs(self) -> None:
        report = custos_parada_linha._report(brand='CHERY', year=2026, quote_date='2026-01-31')
        january = report['months'][0]
        self.assertEqual(january['sqe_line_stop_seconds'], 5400)
        self.assertEqual(january['records'], 2)
        self.assertEqual(january['bqri_count'], 2)
        self.assertAlmostEqual(january['stop_pct'], 15.0)
        self.assertAlmostEqual(january['ggf_cost_sqe'], 150.0)
        self.assertAlmostEqual(january['mo_cost_sqe'], 300.0)
        self.assertAlmostEqual(january['ttl_quality_stop_cost'], 450.0)
        self.assertAlmostEqual(january['ttl_quality_stop_usd'], 90.0)

    def test_model_cost_is_allocated_by_line_stop_time(self) -> None:
        report = custos_parada_linha._report(brand='CHERY', year=2026, quote_date='2026-01-31')
        january = report['model_rows'][0]['models']
        self.assertAlmostEqual(january['T1E']['percentage'], 66.67)
        self.assertAlmostEqual(january['T1E']['cost_brl'], 300.0)
        self.assertAlmostEqual(january['T1E']['cost_usd'], 60.0)
        self.assertAlmostEqual(january['T19']['percentage'], 33.33)
        self.assertAlmostEqual(january['T19']['cost_brl'], 150.0)
        self.assertAlmostEqual(january['T19']['cost_usd'], 30.0)

    def test_brand_isolation_and_period_totals(self) -> None:
        chery = custos_parada_linha._report(brand='CHERY', year=2026, quote_date='2026-01-31')
        changan = custos_parada_linha._report(brand='CHANGAN', year=2026, quote_date='2026-01-31')
        self.assertEqual(chery['summary']['line_stop_seconds'], 5400)
        self.assertEqual(changan['summary']['line_stop_seconds'], 7200)
        self.assertEqual(chery['quarters'][0]['sqe_line_stop_seconds'], 5400)
        self.assertEqual(chery['semesters'][0]['sqe_line_stop_seconds'], 5400)
        self.assertEqual(chery['semesters'][1]['sqe_line_stop_seconds'], 0)

    def test_duration_supports_excel_fraction_and_long_hours(self) -> None:
        self.assertEqual(custos_parada_linha._duration_seconds(0.5), 43200)
        self.assertEqual(custos_parada_linha._duration_seconds('125:10:05'), 450605)


if __name__ == '__main__':
    unittest.main()
