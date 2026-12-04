"""SQE › Consultas › Peças: dados de imagem corretos, payload enxuto, cache e nova interface."""
from scripts.preview_system_ui import app  # noqa: I001  (deve vir primeiro: bancos temporários)

import re
import unittest
from pathlib import Path
from unittest import mock

from app.routes.sqe.reclamacoes import pecas

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / 'templates/sqe/reclamacoes/pecas.html').read_text(encoding='utf-8')
SCRIPT = (ROOT / 'static/js/sqe/reclamacao/pecas.js').read_text(encoding='utf-8')
STYLES = (ROOT / 'static/css/sqe/consulta_pecas.css').read_text(encoding='utf-8')


class CatalogDataTests(unittest.TestCase):
    def test_image_placeholders_are_not_counted_as_images(self):
        for value in ('-', ' - ', '0', 'None', 'null', '', None, '—'):
            self.assertEqual(pecas._clean_image_url(value), '', value)
        self.assertEqual(pecas._clean_image_url(' https://x/y.jpg '), 'https://x/y.jpg')

    def test_endpoint_returns_slim_payload_with_real_image_flags(self):
        client = app.test_client()
        client.get('/sqe/consultas/pecas')  # semeia a Master fictícia (com placeholders)
        pecas._catalog_cache.update(key=None, items=None)
        response = client.get('/sqe/consultas/pecas/data')
        data = response.get_json()
        self.assertTrue(data['ok'])
        self.assertEqual(response.headers['Cache-Control'], 'private, max-age=120')
        self.assertEqual(sorted(data['items'][0]), sorted(pecas._PAYLOAD_FIELDS))
        with_image = [item for item in data['items'] if item['hasImage']]
        self.assertTrue(with_image)
        self.assertTrue(all(item['imagem_url'] not in ('-', '0', 'None', '') for item in with_image))
        self.assertTrue(all(item['imagem_url'] == '' for item in data['items'] if not item['hasImage']))
        self.assertLess(len(with_image), len(data['items']))  # placeholders deixaram de contar como imagem

    def test_nacionais_come_from_job_allotment_database(self):
        from app.routes.nacionais import banco_dados as nacionais_db
        import os
        import sqlite3
        # Mesmo arquivo usado pela página Job Allotment Nacional (no preview, redirecionado para o temporário).
        self.assertEqual(pecas._nacionais_db_path(), os.path.abspath(nacionais_db.DB_PATH))
        self.assertNotIn(os.path.abspath(r'C:\dbfiles'), pecas._nacionais_db_path())
        nacionais_db.ensure_job_nacionais_table()
        conn = sqlite3.connect(nacionais_db.DB_PATH)
        try:
            conn.execute('DELETE FROM job_nacionais')
            conn.execute('INSERT INTO job_nacionais (part_number) VALUES (?)', ('j004-5400052',))
            conn.commit()
        finally:
            conn.close()
        client = app.test_client()
        client.get('/sqe/consultas/pecas')
        pecas._catalog_cache.update(key=None, items=None)
        items = client.get('/sqe/consultas/pecas/data').get_json()['items']
        nacionais = [item['part_number'] for item in items if item['isNacional']]
        self.assertEqual(nacionais, ['J004-5400052'])
        self.assertEqual(next(i for i in items if i['part_number'] == 'J004-5400052')['brandKey'], 'nacional')

    def test_catalog_is_cached_until_database_changes(self):
        app.test_client().get('/sqe/consultas/pecas')
        pecas._catalog_cache.update(key=None, items=None)
        with mock.patch.object(pecas, '_aggregate_master_items', wraps=pecas._aggregate_master_items) as spy:
            first = pecas._catalog_items()
            second = pecas._catalog_items()
            self.assertIs(first, second)
            self.assertEqual(spy.call_count, 1)
            with mock.patch.object(pecas, '_catalog_version', return_value=('mudou',)):
                pecas._catalog_items()
            self.assertEqual(spy.call_count, 2)


class InterfaceTests(unittest.TestCase):
    def test_every_id_used_by_the_script_exists(self):
        used = set(re.findall(r"\$\('([\w-]+)'\)", SCRIPT))
        self.assertTrue(used)
        self.assertEqual(sorted(i for i in used if f'id="{i}"' not in TEMPLATE), [])

    def test_no_third_party_logos_and_theme_tokens(self):
        for host in ('wikimedia', 'logos-world', 'worldvectorlogo'):
            self.assertNotIn(host, SCRIPT)
        self.assertIn("filename='img/brands/chery.png'", TEMPLATE)
        self.assertNotIn('hsl(var(', TEMPLATE + STYLES)
        self.assertIsNone(re.search(r'#[0-9a-fA-F]{3,6}\b', STYLES))
        self.assertNotIn('<svg', TEMPLATE)

    def test_search_does_not_match_image_urls_and_folds_accents(self):
        haystack = SCRIPT[SCRIPT.index('_haystack: fold(['):SCRIPT.index(']', SCRIPT.index('_haystack: fold(['))]
        self.assertNotIn('imagem_url', haystack)
        self.assertIn(".normalize('NFD')", SCRIPT)

    def test_keyboard_and_states(self):
        self.assertIn('tabindex="0"', SCRIPT)  # linhas focáveis
        self.assertIn("event.key === 'Enter' || event.key === ' '", SCRIPT)
        self.assertIn('data-action="retry"', SCRIPT)  # estado de erro
        self.assertIn('Nenhuma peça encontrada', SCRIPT)  # estado vazio
        self.assertIn('aria-busy', TEMPLATE)
        self.assertIn('max-height: calc(100dvh', STYLES)  # modal/painel limitados à tela
        self.assertIn('.cp-table-wrap { max-width: 100%;', STYLES)  # tabela rola no contêiner


if __name__ == '__main__':
    unittest.main()
