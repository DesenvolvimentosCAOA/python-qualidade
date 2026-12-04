# Deve vir primeiro: o preview aponta todos os bancos (binds e caminhos fixos) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app import db_sqlite

_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()

from app.nav import ENDPOINT_ACCESS, NAV_CONFIG  # noqa: E402
from app.routes.sqe.registros import cadastro_rotas, historico_rotas, rotas_atividades  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TABLE = db_sqlite.SQE_ROTAS_ATIVIDADES_TABLE


class HistoricoRotasTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS['sqe']).resolve()).lower().startswith(_REAL_DB_ROOT))
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute(f'DROP TABLE IF EXISTS {TABLE}')
            conn.commit()
        finally:
            conn.close()
        db_sqlite.init_sqe_rotas()
        self.app = Flask(__name__)
        self.allowed = {'view': True, 'interact': True}
        self.profile = {'is_admin': True}
        now = datetime(2026, 10, 19, 9, 0)
        patches = [
            patch.object(historico_rotas, 'get_profile_and_permissions', side_effect=lambda: (dict(self.profile), {})),
            patch.object(historico_rotas, 'user_can_access',
                         side_effect=lambda _p, _perms, _s, _m, page, interact: page == historico_rotas.PAGE_NAME
                         and self.allowed['interact' if interact else 'view']),
            patch.object(historico_rotas, 'brasilia_now', return_value=now),
            patch.object(rotas_atividades, 'brasilia_now', return_value=now),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def _call(self, view, method='GET', query=None, **kwargs):
        with self.app.test_request_context(method=method, query_string=query):
            response = view.__wrapped__(**kwargs)
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def _insert(self, data='2026-10-19', inicio='2026-10-19 08:00:00', fim='2026-10-19 08:30:00'):
        conn = db_sqlite.get_conn('sqe')
        try:
            cursor = conn.execute(
                f"""INSERT INTO {TABLE} (id_rota, data, data_inicio, data_fim, status, qtd_ok, qtd_ng, colaborador, usuario, tempo_gasto)
                    VALUES ('Rota-001-26', ?, ?, ?, ?, 5, 0, 'FULANO', '1234567', 0.5)""",
                (data, inicio, fim, 'OK' if fim else ''),
            )
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def test_period_filter_and_situation(self):
        old = self._insert(data='2026-08-01', inicio='2026-08-01 08:00:00', fim='2026-08-01 09:00:00')
        running = self._insert(inicio='2026-10-19 08:30:00', fim='')
        status, data = self._call(historico_rotas.sq_registros_historico_rotas_data)
        self.assertEqual(status, 200)
        self.assertEqual((data['de'], data['ate']), ('2026-09-19', '2026-10-19'))
        self.assertEqual([(item['id'], item['situacao']) for item in data['items']], [(running, 'Em andamento')])
        _status, data = self._call(historico_rotas.sq_registros_historico_rotas_data, query={'de': '2026-08-01', 'ate': '2026-10-19'})
        self.assertEqual({item['id'] for item in data['items']}, {old, running})
        status, _data = self._call(historico_rotas.sq_registros_historico_rotas_data, query={'de': '2026-10-20', 'ate': '2026-10-01'})
        self.assertEqual(status, 400)
        self.assertEqual(data['permissions'], {'is_admin': True, 'can_delete': True})

    def test_forgotten_route_is_auto_closed_when_listing(self):
        forgotten = self._insert(inicio='2026-10-19 04:00:00', fim='')
        _status, data = self._call(historico_rotas.sq_registros_historico_rotas_data)
        item = next(row for row in data['items'] if row['id'] == forgotten)
        self.assertEqual((item['situacao'], item['tempo_gasto']), (rotas_atividades.AUTO_CLOSE_STATUS, 4.0))

    def test_delete_is_admin_only_and_needs_interact(self):
        record = self._insert()
        self.profile = {'is_admin': False}
        self.assertEqual(self._call(historico_rotas.sq_registros_historico_rotas_delete, 'DELETE', activity_id=record)[0], 403)
        self.profile = {'is_admin': True}
        self.allowed['interact'] = False
        self.assertEqual(self._call(historico_rotas.sq_registros_historico_rotas_delete, 'DELETE', activity_id=record)[0], 403)
        self.allowed['interact'] = True
        self.assertEqual(self._call(historico_rotas.sq_registros_historico_rotas_delete, 'DELETE', activity_id=record)[0], 200)
        self.assertEqual(self._call(historico_rotas.sq_registros_historico_rotas_delete, 'DELETE', activity_id=record)[0], 404)

    def test_page_permission_is_required(self):
        self.allowed['view'] = False
        self.assertEqual(self._call(historico_rotas.sq_registros_historico_rotas_data)[0], 403)

    def test_page_is_in_registros_menu_and_records_left_cadastro(self):
        items = next(section['items'] for section in NAV_CONFIG['sqe'] if section['title'] == 'Registros')
        texts = [item['text'] for item in items]
        self.assertIn('Histórico - Registro de Rotas', texts)
        self.assertEqual(texts.index('Histórico - Registro de Rotas'), texts.index('Cadastro - Rotas') + 1)
        page = {'sistema': 'sqe', 'menu': 'Registros', 'pagina': 'Histórico - Registro de Rotas'}
        for endpoint in ('main.sq_registros_historico_rotas', 'main.sq_registros_historico_rotas_data',
                         'main.sq_registros_historico_rotas_delete'):
            self.assertEqual(ENDPOINT_ACCESS[endpoint], page)
        self.assertFalse(hasattr(cadastro_rotas, 'sq_registros_cadastro_rotas_registros'))
        template = (ROOT / 'templates' / 'sqe' / 'registros' / 'cadastro_rotas.html').read_text(encoding='utf-8')
        script = (ROOT / 'static' / 'js' / 'sqe' / 'registros' / 'cadastro_rotas.js').read_text(encoding='utf-8')
        self.assertNotIn('route-view-records', template)
        self.assertNotIn('loadRecords', script)


if __name__ == '__main__':
    unittest.main()
