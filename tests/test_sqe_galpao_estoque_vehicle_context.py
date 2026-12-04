from __future__ import annotations

import sqlite3
import unittest
from unittest.mock import patch
from uuid import uuid4

from flask import render_template

from app import create_app
from app.routes.sqe.galpao import estoque


class GalpaoEstoqueVehicleContextTest(unittest.TestCase):
    def setUp(self) -> None:
        token = uuid4().hex
        self.uris = {
            'sqe': f'file:galpao_sqe_{token}?mode=memory&cache=shared',
            'logistica': f'file:galpao_log_{token}?mode=memory&cache=shared',
        }
        self.anchors = {
            bind: sqlite3.connect(uri, uri=True)
            for bind, uri in self.uris.items()
        }
        for connection in self.anchors.values():
            connection.row_factory = sqlite3.Row
        self.connection_patch = patch.object(estoque, 'get_conn', self._connect)
        self.connection_patch.start()
        self._seed()

    def tearDown(self) -> None:
        self.connection_patch.stop()
        for connection in self.anchors.values():
            connection.close()

    def _connect(self, bind: str) -> sqlite3.Connection:
        connection = sqlite3.connect(self.uris[bind], uri=True)
        connection.row_factory = sqlite3.Row
        return connection

    def _seed(self) -> None:
        sqe = self.anchors['sqe']
        sqe.execute('CREATE TABLE id_ckd (bqr TEXT, modelo TEXT)')
        sqe.execute('CREATE TABLE id_ckd_arquivo (bqr TEXT, modelo TEXT)')
        sqe.execute('CREATE TABLE id_subpartes (BQR TEXT, Modelo TEXT)')
        sqe.execute('CREATE TABLE id_subpartes_arquivo (BQR TEXT, Modelo TEXT)')
        sqe.execute('CREATE TABLE bd_galpao_idmov (bqrmov TEXT, modelo TEXT)')
        sqe.execute('INSERT INTO id_ckd VALUES (?, ?)', ('CH-BQRC-1-26', 'T1E ADAS'))
        sqe.execute('INSERT INTO id_ckd_arquivo VALUES (?, ?)', ('CH-BQRC-1-26', 'MODELO ANTIGO'))
        sqe.execute('INSERT INTO id_subpartes VALUES (?, ?)', ('CG-SP-2-26', 'S202 LV4'))
        sqe.execute('INSERT INTO bd_galpao_idmov VALUES (?, ?)', ('CG-MOV-3-26', 'C928 COMUM'))
        sqe.commit()

        logistica = self.anchors['logistica']
        logistica.execute('CREATE TABLE id_logistica (bqr TEXT, modelo TEXT)')
        logistica.execute('CREATE TABLE id_logistica_arquivo (bqr TEXT, modelo TEXT)')
        logistica.execute('INSERT INTO id_logistica VALUES (?, ?)', ('CH-LQRC-4-26', 'T19 FL2'))
        logistica.commit()

    def test_collects_model_from_each_operational_source(self) -> None:
        result = estoque._build_vehicle_context_map([
            'CH-BQRC-1-26', 'CG-SP-2-26', 'CG-MOV-3-26', 'CH-LQRC-4-26',
        ])
        self.assertEqual(result['CH-BQRC-1-26'], 'T1E ADAS')
        self.assertEqual(result['CG-SP-2-26'], 'S202 LV4')
        self.assertEqual(result['CG-MOV-3-26'], 'C928 COMUM')
        self.assertEqual(result['CH-LQRC-4-26'], 'T19 FL2')

    def test_applies_model_to_stock_item(self) -> None:
        item = estoque._apply_item_status(
            {'bqr': 'CH-BQRC-1-26', 'tipo': 'REPOSICAO'},
            {},
            {},
            {'CH-BQRC-1-26': 'T1E ADAS'},
        )
        self.assertEqual(item['modelo_versao'], 'T1E ADAS')

    def test_detail_modal_is_bounded_by_the_viewport(self) -> None:
        app = create_app()
        with app.test_request_context('/sqe/galpao/estoque'):
            html = render_template(
                'sqe/galpao/estoque.html',
                system_name='sqe',
                is_admin=True,
                bi_copy_token='',
            )

        self.assertIn('estoque-detail-modal-box', html)
        self.assertIn('max-height: calc(100dvh - 2rem)', html)
        self.assertIn('estoque-detail-modal-scroll px-5 py-4', html)
        self.assertIn('overflow-y: auto', html)


if __name__ == '__main__':
    unittest.main()
