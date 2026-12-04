import unittest
from unittest.mock import patch

from flask import Flask
from app.routes.sqe.galpao import saidas


class ReturnAccessTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(TESTING=True, SECRET_KEY='test')
        self.app.add_url_rule('/return/<int:saida_id>', view_func=saidas.sq_galpao_saidas_return_to_stock, methods=['POST'])
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session['user_id'] = 1

    def test_page_access_allows_non_admin_return_and_button(self):
        permissions = {('sqe', 'Galpão', 'Saídas'): {'visualizar': True, 'interagir': False}}
        with patch.object(saidas, 'get_profile_and_permissions', return_value=({'is_admin': False}, permissions)):
            with self.app.test_request_context('/'):
                self.assertTrue(saidas._base_template_context()['can_return'])
            with patch.object(saidas, '_return_saida_to_stock', return_value={'id': 42}) as restore:
                response = self.client.post('/return/42')
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json['ok'])
                restore.assert_called_once_with(42)

    def test_no_page_access_denies_return_and_button(self):
        with patch.object(saidas, 'get_profile_and_permissions', return_value=({'is_admin': False}, {})):
            with self.app.test_request_context('/'):
                self.assertFalse(saidas._base_template_context()['can_return'])
            with patch.object(saidas, '_return_saida_to_stock') as restore:
                self.assertEqual(self.client.post('/return/42').status_code, 403)
                restore.assert_not_called()

    def test_admin_still_has_access(self):
        with patch.object(saidas, 'get_profile_and_permissions', return_value=({'is_admin': True}, {})):
            self.assertTrue(saidas._can_return_to_stock())
