import sqlite3
import unittest
from uuid import uuid4
from unittest.mock import patch

from flask import Flask
from app.routes.sqe.administrativo import lista_mestra as sqe
from app.routes.logistica.administrativo import lista_mestra as shared


CASES = {
    'Pago por Email': 'Agreed',
    'Rejeitado mas Reposto': 'Agreed',
    'Reparado': 'Reparado',
    'Retorno PRD': 'PRD',
    'Sem Lote': 'Erro IDMS',
    'PN N\u00e3o Cadastrado': 'Erro IDMS',
}


class ManualDmsTest(unittest.TestCase):
    def test_manual_values_override_supplier_lookup_and_ignore_case_spaces(self):
        for value, expected in CASES.items():
            for variant in (value, '  ' + value.upper().replace(' ', '   ') + '  '):
                with self.subTest(value=variant), patch.object(shared, '_lookup_audit_map', side_effect=AssertionError('Manual values must not query supplier')):
                    resolved = shared._resolve_reposicao_dynamic_values(variant)
                    self.assertEqual(resolved, {'status_dms': expected, 'feedback': ''})
                    self.assertEqual(shared._resolve_reposicao_dynamic_values(variant, {variant.strip(): {'status_dms': 'Reject'}})['status_dms'], expected)

    def test_preview_and_table_use_same_manual_rules(self):
        app = Flask(__name__)
        for value, expected in CASES.items():
            with self.subTest(value=value), app.test_request_context('/preview', query_string={'dms': value}):
                response = sqe.sq_lista_mestra_reposicao_dms_preview.__wrapped__()
                self.assertEqual(response.get_json()['status_dms'], expected)
            with patch.object(sqe, '_lookup_audit_map', return_value={}):
                items = sqe._apply_reposicao_dynamic_fields([{'dms': value}])
                self.assertEqual(items[0]['status_dms'], expected)

    def test_existing_cancelled_pending_and_supplier_rules_are_preserved(self):
        self.assertEqual(shared._resolve_reposicao_dynamic_values('Cancelado')['status_dms'], 'CANCELADO')
        self.assertEqual(shared._resolve_reposicao_dynamic_values('')['status_dms'], shared._default_pending_status('reposicao'))
        self.assertEqual(shared._resolve_reposicao_dynamic_values('DMS-1', {})['status_dms'], 'ENVIADO')
        result = shared._resolve_reposicao_dynamic_values('DMS-1', {'DMS-1': {'status_dms': 'Completed', 'feedback': 'supplier opinion'}})
        self.assertEqual(result, {'status_dms': 'Agreed', 'feedback': 'supplier opinion'})

    def test_saving_dms_persists_derived_status_for_existing_row(self):
        uri = f'file:manual-dms-{uuid4().hex}?mode=memory&cache=shared'
        anchor = sqlite3.connect(uri, uri=True)
        self.addCleanup(anchor.close)
        anchor.row_factory = sqlite3.Row
        sqe._ensure_master_table_on_cursor(anchor.cursor(), 'reposicao')
        anchor.execute('INSERT INTO bd_sqe_lm_reposicao ("Marca", "BQR", "DMS", "Status DMS") VALUES (?, ?, ?, ?)',
                       ('Chery', 'TEST-BQR', 'DMS-OLD', 'ENVIADO'))
        anchor.commit()

        def connection():
            conn = sqlite3.connect(uri, uri=True)
            conn.row_factory = sqlite3.Row
            return conn

        for value, expected in CASES.items():
            with self.subTest(value=value), patch.object(sqe, '_get_conn', side_effect=connection), \
                    patch.object(sqe, 'get_profile_and_permissions', return_value=({'is_admin': False}, {})), \
                    patch.object(sqe, '_editable_keys_for_request', return_value={'dms'}), \
                    patch.object(sqe, '_list_master_rows', return_value=[{'row_id': 1}]):
                sqe._save_master_row('reposicao', {'row_id': 1, 'marca': 'Chery', 'dms': value, 'status_dms': 'FORGED'})
                row = anchor.execute('SELECT "DMS", "Status DMS", "BQR" FROM bd_sqe_lm_reposicao WHERE row_ID=1').fetchone()
                self.assertEqual(tuple(row), (value, expected, 'TEST-BQR'))


if __name__ == '__main__':
    unittest.main()
