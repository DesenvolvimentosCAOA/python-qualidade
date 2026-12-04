import atexit
import shutil
import tempfile
import unittest
from pathlib import Path

from app import db_sqlite

# Importar as rotas executa ensure_schema de alguns módulos: binds temporários antes.
_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()
if any(str(Path(path).resolve()).lower().startswith(_REAL_DB_ROOT) for path in db_sqlite._BINDS.values()):
    _TMP_DIR = Path(tempfile.mkdtemp(prefix='qapp_test_impacto_buildings_'))
    for _bind in list(db_sqlite._BINDS):
        db_sqlite._BINDS[_bind] = str(_TMP_DIR / _bind / 'app.db')
    atexit.register(shutil.rmtree, _TMP_DIR, True)

from app.routes.banco_dados import impacto_manufatura as impacto  # noqa: E402

TEMPLATE = Path(__file__).resolve().parents[1] / 'templates' / 'banco_dados' / 'impacto_dados_sgq.html'


class ResponsibleBuildingsTest(unittest.TestCase):
    def classify(self, building):
        return impacto._apply_improvement_classification(
            {}, {'classification': 'Outro Responsável', 'responsible_building': building},
            part_column='Part Number', part_name_column='Part Name', status_column='Status Melhoria',
        )

    def test_qa_and_small_are_accepted_and_saved_in_bp(self):
        for building, expected in (('QA', 'QA'), ('SMALL', 'SMALL'), (' small ', 'SMALL'), ('qa', 'QA')):
            with self.subTest(building=building):
                updates, error = self.classify(building)
                self.assertIsNone(error)
                self.assertEqual(
                    (updates['BQR'], updates['Status Melhoria'], updates['BP']),
                    ('Outro Responsável', 'Problema Processo', expected),
                )

    def test_unknown_building_is_rejected(self):
        _updates, error = self.classify('Prédio 99')
        self.assertEqual(error, 'Selecione um prédio responsável válido.')

    def test_every_backend_building_is_offered_in_the_page(self):
        source = TEMPLATE.read_text(encoding='utf-8')
        for building in impacto.MASTER_RESPONSIBLE_BUILDINGS:
            with self.subTest(building=building):
                self.assertIn(f'<option value="{building}">', source)


if __name__ == '__main__':
    unittest.main()
