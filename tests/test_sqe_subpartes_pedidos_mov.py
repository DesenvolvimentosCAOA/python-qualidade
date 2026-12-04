# Deve vir primeiro: o preview aponta todos os bancos (binds e caminhos fixos) para temporários.
from scripts.preview_system_ui import app as _preview_app  # noqa: F401,I001

import sqlite3
import tempfile
from contextlib import closing
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from flask import session
from openpyxl import load_workbook

from app import access_control, db_sqlite, nav
from app.routes.sqe import subpartes

ROOT = Path(__file__).resolve().parents[1]
_REAL_DB_ROOT = str((ROOT / 'dbfiles').resolve()).lower()
GESTOR = ({'is_admin': False, 'nivel': 'lideranca'}, {})
BASICO = ({'is_admin': False, 'nivel': 'basico'}, {})
MEDIO = ({'is_admin': False, 'nivel': 'intermediario'}, {})
MOV_COLS = ('Tipo', 'Part_Number', 'Part_Name', 'Sub_Number', 'Sub_Name', 'Data', 'Endereço', 'Motivo', 'Origem', 'Qtd', 'Colaborador')


class _SubpartesBase(unittest.TestCase):
    """Dados fictícios no banco temporário do preview e chamada das views sem login."""

    def setUp(self):
        self.assertFalse(str(Path(db_sqlite._BINDS['sqe']).resolve()).lower().startswith(_REAL_DB_ROOT))
        # Nunca a pasta real de fotos (D:\Cadastros\Componente): cada teste usa uma pasta temporária.
        photo_dir = tempfile.TemporaryDirectory()
        self.addCleanup(photo_dir.cleanup)
        photo_patch = patch.object(subpartes, 'PHOTO_BASE_DIR', Path(photo_dir.name))
        photo_patch.start()
        self.addCleanup(photo_patch.stop)
        subpartes.ensure_bd_subpartes_tables()
        mov = subpartes._quote_identifier(subpartes.TABELA_SUBPARTES_MOVIMENTACAO)
        cols = ', '.join(subpartes._quote_identifier(c) for c in MOV_COLS)
        conn = db_sqlite.get_conn('sqe')
        try:
            for table in (subpartes.TABELA_SUBPARTES_ESTOQUE, subpartes.TABELA_SUBPARTES_PEDIDOS, subpartes.TABELA_SUBPARTES):
                conn.execute(f'DELETE FROM {table}')
            conn.execute(f'DELETE FROM {mov}')
            conn.executemany(
                f'INSERT INTO {subpartes.TABELA_SUBPARTES} (part_number, part_name, sub_number, sub_name, modelo, marca) VALUES (?,?,?,?,?,?)',
                [('T1E-001', 'PAINEL', 'T1E-001-1', 'Clip', 'Tiggo 7', 'Chery'),
                 ('S2-010', 'PARA-CHOQUE', 'S2-010-1', 'Grade', 'S202', 'Changan')])
            conn.executemany(
                f'INSERT INTO {subpartes.TABELA_SUBPARTES_ESTOQUE} (part_number, part_name, sub_number, sub_name, modelo, '
                'marca, qtd, endereco, data_entrada) VALUES (?,?,?,?,?,?,?,?,?)',
                [('T1E-001', 'PAINEL', 'T1E-001-1', 'Clip', 'Tiggo 7', 'Chery', 5, 'A-01', '2026-10-01 08:00:00'),
                 ('T1E-001', 'PAINEL', 'T1E-001-1', 'Clip', 'Tiggo 7', 'Chery', 3, 'B-02', '2026-10-20 08:00:00'),
                 ('S2-010', 'PARA-CHOQUE', 'S2-010-1', 'Grade', 'S202', 'Changan', 4, 'C-01', '2026-10-21 08:00:00')])
            conn.executemany(
                f'INSERT INTO {mov} ({cols}) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                [('Entrada', 'T1E-001', 'PAINEL', 'T1E-001-1', 'Clip', '2026-10-01 08:00:00', 'A-01', '-', '<b>Peça NG</b>', 5, '111'),
                 ('Saída', 'T1E-001', 'PAINEL', 'T1E-001-1', 'Clip', '2026-10-25 09:30:00', 'A-01', 'Reparo', '-', 2, '222'),
                 ('Entrada', 'S2-010', 'PARA-CHOQUE', 'S2-010-1', 'Grade', '05/09/2026 10:00', 'C-01', '-', 'Retirado de Peça', 4, '111')])
            conn.executemany(
                f'INSERT INTO {subpartes.TABELA_SUBPARTES_PEDIDOS} (Colaborador, part_number, part_name, sub_number, sub_name, '
                'quantidade, status, historico, solicitante_user, created_at, updated_at, updated_by) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                [('111 - ANA', 'T1E-001', 'PAINEL', 'T1E-001-1', 'Clip', 2, 'PENDENTE', 'h', '111', '2026-10-26 08:00:00', '', ''),
                 ('222 - BRUNO', 'T1E-001', 'PAINEL', 'T1E-001-1', 'Clip', 1, 'APROVADO', 'h', '222', '2026-10-20 08:00:00', '', ''),
                 ('222 - BRUNO', 'S2-010', 'PARA-CHOQUE', 'S2-010-1', 'Grade', 3, 'AGUARDANDO_ESTOQUE', 'h', '222', '2026-10-27 08:00:00', '', '')])
            conn.commit()
        finally:
            conn.close()

    def _call(self, view, path, profile=GESTOR, user='111', method='GET', json=None, **kwargs):
        with patch.object(subpartes, 'get_profile_and_permissions', return_value=profile), \
                patch.object(subpartes, '_session_colaborador_label', return_value=f'{user} - TESTE'), \
                _preview_app.test_request_context(path, method=method, json=json, headers={'Accept': 'application/json'}):
            session['username'] = user
            result = view.__wrapped__(**kwargs)
            response = result[0] if isinstance(result, tuple) else result
            status = result[1] if isinstance(result, tuple) else response.status_code
            return status, response

    def _estoque_id(self, endereco):
        conn = db_sqlite.get_conn('sqe')
        try:
            return conn.execute(f'SELECT rowid FROM {subpartes.TABELA_SUBPARTES_ESTOQUE} WHERE endereco = ?', (endereco,)).fetchone()[0]
        finally:
            conn.close()


