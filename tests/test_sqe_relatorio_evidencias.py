# Deve vir primeiro: o preview aponta todos os bancos (binds e caminhos fixos) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook
from PIL import Image

from app.routes.sqe.administrativo import relatorios as rel

TEMPLATE = Path(__file__).resolve().parents[1] / 'assets' / 'xlsx' / 'Template_Relatorio.xlsx'
XDR = '{http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing}'


class RelatorioEvidenciasTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='qapp_test_relatorio_'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.wb = load_workbook(TEMPLATE)
        self.ws = self.wb['QA Report']
        evidence_dir = patch.object(rel, '_report_evidence_dir', return_value=str(self.tmp))
        evidence_dir.start()
        self.addCleanup(evidence_dir.stop)

    def photo(self, name, size, orientation=None):
        image = Image.new('RGB', size, '#336699')
        kwargs = {}
        if orientation:
            exif = Image.Exif()
            exif[0x0112] = orientation
            kwargs['exif'] = exif.tobytes()
        image.save(self.tmp / name, **kwargs)
        return str(self.tmp / name)

    def test_boxes_come_from_template_cells_and_merges(self):
        boxes = {ref: rel._report_cell_box(self.ws, ref) for ref in ('C18', 'C19', 'E18', 'E19')}
        sizes = {ref: (sum(b['col_px']), sum(b['row_px'])) for ref, b in boxes.items()}
        self.assertEqual(sizes, {'C18': (248, 119), 'C19': (248, 100), 'E18': (359, 119), 'E19': (359, 211)})
        self.assertEqual((boxes['E19']['min_col'], boxes['E19']['min_row'], len(boxes['E19']['row_px'])), (5, 19, 4))

    def test_every_image_stays_inside_its_cell_area(self):
        for i in range(1, 4):
            self.photo(f'lote-{i}.jpg', (4000, 3000) if i % 2 else (3000, 4000))
        for i in range(1, 8):
            self.photo(f'evidence-{i}.jpg', (1920, 1080))
        self.photo('pecang-1.png', (900, 1200))
        placements = rel._report_collect_image_placements({'bqr': 'X', 'tipo_id': 'REPOSIÇÃO'}, self.ws)
        self.assertEqual(len(placements), 11)
        areas = {'Lote': (2, 3, 17, 17), 'Evidencia': (4, 6, 18, 21), 'Peca': (4, 6, 17, 17)}  # col/row 0-based
        for placement in placements:
            first_col, last_col, first_row, last_row = areas[placement['name'].rsplit(' ', 1)[0]]
            (fc, fco, fr, fro), (tc, tco, tr, tro) = placement['two_cell']['from'], placement['two_cell']['to']
            with self.subTest(name=placement['name']):
                self.assertTrue(first_col <= fc <= tc <= last_col and first_row <= fr <= tr <= last_row)
                self.assertTrue(min(fco, fro, tco, tro) >= 0)
                self.assertTrue((tc, tco) > (fc, fco) and (tr, tro) > (fr, fro))
                _x, _y, width, height = placement['two_cell']['abs']
                self.assertLessEqual(width, 359)
                self.assertLessEqual(height, 211)

    def test_phone_photo_is_rotated_and_reduced(self):
        path = self.photo('label-1.jpg', (4000, 3000), orientation=6)
        placement = rel._report_collect_cell_placements(self.ws, [path], 'C19', 'Etiqueta')[0]
        with Image.open(BytesIO(placement['data'])) as image:
            self.assertEqual(image.size, (1200, 1600))  # retrato, lado maior = 1600
            self.assertIn(image.getexif().get(0x0112, 1), (0, 1))
        _x, _y, width, height = placement['two_cell']['abs']
        self.assertGreater(height, width)

    def test_small_upright_photo_is_embedded_untouched(self):
        path = self.photo('pecaok-1.jpg', (800, 600))
        placement = rel._report_collect_cell_placements(self.ws, [path], 'E18', 'Peca')[0]
        self.assertEqual(placement['data'], Path(path).read_bytes())

    def test_xlsx_gets_two_cell_anchors_that_resize_with_cells(self):
        self.photo('lote-1.jpg', (1600, 1200))
        self.photo('evidence-1.png', (1200, 900))
        placements = rel._report_collect_image_placements({'bqr': 'X', 'tipo_id': 'REPOSIÇÃO'}, self.ws)
        buf = BytesIO()
        self.wb.save(buf)
        data = rel._report_inject_images_into_xlsx(buf.getvalue(), str(self.ws.path).lstrip('/'), placements)
        with zipfile.ZipFile(BytesIO(data)) as package:
            drawing = next(name for name in package.namelist() if name.startswith('xl/drawings/drawing') and name.endswith('.xml'))
            root = ET.fromstring(package.read(drawing))
            media = [name for name in package.namelist() if name.startswith('xl/media/')]
        anchors = root.findall(f'{XDR}twoCellAnchor')
        self.assertEqual(len([a for a in anchors if a.find(f'.//{XDR}pic') is not None]), 2)
        self.assertTrue(all(a.get('editAs') == 'twoCell' for a in anchors))
        self.assertGreaterEqual(len(media), 2)
        load_workbook(BytesIO(data))  # o pacote continua válido

    def test_logistica_path_keeps_one_cell_placements(self):
        path = self.photo('lote-1.jpg', (1600, 1200))
        placements = rel._report_collect_grid_placements([path], 'C13', 220, 135, 'Pack List', max_cols=2)
        self.assertIn('anchor', placements[0])
        self.assertNotIn('two_cell', placements[0])
        legacy = rel._report_collect_image_placements({'bqr': 'X', 'tipo_id': 'REPOSIÇÃO'})
        self.assertIn('anchor', legacy[0])


if __name__ == '__main__':
    unittest.main()
