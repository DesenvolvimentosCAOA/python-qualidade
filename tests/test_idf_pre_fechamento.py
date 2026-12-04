# Deve vir primeiro: o preview aponta todos os bancos (inclusive caminhos fixos de Nacionais) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from flask import Flask
from openpyxl import load_workbook

from app import db_sqlite
from app import idf_fechamento as fech
from app import idf_nacional as idf
from app.nav import ENDPOINT_ACCESS
from app.routes.nacionais import idf_pre_fechamento as routes

_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()
NOW = '2026-10-05 10:00:00'


def _csv(rows, delimiter=';'):
    return ('\r\n'.join(delimiter.join(f'"{value}"' for value in row) for row in rows) + '\r\n').encode('utf-8-sig')


def _seed():
    idf.ensure_idf_tables()
    conn = db_sqlite.get_conn('nacionais')
    try:
        for table in ('idf_import_lote', 'idf_rnc_registro', 'idf_rnc_frequencia', 'idf_producao_vin', 'idf_bom_versao',
                      'idf_bom_item', 'idf_bom_qtd', 'idf_fornecedor', 'idf_fornecedor_alias', 'idf_fornecedor_cert'):
            conn.execute(f'DELETE FROM {table}')
        conn.commit()
    finally:
        conn.close()

    def load(name, rows, delimiter=';'):
        result = idf.importar_arquivo(name, _csv(rows, delimiter), 'tester', NOW)
        assert result['status'] == 'ok', result

    load('LISTA_IDF.csv', [['Fornecedor', 'Arquivo', 'Caminho'],
                           ['ALFA', 'F0803002 - ALFA.xlsx', r'Q:\F0803002 - ALFA.xlsx'],
                           ['BETA', 'F0803002 - BETA.xlsx', r'Q:\F0803002 - BETA.xlsx'],
                           ['GAMA', 'F0803002 - GAMA.xlsx', r'Q:\F0803002 - GAMA.xlsx']])
    load('BOM.csv', [['Nº', 'Componente', 'Descrição componente', 'UNID', 'Fornecedor', 'UNI-T', 'C928', 'T19 ICE HIGH',
                      'T19 ICE LOW', 'T1E', 'T1E 48V', 'T1A', 'QTDS PÇS CHERY'],
                     ['1', 'PN-A1', 'PEÇA A1', 'Un', 'ALFA', '1', '', '2', '3', '1', '', '', '999'],
                     ['2', 'PN-A2', 'PEÇA A2', 'KG', 'Alfa Indústria LTDA', '', '', '', '', '0,5', '1,5', '2', ''],
                     ['3', 'PN-B1', 'PEÇA B1', 'Un', 'BETA', '', '4', '', '', '', '', '', '']])
    producao = [['VIN', 'Data', 'Produto']]
    seq = 0
    for produto, count, data in (('TIGGO 5X', 10, '15/09/2026'), ('TIGGO 7', 20, '20/09/2026'), ('TIGGO 8', 5, '21/09/2026'),
                                 ('UNI-T', 7, '22/09/2026'), ('CS75', 3, '23/09/2026'), ('TIGGO 7', 50, '02/10/2026')):
        for _ in range(count):
            seq += 1
            producao.append([f'VIN{seq:05d}', data, produto])
    load('Veículos Produzidos 2026.csv', producao)
    header = ['Ano', 'RNC/AQ2', 'ID_APP', 'Data', 'Fornecedor', 'Part Number', 'Qtt Reclamada', '2- Conteção',
              '3 - Retorno de 8D em atraso', 'Categoria da Reclamação']
    load('Registro.csv', [header,
                          ['2026', '1-26', 'NBR-1-26', '10/03/2026', 'ALFA', 'PN-A1', '5', 'Done', 'Done', 'RNC'],
                          ['2026', '2-26', 'NBR-2-26', '05/09/2026', 'ALFA', 'PN-A1', '3', 'On Going', 'On Going', 'RNC'],
                          ['2026', '3-26', 'NBR-3-26', '06/09/2026', 'Alfa Indústria LTDA', 'PN-A2', '1', 'Done', 'On Going', 'RNC'],
                          ['2026', '4-26', 'NBR-4-26', '07/09/2026', 'ALFA', 'PN-A1', '1', 'Done', 'Done', 'ALERTAS DA QUALIDADE'],
                          ['2026', '5-26', 'NBR-5-26', '02/10/2026', 'ALFA', 'PN-A1', '9', 'On Going', 'On Going', 'RNC'],
                          ['2026', '6-26', 'NBR-6-26', '08/09/2026', 'Fora da Carteira', 'X', '1', 'Done', 'Done', 'RNC']])
    load('Frequencia.csv', [['RNC/AQ2', 'Data', 'Mês', 'Fornecedor', 'Qtt Reclamada', 'Qtt reposta'],
                            ['1-26', '12/09/2026', 'setembro', 'ALFA', '4', ''],     # RNC antiga, ocorrência no mês
                            ['2-26', '05/09/2026', 'setembro', 'ALFA', '3', ''],
                            ['4-26', '07/09/2026', 'setembro', 'ALFA', '2', ''],     # AQ também soma peças NC
                            ['2-26', '03/10/2026', 'outubro', 'ALFA', '8', ''],     # fora do mês
                            ['9-26', '10/09/2026', 'setembro', 'ALFA', '7', '']])   # RNC fora do Registro: ignorada
    load('FORNECEDOR.csv', [['FORNECEDOR', 'Nome fantasia', '1 - Certificação - IATF 16949', 'Data da certificação', 'Valido até.',
                             'Anexa certificado.', '2 - Certificação - ISO 9001', 'Data da certificação.', 'Valido até.4'],
                            ['ALFA', 'Alfa', 'Sim', '01/01/2025', '31/12/2027', '', 'Não', '', ''],
                            ['BETA', 'Beta', 'Não', '', '', '', 'Sim', '01/01/2023', '01/08/2026']], delimiter=',')


