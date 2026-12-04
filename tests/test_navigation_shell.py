"""NavBar/Sidebar shell tests. Uses the read-only UI preview app: no QAPP database is opened."""
import re
import sqlite3
import unittest
from pathlib import Path
from unittest import mock

from scripts.preview_system_ui import app
from app import nav
from app.routes import system

ROOT = Path(__file__).resolve().parents[1]


class NavigationIndexTests(unittest.TestCase):
    def test_every_navigation_item_builds_a_url(self):
        with app.test_request_context('/'):
            pages = system.build_navigation_pages(nav.NAV_CONFIG, list(nav.NAV_CONFIG))
        expected = sum(len(section['items']) for sections in nav.NAV_CONFIG.values() for section in sections)
        self.assertEqual(len(pages), expected)
        self.assertTrue(all(page['url'].startswith('/') and page['icon'].startswith('bi-') for page in pages))

    def test_index_only_lists_requested_systems(self):
        with app.test_request_context('/'):
            pages = system.build_navigation_pages(nav.NAV_CONFIG, ['fqe'])
        self.assertTrue(pages)
        self.assertEqual({page['system'] for page in pages}, {'fqe'})

    def test_available_systems_follow_filtered_navigation(self):
        filtered = {'sqe': [{'title': 'Galpão', 'items': [{'text': 'Estoque'}]}], 'fqe': []}
        self.assertEqual(nav.available_systems(filtered, False), ['sqe'])
        self.assertEqual(nav.available_systems(filtered, True), list(nav.NAV_CONFIG))

    def test_endpoint_returns_only_pages_the_profile_can_view(self):
        profile = {'is_admin': False}
        perms = {('sqe', 'Galpão', 'Estoque'): {'visualizar': True, 'interagir': False}}
        with app.test_request_context('/api/navegacao/paginas'):
            with mock.patch.object(system, 'get_profile_and_permissions', return_value=(profile, perms)):
                response = system.navigation_pages.__wrapped__()
        payload = response.get_json()
        self.assertTrue(payload['ok'])
        self.assertEqual([(item['system'], item['page']) for item in payload['items']], [('sqe', 'Estoque')])
        self.assertIn('no-store', response.headers['Cache-Control'])

    def test_navigation_endpoint_requires_login_and_skips_presence(self):
        self.assertTrue(hasattr(system.navigation_pages, '__wrapped__'))
        source = (ROOT / 'app' / 'routes' / '__init__.py').read_text(encoding='utf-8')
        self.assertIn("'main.navigation_pages'", source)


class ShellMarkupTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        # The preview must never open the real QAPP databases (shared hooks included);
        # the throwaway preview databases (seeded estoque page) are allowed.
        real_connect = sqlite3.connect
        real_root = str((ROOT / 'dbfiles').resolve()).lower()

        def guarded(database, *args, **kwargs):
            if str(Path(str(database)).resolve()).lower().startswith(real_root):
                raise AssertionError('real database access in preview')
            return real_connect(database, *args, **kwargs)

        guard = mock.patch('sqlite3.connect', side_effect=guarded)
        guard.start()
        self.addCleanup(guard.stop)

    def test_breadcrumb_links_system_and_marks_current_page(self):
        html = self.client.get('/sqe/galpao/estoque').get_data(as_text=True)
        crumb = html[html.index('class="navbar-breadcrumb"'):html.index('</ol>')]
        self.assertIn('href="/system/sqe"', crumb)
        self.assertIn('Galpão', crumb)
        self.assertRegex(crumb, r'aria-current="page"[^>]*>Estoque<')
        self.assertIn('class="navbar-system-chip md:hidden"', html)

    def test_switcher_lists_systems_and_marks_current(self):
        html = self.client.get('/sqe/galpao/estoque').get_data(as_text=True)
        links = re.findall(r'href="(/system/[^"]+)" class="navbar-switcher-link( is-current)?"', html)
        self.assertEqual(len(links), len(nav.NAV_CONFIG))
        self.assertEqual([href for href, current in links if current], ['/system/sqe'])

    def test_switcher_respects_limited_profile(self):
        html = self.client.get('/select_system?limited=1').get_data(as_text=True)
        links = re.findall(r'href="(/system/[^"]+)" class="navbar-switcher-link', html)
        self.assertEqual(links, ['/system/sqe', '/system/fqe'])

    def test_command_palette_and_sidebar_hooks_are_rendered(self):
        html = self.client.get('/fqe/estoque-cbu/movimentacao').get_data(as_text=True)
        self.assertIn('id="qapp-command"', html)
        self.assertIn('data-url="/api/navegacao/paginas"', html)
        self.assertIn('aria-keyshortcuts="Control+K"', html)
        # FQE has fewer than 5 sections: search must still be available.
        self.assertIn('id="sidebar-search"', html)
        self.assertIn('data-sidebar-favorites', html)
        self.assertIn('class="sidebar-section-count"', html)
        self.assertIn('data-rail-trigger', html)
        self.assertIn('css/qapp_shell.css', html)
        self.assertIn('js/qapp_shell.js', html)
        self.assertIn("localStorage.getItem('sb:' + \"fqe\" + ':collapsed')", html)

    def test_user_initials_use_first_and_last_name(self):
        html = self.client.get('/sqe/galpao/estoque').get_data(as_text=True)
        self.assertIn('<span class="navbar-user-avatar" aria-hidden="true">UD</span>', html)

    def test_navbar_and_sidebar_use_bootstrap_icons_only(self):
        html = self.client.get('/sqe/galpao/estoque').get_data(as_text=True)
        shell = html[html.index('class="qapp-navbar'):html.index('id="qapp-command"')]
        sidebar = html[html.index('id="tw-sidenav"'):html.index('</aside>')]
        self.assertNotIn('material-icons', shell)
        self.assertNotIn('material-icons', sidebar)


class ShellStyleTests(unittest.TestCase):
    def test_base_template_uses_oklch_theme_channels(self):
        base = (ROOT / 'templates' / 'base.html').read_text(encoding='utf-8')
        base += (ROOT / 'static' / 'css' / 'qapp_base.css').read_text(encoding='utf-8')  # CSS do layout saiu do template
        self.assertNotIn('hsl(var(--', base)
        self.assertNotIn('109, 40, 217', base)
        self.assertIn('--nav-accent: oklch(var(--p));', base)

    def test_collapsed_sidebar_becomes_rail(self):
        base = (ROOT / 'templates' / 'base.html').read_text(encoding='utf-8')
        base += (ROOT / 'static' / 'css' / 'qapp_base.css').read_text(encoding='utf-8')  # CSS do layout saiu do template
        self.assertIn('width: var(--sidenav-rail) !important;', base)
        self.assertNotIn('.sidebar-collapsed #tw-sidenav{ transform: translateX(-100%)', base)


if __name__ == '__main__':
    unittest.main()
