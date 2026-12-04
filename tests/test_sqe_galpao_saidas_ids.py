import atexit
import shutil
import tempfile
import unittest
from pathlib import Path

from app import db_sqlite

# Importar as rotas executa ensure_schema de alguns módulos: binds temporários antes.
_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()
if any(str(Path(path).resolve()).lower().startswith(_REAL_DB_ROOT) for path in db_sqlite._BINDS.values()):
    _TMP_DIR = Path(tempfile.mkdtemp(prefix='qapp_test_saidas_'))
    for _bind in list(db_sqlite._BINDS):
        db_sqlite._BINDS[_bind] = str(_TMP_DIR / _bind / 'app.db')
    atexit.register(shutil.rmtree, _TMP_DIR, True)

from app.routes.sqe.galpao import estoque, saidas  # noqa: E402

STOCK_SQL = (f'INSERT INTO {estoque.TABLE_NAME} '
             '(id, bqr, part_number, part_name, qtde, tipo, coletado, data_coleta, endereco, obs_transferencia) '
             'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
OLD_EXIT_SQL = (f'INSERT INTO {saidas.SAIDAS_TABLE_NAME} '
                '(id, bqr, part_number, part_name, qtde, tipo_saida, obs, data_saida, endereco) '
                'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')


class GalpaoSaidasIdTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS['sqe']).resolve()).lower().startswith(_REAL_DB_ROOT))
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute(f'DROP TABLE IF EXISTS {estoque.TABLE_NAME}')
            conn.execute(f'DROP TABLE IF EXISTS {saidas.SAIDAS_TABLE_NAME}')
            conn.commit()
        finally:
            conn.close()
        estoque.ensure_bd_galpao_estoque_table()
        saidas.ensure_bd_galpao_saidas_table()

    def _execute(self, sql, rows):
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.executemany(sql, rows)
            conn.commit()
        finally:
            conn.close()

    def _rows(self, sql, params=()):
        conn = db_sqlite.get_conn('sqe')
        try:
            return [dict(row) for row in conn.execute(sql, params).fetchall()]
        finally:
            conn.close()

    def _seed_reused_ids(self):
        # Linha 10 já saiu no passado com outra peça; o estoque reaproveitou o número 10.
        self._execute(OLD_EXIT_SQL, [(10, 'CH-OLD-1-26', 'PN-ANTIGO', 'PECA ANTIGA', 1, 'Retorno Fornecedor', '', '17/09/2026 08:17', 'A-1')])
        self._execute(STOCK_SQL, [
            (10, 'CH-LQRC-5-26', 'PN-10', 'CONSOLE', 1, 'BQR', 'SIM', '17/09/2026', 'DESC8/OUT26', ''),
            (11, 'CH-LQRC-5-26', 'PN-11', 'TRILHO', 3, 'BQR', 'SIM', '17/09/2026', 'DESC19/OUT26', ''),
        ])

    def test_reused_line_id_can_exit_and_keeps_line_id(self):
        self._seed_reused_ids()
        result = saidas._register_saidas([10, 11], 'Descarte', 'teste')
        self.assertEqual((result['registered_count'], result['ids']), (2, [10, 11]))
        rows = self._rows(f'SELECT id, id_estoque, part_number, tipo_saida FROM {saidas.SAIDAS_TABLE_NAME} ORDER BY id')
        self.assertEqual(rows[0], {'id': 10, 'id_estoque': 10, 'part_number': 'PN-ANTIGO', 'tipo_saida': 'Retorno Fornecedor'})
        by_part = {row['part_number']: row for row in rows}
        self.assertEqual(by_part['PN-11']['id'], 11)
        self.assertEqual(by_part['PN-10']['id_estoque'], 10)
        self.assertGreater(by_part['PN-10']['id'], 11)
        self.assertEqual(self._rows(f'SELECT id FROM {estoque.TABLE_NAME}'), [])

        listed = saidas._query_saidas({'q': 'PN-10'})['items']
        self.assertEqual([(item['id_estoque'], item['part_number']) for item in listed], [(10, 'PN-10')])
        self.assertEqual(saidas._query_saidas({'tipo': 'descarte'})['total'], 2)

    def test_same_bqr_lines_exit_independently(self):
        self._seed_reused_ids()
        saidas._register_saidas([11], 'Reparo', '')
        self.assertEqual([row['id'] for row in self._rows(f'SELECT id FROM {estoque.TABLE_NAME}')], [10])

    def test_line_already_out_is_rejected_without_partial_write(self):
        self._seed_reused_ids()
        saidas._register_saidas([11], 'Reparo', '')
        with self.assertRaisesRegex(ValueError, 'não estão mais no estoque.*11'):
            saidas._register_saidas([10, 11], 'Descarte', '')
        self.assertEqual(len(self._rows(f'SELECT id FROM {estoque.TABLE_NAME}')), 1)
        self.assertEqual(len(self._rows(f'SELECT id FROM {saidas.SAIDAS_TABLE_NAME}')), 2)

    def test_return_restores_original_line_id(self):
        self._seed_reused_ids()
        saidas._register_saidas([10], 'Descarte', '')
        key = self._rows(f'SELECT id FROM {saidas.SAIDAS_TABLE_NAME} WHERE part_number = ?', ('PN-10',))[0]['id']
        item = saidas._return_saida_to_stock(key)
        self.assertEqual((item['id'], item['saida_id']), (10, key))
        self.assertEqual(self._rows(f'SELECT id, part_number FROM {estoque.TABLE_NAME} WHERE id = 10'), [{'id': 10, 'part_number': 'PN-10'}])
        # A saída antiga de outra peça com o mesmo número continua intacta.
        self.assertEqual(self._rows(f'SELECT part_number FROM {saidas.SAIDAS_TABLE_NAME}'), [{'part_number': 'PN-ANTIGO'}])

    def test_return_blocked_when_line_id_is_in_stock(self):
        self._seed_reused_ids()
        with self.assertRaisesRegex(ValueError, 'já está em uso no estoque'):
            saidas._return_saida_to_stock(10)
        self.assertEqual(len(self._rows(f'SELECT id FROM {saidas.SAIDAS_TABLE_NAME}')), 1)

    def test_next_stock_id_never_reuses_exited_ids(self):
        self._execute(OLD_EXIT_SQL, [(40, 'B', 'PN', 'P', 1, 'Descarte', '', '01/10/2026 10:00', '')])
        self._execute(STOCK_SQL, [(12, 'A', 'PN', 'P', 1, 'BQR', 'SIM', '', '', '')])
        conn = db_sqlite.get_conn('sqe')
        try:
            self.assertEqual(estoque.next_stock_id(conn.cursor()), 41)
        finally:
            conn.close()
        created = estoque.save_galpao_estoque_item({'bqr': 'C', 'part_number': 'PN-C', 'qtde': 1})
        self.assertEqual(created['id'], 41)

    def test_ensure_backfills_line_id_for_legacy_rows(self):
        conn = db_sqlite.get_conn('sqe')
        try:
            conn.execute(f'DROP TABLE {saidas.SAIDAS_TABLE_NAME}')
            conn.execute(f'CREATE TABLE {saidas.SAIDAS_TABLE_NAME} (id INTEGER PRIMARY KEY, bqr TEXT, part_number TEXT, '
                         'part_name TEXT, qtde INTEGER, tipo_saida TEXT, obs TEXT, data_saida TEXT, endereco TEXT)')
            conn.commit()
        finally:
            conn.close()
        self._execute(OLD_EXIT_SQL, [(7, 'B', 'PN', 'P', 1, 'Descarte', '', '01/10/2026 10:00', '')])
        saidas.ensure_bd_galpao_saidas_table()
        saidas.ensure_bd_galpao_saidas_table()
        self.assertEqual(self._rows(f'SELECT id, id_estoque FROM {saidas.SAIDAS_TABLE_NAME}'), [{'id': 7, 'id_estoque': 7}])


if __name__ == '__main__':
    unittest.main()
