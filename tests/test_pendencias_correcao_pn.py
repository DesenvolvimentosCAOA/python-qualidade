"""Pendências SQE e LOG: correção de Part Number (fluxo de seleção) e Quantidade refletida em todas as bases."""
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001  (deve vir primeiro: bancos temporários)

import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from flask import Flask

from app import bqr_corrections as bc
from app.db_sqlite import get_db_path
from app.routes import bp
from app.routes.logistica.administrativo import lista_mestra as log_lm
from app.routes.logistica.reclamacoes import id as log_id, pendencias as log_pend
from app.routes.sqe.administrativo import lista_mestra as sqe_lm
from app.routes.sqe.galpao import estoque, saidas
from app.routes.sqe.reclamacoes import id as sqe_id, pendencias as sqe_pend

ROOT = Path(__file__).resolve().parents[1]
PART = {'marca': 'chery', 'carro': 'Tiggo 7', 'versao': 'T1E ADAS', 'modelo': 'T1E ADAS',
        'part_number': 'J60-NOVO', 'part_name': 'PARA-CHOQUE NOVO', 'tables': ['job_chery_tiggo7_T1E_ADAS']}
REAL_PART_EXISTS = bc._part_exists_in_tables
PENDING_PN = '[{"tipo_pendencia": "INFO_INCORRETA", "itens_pendencia": ["part_number", "qtde"]}]'


def _rows(bind, sql, *params):
    with closing(sqlite3.connect(get_db_path(bind))) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(sql, params)]


def _cleanup_bqr(test, bqr):
    """Remove o que o teste inseriu (o preview semeia o estoque temporário com IDs fixos)."""
    def cleanup():
        with closing(sqlite3.connect(get_db_path('sqe'))) as conn:
            for table, column in (('id_ckd', 'bqr'), ('bd_sqe_lm_reposicao', '"BQR"'), ('bd_galpao_estoque', 'bqr'), ('pendencias_sqe', 'bqr')):
                if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                    conn.execute(f'DELETE FROM {table} WHERE {column}=?', (bqr,))
            conn.commit()
        with closing(log_id._get_conn()) as conn:
            for table, column in (('id_logistica', 'bqr'), ('bd_log_lm_reposicao', '"BQR"'), (log_pend.PENDENCIAS_TABLE, 'bqr')):
                if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                    conn.execute(f'DELETE FROM {table} WHERE {column}=?', (bqr,))
            conn.commit()
    test.addCleanup(cleanup)


class BuildUpdatesTests(unittest.TestCase):
    def setUp(self):
        patches = [mock.patch.object(bc, '_part_exists_in_tables', return_value=True),
                   mock.patch.object(bc, '_is_pn_nacional', return_value=False)]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def build(self, payload, bqr='CH-BQRC-5-26', marca='CHERY', pending=('part_number', 'qtde')):
        return bc.build_updates(payload, {'bqr': bqr, 'marca': marca}, set(pending))

    def test_part_and_quantity(self):
        updates = self.build({'part': PART, 'qtde': '4'})
        self.assertEqual(updates, {'part_number': 'J60-NOVO', 'part_name': 'PARA-CHOQUE NOVO', 'modelo': 'T1E ADAS', 'qtde': 4})

    def test_only_items_requested_by_the_pendencia(self):
        with self.assertRaisesRegex(bc.CorrectionError, 'Part Number'):
            self.build({'part': PART}, pending=('qtde',))
        with self.assertRaisesRegex(bc.CorrectionError, 'Quantidade'):
            self.build({'qtde': 3}, pending=('part_number',))
        with self.assertRaises(bc.CorrectionError):
            self.build({})

    def test_quantity_validation(self):
        for value in ('0', '-2', 'abc', str(bc.MAX_QTDE + 1)):
            with self.assertRaises(bc.CorrectionError, msg=value):
                self.build({'qtde': value})

    def test_brand_must_match_bqr(self):
        with self.assertRaisesRegex(bc.CorrectionError, 'marca CHERY'):
            self.build({'part': {**PART, 'marca': 'changan'}})

    def test_part_must_exist_in_job(self):
        with mock.patch.object(bc, '_part_exists_in_tables', return_value=False):
            with self.assertRaisesRegex(bc.CorrectionError, 'não foi encontrada'):
                self.build({'part': PART})

    def test_nacional_consistency_with_bqr_prefix(self):
        with mock.patch.object(bc, '_is_pn_nacional', return_value=True):
            with self.assertRaisesRegex(bc.CorrectionError, 'NBR'):
                self.build({'part': PART})  # BQR CH- não aceita PN nacional
            self.assertEqual(self.build({'part': {**PART, 'marca': 'changan'}}, bqr='NBR-12-26', marca='NACIONAL')['part_number'], 'J60-NOVO')
        with self.assertRaisesRegex(bc.CorrectionError, 'nacional'):
            self.build({'part': PART}, bqr='NBR-12-26', marca='NACIONAL')

    def test_job_table_allowlist(self):
        with mock.patch('app.routes.banco_dados.api._allowed_tables', return_value=['job_chery_x']):
            self.assertFalse(REAL_PART_EXISTS('J1', ['job_chery_x; DROP TABLE x', 'outra']))


