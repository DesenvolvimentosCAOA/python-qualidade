import atexit
import shutil
import sqlite3
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from flask import Flask
from openpyxl import load_workbook

from app import db_sqlite

# Importar as rotas executa ensure_schema de alguns módulos: binds temporários antes.
_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()
if any(str(Path(path).resolve()).lower().startswith(_REAL_DB_ROOT) for path in db_sqlite._BINDS.values()):
    _TMP_DIR = Path(tempfile.mkdtemp(prefix='qapp_test_fqe_parts_'))
    for _bind in list(db_sqlite._BINDS):
        db_sqlite._BINDS[_bind] = str(_TMP_DIR / _bind / 'app.db')
    atexit.register(shutil.rmtree, _TMP_DIR, True)

from app.routes.fqe import importados  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class FqeJobPartsTest(unittest.TestCase):
    def setUp(self):
        self.uri = f'file:fqe_job_parts_{uuid4().hex}?mode=memory&cache=shared'
        self.anchor = sqlite3.connect(self.uri, uri=True)
        self.anchor.row_factory = sqlite3.Row
        job_sql = ', '.join(f'"{name}" {kind}' for name, kind in db_sqlite.FQE_JOB_COLUMNS.items())
        for table in db_sqlite.FQE_JOB_TABLES:
            self.anchor.execute(f'CREATE TABLE "{table}" ({job_sql})')
        request_sql = ', '.join(f'"{column}" TEXT' for column in importados.REQUEST_COLUMNS)
        self.anchor.execute(f'CREATE TABLE solicitacao_pecas_cbu ({request_sql})')
        self.anchor.commit()
        self.app = Flask(__name__)
        self.patchers = [
            patch.object(importados, 'get_conn', self._connect),
            patch.object(importados, 'init_fqe', return_value=None),
            patch.object(importados, '_job_access_guard', return_value=None),
        ]
        for item in self.patchers:
            item.start()
            self.addCleanup(item.stop)
        self.addCleanup(self.anchor.close)

    def _connect(self, _bind):
        connection = sqlite3.connect(self.uri, uri=True)
        connection.row_factory = sqlite3.Row
        return connection

    def _add(self, table, **payload):
        data = {'part_number': 'av-001', 'part_name': 'PARA-CHOQUE', 'qtd_carro': '1',
                'carro': 'AVATR 11', 'versao': 'CBU', 'marca': 'CHANGAN', **payload}
        with self.app.test_request_context(method='POST', json=data):
            response = importados.fqe_importados_job_cbus_add_part.__wrapped__(table)
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def _rows(self, table):
        return [dict(row) for row in self.anchor.execute(f'SELECT * FROM "{table}" ORDER BY rowid')]

    def test_new_job_tables_are_registered_with_labels(self):
        for table in ('job_fqe_avatr_cbu', 'job_fqe_c655_phev'):
            with self.subTest(table=table):
                self.assertIn(table, db_sqlite.FQE_JOB_TABLES)
                self.assertIn(table, importados.SOURCE_TABLES)
        for table in db_sqlite.FQE_JOB_TABLES:
            self.assertIn(table, importados.TABLE_LABELS)

    def test_add_part_inserts_in_job_and_rebuilds_master(self):
        status, body = self._add('job_fqe_avatr_cbu', part_name_eng='FRONT BUMPER', qtd_carro='2')
        self.assertEqual(status, 201)
        self.assertEqual(body['counts']['job_fqe_avatr_cbu'], 1)
        row = self._rows('job_fqe_avatr_cbu')[0]
        self.assertEqual(
            (row['part_number'], row['part_name'], row['part_name_eng'], row['qtd_carro'], row['carro'], row['versao'], row['marca']),
            ('AV-001', 'PARA-CHOQUE', 'FRONT BUMPER', 2, 'AVATR 11', 'CBU', 'CHANGAN'),
        )
        self.assertEqual([item['part_number'] for item in self._rows('job_fqe_master')], ['AV-001'])

    def test_duplicate_in_same_job_is_rejected_but_other_version_is_allowed(self):
        self.assertEqual(self._add('job_fqe_c655_phev')[0], 201)
        status, body = self._add('job_fqe_c655_phev', part_number=' AV-001 ')
        self.assertEqual(status, 409)
        self.assertIn('já está cadastrada', body['error'])
        self.assertEqual(self._add('job_fqe_c655_phev', versao='PHEV LV2')[0], 201)
        self.assertEqual(len(self._rows('job_fqe_c655_phev')), 2)

    def test_invalid_tables_and_payloads_are_rejected(self):
        for table in ('job_fqe_master', 'job_inexistente', 'solicitacao_pecas_cbu'):
            with self.subTest(table=table):
                self.assertEqual(self._add(table)[0], 400)
        for payload in ({'part_number': ''}, {'part_name': '  '}, {'qtd_carro': '0'}, {'qtd_carro': '1.5'},
                        {'qtd_carro': 'abc'}, {'qtd_carro': '1000'}, {'part_number': 'X' * 61}):
            with self.subTest(payload=payload):
                self.assertEqual(self._add('job_fqe_avatr_cbu', **payload)[0], 400)
        self.assertEqual(self._rows('job_fqe_avatr_cbu'), [])

    def test_add_part_requires_interact_permission(self):
        self.patchers[2].stop()
        try:
            with patch.object(importados, 'get_profile_and_permissions', return_value=({'is_admin': False}, {})):
                status, _body = self._add('job_fqe_avatr_cbu')
        finally:
            self.patchers[2].start()
        self.assertEqual(status, 403)
        self.assertEqual(self._rows('job_fqe_avatr_cbu'), [])

    def test_order_export_uses_filters_and_neutralizes_formulas(self):
        columns = list(importados.REQUEST_COLUMNS)
        base = {column: '' for column in columns}
        rows = [
            {**base, 'part_number': 'PN-1', 'part_name': '=HYPERLINK("x")', 'status_pedido': 'Recebido', 'quantidade': '2'},
            {**base, 'part_number': 'PN-2', 'part_name': 'PECA 2', 'status_pedido': 'Solicitado', 'quantidade': '1'},
        ]
        self.anchor.executemany(
            f'INSERT INTO solicitacao_pecas_cbu ({", ".join(chr(34) + c + chr(34) for c in columns)}) VALUES ({", ".join("?" for _ in columns)})',
            [[row[column] for column in columns] for row in rows],
        )
        self.anchor.commit()
        with self.app.test_request_context('/?status_pedido=Recebido'):
            response = importados.fqe_importados_controle_pedidos_export.__wrapped__()
            response.direct_passthrough = False
            payload = response.get_data()
        workbook = load_workbook(BytesIO(payload))
        self.addCleanup(workbook.close)
        values = list(workbook.active.values)
        self.assertEqual(len(values), 2)
        exported = dict(zip(values[0], values[1]))
        self.assertEqual(exported['part_number'], 'PN-1')
        self.assertEqual(exported['part_name'], '\'=HYPERLINK("x")')
        self.assertEqual(exported['quantidade'], 2)

    def test_pages_keep_ids_used_by_scripts(self):
        expectations = {
            'controle_pedidos.html': ['Exportar XLSX', "url_for('main.fqe_importados_controle_pedidos_export')", 'id="fqe-order-export"'],
            'job_cbus.html': ['id="fqe-job-add"', 'id="fqe-job-part-form"', 'data-add-part-url', 'data-job-table'],
            'consulta_pecas.html': ['id="fqe-catalog-grid"', 'data-catalog-kpi="{{ key }}"', "('total', 'Part Numbers'"],
            'solicitacoes_realizadas.html': ['id="fqe-req-table"', "('fqe-req-ordered', 'Com pedido'", 'data-request-view="vin"'],
        }
        for template, needles in expectations.items():
            source = (ROOT / 'templates' / 'fqe' / 'importados' / template).read_text(encoding='utf-8')
            for needle in needles:
                with self.subTest(template=template, needle=needle):
                    self.assertIn(needle, source)


if __name__ == '__main__':
    unittest.main()