class SubpartesPedidosMovTest(_SubpartesBase):
    # ---------- histórico ----------
    def test_historico_filters_and_summary(self):
        status, response = self._call(subpartes.sq_subpartes_movimentacoes_historico, '/?tipo=entrada')
        self.assertEqual(status, 200)
        self.assertEqual(response.get_json()['summary'], {'movimentacoes': 2, 'qtd_entradas': 9, 'qtd_saidas': 0})
        _, response = self._call(subpartes.sq_subpartes_movimentacoes_historico, '/?data_inicial=2026-10-01&data_final=2026-10-31')
        self.assertEqual(response.get_json()['total'], 2)  # data legada DD/MM/YYYY de setembro fica fora
        _, response = self._call(subpartes.sq_subpartes_movimentacoes_historico, '/?tipo=saida')
        item = response.get_json()['items'][0]
        self.assertEqual((item['tipo'], item['colaborador_label'], item['pedido_id']), ('Saída', '222', None))

    def test_historico_blocked_for_basic_and_export(self):
        status, _ = self._call(subpartes.sq_subpartes_movimentacoes_historico, '/', profile=BASICO)
        self.assertEqual(status, 403)
        status, _ = self._call(subpartes.sq_subpartes_movimentacoes_historico_exportar, '/', profile=BASICO)
        self.assertEqual(status, 403)
        _, response = self._call(subpartes.sq_subpartes_movimentacoes_historico_exportar, '/?tipo=entrada')
        response.direct_passthrough = False
        rows = list(load_workbook(BytesIO(response.get_data())).active.iter_rows(values_only=True))
        self.assertEqual(len(rows), 3)
        self.assertIn('<b>Peça NG</b>', [rows[1][8], rows[2][8]])  # texto livre exportado como texto
        self.assertEqual(nav.ENDPOINT_ACCESS['main.sq_subpartes_movimentacoes_historico_exportar'],
                         nav.ENDPOINT_ACCESS['main.sq_subpartes_sc_historico'])

    # ---------- reserva ----------
    def test_solicitar_estoque_desconta_reserva(self):
        _, response = self._call(subpartes.sq_subpartes_solicitar_estoque, '/?marca=Chery')
        item = response.get_json()['items'][0]
        # Pendente (2) + aprovado ainda não entregue (1) reservam; disponível = 8 - 3.
        self.assertEqual((item['qtd_estoque'], item['qtd_reservada'], item['qtd_disponivel'], item['pedidos_abertos']), (8, 3, 5, 2))

    def test_criar_pedido_respeita_reserva(self):
        payload = {'part_number': 'T1E-001', 'part_name': 'PAINEL', 'sub_number': 'T1E-001-1', 'sub_name': 'Clip', 'quantidade': 6}
        status, response = self._call(subpartes.sq_subpartes_solicitar_pedido, '/', method='POST', json=payload)
        self.assertEqual(status, 409)
        self.assertIn('Disponível para pedido: 5', response.get_json()['error'])
        payload['quantidade'] = 5
        status, response = self._call(subpartes.sq_subpartes_solicitar_pedido, '/', method='POST', json=payload, user='333')
        self.assertEqual((status, response.get_json()['ok']), (200, True))
        payload['quantidade'] = 1
        status, response = self._call(subpartes.sq_subpartes_solicitar_pedido, '/', method='POST', json=payload)
        self.assertEqual(status, 409)  # saldo inteiro reservado

    def test_saida_comum_nao_consome_reserva(self):
        # S2-010-1: 4 em estoque, 3 reservadas (aguardando) -> 1 livre.
        estoque_id = self._estoque_id('C-01')
        status, response = self._call(subpartes.sq_subpartes_movimentacoes_saida, '/', method='POST',
                                      json={'estoque_id': estoque_id, 'qtd': 2, 'motivo': 'Descarte'})
        self.assertEqual(status, 409)
        self.assertIn('Somente 1 un. livres', response.get_json()['error'])
        status, _ = self._call(subpartes.sq_subpartes_movimentacoes_saida, '/', method='POST',
                               json={'estoque_id': estoque_id, 'qtd': 1, 'motivo': 'Descarte'})
        self.assertEqual(status, 200)
        _, response = self._call(subpartes.sq_subpartes_movimentacoes_estoque_data, '/?marca=changan')
        self.assertEqual(response.get_json()['items'][0]['qtd_livre_sub'], 0)

    def test_atender_pedido_parcial_e_total(self):
        conn = db_sqlite.get_conn('sqe')
        conn.execute(f"UPDATE {subpartes.TABELA_SUBPARTES_PEDIDOS} SET quantidade = 6 WHERE rowid = 2")
        conn.commit()
        conn.close()
        status, _ = self._call(subpartes.sq_subpartes_sc_gestao_atender, '/', method='POST',
                               json={'estoque_id': self._estoque_id('A-01'), 'qtd': 1}, pedido_id=1)
        self.assertEqual(status, 409)  # pendente não é atendido
        status, response = self._call(subpartes.sq_subpartes_sc_gestao_atender, '/', method='POST',
                                      json={'estoque_id': self._estoque_id('B-02'), 'qtd': 3}, pedido_id=2)
        self.assertEqual((status, response.get_json()['concluido'], response.get_json()['qtd_a_entregar']), (200, False, 3))
        status, response = self._call(subpartes.sq_subpartes_sc_gestao_atender, '/', method='POST',
                                      json={'estoque_id': self._estoque_id('A-01'), 'qtd': 4}, pedido_id=2)
        self.assertEqual(status, 400)  # mais que o restante do pedido
        status, response = self._call(subpartes.sq_subpartes_sc_gestao_atender, '/', method='POST',
                                      json={'estoque_id': self._estoque_id('A-01'), 'qtd': 3}, pedido_id=2)
        self.assertEqual((status, response.get_json()['concluido']), (200, True))
        conn = db_sqlite.get_conn('sqe')
        try:
            pedido = conn.execute(f'SELECT status, qtd_entregue, historico FROM {subpartes.TABELA_SUBPARTES_PEDIDOS} WHERE rowid = 2').fetchone()
            estoque = conn.execute(f"SELECT SUM(qtd) FROM {subpartes.TABELA_SUBPARTES_ESTOQUE} WHERE sub_number = 'T1E-001-1'").fetchone()[0]
            movs = conn.execute(f'SELECT "Motivo", "Origem", "Pedido_ID", "Colaborador" FROM {subpartes._quote_identifier(subpartes.TABELA_SUBPARTES_MOVIMENTACAO)} '
                                'WHERE "Pedido_ID" = 2').fetchall()
        finally:
            conn.close()
        self.assertEqual((pedido['status'], pedido['qtd_entregue']), ('ENTREGUE', 6))
        self.assertIn('Entrega de 3 un.', pedido['historico'])
        self.assertEqual(estoque, 2)
        self.assertEqual([tuple(row) for row in movs], [('Entrega', 'Pedido #2', 2, '111 - TESTE')] * 2)
        _, response = self._call(subpartes.sq_subpartes_solicitar_estoque, '/?marca=Chery')
        self.assertEqual(response.get_json()['items'][0]['qtd_reservada'], 2)  # entregue não reserva mais

    def test_status_transitions(self):
        status, _ = self._call(subpartes.sq_subpartes_pedidos_status, '/', profile=BASICO, method='POST', json={'status': 'APROVADO'}, pedido_id=1)
        self.assertEqual(status, 403)
        status, _ = self._call(subpartes.sq_subpartes_pedidos_status, '/', method='POST', json={'status': 'ENTREGUE'}, pedido_id=1)
        self.assertEqual(status, 400)  # entregue só pela saída vinculada
        status, _ = self._call(subpartes.sq_subpartes_pedidos_status, '/', method='POST', json={'status': 'AGUARDANDO_ESTOQUE'}, pedido_id=2)
        self.assertEqual(status, 409)  # aprovado só pode ser negado
        status, _ = self._call(subpartes.sq_subpartes_pedidos_status, '/', method='POST', json={'status': 'NEGADO', 'observacao': 'sem retirada'}, pedido_id=2)
        self.assertEqual(status, 200)  # aprovado sem entrega: cancelamento libera a reserva
        status, _ = self._call(subpartes.sq_subpartes_pedidos_status, '/', method='POST', json={'status': 'APROVADO'}, pedido_id=2)
        self.assertEqual(status, 409)  # negado é final

    def test_pedidos_data_scope_and_counts(self):
        _, response = self._call(subpartes.sq_subpartes_pedidos_data, '/?escopo=todos', profile=BASICO, user='222')
        body = response.get_json()
        self.assertEqual((body['escopo'], body['total'], body['can_manage']), ('meus', 2, False))  # básico: só os próprios
        _, response = self._call(subpartes.sq_subpartes_pedidos_data, '/', profile=MEDIO, user='222')
        body = response.get_json()
        self.assertEqual((body['escopo'], body['total'], body['can_manage']), ('todos', 3, True))
        _, response = self._call(subpartes.sq_subpartes_pedidos_data, '/')
        body = response.get_json()
        self.assertEqual(body['counts'], {'AGUARDANDO_ESTOQUE': 1, 'APROVADO': 1, 'ENTREGUE': 0, 'NEGADO': 0, 'PENDENTE': 1})
        aprovado = next(item for item in body['items'] if item['status'] == 'APROVADO')
        self.assertTrue(aprovado['can_cancel'])

    def test_niveis_acima_do_basico_gerem_pedidos(self):
        for nivel in ('operacao', 'assistencia', 'avancado', 'lideranca', 'altalideranca', 'Assistência'):
            self.assertTrue(subpartes._can_manage_pedidos({'is_admin': False, 'nivel': nivel}), nivel)
        for nivel in ('basico', 'Básico', '', None):
            self.assertFalse(subpartes._can_manage_pedidos({'is_admin': False, 'nivel': nivel}), nivel)
        status, response = self._call(subpartes.sq_subpartes_pedidos_status, '/', profile=({'is_admin': False, 'nivel': 'assistencia'}, {}),
                                      method='POST', json={'status': 'APROVADO'}, pedido_id=1)
        self.assertEqual((status, response.get_json()['ok']), (200, True))

    # ---------- gestão ----------
    def test_gestao_conciliacao_e_alertas(self):
        status, _ = self._call(subpartes.sq_subpartes_sc_gestao_data, '/', profile=BASICO)
        self.assertEqual(status, 403)
        _, response = self._call(subpartes.sq_subpartes_sc_gestao_data, '/?data_inicial=2026-10-01&data_final=2026-10-31&dias_parado=30')
        body = response.get_json()
        by_sub = {item['sub_number']: item for item in body['items']}
        clip, grade = by_sub['T1E-001-1'], by_sub['S2-010-1']
        # Clip: saldo 8, movimentos 5 - 2 = 3 -> diferença +5; reservado 3.
        self.assertEqual((clip['saldo'], clip['reservado'], clip['disponivel'], clip['diferenca']), (8, 3, 5, 5))
        self.assertEqual((clip['entradas_periodo'], clip['saidas_periodo'], clip['saidas_reparo']), (5, 2, 2))
        self.assertTrue(clip['alerta_divergencia'])
        # Grade: saldo 4 = entrada 4, sem divergência; última movimentação em setembro -> parado.
        self.assertEqual((grade['diferenca'], grade['alerta_divergencia']), (0, False))
        self.assertTrue(grade['alerta_parado'])
        self.assertEqual(body['summary']['pedidos_aguardando_retirada'], 1)
        _, response = self._call(subpartes.sq_subpartes_sc_gestao_data, '/?alerta=critico')
        self.assertEqual(response.get_json()['total'], 0)

    def test_fila_pedidos_aprovados(self):
        _, response = self._call(subpartes.sq_subpartes_sc_gestao_pedidos, '/')
        items = response.get_json()['items']
        self.assertEqual([item['pedido_id'] for item in items], [2])
        self.assertEqual([addr['endereco'] for addr in items[0]['enderecos']], ['A-01', 'B-02'])  # mais antigo primeiro

    # ---------- páginas, permissão e colaborador ----------
    def test_pages_and_permission_fallback(self):
        for endpoint in ('sq_subpartes_sc_entradas', 'sq_subpartes_sc_saida', 'sq_subpartes_sc_historico', 'sq_subpartes_sc_gestao'):
            self.assertIn(f'main.{endpoint}', nav.ENDPOINT_ACCESS)
        self.assertNotIn('main.sq_subpartes_movimentacoes', nav.ENDPOINT_ACCESS)
        perms = {('sqe', 'Sub-Partes', 'Movimentações'): {'visualizar': True, 'interagir': False}}
        profile = {'is_admin': False}
        self.assertTrue(access_control.user_can_access(profile, perms, 'sqe', 'Sub-Partes', 'SC - Saída', False))
        self.assertFalse(access_control.user_can_access(profile, perms, 'sqe', 'Sub-Partes', 'SC - Saída', True))
        perms[('sqe', 'Sub-Partes', 'SC - Saída')] = {'visualizar': False, 'interagir': False}
        self.assertFalse(access_control.user_can_access(profile, perms, 'sqe', 'Sub-Partes', 'SC - Saída', False))  # explícita vence
        self.assertFalse(access_control.user_can_access(profile, {}, 'sqe', 'Sub-Partes', 'SC - Entradas', False))

    def test_entrada_grava_colaborador_com_nome(self):
        status, _ = self._call(subpartes.sq_subpartes_movimentacoes_entrada, '/', method='POST',
                               json={'marca': 'chery', 'sub_number': 'T1E-001-1', 'qtd': 2, 'endereco': 'Z-09', 'origem': 'Peça NG'})
        self.assertEqual(status, 200)
        conn = db_sqlite.get_conn('sqe')
        try:
            value = conn.execute(f'SELECT "Colaborador" FROM {subpartes._quote_identifier(subpartes.TABELA_SUBPARTES_MOVIMENTACAO)} '
                                 'ORDER BY rowid DESC LIMIT 1').fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(value, '111 - TESTE')


    def test_colaborador_label_com_zero_a_esquerda(self):
        with patch('app.routes.usuarios.bd_usuarios.get_colaborador_labels', return_value={'118892': '118892 - FULANO'}):
            self.assertEqual(subpartes._colaborador_labels(['0118892', '777', '111 - JA COM NOME']), {'0118892': '118892 - FULANO'})


