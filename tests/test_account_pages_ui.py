"""Login, Perfil e Status de usuários: nova UI mantendo campos, rotas e ganchos dos scripts."""
from scripts.preview_system_ui import app  # noqa: I001  (deve vir primeiro: bancos temporários)

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding='utf-8')


class LoginTests(unittest.TestCase):
    def test_form_contract_and_accessible_authentication(self):
        html = app.test_client().get('/login').get_data(as_text=True)
        self.assertIn('<form method="post"', html)
        self.assertIn('name="username"', html)
        self.assertIn('name="password"', html)
        self.assertIn('autocomplete="username"', html)
        self.assertIn('autocomplete="current-password"', html)
        self.assertNotIn('onpaste', html)  # gerenciador de senhas e colar continuam permitidos
        self.assertIn('data-password-toggle', html)
        self.assertIn('/forgot', html)
        self.assertNotIn('material-icons', read('templates/login.html'))

    def test_error_is_shown_next_to_form_without_duplicate_toast(self):
        html = app.test_client().post('/login', data={'username': '12345', 'password': 'x'}).get_data(as_text=True)
        self.assertIn('Matrícula ou senha inválida.', html)
        self.assertIn('role="alert"', html)
        self.assertNotIn('toast toast-end toast-top', html)
        self.assertIn('value="12345"', html)  # a matrícula digitada é mantida

    def test_backend_messages_are_in_portuguese(self):
        auth = read('app/routes/auth.py')
        self.assertIn("flash('Matrícula ou senha inválida.', 'danger')", auth)
        self.assertNotIn('Invalid username or password', auth)


class ProfileTests(unittest.TestCase):
    def test_profile_keeps_password_form_contract(self):
        html = app.test_client().get('/user/perfil').get_data(as_text=True)
        self.assertIn('action="/user/perfil/change-password"', html)
        for name in ('current_password', 'new_password', 'confirm_password'):
            self.assertIn(f'name="{name}"', html)
        self.assertIn('id="perfil-password-card"', html)
        self.assertIn('aria-controls="perfil-password-card"', html)
        self.assertIn('Mariana Coutinho Prado', html)
        self.assertIn('Nível Intermediário', html)
        self.assertIn('aria-label="24 de 31 páginas liberadas, 12 com interação"', html)
        self.assertNotIn('material-icons', read('templates/user/perfil.html'))


class StatusTests(unittest.TestCase):
    def test_every_id_used_by_status_script_exists(self):
        template = read('templates/usuarios/status.html')
        script = read('static/js/usuarios/status.js')
        used = set(re.findall(r"getElementById\('([\w-]+)'\)", script))
        self.assertEqual(sorted(i for i in used if f'id="{i}"' not in template), [])
        self.assertIn('colspan="9"', template)
        self.assertEqual(template.count('<th scope="col"'), 9)
        self.assertNotIn('<main', template)  # o base.html já fornece o <main>

    def test_presence_filter_and_refresh_controls(self):
        script = read('static/js/usuarios/status.js')
        self.assertIn('selectedPresence', script)
        self.assertIn("document.addEventListener('visibilitychange'", script)
        self.assertIn('if (loading) return;', script)
        self.assertIn('escapeHtml(initials)', script)
        client = app.test_client()
        self.assertEqual(client.get('/usuarios/status').status_code, 200)
        self.assertTrue(client.get('/usuarios/api/online').get_json()['items'])


class SharedStyleTests(unittest.TestCase):
    def test_theme_tokens_and_shared_toggle(self):
        for css in ('static/css/auth.css', 'static/css/account.css'):
            self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,6}\b', read(css)), css)
        base = read('templates/base.html')
        self.assertIn("biIcon.classList.toggle('bi-eye-slash', willShow)", base)
        self.assertIn("{% if not inline_flash_messages %}{% include 'partials/toast.html' %}{% endif %}", base)


if __name__ == '__main__':
    unittest.main()