class FormulasTest(unittest.TestCase):
    def test_iq_irnc(self):
        self.assertIsNone(fech.iq_percent(0, 1))
        self.assertAlmostEqual(fech.iq_percent(1000, 5, 5), 99.0)
        self.assertEqual(fech.irnc_percent(0, 0, 0), 100.0)
        self.assertAlmostEqual(fech.irnc_percent(1, 1, 2), (0.5 + 2) / 4 * 100)
        self.assertAlmostEqual(fech.irnc_percent(1, 1, 2, parada_linha=1), (0.5 + 2) / 4 * 0.75 * 100)

    def test_celulas_por_mes(self):
        self.assertEqual(fech.celulas_do_mes(1), {
            'pecas_produzidas': 'IQ!C4', 'pecas_nc': 'IQ!C5', 'retorno_campo': 'IQ!C6', 'irnc_nao_respondida': 'IRNC!C5',
            'irnc_em_processo': 'IRNC!D5', 'irnc_encerrada': 'IRNC!E5', 'parada_linha': 'IRNC!C7', 'isg': 'ISG!B3'})
        setembro = fech.celulas_do_mes(9)
        self.assertEqual((setembro['pecas_produzidas'], setembro['irnc_nao_respondida'], setembro['irnc_encerrada'], setembro['isg']),
                         ('IQ!K4', 'IRNC!AA5', 'IRNC!AC5', 'ISG!J3'))
        dezembro = fech.celulas_do_mes(12)
        self.assertEqual((dezembro['pecas_nc'], dezembro['irnc_nao_respondida'], dezembro['irnc_encerrada'], dezembro['isg']),
                         ('IQ!N5', 'IRNC!AJ5', 'IRNC!AL5', 'ISG!M3'))
        with self.assertRaises(ValueError):
            fech.celulas_do_mes(13)


class CalculoTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS['nacionais']).resolve()).lower().startswith(_REAL_DB_ROOT))
        _seed()
        self.result = fech.calcular(2026, 9)
        self.items = {item['chave']: item for item in self.result['itens']}

    def test_pecas_produzidas_so_chery_com_maior_qtd_por_familia(self):
        alfa = self.items['ALFA']
        # PN-A1: T19 máx(2,3)=3 × 10 + T1E 1 × 20 = 50; PN-A2: T1E máx(0,5;1,5)=1,5 × 20 + T1A 2 × 5 = 40
        self.assertEqual(alfa['pecas_produzidas'], 90)
        self.assertEqual(alfa['pecas_changan'], 7)  # UNI-T 1 × 7: só informativo
        self.assertEqual(self.items['BETA']['pecas_produzidas'], 0)
        self.assertEqual(self.items['BETA']['pecas_changan'], 12)
        self.assertEqual(self.result['veiculos'], {'T19': 10, 'T1E': 20, 'T1A': 5, 'UNI-T': 7, 'C928': 3})
        self.assertEqual(self.result['veiculos_chery'], 35)

    def test_rnc_mensal_acumulado_e_pecas_nc(self):
        alfa = self.items['ALFA']
        self.assertEqual((alfa['aq'], alfa['rnc']), (1, 2))
        self.assertEqual((alfa['nr_mes'], alfa['ep_mes'], alfa['enc_mes']), (1, 1, 0))
        self.assertEqual((alfa['nr_ac'], alfa['ep_ac'], alfa['enc_ac'], alfa['total_ano']), (1, 1, 1, 3))  # out/26 fora
        self.assertEqual(alfa['pecas_nc'], 9)  # 4 + 3 + 2 (AQ); outubro e RNC fora do Registro ficam de fora
        self.assertAlmostEqual(alfa['iq'], (1 - 9 / 90) * 100)
        self.assertAlmostEqual(alfa['irnc'], (0.5 + 1) / 3 * 100)
        self.assertEqual(self.items['GAMA']['irnc'], 100.0)
        self.assertIsNone(self.items['GAMA']['iq'])

    def test_isg_e_validacao(self):
        alfa, beta, gama = self.items['ALFA'], self.items['BETA'], self.items['GAMA']
        self.assertEqual((alfa['isg'], alfa['isg_origem'], alfa['observacoes']), (100, 'certificacao', []))
        self.assertIn('IATF 16949', alfa['isg_motivo'])
        # Decisão do usuário: sem certificação válida, ISG mantido em 100 (prática); vira observação, não pendência.
        self.assertEqual((beta['isg'], beta['isg_origem']), (100, 'pratica'))
        self.assertIn('vencida', beta['isg_motivo'])
        self.assertEqual((gama['isg'], gama['isg_origem']), (100, 'pratica'))
        self.assertIn('não localizado', gama['isg_motivo'])
        self.assertTrue(any('Mantido em 100' in o for o in gama['observacoes']))
        self.assertFalse(any('ISG' in p for item in self.items.values() for p in item['pendencias']))
        self.assertEqual(self.result['resumo']['isg_pratica'], 2)
        self.assertEqual(alfa['validacao'], 'VALIDAR')
        self.assertTrue(any('Alfa Indústria LTDA' in p for p in alfa['pendencias']))
        idf.salvar_alias('Alfa Indústria LTDA', 'ALFA', 'tester', NOW)
        alfa = {i['chave']: i for i in fech.calcular(2026, 9)['itens']}['ALFA']
        self.assertEqual((alfa['validacao'], alfa['pendencias']), ('PRONTO', []))
        self.assertTrue(any('sem itens na BOM' in p for p in gama['pendencias']))
        self.assertTrue(any('nenhum veículo Chery' in p for p in beta['pendencias']))
        self.assertTrue(any('"Fora da Carteira"' in aviso for aviso in self.result['avisos']))

    def test_memoria_e_filtro(self):
        detail = fech.memoria(self.result, 'ALFA')
        self.assertEqual([r['rnc_aq'] for r in detail['rncs']], ['4-26', '3-26', '2-26', '1-26'])
        self.assertEqual({r['rnc_aq']: r['pecas_nc_mes'] for r in detail['rncs']}, {'4-26': 2, '3-26': 0, '2-26': 3, '1-26': 4})
        idf_pecas = sum(p['pecas'] for p in detail['pecas'] if p['entra_idf'])
        self.assertEqual(idf_pecas, 90)
        cells = {c['celula']: c['valor'] for c in detail['celulas']}
        self.assertEqual((cells['IQ!K4'], cells['IQ!K5'], cells['IRNC!AA5'], cells['IRNC!AB5'], cells['IRNC!AC5'], cells['ISG!J3']),
                         (90, 9, 1, 1, 1, 100))
        self.assertIsNone(fech.memoria(self.result, 'NAO EXISTE'))
        itens = self.result['itens']
        self.assertEqual([i['chave'] for i in fech.filtrar(itens, {'rnc': 'COM'})], ['ALFA'])
        self.assertEqual([i['chave'] for i in fech.filtrar(itens, {'aq': 'SEM'})], ['BETA', 'GAMA'])
        self.assertEqual([i['chave'] for i in fech.filtrar(itens, {'q': 'gam'})], ['GAMA'])
        self.assertEqual(len(fech.filtrar(itens, {'validacao': 'PRONTO'})), 0)

    def test_avisos_de_producao_incompleta(self):
        result = fech.calcular(2026, 11)
        self.assertTrue(any('Produção importada até 02/10/2026' in aviso for aviso in result['avisos']))
        self.assertTrue(any('Nenhum veículo Chery' in aviso for aviso in result['avisos']))


