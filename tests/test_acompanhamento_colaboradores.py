"""Acompanhamento de inspetores e recuperadores: lançamentos, horas apontadas e acessos (sem bancos reais)."""
from scripts.preview_system_ui import app as preview_app  # noqa: I001  (deve vir primeiro: bancos temporários, nunca dbfiles/)

import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest import mock

from app.routes.dashboards import acompanhamento_colaboradores as dash
from app.routes.dashboards.acompanhamento_colaboradores import _period, _read_access, _read_launches, _report
from app.routes.usuarios import bd_usuarios

START, END = date(2026, 10, 1), date(2026, 10, 2)


def _roster():
    return [
        {'key': 'id:1', 'matricula': 1, 'name': '0000001 - Ana', 'bare_name': 'Ana', 'sector': 'QA', 'cargo': 'INSPETOR', 'role': 'inspetor', 'turno': '1°'},
        {'key': 'id:2', 'matricula': 2, 'name': '0000002 - Bruno', 'bare_name': 'Bruno', 'sector': 'QA', 'cargo': 'RECUPERADOR', 'role': 'recuperador', 'turno': '2°'},
        {'key': 'id:3', 'matricula': 3, 'name': '0000003 - Carla', 'bare_name': 'Carla', 'sector': 'QA', 'cargo': 'INSPETOR II', 'role': 'inspetor', 'turno': ''},
    ]


class SourcesTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        self.conn.executescript("""
            CREATE TABLE bd_inputdados_inspecao (id INTEGER PRIMARY KEY, data TEXT, colaborador TEXT, qtd_ok TEXT, qtd_ng TEXT, qtd_ttl TEXT, tempo TEXT, part_number TEXT, predio TEXT);
            CREATE TABLE bd_inputdados_retrabalho (id INTEGER PRIMARY KEY, data TEXT, colaborador TEXT, qtd TEXT, tempo TEXT, part_number TEXT, predio TEXT);
            CREATE TABLE bd_atividades_amostrais (id INTEGER PRIMARY KEY, data TEXT, colaborador TEXT, qtd TEXT, part_number TEXT, predio TEXT);
            CREATE TABLE id_ckd (id INTEGER PRIMARY KEY, data TEXT, emitted_at TEXT, colaborador TEXT, qtde INTEGER, bqr TEXT, status_registro TEXT, predio TEXT);
            CREATE TABLE id_subpartes (id INTEGER PRIMARY KEY, "Data" TEXT, emitted_at TEXT, "Colaborador" TEXT, "Qtd_Subparte" INTEGER, "BQR" TEXT, status_registro TEXT);
            INSERT INTO bd_inputdados_inspecao VALUES (1, '01/10/2026 07:10', '0000001 - Ana', '110', '10', '120', '00:00:30', 'PN-1', 'WH01');
            INSERT INTO bd_inputdados_inspecao VALUES (2, '01/10/2026 15:40', '0000001 - Ana', '60', '0', '', '00:01:00', 'PN-2', 'WH01');
            INSERT INTO bd_inputdados_inspecao VALUES (3, '02/10/2026 08:00', '0000001 - Ana', '30', '0', '30', '', 'PN-3', 'PRÉDIO 11');
            INSERT INTO bd_inputdados_inspecao VALUES (4, '31/09/2026 08:00', '0000001 - Ana', '1', '0', '1', '00:00:30', 'PN-X', 'WH01');
            INSERT INTO bd_inputdados_retrabalho VALUES (1, '01/10/2026 09:00', '0000002 - Bruno', '15', '00:02:00', 'PN-4', 'BODY SHOP');
            INSERT INTO bd_inputdados_retrabalho VALUES (2, '02/10/2026 09:00', '0000002 - Bruno', '1000', '00:02:00', 'PN-5', 'BODY SHOP');
            INSERT INTO bd_inputdados_retrabalho VALUES (3, '02/10/2026 10:00', '0009999 - Analista', '5', '00:02:00', 'PN-6', 'BODY SHOP');
            INSERT INTO bd_atividades_amostrais VALUES (1, '02/10/2026 09:00', 'Ana', '3', 'PN-7', 'WH01');
            INSERT INTO id_ckd VALUES (1, '01/10/2026', '2026-10-01 11:00:00', '0000001 - Ana', 1, 'CH-BQRI-1', 'ATIVO', 'WH01');
            INSERT INTO id_ckd VALUES (2, '01/10/2026', '2026-10-01 12:00:00', '0000001 - Ana', 1, 'CH-BQRI-2', 'CANCELADO', 'WH01');
            INSERT INTO id_subpartes VALUES (1, '01/10/2026', '01/10/2026 11:30', '0000001 - Ana', 1, 'CH-BQRI-1', 'ATIVO');
        """)
        self.launches = _read_launches(self.conn, START, END)

    def report(self, **kwargs):
        options = dict(roster=_roster(), today=END)
        options.update(kwargs)
        return _report(self.launches, START, END, **options)

    def card(self, report, name):
        return next(card for card in report['cards'] if card['bare_name'] == name)

    def test_sources_skip_cancelled_duplicate_bqr_and_invalid_dates(self):
        kinds = [item['kind'] for item in self.launches]
        self.assertEqual(kinds.count('bqr'), 1)  # cancelado fora; mesmo BQR em sub-partes não repete
        self.assertEqual(kinds.count('inspecao'), 3)  # 31/09 inválido ignorado

    def test_only_inspectors_and_recuperadores_are_tracked(self):
        report = self.report()
        self.assertEqual(sorted(card['bare_name'] for card in report['cards']), ['Ana', 'Bruno', 'Carla'])
        self.assertEqual(report['team']['counts']['retrabalho'], 2)  # lançamento do analista fica de fora

    def test_hours_counts_and_rates(self):
        report = self.report()
        ana = self.card(report, 'Ana')
        # 120 x 30 s + 60 x 60 s = 2 h; o lançamento sem tempo não soma horas nem entra em peças/h.
        self.assertAlmostEqual(ana['hours'], 2.0)
        self.assertEqual(ana['counts'], {'inspecao': 3, 'retrabalho': 0, 'rota': 0, 'atendimento': 0, 'amostrais': 1, 'bqr': 1})
        self.assertEqual((ana['inspected'], ana['ng']), (210, 10))
        self.assertAlmostEqual(ana['insp_rate'], 90.0)
        self.assertEqual(ana['missing_std'], 1)
        self.assertEqual(ana['active_days'], 2)
        self.assertAlmostEqual(ana['window_minutes'], (510 + 60) / 2)  # 07:10-15:40 e 08:00-09:00 (amostral)
        bruno = self.card(report, 'Bruno')
        self.assertAlmostEqual(bruno['hours'], 0.5)  # 1000 x 2 min (33 h 20) é atípico e fica fora
        self.assertEqual((bruno['atypical'], bruno['reworked']), (1, 1015))
        self.assertEqual(report['team']['counts']['bqr'], 1)
        self.assertAlmostEqual(report['team']['hours'], 2.5)

    def test_person_without_launches_has_no_rates(self):
        carla = self.card(self.report(), 'Carla')
        self.assertEqual(carla['launches'], 0)
        self.assertIsNone(carla['hours_per_day'])
        self.assertIsNone(carla['insp_rate'])
        self.assertIsNone(carla['last_launch'])

    def test_access_days_logins_and_days_without_access(self):
        access = {
            'daily': {1: {'2026-10-01': {'logins': 2, 'hits': 5}, '2026-10-02': {'logins': 0, 'hits': 3}},
                      2: {'2026-10-01': {'logins': 1, 'hits': 0}}},
            'last': {1: '2026-10-02 08:15:00', 2: '2026-09-25 17:00:00'},
            'tracked_since': '2026-09-20',
        }
        report = self.report(access=access)
        ana, bruno, carla = (self.card(report, name) for name in ('Ana', 'Bruno', 'Carla'))
        self.assertEqual((ana['access_days'], ana['logins'], ana['days_without_access'], ana['access_tone']), (2, 2, 0, 'today'))
        self.assertEqual(ana['last_access'], '02/10/2026 08:15')
        self.assertEqual((bruno['access_days'], bruno['days_without_access'], bruno['access_tone']), (1, 7, 'stale'))
        self.assertEqual((carla['days_without_access'], carla['access_tone']), (None, 'never'))
        self.assertEqual(report['team']['access_today'], 1)
        self.assertEqual(report['team']['access_stale'], 2)
        self.assertEqual([day['people_access'] for day in report['days']], [2, 1])

    def test_filters_and_sorting(self):
        self.assertEqual([c['bare_name'] for c in self.report(role='recuperador')['cards']], ['Bruno'])
        self.assertEqual([c['bare_name'] for c in self.report(turno='Sem turno')['cards']], ['Carla'])
        self.assertEqual([c['bare_name'] for c in self.report(search='ana')['cards']], ['Ana'])
        in_building = self.card(self.report(building='PRÉDIO 11'), 'Ana')
        self.assertEqual(in_building['counts']['inspecao'], 1)
        self.assertEqual([c['bare_name'] for c in self.report(sort='nome')['cards']], ['Ana', 'Bruno', 'Carla'])
        self.assertEqual(self.report(role='x', turno='y', sort='z')['selected_role'], '')

    def test_period_limits(self):
        today = date(2026, 9, 30)
        with self.assertRaises(ValueError):
            _period({'inicio': '2026-01-01', 'fim': '2026-09-30'}, today)
        with self.assertRaises(ValueError):
            _period({'inicio': '2026-09-30', 'fim': '2026-09-29'}, today)
        self.assertEqual(_period({}, today), (date(2026, 9, 1), today))

    def test_page_renders(self):
        from flask import render_template
        report = self.report()
        with preview_app.test_request_context('/dashboards/acompanhamento-colaboradores'):
            html = render_template(
                'dashboards/acompanhamento_colaboradores.html', system_name='dashboards', start='2026-10-01', end='2026-10-02',
                start_label='01/10/2026', end_label='02/10/2026', today_label='02/10/2026',
                filters={'role': '', 'turno': '', 'building': '', 'search': '', 'sort': 'horas'}, buildings=[], error=None,
                report=report, presets=[], kinds=dash.KINDS, kind_labels=dash.KIND_LABELS, timed_kinds=dash.TIMED_KINDS,
                sorts=dash.SORTS, roles=dash.ROLES,
                atypical_hours=12, fmt_hours=dash._fmt_hours, fmt_num=dash._fmt_num, fmt_date=dash._fmt_date)
        self.assertIn('Acompanhamento - Inspetores e Recuperadores', html)
        self.assertEqual(html.count('class="cd-card '), 3)
        self.assertEqual(html.count('class="cd-row '), 3)  # tabela e cards do mesmo conjunto
        self.assertIn('name="cargo" value="INSPETOR II"', html)
        self.assertIn('data-person-detail="id:1"', html)
        self.assertIn('Nunca acessou', html)


