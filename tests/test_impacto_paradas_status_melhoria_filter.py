import scripts.preview_system_ui  # noqa: F401  (binds e caminhos *.db em pasta temporária antes de importar as rotas)
import sqlite3
import unittest
from unittest.mock import patch
from uuid import uuid4

from app.routes.banco_dados import impacto_manufatura as impacto


class ParadasStatusMelhoriaFilterTest(unittest.TestCase):
    def setUp(self):
        self.uri = f'file:paradas-filter-{uuid4().hex}?mode=memory&cache=shared'
        self.connections = []
        self.anchor = self.connect()
        columns = ', '.join(f'"{column}" TEXT' for column in impacto.PARADAS_COLUMNS)
        self.anchor.execute(f'CREATE TABLE "{impacto.PARADAS_TABLE}" ({columns})')
        insert_columns = ', '.join(f'"{column}"' for column in impacto.PARADAS_COLUMNS)
        placeholders = ', '.join('?' for _ in impacto.PARADAS_COLUMNS)
        for status, description in (
            ('Em Andamento', 'Primeira parada'),
            ('Concluído', 'Segunda parada'),
            ('', 'Sem avaliação'),
        ):
            values = {
                'Tempo': '01:00:00',
                'Status_Melhoria': status,
                'Descricao': description,
            }
            self.anchor.execute(
                f'INSERT INTO "{impacto.PARADAS_TABLE}" ({insert_columns}) VALUES ({placeholders})',
                [values.get(column, '') for column in impacto.PARADAS_COLUMNS],
            )
        self.anchor.commit()
        self.connect_patch = patch.object(impacto, '_connect', side_effect=self.connect)
        self.ensure_patch = patch.object(impacto, 'ensure_impacto_tables')
        self.sync_patch = patch.object(impacto, 'sync_impacto_paradas_improvements')
        self.connect_patch.start()
        self.ensure_patch.start()
        self.sync_patch.start()

    def tearDown(self):
        patch.stopall()
        for connection in self.connections:
            connection.close()

    def connect(self):
        connection = sqlite3.connect(self.uri, uri=True)
        connection.row_factory = sqlite3.Row
        self.connections.append(connection)
        return connection

    def test_filters_rows_and_returns_available_improvement_statuses(self):
        payload = impacto._query_paradas({
            'status_melhoria': 'Em Andamento',
            'page': '1',
            'per_page': '25',
        })

        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['summary']['quantity'], 1)
        self.assertEqual(payload['items'][0]['Descricao'], 'Primeira parada')
        self.assertEqual(payload['items'][0]['Status_Melhoria'], 'Em Andamento')
        self.assertEqual(payload['filters']['status_melhoria'], ['Não tratado', 'Concluído', 'Em Andamento'])

    def test_nao_tratado_filters_empty_improvement_status(self):
        payload = impacto._query_paradas({
            'status_melhoria': 'Não tratado',
            'page': '1',
            'per_page': '25',
        })

        self.assertEqual(payload['total'], 1)
        self.assertEqual(payload['summary']['validated'], 0)
        self.assertEqual(payload['items'][0]['Descricao'], 'Sem avaliação')
        self.assertEqual(payload['items'][0]['Status_Melhoria'], '')

    def test_advanced_user_with_page_view_can_delete(self):
        profile = {'nivel': 'Avançado', 'is_admin': False}
        permissions = {
            ('banco-dados', impacto.MENU_NAME, impacto.PARADAS_PAGE_NAME): {
                'visualizar': True,
                'interagir': False,
            }
        }
        with patch.object(impacto, 'get_profile_and_permissions', return_value=(profile, permissions)):
            self.assertTrue(impacto._can_delete_paradas())

    def test_basic_view_only_user_cannot_delete(self):
        profile = {'nivel': 'basico', 'is_admin': False}
        permissions = {
            ('banco-dados', impacto.MENU_NAME, impacto.PARADAS_PAGE_NAME): {
                'visualizar': True,
                'interagir': False,
            }
        }
        with patch.object(impacto, 'get_profile_and_permissions', return_value=(profile, permissions)):
            self.assertFalse(impacto._can_delete_paradas())


if __name__ == '__main__':
    unittest.main()
