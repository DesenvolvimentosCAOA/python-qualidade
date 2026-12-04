# Deve vir primeiro: o preview aponta todos os bancos (binds e caminhos fixos) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app import db_sqlite
from app import detection_engine as de
from app.nav import ENDPOINT_ACCESS

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 10, 28)


def occ(key, pn, modo='RISCADO', desc='risco na moldura', days_ago=10, bqr=None, lote='', modelo='T1E', local='TRIM',
        source=de.SOURCE_SQE, qtde=1):
    return de.Occurrence(key, source, bqr or key.upper(), TODAY - timedelta(days=days_ago), pn, 'MOLDURA', modo, desc,
                         modelo, lote, local, qtde)


class EngineTest(unittest.TestCase):
    def index(self, items, improvements=None):
        return de.DetectionIndex(items, improvements or {})

    def test_normalization(self):
        self.assertEqual(de.norm_pn(' 4121010-fm01 aa '), '4121010FM01AA')
        self.assertEqual(de.pn_family('401001958AAABK'), '401001958')
        self.assertEqual(de.pn_family('ABC'), '')
        self.assertEqual(de.parse_date('21/07/2026'), date(2026, 7, 21))
        self.assertEqual(de.parse_date('2026-02-18'), date(2026, 2, 18))
        self.assertIsNone(de.parse_date('#N/A'))
        self.assertIsNone(de.parse_date('01/01/1900'))
        self.assertNotIn('DE', de.tokens('Risco de pintura na peça'))

    def test_same_part_same_failure_is_recurrence_with_explained_score(self):
        query = occ('q', '609005626AA', days_ago=0, lote='CT1E20260107')
        index = self.index([query, occ('a', '609005626AA', lote='CT1E20260107'), occ('b', '609005626AB', modo='QUEBRADO', desc='suporte quebrado'),
                            occ('c', '999999999', desc='risco na moldura da porta'), occ('d', '111111111', modo='FALTANDO', desc='parafuso faltando')])
        result = de.analyze(index, query)
        by_key = {m['key']: m for m in result['matches']}
        self.assertEqual(by_key['a']['kind'], 'reincidencia')
        self.assertGreaterEqual(by_key['a']['score'], 90)
        self.assertEqual(by_key['b']['kind'], 'mesmo_pn_outra_falha')  # mesma família (609005626)
        self.assertEqual(by_key['c']['kind'], 'falha_semelhante')
        self.assertNotIn('d', by_key)
        self.assertNotIn('q', by_key)  # a própria ocorrência não conta
        self.assertEqual(result['verdict']['label'], 'Reincidência detectada')
        self.assertEqual(result['summary']['reincidencias'], 1)
        labels = {f['label'] for f in by_key['a']['factors']}
        self.assertTrue({'Part Number', 'Modo de falha', 'Lote'} <= labels)

    def test_feedback_reclassifies_pair(self):
        query = occ('q', '609005626AA', days_ago=0)
        index = self.index([query, occ('a', '609005626AA')])
        result = de.analyze(index, query, {'a': 'nao_reincidencia'})
        self.assertEqual(result['matches'][0]['kind'], 'relacionado')
        self.assertEqual(result['matches'][0]['feedback'], 'nao_reincidencia')

    def test_action_efficacy(self):
        concluded = TODAY - timedelta(days=30)
        improvements = {'MEL 1': {'bqr': 'MEL-1', 'causa_raiz': 'Ferramenta', 'acoes_contencao': '', 'acoes_definitivas': 'Troca',
                                  'status': 'Concluido', 'concluida': True, 'data': concluded, 'breakpoint': ''}}
        query = occ('q', 'PN0000001', days_ago=0)
        old = occ('m', 'PN0000001', days_ago=40, bqr='MEL-1')
        after = occ('n', 'PN0000001', days_ago=5)
        result = de.analyze(self.index([query, old, after], improvements), query)
        self.assertEqual(result['actions'][0]['eficacia'], 'ineficaz')
        self.assertEqual(result['verdict']['level'], 'alta')
        self.assertEqual(de._efficacy({'status': 'Improcedente', 'concluida': False, 'data': None}, []), 'improcedente')
        self.assertEqual(de._efficacy({'status': 'Concluido', 'concluida': True, 'data': concluded}, []), 'eficaz')

    def test_manual_query_and_errors(self):
        index = self.index([occ('a', '609005626AA')])
        query, error = de.query_from_payload(index, {'descricao': 'risco na moldura', 'modo_falha': 'riscado'})
        self.assertEqual(error, '')
        self.assertEqual(de.analyze(index, query)['matches'][0]['key'], 'a')
        self.assertIsNone(de.query_from_payload(index, {})[0])
        self.assertIsNone(de.query_from_payload(index, {'bqr': 'NAO-EXISTE'})[0])

    def test_poisson_tail(self):
        self.assertAlmostEqual(de.poisson_tail(0, 3), 1.0)
        self.assertAlmostEqual(de.poisson_tail(1, 2), 1 - 2.718281828 ** -2, places=6)
        self.assertLess(de.poisson_tail(10, 1), 1e-6)

    def test_alerts_detect_recurrence_spike_lot_and_failed_action(self):
        items = [occ(f'w{i}', 'PNSPIKE01', days_ago=i, lote='LOTE9' if i < 3 else f'L{i}') for i in range(8)]
        items += [occ(f'b{i}', 'PNSPIKE01', days_ago=60 + i * 30) for i in range(2)]  # base baixa
        items += [occ('calm1', 'PNCALM001', days_ago=3, modo='RISCADO'), occ('calm2', 'PNCALM001', days_ago=4, modo='QUEBRADO')]
        items += [occ('old', 'PNACAO001', days_ago=50, bqr='MEL-9'), occ('new', 'PNACAO001', days_ago=2)]
        improvements = {'MEL 9': {'bqr': 'MEL-9', 'causa_raiz': '', 'acoes_contencao': '', 'acoes_definitivas': 'X', 'status': 'Concluido',
                                  'concluida': True, 'data': TODAY - timedelta(days=20), 'breakpoint': ''}}
        result = de.detect_alerts(self.index(items, improvements), today=TODAY, window_days=30)
        groups = {g['part_number']: g for g in result['grupos']}
        self.assertEqual(set(groups['PNSPIKE01']['tipos']), {'reincidencia', 'pico', 'lote'})
        self.assertEqual(groups['PNSPIKE01']['ocorrencias'], 8)
        self.assertEqual(groups['PNACAO001']['tipos'], ['acao_ineficaz'])
        self.assertNotIn('PNCALM001', groups)  # 2 ocorrências com falhas diferentes não é alerta
        self.assertEqual(result['grupos'][0]['part_number'], 'PNSPIKE01')
        only_impacto = de.detect_alerts(self.index(items, improvements), today=TODAY, sources=de.SOURCE_GROUPS['impacto'])
        self.assertEqual(only_impacto['grupos'], [])


