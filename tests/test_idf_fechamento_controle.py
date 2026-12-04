# Deve vir primeiro: o preview aponta todos os bancos (inclusive caminhos fixos de Nacionais) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import csv
import io
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app import db_sqlite
from app import idf_fechamento_controle as ctrl
from app import idf_nacional as idf
from app.nav import ENDPOINT_ACCESS
from app.routes.nacionais import idf_pre_fechamento as routes
from tests.test_idf_pre_fechamento import _csv, _seed

_REAL_DB_ROOT = str((Path(__file__).resolve().parents[1] / 'dbfiles').resolve()).lower()
ROOT = Path(__file__).resolve().parents[1]
NOW = '2026-10-06 09:00:00'
JUST = 'Conferido com o comprador responsável.'


def _reset_controle():
    ctrl.ensure_tables()
    conn = db_sqlite.get_conn('nacionais')
    try:
        for table in ('idf_fechamento', 'idf_fechamento_ajuste', 'idf_fechamento_versao', 'idf_fechamento_item',
                      'idf_fechamento_evento'):
            conn.execute(f'DELETE FROM {table}')
        conn.commit()
    finally:
        conn.close()


def _resolve_all():
    """Resolve as 3 pendências do cenário: correspondência (alias), sem BOM (ajuste) e sem veículo Chery (aceite)."""
    idf.salvar_alias('Alfa Indústria LTDA', 'ALFA', 'tester', NOW)
    ctrl.salvar_ajuste(2026, 9, 'GAMA', 'pecas_produzidas', '1.234,5', 'Sem BOM: valor informado pelo comprador.', 'u1', NOW)
    ctrl.salvar_ajuste(2026, 9, 'BETA', 'aceite', None, 'Fornecedor só fornece Changan no período.', 'u1', NOW)