class ApplySqeTests(unittest.TestCase):
    BQR = 'CH-BQRC-901-26'

    def setUp(self):
        sqe_id.ensure_id_ckd_tables()
        estoque.ensure_bd_galpao_estoque_table()
        _cleanup_bqr(self, ApplySqeTests.BQR)
        saidas.ensure_bd_galpao_saidas_table()
        with closing(sqlite3.connect(get_db_path('sqe'))) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            sqe_lm._ensure_master_table_on_cursor(cur, 'reposicao')
            cur.execute("DELETE FROM id_ckd WHERE bqr=?", (ApplySqeTests.BQR,))
            cur.execute("INSERT INTO id_ckd (bqr, tipo_id, marca, modelo, part_number, part_name, qtde, status_registro) VALUES (?,?,?,?,?,?,?,?)",
                        (ApplySqeTests.BQR, 'REPOSIÇÃO', 'CHERY', 'T19 FL2', 'J60-VELHO', 'PECA VELHA', 2, 'ATIVO'))
            cur.execute('DELETE FROM bd_sqe_lm_reposicao WHERE "BQR"=?', (ApplySqeTests.BQR,))
            cur.execute('INSERT INTO bd_sqe_lm_reposicao ("BQR", "Marca", "Tipo", "Part Number", "Part Name", "Qtde") VALUES (?,?,?,?,?,?)',
                        (ApplySqeTests.BQR, 'CHERY', 'REPOSIÇÃO', 'J60-VELHO', 'PECA VELHA', 2))
            cur.execute('DELETE FROM bd_galpao_estoque WHERE bqr=?', (ApplySqeTests.BQR,))
            cur.execute('INSERT INTO bd_galpao_estoque (bqr, part_number, part_name, qtde, tipo, coletado) VALUES (?,?,?,?,?,?)',
                        (ApplySqeTests.BQR, 'J60-VELHO', 'PECA VELHA', 2, 'REPOSIÇÃO', 'SIM'))
            conn.commit()

    def test_correction_reaches_registro_lista_mestra_and_estoque(self):
        totals = bc.apply_sqe(ApplySqeTests.BQR, {'part_number': 'J60-NOVO', 'part_name': 'PECA NOVA', 'modelo': 'T1E ADAS', 'qtde': 5})
        self.assertGreaterEqual(totals['id_ckd'], 1)
        self.assertGreaterEqual(totals['listas_mestras'], 1)
        self.assertGreaterEqual(totals['galpao'], 1)
        record = _rows('sqe', 'SELECT * FROM id_ckd WHERE bqr=?', ApplySqeTests.BQR)[0]
        self.assertEqual((record['part_number'], record['part_name'], record['modelo'], record['qtde']), ('J60-NOVO', 'PECA NOVA', 'T1E ADAS', 5))
        self.assertIn('J60-NOVO', record['titulo_concatenado'] or '')
        master = _rows('sqe', 'SELECT * FROM bd_sqe_lm_reposicao WHERE "BQR"=?', ApplySqeTests.BQR)[0]
        self.assertEqual((master['Part Number'], master['Part Name'], str(master['Qtde'])), ('J60-NOVO', 'PECA NOVA', '5'))
        stock = _rows('sqe', 'SELECT * FROM bd_galpao_estoque WHERE bqr=?', ApplySqeTests.BQR)[0]
        self.assertEqual((stock['part_number'], stock['part_name'], int(stock['qtde'])), ('J60-NOVO', 'PECA NOVA', 5))


