"""FQE > Campanhas: cadastro, lançamento por VIN e histórico (bancos temporários; nunca abre dbfiles/)."""
import scripts.preview_system_ui  # noqa: F401  (binds e caminhos *.db em pasta temporária)

import os
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app import db_sqlite, nav
from app.access_control import user_can_access
from app.routes import bp
from app.routes.fqe import campanhas

REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()
VIN_A = '95PBFK31DVB100001'
VIN_B = '95PBFK31DVB100002'
VIN_C = '95PBFK31DVB200003'
CATALOG = {
    '': {'veiculos': [{'nome': 'Tiggo 7 PHEV', 'imagem': '/static/img/cars/tiggo7phev.png'}], 'modelos': []},
    'Tiggo 7 PHEV': {'veiculos': [], 'modelos': [{'nome': 'T1E_24LPHEV', 'imagem': '/static/img/cars/tiggo7phev.png'}]},
}


class FqeCampanhasTest(unittest.TestCase):
    def setUp(self):
        for bind in ('fqe', 'sqe'):
            self.assertFalse(str(Path(db_sqlite._BINDS[bind]).resolve()).lower().startswith(REAL_DB_ROOT))
        campanhas.ensure_schema()
        conn = db_sqlite.get_conn('fqe')
        for table in (campanhas.CAMPAIGNS_TABLE, campanhas.VINS_TABLE, campanhas.LAUNCHES_TABLE):
            conn.execute(f'DELETE FROM {table}')
        conn.commit()
        conn.close()
        legacy = db_sqlite.get_conn('sqe')
        legacy.execute(f'CREATE TABLE IF NOT EXISTS {campanhas.LEGACY_TABLE} (id_campanha TEXT PRIMARY KEY)')
        legacy.execute(f'DELETE FROM {campanhas.LEGACY_TABLE}')
        legacy.execute(f"INSERT INTO {campanhas.LEGACY_TABLE} (id_campanha) VALUES ('CAM-001-26')")
        legacy.commit()
        legacy.close()

        patches = (
            patch.object(campanhas, '_query_catalog', side_effect=lambda args: CATALOG.get(args.get('carro', ''), {'veiculos': [], 'modelos': []})),
            patch.object(campanhas, 'brasilia_now', return_value=datetime(2026, 11, 23, 8, 30)),
            patch('app.routes.user_can_access', return_value=True),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.app = Flask(__name__, template_folder=os.path.join(os.path.dirname(__file__), '..', 'templates'),
                         static_folder=os.path.join(os.path.dirname(__file__), '..', 'static'))
        self.app.secret_key = 'test-only-secret'
        self.app.register_blueprint(bp)
        self.app.context_processor(lambda: {
            'CURRENT_ROUTE_META': {}, 'SYSTEM_TITLES': {'fqe': 'FQE'}, 'USER_PROFILE': {},
            'USER_PERMISSIONS': {}, 'NAV_CONFIG': {'fqe': []},
        })
        self.client = self.app.test_client()
        with self.client.session_transaction() as user_session:
            user_session['user_id'] = 1
            user_session['username'] = 'tester'

    def create(self, **changes):
        body = {'carro': 'Tiggo 7 PHEV', 'versao': 'T1E_24LPHEV', 'problema': 'Ruído na porta',
                'vins': f'{VIN_A}\n{VIN_B.lower()}, {VIN_C};{VIN_A}'}
        body.update(changes)
        return self.client.post('/fqe/campanhas', json=body)

    def launch(self, campaign_id, vin, resultado, **extra):
        return self.client.post(f'/fqe/campanhas/{campaign_id}/lancamentos',
                                json={'vin': vin, 'resultado': resultado, **extra})

    def test_parse_vins(self):
        parsed = campanhas.parse_vins(f' {VIN_A.lower()}\t{VIN_B};{VIN_A}, 95PBFK31DVB10000I\nABC ')
        self.assertEqual(parsed['valid'], [VIN_A, VIN_B])
        self.assertEqual(parsed['duplicated'], [VIN_A])
        self.assertEqual(parsed['invalid'], ['95PBFK31DVB10000I', 'ABC'])

    def test_create_validates_and_continues_after_legacy_ids(self):
        self.assertEqual(self.create(versao='OUTRA').status_code, 400)
        self.assertEqual(self.create(problema='  ').status_code, 400)
        bad = self.create(vins=f'{VIN_A}\nCURTO')
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.get_json()['invalid'], ['CURTO'])
        self.assertEqual(self.create(vins='').status_code, 400)
        created = self.create()
        self.assertEqual(created.status_code, 201, created.get_json())
        body = created.get_json()
        # CAM-001-26 é da tabela antiga do SQE: a numeração nova continua a partir dela.
        self.assertEqual(body['id_campanha'], 'CAM-002-26')
        self.assertEqual((body['total_vins'], body['duplicados_ignorados']), (3, 1))
        self.assertEqual(self.create().get_json()['id_campanha'], 'CAM-003-26')
        listing = self.client.get('/fqe/campanhas/lista').get_json()['campaigns']
        self.assertEqual([item['id_campanha'] for item in listing], ['CAM-003-26', 'CAM-002-26'])
        self.assertEqual((listing[1]['total'], listing[1]['pendentes'], listing[1]['status']), (3, 3, 'Em andamento'))

    def test_launch_by_vin_and_change_needs_confirmation(self):
        campaign = self.create().get_json()['id_campanha']
        outside = self.launch(campaign, '95PBFK31DVB999999', 'Com problema')
        self.assertEqual(outside.status_code, 404)
        self.assertFalse(outside.get_json()['in_campaign'])
        self.assertEqual(self.launch(campaign, VIN_A, 'Talvez').status_code, 400)

        consult = self.client.get(f'/fqe/campanhas/{campaign}/consultar?vin={VIN_A}').get_json()
        self.assertEqual((consult['in_campaign'], consult['resultado']), (True, 'Pendente'))
        first = self.launch(campaign, VIN_A, 'Com problema', observacao='Ruído confirmado')
        self.assertEqual(first.status_code, 200, first.get_json())
        self.assertEqual(first.get_json()['campaign']['com_problema'], 1)
        # Final do VIN: único -> aceito; ambíguo -> pede o VIN completo.
        self.assertEqual(self.launch(campaign, '200003', 'Sem problema').get_json()['vin'], VIN_C)
        twins = self.create(vins='95PBFK31DVA123456\n95PBFK31DVB123456').get_json()['id_campanha']
        ambiguous = self.launch(twins, '123456', 'Sem problema')
        self.assertEqual(ambiguous.status_code, 404)
        self.assertIn('Mais de um VIN', ambiguous.get_json()['error'])

        change = self.launch(campaign, VIN_A, 'Sem problema')
        self.assertEqual(change.status_code, 409)
        self.assertTrue(change.get_json()['needs_confirmation'])
        self.assertEqual(self.launch(campaign, VIN_A, 'Com problema').status_code, 200)  # mesmo resultado: sem confirmação
        confirmed = self.launch(campaign, VIN_A, 'Sem problema', confirmar_alteracao=True)
        self.assertEqual(confirmed.status_code, 200)
        self.assertIn('alterado para', confirmed.get_json()['message'])

        conn = db_sqlite.get_conn('fqe')
        history = conn.execute(
            f'SELECT resultado, resultado_anterior, lancado_por FROM {campanhas.LAUNCHES_TABLE} WHERE vin = ? ORDER BY id',
            (VIN_A,),
        ).fetchall()
        conn.close()
        self.assertEqual([tuple(row) for row in history], [
            ('Com problema', None, 'tester'), ('Com problema', 'Com problema', 'tester'), ('Sem problema', 'Com problema', 'tester'),
        ])

    def test_history_lists_vins_with_filters_and_indicators(self):
        campaign = self.create().get_json()['id_campanha']
        self.launch(campaign, VIN_A, 'Com problema', observacao='Ruído')
        self.launch(campaign, VIN_B, 'Sem problema')
        data = self.client.get(f'/fqe/campanhas/{campaign}/vins').get_json()
        summary = data['campaign']
        self.assertEqual(
            (summary['total'], summary['verificados'], summary['pendentes'], summary['com_problema'], summary['incidencia']),
            (3, 2, 1, 1, 50.0),
        )
        self.assertEqual(data['total'], 3)
        self.assertEqual(data['items'][-1]['resultado'], 'Pendente')
        only_problem = self.client.get(f'/fqe/campanhas/{campaign}/vins?status=Com%20problema').get_json()
        self.assertEqual([item['vin'] for item in only_problem['items']], [VIN_A])
        self.assertEqual(only_problem['items'][0]['lancado_em_display'], '23/11/2026 08:30')
        pending = self.client.get(f'/fqe/campanhas/{campaign}/vins?status=Pendente').get_json()
        self.assertEqual([item['vin'] for item in pending['items']], [VIN_C])
        search = self.client.get(f'/fqe/campanhas/{campaign}/vins?q=100002').get_json()
        self.assertEqual([item['vin'] for item in search['items']], [VIN_B])
        self.launch(campaign, VIN_C, 'Sem problema')
        self.assertEqual(self.client.get('/fqe/campanhas/lista').get_json()['campaigns'][0]['status'], 'Concluída')
        self.assertEqual(self.client.get('/fqe/campanhas/CAM-999-26/vins').status_code, 404)
        self.assertEqual(self.client.get('/fqe/campanhas/..%2Fx/vins').status_code, 404)

    def test_pages_render_and_old_sqe_address_redirects(self):
        for path, title in (('/fqe/campanhas/cadastrar', 'Cadastrar Campanhas'), ('/fqe/campanhas/lancar', 'Lançar Dados'),
                            ('/fqe/campanhas/historico', 'Verificar Campanhas/Histórico')):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(f'<title>{title} | FQE'.encode(), response.data)
        old = self.client.get('/sqe/registros/campanhas')
        self.assertEqual(old.status_code, 302)
        self.assertTrue(old.headers['Location'].endswith('/fqe/campanhas/historico'))

    def test_navigation_and_permissions(self):
        fqe_pages = {item['text']: item['endpoint'] for section in nav.NAV_CONFIG['fqe']
                     if section['title'] == 'Campanhas' for item in section['items']}
        self.assertEqual(list(fqe_pages), ['Cadastrar Campanhas', 'Lançar Dados', 'Verificar Campanhas/Histórico'])
        sqe_items = [item['text'] for section in nav.NAV_CONFIG['sqe'] for item in section['items']]
        self.assertNotIn('Campanhas', sqe_items)
        self.assertEqual(nav.ENDPOINT_ACCESS['main.fqe_campanhas_criar']['pagina'], 'Cadastrar Campanhas')
        self.assertEqual(nav.ENDPOINT_ACCESS['main.fqe_campanhas_lancar_vin']['pagina'], 'Lançar Dados')
        self.assertEqual(nav.ENDPOINT_ACCESS['main.fqe_campanhas_vins']['pagina'], 'Verificar Campanhas/Histórico')
        old = {('sqe', 'Registros', 'Campanhas'): {'visualizar': True, 'interagir': True}}
        for page in fqe_pages:
            with self.subTest(page=page):
                self.assertTrue(user_can_access({}, old, 'fqe', 'Campanhas', page, True))
                self.assertFalse(user_can_access({}, {}, 'fqe', 'Campanhas', page, False))


if __name__ == '__main__':
    unittest.main()
