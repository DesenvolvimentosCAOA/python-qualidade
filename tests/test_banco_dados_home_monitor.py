"""Home do Banco de Dados (monitor QAPP): ligação rota/template e ausência de elementos simulados."""
import re
import json
import unittest
from pathlib import Path

from flask import render_template
from app.nav import NAV_CONFIG, SYSTEM_TITLES
from scripts.preview_system_ui import app

ROOT = Path(__file__).resolve().parents[1]
ROUTE = (ROOT / 'app/routes/banco_dados/index.py').read_text(encoding='utf-8')
TEMPLATE = (ROOT / 'templates/banco_dados/index.html').read_text(encoding='utf-8')
JS = (ROOT / 'static/js/banco_dados/home_monitor.js').read_text(encoding='utf-8')
CSS = (ROOT / 'static/css/banco_dados/home_monitor.css').read_text(encoding='utf-8')


class BancoDadosHomeMonitorTests(unittest.TestCase):
    def test_route_renders_dedicated_template_with_system_context(self):
        self.assertIn("render_template('banco_dados/index.html'", ROUTE)
        self.assertIn("system_name='banco-dados'", ROUTE)
        self.assertIn("{% extends 'base.html' %}", TEMPLATE)
        self.assertIn("NAV_CONFIG.get('banco-dados')", TEMPLATE)
        self.assertIn('home_monitor.js', TEMPLATE)
        self.assertIn('home_monitor.css', TEMPLATE)

    def test_uses_only_real_navigation_and_has_accessible_fallback_list(self):
        self.assertIn('Acesso rápido ao Banco de Dados', TEMPLATE)
        self.assertIn('role="link"', JS)
        self.assertIn("e.key !== 'Enter'", JS)
        self.assertIn('window.location.href = url', JS)

    def test_no_eva_branding_or_simulated_credentials(self):
        combined = TEMPLATE + JS + CSS
        for forbidden in ('NERV', 'MAGI', 'EVA', 'MELCHIOR', 'CASPER', 'BALTHASAR', '201506', '000666', 'AudioContext'):
            self.assertNotIn(forbidden, combined, forbidden)

    def test_dates_use_brazilian_format_and_timezone(self):
        self.assertIn("'pt-BR'", JS)
        self.assertIn("America/Sao_Paulo", JS)

    def test_css_is_scoped_and_respects_reduced_motion(self):
        body = re.sub(r'/\*.*?\*/', '', CSS, flags=re.S)
        body = re.sub(r'@keyframes[^{]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}', '', body)
        body = re.sub(r'@media[^{]+\{', '', body)
        for selector in re.findall(r'(?:^|\})\s*([^{}@]+)\{', body):
            self.assertTrue(selector.strip().startswith('.dbm'), selector)
        self.assertIn('prefers-reduced-motion:reduce', CSS)
        self.assertIn('prefers-reduced-motion', JS)

    def render(self, sections):
        with app.test_request_context('/banco-dados'):
            return render_template('banco_dados/index.html', system_name='banco-dados',
                system_title='Banco de Dados', NAV_CONFIG={'banco-dados': sections},
                SYSTEM_TITLES=SYSTEM_TITLES, USER_PROFILE={'is_admin': True, 'nome': 'Fulano'},
                USER_PERMISSIONS={}, CURRENT_ROUTE_META={})

    def test_render_exposes_all_pages_and_only_permitted_ones(self):
        html = self.render(NAV_CONFIG['banco-dados'])
        payload = json.loads(html.split('id="dbm-data">')[1].split('</script>')[0])
        self.assertEqual(sum(len(s['items']) for s in payload['sections']), 8)
        self.assertEqual(payload['user'], 'Fulano')
        filtered = self.render([{'title': 'Peças', 'items': [NAV_CONFIG['banco-dados'][0]['items'][0]]}])
        self.assertNotIn('DMS Fornecedores', filtered)
        self.assertNotIn('Controle-Sistema', filtered)

    def test_render_with_empty_profile_shows_message(self):
        self.assertIn('Nenhuma página do Banco de Dados liberada', self.render([]))


if __name__ == '__main__':
    unittest.main()
