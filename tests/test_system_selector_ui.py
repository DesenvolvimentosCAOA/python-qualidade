import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

from scripts.preview_system_ui import app

ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = ROOT / 'static' / 'img' / 'system-icon'


class SystemMarkup(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.categories = []
        self.module_links = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'section' and 'system-category' in attrs.get('class', '').split():
            self.categories.append(attrs['id'])
        if tag == 'a' and 'system-select-button' in attrs.get('class', '').split():
            self.module_links.append(attrs['href'])


class SystemSelectorUiTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        # The preview must never open QAPP databases (shared hooks included).
        guard = mock.patch('sqlite3.connect', side_effect=AssertionError('database access in preview'))
        guard.start()
        self.addCleanup(guard.stop)

    def test_all_modules_use_existing_system_routes(self):
        response = self.client.get('/select_system')
        self.assertEqual(response.status_code, 200)
        markup = SystemMarkup(response.get_data(as_text=True))
        self.assertEqual(len(markup.categories), 4)
        self.assertEqual(len(markup.module_links), 15)
        self.assertEqual(len(set(markup.module_links)), 15)
        self.assertTrue(all(link.startswith('/system/') for link in markup.module_links))

    def test_hidden_modules_are_not_rendered(self):
        html = self.client.get('/select_system?limited=1').get_data(as_text=True)
        markup = SystemMarkup(html)
        self.assertEqual(markup.categories, ['category-qualidade'])
        self.assertEqual(markup.module_links, ['/system/sqe', '/system/fqe'])
        self.assertIn('2 módulos disponíveis', html)
        self.assertNotIn('Abrir sistema Banco de Dados', html)

    def test_icons_have_accessible_fallback_and_lazy_images(self):
        html = self.client.get('/select_system').get_data(as_text=True)
        self.assertIn('loading="lazy"', html)
        self.assertIn('onerror="this.parentElement.remove()"', html)
        self.assertIn('<i class="bi bi-clipboard-check"></i>', html)
        self.assertIn('aria-label="Abrir sistema SQE"', html)
        self.assertIn('system_selector.js', html)

    def test_icons_use_light_thumbnails_not_originals(self):
        html = self.client.get('/select_system').get_data(as_text=True)
        self.assertNotRegex(html, r'system-icon/sistema_\w+\.png')
        urls = set(re.findall(r'/static/(img/system-icon/thumb/[\w.-]+)', html))
        self.assertEqual(len([u for u in urls if u.endswith('-192.webp')]), 15)
        self.assertIn('img/system-icon/thumb/sistema_sqe-96.webp', urls)
        self.assertIn('img/system-icon/thumb/sistema_sqe-192.png', urls)
        # Every referenced thumbnail exists and the 2x set fits the 500 KB budget.
        missing = [u for u in urls if not (ROOT / 'static' / u).is_file()]
        self.assertEqual(missing, [])
        for ext in ('webp', 'png'):
            heavy = sum((ROOT / 'static' / u).stat().st_size for u in urls if u.endswith('-192.' + ext))
            self.assertLess(heavy, 500 * 1024, ext)

    def test_favicon_uses_light_thumbnail(self):
        html = self.client.get('/select_system').get_data(as_text=True)
        self.assertNotIn('system-icon/favicon_qapp.png', html)
        for size in (32, 180):
            self.assertIn(f'/static/img/system-icon/thumb/favicon_qapp-{size}.png?v=4', html)
            self.assertTrue((ICON_DIR / 'thumb' / f'favicon_qapp-{size}.png').is_file())
        self.assertTrue((ICON_DIR / 'favicon_qapp.png').is_file())

    def test_thumbnails_keep_original_icons(self):
        for original in ICON_DIR.glob('sistema_*.png'):
            self.assertTrue((ICON_DIR / 'thumb' / f'{original.stem}-96.webp').is_file(), original.name)
            self.assertGreater(original.stat().st_size, (ICON_DIR / 'thumb' / f'{original.stem}-192.png').stat().st_size)

    def test_process_modules_follow_plant_flow_and_search_is_available(self):
        html = self.client.get('/select_system').get_data(as_text=True)
        markup = SystemMarkup(html)
        flow = [link for link in markup.module_links if link in (
            '/system/logistica', '/system/body-shop', '/system/paint-shop', '/system/trim-shop')]
        self.assertEqual(flow, ['/system/logistica', '/system/body-shop', '/system/paint-shop', '/system/trim-shop'])
        self.assertIn('class="system-flow"', html)
        self.assertIn('id="system-search"', html)
        self.assertRegex(html, r'</i>\d{2}/\d{2}/\d{4}</span>')
        self.assertRegex(html, r'</i>[123]º turno</span>')

    def test_layouts_recent_access_and_keyboard_navigation(self):
        html = self.client.get('/select_system').get_data(as_text=True)
        # Qualidade em blocos, Processo como linha de estações, Staff/Sistema em listas.
        self.assertEqual(html.count('system-select-button--station'), 4)
        self.assertEqual(html.count('system-select-button system-select-button--row'), 5)
        self.assertEqual(html.count('system-select-button system-select-button--tile'), 6)
        self.assertIn('id="system-recent" aria-label="Acessos recentes" hidden', html)
        self.assertIn('data-recent-key="qapp:central-recent:ui_preview"', html)
        self.assertIn('data-system-key="sqe"', html)
        script = (ROOT / 'static/js/system_selector.js').read_text(encoding='utf-8')
        self.assertIn('ArrowDown', script)
        self.assertIn('try {', script)  # localStorage protegido: a página funciona sem armazenamento
        styles = (ROOT / 'static/css/system_selector.css').read_text(encoding='utf-8')
        self.assertIn('prefers-reduced-motion', styles)
        self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,6}\b', styles))
        self.assertNotIn('—', html)

    def test_global_header_keeps_profile_and_theme_picker(self):
        html = self.client.get('/select_system').get_data(as_text=True)
        self.assertNotIn('class="qapp-primary-nav"', html)
        self.assertIn('qapp_corporate.css', html)
        self.assertIn('navbar-theme-details', html)
        self.assertNotIn('data-open-appearance', html)
        self.assertNotIn('class="system-quick-links"', html)
        self.assertNotIn('Seu espaço no QAPP', html)


if __name__ == '__main__':
    unittest.main()
