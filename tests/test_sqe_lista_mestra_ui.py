"""Listas Mestras SQE: sincronização sob demanda, template próprio e regras da tela.

Importa o preview primeiro: ele aponta os bancos para um diretório temporário antes de
carregar as rotas (alguns módulos criam schemas na importação).
"""
from scripts.preview_system_ui import app, PREVIEW_DB_DIR  # noqa: I001  (deve vir primeiro)

import os
import unittest
from pathlib import Path
from unittest import mock

from flask import render_template

from app import db_sqlite
from app.routes.sqe.administrativo import lista_mestra as lm

ROOT = Path(__file__).resolve().parents[1]


class PreviewIsolationTests(unittest.TestCase):
    def test_all_binds_point_to_temporary_directory(self):
        real_root = os.path.abspath(ROOT / 'dbfiles')
        for path in db_sqlite._BINDS.values():
            self.assertTrue(os.path.abspath(path).startswith(str(PREVIEW_DB_DIR)), path)
            self.assertFalse(os.path.abspath(path).startswith(real_root), path)


class BackfillThrottleTests(unittest.TestCase):
    def setUp(self):
        lm._LAST_BACKFILL_AT.clear()
        patches = [
            mock.patch.object(lm, 'ensure_id_ckd_tables'),
            mock.patch.object(lm, '_get_conn'),
            mock.patch.object(lm, '_ensure_master_table_on_cursor'),
            mock.patch.object(lm, '_ensure_archive_table_on_cursor'),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        backfill = mock.patch.object(lm, '_backfill_master_rows_on_cursor')
        self.backfill = backfill.start()
        self.addCleanup(backfill.stop)
        self.addCleanup(lm._LAST_BACKFILL_AT.clear)

    def test_default_callers_keep_backfilling_every_time(self):
        lm._ensure_master_table('melhoria')
        lm._ensure_master_table('melhoria')
        self.assertEqual(self.backfill.call_count, 2)

    def test_backfill_can_be_skipped(self):
        lm._ensure_master_table('reposicao', backfill=False)
        self.backfill.assert_not_called()

    def test_min_interval_throttles_repeated_backfills_per_kind(self):
        lm._ensure_master_table('reposicao', min_interval=60)
        lm._ensure_master_table('reposicao', min_interval=60)
        lm._ensure_master_table('melhoria', min_interval=60)
        self.assertEqual(self.backfill.call_count, 2)


class MasterRoutesTests(unittest.TestCase):
    def _call(self, view, path):
        with app.test_request_context(path):
            return view.__wrapped__()

    def test_data_only_syncs_when_requested(self):
        with mock.patch.object(lm, '_ensure_master_table') as ensure, \
                mock.patch.object(lm, '_list_master_rows', return_value=[]):
            self._call(lm.sq_lista_mestra_reposicao_data, '/sqe/administrativo/lista_reposicao/data?marca=Chery')
            self.assertFalse(ensure.call_args.kwargs['backfill'])
            self._call(lm.sq_lista_mestra_melhoria_data, '/sqe/administrativo/lista_melhoria/data?marca=Chery&sync=1')
            self.assertTrue(ensure.call_args.kwargs['backfill'])
            self.assertEqual(ensure.call_args.kwargs['min_interval'], lm.MASTER_BACKFILL_MIN_INTERVAL_SECONDS)

    def test_exports_and_archive_are_read_only(self):
        with mock.patch.object(lm, '_ensure_master_table') as ensure, \
                mock.patch.object(lm, '_list_master_rows', return_value=[]), \
                mock.patch.object(lm, '_export_master_rows', return_value='xlsx'):
            self._call(lm.sq_lista_mestra_reposicao_export, '/x?marca=Chery')
            self._call(lm.sq_lista_mestra_reposicao_arquivo_export, '/x?marca=Chery')
            self._call(lm.sq_lista_mestra_melhoria_export, '/x?marca=Chery')
            self._call(lm.sq_lista_mestra_reposicao_arquivo_data, '/x?marca=Chery')
        self.assertEqual(ensure.call_count, 4)
        self.assertTrue(all(call.kwargs.get('backfill') is False for call in ensure.call_args_list))

    def test_page_render_uses_sqe_template_with_throttled_sync(self):
        with mock.patch.object(lm, '_ensure_master_table') as ensure, \
                mock.patch.object(lm, 'get_profile_and_permissions', return_value=({'is_admin': True}, {})), \
                mock.patch.object(lm, 'render_template', return_value='ok') as render:
            lm._render_master_page('reposicao')
        self.assertEqual(render.call_args.args[0], 'sqe/administrativo/lista_mestra.html')
        self.assertEqual(ensure.call_args.kwargs['min_interval'], lm.MASTER_BACKFILL_MIN_INTERVAL_SECONDS)


class MasterMarkupTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        guard = mock.patch('sqlite3.connect', side_effect=AssertionError('database access in preview'))
        guard.start()
        self.addCleanup(guard.stop)

    def test_sqe_page_has_compact_toolbar_and_view_state(self):
        html = self.client.get('/sqe/administrativo/lista_melhoria').get_data(as_text=True)
        for hook in ('class="lm-toolbar"', 'id="lm-active-chips"', 'id="lm-status-legend"',
                     'data-state-key="qapp:lm:sqe:melhoria"', 'css/sqe/lista_mestra.css',
                     'id="lm-year-filter"', 'id="lm-filter-panel"', 'id="lm-detail-modal"'):
            self.assertIn(hook, html)

    def test_archive_page_is_read_only_with_own_state(self):
        html = self.client.get('/sqe/administrativo/lista_reposicao/arquivo').get_data(as_text=True)
        self.assertIn('data-read-only="true"', html)
        self.assertIn('data-delete-url-template=""', html)
        self.assertIn('qapp:lm:sqe:reposicao:arquivo', html)
        self.assertNotIn('id="lm-modal"', html)

    def test_logistica_template_keeps_legacy_layout(self):
        with app.test_request_context('/logistica/administrativo/lista_reposicao'):
            html = render_template(
                'logistica/administrativo/lista_mestra.html', system_name='logistica', page_title='Lista Mestra - Reposicao',
                kind='reposicao', brands=('Chery', 'Changan'), fields=[], is_admin=False, read_only=False,
                switch_view_url='', data_url='/d', save_url='/s', delete_url_template='', export_url='/e',
                import_url='/i', detail_url='/b', dms_preview_url='', NAV_CONFIG={}, SYSTEM_TITLES={},
                USER_PROFILE={}, USER_PERMISSIONS={}, CURRENT_ROUTE_META={},
            )
        self.assertNotIn('lm-sqe-page', html)
        self.assertNotIn('css/sqe/lista_mestra.css', html)
        self.assertIn('id="lm-detail-modal"', html)
        self.assertIn('id="lm-modal"', html)


class MasterStaticRulesTests(unittest.TestCase):
    def test_new_assets_use_theme_channels(self):
        for relative in ('static/css/sqe/lista_mestra.css', 'templates/sqe/administrativo/lista_mestra.html',
                         'templates/logistica/administrativo/lista_mestra.html'):
            self.assertNotIn('hsl(var(--', (ROOT / relative).read_text(encoding='utf-8'), relative)

    def test_script_uses_system_confirmation_and_on_demand_sync(self):
        script = (ROOT / 'static/js/logistica/administrativo/lista_mestra.js').read_text(encoding='utf-8')
        self.assertIn('window.confirmDialog', script)
        self.assertNotIn("window.confirm('Deseja excluir este registro?')", script)
        self.assertIn("url.searchParams.set('sync', '1')", script)
        self.assertIn("refresh({ sync: true })", script)
        # Filtro de status usa o mesmo valor exibido (inclui "Atrasado").
        self.assertIn("normalizeText(getFieldValue(item, 'status_melhoria') || '') !== activeStatus", script)

    def test_row_actions_do_not_offer_delete(self):
        script = (ROOT / 'static/js/logistica/administrativo/lista_mestra.js').read_text(encoding='utf-8')
        self.assertNotIn("actionClass: 'lm-delete'", script)

    def test_sqe_detail_uses_grouped_cards_with_image_fallback(self):
        script = (ROOT / 'static/js/logistica/administrativo/lista_mestra.js').read_text(encoding='utf-8')
        for hook in ("detailSection('Registro'", "detailSection('Veículo e peça'", "detailSection('Rastreabilidade'",
                     "detailSection('Falha'", 'renderDetailSummarySqe', "this.parentElement.classList.add('is-broken')",
                     'respostas preenchidas'):
            self.assertIn(hook, script)
        self.assertIn('if (isSqeList) {\n      renderDetailDataSqe(item);', script)


class MasterEditModalTests(unittest.TestCase):
    def setUp(self):
        self.script = (ROOT / 'static/js/logistica/administrativo/lista_mestra.js').read_text(encoding='utf-8')

    def test_edit_cards_are_sqe_only(self):
        self.assertIn('if (formGrid && isSqeList && item) {\n      openModalSqe(item);', self.script)
        for title in ("title: 'Acompanhamento'", "title: 'Respostas do fornecedor'", "title: 'DMS do fornecedor'", "title: 'Resultado calculado'"):
            self.assertIn(title, self.script)

    def test_edit_keeps_values_outside_the_widget_formats(self):
        # Status fora das opções e datas DD/MM/AAAA não podem ser apagados ao salvar.
        self.assertIn("current.textContent = `${raw} (atual)`;", self.script)
        self.assertIn("else effectiveField = { ...field, type: 'text' };", self.script)

    def test_unsaved_changes_require_confirmation(self):
        self.assertIn("confirmAction('Descartar as alterações não salvas deste registro?')", self.script)
        self.assertIn("modal.addEventListener('cancel'", self.script)


if __name__ == '__main__':
    unittest.main()
