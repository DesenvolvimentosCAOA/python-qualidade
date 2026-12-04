# Deve vir primeiro: o preview aponta todos os bancos (binds e caminhos fixos) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app import db_sqlite
from app.routes.nacionais import banco_dados as nacionais_db
from app.routes.sqe.registros import cadastro, lancamento

ROOT = Path(__file__).resolve().parents[1]
_REAL_ROOTS = [str((ROOT / 'dbfiles').resolve()).lower(), str((ROOT.parent / 'dbfiles').resolve()).lower()]
NC_NACIONAL = 'SEA0000014'  # peça não cadastrada (job_nc_chery) que está no Job Allotment Nacional


def _is_real(path) -> bool:
    resolved = str(Path(path).resolve()).lower()
    return any(resolved.startswith(root) for root in _REAL_ROOTS)


class NacionalNcMarcaTest(unittest.TestCase):
    def setUp(self):
        for bind in ('sqe', 'nacionais'):
            self.assertFalse(_is_real(db_sqlite._BINDS[bind]), bind)
        self.assertFalse(_is_real(nacionais_db.DB_PATH))
        nacionais_db.ensure_job_nacionais_table()
        conn = db_sqlite.get_conn('nacionais')
        try:
            conn.execute('DELETE FROM job_nacionais')
            conn.execute('INSERT INTO job_nacionais (part_number, part_name) VALUES (?, ?)', (f' {NC_NACIONAL.lower()} ', 'TAPETE'))
            conn.commit()
        finally:
            conn.close()
        cadastro.ensure_cadastro_retr_insp_table()
        lancamento.ensure_input_retrabalho_table()
        lancamento.ensure_input_inspecao_table()
        conn = db_sqlite.get_conn('sqe')
        try:
            for table in ('bd_cadastro_retr_insp', 'bd_inputdados_retrabalho', 'bd_inputdados_inspecao'):
                conn.execute(f'DELETE FROM {table}')
            conn.commit()
        finally:
            conn.close()
        self.app = Flask(__name__)
        colaborador = patch.object(lancamento, '_current_colaborador', return_value='1234567 - FULANO')
        colaborador.start()
        self.addCleanup(colaborador.stop)

    def _call(self, view, method='POST', payload=None, **kwargs):
        with self.app.test_request_context(method=method, json=payload):
            response = view.__wrapped__(**kwargs)
        body, status = response if isinstance(response, tuple) else (response, response.status_code)
        return status, body.get_json()

    def _value(self, sql):
        conn = db_sqlite.get_conn('sqe')
        try:
            return conn.execute(sql).fetchone()[0]
        finally:
            conn.close()

    def test_resolve_marca_nacional(self):
        self.assertEqual(nacionais_db.resolve_marca_nacional(NC_NACIONAL, 'chery'), 'NACIONAL')
        self.assertEqual(nacionais_db.resolve_marca_nacional(f'  {NC_NACIONAL.lower()}', 'CHERY'), 'NACIONAL')
        self.assertEqual(nacionais_db.resolve_marca_nacional('T1E-0001', 'CHERY'), 'CHERY')
        self.assertEqual(nacionais_db.resolve_marca_nacional('', 'CHANGAN'), 'CHANGAN')

    def test_cadastro_save_and_update_force_nacional(self):
        payload = {'tipo': 'retrabalho', 'marca': 'chery', 'part_number': NC_NACIONAL, 'part_name': 'TAPETE',
                   'modelo': 'TIGGO 7', 'problema': 'Riscado', 'code': 'R001', 'predio': 'FAI'}
        status, body = self._call(cadastro.sq_registros_cadastro_atividade_save, payload=payload)
        self.assertEqual(status, 200, body)
        self.assertEqual(self._value('SELECT Marca FROM bd_cadastro_retr_insp'), 'NACIONAL')
        other = {**payload, 'part_number': 'T1E-0001', 'part_name': 'PARA-CHOQUE'}
        self.assertEqual(self._call(cadastro.sq_registros_cadastro_atividade_save, payload=other)[0], 200)
        self.assertEqual(self._value("SELECT Marca FROM bd_cadastro_retr_insp WHERE part_number='T1E-0001'"), 'CHERY')
        activity_id = self._value(f"SELECT ID FROM bd_cadastro_retr_insp WHERE part_number='{NC_NACIONAL}'")
        status, _ = self._call(cadastro.sq_registros_cadastro_atividade_update, method='PUT',
                               payload={**payload, 'marca': 'CHERY'}, activity_id=activity_id)
        self.assertEqual(status, 200)
        self.assertEqual(self._value(f'SELECT Marca FROM bd_cadastro_retr_insp WHERE ID={activity_id}'), 'NACIONAL')

    def test_activity_list_shows_old_record_as_nacional(self):
        activities = [{'part_number': NC_NACIONAL, 'marca': 'CHERY'}, {'part_number': 'T1E-0001', 'marca': 'CHERY'}]
        with patch.object(cadastro, 'ensure_cadastro_retr_insp_table'), \
             patch.object(cadastro, 'sync_cadastro_retr_insp_bp'), \
             patch.object(cadastro, 'sync_cadastro_activities_to_launches'), \
             patch.object(cadastro, '_list_cadastro_retr_insp', return_value=activities):
            with self.app.test_request_context():
                body = cadastro.sq_registros_cadastro_atividades.__wrapped__().get_json()
        self.assertEqual([(a['marca'], a['is_nacional']) for a in body['atividades']], [('NACIONAL', True), ('CHERY', False)])

    def test_lancamento_saves_nacional(self):
        base = {'selected_id': '1/REP', 'code': 'R001', 'part_number': NC_NACIONAL, 'part_name': 'TAPETE',
                'lote': 'LOTE LIVRE 1', 'lote_case': '', 'predio': 'FAI', 'marca': 'CHERY', 'modelo': 'TIGGO 7'}
        self.assertEqual(self._call(lancamento.sq_registros_lancamento_retrabalho_save, payload={**base, 'qtd': '2'})[0], 200)
        self.assertEqual(self._call(lancamento.sq_registros_lancamento_inspecao_save,
                                    payload={**base, 'qtd_ok': '3', 'qtd_ng': '1'})[0], 200)
        self.assertEqual(self._value('SELECT marca FROM bd_inputdados_retrabalho'), 'NACIONAL')
        self.assertEqual(self._value('SELECT marca FROM bd_inputdados_inspecao'), 'NACIONAL')
        self.assertEqual(self._value('SELECT lote FROM bd_inputdados_retrabalho'), 'LOTE LIVRE 1')

    def test_logistica_id_forces_nacional_brand_prefix(self):
        from app.routes.logistica.reclamacoes import id as log_id

        self.assertFalse(_is_real(log_id.DB_PATH))
        payload = {'data': '30/11/2026', 'marca': 'Chery', 'modelo': 'T1E MY-LC', 'part_number': NC_NACIONAL,
                   'part_name': 'TAPETE', 'qtde': 1, 'lote': 'L1', 'origem': 'FORNECEDOR',
                   'grupo_falha': log_id.VALID_GRUPO_FALHA_OPTIONS[0], 'modo_falha': 'RISCADO', 'predio': 'WH01',
                   'descricao_problema': 'Riscado', 'tipo_id': 'Reposição'}
        with patch.object(log_id, '_get_logged_username', return_value='tester'), \
             patch.object(log_id, '_get_logged_user_colaborador', return_value='1234567 - FULANO'):
            status, body = self._call(log_id.reclamacoes_id_logistica_submit, payload=payload)
        self.assertEqual(status, 200, body)
        self.assertTrue(body['bqr'].startswith('NBR-LQRC-'), body['bqr'])
        conn = log_id._get_conn()
        try:
            marca = conn.execute('SELECT marca FROM id_logistica WHERE bqr=?', (body['bqr'],)).fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(marca, 'NACIONAL')

    def test_frontends_normalize_part_numbers_and_use_effective_brand(self):
        for name in ('sqe/reclamacao/id.js', 'logistica/reclamacao/id.js', 'reclamacoes/part_picker.js'):
            source = (ROOT / 'static' / 'js' / name).read_text(encoding='utf-8')
            self.assertIn(".trim().toUpperCase()))", source, name)
        source = (ROOT / 'static' / 'js' / 'sqe' / 'registros' / 'cadastro.js').read_text(encoding='utf-8')
        self.assertIn('marca: effectiveActivityBrand()', source)
        self.assertIn("if (brandKey === 'nacional') return items.filter(isNacionalPart);", source)


if __name__ == '__main__':
    unittest.main()