class ApplyLogisticaTests(unittest.TestCase):
    BQR = 'CH-LQRC-901-26'

    def setUp(self):
        log_id.ensure_id_logistica_tables()
        estoque.ensure_bd_galpao_estoque_table()
        _cleanup_bqr(self, ApplyLogisticaTests.BQR)
        with closing(log_id._get_conn()) as conn:
            cur = conn.cursor()
            log_lm._ensure_master_table_on_cursor(cur, 'reposicao')
            cur.execute('DELETE FROM id_logistica WHERE bqr=?', (ApplyLogisticaTests.BQR,))
            cur.execute("INSERT INTO id_logistica (bqr, tipo_id, marca, modelo, part_number, part_name, qtde, status_registro, Titulo_concatenado) VALUES (?,?,?,?,?,?,?,?,?)",
                        (ApplyLogisticaTests.BQR, 'LOG C', 'CHERY', 'T19 FL2', 'J60-VELHO', 'PECA VELHA', 2, 'ATIVO', f'{ApplyLogisticaTests.BQR} J60-VELHO PECA VELHA'))
            cur.execute('DELETE FROM bd_log_lm_reposicao WHERE "BQR"=?', (ApplyLogisticaTests.BQR,))
            cur.execute('INSERT INTO bd_log_lm_reposicao ("BQR", "Marca", "Tipo", "Part Number", "Part Name", "Qtde") VALUES (?,?,?,?,?,?)',
                        (ApplyLogisticaTests.BQR, 'CHERY', 'LOG C', 'J60-VELHO', 'PECA VELHA', 2))
            conn.commit()
        with closing(sqlite3.connect(get_db_path('sqe'))) as conn:
            conn.execute('DELETE FROM bd_galpao_estoque WHERE bqr=?', (ApplyLogisticaTests.BQR,))
            conn.execute('INSERT INTO bd_galpao_estoque (bqr, part_number, part_name, qtde, tipo, coletado) VALUES (?,?,?,?,?,?)',
                         (ApplyLogisticaTests.BQR, 'J60-VELHO', 'PECA VELHA', 2, 'LOG C', 'SIM'))
            conn.commit()

    def log_rows(self, sql):
        with closing(log_id._get_conn()) as conn:
            return [dict(row) for row in conn.execute(sql, (self.BQR,))]

    def test_correction_reaches_log_registro_lista_mestra_and_sqe_estoque(self):
        totals = bc.apply_logistica(self.BQR, {'part_number': 'J60-NOVO', 'part_name': 'PECA NOVA', 'modelo': 'T1E ADAS', 'qtde': 7})
        self.assertEqual((totals['id_logistica'], totals['listas_mestras'], totals['galpao']), (1, 1, 1))
        record = self.log_rows('SELECT * FROM id_logistica WHERE bqr=?')[0]
        self.assertEqual((record['part_number'], record['modelo'], record['qtde']), ('J60-NOVO', 'T1E ADAS', 7))
        self.assertEqual(record['Titulo_concatenado'], f'{self.BQR} J60-NOVO PECA NOVA')
        master = self.log_rows('SELECT * FROM bd_log_lm_reposicao WHERE "BQR"=?')[0]
        self.assertEqual((master['Part Number'], str(master['Qtde'])), ('J60-NOVO', '7'))
        stock = _rows('sqe', 'SELECT * FROM bd_galpao_estoque WHERE bqr=?', self.BQR)[0]
        self.assertEqual((stock['part_number'], int(stock['qtde'])), ('J60-NOVO', 7))

    def test_failure_in_sqe_rolls_back_logistica(self):
        with mock.patch('app.routes.sqe.administrativo.registros._update_galpao_for_bqr', side_effect=sqlite3.OperationalError('locked')):
            with self.assertRaises(sqlite3.OperationalError):
                bc.apply_logistica(self.BQR, {'qtde': 9})
        self.assertEqual(self.log_rows('SELECT qtde FROM id_logistica WHERE bqr=?')[0]['qtde'], 2)