class RotasAtendimentoTest(unittest.TestCase):
    """Rotas (tempo cronometrado, horas) e Atendimento a Linha (tempo informado, minutos)."""

    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        self.conn.executescript("""
            CREATE TABLE bd_rotas_atividades_sqe (id INTEGER PRIMARY KEY, id_rota TEXT, part_number TEXT, predio TEXT, data TEXT,
                data_inicio TEXT, data_fim TEXT, status TEXT, qtd_ok INTEGER, qtd_ng INTEGER, colaborador TEXT, tempo_gasto REAL, usuario TEXT);
            CREATE TABLE bd_atendimento_linha (id INTEGER PRIMARY KEY, colaborador TEXT, data TEXT, predio TEXT, nome_solicitante TEXT,
                peca_inspecionada TEXT, resultado_inspecao TEXT, tempo_gasto_min REAL, usuario TEXT);
            INSERT INTO bd_rotas_atividades_sqe VALUES (1, 'Rota-001-26', 'PN-1', 'Predio 01', '2026-10-01', '2026-10-01 07:00:00', '2026-10-01 07:30:00', 'OK', 40, 0, '0000001 - Ana', 0.5, '1');
            INSERT INTO bd_rotas_atividades_sqe VALUES (2, 'Rota-002-26', 'PN-2', 'Predio 01', '2026-10-01', '2026-10-01 09:00:00', '2026-10-01 10:00:00', 'NG', 30, 5, '0000001 - Ana', 1.0, '1');
            INSERT INTO bd_rotas_atividades_sqe VALUES (3, 'Rota-003-26', 'PN-3', 'Predio 180', '2026-10-02', '2026-10-02 06:00:00', '2026-10-02 10:00:00', 'Não informado', 0, 0, '0000001 - Ana', 4.0, '1');
            INSERT INTO bd_rotas_atividades_sqe VALUES (4, 'Rota-004-26', 'PN-4', 'Predio 180', '2026-10-02', '2026-10-02 11:00:00', '', '', 0, 0, '0000001 - Ana', NULL, '1');
            INSERT INTO bd_rotas_atividades_sqe VALUES (5, 'Rota-005-26', 'PN-5', 'Predio 01', '2026-09-30', '2026-09-30 11:00:00', '2026-09-30 11:20:00', 'OK', 10, 0, '0000001 - Ana', 0.33, '1');
            INSERT INTO bd_atendimento_linha VALUES (1, '0000001 - Ana', '2026-10-01 08:00:00', 'Trim Shop', 'Líder', 'Pedal', 'Problema Fornecedor', 30, '1');
            INSERT INTO bd_atendimento_linha VALUES (2, '0000001 - Ana', '2026-10-02 08:10:00', 'WH180', 'Líder', 'Manta', 'Alarme Falso', 15, '1');
            INSERT INTO bd_atendimento_linha VALUES (3, '0000002 - Bruno', '2026-10-02 09:00:00', 'Body Shop', 'Líder', 'Porta', 'Problema Processo', '20,5', '2');
            INSERT INTO bd_atendimento_linha VALUES (4, '0009999 - Analista', '2026-10-02 09:30:00', 'Body Shop', 'Líder', 'Porta', 'Improcedente', 10, '9');
        """)
        self.launches = _read_launches(self.conn, START, END)

    def report(self, **kwargs):
        options = dict(roster=_roster(), today=END)
        options.update(kwargs)
        return _report(self.launches, START, END, **options)

    def card(self, report, name):
        return next(card for card in report['cards'] if card['bare_name'] == name)

    def test_sources_read_period_status_and_time(self):
        rotas = [item for item in self.launches if item['kind'] == 'rota']
        self.assertEqual(len(rotas), 4)  # 30/09 fora do período
        by_ref = {item['reference']: item for item in rotas}
        self.assertEqual((by_ref['Rota-001-26']['seconds'], by_ref['Rota-001-26']['quantity']), (1800, 40))
        self.assertEqual((by_ref['Rota-002-26']['ng'], by_ref['Rota-002-26']['detail']), (5, 'PN-2'))
        self.assertEqual((by_ref['Rota-003-26']['state'], by_ref['Rota-003-26']['seconds']), ('auto', 0))
        self.assertEqual(by_ref['Rota-004-26']['state'], 'andamento')
        self.assertEqual(by_ref['Rota-001-26']['clock'], 7 * 60)
        atend = {item['id']: item for item in self.launches if item['kind'] == 'atendimento'}
        self.assertEqual((atend[1]['seconds'], atend[1]['status'], atend[1]['reference']), (1800, 'Problema Fornecedor', 'Pedal'))
        self.assertEqual(atend[3]['seconds'], 1230)  # '20,5' min

    def test_hours_and_indicators_by_person(self):
        report = self.report()
        ana = self.card(report, 'Ana')
        self.assertEqual((ana['counts']['rota'], ana['counts']['atendimento']), (4, 2))
        # Rotas 0,5 h + 1 h (encerrada automaticamente e em andamento ficam fora); atendimento 30 + 15 min.
        self.assertAlmostEqual(ana['kind_hours']['rota'], 1.5)
        self.assertAlmostEqual(ana['kind_hours']['atendimento'], 0.75)
        self.assertAlmostEqual(ana['hours'], 2.25)
        self.assertEqual((ana['rota_pieces'], ana['rota_ng'], ana['rota_ng_routes']), (75, 5, 1))
        self.assertEqual((ana['rota_open'], ana['rota_auto']), (1, 1))
        self.assertEqual((ana['procedentes'], ana['procedentes_pct']), (1, 50.0))
        self.assertAlmostEqual(ana['atend_avg_min'], 22.5)
        self.assertEqual(ana['missing_std'], 0)  # rota/atendimento não dependem de tempo padrão
        self.assertEqual({part['kind'] for part in ana['mix']}, {'rota', 'atendimento'})
        flags = {item['reference']: item['flag'] for item in ana['items'] if item['kind'] == 'rota'}
        self.assertEqual((flags['Rota-003-26'], flags['Rota-004-26'], flags['Rota-001-26']), ('encerrada auto.', 'em andamento', ''))
        self.assertEqual(report['not_counted'], 1)
        team = report['team']
        self.assertEqual(team['counts']['atendimento'], 3)  # analista fora do acompanhamento
        self.assertEqual(team['procedentes'], 2)
        self.assertAlmostEqual(team['kind_hours']['atendimento'], (30 + 15 + 20.5) / 60)
        self.assertAlmostEqual(team['atend_avg_min'], (30 + 15 + 20.5) / 3)
        self.assertAlmostEqual(sum(day['seconds']['rota'] for day in report['days']), 5400)

    def test_building_cargo_filters_and_sorting(self):
        ana = self.card(self.report(building='Predio 01'), 'Ana')
        self.assertEqual((ana['counts']['rota'], ana['counts']['atendimento']), (2, 0))
        only_ii = self.report(cargos=['inspetor ii'])
        self.assertEqual([c['bare_name'] for c in only_ii['cards']], ['Carla'])
        self.assertEqual(only_ii['selected_cargos'], ['INSPETOR II'])
        both = self.report(cargos=['INSPETOR', 'RECUPERADOR', 'inexistente'])
        self.assertEqual(sorted(c['bare_name'] for c in both['cards']), ['Ana', 'Bruno'])
        self.assertEqual(self.report(cargos=['inexistente'])['selected_cargos'], [])
        self.assertEqual([c['bare_name'] for c in self.report(sort='rotas')['cards']][0], 'Ana')
        self.assertEqual([c['bare_name'] for c in self.report(sort='sem_lancamento')['cards']][0], 'Carla')
        self.assertEqual(self.card(self.report(), 'Carla')['days_without_launch'], 2)

    def test_buildings_include_new_sources(self):
        places = dash._read_buildings(self.conn)
        self.assertIn('Predio 180', places)
        self.assertIn('Trim Shop', places)


class AccessLogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / 'core.db')
        self.patches = [mock.patch.object(bd_usuarios, 'DB_PATH', self.db), mock.patch.object(bd_usuarios, '_SCHEMA_READY', False)]
        for patch in self.patches:
            patch.start()
        bd_usuarios.ensure_schema()

    def tearDown(self):
        for patch in reversed(self.patches):
            patch.stop()
        self.tmp.cleanup()

    def rows(self):
        with closing(sqlite3.connect(self.db)) as conn:
            return conn.execute('SELECT matricula, dia, logins, hits FROM user_access_daily ORDER BY dia').fetchall()

    def test_presence_and_login_accumulate_per_day(self):
        with mock.patch.object(bd_usuarios, 'brasilia_timestamp', return_value='2026-10-01 08:00:00'):
            bd_usuarios.touch_online_user(7, {'Nome': 'Ana'})
            bd_usuarios.touch_online_user(7, {'Nome': 'Ana'})
            bd_usuarios.record_login(7)
        with mock.patch.object(bd_usuarios, 'brasilia_timestamp', return_value='2026-10-02 09:30:00'):
            bd_usuarios.record_login(7)
        self.assertEqual(self.rows(), [(7, '2026-10-01', 1, 2), (7, '2026-10-02', 1, 0)])

    def test_record_login_never_raises(self):
        with mock.patch.object(bd_usuarios, '_get_conn', side_effect=sqlite3.OperationalError('locked')):
            bd_usuarios.record_login(7)  # não pode impedir o login

    def test_read_access_combines_daily_log_and_last_session(self):
        with mock.patch.object(bd_usuarios, 'brasilia_timestamp', return_value='2026-10-01 08:00:00'):
            bd_usuarios.touch_online_user(7, {'Nome': 'Ana'})
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("INSERT INTO user_sessions (matricula, nome, since, last_seen) VALUES (8, 'Bruno', '2026-09-01 07:00:00', '2026-09-28 16:00:00')")
            conn.commit()
        with mock.patch.object(dash, 'get_db_path', return_value=self.db):
            access = _read_access(START, END)
        self.assertEqual(access['daily'][7]['2026-10-01'], {'logins': 0, 'hits': 1})
        self.assertEqual(access['last'][8], '2026-09-28 16:00:00')
        self.assertEqual(access['tracked_since'], '2026-10-01')

    def test_login_route_counts_without_blocking(self):
        source = (Path(__file__).resolve().parents[1] / 'app/routes/auth.py').read_text(encoding='utf-8')
        block = source[source.index("session['username'] = user['username']"):source.index("flash('Login realizado com sucesso.'")]
        self.assertIn("record_login(int(user['username']))", block)
        self.assertIn('except Exception:', block)


if __name__ == '__main__':
    unittest.main()