class RotasTest(unittest.TestCase):
    def setUp(self):
        _seed()
        self.app = Flask(__name__)
        self.app.secret_key = 'test'
        allowed = patch.object(routes, '_allowed', return_value=True)
        allowed.start()
        self.addCleanup(allowed.stop)

    def _call(self, view, query):
        with self.app.test_request_context(f'/x?{query}'):
            response = view.__wrapped__()
            if isinstance(response, tuple):
                response, status = response
                response.status_code = status
            response.direct_passthrough = False
            response.get_data()
        return response

    def test_endpoints_herdam_permissao(self):
        page = ENDPOINT_ACCESS['main.nacionais_idf_pre_fechamento']
        self.assertEqual(page, {'sistema': 'nacionais', 'menu': 'Fechamento IDF', 'pagina': 'Pré-fechamento IDF'})
        for endpoint in ('main.nacionais_idf_pre_fechamento_dados', 'main.nacionais_idf_pre_fechamento_fornecedor',
                         'main.nacionais_idf_pre_fechamento_export'):
            self.assertEqual(ENDPOINT_ACCESS[endpoint], page)

    def test_dados_filtrados_sem_memoria_interna(self):
        payload = self._call(routes.nacionais_idf_pre_fechamento_dados, 'ano=2026&mes=9&rnc=COM').get_json()
        self.assertTrue(payload['ok'])
        self.assertNotIn('_memoria', payload)
        self.assertEqual([i['chave'] for i in payload['itens']], ['ALFA'])
        self.assertEqual(payload['resumo']['fornecedores'], 3)
        self.assertEqual(self._call(routes.nacionais_idf_pre_fechamento_dados, 'ano=2026&mes=13').status_code, 400)

    def test_fornecedor_e_sem_permissao(self):
        ok = self._call(routes.nacionais_idf_pre_fechamento_fornecedor, 'ano=2026&mes=9&chave=ALFA').get_json()
        self.assertEqual(ok['item']['pecas_produzidas'], 90)
        self.assertEqual(self._call(routes.nacionais_idf_pre_fechamento_fornecedor, 'ano=2026&mes=9&chave=X').status_code, 404)
        with patch.object(routes, '_allowed', return_value=False):
            denied = self._call(routes.nacionais_idf_pre_fechamento_dados, 'ano=2026&mes=9')
        self.assertEqual(denied.status_code, 403)
        self.assertFalse(denied.get_json()['ok'])

    def test_exportacao_xlsx(self):
        conn = db_sqlite.get_conn('nacionais')
        try:
            conn.execute("UPDATE idf_fornecedor SET arquivo = '=HYPERLINK(\"http://x\")' WHERE chave = 'GAMA'")
            conn.commit()
        finally:
            conn.close()
        response = self._call(routes.nacionais_idf_pre_fechamento_export, 'ano=2026&mes=9')
        workbook = load_workbook(BytesIO(response.data))
        self.assertEqual(workbook.sheetnames, ['Pré-fechamento', 'Células do mês', 'Peças por PN', 'RNC-AQ', 'Ajustes', 'Parâmetros'])
        main = workbook['Pré-fechamento']
        header = [cell.value for cell in main[1]]
        rows = {row[0]: dict(zip(header, row)) for row in main.iter_rows(min_row=2, values_only=True)}
        self.assertEqual(set(rows), {'ALFA', 'BETA', 'GAMA'})
        self.assertEqual(rows['ALFA']['Peças produzidas (Chery)'], 90)
        self.assertEqual((rows['ALFA']['Origem do ISG'], rows['GAMA']['Origem do ISG'], rows['GAMA']['ISG']),
                         ('Certificação no cadastro', 'Mantido em 100 (prática)', 100))
        self.assertEqual(rows['GAMA']['Planilha IDF'], '=HYPERLINK("http://x")')
        self.assertEqual(main.cell(row=4, column=2).data_type, 's')  # texto, não fórmula
        cells = [row for row in workbook['Células do mês'].iter_rows(min_row=2, values_only=True) if row[0] == 'ALFA']
        self.assertIn(('ALFA', 'F0803002 - ALFA.xlsx', 'Peças produzidas', 'IQ!K4', 90, 90, 'Não'), cells)
        filtered = load_workbook(BytesIO(self._call(routes.nacionais_idf_pre_fechamento_export, 'ano=2026&mes=9&aq=COM').data))
        self.assertEqual(filtered['Pré-fechamento'].max_row, 2)


if __name__ == '__main__':
    unittest.main()
