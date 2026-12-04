import unittest
from html.parser import HTMLParser

from flask import render_template
from app.nav import NAV_CONFIG, SYSTEM_TITLES
from scripts.preview_system_ui import app


class DatabaseMarkup(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids, self.links, self.nodes = [], [], []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get('id'):
            self.ids.append(attrs['id'])
        if tag == 'button' and 'db-core' in attrs.get('class', '').split():
            self.nodes.append(attrs['id'])
        if tag == 'a' and attrs.get('href', '').startswith('/banco-dados/'):
            self.links.append(attrs['href'])


class DatabaseHomeUiTests(unittest.TestCase):
    def render(self, sections):
        with app.test_request_context('/banco-dados'):
            return render_template('system/index.html', system_name='banco-dados',
                system_title='Banco de Dados', NAV_CONFIG={'banco-dados': sections},
                SYSTEM_TITLES=SYSTEM_TITLES, USER_PROFILE={'is_admin': True},
                USER_PERMISSIONS={}, CURRENT_ROUTE_META={})

    def test_database_home_uses_shared_layout(self):
        html = self.render(NAV_CONFIG['banco-dados'])
        markup = DatabaseMarkup(html)
        self.assertEqual(len(markup.nodes), 0)
        self.assertEqual(len(markup.ids), len(set(markup.ids)))
        self.assertEqual(len(set(markup.links)), 8)
        self.assertIn('Banco de Dados', html)
        self.assertIn('Use o menu à esquerda para navegar.', html)
        self.assertIn('<div class="section">', html)
        self.assertNotIn('database_command', html)
        self.assertNotIn('database-command', html)
        self.assertNotIn('particle_sphere.bundle.js', html)

    def test_filtered_navigation_does_not_expose_hidden_pages(self):
        html = self.render([{'title': 'Peças', 'items': [NAV_CONFIG['banco-dados'][0]['items'][0]]}])
        markup = DatabaseMarkup(html)
        self.assertEqual(len(markup.nodes), 0)
        self.assertNotIn('DMS Fornecedores', html)
        self.assertNotIn('Controle-Sistema', html)

    def test_empty_profile_still_renders_shared_home(self):
        html = self.render([])
        self.assertIn('Banco de Dados', html)
        self.assertNotIn('SUPPORT LINE', html)

    def test_other_system_home_keeps_existing_layout(self):
        with app.test_request_context('/system/sqe'):
            html = render_template('system/index.html', system_name='sqe', system_title='SQE',
                NAV_CONFIG=NAV_CONFIG, SYSTEM_TITLES=SYSTEM_TITLES,
                USER_PROFILE={'is_admin': True}, USER_PERMISSIONS={}, CURRENT_ROUTE_META={})
        self.assertNotIn('db-command-console', html)
        self.assertIn('img/system/SQE.png', html)


if __name__ == '__main__':
    unittest.main()