class SubparteExclusaoTest(_SubpartesBase):
    """Exclusão do cadastro pelo administrador (reaproveita os dados do setUp acima)."""

    def _novo_cadastro(self, sub_number='T1E-001-9', part_number='T1E-001'):
        conn = db_sqlite.get_conn('sqe')
        try:
            cur = conn.execute(f'INSERT INTO {subpartes.TABELA_SUBPARTES} (part_number, part_name, sub_number, sub_name, modelo, marca) '
                               "VALUES (?, 'PAINEL', ?, 'Trava', 'Tiggo 7', 'Chery')", (part_number, sub_number))
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()

    def _row_id(self, sub_number):
        conn = db_sqlite.get_conn('sqe')
        try:
            return conn.execute(f'SELECT rowid FROM {subpartes.TABELA_SUBPARTES} WHERE sub_number = ?', (sub_number,)).fetchone()[0]
        finally:
            conn.close()

    def test_sem_permissao_nao_exclui(self):
        row_id = self._novo_cadastro()
        status, _ = self._call(subpartes.sq_subpartes_subcomponentes_excluir, '/', profile=GESTOR, method='POST',
                               json={'sub_number': 'T1E-001-9'}, row_id=row_id)
        self.assertEqual(status, 403)
        self.assertEqual(nav.ENDPOINT_ACCESS['main.sq_subpartes_subcomponentes_excluir'], nav.ENDPOINT_ACCESS['main.sq_subpartes_subcomponentes'])

    def test_interagir_libera_edicao_exclusao_mas_nao_administracao(self):
        key = ('sqe', 'Sub-Partes', 'Subcomponentes')
        profile = ({'is_admin': False, 'nivel': 'assistencia'}, {key: {'visualizar': True, 'interagir': True}})
        row_id = self._novo_cadastro()
        payload = {'sub_number': 'T1E-001-9', 'sub_name': 'Nome autorizado'}
        for view in (subpartes.sq_subpartes_subcomponentes_editar, subpartes.sq_subpartes_subcomponentes_excluir):
            self.assertEqual(self._call(view, '/', profile=profile, method='POST', json=payload, row_id=row_id)[0], 200)
        self.assertEqual(self._call(subpartes.sq_subpartes_subcomponentes_excluir, '/', profile=profile,
                         method='POST', json={'sub_number': 'T1E-001-1'}, row_id=self._row_id('T1E-001-1'))[0], 409)
        for view in (subpartes.sq_subpartes_subcomponentes_limpar, subpartes.sq_subpartes_subcomponentes_importar,
                     subpartes.sq_subpartes_subcomponentes_exportar):
            self.assertEqual(self._call(view, '/', profile=profile, method='POST')[0], 403)

    def test_visualizar_nao_libera_alteracoes(self):
        key = ('sqe', 'Sub-Partes', 'Subcomponentes')
        row_id = self._novo_cadastro()
        for perms in ({key: {'visualizar': True, 'interagir': False}},
                      {('sqe', 'Sub-Partes', 'Estoque'): {'interagir': True}}):
            profile = ({'is_admin': False}, perms)
            for view in (subpartes.sq_subpartes_subcomponentes_editar, subpartes.sq_subpartes_subcomponentes_excluir):
                self.assertEqual(self._call(view, '/', profile=profile, method='POST',
                                 json={'sub_number': 'T1E-001-9', 'sub_name': 'Bloqueado'}, row_id=row_id)[0], 403)

    def test_interface_respeita_permissao_de_interacao(self):
        from flask import render_template
        key = ('sqe', 'Sub-Partes', 'Subcomponentes')
        for admin, interact in ((False, False), (False, True), (True, False)):
            profile = ({'is_admin': admin}, {key: {'visualizar': True, 'interagir': interact}})
            with _preview_app.test_request_context('/'), patch.object(subpartes, 'get_profile_and_permissions', return_value=profile):
                context = subpartes._context('Subcomponentes')
                html = render_template('sqe/subpartes/subcomponentes.html', **context)
                self.assertEqual(context['can_manage_subcomponentes'], admin or interact)
                for element in ('sub-edit-modal', 'sub-delete-modal', 'sub-detail-edit-btn', 'sub-detail-delete-btn'):
                    self.assertEqual(f'id="{element}"' in html, admin or interact)
                self.assertEqual('id="sub-import-modal"' in html, admin)

    def test_bloqueia_saldo_pedido_e_lista_desatualizada(self):
        admin = ({'is_admin': True, 'nivel': 'administrador'}, {})
        status, response = self._call(subpartes.sq_subpartes_subcomponentes_excluir, '/', profile=admin, method='POST',
                                      json={'sub_number': 'T1E-001-1'}, row_id=self._row_id('T1E-001-1'))
        self.assertEqual(status, 409)
        self.assertIn('em estoque', response.get_json()['error'])
        # Sem saldo, mas com pedido aguardando estoque reservando a sub-parte.
        conn = db_sqlite.get_conn('sqe')
        conn.execute(f"DELETE FROM {subpartes.TABELA_SUBPARTES_ESTOQUE} WHERE sub_number = 'S2-010-1'")
        conn.commit()
        conn.close()
        status, response = self._call(subpartes.sq_subpartes_subcomponentes_excluir, '/', profile=admin, method='POST',
                                      json={'sub_number': 'S2-010-1'}, row_id=self._row_id('S2-010-1'))
        self.assertEqual(status, 409)
        self.assertIn('pedidos em aberto', response.get_json()['error'])
        row_id = self._novo_cadastro()
        status, _ = self._call(subpartes.sq_subpartes_subcomponentes_excluir, '/', profile=admin, method='POST',
                               json={'sub_number': 'OUTRO-1'}, row_id=row_id)
        self.assertEqual(status, 404)

    def test_editar_nome_valida_acesso_identidade_e_nome(self):
        row_id = self._row_id('T1E-001-1')
        admin = ({'is_admin': True}, {})
        view = subpartes.sq_subpartes_subcomponentes_editar
        payload = {'sub_number': 'T1E-001-1', 'sub_name': 'Novo nome'}
        self.assertEqual(self._call(view, '/', method='POST', json=payload, row_id=row_id)[0], 403)
        for name in ('', '   ', 'a' * 201, 123, None):
            self.assertEqual(self._call(view, '/', profile=admin, method='POST',
                             json={**payload, 'sub_name': name}, row_id=row_id)[0], 400)
        self.assertEqual(self._call(view, '/', profile=admin, method='POST',
                         json={**payload, 'sub_number': 'OUTRO'}, row_id=row_id)[0], 404)
        status, response = self._call(view, '/', profile=admin, method='POST',
                                     json={**payload, 'sub_name': '  Clip revisado  '}, row_id=row_id)
        self.assertEqual(status, 200)
        self.assertEqual(response.get_json()['sub_name'], 'Clip revisado')
        with closing(db_sqlite.get_conn('sqe')) as conn:
            self.assertEqual(conn.execute('SELECT sub_name FROM bd_subpartes WHERE rowid=?', (row_id,)).fetchone()[0], 'Clip revisado')
            self.assertEqual([r[0] for r in conn.execute("SELECT sub_name FROM bd_subpartes_estoque WHERE sub_number='T1E-001-1'")], ['Clip revisado', 'Clip revisado'])
            self.assertEqual(conn.execute('SELECT SUM(qtd) FROM bd_subpartes_estoque').fetchone()[0], 12)
            self.assertEqual(conn.execute('SELECT "Sub_Name" FROM bd_subpartes_movimentacao LIMIT 1').fetchone()[0], 'Clip')
        self.assertEqual(nav.ENDPOINT_ACCESS['main.sq_subpartes_subcomponentes_editar'], nav.ENDPOINT_ACCESS['main.sq_subpartes_subcomponentes'])

    def test_excluir_usa_marca_subnumber_e_bloqueia_saldo_negativo(self):
        row_id = self._novo_cadastro()
        admin = ({'is_admin': True}, {})
        with closing(db_sqlite.get_conn('sqe')) as conn:
            conn.execute("INSERT INTO bd_subpartes_estoque (part_number,sub_number,marca,qtd) VALUES ('OUTRA-PECA','T1E-001-9','Chery',2)")
            conn.commit()
        for qty in (2, -1):
            with closing(db_sqlite.get_conn('sqe')) as conn:
                conn.execute("UPDATE bd_subpartes_estoque SET qtd=? WHERE sub_number='T1E-001-9'", (qty,))
                conn.commit()
            self.assertEqual(self._call(subpartes.sq_subpartes_subcomponentes_excluir, '/', profile=admin,
                             method='POST', json={'sub_number': 'T1E-001-9'}, row_id=row_id)[0], 409)
        with closing(db_sqlite.get_conn('sqe')) as conn:
            conn.execute("UPDATE bd_subpartes_estoque SET qtd=0 WHERE sub_number='T1E-001-9'")
            conn.commit()
        self.assertEqual(self._call(subpartes.sq_subpartes_subcomponentes_excluir, '/', profile=admin,
                         method='POST', json={'sub_number': 'T1E-001-9'}, row_id=row_id)[0], 200)

    def test_limpeza_nao_contorna_regra_de_estoque_zero(self):
        self.assertEqual(self._call(subpartes.sq_subpartes_subcomponentes_limpar, '/', profile=({'is_admin': True}, {}), method='POST')[0], 409)
        with closing(db_sqlite.get_conn('sqe')) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM bd_subpartes').fetchone()[0], 2)

    def test_exclui_mantem_historico_arquiva_foto_e_audita(self):
        admin = ({'is_admin': True, 'nivel': 'administrador'}, {})
        row_id = self._novo_cadastro()
        with tempfile.TemporaryDirectory() as tmp, patch.object(subpartes, 'PHOTO_BASE_DIR', Path(tmp)):
            (Path(tmp) / 'Chery').mkdir()
            (Path(tmp) / 'Chery' / 'T1E-001-9.jpg').write_bytes(b'foto')
            (Path(tmp) / 'Chery' / 'T1E-001-1.jpg').write_bytes(b'outra')  # foto de outro Sub Number: intocada
            status, response = self._call(subpartes.sq_subpartes_subcomponentes_excluir, '/', profile=admin, method='POST',
                                          json={'sub_number': 'T1E-001-9', 'motivo': 'duplicado'}, row_id=row_id)
            self.assertEqual((status, response.get_json()['foto_arquivada']), (200, True))
            self.assertFalse((Path(tmp) / 'Chery' / 'T1E-001-9.jpg').exists())
            self.assertTrue((Path(tmp) / 'Chery' / 'T1E-001-1.jpg').exists())
            self.assertEqual(len(list((Path(tmp) / '_excluidos' / 'Chery').glob('T1E-001-9_*.jpg'))), 1)
        conn = db_sqlite.get_conn('sqe')
        try:
            self.assertIsNone(conn.execute(f'SELECT 1 FROM {subpartes.TABELA_SUBPARTES} WHERE rowid = ?', (row_id,)).fetchone())
            audit = conn.execute(f'SELECT sub_number, motivo, excluido_por, foto_arquivada FROM {subpartes.TABELA_SUBPARTES_EXCLUSOES} '
                                 'ORDER BY rowid DESC LIMIT 1').fetchone()
            movs = conn.execute(f'SELECT COUNT(1) FROM {subpartes._quote_identifier(subpartes.TABELA_SUBPARTES_MOVIMENTACAO)}').fetchone()[0]
        finally:
            conn.close()
        self.assertEqual((audit['sub_number'], audit['motivo'], audit['excluido_por']), ('T1E-001-9', 'duplicado', '111 - TESTE'))
        self.assertIn('_excluidos', audit['foto_arquivada'])
        self.assertEqual(movs, 3)  # histórico preservado


