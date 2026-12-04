"""Proteções de desempenho: presença sem escrita por arquivo, cache de estáticos e efeitos leves."""
from scripts.preview_system_ui import app  # noqa: I001  (deve vir primeiro: bancos temporários)

import logging
import re
import unittest
from pathlib import Path
from unittest import mock

from flask import Flask, session

from app import operations
from app import routes as routes_module
from app.routes.usuarios import bd_usuarios

ROOT = Path(__file__).resolve().parents[1]


class PresenceWriteTests(unittest.TestCase):
    def setUp(self):
        routes_module._presence_last_write.clear()
        self.touch = mock.patch.object(bd_usuarios, 'touch_online_user').start()
        mock.patch.object(bd_usuarios, 'get_user_by_matricula', return_value={'Nome': 'Teste'}).start()
        self.addCleanup(mock.patch.stopall)

    def visit(self, path, accept='text/html,application/xhtml+xml', method='GET', endpoint=None):
        with app.test_request_context(path, method=method, headers={'Accept': accept}):
            session['user_id'] = 1
            session['username'] = '1234567'
            from flask import request
            if endpoint:
                request.url_rule = mock.Mock(endpoint=endpoint)
            routes_module.mark_user_online()

    def test_static_files_and_api_calls_do_not_write(self):
        self.visit('/static/js/base.js', accept='*/*', endpoint='static')
        self.visit('/navbar/notificacoes/data', accept='*/*', endpoint='main.navbar_notifications_data')
        self.visit('/sqe/registros/amostrais', method='POST', endpoint='main.sq_registros_amostrais_create')
        self.assertEqual(self.touch.call_count, 0)

    def test_page_navigation_writes_once_per_interval(self):
        self.visit('/sqe/registros/amostrais', endpoint='main.sq_registros_amostrais')
        self.visit('/sqe/registros/amostrais', endpoint='main.sq_registros_amostrais')  # recarregou logo em seguida
        self.assertEqual(self.touch.call_count, 1)
        self.visit('/usuarios/status', endpoint='main.usuarios_status')  # mudou de página: atualiza na hora
        self.assertEqual(self.touch.call_count, 2)
        self.assertEqual(self.touch.call_args.kwargs['caminho'], '/usuarios/status')


class StaticCacheTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask('cache_test', static_folder=str(ROOT / 'static'))
        self.app.config.update(QAPP_REQUEST_LOGS=False)
        self.app.extensions['qapp_operations_logger'] = logging.getLogger('cache_test')
        operations.register(self.app, [])

    def test_versioned_static_files_are_cached_for_a_day(self):
        client = self.app.test_client()
        response = client.get('/static/js/theme.js?v=20261013a')
        self.assertEqual(response.headers['Cache-Control'], 'public, max-age=86400')
        response.close()
        response = client.get('/static/js/pre_sidenav.js')
        self.assertEqual(response.headers['Cache-Control'], 'public, max-age=300')
        response.close()


class FrontendWeightTests(unittest.TestCase):
    def test_base_template_has_no_large_inline_css_and_lazy_theme_fonts(self):
        base = (ROOT / 'templates/base.html').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'<style>', base[:base.index('</head>')]))
        self.assertIn("filename='css/qapp_base.css'", base)
        google = re.findall(r'fonts\.googleapis\.com/css2\?([^"]+)"', base)
        for family in ('VT323', 'Rajdhani', 'Nixie', 'Cormorant'):
            self.assertFalse(any(family in href for href in google), family)
        self.assertIn('ensureThemeFonts(next);', (ROOT / 'static/js/theme.js').read_text(encoding='utf-8'))

    def test_no_continuous_full_screen_repaints(self):
        base_css = (ROOT / 'static/css/qapp_base.css').read_text(encoding='utf-8')
        self.assertNotIn('backdrop-filter: blur', base_css)
        fallout = (ROOT / 'static/css/themes/fallout_terminal.css').read_text(encoding='utf-8')
        self.assertNotIn('animation:robco-roll', fallout)
        cyberpunk = (ROOT / 'static/css/themes/cyberpunk_2077.css').read_text(encoding='utf-8')
        self.assertNotIn('mix-blend-mode:multiply', cyberpunk)
        for rel in ('static/css/reclamacoes/id_flow.css', 'static/css/sqe/amostrais.css'):
            self.assertNotIn('backdrop-filter', (ROOT / rel).read_text(encoding='utf-8'), rel)


if __name__ == '__main__':
    unittest.main()
