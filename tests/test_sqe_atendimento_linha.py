import atexit
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from flask import Flask, jsonify

from app import db_sqlite

# Importar as rotas executa ensure_schema de alguns módulos: binds temporários antes.
_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()
if any(str(Path(path).resolve()).lower().startswith(_REAL_DB_ROOT) for path in db_sqlite._BINDS.values()):
    _TMP_DIR = Path(tempfile.mkdtemp(prefix='qapp_test_atendimento_'))
    for _bind in list(db_sqlite._BINDS):
        db_sqlite._BINDS[_bind] = str(_TMP_DIR / _bind / 'app.db')
    atexit.register(shutil.rmtree, _TMP_DIR, True)

from app.nav import ENDPOINT_ACCESS  # noqa: E402
from app.routes.sqe.registros import atendimento_linha as al  # noqa: E402

TABLE = db_sqlite.SQE_ATENDIMENTO_LINHA_TABLE
VALID = {'predio': 'Body Shop', 'nome_solicitante': 'Supervisor Linha 2', 'peca_inspecionada': 'PN-123 PARA-CHOQUE',
         'resultado_inspecao': 'Problema Fornecedor', 'tempo_gasto_min': '15'}


class AtendimentoLinhaTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS['sqe']).resolve()).lower().startswith(_REAL_DB_ROOT))
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute(f'DROP TABLE IF EXISTS {TABLE}')
            conn.commit()
        finally:
            conn.close()
        self.app = Flask(__name__)
        self.app.secret_key = 'test'
        self.allowed = True
        self.now = datetime(2026, 10, 22, 9, 30, 0)
        patches = [
            patch.object(al, '_guard', side_effect=lambda *_a, **_k: None if self.allowed else (jsonify(ok=False), 403)),
            patch.object(al, '_current_colaborador', return_value='1234567 - FULANO DE TAL'),
            patch.object(al, 'brasilia_now', side_effect=lambda: self.now),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def _call(self, view, method='GET', payload=None, query='', user='1234567'):
        with self.app.test_request_context(f'/x{query}', method=method, json=payload):
            from flask import session
            if user:
                session['username'] = user
            response = view.__wrapped__()
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def _create(self, **changes):
        return self._call(al.sq_registros_atendimento_linha_create, 'POST', {**VALID, **changes})

    def test_create_stamps_collaborator_and_date_on_server(self):
        status, body = self._create(colaborador='FORJADO', data='2020-01-01 00:00:00', predio='body shop', tempo_gasto_min='12,5')
        self.assertEqual(status, 201)
        conn = db_sqlite.get_conn('sqe')
        try:
            row = dict(conn.execute(f'SELECT * FROM {TABLE}').fetchone())
        finally:
            conn.close()
        self.assertEqual(row['colaborador'], '1234567 - FULANO DE TAL')
        self.assertEqual(row['data'], '2026-10-22 09:30:00')
        self.assertEqual((row['predio'], row['tempo_gasto_min'], row['usuario']), ('Body Shop', 12.5, '1234567'))
        self.assertEqual(body['item']['data_display'], '22/10/2026 09:30')
        self.assertNotIn('usuario', body['item'])

    def test_invalid_payloads_are_rejected(self):
        cases = [
            {'predio': 'Predio 01'}, {'predio': ''}, {'resultado_inspecao': 'OK'},
            {'nome_solicitante': '  '}, {'peca_inspecionada': ''}, {'peca_inspecionada': 'x' * 201},
            {'tempo_gasto_min': '0'}, {'tempo_gasto_min': '-5'}, {'tempo_gasto_min': 'abc'},
            {'tempo_gasto_min': '1441'}, {'tempo_gasto_min': 'nan'}, {'tempo_gasto_min': None},
        ]
        for change in cases:
            with self.subTest(change=change):
                self.assertEqual(self._create(**change)[0], 400)

    def test_all_buildings_and_results_are_accepted(self):
        for predio in al.PREDIOS:
            self.now += timedelta(minutes=1)  # respeita o intervalo mínimo entre lançamentos
            self.assertEqual(self._create(predio=predio)[0], 201)
        for resultado in al.RESULTADOS:
            self.now += timedelta(minutes=1)
            self.assertEqual(self._create(resultado_inspecao=resultado.upper(), peca_inspecionada=f'PECA {resultado}')[0], 201)
        self.assertEqual(
            al.PREDIOS, ('Body Shop', 'Paint Shop', 'Trim Shop', 'Small Parts', 'Predio 11', 'WH01', 'WH180', 'FAI', 'PDI', 'DOOWON'))
        self.assertEqual(al.RESULTADOS, ('Problema Fornecedor', 'Problema Processo', 'Improcedente', 'Alarme Falso'))

    def test_permission_and_session_are_required(self):
        self.allowed = False
        self.assertEqual(self._create()[0], 403)
        self.assertEqual(self._call(al.sq_registros_atendimento_linha_historico_data)[0], 403)
        self.allowed = True
        self.assertEqual(self._call(al.sq_registros_atendimento_linha_create, 'POST', VALID, user='')[0], 401)

    def test_form_data_returns_server_values(self):
        status, body = self._call(al.sq_registros_atendimento_linha_form_data)
        self.assertEqual(status, 200)
        self.assertEqual((body['colaborador'], body['data_display']), ('1234567 - FULANO DE TAL', '22/10/2026 09:30'))
        self.assertEqual(body['predios'], list(al.PREDIOS))

    def test_history_filters_and_summary(self):
        self._create(tempo_gasto_min='10')
        self.now += timedelta(minutes=1)
        self._create(predio='FAI', resultado_inspecao='Alarme Falso', tempo_gasto_min='5', peca_inspecionada='FAROL')
        self.now = datetime(2026, 8, 1, 8, 0, 0)  # fora do período padrão de 30 dias
        self._create(tempo_gasto_min='99')
        self.now = datetime(2026, 10, 22, 18, 0, 0)

        status, body = self._call(al.sq_registros_atendimento_linha_historico_data)
        self.assertEqual(status, 200)
        self.assertEqual((body['total'], body['tempo_total_min']), (2, 15.0))
        self.assertEqual(body['periodo'], {'de': '2026-09-23', 'ate': '2026-10-22'})
        by_result = {row['resultado']: row for row in body['por_resultado']}
        self.assertEqual([row['resultado'] for row in body['por_resultado']], list(al.RESULTADOS))
        self.assertEqual((by_result['Alarme Falso']['quantidade'], by_result['Improcedente']['quantidade']), (1, 0))
        self.assertEqual({row['predio'] for row in body['por_predio']}, {'Body Shop', 'FAI'})

        _, body = self._call(al.sq_registros_atendimento_linha_historico_data, query='?resultado=alarme falso')
        self.assertEqual([item['peca_inspecionada'] for item in body['items']], ['FAROL'])
        _, body = self._call(al.sq_registros_atendimento_linha_historico_data, query='?q=fulano&predio=Body Shop&de=2026-08-01&ate=2026-10-22')
        self.assertEqual((body['total'], body['tempo_total_min']), (2, 109.0))
        _, body = self._call(al.sq_registros_atendimento_linha_historico_data, query='?de=2026-10-22&ate=2026-08-01')
        self.assertEqual(body['periodo'], {'de': '2026-08-01', 'ate': '2026-10-22'})

    def _count(self):
        conn = db_sqlite.get_conn('sqe')
        try:
            return conn.execute(f'SELECT COUNT(*) FROM {TABLE}').fetchone()[0]
        finally:
            conn.close()

    def test_cooldown_blocks_rapid_and_simultaneous_saves(self):
        self.assertEqual(self._create()[0], 201)
        self.now += timedelta(seconds=4)
        status, body = self._create(peca_inspecionada='OUTRA PEÇA')  # duplo clique / outra aba
        self.assertEqual((status, body['code'], body['aguarde_segundos']), (429, 'cooldown', 11))
        self.assertEqual(self._call(al.sq_registros_atendimento_linha_create, 'POST', {**VALID, 'peca_inspecionada': 'X'}, user='7654321')[0], 201)
        self.now += timedelta(seconds=al.COOLDOWN_SECONDS - 4)  # exatamente 15 s após o primeiro: liberado
        self.assertEqual(self._create(peca_inspecionada='OUTRA PEÇA')[0], 201)
        self.assertEqual(self._count(), 3)
        self.assertEqual(self._call(al.sq_registros_atendimento_linha_form_data)[1]['cooldown_segundos'], al.COOLDOWN_SECONDS)

    def test_cooldown_with_timezone_aware_clock(self):
        from app.timezone_utils import brasilia_now
        tz = brasilia_now().tzinfo  # mesmo fuso usado em produção
        self.now = datetime(2026, 10, 22, 9, 30, 0, tzinfo=tz)
        self.assertEqual(self._create()[0], 201)
        self.now += timedelta(seconds=5)
        status, body = self._create(peca_inspecionada='OUTRA')
        self.assertEqual((status, body['aguarde_segundos']), (429, 10))

    def test_identical_attendance_needs_confirmation(self):
        self.assertEqual(self._create()[0], 201)
        self.now += timedelta(minutes=2)
        status, body = self._create(peca_inspecionada='  pn-123 para-choque ', nome_solicitante='SUPERVISOR LINHA 2')
        self.assertEqual((status, body['code']), (409, 'duplicado'))
        self.assertIn('09:30', body['error'])
        self.assertEqual(self._count(), 1)
        self.assertEqual(self._call(al.sq_registros_atendimento_linha_create, 'POST', {**VALID, 'confirmar_duplicado': True})[0], 201)
        self.now += timedelta(minutes=al.DUPLICATE_WINDOW_MINUTES + 1)  # fora da janela: não é duplicado
        self.assertEqual(self._create()[0], 201)
        self.assertEqual(self._count(), 3)

    def test_schema_is_idempotent_and_page_is_in_navigation(self):
        db_sqlite.init_sqe_atendimento_linha()
        db_sqlite.init_sqe_atendimento_linha()
        conn = db_sqlite.get_conn('sqe')
        try:
            columns = [row[1] for row in conn.execute(f'PRAGMA table_info({TABLE})')]
        finally:
            conn.close()
        self.assertEqual(columns, list(db_sqlite.SQE_ATENDIMENTO_LINHA_COLUMNS))
        page = {'sistema': 'sqe', 'menu': 'Registros', 'pagina': 'Histórico - Atendimento a Linha'}
        self.assertEqual(ENDPOINT_ACCESS['main.sq_registros_atendimento_linha_historico'], page)
        self.assertEqual(ENDPOINT_ACCESS['main.sq_registros_atendimento_linha_historico_data'], page)


if __name__ == '__main__':
    unittest.main()