class BackfillColaboradorTest(unittest.TestCase):
    def test_plan_apply_and_revert_on_temporary_copies(self):
        from scripts import backfill_subpartes_colaborador as backfill

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            users, sqe = tmp / 'core.db', tmp / 'sqe.db'
            with closing(sqlite3.connect(users)) as conn:
                conn.execute('CREATE TABLE usuarios (Matricula INTEGER, Colaborador TEXT)')
                conn.execute("INSERT INTO usuarios VALUES (111, '111 - ANA')")
                conn.commit()
            with closing(sqlite3.connect(sqe)) as conn:
                conn.execute('CREATE TABLE bd_subpartes_movimentacao ("Colaborador" TEXT, "Qtd" INTEGER)')
                conn.executemany('INSERT INTO bd_subpartes_movimentacao VALUES (?, 1)', [('111',), ('999',), ('222 - BRUNO',)])
                conn.commit()
            with patch.object(backfill, 'USERS_DB', users):
                changes, stats = backfill._plan(sqe)
                self.assertEqual(changes, [(1, '111', '111 - ANA')])
                self.assertEqual((stats['so_matricula'], stats['sem_cadastro'], stats['ja_com_nome']), (2, 1, 1))
                backup_dir = backfill._backup(sqe, tmp / 'backup')
                self.assertTrue((backup_dir / 'sqe_app.db').exists())
                log = backup_dir / 'log.csv'
                self.assertEqual(backfill._apply(sqe, changes, log), 1)
                self.assertEqual(backfill._plan(sqe)[0], [])  # idempotente
                self.assertEqual(backfill._revert(sqe, log), 1)
            with closing(sqlite3.connect(sqe)) as conn:
                self.assertEqual([row[0] for row in conn.execute('SELECT "Colaborador" FROM bd_subpartes_movimentacao ORDER BY rowid')],
                                 ['111', '999', '222 - BRUNO'])


