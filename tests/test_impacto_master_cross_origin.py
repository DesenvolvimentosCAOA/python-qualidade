import scripts.preview_system_ui  # noqa: F401  (binds e caminhos *.db em pasta temporária antes de importar as rotas)
import sqlite3
import unittest

from app.routes.banco_dados import impacto_manufatura as impacto


class ImpactoMasterCrossOriginTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.conn.row_factory = sqlite3.Row
        self.cur = self.conn.cursor()
        impacto._ensure_master_table(self.cur)
        self.cur.execute(
            'CREATE TABLE "BD_Impacto_Master_Map" ('
            '"Origem" TEXT NOT NULL, "Source ID" TEXT NOT NULL, '
            '"Master RowID" INTEGER NOT NULL, PRIMARY KEY ("Origem", "Source ID"), '
            'UNIQUE ("Master RowID"))'
        )

    def tearDown(self):
        self.conn.close()

    @staticmethod
    def source_row(source_key, *, position='RR', inspector='FERNANDA'):
        source = impacto.SOURCE_DEFS[source_key]
        values = {
            'ID': '772817', 'Data': '19/08/2026 15:10:28', 'Inspetor': inspector,
            'Barreira': 'SHOWER', 'Barcode': '95PBFK31DVB112443',
            'VIN/Barcode': '95PBFK31DVB112443', 'Modelo': 'TIGGO 5X ICE LOW2',
            'Peça': 'LANTERNA', 'Posição': position, 'Problema': 'INFILTRACAO',
            'Estação': 'CKD', 'Resp': 'CKD', 'Criticidade': 'N1',
        }
        return source, {column: values.get(column, '') for column in source['columns']}

    def register(self, source_key, source_id, **changes):
        source, row = self.source_row(source_key, **changes)
        return impacto._sync_master_row(self.cur, source, source_id, row)

    def test_fai_then_paint_creates_one_master_row(self):
        fai_id, _ = self.register('fai', '772817')
        paint_id, created = self.register('paint', 'ROW:154458')
        self.assertEqual(paint_id, fai_id)
        self.assertFalse(created)
        self.assertEqual(self.cur.execute('SELECT COUNT(*) FROM "BD_Impacto_Master"').fetchone()[0], 1)
        self.assertEqual(self.cur.execute('SELECT COUNT(*) FROM "BD_Impacto_Master_Map"').fetchone()[0], 1)

    def test_reconcile_existing_pair_keeps_fai_and_editable_data(self):
        paint_id, _ = self.register('paint', 'ROW:154458')
        self.cur.execute(
            'UPDATE "BD_Impacto_Master" SET "BQR"=? WHERE rowid=?',
            ('CH-BQRI-150-26', paint_id),
        )
        fai_id, _ = self.register('fai', '772817')
        removed = impacto._reconcile_fai_paint_master(self.cur)
        self.assertEqual(removed, 1)
        self.assertEqual(self.cur.execute('SELECT COUNT(*) FROM "BD_Impacto_Master"').fetchone()[0], 1)
        self.assertEqual(self.cur.execute('SELECT "BQR" FROM "BD_Impacto_Master" WHERE rowid=?', (fai_id,)).fetchone()[0], 'CH-BQRI-150-26')
        self.assertIsNone(self.cur.execute('SELECT 1 FROM "BD_Impacto_Master_Map" WHERE "Master RowID"=?', (paint_id,)).fetchone())

    def test_different_position_is_not_merged(self):
        self.register('fai', '772817')
        self.register('paint', 'ROW:154458', position='LH')
        self.assertEqual(self.cur.execute('SELECT COUNT(*) FROM "BD_Impacto_Master"').fetchone()[0], 2)

    def test_conflicting_editable_data_is_not_discarded(self):
        paint_id, _ = self.register('paint', 'ROW:154458')
        self.cur.execute('UPDATE "BD_Impacto_Master" SET "BQR"=? WHERE rowid=?', ('BQR-B', paint_id))
        fai_id, _ = self.register('fai', '772817')
        self.cur.execute('UPDATE "BD_Impacto_Master" SET "BQR"=? WHERE rowid=?', ('BQR-A', fai_id))
        self.assertEqual(impacto._reconcile_fai_paint_master(self.cur), 0)
        self.assertEqual(self.cur.execute('SELECT COUNT(*) FROM "BD_Impacto_Master"').fetchone()[0], 2)

    def test_unmapped_paint_is_restored_only_when_fai_is_absent(self):
        source, row = self.source_row('paint')
        columns = source['columns']
        self.cur.execute(
            f'CREATE TABLE "{source["table"]}" ('
            + ', '.join(f'{impacto._quote(column)} TEXT' for column in columns) + ')'
        )
        self.cur.execute(
            f'INSERT INTO "{source["table"]}" ('
            + ', '.join(impacto._quote(column) for column in columns) + ') VALUES ('
            + ', '.join('?' for _ in columns) + ')',
            [row[column] for column in columns],
        )
        fai_id, _ = self.register('fai', '772817')
        impacto._backfill_unmapped_paint_master(self.cur)
        self.assertEqual(self.cur.execute('SELECT COUNT(*) FROM "BD_Impacto_Master"').fetchone()[0], 1)
        self.cur.execute('DELETE FROM "BD_Impacto_Master_Map" WHERE "Master RowID"=?', (fai_id,))
        self.cur.execute('DELETE FROM "BD_Impacto_Master" WHERE rowid=?', (fai_id,))
        impacto._backfill_unmapped_paint_master(self.cur)
        self.assertEqual(self.cur.execute('SELECT COUNT(*) FROM "BD_Impacto_Master"').fetchone()[0], 1)
        self.assertEqual(self.cur.execute('SELECT "Origem" FROM "BD_Impacto_Master"').fetchone()[0], 'Paint')
        impacto._backfill_unmapped_paint_master(self.cur)
        self.assertEqual(self.cur.execute('SELECT COUNT(*) FROM "BD_Impacto_Master"').fetchone()[0], 1)


if __name__ == '__main__':
    unittest.main()
