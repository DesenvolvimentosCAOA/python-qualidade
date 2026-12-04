"""Reclamações › Por ID (SQE e LOG): nova UI sem alterar formulário, IDs nem payloads."""
from scripts.preview_system_ui import app  # noqa: I001  (deve vir primeiro: bancos temporários)

import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = {
    'sqe': (ROOT / 'templates/sqe/reclamacoes/id.html', ROOT / 'static/js/sqe/reclamacao/id.js', '/sqe/reclamacoes/id'),
    'log': (ROOT / 'templates/logistica/reclamacoes_id_logistica.html', ROOT / 'static/js/logistica/reclamacao/id.js',
            '/logistica/reclamacoes/id'),
}
STYLES = (ROOT / 'static/css/reclamacoes/id_flow.css').read_text(encoding='utf-8')

# Contrato dos formulários (nome, valor) — idêntico ao das telas anteriores.
SQE_RADIOS = [
    ('onde_encontrado', 'Na Embalagem'), ('onde_encontrado', 'No Processo'), ('onde_encontrado', 'Durante a Inspeção'),
    ('origem_suspeita', 'Falha do processo do Fornecedor'), ('origem_suspeita', 'Falha proveniente da Embalagem'),
    ('teste_aba', 'sim'), ('teste_aba', 'nao'),
    ('contencao', 'pontual_sem_acao'), ('contencao', 'acoes_tomadas_inspecao_contem'),
    ('contencao', 'tentativa_reparo_sem_sucesso'), ('contencao', 'tentativa_reparo_sucesso'),
    ('reparo', 'nao_sem_possibilidade'), ('reparo', 'sim_porem_sem_sucesso'), ('reparo', 'sim_porem_com_sucesso'),
]
LOG_RADIOS = [
    ('log_grupo_falha', 'SOLICITANTE 1T'), ('log_grupo_falha', 'SOLICITANTE 2T'), ('log_grupo_falha', 'SOLICITANTE 3T'),
    ('log_origem', 'Na Inspeção'), ('log_origem', 'No Container'), ('log_origem', 'Na Embalagem'),
]
LOCAIS = ['BODY SHOP', 'PAINT SHOP', 'TRIM SHOP', 'SMALL PARTS', 'FAI', 'PDI', 'WH01', 'WH180', 'PRÉDIO 11', 'DOOWON', 'RG LOG']


class _Form(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.radios, self.options, self._select = [], [], {}, None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        if tag == 'input' and attrs.get('type') == 'radio':
            self.radios.append((attrs.get('name'), attrs.get('value')))
        if tag == 'select':
            self._select = attrs.get('id')
            self.options[self._select] = []
        if tag == 'option':
            self.options[self._select].append(None)

    def handle_data(self, data):
        if self._select and self.options[self._select] and self.options[self._select][-1] is None and data.strip():
            self.options[self._select][-1] = data.strip()


def _parse(path):
    form = _Form()
    form.feed(path.read_text(encoding='utf-8'))
    return form


class FormContractTests(unittest.TestCase):
    def test_every_id_used_by_the_scripts_exists_once(self):
        for key, (template, script, _url) in PAGES.items():
            form = _parse(template)
            used = set(re.findall(r"getElementById\('([\w-]+)'\)", script.read_text(encoding='utf-8')))
            with self.subTest(page=key):
                self.assertFalse(sorted(i for i in used if i not in form.ids))
                self.assertFalse(sorted({i for i in form.ids if form.ids.count(i) > 1}))

    def test_radio_names_values_and_select_options_are_unchanged(self):
        sqe, log = _parse(PAGES['sqe'][0]), _parse(PAGES['log'][0])
        self.assertEqual(sqe.radios, SQE_RADIOS)
        self.assertEqual(log.radios, LOG_RADIOS)
        self.assertEqual(sqe.options['form-onde-encontrou'][1:], LOCAIS)
        self.assertEqual(log.options['log-form-predio'][1:], LOCAIS)
        self.assertEqual(sqe.options['form-grupo-falha'][1:], ['APARENCIA', 'MONTABILIDADE', 'FUNCIONALIDADE'])
        self.assertEqual(log.options['log-form-modo-falha'][1:],
                         ['Peça Danificada', 'Embalagem Danificada', 'Faltando Peças', 'Modelo Errado'])

    def test_evidence_click_area_is_first_rounded_box_of_each_zone(self):
        # Os scripts usam zone.querySelector('.rounded-xl') como área de clique/arraste.
        for key, (template, _script, _url) in PAGES.items():
            html = template.read_text(encoding='utf-8')
            for zone in re.findall(r'id="(?:log-)?ev-zone-[\w-]+"', html):
                block = html[html.index(zone):]
                first_rounded = block.index('rounded-xl')
                with self.subTest(page=key, zone=zone):
                    self.assertLess(first_rounded, block.index('type="file"'))


class VisualTests(unittest.TestCase):
    def test_shared_styles_and_bootstrap_icons(self):
        for key, (template, script, _url) in PAGES.items():
            html = template.read_text(encoding='utf-8')
            js = script.read_text(encoding='utf-8')
            with self.subTest(page=key):
                self.assertIn("css/reclamacoes/id_flow.css", html)
                self.assertIn('class="rid"', html)
                self.assertNotIn('material-icons', html)
                self.assertNotIn('material-icons', js)
                self.assertIn("'rid-tile'", js)
                self.assertIn("'rid-part'", js)
                self.assertIn("is-empty", js)
        self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,6}\b', STYLES))
        self.assertNotIn('hsl(var(', STYLES)

    def test_car_images_point_to_existing_files(self):
        for key, (_template, script, _url) in PAGES.items():
            block = re.search(r'CAR_IMAGE_MAP = \{(.*?)\}', script.read_text(encoding='utf-8'), re.S).group(1)
            for file_name in re.findall(r":\s*'([^']+)'", block):
                with self.subTest(page=key, file=file_name):
                    self.assertTrue((ROOT / 'static/img/cars' / file_name).is_file())
        self.assertIn('image.src = imageSrc;', PAGES['log'][1].read_text(encoding='utf-8'))


class PreviewRenderTests(unittest.TestCase):
    def test_pages_render_in_isolated_preview(self):
        client = app.test_client()
        for key, (_template, _script, url) in PAGES.items():
            response = client.get(url)
            with self.subTest(page=key):
                self.assertEqual(response.status_code, 200)
                body = response.get_data(as_text=True)
                self.assertIn('Reclamação por ID', body)
                self.assertIn('1234567 - USUÁRIO DEMONSTRATIVO', body)


if __name__ == '__main__':
    unittest.main()
