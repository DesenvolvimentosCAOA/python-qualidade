import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / 'templates' / 'banco_dados' / 'dados_marcas.html'


class DadosMarcasVehicleTreeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = TEMPLATE.read_text(encoding='utf-8')

    def test_vehicle_tree_keeps_status_controls(self):
        self.assertIn('process-vehicle-tree', self.source)
        self.assertIn('process-vehicle-card', self.source)
        self.assertIn('data-status-scope="carro"', self.source)
        self.assertIn('data-status-scope="versao"', self.source)

    def test_vehicle_assets_cover_current_catalog(self):
        for asset in (
            'C655.png',
            'C928.png',
            'S202.png',
            'tiggo5.png',
            'tiggo7.png',
            'tiggo8.png',
            'HR.png',
            'tucson.png',
        ):
            with self.subTest(asset=asset):
                self.assertIn(asset, self.source)

    def test_tree_has_responsive_horizontal_scroll(self):
        self.assertIn('overflow-x:auto', self.source)
        self.assertIn('@media(max-width:760px)', self.source)


if __name__ == '__main__':
    unittest.main()
