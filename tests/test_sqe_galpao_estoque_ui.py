"""SQE › Galpão › Estoque: aging, filtros novos, ordenação, resumo e página.

Usa o preview isolado: os bancos apontam para um diretório temporário semeado com dados
fictícios (scripts/preview_system_ui.py), nunca para dbfiles/.
"""
from scripts.preview_system_ui import app, PREVIEW_DB_DIR  # noqa: I001  (deve vir primeiro)

import unittest
from datetime import date
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook

from app.routes.sqe.galpao import estoque

ROOT = Path(__file__).resolve().parents[1]


class AgingRulesTests(unittest.TestCase):
    def test_buckets_follow_screen_thresholds(self):
        self.assertEqual([estoque._aging_bucket(days) for days in (None, 0, 30, 31, 60, 61, 90, 91)],
                         ['sem', '0-30', '0-30', '31-60', '31-60', '61-90', '61-90', '90+'])

    def test_collection_dates_in_known_formats(self):
        today = date(2026, 10, 9)
        for raw, expected in (('09/09/2026', 30), ('2026-08-10', 60), ('01/10/2026 08:30', 8), ('', None), ('#N/A', None)):
            item = estoque._apply_aging({'data_coleta': raw}, today)
            self.assertEqual(item['aging_dias'], expected, raw)

    def test_approval_key(self):
        self.assertEqual(estoque._approval_key({'is_reposicao': False}), 'naoaplica')
        self.assertEqual(estoque._approval_key({'is_reposicao': True, 'approval_status_tone': 'approved'}), 'aprovado')
        self.assertEqual(estoque._approval_key({'is_reposicao': True, 'approval_status_tone': 'cancelled'}), 'cancelado')
        self.assertEqual(estoque._approval_key({'is_reposicao': True, 'approval_status_tone': 'pending'}), 'aguardando')


class EstoqueEndpointsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = app.test_client()
        cls.client.get('/sqe/galpao/estoque')  # semeia o banco temporário
        assert str(PREVIEW_DB_DIR) in estoque.get_conn.__globals__['_BINDS']['sqe']

    def data(self, query=''):
        response = self.client.get(f'/sqe/galpao/estoque/data?per_page=200&{query}')
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_summary_keeps_existing_fields_and_adds_distributions(self):
        summary = self.data()['summary']
        for key in ('total_rows', 'piece_quantity', 'collected_rows', 'addressed_rows', 'transfer_rows'):
            self.assertIn(key, summary)
        self.assertEqual(sum(summary['aging_buckets'].values()), summary['total_rows'])
        self.assertEqual(sum(summary['approval_buckets'].values()), summary['total_rows'])

    def test_aging_and_approval_filters(self):
        payload = self.data('aging=90%2B')
        self.assertTrue(payload['items'])
        self.assertTrue(all(item['aging_faixa'] == '90+' for item in payload['items']))
        # A distribuição de aging ignora o próprio filtro (continua clicável).
        self.assertEqual(sum(payload['summary']['aging_buckets'].values()), self.data()['total'])
        approved = self.data('aprovacao=aprovado')
        self.assertTrue(all(item['approval_status_label'] == 'Aprovado' for item in approved['items']))

    def test_sorting(self):
        aging = [item['aging_dias'] for item in self.data('ordem=aging_desc')['items'] if item['aging_dias'] is not None]
        self.assertEqual(aging, sorted(aging, reverse=True))
        qty = [item['qtde'] for item in self.data('ordem=qtde_desc')['items']]
        self.assertEqual(qty, sorted(qty, reverse=True))

    def test_filtered_export_has_all_rows_and_same_columns(self):
        total = self.data('marca=changan&aging=90%2B')['total']
        response = self.client.get('/sqe/galpao/estoque/export?marca=changan&aging=90%2B')
        self.assertIn('filtrado.xlsx', response.headers['Content-Disposition'])
        workbook = load_workbook(BytesIO(response.data))
        self.addCleanup(workbook.close)
        rows = list(workbook.active.values)
        self.assertEqual(rows[0], tuple(estoque.EXPORT_HEADERS[key] for key in estoque.EXPORT_COLUMNS))
        self.assertEqual(len(rows) - 1, total)

    def test_detail_includes_aging(self):
        item = self.client.get('/sqe/galpao/estoque/1/detail').get_json()['item']
        self.assertIn('aging_faixa', item)
        self.assertIn('modelo_versao', item)


class EstoquePageTests(unittest.TestCase):
    def test_page_keeps_existing_information_hooks(self):
        html = app.test_client().get('/sqe/galpao/estoque').get_data(as_text=True)
        for hook in ('id="estoque-search"', 'id="estoque-filter-origem"', 'id="estoque-filter-marca"', 'id="estoque-filter-status"',
                     'id="estoque-page-size"', 'id="estoque-export-filtered-btn"', 'id="estoque-export-all-btn"',
                     'id="estoque-copy-bi-btn"', 'id="estoque-total"', 'id="estoque-pecas"', 'id="estoque-transferencias"',
                     'Modelo / Part Number', 'Data Coleta / Aging', 'Descrição do Problema', 'Obs Transferência',
                     'id="ge-aging-bar"', 'id="ge-approval-bar"', 'id="ge-order"'):
            self.assertIn(hook, html)
        # Regra existente: modal de detalhe limitado à tela.
        for rule in ('estoque-detail-modal-box', 'max-height: calc(100dvh - 2rem)', 'estoque-detail-modal-scroll px-5 py-4', 'overflow-y: auto'):
            self.assertIn(rule, html)

    def test_assets_use_theme_channels(self):
        css = (ROOT / 'static/css/sqe/galpao_estoque.css').read_text(encoding='utf-8')
        template = (ROOT / 'templates/sqe/galpao/estoque.html').read_text(encoding='utf-8')
        self.assertNotIn('hsl(var(--', css)
        self.assertNotIn('hsl(var(--', template)


if __name__ == '__main__':
    unittest.main()
