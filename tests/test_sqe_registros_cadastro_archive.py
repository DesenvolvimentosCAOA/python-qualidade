import unittest
from unittest.mock import patch

from app import create_app


class SqeRegistrosCadastroArchiveTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app = create_app()
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()

    def test_basic_user_can_see_archive_action(self) -> None:
        with self.client.session_transaction() as user_session:
            user_session['user_id'] = 1
            user_session['username'] = 'usuario.basico'
            user_session['perfil'] = 'Basico'

        with patch(
            'app.routes.get_profile_and_permissions',
            return_value=({'is_admin': False}, {'__admin__': True}),
        ):
            response = self.client.get('/sqe/registros/cadastro')

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'data-can-archive="true"', response.data)
        self.assertIn(b'data-can-delete="false"', response.data)


if __name__ == '__main__':
    unittest.main()
