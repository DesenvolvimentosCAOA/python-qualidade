import sqlite3
import unittest
from datetime import date
from unittest.mock import patch
from flask import Flask

from app.routes.sqe.galpao.dashboard_estoque import _build_disposal_monthly, _load_exit_rows, sq_dashboards_estoque_data


def item(qty=10, **changes):
    result = dict(qtde=qty, bqr='CH-BQRC-001-26', origem='REPOSICAO', status_ap='Agreed',
                  status_registro='ATIVO', coletado='SIM', data_coleta='01/01/2026')
    result.update(changes)
    return result


class DisposalMonthlyTests(unittest.TestCase):
    def month(self, payload, key):
        return next(row for row in payload['months'] if row['month'] == key)

    def test_quantity_and_eligibility_on_day_31(self):
        payload = _build_disposal_monthly([item()], [], date(2026, 2, 2))
        self.assertEqual(self.month(payload, '2026-01')['eligible_qty'], 0)
        self.assertEqual(self.month(payload, '2026-02')['eligible_qty'], 10)
        self.assertIsNone(self.month(payload, '2026-01')['execution_pct'])
        self.assertEqual(len(payload['months']), 12)

    def test_exit_remains_in_month_of_disposal_but_not_later(self):
        payload = _build_disposal_monthly([], [item(data_saida='15/02/2026 09:00', tipo_saida='Descarte')], date(2026, 3, 31))
        february = self.month(payload, '2026-02')
        self.assertEqual(february['eligible_qty'], 10)
        self.assertEqual(february['discarded_qty'], 10)
        self.assertEqual(february['execution_pct'], 100)
        self.assertEqual(self.month(payload, '2026-03')['eligible_qty'], 0)

    def test_outside_criteria_disposal_does_not_inflate_execution(self):
        payload = _build_disposal_monthly([item(20)], [item(5, status_ap='Reject', data_saida='2026-02-15', tipo_saida='Descarte')], date(2026, 2, 28))
        row = self.month(payload, '2026-02')
        self.assertEqual(row['discarded_qty'], 5)
        self.assertEqual(row['outside_criteria_qty'], 5)
        self.assertEqual(row['execution_pct'], 0)
        self.assertEqual(row['not_discarded_qty'], 20)

    def test_other_exits_end_stock_availability_without_counting_disposal(self):
        payload = _build_disposal_monthly([], [item(tipo_saida='Reparo', data_saida='01/02/2026')], date(2026, 3, 31))
        self.assertEqual(self.month(payload, '2026-02')['eligible_qty'], 10)
        self.assertEqual(self.month(payload, '2026-02')['discarded_qty'], 0)
        self.assertEqual(self.month(payload, '2026-03')['eligible_qty'], 0)

    def test_cancelled_uncollected_and_missing_dates_are_not_eligible(self):
        stock = [item(status_registro='CANCELADO'), item(coletado='NAO'), item(data_coleta='invalid')]
        payload = _build_disposal_monthly(stock, [item(tipo_saida='Descarte', data_saida='invalid')], date(2026, 3, 1))
        self.assertEqual(self.month(payload, '2026-03')['eligible_qty'], 0)
        self.assertEqual(payload['unknown_disposal_qty'], 10)

    def test_current_month_excludes_future_disposals_and_eligibility(self):
        payload = _build_disposal_monthly([item(data_coleta='01/02/2026')], [item(tipo_saida='Descarte', data_saida='28/02/2026')], date(2026, 2, 2))
        row = self.month(payload, '2026-02')
        self.assertEqual(row['eligible_qty'], 10)
        self.assertEqual(row['discarded_qty'], 0)

    def test_loader_is_read_only_and_accepts_legacy_schema(self):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        conn.execute('CREATE TABLE bd_galpao_saidas (id INTEGER, qtde INTEGER, tipo_saida TEXT)')
        conn.execute("INSERT INTO bd_galpao_saidas VALUES (1, 8, 'Descarte')")
        with patch('app.routes.sqe.galpao.dashboard_estoque.sqe_estoque._get_conn', return_value=conn):
            rows = _load_exit_rows()
        self.assertEqual(rows[0]['qtde'], 8)
        self.assertEqual(rows[0]['data_coleta'], '')

    def test_endpoint_returns_full_base_comparison_despite_stock_filter(self):
        app = Flask(__name__)
        with app.test_request_context('/sqe/dashboards/estoque/data?origin=NACIONAL'):
            with patch('app.routes.sqe.galpao.dashboard_estoque._collect_dashboard_items', side_effect=[[item()], []]), \
                 patch('app.routes.sqe.galpao.dashboard_estoque._load_exit_rows', return_value=[]):
                response = sq_dashboards_estoque_data.__wrapped__()
        payload = response.get_json()
        self.assertEqual(payload['items'], [])
        self.assertEqual(len(payload['disposal_monthly']['months']), 12)
        self.assertTrue(payload['disposal_monthly']['estimated'])

    def test_disposal_has_separate_view_and_tables(self):
        from scripts.preview_system_ui import app, preview_only
        with app.test_request_context('/sqe/dashboards/estoque'):
            html = preview_only()
        self.assertIn('data-carousel-dot="4"', html)
        self.assertEqual(html.count('id="estoque-disposal-chart"'), 1)
        self.assertIn('id="estoque-disposal-review-tbody"', html)
        self.assertIn('id="estoque-disposal-month"', html)
        for key in ('eligible', 'done', 'remaining', 'rate'):
            self.assertIn(f'id="estoque-disposal-{key}"', html)


if __name__ == '__main__':
    unittest.main()
