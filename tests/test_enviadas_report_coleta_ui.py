"""SQE › Reclamações Enviadas, Report Diário e Galpão › Coleta: nova UI sem mudar rotas, payloads nem fluxos."""
from scripts.preview_system_ui import app  # noqa: I001  (deve vir primeiro: bancos temporários)

import re
import unittest
from pathlib import Path

from app.routes.sqe.reclamacoes import enviadas

ROOT = Path(__file__).resolve().parents[1]
READ = lambda rel: (ROOT / rel).read_text(encoding='utf-8')  # noqa: E731
PAGES = {
    'enviadas': ('templates/sqe/reclamacoes/enviadas.html', 'static/js/sqe/reclamacao/enviadas.js'),
    'report': ('templates/sqe/reclamacoes/report_diario.html', 'static/js/sqe/reclamacao/report_diario.js'),
    'coleta': ('templates/sqe/galpao/coleta.html', 'static/js/sqe/galpao/coleta.js'),
}
STYLES = READ('static/css/sqe/galpao_coleta.css') + READ('static/css/sqe/registros_relatorios.css')


def _ids_used(script):
    return set(re.findall(r"(?:getElementById|\$)\('([\w-]+)'\)", script))


class EnviadasFilterTests(unittest.TestCase):
    ITEMS = [{'tipo_id': 'REPOSIÇÃO', 'marca': 'CHERY', 'data': '18/10/2026', 'pendencia_status': status}
             for status in ('ABERTA', 'ABERTA', 'FECHADA', '', None)]

    def test_pendencia_counts_and_filter(self):
        filtered, options = enviadas._apply_reclamacao_filters(self.ITEMS)
        self.assertEqual(len(filtered), 5)
        self.assertEqual(options['pendencia_counts'], {'ABERTA': 2, 'FECHADA': 1, 'SEM': 2, 'TODOS': 5})
        self.assertEqual(len(enviadas._apply_reclamacao_filters(self.ITEMS, pendencia_filter='aberta')[0]), 2)
        self.assertEqual(len(enviadas._apply_reclamacao_filters(self.ITEMS, pendencia_filter='SEM')[0]), 2)
        self.assertEqual(len(enviadas._apply_reclamacao_filters(self.ITEMS, pendencia_filter='x')[0]), 5)  # valor inválido não filtra

    def test_previous_contract_kept(self):
        _, options = enviadas._apply_reclamacao_filters(self.ITEMS, 'repos', 'chery', '2026-10-18')
        self.assertEqual(options['tipos'], ['REPOSIÇÃO'])
        self.assertEqual(options['marcas'], ['CHERY'])


class TemplateContractTests(unittest.TestCase):
    def test_every_id_used_by_scripts_exists(self):
        for key, (template, script) in PAGES.items():
            html, js = READ(template), READ(script)
            missing = sorted(i for i in _ids_used(js) if f'id="{i}"' not in html and f"'{i}'" not in html)
            self.assertEqual(missing, [], key)

    def test_requests_unchanged(self):
        enviadas_js = READ(PAGES['enviadas'][1])
        for fragment in ("url.searchParams.set('tipo'", "url.searchParams.set('data'", 'buildDetailUrl(source, id)', 'uploadPendingEvidenceFormData'):
            self.assertIn(fragment, enviadas_js)
        report_js = READ(PAGES['report'][1])
        for fragment in ("params.set('date_range'", "params.set('start_date'", "params.set('per_page'"):
            self.assertIn(fragment, report_js)
        coleta_js = READ(PAGES['coleta'][1])
        for fragment in ('selection_key: selectionKey', 'obs_transferencia: selectedObs', 'collectBulkUrl'):
            self.assertIn(fragment, coleta_js)

    def test_no_native_dialogs_hsl_or_inline_styles(self):
        for template, script in PAGES.values():
            js, html = READ(script), READ(template)
            self.assertNotRegex(js, r'window\.(alert|confirm)\(')
            self.assertNotIn('hsl(var(', html)
            self.assertNotIn('style="grid-template-columns', html)
            self.assertIn('aria-label="Página anterior"', html)
        self.assertNotIn('hsl(var(', STYLES)
        self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,6}\b', STYLES))

    def test_coleta_keeps_progressive_flow_and_keyboard_pick(self):
        html, js = READ(PAGES['coleta'][0]), READ(PAGES['coleta'][1])
        for element_id in ('coleta-launcher-screen', 'coleta-back-btn', 'coleta-action-back-btn', 'coleta-single-selection'):
            self.assertIn(f'id="{element_id}"', html)
        self.assertIn('aria-label="Coletar ${label}"', js)  # botão focável na Coleta Única
        self.assertIn('lastLoadFailed', js)  # erro de carga não vira "Nenhum item"
        self.assertEqual(html.count("{% for option in obs_options %}"), 2)
        for option in ('Saldo Transferido', 'Sem Saldo', 'Não Movimenta Saldo', 'Saldo Incompleto'):
            self.assertIn(option, html)


class RenderTests(unittest.TestCase):
    def test_pages_render(self):
        client = app.test_client()
        for path, marker in (('/sqe/reclamacoes/enviadas', 'id="enviadas-statusbar"'),
                             ('/sqe/reclamacoes/report-diario', 'data-kpi="ativos"'),
                             ('/sqe/galpao/coleta', 'id="coleta-launcher-screen"')):
            response = client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIn(marker, response.get_data(as_text=True))
        data = client.get('/sqe/reclamacoes/report-diario/data?date_range=30d').get_json()
        self.assertTrue(data['ok'])
        self.assertEqual(set(data['summary']), {'total', 'ativos', 'cancelados', 'reposicao', 'subpartes', 'pecas', 'colaboradores'})
        self.assertEqual(data['summary']['total'], data['total'])


if __name__ == '__main__':
    unittest.main()
