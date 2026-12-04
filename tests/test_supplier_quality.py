# Deve vir primeiro: o preview aponta todos os bancos (binds e caminhos fixos) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app import db_sqlite
from app import supplier_quality as sq
from app.nav import ENDPOINT_ACCESS, NAV_CONFIG
from app.routes import testes_dev_fornecedor as routes

ROOT = Path(__file__).resolve().parents[1]
_REAL_DB_ROOT = str((ROOT / 'dbfiles').resolve()).lower()
TODAY = date(2026, 10, 28)  # período de 6 meses: abr–set/26


def bqr(n, brand, day, pn='PN1', qtde=1, modo='RISCADO', tipo='REPOSICAO'):
    return {'bqr': f'B{n}', 'bqr_n': f'B{n}', 'date': day, 'month': sq.month_key(day), 'brand': brand, 'modelo': 'T1E',
            'part_number': pn, 'pn': pn, 'part_name': 'PECA', 'qtde': qtde, 'modo': modo, 'tipo': tipo}


def dataset(bqrs, production, cobertura=None, dms=None, melhorias=None):
    data = {'bqrs': bqrs, 'descartados': {}, 'master_marca': {'CHERY': 1000.0, 'CHANGAN': 500.0},
            'master_pn': {('CHERY', 'PN1'): 2.0}, 'melhorias': melhorias or {}, 'dms': dms or {},
            'cobertura': cobertura if cobertura is not None else sq.sqe_coverage(bqrs)}
    prod = {(brand, key): {'veiculos': value, 'origem': 'financeiro'} for (brand, key), value in production.items()}
    return data, prod


class HelpersTest(unittest.TestCase):
    def test_dates_and_period(self):
        self.assertEqual(sq.parse_date('05/09/2026'), date(2026, 9, 5))
        self.assertEqual(sq.parse_date('2026-09-05 10:00'), date(2026, 9, 5))
        self.assertIsNone(sq.parse_date('31/02/2026'))
        self.assertEqual(sq.period_keys(TODAY, 3), ['2026-07', '2026-08', '2026-09'])  # mês corrente fica fora
        self.assertEqual(sq.brand_of('Chery Brasil'), 'CHERY')
        self.assertEqual(sq.brand_of('JAC'), '')

    def test_coverage_excludes_transition_months(self):
        rows = [bqr(i, 'CHERY', date(2026, 3 + i % 6, 10)) for i in range(120)]
        rows += [bqr(999, 'CHERY', date(2026, 2, 3))]  # transição do legado: 1 BQR no mês
        cover = sq.sqe_coverage(rows)
        self.assertIn('2026-03', cover)
        self.assertNotIn('2026-02', cover)

    def test_component_score_and_index_redistributes_missing_weights(self):
        self.assertEqual(sq.component_score('ppm', 10), 100.0)
        self.assertEqual(sq.component_score('ppm', 150), 0.0)
        self.assertEqual(sq.component_score('ppm', 87.5), 50.0)
        self.assertEqual(sq.component_score('dms', 120), 100.0)
        full = sq.compute_index({'ppm': 25, 'bqr_mil': 10, 'reincidencia': 10, 'dms': 100, 'melhorias': 100})
        self.assertEqual((full['indice'], full['classe']), (100.0, 'A'))
        partial = sq.compute_index({'ppm': None, 'bqr_mil': None, 'reincidencia': 50, 'dms': 100, 'melhorias': None})
        self.assertEqual(partial['indice'], 42.9)  # (0×20 + 100×15) / 35
        self.assertEqual(partial['classe'], 'C')
        self.assertIsNone(sq.compute_index({})['indice'])


class PpmTest(unittest.TestCase):
    def _run(self, bqrs, production, **kw):
        data, prod = dataset(bqrs, production, **kw)
        with patch.object(sq, 'load_data', return_value=data), patch.object(sq, '_load_production', return_value=(prod, {})):
            return sq.build_ppm(TODAY, 6)

    def test_ppm_uses_only_months_with_production_and_sqe(self):
        rows = [bqr(i, 'CHERY', date(2026, 4 + i % 6, 12), qtde=2) for i in range(60)]  # 10 BQRs × 2 peças por mês, abr–set
        result = self._run(rows, {('CHERY', '2026-04'): 1000, ('CHERY', '2026-05'): 1000})
        chery = next(m for m in result['marcas'] if m['marca'] == 'CHERY')
        period = chery['periodo']
        self.assertEqual(period['meses_com_producao'], 2)
        self.assertEqual(period['pecas_defeito'], 120)          # todas as peças do período
        self.assertEqual(period['pecas_defeito_cobertas'], 40)  # só abr/mai têm produção
        self.assertEqual(period['ppm'], 20.0)                   # 40 / (2000 × 1000) × 1e6
        sep = next(m for m in chery['meses'] if m['key'] == '2026-09')
        self.assertIsNone(sep['ppm'])                            # sem produção ≠ zero
        self.assertFalse(any(m['marca'] == 'HYUNDAI' for m in result['marcas']))
        pn = result['pns'][0]
        self.assertEqual((pn['qtd_por_veiculo'], pn['pecas_fornecidas'], pn['ppm']), (2.0, 4000, 10000.0))

    def test_month_without_sqe_data_is_not_zero_ppm(self):
        rows = [bqr(i, 'CHERY', date(2026, 5 + i % 5, 12)) for i in range(50)]  # nenhum BQR em abr
        result = self._run(rows, {('CHERY', '2026-04'): 1000, ('CHERY', '2026-05'): 1000})
        chery = result['marcas'][0]
        april = next(m for m in chery['meses'] if m['key'] == '2026-04')
        self.assertFalse(april['dados_sqe'])
        self.assertIsNone(april['ppm'])
        self.assertEqual(chery['periodo']['meses_com_producao'], 1)


