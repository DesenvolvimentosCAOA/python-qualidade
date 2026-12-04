# Deve vir primeiro: o preview aponta todos os bancos (binds e caminhos fixos) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import unittest
from io import BytesIO
from pathlib import Path

from openpyxl import load_workbook

from app import db_sqlite, nav
from app.routes.sqe import subpartes

ROOT = Path(__file__).resolve().parents[1]
_REAL_DB_ROOT = str((ROOT / 'dbfiles').resolve()).lower()

CATALOGO = [
    ('T1E-001', 'PAINEL', 'T1E-001-1', 'Clip do painel', 'Tiggo 7', 'Chery'),
    ('T1E-001', 'PAINEL', 'T1E-001-2', 'Moldura', 'Tiggo 7', 'Chery'),
    ('T1E-002', 'FAROL', 'T1E-002-1', 'Lente', 'Tiggo 7 PHEV', 'Chery'),
    ('S2-010', 'PARA-CHOQUE', 'S2-010-1', '=HYPERLINK("x")', 'S202', 'Changan'),
]
ESTOQUE = [
    ('T1E-001', 'PAINEL', 'T1E-001-1', 'Clip do painel', 'Tiggo 7', 'Chery', 5, 'A-01', '2026-10-01 08:00:00'),
    ('T1E-001', 'PAINEL', 'T1E-001-1', 'Clip do painel', 'Tiggo 7', 'Chery', 3, 'B-02', '2026-10-20 14:30:00'),
    ('T1E-002', 'FAROL', 'T1E-002-1', 'Lente', 'Tiggo 7 PHEV', 'Chery', 0, 'C-03', '2026-09-01 10:00:00'),
    ('S2-010', 'PARA-CHOQUE', 'S2-010-1', '=HYPERLINK("x")', 'S202', 'Changan', 10, '+C-09', '2026-10-25 09:15:00'),
]


class SubpartesPaginasTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS['sqe']).resolve()).lower().startswith(_REAL_DB_ROOT))
        subpartes.ensure_bd_subpartes_tables()
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute(f'DELETE FROM {subpartes.TABELA_SUBPARTES}')
            conn.execute(f'DELETE FROM {subpartes.TABELA_SUBPARTES_ESTOQUE}')
            conn.executemany(
                f'INSERT INTO {subpartes.TABELA_SUBPARTES} (part_number, part_name, sub_number, sub_name, modelo, marca) '
                'VALUES (?,?,?,?,?,?)', CATALOGO)
            conn.executemany(
                f'INSERT INTO {subpartes.TABELA_SUBPARTES_ESTOQUE} (part_number, part_name, sub_number, sub_name, modelo, '
                'marca, qtd, endereco, data_entrada) VALUES (?,?,?,?,?,?,?,?,?)', ESTOQUE)
            conn.commit()
        finally:
            conn.close()

    def _json(self, view, query):
        with _preview_app.test_request_context(query):
            return view.__wrapped__().get_json()

    def test_estoque_groups_addresses_and_summarizes(self):
        body = self._json(subpartes.sq_subpartes_estoque_data, '/?per_page=10')
        self.assertTrue(body['ok'])
        by_sub = {item['sub_number']: item for item in body['items']}
        self.assertEqual(set(by_sub), {'T1E-001-1', 'S2-010-1'})  # endereço com saldo 0 não entra
        clip = by_sub['T1E-001-1']
        self.assertEqual(clip['qtd_total'], 8)
        self.assertEqual([e['endereco'] for e in clip['enderecos']], ['A-01', 'B-02'])
        self.assertEqual(clip['ultima_entrada'], '2026-10-20 14:30:00')
        self.assertEqual(body['summary'], {'itens': 2, 'pecas': 18, 'enderecos': 3})
        self.assertEqual(body['facets']['marcas'], ['Changan', 'Chery'])

    def test_estoque_filters_marca_modelo_and_sort(self):
        body = self._json(subpartes.sq_subpartes_estoque_data, '/?marca=chery&modelo=Tiggo%207')
        self.assertEqual([item['sub_number'] for item in body['items']], ['T1E-001-1'])
        self.assertEqual(body['facets']['modelos'], ['Tiggo 7'])
        body = self._json(subpartes.sq_subpartes_estoque_data, '/?sort=qtd_desc')
        self.assertEqual([item['sub_number'] for item in body['items']], ['S2-010-1', 'T1E-001-1'])
        body = self._json(subpartes.sq_subpartes_estoque_data, '/?sort=invalido;DROP')
        self.assertTrue(body['ok'])

    def test_estoque_export_full_filtered_selection(self):
        with _preview_app.test_request_context('/?marca=Changan'):
            response = subpartes.sq_subpartes_estoque_exportar.__wrapped__()
            response.direct_passthrough = False
            wb = load_workbook(BytesIO(response.get_data()))
        detail = list(wb['Estoque por endereço'].iter_rows(values_only=True))
        self.assertEqual(len(detail), 2)
        self.assertEqual(detail[1][5], "'=HYPERLINK(\"x\")")  # texto não vira fórmula
        self.assertEqual(detail[1][6], "'+C-09")
        self.assertEqual(detail[1][8].strftime('%d/%m/%Y %H:%M'), '25/10/2026 09:15')
        summary = list(wb['Saldo por sub-parte'].iter_rows(values_only=True))
        self.assertEqual(summary[1][6], 10)

    def test_estoque_export_uses_estoque_page_access(self):
        self.assertEqual(nav.ENDPOINT_ACCESS['main.sq_subpartes_estoque_exportar'],
                         nav.ENDPOINT_ACCESS['main.sq_subpartes_estoque'])

    def test_subcomponentes_stock_facets_and_exact_filters(self):
        body = self._json(subpartes.sq_subpartes_subcomponentes_data, '/?part_number=t1e-001')
        self.assertEqual([item['sub_number'] for item in body['items']], ['T1E-001-1', 'T1E-001-2'])
        self.assertEqual([item['qtd_estoque'] for item in body['items']], [8, 0])
        body = self._json(subpartes.sq_subpartes_subcomponentes_data, '/?modelo=Tiggo%207&modelo_exato=1')
        self.assertEqual(body['total'], 2)
        body = self._json(subpartes.sq_subpartes_subcomponentes_data, '/?modelo=Tiggo%207')
        self.assertEqual(body['total'], 3)  # busca parcial legada continua valendo
        body = self._json(subpartes.sq_subpartes_subcomponentes_data, '/?marca=Chery')
        self.assertEqual(body['facets'], {'marcas': ['Changan', 'Chery'], 'modelos': ['Tiggo 7', 'Tiggo 7 PHEV']})


if __name__ == '__main__':
    unittest.main()