class RouteTests(unittest.TestCase):
    """Rotas /corrigir: pendência aberta obrigatória, permissão de página e resposta com o registro novo."""

    def setUp(self):
        self.app = Flask(__name__, template_folder=str(ROOT / 'templates'))
        self.app.secret_key = 'test-only'
        self.app.register_blueprint(bp)
        self.client = self.app.test_client()
        with self.client.session_transaction() as sess:
            sess.update(user_id=1, username='0000000', perfil='Administrador')
        for patch in (mock.patch('app.routes.user_can_access', return_value=True),
                      mock.patch.object(sqe_pend, '_can_manage_all_current_ids', return_value=True),
                      mock.patch.object(log_pend, '_can_manage_all_current_ids', return_value=True),
                      mock.patch.object(bc, '_part_exists_in_tables', return_value=True),
                      mock.patch.object(bc, '_is_pn_nacional', return_value=False)):
            patch.start()
            self.addCleanup(patch.stop)
        ApplySqeTests.setUp(self)
        sqe_pend.ensure_pendencias_table()
        with closing(sqlite3.connect(get_db_path('sqe'))) as conn:
            conn.execute('DELETE FROM pendencias_sqe WHERE bqr=?', (ApplySqeTests.BQR,))
            conn.execute('INSERT INTO pendencias_sqe (bqr, tipo_pendencia, item_pendencia, pendencias_json, status) VALUES (?,?,?,?,?)',
                         (ApplySqeTests.BQR, 'INFO_INCORRETA', 'part_number', PENDING_PN, 'ABERTA'))
            conn.commit()
        self.BQR = ApplySqeTests.BQR

    def test_sqe_corrigir(self):
        response = self.client.post('/sqe/reclamacoes/pendencias/corrigir', json={'bqr': self.BQR, 'part': PART, 'qtde': 3})
        data = response.get_json()
        self.assertEqual(response.status_code, 200, data)
        self.assertEqual((data['record']['part_number'], data['record']['qtde']), ('J60-NOVO', 3))
        got = self.client.get(f'/sqe/reclamacoes/pendencias/get?bqr={self.BQR}').get_json()
        self.assertEqual(got['record']['part_name'], 'PARA-CHOQUE NOVO')

    def test_sqe_corrigir_requires_open_pendencia(self):
        with closing(sqlite3.connect(get_db_path('sqe'))) as conn:
            conn.execute("UPDATE pendencias_sqe SET status='FECHADA' WHERE bqr=?", (self.BQR,))
            conn.commit()
        response = self.client.post('/sqe/reclamacoes/pendencias/corrigir', json={'bqr': self.BQR, 'qtde': 3})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(_rows('sqe', 'SELECT qtde FROM id_ckd WHERE bqr=?', self.BQR)[0]['qtde'], 2)

    def test_permission_denied_without_page_access(self):
        with mock.patch('app.routes.user_can_access', return_value=False):
            response = self.client.post('/sqe/reclamacoes/pendencias/corrigir', json={'bqr': self.BQR, 'qtde': 3})
        self.assertEqual(response.status_code, 403)

    def test_log_corrigir(self):
        ApplyLogisticaTests.setUp(self)
        log_pend.ensure_pendencias_table()
        bqr = ApplyLogisticaTests.BQR
        with closing(log_id._get_conn()) as conn:
            conn.execute(f'DELETE FROM {log_pend.PENDENCIAS_TABLE} WHERE bqr=?', (bqr,))
            conn.execute(f'INSERT INTO {log_pend.PENDENCIAS_TABLE} (bqr, tipo_pendencia, item_pendencia, pendencias_json, status) VALUES (?,?,?,?,?)',
                         (bqr, 'INFO_INCORRETA', 'qtde', '[{"tipo_pendencia": "INFO_INCORRETA", "itens_pendencia": ["qtde"]}]', 'ABERTA'))
            conn.commit()
        response = self.client.post('/logistica/reclamacoes/pendencias/corrigir', json={'bqr': bqr, 'qtde': 11})
        self.assertEqual(response.status_code, 200, response.get_json())
        refused = self.client.post('/logistica/reclamacoes/pendencias/corrigir', json={'bqr': bqr, 'part': PART})
        self.assertEqual(refused.status_code, 400)  # a pendência não pede Part Number


class WiringTests(unittest.TestCase):
    def test_permissions_and_front_end(self):
        from app.nav import ENDPOINT_ACCESS
        self.assertEqual(ENDPOINT_ACCESS['main.sq_reclamacoes_pendencias_corrigir']['pagina'], ENDPOINT_ACCESS['main.sq_reclamacoes_pendencias']['pagina'])
        self.assertEqual(ENDPOINT_ACCESS['main.log_reclamacoes_pendencias_corrigir']['pagina'], ENDPOINT_ACCESS['main.log_reclamacoes_pendencias']['pagina'])
        for endpoint in ('main.api_list_rows', 'main.api_check_nacionais'):
            pages = {rule['pagina'] for rule in ENDPOINT_ACCESS[endpoint].get('any_of', [])}
            self.assertIn(ENDPOINT_ACCESS['main.sq_reclamacoes_pendencias']['pagina'], pages)
        for template, box, js in (('templates/sqe/reclamacoes/pendencias.html', 'pendencias-correcao', 'static/js/sqe/reclamacao/pendencias.js'),
                                  ('templates/logistica/reclamacoes/pendencias.html', 'log-pendencias-correcao', 'static/js/logistica/reclamacao/pendencias.js')):
            html = (ROOT / template).read_text(encoding='utf-8')
            script = (ROOT / js).read_text(encoding='utf-8')
            self.assertIn(f'id="{box}"', html)
            self.assertIn('js/reclamacoes/part_picker.js', html)
            self.assertIn('QappPendenciaCorrecao?.render', script)
            self.assertIn("value: 'part_number'", script)
        self.assertIn('part_number', sqe_pend.PENDENCIA_FIELD_ITEMS)
        self.assertIn('part_number', log_pend.PENDENCIA_FIELD_ITEMS)
        picker = (ROOT / 'static/js/reclamacoes/part_picker.js').read_text(encoding='utf-8')
        self.assertIn("job_nc_chery", picker)  # peças NC (não cadastradas no JOB oficial) continuam selecionáveis


if __name__ == '__main__':
    unittest.main()
