"""SQE › Reclamações › Pendências e Cancelamento: nova UI sem alterar payloads, regras nem a tela de LOG."""
from scripts.preview_system_ui import app  # noqa: I001  (deve vir primeiro: bancos temporários)

import re
import unittest
from pathlib import Path

from app.routes.sqe.reclamacoes import pendencias

ROOT = Path(__file__).resolve().parents[1]
READ = lambda rel: (ROOT / rel).read_text(encoding='utf-8')  # noqa: E731
PEND_HTML = READ('templates/sqe/reclamacoes/pendencias.html')
PEND_JS = READ('static/js/sqe/reclamacao/pendencias.js')
CANC_HTML = READ('templates/sqe/reclamacoes/cancelamento.html')
CANC_JS = READ('static/js/sqe/reclamacao/cancelamento.js')
LOG_CANC_HTML = READ('templates/logistica/reclamacoes/cancelamento.html')
STYLES = READ('static/css/reclamacoes/fila.css')


def _ids_used(script):
    return set(re.findall(r"(?:getElementById|\$)\('([\w-]+)'\)", script))


def _item(status):
    return {'tipo_id': 'CKD', 'marca': 'CHERY', 'data': '2026-10-10 08:00:00', 'pendencia_status': status}


class PendenciasFilterTests(unittest.TestCase):
    ITEMS = [_item('ABERTA'), _item('ABERTA'), _item('FECHADA'), _item(''), _item(None)]

    def test_status_counts_and_sem_pendencia_filter(self):
        filtered, options = pendencias._apply_reclamacao_filters(self.ITEMS)
        self.assertEqual(len(filtered), 5)
        self.assertEqual(options['status_counts'], {'ABERTA': 2, 'FECHADA': 1, 'SEM': 2, 'TODOS': 5})
        self.assertEqual(options['statuses'], ['ABERTA', 'FECHADA'])  # contrato anterior preservado
        sem, _ = pendencias._apply_reclamacao_filters(self.ITEMS, status_filter='SEM')
        self.assertEqual(len(sem), 2)
        abertas, options = pendencias._apply_reclamacao_filters(self.ITEMS, status_filter='aberta')
        self.assertEqual(len(abertas), 2)
        self.assertEqual(options['status_counts']['TODOS'], 5)  # contagens ignoram o próprio filtro de status

    def test_counts_respect_other_filters(self):
        items = self.ITEMS + [{**_item('ABERTA'), 'marca': 'CHANGAN'}]
        _, options = pendencias._apply_reclamacao_filters(items, marca_filter='CHANGAN')
        self.assertEqual(options['status_counts'], {'ABERTA': 1, 'FECHADA': 0, 'SEM': 0, 'TODOS': 1})


class TemplateContractTests(unittest.TestCase):
    def test_every_id_used_by_scripts_exists(self):
        for script, html in ((PEND_JS, PEND_HTML), (CANC_JS, CANC_HTML)):
            # O root de Pendências vem de um parâmetro com padrão ({{ pendencias_root_id or '...' }}).
            missing = sorted(i for i in _ids_used(script) if f'id="{i}"' not in html and f"'{i}'" not in html)
            self.assertEqual(missing, [])

    def test_log_template_keeps_legacy_markup(self):
        self.assertNotIn('data-layout', LOG_CANC_HTML)
        self.assertIn("isFila = root.dataset.layout === 'fila'", CANC_JS)
        self.assertIn('data-layout="fila"', CANC_HTML)
        legacy = ['cancelamento-tbody', 'cancelamento-options-cards', 'cancelamento-confirm-yes', 'cancelamento-confirm-text']
        for element_id in legacy:
            self.assertIn(f'id="{element_id}"', LOG_CANC_HTML)
        self.assertIn('Confirmar: ${action.label}', CANC_JS)  # texto do confirmador do LOG

    def test_payloads_unchanged(self):
        for key in ('bqr,', 'source: activeRecordContext.source_table', 'pendencias,', "comentario: comentarioInput?.value || ''",
                    "colaborador: ''", 'status: getModalStatus()'):
            self.assertIn(key, PEND_JS)
        for key in ('id: Number(selectedItem.id)', 'bqr: selectedItem.bqr', 'source: selectedItem.source', 'action: selectedAction.key'):
            self.assertIn(key, CANC_JS)
        for action in ('CANCELAR', 'RETORNAR_PRODUCAO', 'RETRABALHO'):
            self.assertIn(f"key: '{action}'", CANC_JS)

    def test_nacionais_parameters_still_supported(self):
        for param in ('pendencias_root_id', 'pendencias_list_url', 'pendencias_get_url', 'pendencias_save_url',
                      'pendencias_section_label', 'pendencias_page_title', 'pendencias_scope_all', 'pendencias_scope_own'):
            self.assertIn(param, PEND_HTML)

    def test_shared_feedback_and_theme_tokens(self):
        for script in (PEND_JS, CANC_JS):
            self.assertNotRegex(script, r'window\.(alert|confirm)\(')
            self.assertIn('readJson', script)  # HTML de redirect/erro vira mensagem clara
            self.assertIn('data-action="retry"', script)
            self.assertIn('formatDate(item.data)', script)
        self.assertNotIn('hsl(var(', STYLES)
        self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,6}\b', STYLES))
        self.assertIn('max-height: calc(100dvh - 2rem)', STYLES)  # modais limitados ao viewport
        self.assertIn('.rq-table-wrap { max-width: 100%;', STYLES)  # tabela rola no contêiner
        self.assertIn('aria-label="Página anterior"', PEND_HTML + CANC_HTML)


class RenderTests(unittest.TestCase):
    def test_pages_render_with_new_layout(self):
        client = app.test_client()
        for path in ('/sqe/reclamacoes/pendencias', '/sqe/reclamacoes/cancelamento'):
            html = client.get(path).get_data(as_text=True)
            self.assertIn('css/reclamacoes/fila.css', html)
            self.assertIn('class="rq"', html)
        data = client.get('/sqe/reclamacoes/pendencias/data?status=SEM').get_json()
        self.assertTrue(data['ok'])
        self.assertTrue(all(not item['pendencia_status'] for item in data['items']))
        self.assertIn('status_counts', data['filters'])


if __name__ == '__main__':
    unittest.main()
