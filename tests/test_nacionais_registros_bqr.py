# Deve vir primeiro: o preview aponta todos os bancos (inclusive caminhos fixos de Nacionais) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import shutil
import tempfile
import unittest
import zipfile
from datetime import date
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from flask import Flask, jsonify
from openpyxl import load_workbook

from app import db_sqlite

_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()

from app.nav import ENDPOINT_ACCESS  # noqa: E402
from app.routes.nacionais import controle  # noqa: E402

COLUMNS = ('bqr', 'tipo_id', 'data', 'colaborador', 'marca', 'modelo', 'part_number', 'part_name', 'qtde', 'lote',
           'origem', 'grupo_falha', 'modo_falha', 'descricao_problema', 'status_registro', 'cancelado_em')


def _row(bqr, data='01/10/2026', status='ATIVO', **extra):
    values = {'bqr': bqr, 'tipo_id': 'REPOSIÇÃO', 'data': data, 'colaborador': '1234567 - FULANO', 'marca': 'NACIONAL',
              'modelo': 'T1E MY', 'part_number': 'PN-1', 'part_name': 'PEÇA', 'qtde': 2, 'lote': 'L1', 'origem': 'Linha',
              'grupo_falha': 'Aparência', 'modo_falha': 'Risco', 'descricao_problema': 'Risco na peça',
              'status_registro': status, 'cancelado_em': ''}
    values.update(extra)
    return tuple(values[column] for column in COLUMNS)


class RegistrosBqrNacionaisTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS['sqe']).resolve()).lower().startswith(_REAL_DB_ROOT))
        conn = db_sqlite.get_conn('sqe')
        try:
            for table in ('id_ckd', 'id_ckd_arquivo'):
                conn.execute(f'DROP TABLE IF EXISTS {table}')
                conn.execute(f'CREATE TABLE {table} (id INTEGER PRIMARY KEY, {", ".join(COLUMNS)})')
            insert = f'INSERT INTO id_ckd ({", ".join(COLUMNS)}) VALUES ({", ".join("?" for _ in COLUMNS)})'
            conn.executemany(insert, [
                _row('NBR-9-26'),
                _row('NBR-10-26', part_number='=HYPERLINK("http://x")', descricao_problema='-2 peças'),
                _row('NBR-3-25', data='15/12/2025'),
                _row('NBR-11-26', status='CANCELADO', tipo_id='CANCELADO'),
                _row('CH-BQRC-50-26', marca='CHERY'),
                _row(' nbr-12-26 ', part_name='MINÚSCULO'),
            ])
            conn.executemany(insert.replace('id_ckd', 'id_ckd_arquivo'), [
                _row('NBR-9-26', part_name='CÓPIA NO ARQUIVO'),
                _row('NBR-1-24', data='10/01/2024'),
            ])
            conn.commit()
        finally:
            conn.close()
        self.app = Flask(__name__)
        self.allowed = True
        guard = patch.object(controle, '_guard', side_effect=lambda: None if self.allowed else (jsonify(ok=False), 403))
        guard.start()
        self.addCleanup(guard.stop)

    def _get(self, view, query=''):
        with self.app.test_request_context(f'/x{query}'):
            response = view.__wrapped__()
            if isinstance(response, tuple):
                response, status = response
                response.status_code = status
            response.direct_passthrough = False  # send_file: permite ler o XLSX no teste
            response.get_data()
        return response

    def test_lists_only_nbr_newest_first_without_duplicates(self):
        records = controle.load_nbr_records()
        self.assertEqual([item['bqr'] for item in records],
                         ['NBR-12-26', 'NBR-11-26', 'NBR-10-26', 'NBR-9-26', 'NBR-3-25', 'NBR-1-24'])
        by_bqr = {item['bqr']: item for item in records}
        self.assertEqual(by_bqr['NBR-9-26']['part_name'], 'PEÇA')  # id_ckd vence o arquivo
        self.assertEqual(by_bqr['NBR-9-26']['fonte'], 'Atual')
        self.assertEqual(by_bqr['NBR-1-24']['fonte'], 'Arquivo')
        self.assertEqual(by_bqr['NBR-11-26']['status'], 'CANCELADO')

    def test_data_endpoint_filters_and_counts(self):
        body = self._get(controle.nacionais_controle_registros_bqr_data).get_json()
        self.assertEqual((body['total'], body['total_geral'], body['ativos'], body['cancelados']), (6, 6, 5, 1))
        self.assertEqual(body['anos'], ['2026', '2025', '2024'])
        body = self._get(controle.nacionais_controle_registros_bqr_data, '?status=cancelados').get_json()
        self.assertEqual([item['bqr'] for item in body['items']], ['NBR-11-26'])
        body = self._get(controle.nacionais_controle_registros_bqr_data, '?ano=2025').get_json()
        self.assertEqual([item['bqr'] for item in body['items']], ['NBR-3-25'])
        body = self._get(controle.nacionais_controle_registros_bqr_data, '?q=minúsculo').get_json()
        self.assertEqual([item['bqr'] for item in body['items']], ['NBR-12-26'])
        self.assertNotIn('status_registro', body['items'][0])

    def test_export_contains_full_filtered_selection_and_is_formula_safe(self):
        response = self._get(controle.nacionais_controle_registros_bqr_export, '?status=ativos')
        self.assertEqual(response.status_code, 200)
        sheet = load_workbook(BytesIO(response.get_data())).active
        header = [cell.value for cell in sheet[1]]
        self.assertEqual(header, [title for _, title in controle.EXPORT_COLUMNS])
        rows = list(sheet.iter_rows(min_row=2, values_only=True))
        self.assertEqual([row[0] for row in rows], ['NBR-12-26', 'NBR-10-26', 'NBR-9-26', 'NBR-3-25', 'NBR-1-24'])
        col = {title: index for index, title in enumerate(header)}
        formula_row = next(row for row in sheet.iter_rows(min_row=2) if row[0].value == 'NBR-10-26')
        pn_cell = formula_row[col['Part Number']]
        self.assertEqual(pn_cell.value, '=HYPERLINK("http://x")')
        self.assertEqual(pn_cell.data_type, 's')
        self.assertEqual(formula_row[col['Descrição do Problema']].data_type, 's')
        self.assertEqual(rows[0][col['Data']].date(), date(2026, 10, 1))
        self.assertEqual(rows[0][col['Qtde']], 2)

    def test_permission_is_checked_on_data_and_export(self):
        self.allowed = False
        self.assertEqual(self._get(controle.nacionais_controle_registros_bqr_data).status_code, 403)
        self.assertEqual(self._get(controle.nacionais_controle_registros_bqr_export).status_code, 403)
        page = {'sistema': 'nacionais', 'menu': 'Controle', 'pagina': 'Registros de BQR'}
        for endpoint in ('main.nacionais_controle_registros_bqr', 'main.nacionais_controle_registros_bqr_data',
                         'main.nacionais_controle_registros_bqr_export'):
            self.assertEqual(ENDPOINT_ACCESS[endpoint], page)

    def _evidence_dir(self):
        from app.routes.sqe.reclamacoes import id as sqe_id
        base = Path(tempfile.mkdtemp(prefix='qapp_test_nbr_evid_'))
        self.addCleanup(shutil.rmtree, base, True)
        folder = base / 'REPOSICAO' / 'NBR-9-26'
        folder.mkdir(parents=True)
        (folder / 'pecang-1.jpg').write_bytes(b'\xff\xd8\xff' + b'0' * 64)
        (folder / 'lote-1.png').write_bytes(b'\x89PNG' + b'1' * 64)
        (folder / 'evidence-video.mp4').write_bytes(b'2' * 128)
        (folder / 'subpasta').mkdir()
        (folder / 'subpasta' / 'escondido.jpg').write_bytes(b'3')
        (base / 'REPOSICAO' / 'segredo.txt').write_text('fora da pasta do BQR', encoding='utf-8')
        evid_patch = patch.object(sqe_id, 'EVIDENCIAS_BASE_DIR', str(base))
        evid_patch.start()
        self.addCleanup(evid_patch.stop)
        return folder

    def _view(self, view, **kwargs):
        with _preview_app.test_request_context('/x'):
            response = view.__wrapped__(**kwargs)
            if isinstance(response, tuple):
                response, status = response
                response.status_code = status
            response.direct_passthrough = False
            response.get_data()
        return response

    def test_detail_returns_full_record(self):
        response = self._view(controle.nacionais_controle_registros_bqr_detail, bqr='nbr-11-26')
        record = response.get_json()['record']
        self.assertEqual((record['bqr'], record['status'], record['descricao_problema']), ('NBR-11-26', 'CANCELADO', 'Risco na peça'))
        self.assertIn('impacto', record)
        for bqr in ('CH-BQRC-50-26', 'NBR-999-26', '..', 'NBR-9-26/../x'):
            with self.subTest(bqr=bqr):
                self.assertEqual(self._view(controle.nacionais_controle_registros_bqr_detail, bqr=bqr).status_code, 404)

    def test_evidence_listing_groups_and_ignores_subfolders(self):
        self._evidence_dir()
        payload = self._view(controle.nacionais_controle_registros_bqr_evidence, bqr='NBR-9-26').get_json()
        self.assertEqual(payload['total'], 3)
        self.assertEqual(payload['pasta'], 'SQE\\REPOSICAO\\NBR-9-26')
        groups = {group['key']: group for group in payload['groups']}
        self.assertEqual([item['name'] for item in groups['pecang']['items']], ['pecang-1.jpg'])
        self.assertEqual(groups['pecang']['items'][0]['kind'], 'image')
        self.assertEqual(groups['evidencias']['items'][0]['kind'], 'video')
        self.assertTrue(payload['zip_url'].endswith('/NBR-9-26/evidencias.zip'))
        self.assertNotIn(str(Path(tempfile.gettempdir())), str(payload))  # caminho do servidor não vaza
        empty = self._view(controle.nacionais_controle_registros_bqr_evidence, bqr='NBR-10-26').get_json()
        self.assertEqual((empty['total'], empty['zip_url']), (0, ''))

    def test_evidence_file_is_served_only_from_the_bqr_folder(self):
        self._evidence_dir()
        ok = self._view(controle.nacionais_controle_registros_bqr_evidence_file, bqr='NBR-9-26', filename='pecang-1.jpg')
        self.assertEqual((ok.status_code, ok.mimetype), (200, 'image/jpeg'))
        from werkzeug.exceptions import NotFound
        for bqr, name in (('NBR-9-26', '../segredo.txt'), ('NBR-9-26', '..\\segredo.txt'),
                          ('NBR-9-26', 'subpasta/escondido.jpg'), ('NBR-10-26', 'pecang-1.jpg'),
                          ('CH-BQRC-50-26', 'pecang-1.jpg')):
            with self.subTest(bqr=bqr, name=name), self.assertRaises(NotFound):
                self._view(controle.nacionais_controle_registros_bqr_evidence_file, bqr=bqr, filename=name)

    def test_zip_contains_only_bqr_files(self):
        self._evidence_dir()
        response = self._view(controle.nacionais_controle_registros_bqr_evidence_zip, bqr='NBR-9-26')
        self.assertEqual(response.status_code, 200)
        self.assertIn('NBR-9-26_PN-1_PECA_evidencias.zip', response.headers['Content-Disposition'])
        with zipfile.ZipFile(BytesIO(response.get_data())) as archive:
            self.assertEqual(sorted(archive.namelist()), ['evidence-video.mp4', 'lote-1.png', 'pecang-1.jpg'])
            self.assertEqual(archive.getinfo('pecang-1.jpg').compress_type, zipfile.ZIP_STORED)
            self.assertEqual(archive.read('lote-1.png'), b'\x89PNG' + b'1' * 64)
        self.assertEqual(self._view(controle.nacionais_controle_registros_bqr_evidence_zip, bqr='NBR-10-26').status_code, 404)

    def test_new_endpoints_require_page_permission(self):
        self.allowed = False
        for view in (controle.nacionais_controle_registros_bqr_detail, controle.nacionais_controle_registros_bqr_evidence,
                     controle.nacionais_controle_registros_bqr_evidence_file, controle.nacionais_controle_registros_bqr_evidence_zip):
            kwargs = {'bqr': 'NBR-9-26'}
            if view is controle.nacionais_controle_registros_bqr_evidence_file:
                kwargs['filename'] = 'pecang-1.jpg'
            with self.subTest(view=view.__name__):
                self.assertEqual(self._view(view, **kwargs).status_code, 403)
                self.assertEqual(ENDPOINT_ACCESS[f'main.{view.__name__}']['pagina'], 'Registros de BQR')

    def test_missing_tables_return_empty(self):
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute('DROP TABLE id_ckd')
            conn.execute('DROP TABLE id_ckd_arquivo')
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(controle.load_nbr_records(), [])
        sheet = load_workbook(controle.build_workbook([])).active
        self.assertEqual(sheet.max_row, 1)


if __name__ == '__main__':
    unittest.main()
