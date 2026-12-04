"""Dashboard Impacto Manufatura exibe o status gravado "Sem Tratativa" como "Monitoramento" (sem alterar dados)."""
import scripts.preview_system_ui  # noqa: F401  (binds e caminhos *.db em pasta temporária)

import json
import sqlite3
import unittest

from flask import Flask

from app.routes.dashboards import impacto_manufatura as dash


ROWS = [
    {'Data': '2026-11-01', 'Barreira': 'CP7', 'Versão': 'T1E', 'Problema': 'RISCO', 'Status Melhoria': 'Sem Tratativa', 'BQR': 'Falha Pontual'},
    {'Data': '2026-11-02', 'Barreira': 'CP7', 'Versão': 'T1E', 'Problema': 'RISCO', 'Status Melhoria': 'Concluido', 'BQR': 'CH-BQRI-1'},
    {'Data': '2026-11-03', 'Barreira': 'CP5', 'Versão': 'T1E', 'Problema': 'FOLGA', 'Status Melhoria': '', 'BQR': ''},
]


class DashboardMonitoramentoTest(unittest.TestCase):
    def test_payload_has_no_sem_tratativa_label(self):
        payload = dash._build_payload([dict(row) for row in ROWS], {})
        text = json.dumps(payload, ensure_ascii=False)
        self.assertNotIn('Sem Tratativa', text)
        self.assertIn('Monitoramento', text)
        statuses = {item['label'] for item in payload['status_distribution']}
        self.assertIn('Monitoramento', statuses)
        # Indicadores continuam contando o status gravado.
        self.assertEqual(payload['summary']['without_treatment'], 1)

    def test_filter_options_and_filter_match_stored_value(self):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        conn.execute(f'CREATE TABLE "{dash.MASTER_TABLE}" (Origem, "Versão", Barreira, "Status Melhoria", Criticidade, Data)')
        conn.executemany(f'INSERT INTO "{dash.MASTER_TABLE}" ("Status Melhoria", Data) VALUES (?, ?)',
                         [('Sem Tratativa', '2026-11-01'), ('Concluido', '2026-11-02')])
        options = dash._filter_options(conn)
        self.assertEqual(options['status_melhoria'], ['Não Avaliado', 'Concluido', 'Monitoramento'])
        app = Flask(__name__)
        with app.test_request_context('/x?status_melhoria=Monitoramento'):
            where_sql, params = dash._build_filters()
        rows = conn.execute(f'SELECT Data FROM "{dash.MASTER_TABLE}" {where_sql}', params).fetchall()
        self.assertEqual([row['Data'] for row in rows], ['2026-11-01'])
        conn.close()


if __name__ == '__main__':
    unittest.main()