if __name__ == '__main__':
    unittest.main()


class PurgeSemFotoTest(unittest.TestCase):
    def test_plan_apply_revert_on_temporary_copies(self):
        from scripts import purge_subpartes_sem_foto as purge

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            db, fotos = tmp / 'sqe.db', tmp / 'fotos'
            (fotos / 'Chery').mkdir(parents=True)
            (fotos / 'Chery' / 'A-1.jpg').write_bytes(b'x')
            with closing(sqlite3.connect(db)) as conn:
                conn.execute('CREATE TABLE bd_subpartes (part_number TEXT, part_name TEXT, sub_number TEXT, sub_name TEXT, modelo TEXT, marca TEXT)')
                conn.execute('CREATE TABLE bd_subpartes_estoque (part_number TEXT, sub_number TEXT, qtd INTEGER)')
                conn.execute('CREATE TABLE bd_subpartes_pedidos (part_number TEXT, sub_number TEXT, quantidade INTEGER, status TEXT)')
                conn.executemany('INSERT INTO bd_subpartes VALUES (?, ?, ?, ?, ?, ?)', [
                    ('A', 'P', 'A-1', 'com foto', 'M', 'Chery'),
                    ('A', 'P', 'A-2', 'sem foto', 'M', 'Chery'),
                    ('A', 'P', 'A-3', 'sem foto com saldo', 'M', 'Chery'),
                    ('A', 'P', 'A-4', 'sem foto com pedido', 'M', 'Changan'),
                    ('B', 'P', 'B-1', 'sem foto changan', 'M', 'Changan'),
                ])
                conn.execute("INSERT INTO bd_subpartes_estoque VALUES ('A', 'A-3', 2)")
                conn.execute("INSERT INTO bd_subpartes_pedidos VALUES ('A', 'A-4', 1, 'PENDENTE')")
                conn.commit()
            result = purge.plan(db, fotos)
            self.assertEqual([r['sub_number'] for r in result['excluir']], ['A-2', 'B-1'])
            self.assertEqual(([r[0]['sub_number'] for r in result['bloqueado_saldo']], [r[0]['sub_number'] for r in result['bloqueado_pedido']]),
                             (['A-3'], ['A-4']))
            log = tmp / 'log.csv'
            self.assertEqual(purge.apply(db, result['excluir'], log), 2)
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual([r[0] for r in conn.execute('SELECT sub_number FROM bd_subpartes ORDER BY rowid')], ['A-1', 'A-3', 'A-4'])
                self.assertEqual([tuple(r) for r in conn.execute('SELECT sub_number, motivo FROM bd_subpartes_exclusoes ORDER BY rowid')],
                                 [('A-2', 'Cadastro Antigo'), ('B-1', 'Cadastro Antigo')])
            self.assertEqual(purge.revert(db, log), 2)
            with closing(sqlite3.connect(db)) as conn:
                self.assertEqual(conn.execute('SELECT COUNT(1) FROM bd_subpartes').fetchone()[0], 5)
