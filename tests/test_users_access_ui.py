import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

from scripts.preview_system_ui import app, preview_only


class IdParser(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])


class UsersAccessUiTests(unittest.TestCase):
    def setUp(self):
        with app.test_request_context('/usuarios/acessos'):
            self.html = preview_only()

    def test_script_controls_exist_and_ids_are_unique(self):
        markup = IdParser(self.html)
        self.assertEqual(len(markup.ids), len(set(markup.ids)))
        source = (Path(__file__).resolve().parents[1] / 'static/js/usuarios/acessos.js').read_text(encoding='utf-8')
        required = set(re.findall(r"getElementById\('([^']+)'\)", source))
        self.assertEqual(required - set(markup.ids), set())

    def test_direct_permission_navigation_preserves_all_modes(self):
        for name in ('global', 'scope', 'user'):
            self.assertIn(f'data-mode="{name}"', self.html)
        for table in ('acs-pages', 'acs-menus', 'acs-submenus'):
            self.assertIn(f'id="{table}"', self.html)
        self.assertIn('class="access-bulk"', self.html)
        self.assertNotIn('class="acs-step"', self.html)

    def test_admin_actions_and_user_editor_are_preserved(self):
        for control in ('usu-edit-modal', 'usu-edit-save', 'usu-edit-reset', 'acs-save', 'acs-reset'):
            self.assertIn(f'id="{control}"', self.html)
        self.assertIn('role="status"', self.html)


if __name__ == '__main__':
    unittest.main()