class IndexTest(unittest.TestCase):
    def test_index_components_and_previous_period_without_data(self):
        rows = [bqr(i, 'CHERY', date(2026, 4 + i % 6, 1 + i % 20), pn=f'P{i % 3}', modo='RISCADO') for i in range(60)]
        rows.append(bqr(900, 'CHERY', date(2026, 5, 3), tipo='MELHORIA'))
        dms = {'B0': 'Agreed', 'B1': 'Enviado', 'B2': 'PARA ENVIAR', 'B3': 'Agreed'}
        melhorias = {'B900': {'status': 'Concluido'}}
        data, prod = dataset(rows, {('CHERY', k): 1000 for k in sq.period_keys(TODAY, 6)}, dms=dms, melhorias=melhorias)
        with patch.object(sq, 'load_data', return_value=data), patch.object(sq, '_load_production', return_value=(prod, {})):
            result = sq.build_index(TODAY, 6)
        chery = result['marcas'][0]
        values = chery['valores']
        self.assertEqual(values['dms'], 66.7)                    # 2 Agreed de 3 enviados (PARA ENVIAR fora)
        self.assertEqual(values['melhorias'], 100.0)
        self.assertEqual(values['bqr_mil'], round(61 / 6000 * 1000, 2))
        self.assertGreater(values['reincidencia'], 90)           # 3 PNs repetindo o mesmo modo de falha
        self.assertIsNone(chery['indice_anterior'])              # out/25–mar/26 sem dados do SQE
        self.assertTrue(next(m for m in chery['mensal'] if m['key'] == '2026-01')['sem_dados'])
        self.assertEqual(chery['meses_com_dados'], 6)


class PersistenceAndRoutesTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS['banco_dados']).resolve()).lower().startswith(_REAL_DB_ROOT))
        sq.ensure_tables()
        conn = db_sqlite.get_conn('banco_dados')
        try:
            conn.execute(f'DELETE FROM {sq.PRODUCTION_TABLE}')
            conn.execute(f'DELETE FROM {sq.BRAND_TABLE}')
            conn.commit()
        finally:
            conn.close()
        self.app = Flask(__name__)
        self.app.secret_key = 'test'

    def _post(self, view, payload):
        with self.app.test_request_context(method='POST', json=payload):
            from flask import session
            session['username'] = 'tester'
            with patch.object(routes.sq, 'production_grid', return_value={'meses': [], 'marcas': []}):
                response = view.__wrapped__()
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def test_override_wins_and_delete_restores(self):
        status, _ = self._post(routes.testes_dev_ppm_internacional_producao_salvar, {'marca': 'CHERY', 'mes': '2026-09', 'veiculos': 8500})
        self.assertEqual(status, 200)
        production, _ = sq._load_production()
        self.assertEqual(production[('CHERY', '2026-09')]['veiculos'], 8500)
        self.assertEqual(production[('CHERY', '2026-09')]['origem'], 'ajuste')
        self.assertEqual(production[('CHERY', '2026-09')]['atualizado_por'], 'tester')
        self._post(routes.testes_dev_ppm_internacional_producao_salvar, {'marca': 'CHERY', 'mes': '2026-09', 'veiculos': None})
        production, _ = sq._load_production()
        self.assertNotEqual((production.get(('CHERY', '2026-09')) or {}).get('origem'), 'ajuste')

    def test_validation(self):
        save = routes.testes_dev_ppm_internacional_producao_salvar
        self.assertEqual(self._post(save, {'marca': 'JAC', 'mes': '2026-09', 'veiculos': 1})[0], 400)
        self.assertEqual(self._post(save, {'marca': 'CHERY', 'mes': '2026-13', 'veiculos': 1})[0], 400)
        self.assertEqual(self._post(save, {'marca': 'CHERY', 'mes': '2026-09', 'veiculos': -5})[0], 400)
        self.assertEqual(self._post(save, {'marca': 'CHERY', 'mes': '2026-09', 'veiculos': 'abc'})[0], 400)
        pieces = routes.testes_dev_ppm_internacional_pecas_salvar
        self.assertEqual(self._post(pieces, {'marca': 'CHERY', 'pecas_por_veiculo': 0})[0], 400)
        self.assertEqual(self._post(pieces, {'marca': 'CHERY', 'pecas_por_veiculo': '850,5'})[0], 200)
        _, overrides = sq._load_production()
        self.assertEqual(overrides['CHERY']['pecas_por_veiculo'], 850.5)

    def test_access_mapping_and_nav(self):
        ppm_rule = ENDPOINT_ACCESS['main.testes_dev_ppm_internacional']
        for endpoint in ('data', 'producao', 'producao_salvar', 'pecas_salvar'):
            self.assertEqual(ENDPOINT_ACCESS[f'main.testes_dev_ppm_internacional_{endpoint}'], ppm_rule)
        self.assertEqual(ENDPOINT_ACCESS['main.testes_dev_indice_fornecedor_data'], ENDPOINT_ACCESS['main.testes_dev_indice_fornecedor'])
        section = next(s for s in NAV_CONFIG['testes-dev'] if s['title'] == 'Fornecedores')
        self.assertEqual([i['text'] for i in section['items']], ['Índice de Fornecedor - Internacional', 'PPM - Internacional'])

    def test_templates_have_no_native_dialogs(self):
        for name in ('ppm_internacional.js', 'indice_fornecedor.js'):
            source = (ROOT / 'static' / 'js' / 'testes_dev' / name).read_text(encoding='utf-8')
            self.assertNotRegex(source, r'(?<![\w.])(alert|confirm)\(')


if __name__ == '__main__':
    unittest.main()