class RoutesTest(unittest.TestCase):
    """Rotas sobre bancos temporários do preview (nunca dbfiles/)."""

    def setUp(self):
        real_root = str((ROOT / 'dbfiles').resolve()).lower()
        for bind in ('sqe', 'banco_dados', 'core'):
            self.assertFalse(str(Path(db_sqlite._BINDS[bind]).resolve()).lower().startswith(real_root))
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute('DROP TABLE IF EXISTS id_ckd')
            conn.execute('''CREATE TABLE id_ckd (id INTEGER PRIMARY KEY, bqr, data, part_number, part_name, modo_falha,
                            descricao_problema, modelo, lote, local_problema, qtde, tipo_id, status_registro)''')
            day = lambda n: (date.today() - timedelta(days=n)).strftime('%d/%m/%Y')  # noqa: E731
            conn.executemany('INSERT INTO id_ckd (bqr, data, part_number, part_name, modo_falha, descricao_problema, modelo, lote, '
                             'local_problema, qtde, tipo_id, status_registro) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', [
                                 ('CH-BQRC-1-26', day(1), '609005626AA', 'MOLDURA', 'RISCADO', 'risco na moldura', 'T1E', 'L1', 'TRIM', 2, 'REPOSIÇÃO', 'ATIVO'),
                                 ('CH-BQRC-2-26', day(5), '609005626AA', 'MOLDURA', 'RISCADO', 'moldura riscada', 'T1E', 'L1', 'TRIM', 1, 'REPOSIÇÃO', 'ATIVO'),
                                 ('CH-BQRC-3-26', day(2), '609005626AA', 'MOLDURA', 'Cancelado', 'x', 'T1E', 'L1', 'TRIM', 1, 'CANCELADO', 'CANCELADO'),
                             ])
            conn.commit()
        finally:
            conn.close()
        de._CACHE.update(signature=None, index=None)
        self.app = Flask(__name__)
        self.app.secret_key = 'test'

    def _get(self, view, query=''):
        with self.app.test_request_context(f'/x{query}'):
            response = view.__wrapped__()
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def test_analysis_alerts_search_and_feedback(self):
        from app.routes import testes_dev_deteccao as routes
        status, data = self._get(routes.testes_dev_motor_deteccao_resumo)
        self.assertEqual((status, data['por_fonte']), (200, {'SQE': 2}))  # cancelado fora
        status, data = self._get(routes.testes_dev_motor_deteccao_buscar, '?q=CH-BQRC-1-26')
        self.assertEqual(data['items'][0]['bqr'], 'CH-BQRC-1-26')
        status, data = self._get(routes.testes_dev_motor_deteccao_analisar, '?bqr=ch-bqrc-1-26')
        self.assertEqual((status, data['verdict']['label']), (200, 'Reincidência detectada'))
        match = data['matches'][0]
        self.assertEqual(match['bqr'], 'CH-BQRC-2-26')
        status, alerts = self._get(routes.testes_dev_motor_deteccao_alertas, '?janela=30')
        self.assertEqual(alerts['grupos'][0]['part_number'], '609005626AA')
        self.assertEqual(self._get(routes.testes_dev_motor_deteccao_analisar, '')[0], 400)

        with self.app.test_request_context('/x', method='POST', json={'signature': data['signature'], 'match_key': match['key'],
                                                                      'verdict': 'nao_reincidencia', 'query_bqr': 'CH-BQRC-1-26'}):
            from flask import session
            session['username'] = '1234567'
            response = routes.testes_dev_motor_deteccao_feedback.__wrapped__()
        self.assertTrue(response.get_json()['ok'])
        status, again = self._get(routes.testes_dev_motor_deteccao_analisar, '?bqr=CH-BQRC-1-26')
        self.assertEqual(again['matches'][0]['feedback'], 'nao_reincidencia')
        self.assertEqual(again['verdict']['label'], 'Sem reincidência — apenas ocorrências relacionadas')

    def test_routes_are_protected_and_old_engine_removed(self):
        page = ENDPOINT_ACCESS['main.testes_dev_motor_deteccao']
        for name in ('resumo', 'alertas', 'buscar', 'analisar', 'feedback'):
            self.assertEqual(ENDPOINT_ACCESS[f'main.testes_dev_motor_deteccao_{name}'], page)
        rules = {rule.rule for rule in _preview_app.url_map.iter_rules() if 'motor-deteccao' in rule.rule}
        self.assertNotIn('/testes-dev/motor-deteccao/api/kpi', rules)
        self.assertNotIn('/testes-dev/motor-deteccao/api/pn-detalhes', rules)
        self.assertIn('/testes-dev/kpi-previsao/api/visao', {rule.rule for rule in _preview_app.url_map.iter_rules()})
        source = (ROOT / 'app' / 'detection_engine.py').read_text(encoding='utf-8')
        self.assertNotIn('dbfiles', source)  # usa os binds, não caminhos fixos


if __name__ == '__main__':
    unittest.main()
