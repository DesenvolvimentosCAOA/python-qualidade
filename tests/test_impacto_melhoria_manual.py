"""Seleção manual de melhoria (Impacto Manufatura: Dados SGQ e Paradas de Linha).

Bancos temporários: listas de melhoria SQE e banco do Impacto em arquivos próprios; nunca abre dbfiles/.
"""
import scripts.preview_system_ui  # noqa: F401  (redireciona binds e caminhos *.db para pasta temporária)

import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app.routes.banco_dados import impacto_manufatura as impacto

REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()
LIST_COLUMNS = ('row_ID INTEGER PRIMARY KEY AUTOINCREMENT, BQR TEXT, [Part Number] TEXT, [Part Name] TEXT, '
                '[Status Melhoria] TEXT, BreakPoint TEXT, Observacoes TEXT, [Causa Raiz] TEXT')


class MelhoriaManualTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='qapp_test_melhoria_manual_')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.sqe_path = os.path.join(self.tmp, 'sqe.db')
        impacto_path = os.path.join(self.tmp, 'impacto.db')
        self.assertFalse(impacto_path.lower().startswith(REAL_DB_ROOT))

        def sqe_conn(bind):
            self.assertEqual(bind, 'sqe')
            conn = sqlite3.connect(self.sqe_path)
            conn.row_factory = sqlite3.Row
            return conn

        for item in (patch.object(impacto, 'get_conn', sqe_conn), patch.object(impacto, 'DB_PATH', impacto_path)):
            item.start()
            self.addCleanup(item.stop)

        conn = sqlite3.connect(self.sqe_path)
        conn.execute(f'CREATE TABLE bd_sqe_lm_melhoria ({LIST_COLUMNS})')
        conn.execute(f'CREATE TABLE bd_sqe_lm_melhoria_arquivo ({LIST_COLUMNS})')
        conn.executemany(
            'INSERT INTO bd_sqe_lm_melhoria (BQR, [Part Number], [Part Name], [Status Melhoria], BreakPoint) '
            'VALUES (?, ?, ?, ?, ?)',
            [('CH-BQRI-010-26', 'PN-A', 'PARA-CHOQUE', 'Em andamento', 'BP-10'),
             ('CH-BQRI-020-26', 'PN-B', 'FAROL', 'Concluído', 'BP-20')],
        )
        conn.execute(
            'INSERT INTO bd_sqe_lm_melhoria_arquivo (BQR, [Part Number], [Part Name], [Status Melhoria], BreakPoint) '
            "VALUES ('CH-BQRI-005-25', 'PN-C', 'GRADE', 'Concluído', 'BP-05')"
        )
        conn.commit()
        conn.close()

        self.app = Flask(__name__)
        guard = patch.object(impacto, '_guard_json', return_value=None)
        guard.start()
        self.addCleanup(guard.stop)

    def classify(self, values, **payload):
        return impacto._apply_improvement_classification(
            dict(values), {'classification': 'Melhoria', **payload},
            part_column='Part_Number', part_name_column='Part_Name', status_column='Status_Melhoria',
            current_bqr=payload.pop('current_bqr', '') if 'current_bqr' in payload else '',
        )

    def test_listing_returns_every_list_and_part_number(self):
        items = impacto._list_any_improvement_bqrs()
        self.assertEqual([item['bqr'] for item in items], ['CH-BQRI-020-26', 'CH-BQRI-010-26', 'CH-BQRI-005-25'])
        self.assertEqual({item['part_number'] for item in items}, {'PN-A', 'PN-B', 'PN-C'})
        self.assertEqual([item['bqr'] for item in impacto._list_any_improvement_bqrs('farol')], ['CH-BQRI-020-26'])
        self.assertEqual([item['bqr'] for item in impacto._list_any_improvement_bqrs('PN-C')], ['CH-BQRI-005-25'])
        self.assertEqual(len(impacto._list_any_improvement_bqrs('', limit=1)), 1)
        # Fluxo normal continua restrito ao Part Number.
        self.assertEqual([item['bqr'] for item in impacto._list_improvement_bqrs('PN-A')], ['CH-BQRI-010-26'])

    def test_endpoint_scope_all_and_part_number_flow(self):
        view = impacto.bd_impacto_improvement_bqrs.__wrapped__
        with self.app.test_request_context('/x?scope=all&q=grade'):
            payload = view().get_json()
        self.assertEqual(payload['scope'], 'all')
        self.assertEqual([item['bqr'] for item in payload['items']], ['CH-BQRI-005-25'])
        self.assertEqual(payload['limit'], impacto.MANUAL_IMPROVEMENT_LIMIT)
        with self.app.test_request_context('/x'):
            response, status = view()
        self.assertEqual(status, 400)
        with self.app.test_request_context('/x?part_number=PN-B'):
            self.assertEqual([item['bqr'] for item in view().get_json()['items']], ['CH-BQRI-020-26'])

    def test_manual_bqr_keeps_record_part_number(self):
        values = {'Part_Number': 'PN-A', 'Part_Name': 'PARA-CHOQUE', 'BQR': 'CH-BQRI-020-26'}
        _updates, error = self.classify(values)
        self.assertEqual(error, 'O BQR selecionado não corresponde ao Part Number informado.')
        updates, error = self.classify(values, manual_bqr=True)
        self.assertIsNone(error)
        self.assertEqual(
            (updates['Part_Number'], updates['Part_Name'], updates['BQR'], updates['Status_Melhoria'], updates['BP']),
            ('PN-A', 'PARA-CHOQUE', 'CH-BQRI-020-26', 'Concluído', 'BP-20'),
        )
        # Sem Part Number no registro, usa o da melhoria escolhida.
        updates, error = self.classify({'Part_Number': '', 'Part_Name': '', 'BQR': 'ch-bqri-005-25'}, manual_bqr='1')
        self.assertIsNone(error)
        self.assertEqual((updates['Part_Number'], updates['Part_Name'], updates['BQR']), ('PN-C', 'GRADE', 'CH-BQRI-005-25'))

    def test_manual_bqr_must_exist_in_lists(self):
        _updates, error = self.classify({'Part_Number': 'PN-A', 'BQR': 'CH-BQRI-999-26'}, manual_bqr=True)
        self.assertEqual(error, 'O BQR selecionado não está nas listas de melhoria.')

    def test_saved_manual_bqr_stays_valid_when_editing_other_fields(self):
        values = {'Part_Number': 'PN-A', 'BQR': 'CH-BQRI-020-26'}
        updates, error = self.classify(values, current_bqr='CH-BQRI-020-26')
        self.assertIsNone(error)
        self.assertEqual(updates['Status_Melhoria'], 'Concluído')
        # Outro BQR fora do Part Number continua exigindo a seleção manual.
        _updates, error = self.classify({'Part_Number': 'PN-A', 'BQR': 'CH-BQRI-005-25'}, current_bqr='CH-BQRI-020-26')
        self.assertEqual(error, 'O BQR selecionado não corresponde ao Part Number informado.')

    def test_master_patch_accepts_manual_bqr(self):
        impacto.ensure_impacto_tables()
        conn = sqlite3.connect(impacto.DB_PATH)
        conn.execute(
            f'INSERT INTO "{impacto.MASTER_TABLE}" ("Part Number", "Part Name", "BQR") VALUES (?, ?, ?)',
            ('PN-A', 'PARA-CHOQUE', ''),
        )
        row_id = conn.execute(f'SELECT MAX(rowid) FROM "{impacto.MASTER_TABLE}"').fetchone()[0]
        conn.commit()
        conn.close()
        view = impacto.bd_impacto_update_master.__wrapped__
        body = {'Part Number': 'PN-A', 'Part Name': 'PARA-CHOQUE', 'BQR': 'CH-BQRI-020-26',
                'Status Melhoria': '', 'BP': '', 'classification': 'melhoria'}

        def patch_master(payload):
            with self.app.test_request_context('/x', method='PATCH', json=payload):
                result = view(row_id)
            return result if isinstance(result, tuple) else (result, 200)

        response, status = patch_master(body)
        self.assertEqual(status, 400)
        response, status = patch_master({**body, 'manual_bqr': True})
        self.assertEqual(status, 200, response.get_json())
        conn = sqlite3.connect(impacto.DB_PATH)
        stored = conn.execute(
            f'SELECT "Part Number", "BQR", "Status Melhoria", "BP" FROM "{impacto.MASTER_TABLE}" WHERE rowid=?', (row_id,)
        ).fetchone()
        conn.close()
        self.assertEqual(stored, ('PN-A', 'CH-BQRI-020-26', 'Concluído', 'BP-20'))
        # Reabrir e salvar sem nova seleção manual mantém o vínculo.
        response, status = patch_master(body)
        self.assertEqual(status, 200, response.get_json())

    def test_both_pages_offer_the_manual_button(self):
        root = Path(__file__).resolve().parents[1]
        for template, js in (('impacto_dados_sgq.html', 'impacto_dados_sgq.js'),
                             ('impacto_paradas_linha.html', 'impacto_paradas_linha.js')):
            with self.subTest(template=template):
                html = (root / 'templates' / 'banco_dados' / template).read_text(encoding='utf-8')
                script = (root / 'static' / 'js' / 'banco_dados' / js).read_text(encoding='utf-8')
                self.assertIn('Selecionar Melhoria manualmente', html)
                self.assertIn("searchParams.set('scope', 'all')", script)
                self.assertIn('manual_bqr', script)


if __name__ == '__main__':
    unittest.main()