def _manifest(rows, status='OK', change=None, pasta=None):
    """Manifesto como o executor VBA gera, a partir das linhas do comando (pasta = teste em cópia)."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=';', quoting=csv.QUOTE_ALL, lineterminator='\r\n')
    writer.writerow(ctrl.MANIFESTO_COLUNAS)
    for row in rows:
        relido = row['Valor']
        if change and change(row):
            relido = '999'
        caminho = pasta + '\\' + row['Caminho'].rsplit('\\', 1)[-1] if pasta else row['Caminho'].lower() + '\\'
        writer.writerow([row['Ano'], row['Mes'], row['Versao'], row['Fornecedor'], row['Planilha'], caminho, row['Aba'],
                         row['Celula'], '0', row['Valor'], relido, status, ''])
    return ('\ufeff' + out.getvalue()).encode('utf-8')


class ControleTest(unittest.TestCase):
    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS['nacionais']).resolve()).lower().startswith(_REAL_DB_ROOT))
        _seed()
        _reset_controle()

    def _items(self):
        return {i['chave']: i for i in ctrl.estado(2026, 9)['resultado']['itens']}

    def _resolve_all(self):
        _resolve_all()

    def test_validacoes_do_ajuste(self):
        cases = [('ALFA', 'iq', '1', JUST, 'não pode ser ajustado'), ('ALFA', 'pecas_nc', '1', 'curta', 'Justificativa'),
                 ('ALFA', 'pecas_nc', 'abc', JUST, 'numérico'), ('ALFA', 'isg', '101', JUST, 'ISG'),
                 ('ALFA', 'nr_ac', '1,5', JUST, 'inteiros'), ('ALFA', 'pecas_nc', '-1', JUST, 'intervalo'),
                 ('XPTO', 'pecas_nc', '1', JUST, 'carteira'), ('GAMA', 'aceite', None, 'Sem pendência alguma aqui', None)]
        for chave, campo, valor, just, expected in cases:
            if expected is None:
                continue
            with self.subTest(campo=campo, valor=valor):
                with self.assertRaises(ctrl.FechamentoErro) as ctx:
                    ctrl.salvar_ajuste(2026, 9, chave, campo, valor, just, 'u1', NOW)
                self.assertIn(expected, str(ctx.exception))

    def test_ajuste_recalcula_e_resolve_pendencias(self):
        ctrl.salvar_ajuste(2026, 9, 'ALFA', 'pecas_nc', '18', JUST, 'u1', NOW)
        alfa = self._items()['ALFA']
        self.assertEqual((alfa['pecas_nc'], alfa['calculado']['pecas_nc']), (18.0, 9))
        self.assertAlmostEqual(alfa['iq'], (1 - 18 / 90) * 100)
        self.assertEqual(alfa['ajustes']['pecas_nc']['valor_calculado'], 9)
        ctrl.salvar_ajuste(2026, 9, 'ALFA', 'pecas_nc', '20', JUST, 'u2', NOW)  # substitui o anterior
        self.assertEqual(self._items()['ALFA']['pecas_nc'], 20.0)
        gama = self._items()['GAMA']
        self.assertEqual(gama['validacao'], 'VALIDAR')
        ctrl.salvar_ajuste(2026, 9, 'GAMA', 'pecas_produzidas', '500', JUST, 'u1', NOW)
        gama = self._items()['GAMA']
        self.assertEqual((gama['validacao'], gama['pendencias'], gama['iq']), ('PRONTO', [], 100.0))
        ctrl.salvar_ajuste(2026, 9, 'BETA', 'aceite', None, JUST, 'u1', NOW)
        beta = self._items()['BETA']
        self.assertEqual(beta['validacao'], 'PRONTO')
        self.assertTrue(beta['pendencias_aceitas'])
        ctrl.salvar_ajuste(2026, 9, 'ALFA', 'isg', '50', JUST, 'u1', NOW)
        self.assertEqual(self._items()['ALFA']['isg_origem'], 'ajuste')
        estado = ctrl.estado(2026, 9)
        ajuste_id = estado['resultado']['itens'][0]['ajustes']['pecas_nc']['id']
        ctrl.remover_ajuste(2026, 9, ajuste_id, 'lançado errado', 'u1', NOW)
        self.assertEqual(self._items()['ALFA']['pecas_nc'], 9)
        tipos = [e['tipo'] for e in ctrl.estado(2026, 9)['fechamento']['eventos']]
        self.assertEqual(tipos.count('ajuste'), 5)
        self.assertEqual(tipos[0], 'ajuste_removido')

    def test_validar_congelar_divergencias_reabrir(self):
        with self.assertRaises(ctrl.FechamentoErro) as ctx:
            ctrl.validar(2026, 9, '', 'chefe', NOW)
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual({d['fornecedor'] for d in ctx.exception.detalhes}, {'ALFA', 'BETA', 'GAMA'})
        self._resolve_all()
        self.assertEqual(ctrl.validar(2026, 9, 'Primeira validação', 'chefe', NOW), {'versao': 1})
        estado = ctrl.estado(2026, 9)
        self.assertEqual((estado['fechamento']['status'], estado['fechamento']['versao']), ('VALIDADO', 1))
        with self.assertRaises(ctrl.FechamentoErro) as ctx:
            ctrl.salvar_ajuste(2026, 9, 'ALFA', 'pecas_nc', '1', JUST, 'u1', NOW)
        self.assertEqual(ctx.exception.status, 409)
        with self.assertRaises(ctrl.FechamentoErro):
            ctrl.validar(2026, 9, '', 'chefe', NOW)

        # Bases mudam depois da validação: a versão congelada não muda e as diferenças aparecem.
        idf.importar_arquivo('mais.csv', _csv([['VIN', 'Data', 'Produto'], ['NOVO1', '29/09/2026', 'TIGGO 5X']]), 'u', NOW)
        estado = ctrl.estado(2026, 9)
        frozen = {i['chave']: i for i in estado['resultado']['itens']}
        self.assertEqual(frozen['ALFA']['pecas_produzidas'], 90)
        self.assertEqual(frozen['GAMA']['pecas_produzidas'], 1234.5)
        self.assertEqual([(d['chave'], d['campo'], d['congelado'], d['atual']) for d in estado['fechamento']['divergencias']],
                         [('ALFA', 'pecas_produzidas', 90, 93)])
        detail = ctrl.detalhe(estado, 'ALFA')
        self.assertEqual(sum(p['pecas'] for p in detail['pecas'] if p['entra_idf']), 90)  # memória congelada

        with self.assertRaises(ctrl.FechamentoErro):
            ctrl.reabrir(2026, 9, 'curto', 'chefe', NOW)
        ctrl.reabrir(2026, 9, 'Produção de setembro foi complementada.', 'chefe', NOW)
        estado = ctrl.estado(2026, 9)
        self.assertEqual(estado['fechamento']['status'], 'ABERTO')
        self.assertEqual({i['chave']: i['pecas_produzidas'] for i in estado['resultado']['itens']}['ALFA'], 93)
        self.assertEqual(ctrl.validar(2026, 9, '', 'chefe', NOW), {'versao': 2})
        versoes = ctrl.estado(2026, 9)['fechamento']['versoes']
        self.assertEqual([(v['numero'], bool(v['reaberto_em'])) for v in versoes], [(2, False), (1, True)])

    def test_comando_e_manifesto(self):
        with self.assertRaises(ctrl.FechamentoErro):
            ctrl.gerar_comando(2026, 9, 'chefe', NOW)
        self._resolve_all()
        ctrl.validar(2026, 9, '', 'chefe', NOW)
        content, filename = ctrl.gerar_comando(2026, 9, 'chefe', NOW)
        self.assertEqual(filename, 'IDF_QAPP_COMANDO_2026_09_v1.csv')
        self.assertTrue(content.startswith(b'\xef\xbb\xbf'))
        rows = list(csv.DictReader(io.StringIO(content.decode('utf-8-sig')), delimiter=';'))
        self.assertEqual(len(rows), 3 * 8)
        cells = {(r['Fornecedor'], r['Aba'], r['Celula']): r for r in rows}
        alfa_iq = cells[('ALFA', 'IQ', 'K4')]
        self.assertEqual((alfa_iq['Valor'], alfa_iq['Verificacao'], alfa_iq['Caminho']), ('90', 'IQ!K3=Set', r'Q:\F0803002 - ALFA.xlsx'))
        self.assertEqual(cells[('GAMA', 'IQ', 'K4')]['Valor'], '1234.5')
        self.assertEqual(cells[('ALFA', 'IRNC', 'AB5')]['Verificacao'], 'IRNC!AA3=Set')
        self.assertEqual(cells[('ALFA', 'ISG', 'J3')]['Verificacao'], 'ISG!J2=Set')
        self.assertEqual(cells[('ALFA', 'IRNC', 'AA7')]['Campo'], 'parada_linha')

        simulated = ctrl.registrar_manifesto(2026, 9, _manifest(rows, status='SIMULADO'), 'chefe', NOW)
        self.assertFalse(simulated['publicado'])
        self.assertIn('SIMULAÇÃO', simulated['problemas'][0])
        divergent = ctrl.registrar_manifesto(2026, 9, _manifest(rows, change=lambda r: r['Celula'] == 'K5'), 'chefe', NOW)
        self.assertEqual((divergent['publicado'], divergent['total_problemas']), (False, 3))
        copia = ctrl.registrar_manifesto(2026, 9, _manifest(rows, pasta=r'C:\Teste\IDF_QAPP_TESTE_1'), 'chefe', NOW)
        self.assertEqual((copia['publicado'], copia['total_problemas']), (False, 24))
        self.assertIn('teste em cópia', copia['problemas'][0])
        missing = ctrl.registrar_manifesto(2026, 9, _manifest(rows[:-1]), 'chefe', NOW)
        self.assertIn('ausente', missing['problemas'][0])
        with self.assertRaises(ctrl.FechamentoErro):
            ctrl.registrar_manifesto(2026, 9, b'a;b\r\n1;2', 'chefe', NOW)
        ok = ctrl.registrar_manifesto(2026, 9, _manifest(rows), 'chefe', NOW)
        self.assertEqual((ok['publicado'], ok['celulas']), (True, 24))
        estado = ctrl.estado(2026, 9)
        self.assertEqual(estado['fechamento']['status'], 'PUBLICADO')
        with self.assertRaises(ctrl.FechamentoErro):
            ctrl.registrar_manifesto(2026, 9, _manifest(rows), 'chefe', NOW)
        tipos = [e['tipo'] for e in estado['fechamento']['eventos']]
        self.assertEqual(tipos[:2], ['publicado', 'manifesto_recusado'])
        self.assertIn('comando_gerado', tipos)

    def test_cabecalhos_do_executor_vba_conferem(self):
        source = (ROOT / 'scripts' / 'vba' / 'IDF_QAPP_Executor.bas').read_bytes()
        self.assertTrue(all(byte < 128 for byte in source))  # ASCII: importa no VBE sem problema de codificação
        self.assertIn(b'\r\n', source)
        text_source = source.decode('ascii')
        colunas = re.search(r'COLUNAS As String = "([^"]+)"', text_source).group(1)
        manifesto = re.search(r'MANIFESTO As String = "([^"]+)"', text_source).group(1)
        self.assertEqual(colunas.split(';'), list(ctrl.COMANDO_COLUNAS))
        self.assertEqual(manifesto.split(';'), list(ctrl.MANIFESTO_COLUNAS))
        for entrada in ('IDF_QAPP_Simular', 'IDF_QAPP_Aplicar', 'IDF_QAPP_Testar_Em_Copia'):
            self.assertIn(f'Public Sub {entrada}()', text_source)
        # O caminho efetivo (cópia ou oficial) vai para o manifesto, na posição da coluna Caminho.
        self.assertIn('Q(cmd(i, C_PLAN)) & ";" & Q(CStr(efetivo(cmd(i, C_CAMINHO)))) & ";" & Q(cmd(i, C_ABA))', text_source)
        self.assertEqual(ctrl.MANIFESTO_COLUNAS.index('Caminho'), ctrl.MANIFESTO_COLUNAS.index('Planilha') + 1)
        indices = dict(re.findall(r'Private Const (C_\w+) As Long = (\d+)', text_source))
        for const, coluna in (('C_CAMINHO', 'Caminho'), ('C_ABA', 'Aba'), ('C_CEL', 'Celula'), ('C_VALOR', 'Valor'),
                              ('C_VERIF', 'Verificacao'), ('C_VERSAO', 'Versao'), ('C_PLAN', 'Planilha')):
            self.assertEqual(int(indices[const]), ctrl.COMANDO_COLUNAS.index(coluna), const)


class RotasControleTest(unittest.TestCase):
    def setUp(self):
        _seed()
        _reset_controle()
        self.app = Flask(__name__)
        self.app.secret_key = 'test'
        for name, value in (('_allowed', True), ('_can_manage', True)):
            p = patch.object(routes, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def _call(self, view, method='GET', query='', json=None, data=None):
        with self.app.test_request_context(f'/x?{query}', method=method, json=json, data=data):
            response = view.__wrapped__()
            if isinstance(response, tuple):
                response, status = response
                response.status_code = status
            response.direct_passthrough = False
            response.get_data()
        return response

    def test_endpoints_herdam_permissao(self):
        page = ENDPOINT_ACCESS['main.nacionais_idf_pre_fechamento']
        for endpoint in ('ajuste', 'ajuste_remover', 'validar', 'reabrir', 'comando', 'manifesto', 'executor'):
            self.assertEqual(ENDPOINT_ACCESS[f'main.nacionais_idf_pre_fechamento_{endpoint}'], page)

    def test_fluxo_pelas_rotas(self):
        r = self._call(routes.nacionais_idf_pre_fechamento_validar, 'POST', json={'ano': 2026, 'mes': 9})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(len(r.get_json()['detalhes']), 3)
        r = self._call(routes.nacionais_idf_pre_fechamento_ajuste, 'POST',
                       json={'ano': 2026, 'mes': 9, 'chave': 'ALFA', 'campo': 'pecas_nc', 'valor': 'x', 'justificativa': JUST})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self._call(routes.nacionais_idf_pre_fechamento_comando, query='ano=2026&mes=9').status_code, 409)
        _resolve_all()
        r = self._call(routes.nacionais_idf_pre_fechamento_validar, 'POST', json={'ano': 2026, 'mes': 9})
        self.assertEqual(r.get_json(), {'ok': True, 'versao': 1})
        dados = self._call(routes.nacionais_idf_pre_fechamento_dados, query='ano=2026&mes=9').get_json()
        self.assertEqual((dados['fechamento']['status'], dados['fechamento']['pode_ajustar']), ('VALIDADO', False))
        comando = self._call(routes.nacionais_idf_pre_fechamento_comando, query='ano=2026&mes=9')
        self.assertEqual(comando.status_code, 200)
        self.assertIn('IDF_QAPP_COMANDO_2026_09_v1.csv', comando.headers['Content-Disposition'])
        rows = list(csv.DictReader(io.StringIO(comando.data.decode('utf-8-sig')), delimiter=';'))
        r = self._call(routes.nacionais_idf_pre_fechamento_manifesto, 'POST',
                       data={'ano': '2026', 'mes': '9', 'file': (io.BytesIO(_manifest(rows)), 'manifesto.csv')})
        self.assertEqual((r.get_json()['ok'], r.get_json()['publicado']), (True, True))
        r = self._call(routes.nacionais_idf_pre_fechamento_reabrir, 'POST', json={'ano': 2026, 'mes': 9, 'motivo': 'x'})
        self.assertEqual(r.status_code, 400)
        executor = self._call(routes.nacionais_idf_pre_fechamento_executor)
        self.assertIn(b'IDF_QAPP_Aplicar', executor.data)

    def test_gestao_exige_nivel(self):
        with patch.object(routes, '_can_manage', return_value=False):
            for view, method in ((routes.nacionais_idf_pre_fechamento_validar, 'POST'),
                                 (routes.nacionais_idf_pre_fechamento_reabrir, 'POST'),
                                 (routes.nacionais_idf_pre_fechamento_comando, 'GET'),
                                 (routes.nacionais_idf_pre_fechamento_manifesto, 'POST')):
                r = self._call(view, method, query='ano=2026&mes=9', json={} if method == 'POST' and view != routes.nacionais_idf_pre_fechamento_manifesto else None)
                self.assertEqual(r.status_code, 403, view.__name__)
        with patch.object(routes, '_allowed', return_value=False):
            r = self._call(routes.nacionais_idf_pre_fechamento_ajuste, 'POST', json={})
            self.assertEqual(r.status_code, 403)

    def test_can_manage_por_nivel(self):
        cases = [({'nivel': 'avançado', 'is_admin': False}, True, True), ({'nivel': 'Alta Liderança', 'is_admin': False}, True, True),
                 ({'nivel': 'basico', 'is_admin': False}, True, False), ({'nivel': 'avancado', 'is_admin': False}, False, False),
                 ({'nivel': 'basico', 'is_admin': True}, True, True)]
        patch.stopall()
        for profile, interact, expected in cases:
            with self.subTest(profile=profile, interact=interact), \
                    patch.object(routes, 'get_profile_and_permissions', return_value=(profile, {})), \
                    patch.object(routes, 'user_can_access', return_value=interact):
                self.assertEqual(routes._can_manage(), expected)


if __name__ == '__main__':
    unittest.main()
