import sqlite3
import unittest

from app import create_app
from app import db_sqlite
from app.routes.financeiro import custom_clearance


class _SharedConnection:
    def __init__(self, connection):
        self._connection = connection

    def __getattr__(self, name):
        return getattr(self._connection, name)

    def close(self):
        return None


class FinanceiroCustomClearanceTestCase(unittest.TestCase):
    def setUp(self):
        self.original_get_conn = db_sqlite.get_conn
        self.original_route_get_conn = custom_clearance.get_conn
        self.shared_connection = sqlite3.connect(':memory:')
        self.shared_connection.row_factory = sqlite3.Row

        def get_test_connection(bind):
            if bind == 'financeiro':
                return _SharedConnection(self.shared_connection)
            return self.original_get_conn(bind)

        db_sqlite.get_conn = get_test_connection
        custom_clearance.get_conn = get_test_connection
        custom_clearance._ensure_schema()

        self.app = create_app()
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()
        with self.client.session_transaction() as user_session:
            user_session['user_id'] = 1
            user_session['username'] = '0000000'
            user_session['perfil'] = 'Administrador'

    def tearDown(self):
        db_sqlite.get_conn = self.original_get_conn
        custom_clearance.get_conn = self.original_route_get_conn
        self.shared_connection.close()

    def _create_cost(self, lote='CLAIM-001', bl='BL-001', brand='CHERY'):
        return self.client.post('/financeiro/custos-nao-qualidade/custom-clearance/costs', json={
            'brand': brand,
            'lote_claim': lote,
            'bl_hawb': bl,
            'tax_ii': 100,
            'tax_antidumping': 50,
            'tax_siscomex_di': 0,
            'clearance_dta': 0,
            'clearance_cargo_agent': 0,
            'clearance_di': 0,
            'clearance_capatazia': 0,
            'storage_di': 0,
            'frete_santos_ps': 25.50,
            'frete_ps_caoa': 0,
        })

    def test_page_and_brl_total(self):
        page = self.client.get('/financeiro/custos-nao-qualidade/custom-clearance')
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'Debit Note', page.data)
        self.assertIn(b'data-clearance-tab="costs"', page.data)

        created = self._create_cost()
        self.assertEqual(created.status_code, 201, created.get_json())
        payload = self.client.get('/financeiro/custos-nao-qualidade/custom-clearance/data').get_json()
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['items'][0]['total_brl'], 175.50)
        self.assertEqual(payload['items'][0]['total_usd'], 0)
        self.assertEqual(payload['summary']['total_brl'], 175.50)

    def test_quote_converts_total_to_usd(self):
        self._create_cost()
        quote = self.client.put('/financeiro/custos-nao-qualidade/custom-clearance/dollar-rate', json={
            'quote_date': '2026-07-31',
            'usd_brl_rate': 5,
        })
        self.assertEqual(quote.status_code, 200, quote.get_json())
        payload = self.client.get(
            '/financeiro/custos-nao-qualidade/custom-clearance/data?quote_date=2026-07-31'
        ).get_json()
        self.assertEqual(payload['items'][0]['total_usd'], 35.10)
        self.assertEqual(payload['summary']['total_usd'], 35.10)

    def test_debit_note_groups_same_claim(self):
        self._create_cost('CLAIM-001', 'BL-001')
        self._create_cost('CLAIM-001', 'BL-002')
        payload = self.client.get('/financeiro/custos-nao-qualidade/custom-clearance/data').get_json()
        self.assertEqual(len(payload['debit_note']), 1)
        self.assertEqual(payload['debit_note'][0]['entries'], 2)
        self.assertEqual(payload['debit_note'][0]['bl_count'], 2)
        self.assertEqual(payload['debit_note'][0]['total_brl'], 351.00)

    def test_brands_are_not_mixed(self):
        self._create_cost('CLAIM-001', 'BL-CHERY', 'CHERY')
        self._create_cost('CLAIM-001', 'BL-CHANGAN', 'CHANGAN')
        payload = self.client.get('/financeiro/custos-nao-qualidade/custom-clearance/data').get_json()
        self.assertEqual(len(payload['debit_note']), 2)
        self.assertEqual(payload['summary_by_brand']['CHERY']['records'], 1)
        self.assertEqual(payload['summary_by_brand']['CHANGAN']['records'], 1)

    def test_update_and_delete_manual_cost(self):
        created = self._create_cost().get_json()
        record_id = created['id']
        updated = self.client.put(
            f'/financeiro/custos-nao-qualidade/custom-clearance/costs/{record_id}',
            json={'lote_claim': 'CLAIM-EDIT', 'bl_hawb': 'BL-EDIT', 'tax_ii': 200},
        )
        self.assertEqual(updated.status_code, 200, updated.get_json())
        payload = self.client.get('/financeiro/custos-nao-qualidade/custom-clearance/data').get_json()
        self.assertEqual(payload['items'][0]['lote_claim'], 'CLAIM-EDIT')
        self.assertEqual(payload['items'][0]['total_brl'], 200)

        deleted = self.client.delete(
            f'/financeiro/custos-nao-qualidade/custom-clearance/costs/{record_id}'
        )
        self.assertEqual(deleted.status_code, 200, deleted.get_json())
        payload = self.client.get('/financeiro/custos-nao-qualidade/custom-clearance/data').get_json()
        self.assertEqual(payload['summary']['records'], 0)


if __name__ == '__main__':
    unittest.main()
