"""Dashboards › Controle de Melhorias: normalização para a linha do tempo e página.

Importa o preview primeiro para que nenhuma rota abra os bancos reais (dbfiles/).
"""
from scripts.preview_system_ui import app  # noqa: I001  (deve vir primeiro)

import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from app.routes.sqe.registros import controle_melhorias as cm

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 10, 9)


def row(**values):
    base = {'bqr': 'BQR-1', 'marca': 'chery', 'part_number': 'PN', 'part_name': 'Peça', 'qtde': '3',
            'status_melhoria': 'Enviado', 'data_email': '', 'resposta_email': ''}
    base.update(values)
    return base


class BuildDashboardItemsTests(unittest.TestCase):
    def build(self, rows, opened_map=None):
        return cm.build_dashboard_items(rows, opened_map or {}, TODAY)

    def test_opening_date_comes_from_id_and_legacy_column(self):
        items = self.build([row(bqr='A'), row(bqr='B', data_abertura='2025-02-10'), row(bqr='C')],
                           {'A': {'data': '15/03/2026'}})
        self.assertEqual([item['opened'] for item in items], ['2026-03-15', '2025-02-10', ''])
        self.assertEqual(items[0]['marca'], 'Chery')

    def test_overdue_matches_master_list_rule(self):
        items = self.build([
            row(bqr='late', data_email='2026-09-30'),                      # 9 dias sem resposta
            row(bqr='ok', data_email='2026-10-05'),                        # 4 dias
            row(bqr='answered', data_email='2026-08-01', resposta_email='2026-08-20', status_melhoria='Concluido'),
        ])
        self.assertEqual([item['status'] for item in items], ['overdue', 'sent', 'completed'])
        self.assertEqual(items[0]['status_label'], 'Atrasado')
        self.assertEqual(items[0]['days_waiting'], 9)
        self.assertIsNone(items[2]['days_waiting'])

    def test_lead_times_and_status_mapping(self):
        items = self.build([
            row(bqr='A', status_melhoria='Validação BP', data_email='20/03/2026', resposta_email='2026-04-01'),
            row(bqr='B', status_melhoria='Improcedente'),
            row(bqr='C', status_melhoria=''),
            row(bqr='D', status_melhoria='Outro status'),
        ], {'A': {'data': '15/03/2026'}})
        self.assertEqual(items[0]['days_to_email'], 5)
        self.assertEqual(items[0]['days_to_response'], 12)
        self.assertEqual([item['status'] for item in items], ['validation_bp', 'rejected', 'pending', 'validation_bp'])
        self.assertEqual(items[3]['status_label'], 'Outro status')

    def test_invalid_dates_are_ignored(self):
        items = self.build([row(data_email='20260-01-01', data_abertura='#N/A')])
        self.assertEqual((items[0]['email'], items[0]['opened']), ('', ''))


class DashboardRouteTests(unittest.TestCase):
    def test_route_uses_throttled_sync_and_passes_items(self):
        with app.test_request_context('/sqe/dashboards/controle-melhorias?fonte=legado'), \
                mock.patch.object(cm, '_ensure_master_table') as ensure, \
                mock.patch.object(cm, '_fetch_rows', return_value=[row(data_abertura='2026-01-02')]) as fetch, \
                mock.patch.object(cm, '_load_master_detail_map', return_value={}), \
                mock.patch.object(cm, 'render_template', return_value='ok') as render:
            cm.sq_dashboards_controle_melhorias.__wrapped__()
        self.assertEqual(ensure.call_args.kwargs['min_interval'], cm.MASTER_BACKFILL_MIN_INTERVAL_SECONDS)
        fetch.assert_called_once_with('legado')
        context = render.call_args.kwargs
        self.assertEqual(context['data_scope'], 'legado')
        self.assertEqual(context['items'][0]['opened'], '2026-01-02')

    def test_preview_page_renders_without_database(self):
        with mock.patch('sqlite3.connect', side_effect=AssertionError('database access in preview')):
            html = app.test_client().get('/sqe/dashboards/controle-melhorias').get_data(as_text=True)
        for hook in ('id="cm-timeline-chart"', 'id="cm-month-list"', 'id="cm-cohort-body"', 'id="cm-period"',
                     'id="cm-data"', 'css/dashboards/controle_melhorias.css'):
            self.assertIn(hook, html)
        self.assertNotIn('melhorias-carousel', html)

    def test_script_keeps_theme_refresh_and_avoids_hsl(self):
        script = (ROOT / 'static/js/dashboards/sqe/controle_melhorias.js').read_text(encoding='utf-8')
        self.assertIn('qapp:themechange', script)
        css = (ROOT / 'static/css/dashboards/controle_melhorias.css').read_text(encoding='utf-8')
        self.assertNotIn('hsl(var(--', css)


if __name__ == '__main__':
    unittest.main()
