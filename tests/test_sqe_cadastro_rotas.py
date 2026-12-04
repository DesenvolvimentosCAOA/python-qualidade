import atexit
import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app import db_sqlite

# Route modules may touch their binds at import time: point every bind at a
# throwaway directory before importing them, so this test never opens dbfiles/.
# The real paths are never restored in-process: other test modules may share it.
_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()


def _is_real_db(path: str) -> bool:
    return str(Path(path).resolve()).lower().startswith(_REAL_DB_ROOT)


if any(_is_real_db(path) for path in db_sqlite._BINDS.values()):
    _TMP_DIR = Path(tempfile.mkdtemp(prefix='qapp_test_rotas_'))
    for _bind in list(db_sqlite._BINDS):
        db_sqlite._BINDS[_bind] = str(_TMP_DIR / _bind / 'app.db')
    atexit.register(shutil.rmtree, _TMP_DIR, True)

from app.routes.sqe.registros import cadastro_rotas  # noqa: E402
from app.routes.sqe.registros import rotas_atividades  # noqa: E402


VERSION = {
    'table': 'job_chery_tiggo7_T1E_MY-LC', 'label': 'T1E MY-LC', 'modelo': 'Tiggo 7 - T1E MY-LC',
    'status_label': 'Produção', 'row_count': 2, 'model_label': 'Tiggo 7', 'brand': 'Chery',
}
PARTS = [
    {'part_number': 'T1E-001', 'part_name': 'PAINEL', 'predio_job': '', 'source': 'JOB'},
    {'part_number': 'NC-T1E-0001', 'part_name': 'SUPORTE NC', 'predio_job': '', 'source': 'NC'},
]


class CadastroRotasTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.assertFalse(_is_real_db(db_sqlite._BINDS['sqe']))
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute(f'DROP TABLE IF EXISTS {cadastro_rotas.TABLE_NAME}')
            conn.execute(f'DROP TABLE IF EXISTS {db_sqlite.SQE_ROTAS_ATIVIDADES_TABLE}')
            conn.commit()
        finally:
            conn.close()
        db_sqlite.init_sqe_rotas()
        patches = [
            patch.object(cadastro_rotas, '_access_guard', return_value=None),
            patch.object(cadastro_rotas, '_version_entry',
                         side_effect=lambda table: dict(VERSION) if table == VERSION['table'] else None),
            patch.object(cadastro_rotas, '_version_parts', return_value=[dict(item) for item in PARTS]),
            patch.object(cadastro_rotas, 'brasilia_now', return_value=datetime(2026, 10, 19, 9, 0)),
            patch.object(cadastro_rotas, '_permissions', return_value={'can_manage': True, 'is_admin': True}),
            patch.object(cadastro_rotas, '_current_colaborador', return_value='1234567 - FULANO'),
            patch.object(rotas_atividades, 'brasilia_now', return_value=datetime(2026, 10, 19, 9, 0)),
        ]
        self.mocks = [item.start() for item in patches]
        for item in patches:
            self.addCleanup(item.stop)

    def _post(self, payload):
        with self.app.test_request_context(method='POST', json=payload):
            response = cadastro_rotas.sq_registros_cadastro_rotas_create.__wrapped__()
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def _put(self, route_id, payload):
        with self.app.test_request_context(method='PUT', json=payload):
            response = cadastro_rotas.sq_registros_cadastro_rotas_update.__wrapped__(route_id)
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def _rows(self):
        conn = db_sqlite.get_conn('sqe')
        try:
            return [dict(row) for row in conn.execute(
                f'SELECT * FROM {cadastro_rotas.TABLE_NAME} ORDER BY id_rota'
            )]
        finally:
            conn.close()

    def _valid(self, **extra):
        return {'tabela': VERSION['table'], 'part_number': 'T1E-001',
                'descricao': 'Inspeção visual', 'predio': 'Body', **extra}

    def test_create_generates_sequential_ids_and_uses_catalog_values(self):
        status, body = self._post(self._valid(part_name='FORJADO', modelo='FORJADO'))
        self.assertEqual((status, body['id_rota']), (201, 'Rota-001-26'))
        status, body = self._post(self._valid(part_number=' nc-t1e-0001 ', predio='  predio 180 '))
        self.assertEqual((status, body['id_rota']), (201, 'Rota-002-26'))

        rows = self._rows()
        self.assertEqual(rows[0], {
            'id_rota': 'Rota-001-26', 'part_number': 'T1E-001', 'part_name': 'PAINEL',
            'modelo': 'Tiggo 7 - T1E MY-LC', 'descricao': 'Inspeção visual', 'predio': 'Body',
            'arquivada': 0, 'arquivada_em': None, 'arquivada_por': None,
        })
        self.assertEqual((rows[1]['part_number'], rows[1]['predio']), ('NC-T1E-0001', 'Predio 180'))

    def test_sequence_restarts_per_year(self):
        self._post(self._valid())
        self.mocks[3].return_value = datetime(2027, 1, 2, 8, 0)
        status, body = self._post(self._valid())
        self.assertEqual((status, body['id_rota']), (201, 'Rota-001-27'))

    def test_invalid_payloads_are_rejected_without_writing(self):
        cases = [
            self._valid(tabela='Master'),
            self._valid(part_number='OUTRO-PN'),
            self._valid(predio='Predio 99'),
            self._valid(descricao='   '),
            self._valid(descricao='x' * (cadastro_rotas.DESCRIPTION_MAX_LENGTH + 1)),
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                status, body = self._post(payload)
                self.assertEqual(status, 400)
                self.assertFalse(body['ok'])
        self.assertEqual(self._rows(), [])

    def test_update_changes_only_description_and_building(self):
        self._post(self._valid())
        status, _body = self._put('Rota-001-26', {'descricao': 'Nova', 'predio': 'fai', 'part_number': 'X'})
        self.assertEqual(status, 200)
        row = self._rows()[0]
        self.assertEqual((row['descricao'], row['predio'], row['part_number']), ('Nova', 'FAI', 'T1E-001'))
        status, _body = self._put('Rota-404-26', {'descricao': 'Nova', 'predio': 'FAI'})
        self.assertEqual(status, 404)

    def _call(self, view, method='POST', payload=None, query=None, **kwargs):
        with self.app.test_request_context(method=method, json=payload or {}, query_string=query):
            response = view.__wrapped__(**kwargs)
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def _insert_activity(self, id_rota, data='2026-10-19', data_inicio='2026-10-19 08:00:00',
                         data_fim='2026-10-19 08:30:00'):
        conn = db_sqlite.get_conn('sqe')
        try:
            cursor = conn.execute(
                f"""INSERT INTO {db_sqlite.SQE_ROTAS_ATIVIDADES_TABLE}
                    (id_rota, data, data_inicio, data_fim, status, qtd_ok, qtd_ng, colaborador, usuario, tempo_gasto)
                    VALUES (?, ?, ?, ?, ?, 5, 0, 'FULANO', '1234567', 0.5)""",
                (id_rota, data, data_inicio, data_fim, 'OK' if data_fim else ''),
            )
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def test_archive_and_restore_route(self):
        self._post(self._valid())
        status, _body = self._call(cadastro_rotas.sq_registros_cadastro_rotas_archive,
                                   payload={'arquivar': True}, route_id='Rota-001-26')
        self.assertEqual(status, 200)
        row = self._rows()[0]
        self.assertEqual((row['arquivada'], row['arquivada_em'], row['arquivada_por']),
                         (1, '2026-10-19 09:00:00', '1234567 - FULANO'))
        status, _body = self._call(cadastro_rotas.sq_registros_cadastro_rotas_archive,
                                   payload={'arquivar': False}, route_id='Rota-001-26')
        self.assertEqual(status, 200)
        self.assertEqual(self._rows()[0]['arquivada'], 0)
        status, _body = self._call(cadastro_rotas.sq_registros_cadastro_rotas_archive,
                                   payload={'arquivar': True}, route_id='Rota-404-26')
        self.assertEqual(status, 404)

    def test_delete_route_keeps_history_and_does_not_reuse_id(self):
        self._post(self._valid())
        self._post(self._valid())
        activity_id = self._insert_activity('Rota-002-26')
        status, _body = self._call(cadastro_rotas.sq_registros_cadastro_rotas_delete,
                                   method='DELETE', route_id='Rota-002-26')
        self.assertEqual(status, 200)
        self.assertEqual([row['id_rota'] for row in self._rows()], ['Rota-001-26'])
        _status, body = self._post(self._valid())
        self.assertEqual(body['id_rota'], 'Rota-003-26')
        conn = db_sqlite.get_conn('sqe')
        try:
            ids = [row[0] for row in conn.execute(f'SELECT id FROM {db_sqlite.SQE_ROTAS_ATIVIDADES_TABLE}')]
        finally:
            conn.close()
        self.assertEqual(ids, [activity_id])

    def test_route_management_requires_interact(self):
        self._post(self._valid())
        denied = (self.app.response_class('{"ok": false}', mimetype='application/json'), 403)
        self.mocks[0].return_value = denied
        for view in (cadastro_rotas.sq_registros_cadastro_rotas_archive, cadastro_rotas.sq_registros_cadastro_rotas_delete):
            with self.subTest(view=view.__name__):
                self.assertEqual(self._call(view, route_id='Rota-001-26')[0], 403)
                self.mocks[0].assert_called_with(interact=True)
        self.assertEqual(self._rows()[0]['arquivada'], 0)

    def test_access_guard_blocks_writes(self):
        denied = (self.app.response_class('{"ok": false}', mimetype='application/json'), 403)
        self.mocks[0].return_value = denied
        status, _body = self._post(self._valid())
        self.assertEqual(status, 403)
        self.mocks[0].assert_called_with(interact=True)


class CadastroRotasHelpersTest(unittest.TestCase):
    def test_modelo_label(self):
        self.assertEqual(cadastro_rotas._modelo_label('Tiggo 7', 'T1E MY-LC'), 'Tiggo 7 - T1E MY-LC')
        self.assertEqual(cadastro_rotas._modelo_label('S202', 'S202 LV2'), 'S202 - LV2')
        self.assertEqual(cadastro_rotas._modelo_label('HR', ''), 'HR')

    def test_table_parts(self):
        self.assertEqual(
            cadastro_rotas._table_parts('job_chery_tiggo7_T1E_MY-LC'),
            ('chery', 'tiggo7', 'T1E_MY-LC'),
        )
        self.assertEqual(cadastro_rotas._table_parts('Master'), ('', '', ''))

    def test_version_parts_only_reads_allowed_tables(self):
        with patch.object(cadastro_rotas, 'list_version_tables', return_value=['job_chery_tiggo7_T1E_ADAS']), \
                patch.object(cadastro_rotas, 'get_conn') as get_conn:
            self.assertEqual(cadastro_rotas._version_parts('Master'), [])
            get_conn.assert_not_called()


if __name__ == '__main__':
    unittest.main()
