# Deve vir primeiro: o preview aponta todos os bancos (inclusive caminhos fixos de Nacionais) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import io
import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from flask import Flask
from openpyxl import Workbook

from app import db_sqlite
from app import idf_nacional as idf
from app.nav import ENDPOINT_ACCESS
from app.routes.nacionais import idf as idf_routes

_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()
NOW = '2026-11-10 10:00:00'

REGISTRO_HEADER = ['Ano', 'RNC/AQ2', 'ID_APP', 'Data', 'Modelo', 'Fornecedor', 'Part Number', 'Part Name', 'Categoria',
                   'Qtt Reclamada', 'Status Geral', '1 - Aguardando envio', '2- Conteção', '3 - Retorno de 8D em atraso',
                   'Categoria da Reclamação']


def _csv(rows, delimiter=';', encoding='utf-8-sig'):
    lines = [delimiter.join(f'"{str(value)}"' for value in row) for row in rows]
    return ('\r\n'.join(lines) + '\r\n').encode(encoding)


def _registro_rows():
    return [REGISTRO_HEADER,
            ['2026', '85-26', 'NBR-432-26', '09/09/2026', '', 'Marelli', 'B313\n', 'GALERIA\n', 'Funcional', '1', '', 'Done', 'Done', 'On Going', 'RNC'],
            ['2026', '84-26', 'NBR-428-26', '22/09/2026', '', 'Pirelli Pneus LTDA', 'B529', 'PNEU', 'Funcional', '7', '', 'Done', 'On Going', 'On Going', 'RNC'],
            ['2026', '83-26', 'NBR-400-26', '10/08/2026', '', 'Marelli', 'B313', 'GALERIA', 'Funcional', '2', '', 'Done', 'Done', 'Done', 'ALERTAS DA QUALIDADE'],
            ['2026', '85-26', 'NBR-432-26', '09/09/2026', '', 'Marelli', 'B313', 'CÓPIA', 'Funcional', '9', '', 'Done', 'Done', 'Done', 'RNC'],
            ['2026', '', 'NBR-1-26', '01/09/2026', '', 'X', '', '', '', '', '', '', '', '', 'RNC']]


def _xlsx(rows, title='Sheet1', blank_rows=0):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title
    for _ in range(blank_rows):
        sheet.append([None])
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


class IdfRegrasTest(unittest.TestCase):
    def test_normalizacao(self):
        self.assertEqual(idf.hkey(' 2- Conteção '), '2 CONTECAO')
        self.assertEqual(idf.hkey('Data limite para \nResposta'), 'DATA LIMITE PARA RESPOSTA')
        self.assertEqual(idf.parse_number('2,31'), 2.31)
        self.assertEqual(idf.parse_number('1.234,5'), 1234.5)
        self.assertEqual(idf.parse_number('1213.63'), 1213.63)
        self.assertIsNone(idf.parse_number(''))
        self.assertEqual(idf.parse_date('09/11/2026'), date(2026, 11, 9))
        self.assertEqual(idf.parse_date('46335'), date(2026, 11, 9))
        self.assertEqual(idf.parse_date(46335), date(2026, 11, 9))
        self.assertIsNone(idf.parse_date('31/02/2026'))

    def test_familia_categoria_status(self):
        self.assertEqual(idf.familia_do_produto('CONJUNTO TRIM TIGGO 8 FL3 ICE'), 'T1A')
        self.assertEqual(idf.familia_do_produto('CAOACHERY TIGGO 7 1.5 SPORT'), 'T1E')
        self.assertEqual(idf.familia_do_produto('TIGGO 5X PRO'), 'T19')
        self.assertEqual(idf.familia_do_produto('CHANGAN CS75 PLUS'), 'C928')
        self.assertEqual(idf.familia_do_produto('', 'UNI-T'), 'UNI-T')
        self.assertEqual(idf.familia_do_produto('OUTRO CARRO'), '')
        self.assertEqual(idf.familia_da_coluna_bom('T19 48V ADAS HIGH'), 'T19')
        self.assertEqual(idf.familia_da_coluna_bom('T1E AD'), 'T1E')
        self.assertEqual(idf.familia_da_coluna_bom('UNI-T'), 'UNI-T')
        self.assertEqual(idf.familia_da_coluna_bom('T1EX'), '')
        self.assertEqual(idf.categoria_normalizada('ALERTAS DA QUALIDADE'), 'AQ')
        self.assertEqual(idf.categoria_normalizada('Alerta de Qualidade'), 'AQ')
        self.assertEqual(idf.categoria_normalizada('RNC'), 'RNC')
        self.assertEqual(idf.status_idf('On Going', 'Done'), 'Não Respondido')
        self.assertEqual(idf.status_idf('', ''), 'Não Respondido')
        self.assertEqual(idf.status_idf('Done', 'Pending'), 'Em Andamento')
        self.assertEqual(idf.status_idf(' done ', 'DONE'), 'Concluído')

    def test_resolver_fornecedor(self):
        carteira = ['MARELLI', 'PIRELLI', 'BOSCH FLEX', 'BOSCH WIPER', 'MOURA', '3M']
        self.assertEqual(idf.resolver_fornecedor('Marelli', carteira, {}), ('MARELLI', 'exato'))
        self.assertEqual(idf.resolver_fornecedor('BOSCH (flex)', carteira, {}), ('BOSCH FLEX', 'exato'))
        self.assertEqual(idf.resolver_fornecedor('Pirelli Pneus LTDA', carteira, {}), ('PIRELLI', 'auto'))
        self.assertEqual(idf.resolver_fornecedor('Baterias Moura', carteira, {}), ('MOURA', 'auto'))
        self.assertEqual(idf.resolver_fornecedor('3M do Brasil', carteira, {}), ('3M', 'auto'))
        self.assertEqual(idf.resolver_fornecedor('Robert Bosch', carteira, {}), ('', ''))
        self.assertEqual(idf.resolver_fornecedor('Mourao', carteira, {}), ('', ''))  # só palavras inteiras
        self.assertEqual(idf.resolver_fornecedor('Robert Bosch', carteira, {'ROBERT BOSCH': 'BOSCH FLEX'}), ('BOSCH FLEX', 'alias'))
        self.assertEqual(idf.resolver_fornecedor('Baterias Moura', carteira, {'BATERIAS MOURA': ''}), ('', 'alias'))
        self.assertEqual(idf.resolver_fornecedor('Marelli Pirelli', carteira, {}), ('', ''))  # ambíguo


class IdfImportacaoTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS['nacionais']).resolve()).lower().startswith(_REAL_DB_ROOT))
        idf.ensure_idf_tables()
        conn = db_sqlite.get_conn('nacionais')
        try:
            for table in ('idf_import_lote', 'idf_rnc_registro', 'idf_rnc_frequencia', 'idf_producao_vin', 'idf_bom_versao',
                          'idf_bom_item', 'idf_bom_qtd', 'idf_fornecedor', 'idf_fornecedor_alias', 'idf_fornecedor_cert'):
                conn.execute(f'DELETE FROM {table}')
            conn.commit()
        finally:
            conn.close()

    def _import(self, name, content, confirm=False):
        return idf.importar_arquivo(name, content, 'tester', NOW, confirmar_reducao=confirm)

    def _rows(self, sql, params=()):
        conn = db_sqlite.get_conn('nacionais')
        try:
            return [dict(row) for row in conn.execute(sql, params)]
        finally:
            conn.close()

    def test_registro_utf16_duplicados_e_status(self):
        result = self._import('BD - Master List.csv', _csv(_registro_rows(), encoding='utf-16'))
        self.assertEqual(result['status'], 'ok', result)
        self.assertEqual(result['base'], 'registro')
        self.assertEqual((result['linhas_aceitas'], result['linhas_rejeitadas'], result['duplicadas']), (4, 1, 1))
        rows = self._rows('SELECT rnc_aq, categoria, status_idf, duplicado, part_number, mes, qtd_reclamada FROM idf_rnc_registro ORDER BY id')
        self.assertEqual([r['rnc_aq'] for r in rows], ['85-26', '84-26', '83-26', '85-26'])
        self.assertEqual(rows[0], {'rnc_aq': '85-26', 'categoria': 'RNC', 'status_idf': 'Em Andamento', 'duplicado': 0,
                                   'part_number': 'B313', 'mes': 9, 'qtd_reclamada': 1.0})
        self.assertEqual(rows[1]['status_idf'], 'Não Respondido')
        self.assertEqual(rows[2]['categoria'], 'AQ')
        self.assertEqual(rows[3]['duplicado'], 1)

    def test_reimportacao_identica_e_reducao_exige_confirmacao(self):
        content = _csv(_registro_rows())
        self.assertEqual(self._import('a.csv', content)['status'], 'ok')
        self.assertEqual(self._import('a.csv', content)['status'], 'ignorado')
        smaller = _csv(_registro_rows()[:2])
        result = self._import('menor.csv', smaller)
        self.assertEqual(result['status'], 'confirmar')
        self.assertEqual(len(self._rows('SELECT id FROM idf_rnc_registro')), 4)  # nada mudou
        self.assertEqual(self._import('menor.csv', smaller, confirm=True)['status'], 'ok')
        self.assertEqual(len(self._rows('SELECT id FROM idf_rnc_registro')), 1)
        statuses = [r['status'] for r in self._rows('SELECT status FROM idf_import_lote ORDER BY id')]
        self.assertEqual(statuses, ['ok', 'ok'])

    def test_frequencia_detectada_pelo_cabecalho(self):
        rows = [['RNC/AQ2', 'ID_APP', 'Data', 'Mês', 'Modelo', 'Fornecedor', 'Part Number', 'Qtt Reclamada', 'Qtt reposta',
                 'Ano', 'Categoria da Reclamação'],
                ['85-26', 'NBR-432-26', '09/09/2026', 'setembro', 'T19', 'Marelli', 'B313', '3', '', '2026', 'RNC'],
                ['85-26', 'NBR-432-26', '15/10/2026', 'outubro', 'T19', 'Marelli', 'B313', '2', '', '2026', 'RNC']]
        result = self._import('freq.csv', _csv(rows))
        self.assertEqual((result['base'], result['status'], result['linhas_aceitas']), ('frequencia', 'ok', 2))
        stored = self._rows('SELECT mes, mes_nome, qtd_reclamada FROM idf_rnc_frequencia ORDER BY id')
        self.assertEqual(stored, [{'mes': 9, 'mes_nome': 'setembro', 'qtd_reclamada': 3.0},
                                  {'mes': 10, 'mes_nome': 'outubro', 'qtd_reclamada': 2.0}])

    def test_producao_report_bruto_filtra_liberacao_e_mantem_data_mais_antiga(self):
        header = [None, 'OP', 'VIN', 'Cod. Barra', 'Codigo', 'Produto', 'Data', 'Hora', 'Tipo', 'Endereço', 'Predio']
        rows = [header,
                [None, '1', '95PEFL31DVB000001', '1', 'X', 'CAOACHERY TIGGO 7 SPORT', '15/09/2026', '00:05', 'SAIDA', 'LIBERAÇÃO FINAL', 'FAI'],
                [None, '1', '95PEFL31DVB000001', '1', 'X', 'CAOACHERY TIGGO 7 SPORT', '14/09/2026', '00:05', 'SAIDA', 'LIBERACAO FINAL', 'FAI'],
                [None, '2', '95PEFL31DVB000002', '1', 'X', 'TIGGO 8 PRO', '20/09/2026', '00:05', 'SAIDA', 'PÁTIO', 'FAI'],
                [None, '3', '95PEFL31DVB000003', '1', 'X', 'CS75 PLUS', '01/10/2026', '00:05', 'SAIDA', 'LIBERAÇÃO FINAL', 'FAI'],
                [None, '4', '95PEFL31DVB000004', '1', 'X', 'CARRO NOVO', '02/10/2026', '00:05', 'SAIDA', 'LIBERAÇÃO FINAL', 'FAI'],
                [None, '6', '95PEFL31DVB000006', '1', 'X', 'CAOACHANGAN CS55 INFINITY', '03/10/2026', '00:05', 'SAIDA', 'KEEPER FINAL SUV', 'FAI']]
        result = self._import('Report (9).xlsx', _xlsx(rows, blank_rows=6))
        self.assertEqual((result['base'], result['status'], result['linhas_aceitas'], result['duplicadas']), ('producao', 'ok', 4, 1))
        self.assertTrue(any('PÁTIO (1)' in warning for warning in result['avisos']), result['avisos'])
        stored = {r['vin'][-1]: r for r in self._rows('SELECT vin, data, mes, familia FROM idf_producao_vin')}
        self.assertEqual(stored['1']['data'], '2026-09-14')
        self.assertEqual(stored['1']['familia'], 'T1E')
        self.assertNotIn('2', stored)  # fora de LIBERAÇÃO FINAL
        self.assertEqual(stored['3']['familia'], 'C928')
        self.assertEqual(stored['4']['familia'], '')
        self.assertEqual(stored['6']['familia'], 'C655')  # KEEPER FINAL SUV = ponto final nos relatórios antigos
        self.assertTrue(any('sem família' in warning for warning in result['avisos']))

        treated = [['VIN', 'Data', 'Ano', 'Mes', 'Modelo', 'Familia', 'Produto'],
                   ['95PEFL31DVB000001', '10/09/2026', '2026', '9', 'Tiggo 7', 'T1E', 'CONJUNTO TRIM TIGGO 7'],
                   ['95PEFL31DVB000005', '11/09/2026', '2026', '9', '', 'C655', 'CONJUNTO C655']]
        second = self._import('Veículos Produzidos 2026.csv', _csv(treated))
        self.assertEqual(second['status'], 'ok', second)
        self.assertEqual(second['detalhes'], {'novos': 1, 'atualizados': 1, 'mantidos': 0})
        stored = {r['vin'][-1]: r for r in self._rows('SELECT vin, data, familia, familia_origem FROM idf_producao_vin')}
        self.assertEqual(stored['1']['data'], '2026-09-10')
        self.assertEqual((stored['5']['familia'], stored['5']['familia_origem']), ('C655', 'arquivo'))

    def test_bom_versoes_e_colunas_calculadas_ignoradas(self):
        rows = [['Nº', 'Componente', 'Descrição componente', 'UNID', 'Fornecedor', 'UNI-T', 'C928', 'T19 ICE HIGH', 'T19 ICE LOW',
                 'T1E', 'T1E AD', 'T1A', 'QTDS PÇS CHERY', 'CHANGAN', 'UNI-T', 'T19'],
                ['2', 'B016', 'PRIMER', 'KG', 'AXALTA', '2,31', '', '2,31', '2,442', '1', '', '', '999', '999', '9', '9'],
                ['3', 'B017', 'PNEU', 'Un', 'PIRELLI', '', '', '', '', '5', '5', '4', '', '', '', ''],
                ['', '', '', '', '', '', '', '', '', '', '', '', '', '', '', '']]
        result = self._import('BOM.csv', _csv(rows, encoding='utf-16'))
        self.assertEqual((result['base'], result['status'], result['linhas_aceitas']), ('bom', 'ok', 2), result)
        qtd = self._rows('''SELECT i.part_number, q.versao, q.familia, q.qtd FROM idf_bom_qtd q JOIN idf_bom_item i ON i.id = q.item_id
                            ORDER BY i.part_number, q.versao''')
        self.assertEqual([(r['part_number'], r['versao'], r['familia'], r['qtd']) for r in qtd], [
            ('B016', 'T19 ICE HIGH', 'T19', 2.31), ('B016', 'T19 ICE LOW', 'T19', 2.442), ('B016', 'T1E', 'T1E', 1.0),
            ('B016', 'UNI-T', 'UNI-T', 2.31),
            ('B017', 'T1A', 'T1A', 4.0), ('B017', 'T1E', 'T1E', 5.0), ('B017', 'T1E AD', 'T1E', 5.0)])
        self._import('BOM v2.csv', _csv(rows[:2]), confirm=True)
        self.assertEqual(len(self._rows('SELECT id FROM idf_bom_versao')), 2)  # versões anteriores preservadas

    def test_carteira_cadastro_sem_contatos_e_resumo(self):
        lista = [['Fornecedor', 'Arquivo', 'Caminho'],
                 ['MARELLI', 'F0803002 - MARELLI.xlsx', r'Q:\x\F0803002 - MARELLI.xlsx'],
                 ['PIRELLI', 'F0803002 - PIRELLI.xlsx', r'Q:\x\F0803002 - PIRELLI.xlsx'],
                 ['MOURA', 'F0803002 - MOURA.xlsx', r'Q:\x\F0803002 - MOURA.xlsx']]
        self.assertEqual(self._import('LISTA_IDF.csv', _csv(lista))['status'], 'ok')
        cadastro = [['FORNECEDOR', 'Nome fantasia', 'E-mail.', 'Telefone', '1 - Certificação - IATF 16949', 'Data da certificação',
                     'Valido até.', 'Anexa certificado.', '2 - Certificação - ISO 9001', 'Data da certificação.', 'Valido até.4',
                     'Anexa certificado', '3 - Certificação - ISO 14001.', 'Data da certificação5', 'Valido até.6'],
                    ['Baterias Moura', 'Moura', 'pessoa@exemplo.com', '62 9999', 'Sim', '14/07/2021', '13/07/2027', '', 'Não', '', '', '', 'sim', '', ''],
                    ['Marelli', 'Marelli', 'outra@exemplo.com', '11 8888', '', '', '', '', '', '', '', '', '', '', '']]
        result = self._import('FORNECEDOR.csv', _csv(cadastro, delimiter=','))
        self.assertEqual((result['base'], result['status']), ('fornecedor', 'ok'), result)
        certs = self._rows('SELECT * FROM idf_fornecedor_cert ORDER BY id')
        self.assertEqual([(c['fornecedor'], c['tipo'], c['possui'], c['valido_ate']) for c in certs],
                         [('Baterias Moura', 'IATF 16949', 'SIM', '2027-07-13'), ('Baterias Moura', 'ISO 9001', 'NAO', None),
                          ('Baterias Moura', 'ISO 14001', 'SIM', None), ('Marelli', '', '', None)])
        self.assertNotIn('exemplo.com', json.dumps(certs))
        self._import('reg.csv', _csv(_registro_rows()))
        self._import('prod.csv', _csv([['VIN', 'Data', 'Produto'], ['V1', '09/09/2026', 'TIGGO 7'], ['V2', '10/09/2026', 'UNI-T'],
                                       ['V3', '01/01/2025', 'TIGGO 8']]))

        resumo = idf.resumo_bases(2026)
        setembro = resumo['producao_mensal'][8]
        self.assertEqual((setembro['T1E'], setembro['UNI-T'], setembro['chery'], setembro['changan'], setembro['total']), (1, 1, 1, 1, 2))
        registro = next(b for b in resumo['bases'] if b['base'] == 'registro')
        self.assertEqual((registro['rnc'], registro['aq'], registro['duplicadas']), (2, 1, 1))
        self.assertEqual(registro['status'], {'Em Andamento': 1, 'Não Respondido': 1})
        corr = {item['nome']: item for item in resumo['correspondencias']}
        self.assertEqual((corr['Pirelli Pneus LTDA']['chave'], corr['Pirelli Pneus LTDA']['tipo']), ('PIRELLI', 'auto'))
        self.assertEqual(corr['Baterias Moura']['tipo'], 'auto')
        carteira = {item['chave']: item for item in resumo['carteira']}
        self.assertEqual(carteira['MOURA']['certificacoes'], ['IATF 16949', 'ISO 14001'])
        self.assertEqual(carteira['MARELLI']['rnc_ano'], 2)
        self.assertEqual(carteira['MARELLI']['certificacoes'], [])
        self.assertTrue(carteira['MARELLI']['no_cadastro'])

        idf.salvar_alias('Baterias Moura', idf.FORA_DA_CARTEIRA, 'tester', NOW)
        resumo = idf.resumo_bases(2026)
        corr = {item['nome']: item for item in resumo['correspondencias']}
        self.assertEqual((corr['Baterias Moura']['chave'], corr['Baterias Moura']['tipo']), ('', 'alias'))
        self.assertEqual({item['chave']: item for item in resumo['carteira']}['MOURA']['certificacoes'], [])
        idf.salvar_alias('Baterias Moura', '', 'tester', NOW)
        self.assertEqual(self._rows('SELECT * FROM idf_fornecedor_alias'), [])
        with self.assertRaises(ValueError):
            idf.salvar_alias('Qualquer', 'NAO EXISTE', 'tester', NOW)

    def test_arquivo_nao_reconhecido_e_formato_invalido(self):
        self.assertEqual(self._import('x.csv', _csv([['A', 'B'], ['1', '2']]))['status'], 'erro')
        self.assertEqual(self._import('x.pdf', b'%PDF')['status'], 'erro')
        self.assertEqual(self._import('vazio.csv', b'')['status'], 'erro')


class IdfRotasTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.secret_key = 'test'

    def test_subendpoints_herdam_permissao_da_pagina(self):
        page = ENDPOINT_ACCESS['main.nacionais_idf_bases']
        self.assertEqual(page, {'sistema': 'nacionais', 'menu': 'Fechamento IDF', 'pagina': 'Bases IDF'})
        for endpoint in ('main.nacionais_idf_bases_resumo', 'main.nacionais_idf_bases_importar',
                         'main.nacionais_idf_bases_correspondencia'):
            self.assertEqual(ENDPOINT_ACCESS[endpoint], page)

    def test_post_sem_interagir_retorna_403_json(self):
        with patch.object(idf_routes, '_allowed', return_value=False), \
                self.app.test_request_context('/x', method='POST', data={}):
            response, status = idf_routes.nacionais_idf_bases_importar.__wrapped__()
        self.assertEqual(status, 403)
        self.assertFalse(response.get_json()['ok'])

    def test_importar_sem_arquivo_retorna_400(self):
        with patch.object(idf_routes, '_allowed', return_value=True), \
                self.app.test_request_context('/x', method='POST', data={}):
            response, status = idf_routes.nacionais_idf_bases_importar.__wrapped__()
        self.assertEqual(status, 400)


if __name__ == '__main__':
    unittest.main()
