# Deve vir primeiro: o preview aponta todos os bancos (binds e caminhos fixos) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import unittest
from datetime import date, timedelta
from pathlib import Path

from flask import Flask

from app import db_sqlite
from app import detection_engine as de
from app import forecast_engine as fe
from app.nav import ENDPOINT_ACCESS

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 10, 15)


def occ(key, pn, day, source=de.SOURCE_SQE, qtde=1):
    return de.Occurrence(key, source, key.upper(), day, pn, 'PECA', 'RISCADO', 'risco', 'T1E', '', 'TRIM', qtde)


def month_day(key, day=10):
    year, month = (int(p) for p in key.split('-'))
    return date(year, month, day)


class MonthTest(unittest.TestCase):
    def test_month_helpers(self):
        self.assertEqual(fe.shift('2026-01', -1), '2025-12')
        self.assertEqual(fe.shift('2025-12', 2), '2026-02')
        self.assertEqual(fe.label('2026-10'), 'out/26')

    def test_gap_months_are_not_used_as_zero(self):
        values = {fe.shift('2026-09', -i): 300 for i in range(7)}       # mar–set/26
        values.update({fe.shift('2025-09', -i): 500 for i in range(12)})  # legado até set/25
        values['2026-02'] = 4                                            # transição
        segment = fe.usable_segment(values, '2026-09')
        self.assertEqual([k for k, _v in segment][0], '2026-03')
        self.assertEqual(len(segment), 7)

    def test_backtest_picks_best_model_and_interval_has_floor(self):
        trend = {fe.shift('2026-09', -i): 100 + 10 * (8 - i) for i in range(9)}  # subida constante
        segment = fe.usable_segment(trend, '2026-09')
        tested, candidates, chosen, predicted = fe.select_and_forecast(trend, segment, ['2026-10', '2026-11'])
        self.assertEqual(chosen, 'holt')
        self.assertGreater(predicted[1], predicted[0])
        self.assertLess(candidates['holt']['wape'], candidates['media3']['wape'])
        low, high = fe._interval(0.0, [0.0, 0.0, 0.0], 3)
        self.assertGreater(high, 0)  # piso de Poisson: faixa nunca colapsa em 0–0


class SeriesTest(unittest.TestCase):
    def setUp(self):
        items = []
        n = 0
        for back in range(1, 9):  # 8 meses fechados com 30 BQRs cada
            key = fe.shift('2026-10', -back)
            for _ in range(30):
                n += 1
                items.append(occ(f'b{n}', f'PN{n % 5}', month_day(key), qtde=2))
        for i in range(10):  # mês corrente: 10 até o dia 15
            items.append(occ(f'c{i}', 'PN0', date(2026, 10, 1) + timedelta(days=i)))
        self.index = de.DetectionIndex(items, {})

    def test_series_forecast_nowcast_and_units(self):
        result = fe.forecast_series(self.index, 'sqe', TODAY)
        self.assertEqual(result['nowcast']['observado'], 10)
        self.assertEqual(result['nowcast']['projecao'], round(10 + 30 * (31 - 15) / 31))
        self.assertEqual([f['value'] for f in result['forecast']], [30, 30, 30])
        self.assertEqual(result['model']['wape'], 0.0)
        self.assertTrue(all(f['low'] <= f['value'] <= f['high'] for f in result['forecast']))
        pieces = fe.forecast_series(self.index, 'sqe_pecas', TODAY)
        self.assertEqual(pieces['forecast'][0]['value'], 60)  # peças não se misturam com contagem de BQRs
        empty = fe.forecast_series(self.index, 'paradas', TODAY)
        self.assertEqual(empty['forecast'], [])
        self.assertTrue(empty['aviso'])

    def test_part_ranking_and_backtest(self):
        result = fe.part_forecast(self.index, 'sqe', TODAY)
        self.assertEqual(result['total_pns'], 5)
        self.assertEqual(result['items'][0]['mes_atual'], 10)
        self.assertTrue(all(0 <= it['probabilidade'] <= 100 for it in result['items']))
        self.assertEqual(result['backtest']['precisao_pct'], 100)
        self.assertEqual(len(result['backtest']['meses']), fe.BACKTEST_PN)

    def test_trend_requires_significance(self):
        self.assertLess(fe._binomial_tail(12, 12), 0.05)
        self.assertGreater(fe._binomial_tail(4, 6), 0.05)


class RoutesTest(unittest.TestCase):
    def setUp(self):
        real_root = str((ROOT / 'dbfiles').resolve()).lower()
        self.assertFalse(str(Path(db_sqlite._BINDS['sqe']).resolve()).lower().startswith(real_root))
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute('DROP TABLE IF EXISTS id_ckd')
            conn.execute('''CREATE TABLE id_ckd (id INTEGER PRIMARY KEY, bqr, data, part_number, part_name, modo_falha,
                            descricao_problema, modelo, lote, local_problema, qtde, tipo_id, status_registro)''')
            today = date.today()
            rows = []
            for back in range(1, 7):
                day = (today.replace(day=1) - timedelta(days=1 + 31 * (back - 1))).replace(day=10)
                rows += [(f'CH-BQRC-{back}{i}-26', day.strftime('%d/%m/%Y'), f'PN{i % 3}', 'PECA', 'RISCADO', 'x', 'T1E', '', 'TRIM', 1,
                          'REPOSIÇÃO', 'ATIVO') for i in range(12)]
            conn.executemany('INSERT INTO id_ckd (bqr, data, part_number, part_name, modo_falha, descricao_problema, modelo, lote, '
                             'local_problema, qtde, tipo_id, status_registro) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', rows)
            conn.commit()
        finally:
            conn.close()
        de._CACHE.update(signature=None, index=None)
        self.app = Flask(__name__)

    def _get(self, view, query=''):
        with self.app.test_request_context(f'/x{query}'):
            response = view.__wrapped__()
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def test_endpoints(self):
        from app.routes import testes_dev_previsao as routes
        status, data = self._get(routes.testes_dev_kpi_previsao_visao)
        self.assertEqual(status, 200)
        self.assertEqual([s['key'] for s in data['series']], list(fe.SERIES))
        sqe = data['series'][0]
        self.assertEqual(sqe['forecast'][0]['value'], 12)
        status, pns = self._get(routes.testes_dev_kpi_previsao_pns, '?serie=sqe')
        self.assertEqual((status, pns['total_pns']), (200, 3))
        self.assertEqual(self._get(routes.testes_dev_kpi_previsao_pns, '?serie=sqe_pecas')[0], 400)
        self.assertEqual(self._get(routes.testes_dev_kpi_previsao_pns, '?serie=xyz')[0], 400)

    def test_access_and_old_routes(self):
        page = ENDPOINT_ACCESS['main.testes_dev_kpi_previsao']
        for name in ('visao', 'pns'):
            self.assertEqual(ENDPOINT_ACCESS[f'main.testes_dev_kpi_previsao_{name}'], page)
        rules = {rule.rule for rule in _preview_app.url_map.iter_rules()}
        self.assertNotIn('/testes-dev/kpi-previsao/api/dados', rules)
        source = (ROOT / 'app' / 'forecast_engine.py').read_text(encoding='utf-8')
        self.assertNotIn('dbfiles', source)


if __name__ == '__main__':
    unittest.main()
