# Deve vir primeiro: o preview aponta todos os bancos (binds e caminhos fixos) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app import db_sqlite
from app.routes.sqe.registros import cadastro, lancamento

ROOT = Path(__file__).resolve().parents[1]
_REAL_DB_ROOT = str((ROOT / 'dbfiles').resolve()).lower()


class LancamentoLoteTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS['sqe']).resolve()).lower().startswith(_REAL_DB_ROOT))
        lancamento.ensure_input_retrabalho_table()
        lancamento.ensure_input_inspecao_table()
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute('DELETE FROM bd_inputdados_retrabalho')
            conn.execute('DELETE FROM bd_inputdados_inspecao')
            conn.commit()
        finally:
            conn.close()
        self.app = Flask(__name__)
        colaborador = patch.object(lancamento, '_current_colaborador', return_value='1234567 - FULANO')
        colaborador.start()
        self.addCleanup(colaborador.stop)

    def _post(self, view, payload):
        with self.app.test_request_context(method='POST', json=payload):
            response = view.__wrapped__()
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def _count(self, table):
        conn = db_sqlite.get_conn('sqe')
        try:
            return conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
        finally:
            conn.close()

    def test_same_lote_and_case_can_be_launched_again(self):
        base = {'selected_id': 'REP-001-26', 'code': 'R001', 'part_number': 'PN-1', 'part_name': 'PECA',
                'lote': 'CT1E25100001', 'lote_case': 'C1', 'predio': 'TRIM SHOP', 'marca': 'CHERY'}
        for _ in range(2):
            self.assertEqual(self._post(lancamento.sq_registros_lancamento_retrabalho_save, {**base, 'qtd': '3'})[0], 200)
            self.assertEqual(self._post(lancamento.sq_registros_lancamento_inspecao_save,
                                        {**base, 'qtd_ok': '5', 'qtd_ng': '1'})[0], 200)
        self.assertEqual(self._count('bd_inputdados_retrabalho'), 2)
        self.assertEqual(self._count('bd_inputdados_inspecao'), 2)
        self.assertFalse(hasattr(lancamento, '_has_matching_launch'))

    def test_national_part_lote_is_saved_as_typed(self):
        payload = {'selected_id': 'REP-002-26', 'code': 'R002', 'part_number': 'BR123', 'part_name': 'TAPETE',
                   'lote': 'QUALQUER-LOTE 77', 'lote_case': '', 'predio': 'FAI', 'marca': 'CHERY', 'qtd': '1'}
        self.assertEqual(self._post(lancamento.sq_registros_lancamento_retrabalho_save, payload)[0], 200)
        conn = db_sqlite.get_conn('sqe')
        try:
            self.assertEqual(conn.execute('SELECT lote FROM bd_inputdados_retrabalho').fetchone()[0], 'QUALQUER-LOTE 77')
        finally:
            conn.close()

    def test_activities_flag_national_part_numbers(self):
        activities = [{'part_number': 'br123 ', 'marca': 'CHERY'}, {'part_number': 'T1E-001', 'marca': 'CHERY'}]
        with patch.object(cadastro, 'ensure_cadastro_retr_insp_table'), \
             patch.object(cadastro, 'sync_cadastro_retr_insp_bp'), \
             patch.object(cadastro, 'sync_cadastro_activities_to_launches'), \
             patch.object(cadastro, '_list_cadastro_retr_insp', return_value=activities), \
             patch('app.routes.nacionais.banco_dados.get_nacionais_part_numbers', return_value={'BR123'}):
            with self.app.test_request_context():
                body = cadastro.sq_registros_cadastro_atividades.__wrapped__().get_json()
        self.assertEqual([item['is_nacional'] for item in body['atividades']], [True, False])

    def test_amostrais_parts_flag_national_part_numbers(self):
        from app.routes.sqe.registros import amostrais
        conn = db_sqlite.get_conn('banco_dados')
        try:
            conn.execute('DROP TABLE IF EXISTS job_teste_lote_V1')
            conn.execute('''CREATE TABLE job_teste_lote_V1 (seq, data_it, predio, aps, titulo_op, part_number, part_name_eng,
                            part_name, versao, estacao, lado, grupo_envio, range, qtd_carro, imagem_url, grau_peca)''')
            conn.executemany('INSERT INTO job_teste_lote_V1 (part_number, part_name) VALUES (?, ?)',
                             [('BR123', 'TAPETE'), ('T1E-001', 'PAINEL')])
            conn.commit()
        finally:
            conn.close()
        with patch.object(amostrais, '_resolve_job_prefix', return_value='job_teste_lote_'), \
             patch.object(amostrais, 'list_version_tables', return_value=['job_teste_lote_V1']), \
             patch.object(amostrais, '_matching_nc_job_rows', return_value=[]), \
             patch('app.routes.nacionais.banco_dados.get_nacionais_part_numbers', return_value={'BR123'}):
            with self.app.test_request_context('/?marca=chery&modelo=tiggo7&versao=V1'):
                body = amostrais.sq_registros_amostrais_job_pecas.__wrapped__().get_json()
        self.assertEqual({item['part_number']: item['is_nacional'] for item in body['items']}, {'BR123': True, 'T1E-001': False})

    def test_amostrais_frontend_frees_lote_for_national_part(self):
        script = (ROOT / 'static' / 'js' / 'sqe' / 'registros' / 'amostrais.js').read_text(encoding='utf-8')
        self.assertIn('validateLoteByMarca(state.marca, state.modelo, payload.lote, isNationalPart(state.selected))', script)
        self.assertLess(script.index("brand.includes('HYUNDAI')"), script.index('if (nationalPart) return'))
        self.assertLess(script.index('if (nationalPart) return'), script.index("if (!lot) return 'Lote é obrigatório.'"))

    def test_frontend_frees_lote_for_national_part(self):
        script = (ROOT / 'static' / 'js' / 'sqe' / 'registros' / 'lancamento.js').read_text(encoding='utf-8')
        self.assertIn('function isLoteFree()', script)
        self.assertIn('validateLoteByMarca(marca, modelo, lote, isNationalPart(state.selected))', script)
        # Hyundai continua bloqueada mesmo com PN nacional: a regra vem antes da liberação do lote.
        self.assertLess(script.index("brand.includes('HYUNDAI')"), script.index('if (nationalPart) return'))

    def test_lote_help_matches_validation(self):
        template = (ROOT / 'templates' / 'sqe' / 'registros' / 'lancamento.html').read_text(encoding='utf-8')
        script = (ROOT / 'static' / 'js' / 'sqe' / 'registros' / 'lancamento.js').read_text(encoding='utf-8')
        self.assertIn('const re = /^LOT\\d{3}$/;', script)
        self.assertIn('Changan: LOT + 3 números', template)
        self.assertNotIn('XXXXXYYYYYYYY', template)

    def test_submit_button_restores_icon_markup(self):
        script = (ROOT / 'static' / 'js' / 'sqe' / 'registros' / 'lancamento.js').read_text(encoding='utf-8')
        self.assertIn('submitBtn.innerHTML = originalSubmitHtml', script)
        self.assertNotIn('submitBtn.textContent', script)


if __name__ == '__main__':
    unittest.main()
