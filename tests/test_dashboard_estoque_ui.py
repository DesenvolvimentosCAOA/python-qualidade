"""Dashboards › SQE › Estoque: novos painéis, tema e dados reais no preview isolado."""
from scripts.preview_system_ui import app  # noqa: I001  (deve vir primeiro: bancos temporários)

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / 'templates/dashboards/sqe/estoque.html').read_text(encoding='utf-8')
SCRIPT = (ROOT / 'static/js/dashboards/sqe/estoque.js').read_text(encoding='utf-8')
STYLES = (ROOT / 'static/css/dashboards/sqe/estoque.css').read_text(encoding='utf-8')


class DashboardMarkupTests(unittest.TestCase):
    def test_overview_has_heatmap_and_collection_month_chart(self):
        self.assertIn('id="estoque-aging-heatmap"', TEMPLATE)
        self.assertIn('id="estoque-cohort-chart"', TEMPLATE)
        self.assertIn('function renderAgingHeatmap(items)', SCRIPT)
        self.assertIn('function renderCohortChart(items)', SCRIPT)

    def test_existing_contract_is_preserved(self):
        # Ganchos usados pelo teste de navegador (tests/estoque_dashboard.browser.cjs).
        self.assertEqual(len(re.findall(r'class="stock-metric[ "]', TEMPLATE)), 4)
        for hook in ('data-carousel-dot="0"', 'data-carousel-dot="4"', 'id="estoque-view-critical"', 'id="estoque-critical-list"',
                     'id="estoque-dashboard-status"', 'id="estoque-card-total-ids"', 'data-quick-filter="critical"',
                     'id="estoque-monthly-summary"', 'id="estoque-page-info"', 'id="estoque-filter-panel"'):
            self.assertIn(hook, TEMPLATE)
        # O teste de navegador substitui exatamente este formato de url_for estático.
        self.assertRegex(TEMPLATE, r"\{\{ url_for\('static', filename='js/dashboards/sqe/estoque.js'\) \}\}")

    def test_colors_and_icons_follow_theme(self):
        self.assertNotIn('material-icons', TEMPLATE)
        self.assertNotIn("'#0f172a'", SCRIPT)
        self.assertNotIn('rgba(148, 163, 184, 0.18)', SCRIPT)
        self.assertIsNone(re.search(r'#[0-9a-fA-F]{6}\b', STYLES))
        self.assertIn('qapp:themechange', SCRIPT)
        self.assertIn('QAPPChartTheme', SCRIPT)

    def test_view_state_is_kept_in_url(self):
        self.assertIn('function restoreUrlState()', SCRIPT)
        self.assertIn('function syncUrlState()', SCRIPT)


class DashboardTabsTests(unittest.TestCase):
    def test_distribution_tab_has_area_and_top_parts(self):
        for hook in ('id="estoque-area-chart"', 'id="estoque-top-parts-tbody"', 'id="estoque-filter-area"',
                     'id="estoque-dist-unique"', 'id="estoque-dist-top3"', 'id="estoque-dist-areas"', 'id="estoque-dist-no-address"'):
            self.assertIn(hook, TEMPLATE)
        for function in ('function areaOf(item)', 'function renderAreaChart(items)', 'function renderTopParts(items)'):
            self.assertIn(function, SCRIPT)
        self.assertIn("if (filters.area && areaOf(item) !== filters.area) return false;", SCRIPT)

    def test_monthly_tab_keeps_eight_controls_and_adds_trend(self):
        self.assertIn('id="estoque-monthly-trend-chart"', TEMPLATE)
        self.assertIn('function renderMonthlyTrend(items)', SCRIPT)
        self.assertIn('class="stock-monthly-control"', SCRIPT)
        self.assertIn('entradas | ${formatNumber(consolidatedNet)}', SCRIPT)

    def test_records_and_disposal_improvements(self):
        self.assertIn('function agingBadge(days)', SCRIPT)
        self.assertIn("is-critical", SCRIPT)
        self.assertIn("label: '% de execução'", SCRIPT)
        self.assertIn('data-month="${escapeHtml(row.month)}"', SCRIPT)

class DashboardDataTests(unittest.TestCase):
    def test_data_endpoint_runs_real_backend_on_temporary_database(self):
        client = app.test_client()
        payload = client.get('/sqe/dashboards/estoque/data').get_json()
        self.assertTrue(payload['ok'])
        self.assertTrue(payload['items'])
        item = payload['items'][0]
        for key in ('origem', 'aging_bucket', 'entry_month', 'marca', 'modelo', 'status_ap', 'validacao'):
            self.assertIn(key, item)
        self.assertEqual(len(payload['disposal_monthly']['months']), 12)
        self.assertTrue(any(month['discarded_qty'] for month in payload['disposal_monthly']['months']))

    def test_export_keeps_filtered_rows(self):
        client = app.test_client()
        total = len([item for item in client.get('/sqe/dashboards/estoque/data').get_json()['items'] if item['origem'] == 'LOGISTICA'])
        response = client.get('/sqe/dashboards/estoque/export?origin=LOGISTICA')
        self.assertEqual(response.status_code, 200)
        from io import BytesIO
        from openpyxl import load_workbook
        workbook = load_workbook(BytesIO(response.data))
        self.addCleanup(workbook.close)
        self.assertEqual(workbook['Estoque'].max_row - 1, total)


if __name__ == '__main__':
    unittest.main()
