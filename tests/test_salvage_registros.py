import scripts.preview_system_ui  # noqa: F401  (redireciona os binds para pasta temporária)
from io import BytesIO
import os
import sqlite3
import unittest
from unittest.mock import patch
from uuid import uuid4

from flask import Flask, Response
from PIL import Image

from app import db_sqlite
from app.routes import bp
from app.routes.salvage import registros
from app.routes.salvage.registros import _job_part as real_job_part


class SalvageRegistrosTest(unittest.TestCase):
    def setUp(self):
        self.db_uri = f'file:salvage_{uuid4().hex}?mode=memory&cache=shared'
        self.anchor = sqlite3.connect(self.db_uri, uri=True)
        self.addCleanup(self.anchor.close)
        self.photo_dir = 'test-salvage-photos'
        self.files = {}

        def connect(bind):
            self.assertEqual(bind, 'salvage')
            conn = sqlite3.connect(self.db_uri, uri=True)
            conn.row_factory = sqlite3.Row
            return conn

        class StoredFile(BytesIO):
            def __init__(self, path, files):
                super().__init__()
                self.path = path
                self.files = files

            def close(self):
                self.files[self.path] = self.getvalue()
                super().close()

        def fake_open(path, mode):
            self.assertEqual(mode, 'xb')
            if path in self.files:
                raise FileExistsError(path)
            return StoredFile(path, self.files)

        self.db_patch = patch.object(db_sqlite, 'get_conn', connect)
        self.route_db_patch = patch.object(registros, 'get_conn', connect)
        self.catalog_patch = patch.object(registros, '_available_versions', return_value=[{
            'marca': 'chery', 'marca_label': 'Chery', 'carro': 'Tiggo 7',
            'versao': 'T1E MY', 'table_name': 'job_chery_tiggo7_t1e_my',
            'status_label': 'Produção',
        }])
        self.part_patch = patch.object(registros, '_job_part', return_value={
            'part_number': 'PN-001', 'part_name': 'Peça teste',
        })
        self.env_patch = patch.dict(os.environ, {'QAPP_SALVAGE_PHOTO_DIR': self.photo_dir})
        self.mkdir_patch = patch.object(registros.os, 'makedirs')
        self.open_patch = patch.object(registros, 'open', fake_open, create=True)
        for item in (self.db_patch, self.route_db_patch, self.catalog_patch, self.part_patch,
                     self.env_patch, self.mkdir_patch, self.open_patch):
            item.start()
            self.addCleanup(item.stop)
        db_sqlite.init_salvage()

        self.app = Flask(__name__, template_folder=os.path.join(os.path.dirname(__file__), '..', 'templates'))
        self.app.secret_key = 'test-only-secret'
        self.app.register_blueprint(bp)
        self.app.context_processor(lambda: {
            'CURRENT_ROUTE_META': {}, 'SYSTEM_TITLES': {'salvage': 'Salvage'},
            'USER_PROFILE': {}, 'USER_PERMISSIONS': {}, 'NAV_CONFIG': {'salvage': []},
        })
        self.access_patch = patch('app.routes.user_can_access', return_value=True)
        self.access_patch.start()
        self.addCleanup(self.access_patch.stop)
        self.client = self.app.test_client()
        with self.client.session_transaction() as user_session:
            user_session['user_id'] = 1
            user_session['username'] = 'tester'

    @staticmethod
    def image():
        output = BytesIO()
        Image.new('RGB', (2, 2), 'white').save(output, 'PNG')
        output.seek(0)
        return output

    def create(self, *, headers=None, **changes):
        form = {
            'table_name': 'job_chery_tiggo7_t1e_my',
            'part_number': 'PN-001',
            'predio_origem': 'PRÉDIO 11',
            'quantidade': '2',
            'status_peca': 'Reparo',
            'defeito': 'Risco na peça',
            'foto_etiqueta': (self.image(), 'etiqueta.png'),
            'foto_peca': (self.image(), 'peca.png'),
        }
        form.update(changes)
        return self.client.post('/salvage/registros/ids/criar', data=form, headers=headers)

    def test_json_creation_and_error_responses(self):
        headers = {'Accept': 'application/json'}
        failed = self.create(headers=headers, status_peca='Desconhecido')
        self.assertEqual(failed.status_code, 400)
        self.assertFalse(failed.json['ok'])
        created = self.create(headers=headers)
        self.assertEqual(created.status_code, 200)
        self.assertTrue(created.json['ok'])
        self.assertIn(created.json['id'], created.json['redirect'])

    def test_dates_and_detail_dialog(self):
        self.create()
        conn = sqlite3.connect(self.db_uri, uri=True)
        record_id, date_value = conn.execute('SELECT id_svg, data FROM bd_svg_registros').fetchone()
        expected = registros._display_date(date_value)
        self.assertRegex(expected, r'^\d{2}/\d{2}/\d{4}$')
        listing = self.client.get('/salvage/registros/historico')
        self.assertIn(expected.encode(), listing.data)
        detail = self.client.get(f'/salvage/registros/historico?view={record_id}')
        self.assertIn(b'id="svg-detail-modal"', detail.data)
        self.assertIn(expected.encode(), detail.data)
        self.assertIn(b'data-svg-view', detail.data)
        conn.close()

    def test_create_track_and_cancel_preserves_photos(self):
        response = self.create()
        self.assertEqual(response.status_code, 302)
        conn = sqlite3.connect(self.db_uri, uri=True)
        record = conn.execute(
            'SELECT id_svg, defeito, quantidade, foto_etiqueta, foto_peca, bqr, '
            '"status_peça", predio_origem FROM bd_svg_registros'
        ).fetchone()
        self.assertRegex(record[0], r'^SVG-0001_\d{2}$')
        self.assertEqual(record[1:3], ('Risco na peça', 2))
        self.assertEqual(record[5:], (None, 'Reparo', 'PRÉDIO 11'))
        label_source = os.path.join(self.photo_dir, record[0], record[3])
        part_source = os.path.join(self.photo_dir, record[0], record[4])
        self.assertIn(label_source, self.files)
        self.assertIn(part_source, self.files)
        page = self.client.get(f'/salvage/registros/historico?view={record[0]}')
        self.assertNotIn(b'Vincular BQR', page.data)
        self.assertNotIn(b'Salvar BQR', page.data)
        with patch.object(registros.os.path, 'isfile', side_effect=lambda path: path in self.files), \
                patch.object(registros, 'send_file', return_value=Response('photo')) as send:
            self.assertEqual(self.client.get(f'/salvage/registros/ids/{record[0]}/foto/peca').status_code, 200)
            send.assert_called_once_with(part_source, conditional=True, max_age=3600)
        self.assertEqual(self.client.post(f'/salvage/registros/ids/{record[0]}/bqr', data={'bqr': 'CH-BQRI-127-26'}).status_code, 404)

        response = self.client.post(f'/salvage/registros/ids/{record[0]}/cancelar')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_registros').fetchone()[0], 0)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_arquivo').fetchone()[0], 1)
        self.assertIn(part_source, self.files)
        conn.close()

    def test_rejects_invalid_image_without_reserving_id(self):
        response = self.create(foto_etiqueta=(BytesIO(b'not an image'), 'fake.png'))
        self.assertEqual(response.status_code, 302)
        conn = sqlite3.connect(self.db_uri, uri=True)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_registros').fetchone()[0], 0)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_sequence').fetchone()[0], 0)
        conn.close()

    def test_only_admin_can_delete_and_next_id_reuses_deleted_number(self):
        self.create()
        self.create()
        conn = sqlite3.connect(self.db_uri, uri=True)
        ids = [row[0] for row in conn.execute('SELECT id_svg FROM bd_svg_registros ORDER BY id_svg')]
        first, second = ids
        url = f'/salvage/registros/ids/{first}/excluir'
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_registros').fetchone()[0], 2)

        def move(source, target):
            self.files[target] = self.files.pop(source)

        with patch.object(registros, 'get_profile_and_permissions', return_value=({'is_admin': True}, {})):
            page = self.client.get(f'/salvage/registros/historico?view={first}')
            self.assertIn(b'Excluir ID', page.data)
            with patch.object(registros.os.path, 'isfile', side_effect=lambda path: path in self.files), \
                    patch.object(registros.os, 'rename', side_effect=move), \
                    patch.object(registros.os, 'remove', side_effect=lambda path: self.files.pop(path)):
                self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_registros').fetchone()[0], 1)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_reusable_ids').fetchone()[0], 1)
        self.assertTrue(all(first not in path for path in self.files))
        self.create()
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_reusable_ids').fetchone()[0], 0)
        self.assertEqual(
            [row[0] for row in conn.execute('SELECT id_svg FROM bd_svg_registros ORDER BY id_svg')],
            [first, second],
        )
        self.create()
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_registros').fetchone()[0], 3)
        self.client.post(f'/salvage/registros/ids/{second}/cancelar')
        self.create()
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_arquivo WHERE id_svg = ?', (second,)).fetchone()[0], 1)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_registros').fetchone()[0], 3)
        conn.close()

    def test_failed_photo_move_does_not_delete_or_release_id(self):
        self.create()
        conn = sqlite3.connect(self.db_uri, uri=True)
        record_id = conn.execute('SELECT id_svg FROM bd_svg_registros').fetchone()[0]
        original_files = dict(self.files)
        with patch.object(registros, 'get_profile_and_permissions', return_value=({'is_admin': True}, {})), \
                patch.object(registros.os.path, 'isfile', side_effect=lambda path: path in self.files), \
                patch.object(registros.os, 'rename', side_effect=OSError('foto ocupada')):
            response = self.client.post(f'/salvage/registros/ids/{record_id}/excluir')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_registros').fetchone()[0], 1)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_reusable_ids').fetchone()[0], 0)
        self.assertEqual(self.files, original_files)
        conn.close()

    def test_misnamed_large_image_is_compressed_and_saved_as_jpeg(self):
        original = BytesIO()
        Image.new('RGBA', (3200, 2400), (255, 0, 0, 128)).save(original, 'PNG')
        original_bytes = original.getvalue()
        response = self.create(foto_etiqueta=(BytesIO(original_bytes), 'etiqueta.jfif'))
        self.assertEqual(response.status_code, 302)
        conn = sqlite3.connect(self.db_uri, uri=True)
        record_id, filename = conn.execute(
            'SELECT id_svg, foto_etiqueta FROM bd_svg_registros'
        ).fetchone()
        self.assertTrue(filename.endswith('.jpg'))
        stored = self.files[os.path.join(self.photo_dir, record_id, filename)]
        with Image.open(BytesIO(stored)) as image:
            self.assertEqual(image.format, 'JPEG')
            self.assertLessEqual(max(image.size), 2200)
            self.assertEqual(image.mode, 'RGB')
        conn.close()

    def test_rejects_unknown_building_and_status(self):
        for field, value in (
            ('predio_origem', 'OUTRO'),
            ('status_peca', 'Aguardando'),
        ):
            with self.subTest(field=field):
                self.assertEqual(self.create(**{field: value}).status_code, 302)
        conn = sqlite3.connect(self.db_uri, uri=True)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_registros').fetchone()[0], 0)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_svg_sequence').fetchone()[0], 0)
        conn.close()

    def test_legacy_photo_remains_available_at_root(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.execute(
            'INSERT INTO bd_svg_registros (id_svg, foto_peca) VALUES (?, ?)',
            ('SVG-0099_26', 'SVG-0099_26peça.png'),
        )
        conn.commit()
        conn.close()
        old_path = os.path.join(self.photo_dir, 'SVG-0099_26peça.png')
        with patch.object(registros.os.path, 'isfile', side_effect=lambda path: path == old_path), \
                patch.object(registros, 'send_file', return_value=Response('photo')) as send:
            self.assertEqual(self.client.get('/salvage/registros/ids/SVG-0099_26/foto/peca').status_code, 200)
            send.assert_called_once_with(old_path, conditional=True, max_age=3600)

    def test_previously_linked_photo_remains_readable_without_bqr_controls(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.execute(
            'INSERT INTO bd_svg_registros (id_svg, bqr, foto_peca) VALUES (?, ?, ?)',
            ('SVG-0098_26', 'CH-BQRI-127-26', 'SVG-0098_26peça.jpg'),
        )
        conn.commit()
        conn.close()
        old_path = os.path.join(self.photo_dir, 'CH-BQRI-127-26', 'SVG-0098_26peça.jpg')
        with patch.object(registros.os.path, 'isfile', side_effect=lambda path: path == old_path), \
                patch.object(registros, 'send_file', return_value=Response('photo')) as send:
            response = self.client.get('/salvage/registros/ids/SVG-0098_26/foto/peca')
            self.assertEqual(response.status_code, 200)
            send.assert_called_once_with(old_path, conditional=True, max_age=3600)
        page = self.client.get('/salvage/registros/historico?view=SVG-0098_26')
        self.assertEqual(page.status_code, 200)
        self.assertNotIn(b'Vincular BQR', page.data)

    def test_pages_and_catalog_load(self):
        for path, title in (
            ('/salvage/registros/gerar-id', 'Gerar ID'),
            ('/salvage/registros/validacao', 'Validação'),
            ('/salvage/registros/historico', 'Histórico'),
            ('/salvage/registros/cancelar', 'Cancelar ID'),
        ):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(f'<title>{title} | Salvage'.encode(), response.data)
        # Endereço antigo (página única com ?modo=) redireciona para a página separada, mantendo filtros.
        for old, new in (
            ('/salvage/registros/ids', '/salvage/registros/historico'),
            ('/salvage/registros/ids?modo=registrar', '/salvage/registros/gerar-id'),
            ('/salvage/registros/ids?modo=validar&etapa=validacao1', '/salvage/registros/validacao?etapa=validacao1'),
            ('/salvage/registros/ids?modo=acompanhar&view=SVG-0001_26', '/salvage/registros/historico?view=SVG-0001_26'),
            ('/salvage/registros/ids?modo=cancelar&q=PN', '/salvage/registros/cancelar?q=PN'),
        ):
            with self.subTest(old=old):
                response = self.client.get(old)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.headers['Location'].endswith(new), response.headers['Location'])
        response = self.client.get('/salvage/registros/ids/catalogo')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['versions'][0]['versao'], 'T1E MY')

    def test_t1e_my_versions_with_hyphen_load_parts(self):
        job_uri = f'file:salvage_jobs_{uuid4().hex}?mode=memory&cache=shared'
        job_anchor = sqlite3.connect(job_uri, uri=True)
        self.addCleanup(job_anchor.close)
        versions = []
        for suffix in ('LC', 'ADAS'):
            table_name = f'job_chery_tiggo7_T1E_MY-{suffix}'
            job_anchor.execute(f'CREATE TABLE "{table_name}" (part_number TEXT, part_name TEXT)')
            job_anchor.execute(
                f'INSERT INTO "{table_name}" VALUES (?, ?)',
                (f'PN-{suffix}', f'Peça {suffix}'),
            )
            versions.append({'table_name': table_name})
        job_anchor.commit()

        def connect(bind):
            if bind != 'banco_dados':
                raise AssertionError(bind)
            conn = sqlite3.connect(job_uri, uri=True)
            conn.row_factory = sqlite3.Row
            return conn

        with patch.object(registros, '_available_versions', return_value=versions), \
                patch.object(registros, 'get_conn', side_effect=connect):
            for version in versions:
                table_name = version['table_name']
                suffix = table_name.rsplit('-', 1)[1]
                with self.subTest(version=suffix):
                    response = self.client.get('/salvage/registros/ids/pecas', query_string={'table': table_name})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json['items'][0]['part_number'], f'PN-{suffix}')
                    self.assertEqual(real_job_part(table_name, f'PN-{suffix}')['part_name'], f'Peça {suffix}')
            self.assertEqual(self.client.get(
                '/salvage/registros/ids/pecas', query_string={'table': 'job_chery_tiggo7_T1E_MY-UNKNOWN'}
            ).status_code, 400)


    # ----- Validação 1 / Validação 2 -----

    def record_id(self):
        conn = sqlite3.connect(self.db_uri, uri=True)
        try:
            return conn.execute('SELECT id_svg FROM bd_svg_registros ORDER BY id_svg DESC').fetchone()[0]
        finally:
            conn.close()

    def row(self, record_id, table='bd_svg_registros'):
        conn = sqlite3.connect(self.db_uri, uri=True)
        conn.row_factory = sqlite3.Row
        try:
            found = conn.execute(f'SELECT * FROM "{table}" WHERE id_svg = ?', (record_id,)).fetchone()
            return dict(found) if found else None
        finally:
            conn.close()

    def v1(self, record_id, **changes):
        form = {'reparo': 'Reparado', 'tipo_reparo': 'Polimento', 'subparte': 'PN-SUB-1',
                'foto_reparo': (self.image(), 'reparo.png')}
        form.update(changes)
        return self.client.post(f'/salvage/registros/ids/{record_id}/validacao-1', data=form,
                                headers={'Accept': 'application/json'})

    def v2(self, record_id, **changes):
        form = {'validacao_final': 'Aprovado', 'destino_final': 'Retorno à linha',
                'data_validacao': registros.brasilia_now().date().isoformat(), 'quantidade_recuperada': '1'}
        form.update(changes)
        return self.client.post(f'/salvage/registros/ids/{record_id}/validacao-2', data=form,
                                headers={'Accept': 'application/json'})

    def test_colaborador_is_saved_with_the_id(self):
        self.create(colaborador='  Maria   Souza ')
        self.assertEqual(self.row(self.record_id())['colaborador'], 'Maria Souza')
        self.create()
        self.assertEqual(self.row(self.record_id())['colaborador'], 'tester')

    def test_repair_flow_v1_then_v2_with_derived_efficiency(self):
        self.create(quantidade='4')
        record_id = self.record_id()
        self.assertEqual(registros._stage(self.row(record_id)), 'validacao1')
        blocked = self.v2(record_id)
        self.assertEqual(blocked.status_code, 409)
        self.assertIsNone(self.row(record_id)['validacao_final'])

        missing_photo = self.v1(record_id, foto_reparo=(BytesIO(b''), ''))
        self.assertEqual(missing_photo.status_code, 400)
        missing_type = self.v1(record_id, tipo_reparo='')
        self.assertEqual(missing_type.status_code, 400)

        saved = self.v1(record_id)
        self.assertEqual(saved.status_code, 200, saved.json)
        row = self.row(record_id)
        self.assertEqual((row['reparo'], row['tipo_reparo'], row['subcomponente']), ('Reparado', 'Polimento', 'PN-SUB-1'))
        self.assertEqual(row['foto_reparo'], f'{record_id}reparo.jpg')
        self.assertIn(os.path.join(self.photo_dir, record_id, row['foto_reparo']), self.files)
        self.assertEqual(row['validacao1_por'], 'tester')
        self.assertEqual(registros._stage(row), 'validacao2')

        for bad in ('-1', '5', 'x'):
            with self.subTest(recuperada=bad):
                self.assertEqual(self.v2(record_id, quantidade_recuperada=bad).status_code, 400)
        # Eficiência enviada pelo navegador é ignorada: o servidor deriva de recuperadas / quantidade.
        done = self.v2(record_id, quantidade_recuperada='3', eficiencia_reparo='100')
        self.assertEqual(done.status_code, 200, done.json)
        row = self.row(record_id)
        self.assertEqual(row['quantidade_recuperada'], 3)
        self.assertAlmostEqual(row['eficiencia_reparo'], 75.0)
        self.assertEqual((row['validacao_final'], row['destino_final']), ('Aprovado', 'Retorno à linha'))
        self.assertEqual(registros._stage(row), 'concluido')
        self.assertEqual(self.v2(record_id).status_code, 409)
        self.assertEqual(self.v1(record_id).status_code, 409)

        with patch.object(registros.os.path, 'isfile', side_effect=lambda path: path in self.files), \
                patch.object(registros, 'send_file', return_value=Response('photo')) as send:
            self.assertEqual(self.client.get(f'/salvage/registros/ids/{record_id}/foto/reparo').status_code, 200)
            send.assert_called_once_with(os.path.join(self.photo_dir, record_id, f'{record_id}reparo.jpg'),
                                         conditional=True, max_age=3600)
        page = self.client.get(f'/salvage/registros/historico?view={record_id}')
        self.assertIn('75,0%'.encode(), page.data)
        self.assertNotIn(b'data-svg-validation', page.data)

    def test_not_repairable_needs_no_photo_and_efficiency_is_zero(self):
        self.create(quantidade='2')
        record_id = self.record_id()
        response = self.v1(record_id, reparo='Não reparável', tipo_reparo='', foto_reparo=(BytesIO(b''), ''))
        self.assertEqual(response.status_code, 200, response.json)
        self.assertIsNone(self.row(record_id)['foto_reparo'])
        self.assertEqual(self.v2(record_id, validacao_final='Reprovado', destino_final='Descarte',
                                 quantidade_recuperada='2').status_code, 200)
        row = self.row(record_id)
        self.assertEqual((row['quantidade_recuperada'], row['eficiencia_reparo']), (0, 0.0))

    def test_scrap_and_unfounded_go_straight_to_final_validation(self):
        for status in ('Refugo', 'Improcedente'):
            with self.subTest(status=status):
                self.create(status_peca=status)
                record_id = self.record_id()
                self.assertEqual(registros._stage(self.row(record_id)), 'validacao2')
                self.assertEqual(self.v1(record_id).status_code, 409)
                self.assertEqual(self.v2(record_id, destino_final='Descarte').status_code, 200)
                row = self.row(record_id)
                self.assertIsNone(row['eficiencia_reparo'])
                self.assertIsNone(row['quantidade_recuperada'])
                self.assertEqual(registros._stage(row), 'concluido')

    def test_final_validation_rejects_bad_values_and_dates(self):
        self.create(status_peca='Refugo')
        record_id = self.record_id()
        today = registros.brasilia_now().date()
        created = self.row(record_id)['data'][:10]
        for changes in (
            {'validacao_final': 'Talvez'},
            {'destino_final': 'Outro lugar'},
            {'data_validacao': ''},
            {'data_validacao': '2026-02-30'},
            {'data_validacao': (today.replace(year=today.year + 1)).isoformat()},
            {'data_validacao': '2000-01-01'},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.v2(record_id, **changes).status_code, 400)
        self.assertIsNone(self.row(record_id)['validacao_final'])
        self.assertLessEqual(created, today.isoformat())

    def test_replacing_repair_photo_keeps_one_file_per_id(self):
        self.create()
        record_id = self.record_id()
        self.assertEqual(self.v1(record_id).status_code, 200)
        first = self.row(record_id)['foto_reparo']
        with patch.object(registros.os.path, 'isfile', side_effect=lambda path: path in self.files), \
                patch.object(registros.os, 'remove', side_effect=lambda path: self.files.pop(path)):
            self.assertEqual(self.v1(record_id, tipo_reparo='Solda').status_code, 200)
        second = self.row(record_id)['foto_reparo']
        self.assertNotEqual(first, second)
        self.assertTrue(second.startswith(f'{record_id}reparo-'))
        repair_files = [path for path in self.files if 'reparo' in path]
        self.assertEqual(repair_files, [os.path.join(self.photo_dir, record_id, second)])
        # Corrigir sem nova foto mantém a existente.
        self.assertEqual(self.v1(record_id, foto_reparo=(BytesIO(b''), '')).status_code, 200)
        self.assertEqual(self.row(record_id)['foto_reparo'], second)

    def test_cancel_keeps_validation_data_and_delete_removes_repair_photo(self):
        self.create()
        record_id = self.record_id()
        self.v1(record_id)
        self.client.post(f'/salvage/registros/ids/{record_id}/cancelar')
        archived = self.row(record_id, 'bd_svg_arquivo')
        self.assertEqual(archived['reparo'], 'Reparado')
        self.assertEqual(archived['foto_reparo'], f'{record_id}reparo.jpg')
        self.assertEqual(self.v2(record_id).status_code, 404)

        def move(source, target):
            self.files[target] = self.files.pop(source)

        with patch.object(registros, 'get_profile_and_permissions', return_value=({'is_admin': True}, {})), \
                patch.object(registros.os.path, 'isfile', side_effect=lambda path: path in self.files), \
                patch.object(registros.os, 'rename', side_effect=move), \
                patch.object(registros.os, 'remove', side_effect=lambda path: self.files.pop(path)):
            self.assertEqual(self.client.post(f'/salvage/registros/ids/{record_id}/excluir').status_code, 302)
        self.assertFalse([path for path in self.files if record_id in path])

    def test_validation_queue_lists_only_pending_with_counts(self):
        self.create()
        repair_id = self.record_id()
        self.create(status_peca='Refugo')
        scrap_id = self.record_id()
        self.create(status_peca='Improcedente')
        done_id = self.record_id()
        self.v2(done_id, destino_final='Descarte')
        page = self.client.get('/salvage/registros/validacao').data.decode()
        self.assertIn(repair_id, page)
        self.assertIn(scrap_id, page)
        self.assertNotIn(f'>{done_id}<', page)
        stage_page = self.client.get('/salvage/registros/validacao?etapa=validacao1').data.decode()
        self.assertIn(repair_id, stage_page)
        self.assertNotIn(f'>{scrap_id}<', stage_page)
        history = self.client.get('/salvage/registros/historico?etapa=concluido').data.decode()
        self.assertIn(f'>{done_id}<', history)
        detail = self.client.get(f'/salvage/registros/validacao?view={repair_id}').data.decode()
        self.assertIn('data-svg-validation="1"', detail)
        self.assertIn('Disponível após a validação 1', detail)

    def test_validation_routes_reject_bad_ids(self):
        self.assertEqual(self.client.post('/salvage/registros/ids/../validacao-1').status_code, 404)
        self.assertEqual(self.client.post('/salvage/registros/ids/SVG-1_26/validacao-2').status_code, 404)
        self.assertEqual(self.v2('SVG-0500_26').status_code, 404)
        self.assertEqual(self.client.get('/salvage/registros/ids/SVG-0001_26/foto/outra').status_code, 404)

    def test_separate_pages_have_own_permissions_and_inherit_old_ids_access(self):
        from app import nav
        from app.access_control import user_can_access
        pages = {item['text']: item['endpoint'] for section in nav.NAV_CONFIG['salvage'] for item in section['items']}
        self.assertEqual(list(pages), ['Gerar ID', 'Validação', 'Histórico', 'Cancelar ID'])
        expected = {
            'main.salvage_registros_criar': 'Gerar ID',
            'main.salvage_registros_pecas': 'Gerar ID',
            'main.salvage_registros_validacao1': 'Validação',
            'main.salvage_registros_validacao2': 'Validação',
            'main.salvage_registros_cancelar': 'Cancelar ID',
        }
        for endpoint, page in expected.items():
            with self.subTest(endpoint=endpoint):
                self.assertEqual(nav.ENDPOINT_ACCESS[endpoint]['pagina'], page)
        self.assertEqual(len(nav.ENDPOINT_ACCESS['main.salvage_registros_foto']['any_of']), 2)
        # Quem só tinha a página antiga "ID's" mantém o mesmo nível nas quatro páginas novas.
        old = {('salvage', 'Registros', "ID's"): {'visualizar': True, 'interagir': False}}
        for page in pages:
            with self.subTest(page=page):
                self.assertTrue(user_can_access({}, old, 'salvage', 'Registros', page, False))
                self.assertFalse(user_can_access({}, old, 'salvage', 'Registros', page, True))
                self.assertFalse(user_can_access({}, {}, 'salvage', 'Registros', page, False))
        # Permissão própria da página nova prevalece sobre a herdada.
        own = {**old, ('salvage', 'Registros', 'Validação'): {'visualizar': True, 'interagir': True}}
        self.assertTrue(user_can_access({}, own, 'salvage', 'Registros', 'Validação', True))
        self.assertFalse(user_can_access({}, own, 'salvage', 'Registros', 'Cancelar ID', True))

if __name__ == '__main__':
    unittest.main()
