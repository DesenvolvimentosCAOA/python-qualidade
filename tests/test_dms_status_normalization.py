import unittest
from io import BytesIO
import sqlite3
from unittest.mock import patch

from flask import Flask
from openpyxl import load_workbook

from app.dms_status import (
    DMS_AGREED_SOURCE_STATUSES,
    is_dms_agreed_status,
    normalize_dms_status,
)
from app.routes.banco_dados.registro_geral import _normalize_dms_output_row
from app.routes.banco_dados import registro_geral as registro_geral_module
from app.routes.banco_dados.tabelas import AUDIT_IDMS_TABLE
from app.routes.logistica.administrativo.lista_mestra import _resolve_reposicao_dynamic_values
from app.routes.sqe.dashboard_relatorios import _normalize_approval


class DmsStatusNormalizationTests(unittest.TestCase):
    def test_supplier_preparation_statuses_are_agreed(self):
        for status in (
            'Preparing',
            'Preparation finished',
            'Partial supplementation',
            'Total supplementation',
        ):
            with self.subTest(status=status):
                self.assertEqual(normalize_dms_status(status), 'Agreed')
                self.assertTrue(is_dms_agreed_status(status))

    def test_matching_ignores_case_and_surrounding_spaces(self):
        self.assertEqual(normalize_dms_status('  PREPARATION FINISHED  '), 'Agreed')

    def test_other_statuses_are_preserved(self):
        self.assertEqual(normalize_dms_status('Return'), 'Return')
        self.assertEqual(normalize_dms_status('Reject'), 'Reject')
        self.assertEqual(normalize_dms_status(''), '')

    def test_changan_process_statuses_are_canonical(self):
        self.assertEqual(normalize_dms_status('Completed'), 'Agreed')
        self.assertEqual(normalize_dms_status('In Progress'), 'Enviado')
        self.assertEqual(normalize_dms_status('Terminated'), 'Terminated')

    def test_alias_catalog_contains_the_four_supplier_values(self):
        self.assertEqual(len(DMS_AGREED_SOURCE_STATUSES), 4)

    def test_supplier_table_output_is_canonical_without_mutating_input(self):
        source = {'Requisition No.': 'DMS-1', 'Process result': 'Preparing'}
        normalized = _normalize_dms_output_row(source)
        self.assertEqual(normalized['Process result'], 'Agreed')
        self.assertEqual(source['Process result'], 'Preparing')

    def test_shared_master_resolver_returns_agreed(self):
        resolved = _resolve_reposicao_dynamic_values(
            'DMS-1',
            {'DMS-1': {'status_dms': 'Partial supplementation', 'feedback': 'ok'}},
        )
        self.assertEqual(resolved['status_dms'], 'Agreed')
        self.assertEqual(resolved['feedback'], 'ok')

    def test_dashboard_approval_normalization_uses_same_rule(self):
        self.assertEqual(_normalize_approval('Total supplementation'), 'Agreed')

    def test_dms_rows_search_agreed_includes_existing_aliases(self):
        with self._temporary_dms_database() as connection:
            app = Flask(__name__)
            with app.test_request_context('/rows?q=Agreed&limit=50&offset=0'), self._patched_database(connection), \
                    patch.object(registro_geral_module, '_can_read_registro_geral_table', return_value=True):
                response = registro_geral_module.bd_registro_geral_rows.__wrapped__(
                    'banco_dados', AUDIT_IDMS_TABLE
                )
                payload = response.get_json()

        self.assertEqual(payload['total'], 4)
        self.assertEqual({item['Process result'] for item in payload['items']}, {'Agreed'})

    def test_dms_export_uses_canonical_status(self):
        with self._temporary_dms_database() as connection:
            app = Flask(__name__)
            with app.test_request_context('/export'), self._patched_database(connection), patch.object(
                registro_geral_module, '_require_registro_geral_tools_json', return_value=None
            ):
                response = registro_geral_module.bd_registro_geral_export.__wrapped__(
                    'banco_dados', AUDIT_IDMS_TABLE
                )
                response.direct_passthrough = False
                workbook = load_workbook(BytesIO(response.get_data()))

        worksheet = workbook.active
        statuses = {worksheet.cell(row=row, column=2).value for row in range(2, worksheet.max_row + 1)}
        self.assertEqual(statuses, {'Agreed', 'Return'})

    class _temporary_dms_database:
        def __enter__(self):
            self.connection = sqlite3.connect(':memory:')
            self.connection.row_factory = sqlite3.Row
            self.connection.execute(
                f'CREATE TABLE "{AUDIT_IDMS_TABLE}" '
                '("Requisition No." TEXT, "Process result" TEXT)'
            )
            self.connection.executemany(
                f'INSERT INTO "{AUDIT_IDMS_TABLE}" VALUES (?, ?)',
                [
                    ('DMS-1', 'Preparing'),
                    ('DMS-2', 'Preparation finished'),
                    ('DMS-3', 'Partial supplementation'),
                    ('DMS-4', 'Total supplementation'),
                    ('DMS-5', 'Return'),
                ],
            )
            self.connection.commit()
            return self.connection

        def __exit__(self, exc_type, exc, traceback):
            self.connection.close()

    class _shared_connection:
        def __init__(self, connection):
            self._connection = connection

        def __getattr__(self, name):
            return getattr(self._connection, name)

        def close(self):
            return None

    @staticmethod
    def _patched_database(connection):
        def connect(_system_key):
            return DmsStatusNormalizationTests._shared_connection(connection)

        return patch.multiple(
            registro_geral_module,
            _validate_table=lambda _system, table: table,
            _connect_system_db=connect,
        )


if __name__ == '__main__':
    unittest.main()
