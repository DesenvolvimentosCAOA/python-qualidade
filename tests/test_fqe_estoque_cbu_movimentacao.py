import sqlite3
import unittest

from app import create_app
from app import db_sqlite
from app.routes.fqe import estoque_cbu as estoque_cbu_routes


class _SharedConnection:
    def __init__(self, connection):
        self._connection = connection

    def __getattr__(self, name):
        return getattr(self._connection, name)

    def close(self):
        return None


class FqeEstoqueCbuMovimentacaoTestCase(unittest.TestCase):
    def setUp(self):
        self.original_get_conn = db_sqlite.get_conn
        self.original_route_get_conn = estoque_cbu_routes.get_conn
        self.shared_connection = sqlite3.connect(':memory:')
        self.shared_connection.row_factory = sqlite3.Row

        def get_test_connection(bind):
            if bind == 'fqe':
                return _SharedConnection(self.shared_connection)
            return self.original_get_conn(bind)

        db_sqlite.get_conn = get_test_connection
        estoque_cbu_routes.get_conn = get_test_connection
        db_sqlite.init_fqe()

        conn = db_sqlite.get_conn('fqe')
        try:
            conn.execute(
                '''
                INSERT INTO bd_estoque_cbus
                    (id_cbu, part_number, part_name, qtd, data_entrada, endereco, observacao)
                VALUES ('CBU_01_26', 'PN-001', 'PECA TESTE', 10, '2026-07-31', 'A-01', '')
                '''
            )
            conn.execute(
                '''
                INSERT INTO bd_estoque_cbus_movimentacoes
                    (id_cbu, tipo, motivo, quantidade, carro, modelo, part_number,
                     part_name, endereco, data_movimentacao, usuario)
                VALUES ('CBU_01_26', 'ENTRADA', '', 10, 'Tiggo 8', 'T18 FL4PHEV',
                        'PN-001', 'PECA TESTE', 'A-01', '2026-07-31 08:00:00', 'teste')
                '''
            )
            conn.commit()
        finally:
            conn.close()

        self.app = create_app()
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()
        with self.client.session_transaction() as user_session:
            user_session['user_id'] = 1
            user_session['username'] = '0000000'
            user_session['perfil'] = 'Administrador'

    def tearDown(self):
        db_sqlite.get_conn = self.original_get_conn
        estoque_cbu_routes.get_conn = self.original_route_get_conn
        self.shared_connection.close()

    def _locations(self):
        conn = db_sqlite.get_conn('fqe')
        try:
            rows = conn.execute(
                '''
                SELECT endereco, quantidade
                  FROM bd_estoque_cbus_enderecos
                 WHERE id_cbu = 'CBU_01_26'
                 ORDER BY endereco
                '''
            ).fetchall()
            return [(row['endereco'], int(row['quantidade'])) for row in rows]
        finally:
            conn.close()

    def _stock(self):
        conn = db_sqlite.get_conn('fqe')
        try:
            return dict(conn.execute(
                "SELECT * FROM bd_estoque_cbus WHERE id_cbu = 'CBU_01_26'"
            ).fetchone())
        finally:
            conn.close()

    def test_page_and_partial_movement(self):
        page = self.client.get('/fqe/estoque-cbu/movimentacao')
        self.assertEqual(page.status_code, 200)
        self.assertIn('Movimenta'.encode(), page.data)
        self.assertIn(b'data-address-screen="home"', page.data)
        self.assertIn(b'data-address-screen="move"', page.data)
        self.assertIn(b'data-address-screen="readdress"', page.data)

        response = self.client.post('/fqe/estoque-cbu/movimentar', json={
            'id_cbu': 'CBU_01_26',
            'endereco_origem': 'A-01',
            'endereco_destino': 'B-02',
            'quantidade': 4,
            'observacao': 'Teste de movimentação',
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(self._stock()['qtd'], 10)
        self.assertEqual(self._locations(), [('A-01', 6), ('B-02', 4)])

        data = self.client.get('/fqe/estoque-cbu/data?only_available=1').get_json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['items'][0]['enderecos'], [
            {'endereco': 'A-01', 'quantidade': 6},
            {'endereco': 'B-02', 'quantidade': 4},
        ])

    def test_readdress_moves_full_balance(self):
        self.client.post('/fqe/estoque-cbu/movimentar', json={
            'id_cbu': 'CBU_01_26',
            'endereco_origem': 'A-01',
            'endereco_destino': 'B-02',
            'quantidade': 4,
        })
        response = self.client.post('/fqe/estoque-cbu/reenderecar', json={
            'id_cbu': 'CBU_01_26',
            'endereco_destino': 'C-03',
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(self._locations(), [('C-03', 10)])
        self.assertEqual(self._stock()['endereco'], 'C-03')

    def test_exit_keeps_location_balance_consistent(self):
        self.client.post('/fqe/estoque-cbu/movimentar', json={
            'id_cbu': 'CBU_01_26',
            'endereco_origem': 'A-01',
            'endereco_destino': 'B-02',
            'quantidade': 4,
        })
        response = self.client.post('/fqe/estoque-cbu/saida', json={
            'itens': [{'id_cbu': 'CBU_01_26', 'quantidade': 7}],
            'motivo': 'Reparo',
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(self._stock()['qtd'], 3)
        self.assertEqual(self._locations(), [('B-02', 3)])

    def test_movement_rejects_quantity_above_source_balance(self):
        response = self.client.post('/fqe/estoque-cbu/movimentar', json={
            'id_cbu': 'CBU_01_26',
            'endereco_origem': 'A-01',
            'endereco_destino': 'B-02',
            'quantidade': 11,
        })
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self._stock()['qtd'], 10)
        self.assertEqual(self._locations(), [('A-01', 10)])


if __name__ == '__main__':
    unittest.main()
