import atexit
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app import db_sqlite

# Importar as rotas executa ensure_schema de alguns módulos: binds temporários antes.
_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()
if any(str(Path(path).resolve()).lower().startswith(_REAL_DB_ROOT) for path in db_sqlite._BINDS.values()):
    _TMP_DIR = Path(tempfile.mkdtemp(prefix='qapp_test_mapa_'))
    for _bind in list(db_sqlite._BINDS):
        db_sqlite._BINDS[_bind] = str(_TMP_DIR / _bind / 'app.db')
    atexit.register(shutil.rmtree, _TMP_DIR, True)

from app.routes import testes_dev_mapa as mapa  # noqa: E402

TEMPLATE = Path(__file__).resolve().parents[1] / 'templates' / 'testes_dev' / 'mapa_caoa.html'
SCRIPT = Path(__file__).resolve().parents[1] / 'static' / 'js' / 'testes_dev' / 'mapa_caoa.js'


class MapaCaoaTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS[mapa.BIND]).resolve()).lower().startswith(_REAL_DB_ROOT))
        conn = db_sqlite.get_conn(mapa.BIND)
        try:
            conn.execute(f'DROP TABLE IF EXISTS {mapa.TABLE_NAME}')
            conn.execute(f'DROP TABLE IF EXISTS {mapa.META_TABLE}')
            conn.commit()
        finally:
            conn.close()
        self.app = Flask(__name__)
        self.permissions = {'can_edit': True, 'is_admin': False}
        patches = [
            patch.object(mapa, '_permissions', side_effect=lambda: dict(self.permissions)),
            patch.object(mapa, '_current_colaborador', return_value='1234567 - FULANO'),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def _call(self, view, method='GET', payload=None, **kwargs):
        with self.app.test_request_context(method=method, json=payload):
            response = view.__wrapped__(**kwargs)
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def _list(self):
        return self._call(mapa.testes_dev_mapa_caoa_list)[1]['elementos']

    def test_base_drawing_has_no_map_service_dependency(self):
        base = mapa.load_base()
        self.assertEqual(len(base['viewbox']), 4)
        self.assertGreater(len(base['elementos']), 40)
        self.assertTrue(base['limite'] and base['vias'])
        for source in (TEMPLATE.read_text(encoding='utf-8'), SCRIPT.read_text(encoding='utf-8')):
            for forbidden in ('leaflet', 'arcgisonline', 'tile.openstreetmap', 'unpkg.com', 'geoman', 'googleapis'):
                self.assertNotIn(forbidden, source.lower())

    def test_base_is_seeded_once_and_not_reseeded_after_deleting(self):
        elements = self._list()
        self.assertEqual(len(elements), len(mapa.load_base()['elementos']))
        self.assertEqual(elements and elements[0]['geometria']['type'], 'Polygon')
        first = next(item for item in elements if item['codigo'] == 'P01')
        self.assertEqual(self._call(mapa.testes_dev_mapa_caoa_delete, 'DELETE', element_id=first['id'])[0], 200)
        self.assertEqual(len(self._list()), len(elements) - 1)

    def test_create_update_and_validate_elements(self):
        self._list()
        payload = {'codigo': 'gp-01', 'nome': 'Guarita principal', 'categoria': 'portaria', 'cor': '#F59E0B',
                   'descricao': '', 'geometria': {'type': 'Point', 'coordinates': [10.04, -20.06]}}
        status, body = self._call(mapa.testes_dev_mapa_caoa_create, 'POST', payload)
        self.assertEqual(status, 201)
        created = body['elemento']
        self.assertEqual((created['codigo'], created['categoria'], created['cor']), ('GP-01', 'Portaria', '#f59e0b'))
        self.assertEqual(created['geometria'], {'type': 'Point', 'coordinates': [10.0, -20.1]})

        square = [[0, 0], [30, 0], [30, 30], [0, 30], [0, 0]]
        status, body = self._call(mapa.testes_dev_mapa_caoa_update, 'PUT',
                                  {'nome': 'Guarita', 'geometria': {'type': 'Polygon', 'coordinates': square}},
                                  element_id=created['id'])
        self.assertEqual(status, 200)
        self.assertEqual(body['elemento']['nome'], 'Guarita')
        self.assertEqual(len(body['elemento']['geometria']['coordinates']), 4)

        invalid = [
            {**payload, 'nome': ''},
            {**payload, 'categoria': 'Inexistente'},
            {**payload, 'cor': 'red'},
            {**payload, 'geometria': {'type': 'Polygon', 'coordinates': [[0, 0], [1, 1]]}},
            {**payload, 'geometria': {'type': 'Point', 'coordinates': [99999, 0]}},
            {**payload, 'geometria': {'type': 'LineString', 'coordinates': [[0, 0], [1, 1]]}},
            {**payload, 'geometria': {'type': 'Point', 'coordinates': ['x', 0]}},
        ]
        for item in invalid:
            with self.subTest(payload=item):
                self.assertEqual(self._call(mapa.testes_dev_mapa_caoa_create, 'POST', item)[0], 400)
        self.assertEqual(self._call(mapa.testes_dev_mapa_caoa_update, 'PUT', {'nome': 'X'}, element_id=999999)[0], 404)

    def test_permissions(self):
        self._list()
        self.permissions = {'can_edit': False, 'is_admin': False}
        payload = {'nome': 'X', 'categoria': 'Ponto', 'cor': '#e11d48', 'geometria': {'type': 'Point', 'coordinates': [0, 0]}}
        self.assertEqual(self._call(mapa.testes_dev_mapa_caoa_create, 'POST', payload)[0], 403)
        self.assertEqual(self._call(mapa.testes_dev_mapa_caoa_delete, 'DELETE', element_id=1)[0], 403)
        self.permissions = {'can_edit': True, 'is_admin': False}
        self.assertEqual(self._call(mapa.testes_dev_mapa_caoa_reset, 'POST')[0], 403)

    def test_admin_reset_restores_base(self):
        elements = self._list()
        self._call(mapa.testes_dev_mapa_caoa_delete, 'DELETE', element_id=elements[0]['id'])
        self.permissions = {'can_edit': True, 'is_admin': True}
        status, body = self._call(mapa.testes_dev_mapa_caoa_reset, 'POST')
        self.assertEqual(status, 200)
        self.assertEqual(body['total'], len(mapa.load_base()['elementos']))
        self.assertEqual(len(self._list()), len(mapa.load_base()['elementos']))

    def test_base_file_is_valid_json_with_codes(self):
        base = json.loads(mapa.BASE_FILE.read_text(encoding='utf-8'))
        codes = [item['codigo'] for item in base['elementos']]
        self.assertEqual(len(codes), len(set(codes)))
        for item in base['elementos']:
            self.assertIn(item['categoria'], mapa.CATEGORIES)
            self.assertGreaterEqual(len(item['pts']), 3)

    def test_base_keeps_edited_layout_with_body_shop_merged(self):
        codes = {item['codigo'] for item in mapa.load_base()['elementos']}
        self.assertTrue({'BODY', 'WH01', 'WH180', 'PAINT', 'TRIM', 'FAI', 'REF1', 'P90', 'P80'} <= codes)
        self.assertFalse(codes & {'P23', 'P28', 'P30', 'P40'})
        elements = {item['codigo']: item for item in self._list()}
        self.assertEqual((elements['BODY']['nome'], elements['BODY']['categoria']), ('Body Shop', 'Prédio'))
        self.assertEqual(elements['P90']['cor'], '#ffea00')


if __name__ == '__main__':
    unittest.main()
