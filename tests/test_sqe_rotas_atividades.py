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
_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()


def _is_real_db(path: str) -> bool:
    return str(Path(path).resolve()).lower().startswith(_REAL_DB_ROOT)


if any(_is_real_db(path) for path in db_sqlite._BINDS.values()):
    _TMP_DIR = Path(tempfile.mkdtemp(prefix='qapp_test_rotas_atv_'))
    for _bind in list(db_sqlite._BINDS):
        db_sqlite._BINDS[_bind] = str(_TMP_DIR / _bind / 'app.db')
    atexit.register(shutil.rmtree, _TMP_DIR, True)

from app.routes.sqe.registros import rotas_atividades as ra  # noqa: E402


class RotasAtividadesTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(_is_real_db(db_sqlite._BINDS['sqe']))
        self.app = Flask(__name__)
        self.app.secret_key = 'test'
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute(f'DROP TABLE IF EXISTS {db_sqlite.SQE_ROTAS_ATIVIDADES_TABLE}')
            conn.execute(f'DROP TABLE IF EXISTS {db_sqlite.SQE_ROTAS_REGISTRO_TABLE}')
            conn.commit()
        finally:
            conn.close()
        db_sqlite.init_sqe_rotas()
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.executemany(
                f'INSERT INTO {db_sqlite.SQE_ROTAS_REGISTRO_TABLE} '
                '(id_rota, part_number, part_name, modelo, descricao, predio) VALUES (?,?,?,?,?,?)',
                [
                    ('Rota-001-26', 'PN-1', 'PAINEL', 'Tiggo 7 - T1E MY-LC', 'Inspecionar painel', 'Trim'),
                    ('Rota-002-26', 'PN-2', 'GRADE', 'S202 - LV2', 'Retrabalhar grade', 'Body'),
                ],
            )
            conn.commit()
        finally:
            conn.close()
        self.now = datetime(2026, 10, 19, 8, 0, 0)
        self.user = '1234567'
        patches = [
            patch.object(ra, '_access_guard', return_value=None),
            patch.object(ra, '_current_colaborador', return_value='1234567 - FULANO'),
            patch.object(ra, 'brasilia_now', side_effect=lambda: self.now),
        ]
        self.mocks = [item.start() for item in patches]
        for item in patches:
            self.addCleanup(item.stop)

    def _call(self, view, payload=None, **kwargs):
        with self.app.test_request_context(method='POST', json=payload or {}):
            from flask import session
            session['username'] = self.user
            response = view.__wrapped__(**kwargs)
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def _start(self, route_id):
        return self._call(ra.sq_registros_lancamento_rotas_start, {'id_rota': route_id})

    def _finish(self, activity_id, **payload):
        data = {'status': 'OK', 'qtd_ok': '10', 'qtd_ng': '0', **payload}
        return self._call(ra.sq_registros_lancamento_rotas_finish, data, activity_id=activity_id)

    def _rows(self):
        conn = db_sqlite.get_conn('sqe')
        try:
            return [dict(row) for row in conn.execute(
                f'SELECT * FROM {db_sqlite.SQE_ROTAS_ATIVIDADES_TABLE} ORDER BY id'
            )]
        finally:
            conn.close()

    def test_start_copies_route_data_and_records_start(self):
        status, body = self._start('Rota-001-26')
        self.assertEqual(status, 201)
        row = self._rows()[0]
        self.assertEqual(row['id'], body['id'])
        self.assertEqual(
            {key: row[key] for key in ('id_rota', 'part_number', 'part_name', 'modelo', 'descricao', 'predio',
                                       'data', 'data_inicio', 'data_fim', 'turno', 'colaborador', 'usuario')},
            {'id_rota': 'Rota-001-26', 'part_number': 'PN-1', 'part_name': 'PAINEL',
             'modelo': 'Tiggo 7 - T1E MY-LC', 'descricao': 'Inspecionar painel', 'predio': 'Trim',
             'data': '2026-10-19', 'data_inicio': '2026-10-19 08:00:00', 'data_fim': '',
             'turno': '1o Turno', 'colaborador': '1234567 - FULANO', 'usuario': '1234567'},
        )

    def test_multiple_routes_in_parallel_but_not_the_same_route_twice(self):
        self.assertEqual(self._start('Rota-001-26')[0], 201)
        self.assertEqual(self._start('Rota-002-26')[0], 201)
        self.assertEqual(self._start('Rota-001-26')[0], 409)
        self.assertEqual(self._start('Rota-404-26')[0], 404)
        self.assertEqual(len(self._rows()), 2)

    def test_finish_records_status_quantities_and_hours(self):
        _status, body = self._start('Rota-001-26')
        self.now = datetime(2026, 10, 19, 9, 30, 0)
        status, result = self._finish(body['id'], status=' ng ', qtd_ok='7', qtd_ng='3', observacao='Riscos')
        self.assertEqual(status, 200)
        self.assertEqual(result['tempo_gasto'], 1.5)
        row = self._rows()[0]
        self.assertEqual(
            (row['data_fim'], row['status'], row['qtd_ok'], row['qtd_ng'], row['observacao'], row['tempo_gasto']),
            ('2026-10-19 09:30:00', 'NG', 7, 3, 'Riscos', 1.5),
        )
        # Encerrar de novo não altera o registro.
        self.assertEqual(self._finish(body['id'], status='OK')[0], 404)
        self.assertEqual(self._rows()[0]['status'], 'NG')
        # Encerrada, a rota pode ser iniciada novamente.
        self.assertEqual(self._start('Rota-001-26')[0], 201)

    def test_finish_validations(self):
        _status, body = self._start('Rota-001-26')
        for payload in ({'status': 'TALVEZ'}, {'status': ''}, {'qtd_ok': '-1'}, {'qtd_ok': '1.5'},
                        {'qtd_ng': ''}, {'qtd_ok': '1000001'}, {'observacao': 'x' * 2001},
                        {'status': 'NG', 'qtd_ng': '0'}, {'status': 'OK', 'qtd_ng': '1'}):
            with self.subTest(payload=payload):
                self.assertEqual(self._finish(body['id'], **payload)[0], 400)
        self.assertEqual(self._rows()[0]['data_fim'], '')

    def test_only_owner_sees_and_finishes_route(self):
        _status, body = self._start('Rota-001-26')
        self.user = '7654321'
        self.assertEqual(self._finish(body['id'])[0], 404)
        with self.app.test_request_context():
            from flask import session
            session['username'] = self.user
            data = ra.sq_registros_lancamento_rotas_data.__wrapped__().get_json()
        self.assertEqual(data['in_progress'], [])
        self.assertEqual([item['id_rota'] for item in data['routes']], ['Rota-002-26', 'Rota-001-26'])

    def test_access_guard_blocks_start(self):
        denied = (self.app.response_class('{"ok": false}', mimetype='application/json'), 403)
        self.mocks[0].return_value = denied
        self.assertEqual(self._start('Rota-001-26')[0], 403)
        self.mocks[0].assert_called_with(interact=True)
        self.assertEqual(self._rows(), [])

    def test_ok_status_accepts_zero_ng(self):
        _status, body = self._start('Rota-001-26')
        self.assertEqual(self._finish(body['id'], status='OK', qtd_ok='0', qtd_ng='0')[0], 200)

    def test_routes_open_for_four_hours_are_closed_automatically(self):
        _status, first = self._start('Rota-001-26')
        self.now = datetime(2026, 10, 19, 10, 0, 0)
        _status, second = self._start('Rota-002-26')
        # 3h59 depois do início da primeira: ainda aberta.
        self.now = datetime(2026, 10, 19, 11, 59, 0)
        with self.app.test_request_context():
            from flask import session
            session['username'] = self.user
            data = ra.sq_registros_lancamento_rotas_data.__wrapped__().get_json()
        self.assertEqual([item['id'] for item in data['in_progress']], [first['id'], second['id']])

        self.now = datetime(2026, 10, 20, 7, 30, 0)
        status, body = self._finish(first['id'])
        self.assertEqual(status, 409)
        self.assertIn('automaticamente', body['error'])
        rows = {row['id']: row for row in self._rows()}
        self.assertEqual(
            (rows[first['id']]['data_fim'], rows[first['id']]['status'], rows[first['id']]['tempo_gasto']),
            ('2026-10-19 12:00:00', ra.AUTO_CLOSE_STATUS, 4.0),
        )
        self.assertEqual(rows[first['id']]['observacao'], ra.AUTO_CLOSE_NOTE)
        # A segunda (iniciada 10:00) também passou de 4 h às 07:30 do dia seguinte.
        self.assertEqual(rows[second['id']]['data_fim'], '2026-10-19 14:00:00')
        # Repetir a varredura não altera o que já foi encerrado.
        conn = db_sqlite.get_conn('sqe')
        try:
            self.assertEqual(ra.close_expired_activities(conn, datetime(2026, 10, 21)), [])
        finally:
            conn.close()

    def test_archived_route_is_hidden_and_cannot_start(self):
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute(f"UPDATE {db_sqlite.SQE_ROTAS_REGISTRO_TABLE} SET arquivada = 1 WHERE id_rota = 'Rota-002-26'")
            conn.commit()
        finally:
            conn.close()
        status, body = self._start('Rota-002-26')
        self.assertEqual(status, 409)
        self.assertIn('arquivada', body['error'])
        with self.app.test_request_context():
            from flask import session
            session['username'] = self.user
            data = ra.sq_registros_lancamento_rotas_data.__wrapped__().get_json()
        self.assertEqual([item['id_rota'] for item in data['routes']], ['Rota-001-26'])

    def test_auto_close_threshold_is_four_hours(self):
        self.assertEqual(ra.AUTO_CLOSE_HOURS, 4)
        _status, body = self._start('Rota-001-26')
        conn = db_sqlite.get_conn('sqe')
        try:
            self.assertEqual(ra.close_expired_activities(conn, datetime(2026, 10, 19, 11, 59, 59)), [])
            closed = ra.close_expired_activities(conn, datetime(2026, 10, 19, 12, 0, 0))
            conn.commit()
        finally:
            conn.close()
        self.assertEqual([item['id'] for item in closed], [body['id']])

    def test_hours_between(self):
        self.assertEqual(ra._hours_between('2026-10-19 23:30:00', '2026-10-20 00:15:00'), 0.75)
        self.assertEqual(ra._hours_between('2026-10-19 10:00:00', '2026-10-19 09:00:00'), 0.0)


if __name__ == '__main__':
    unittest.main()
