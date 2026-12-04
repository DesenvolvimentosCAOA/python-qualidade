import unittest
from unittest.mock import patch

from app.routes.sqe.administrativo import lista_mestra


class ListaMelhoriaColumnsTest(unittest.TestCase):
    def test_visible_improvement_columns_match_approved_order(self):
        fields = lista_mestra.MASTER_LIST_DEFS['melhoria']['fields']

        visible = lista_mestra._visible_master_fields(fields, 'melhoria')

        self.assertEqual(
            [field['label'] for field in visible],
            [
                'BQR',
                'Status',
                'Tipo',
                'Part Number',
                'Part Name',
                'Lote',
                'Data',
                'Qtde',
                'Data Email',
                'Resposta Email',
                'Causa Raiz',
                'Acoes Contencao',
                'Acoes Definitivas',
                'Observacoes',
                'BreakPoint',
            ],
        )

    def test_hidden_improvement_fields_remain_internal(self):
        fields = lista_mestra.MASTER_LIST_DEFS['melhoria']['fields']
        fields_by_key = {field['key']: field for field in fields}
        visible = lista_mestra._visible_master_fields(fields, 'melhoria')
        visible_keys = {field['key'] for field in visible}

        self.assertIn('marca', fields_by_key)
        self.assertTrue(fields_by_key['marca']['hidden'])
        self.assertNotIn('marca', visible_keys)
        self.assertNotIn('fonte_registro', visible_keys)

    def test_replacement_columns_keep_brand_visible(self):
        fields = lista_mestra.MASTER_LIST_DEFS['reposicao']['fields']

        visible = lista_mestra._visible_master_fields(fields, 'reposicao')

        self.assertIn('Marca', [field['label'] for field in visible])

    @patch.object(lista_mestra, '_ensure_master_table')
    @patch.object(lista_mestra, 'get_profile_and_permissions', return_value=({'is_admin': False}, {}))
    @patch.object(lista_mestra, 'render_template', return_value='rendered')
    def test_improvement_page_receives_the_export_column_order(
        self,
        render_template_mock,
        _permissions_mock,
        _ensure_mock,
    ):
        result = lista_mestra._render_master_page('melhoria')

        self.assertEqual(result, 'rendered')
        labels = [field['label'] for field in render_template_mock.call_args.kwargs['table_fields']]
        self.assertEqual(
            labels,
            [
                'BQR',
                'Status',
                'Tipo',
                'Part Number',
                'Part Name',
                'Lote',
                'Data',
                'Qtde',
                'Data Email',
                'Resposta Email',
                'Causa Raiz',
                'Acoes Contencao',
                'Acoes Definitivas',
                'Observacoes',
                'BreakPoint',
            ],
        )


if __name__ == '__main__':
    unittest.main()
