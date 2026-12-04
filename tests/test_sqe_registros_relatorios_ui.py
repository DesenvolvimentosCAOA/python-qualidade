"""SQE › Administrativo › Registros e Relatórios: nova UI sem alterar rotas, payloads nem regras."""
from scripts.preview_system_ui import app  # noqa: I001  (deve vir primeiro: bancos temporários)

import re
import unittest
from pathlib import Path

from app.routes.sqe.reclamacoes import pendencias

ROOT = Path(__file__).resolve().parents[1]
READ = lambda rel: (ROOT / rel).read_text(encoding='utf-8')  # noqa: E731
REG_HTML = READ('templates/sqe/administrativo/registros.html')
REG_JS = READ('static/js/sqe/administrativo/registros.js')
REL_HTML = READ('templates/sqe/administrativo/relatorios.html')
REL_JS = READ('static/js/sqe/administrativo/relatorios.js')
STYLES = READ('static/css/sqe/registros_relatorios.css')


def _ids_used(script):
    return set(re.findall(r"(?:getElementById|\$)\('([\w-]+)'\)", script))


class TemplateContractTests(unittest.TestCase):
    def test_every_id_used_by_scripts_exists(self):
        for script, html in ((REG_JS, REG_HTML), (REL_JS, REL_HTML)):
            missing = sorted(i for i in _ids_used(script) if f'id="{i}"' not in html)
            self.assertEqual(missing, [])

    def test_admin_only_controls_stay_server_side_gated(self):
        for element_id in ('btn-edit-record', 'btn-admin-tools-clear'):
            block = REG_HTML[:REG_HTML.index(f'id="{element_id}"')]
            self.assertGreater(block.rfind('{% if USER_PROFILE and USER_PROFILE.is_admin %}'), block.rfind('{% endif %}'))

    def test_registros_requests_unchanged(self):
        for fragment in ("url.searchParams.set('date_from'", "url.searchParams.set('colaborador'", 'JSON.stringify({ ids })',
                         '/sqe/administrativo/registros/${id}/archive', '/sqe/administrativo/registros/arquivo/${id}/delete',
                         'JSON.stringify({ fields: collectEditPayload() })', "formData.append('file'"):
            self.assertIn(fragment, REG_JS)

    def test_relatorios_requests_unchanged(self):
        for fragment in ('/sqe/administrativo/relatorios/${selectedItem.id}/xlsx', 'descricao_problema:', 'diferenca_okng:',
                         'resultado_aba:', "X-Has-Videos", 'markDownloadedUrlTemplate.replace', "source: 'pt', target: 'en'",
                         'isRegistroCancelado(selectedItem)'):
            self.assertIn(fragment, REL_JS)

    def test_no_native_dialogs_and_html_is_escaped(self):
        for script in (REG_JS, REL_JS):
            self.assertNotRegex(script, r'window\.(alert|confirm)\(|[^.\w]alert\(')
            self.assertIn('data-action="retry"', script)
        self.assertIn(".replace(/</g, '&lt;')", REL_JS)  # esc() antes não escapava HTML

    def test_detail_modal_closes_without_transition_hook(self):
        self.assertNotIn('transitionend', REG_JS)
        self.assertNotIn('class="transitions', REG_HTML)

    def test_theme_tokens_and_layout_limits(self):
        self.assertNotIn('hsl(var(', STYLES + REG_HTML + REL_HTML)
        self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,6}\b', STYLES))
        for html in (REG_HTML, REL_HTML):
            self.assertIn('css/reclamacoes/fila.css', html)  # modais limitados ao viewport e tabela com rolagem interna
            self.assertIn('aria-label="Página anterior"', html)
            self.assertNotIn('style="', html)


class PendenciaPayloadTests(unittest.TestCase):
    """O modal de pendência de Registros enviava tipo em texto livre, que o backend rejeita."""

    def test_structured_payload_is_accepted_and_free_text_is_not(self):
        entries = pendencias._normalize_pendencias_payload([{'tipo_pendencia': 'FALTA_EVIDENCIA', 'itens_pendencia': ['pecang']}])
        self.assertEqual(entries[0]['itens_pendencia'], ['pecang'])
        with self.assertRaises(ValueError):
            pendencias._normalize_pendencias_payload(None, 'Evidência', '')

    def test_registros_uses_same_types_and_items_as_backend(self):
        self.assertNotIn('tipo_pendencia: pendTipo', REG_JS)
        self.assertIn('pendencias,', REG_JS)
        for key in list(pendencias.PENDENCIA_EVIDENCE_ITEMS) + list(pendencias.PENDENCIA_FIELD_ITEMS):
            self.assertIn(f"value: '{key}'", REG_JS)
        for tipo in pendencias.PENDENCIA_TYPE_ORDER:
            self.assertIn(f"type: '{tipo}'", REG_JS)


class RenderTests(unittest.TestCase):
    def test_pages_render(self):
        client = app.test_client()
        for path, marker in (('/sqe/administrativo/registros', 'id="sqe-registros-root"'),
                             ('/sqe/administrativo/relatorios', 'id="sqe-relatorios-root"')):
            html = client.get(path).get_data(as_text=True)
            self.assertIn(marker, html)
            self.assertIn('css/sqe/registros_relatorios.css', html)


if __name__ == '__main__':
    unittest.main()
