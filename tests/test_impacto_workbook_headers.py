import scripts.preview_system_ui  # noqa: F401  (binds e caminhos *.db em pasta temporária antes de importar as rotas)
import unittest
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from openpyxl import Workbook
from werkzeug.datastructures import FileStorage

from app.routes.banco_dados.impacto_manufatura import SOURCE_DEFS, _load_workbook_rows


class ImpactoWorkbookHeadersTest(unittest.TestCase):
    def load(self, workbook, source='fai'):
        stream = BytesIO()
        workbook.save(stream)
        workbook.close()
        stream.seek(0)
        return _load_workbook_rows(FileStorage(stream=stream, filename='impacto.xlsx'), SOURCE_DEFS[source])

    def table(self, sheet, source='fai', identity='16991'):
        columns = SOURCE_DEFS[source]['columns']
        sheet.append(columns)
        sheet.append([identity if column == 'ID' else 'valor' for column in columns])

    def test_standard_headers_for_all_sources(self):
        for source in SOURCE_DEFS:
            with self.subTest(source=source):
                workbook = Workbook()
                self.table(workbook.active, source)
                self.assertEqual(len(self.load(workbook, source)), 1)

    def test_title_and_blank_rows_before_header(self):
        workbook = Workbook()
        workbook.active.append(['ID'])
        workbook.active.append([])
        self.table(workbook.active)
        self.assertEqual(self.load(workbook)[0]['ID'], '16991')

    def test_finds_data_when_cover_sheet_is_active(self):
        workbook = Workbook()
        workbook.active.append(['Resumo'])
        self.table(workbook.create_sheet('Dados'))
        self.assertEqual(self.load(workbook)[0]['ID'], '16991')

    def test_active_sheet_takes_precedence(self):
        workbook = Workbook()
        self.table(workbook.active)
        self.table(workbook.create_sheet('Outra'), identity='999')
        self.assertEqual(self.load(workbook)[0]['ID'], '16991')

    def test_ambiguous_nonactive_sheets_rejected(self):
        workbook = Workbook()
        self.table(workbook.create_sheet('Uma'))
        self.table(workbook.create_sheet('Outra'))
        with self.assertRaisesRegex(ValueError, 'Mais de uma aba'):
            self.load(workbook)

    def test_normalized_reordered_headers_and_extra_columns(self):
        workbook = Workbook()
        columns = list(reversed(SOURCE_DEFS['fai']['columns']))
        workbook.active.append([' \ufeff' + column.upper() + '\n' for column in columns] + ['STATUS'])
        workbook.active.append([column for column in columns] + ['LIBERADO'])
        payload = self.load(workbook)[0]
        self.assertEqual(payload, {column: column for column in columns})

    def test_missing_columns_identifies_sheet_and_row(self):
        workbook = Workbook()
        workbook.active.title = 'Dados'
        workbook.active.append(['Titulo'])
        workbook.active.append(SOURCE_DEFS['fai']['columns'][:-1])
        with self.assertRaisesRegex(ValueError, 'Dados.*linha 2.*Criticidade'):
            self.load(workbook)

    def test_duplicate_headers_rejected(self):
        workbook = Workbook()
        workbook.active.append(SOURCE_DEFS['fai']['columns'] + ['DATA'])
        with self.assertRaisesRegex(ValueError, 'duplicados'):
            self.load(workbook)

    def test_missing_id_reports_actual_row(self):
        workbook = Workbook()
        workbook.active.append(['Titulo'])
        self.table(workbook.active, identity='')
        with self.assertRaisesRegex(ValueError, 'linha 3'):
            self.load(workbook)

    def test_incorrect_excel_dimensions_do_not_truncate_columns_or_rows(self):
        for dimension in ('A1', 'A1:A3', 'A1:M1'):
            with self.subTest(dimension=dimension):
                workbook = Workbook()
                workbook.active.title = 'Relatorio_FAI'
                self.table(workbook.active)
                workbook.active.append(['16992'] + ['segundo'] * 12)
                original = BytesIO()
                workbook.save(original)
                workbook.close()
                rewritten = BytesIO()
                with ZipFile(original) as source, ZipFile(rewritten, 'w') as target:
                    for entry in source.infolist():
                        data = source.read(entry.filename)
                        if entry.filename == 'xl/worksheets/sheet1.xml':
                            root = ElementTree.fromstring(data)
                            root.find('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}dimension').set('ref', dimension)
                            data = ElementTree.tostring(root)
                        target.writestr(entry, data)
                rewritten.seek(0)
                rows = _load_workbook_rows(
                    FileStorage(stream=rewritten, filename='report.xlsx'), SOURCE_DEFS['fai']
                )
                self.assertEqual([row['ID'] for row in rows], ['16991', '16992'])
                self.assertEqual(rows[1]['Criticidade'], 'segundo')


if __name__ == '__main__':
    unittest.main()
