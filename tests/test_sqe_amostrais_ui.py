"""SQE › Registros › Amostrais: nova UI e card de confirmação após salvar."""
from scripts.preview_system_ui import app  # noqa: I001  (deve vir primeiro: bancos temporários)

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / 'templates/sqe/registros/amostrais.html').read_text(encoding='utf-8')
SCRIPT = (ROOT / 'static/js/sqe/registros/amostrais.js').read_text(encoding='utf-8')
STYLES = (ROOT / 'static/css/sqe/amostrais.css').read_text(encoding='utf-8')


class AmostraisContractTests(unittest.TestCase):
    def test_every_id_used_by_the_script_exists(self):
        used = set(re.findall(r"getElementById\('([\w-]+)'\)", SCRIPT))
        missing = sorted(i for i in used if f'id="{i}"' not in TEMPLATE)
        self.assertEqual(missing, [])
        for hook in ('data-trabalho="retrabalho"', 'data-trabalho="inspecao"', 'class="brand-btn',
                     "'RG LOG']", 'data-predio="{{ p }}"', 'js-lote-info', 'js-lote-card'):
            self.assertIn(hook, TEMPLATE)

    def test_payload_sent_to_backend_is_unchanged(self):
        block = SCRIPT[SCRIPT.index('const payload = {'):SCRIPT.index('};', SCRIPT.index('const payload = {'))]
        keys = re.findall(r'^\s*(\w+):', block, re.M)
        self.assertEqual(keys, ['part_number', 'part_name', 'predio', 'qtd', 'lote', 'lote_case', 'qtd_ng',
                                'problema', 'tipo', 'trabalho', 'marca', 'carro', 'versao'])
        self.assertIn("tipo: state.trabalho === 'retrabalho' ? 'Retrabalho' : 'Inspecao'", SCRIPT)

    def test_success_shows_confirmation_and_ok_resets_flow(self):
        self.assertIn('id="am-confirm"', TEMPLATE)
        self.assertIn('id="am-confirm-ok"', TEMPLATE)
        self.assertRegex(TEMPLATE, r'id="am-confirm-ok"[^>]*>OK</button>')
        success = SCRIPT[SCRIPT.index("throw new Error(js.error || 'Falha ao salvar.');"):SCRIPT.index('function setSaving')]
        self.assertIn('showConfirmation(payload, js.id);', success)
        self.assertNotIn('resetWizard()', success)  # o reset só acontece no OK
        close = SCRIPT[SCRIPT.index('function closeConfirmation()'):SCRIPT.index('}', SCRIPT.index('resetWizard();', SCRIPT.index('function closeConfirmation()')))]
        self.assertIn('resetWizard();', close)
        self.assertIn("addEventListener('click', closeConfirmation)", SCRIPT)
        self.assertIn('setSaving(saveBtn, true)', SCRIPT)  # sem envio duplicado

    def test_visual_standards(self):
        self.assertNotIn('material-icons', TEMPLATE)
        self.assertNotIn('material-icons', SCRIPT)
        self.assertNotIn("alert(", SCRIPT)
        self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,6}\b', STYLES))
        self.assertIn('prefers-reduced-motion', STYLES)
        self.assertIn('max-height: calc(100dvh - 2rem)', STYLES)


class AmostraisPreviewTests(unittest.TestCase):
    def test_page_renders_and_save_returns_record_id(self):
        client = app.test_client()
        html = client.get('/sqe/registros/amostrais').get_data(as_text=True)
        self.assertIn('id="amostrais-page"', html)
        self.assertIn('Ver registros', html)
        response = client.post('/sqe/registros/amostrais', json={'lote': 'L1'})
        self.assertEqual(response.get_json(), {'ok': True, 'id': 4821})


if __name__ == '__main__':
    unittest.main()
