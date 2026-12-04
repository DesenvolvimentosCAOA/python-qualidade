# Centralized navigation and titles for all systems

SYSTEM_TITLES = {
    'sqe': 'Sistema de Qualidade e Engenharia',
    'fqe': 'FQE',
    'financeiro': 'Financeiro',
    'administrativo': 'Administrativo',
    'body-shop': 'Body Shop',
    'paint-shop': 'Paint Shop',
    'trim-shop': 'Trim Shop',
    'fai': 'FAI',
    'logistica': 'Logística',
    'salvage': 'Salvage',
    'dashboards': 'Dashboards',
    'banco-dados': 'Banco de Dados',
    'usuarios': 'Usuários',
    'nacionais': 'Nacionais',
    'testes-dev': 'Testes (DEV)',
}

NAV_CONFIG = {
    'sqe': [
        {
            'title': 'Reclamações',
            'items': [
                {'text': 'Por ID', 'endpoint': 'main.reclamacoes_id_sqe'},
                {'text': 'Report Diario', 'endpoint': 'main.sq_reclamacoes_report_diario'},
                {'text': 'Reclamações Enviadas', 'endpoint': 'main.sq_reclamacoes_enviadas'},
                {'text': 'Pendências', 'endpoint': 'main.sq_reclamacoes_pendencias'},
                {'text': 'Cancelamento', 'endpoint': 'main.sq_reclamacoes_cancelamento'},
            ],
        },
        {
            'title': 'Consultas',
            'items': [
                {'text': 'Peças', 'endpoint': 'main.sq_consultas_pecas'},
            ],
        },
        {
            'title': 'Administrativo',
            'items': [
                {'text': 'Lista Mestra - Reposição', 'endpoint': 'main.sq_lista_mestra_reposicao'},
                {'text': 'Lista Mestra - Melhoria', 'endpoint': 'main.sq_lista_mestra_melhoria'},
                {'text': 'Registros', 'endpoint': 'main.sq_registros'},
                {'text': 'Relatórios', 'endpoint': 'main.sq_relatorios'},
            ],
        },
        {
            'title': 'Atividades Operacionais',
            'items': [
                {'text': 'Instruções de Trabalho', 'endpoint': 'main.sq_adm_instrucoes_trabalho'},
            ],
        },
        {
            'title': 'Galpão',
            'items': [
                {'text': 'Estoque', 'endpoint': 'main.sq_galpao_estoque'},
                {'text': 'Coleta', 'endpoint': 'main.sq_galpao_coleta'},
                {'text': 'Etiquetas', 'endpoint': 'main.sq_galpao_etiquetas'},
                {'text': 'Entradas', 'endpoint': 'main.sq_galpao_entradas'},
                {'text': 'Endereçamento', 'endpoint': 'main.sq_galpao_enderecamento'},
                {'text': 'Saídas', 'endpoint': 'main.sq_galpao_saidas'},
            ],
        },
        {
            'title': 'Sub-Partes',
            'items': [
                {'text': 'Cadastro', 'endpoint': 'main.sq_subpartes_cadastro'},
                {'text': 'Controle de BQRs', 'endpoint': 'main.sq_subpartes_controle_bqrs'},
                {'text': 'Subcomponentes', 'endpoint': 'main.sq_subpartes_subcomponentes'},
                {'text': 'Movimentações', 'endpoint': 'main.sq_subpartes_movimentacoes'},
                {'text': 'Estoque', 'endpoint': 'main.sq_subpartes_estoque'},
                {'text': 'Solicitar', 'endpoint': 'main.sq_subpartes_solicitar'},
                {'text': 'Pedidos', 'endpoint': 'main.sq_subpartes_pedidos'},
            ],
        },
        {
            'title': 'Registros',
            'items': [
                {'text': 'Retrabalho', 'endpoint': 'main.sq_registros_retrabalho'},
                {'text': 'Inspeção', 'endpoint': 'main.sq_registros_inspecao'},
                {'text': 'Lançamento', 'endpoint': 'main.sq_registros_lancamento'},
                {'text': 'Cadastro', 'endpoint': 'main.sq_registros_cadastro'},
                {'text': 'Campanhas', 'endpoint': 'main.sq_registros_campanhas'},
                {'text': 'Amostrais', 'endpoint': 'main.sq_registros_amostrais'},
                {'text': 'Amostrais - Registros', 'endpoint': 'main.sq_registros_amostrais_registros'},
            ],
        },
    ],
    'logistica': [
        {
            'title': 'Reclamações',
            'items': [
                {'text': 'Por ID', 'endpoint': 'main.reclamacoes_id_logistica'},
                {'text': 'Relatórios Enviados', 'endpoint': 'main.log_reclamacoes_enviadas'},
                {'text': 'Pendências', 'endpoint': 'main.log_reclamacoes_pendencias'},
                {'text': 'Cancelamento', 'endpoint': 'main.log_reclamacoes_cancelamento'},
            ],
        },
        {
            'title': 'Administrativo',
            'items': [
                {'text': 'Lista Mestra - Reposicao', 'endpoint': 'main.log_lista_mestra_reposicao'},
                {'text': 'Lista Mestra - Melhoria', 'endpoint': 'main.log_lista_mestra_melhoria'},
                {'text': 'Registros', 'endpoint': 'main.log_registros'},
                {'text': 'Relatórios', 'endpoint': 'main.log_relatorios'},
            ],
        },
        {
            'title': 'Embarques',
            'items': [
                {'text': 'Lotes', 'endpoint': 'main.logistica_embarques_lotes'},
                {'text': 'Cadastro de Lotes', 'endpoint': 'main.logistica_embarques_cadastro_lotes'},
            ],
        },
    ],
    'salvage': [
        {
            'title': 'Registros',
            'items': [
                {'text': "ID's", 'endpoint': 'main.salvage_registros_ids'},
            ],
        },
    ],
    'testes-dev': [
        {
            'title': 'Testes de UI',
            'items': [
                {'text': 'Houshou Marine', 'endpoint': 'main.testes_dev_houshou_marine'},
                {'text': 'Dungeons & Dragons', 'endpoint': 'main.testes_dev_dungeons_and_dragons'},
            ],
        },
        {
            'title': 'Inteligência Operacional',
            'items': [
                {'text': 'Motor de Detecção', 'endpoint': 'main.testes_dev_motor_deteccao'},
                {'text': 'KPI de Previsão', 'endpoint': 'main.testes_dev_kpi_previsao'},
            ],
        },
        {
            'title': 'Rastreamento Maritimo',
            'items': [
                {'text': 'Lotes no Mar', 'endpoint': 'main.testes_dev_acompanhamento_maritimo'},
            ],
        },
        {
            'title': 'Integrações',
            'items': [
                {'text': "API's", 'endpoint': 'main.testes_dev_apis'},
            ],
        },
    ],
    'dashboards': [
        {
            'title': "KPI's",
            'items': [
                {'text': 'Impacto Manufatura', 'endpoint': 'main.dashboards_impacto_manufatura'},
                {'text': 'Parada de Linha', 'endpoint': 'main.dashboards_kpis_parada_linha'},
            ],
        },
        {
            'title': 'SQE',
            'items': [
                {'text': 'Acompanhamento - Colaboradores', 'endpoint': 'main.dashboards_acompanhamento_colaboradores'},
                {'text': 'Estoque', 'endpoint': 'main.sq_dashboards_estoque'},
                {'text': 'Controle de Atividades', 'endpoint': 'main.sq_dashboards_controle_atividades'},
                {'text': 'Controle de Melhorias', 'endpoint': 'main.sq_dashboards_controle_melhorias'},
                {'text': 'Acompanhamento de Relatórios', 'endpoint': 'main.sq_dashboards_acompanhamento_relatorios'},
                {'text': "Amostrais - KPI's", 'endpoint': 'main.sq_dashboards_amostrais_kpis'},
            ],
        },
    ],
    'fqe': [
        {
            'title': 'Estoque CBU',
            'items': [
                {'text': 'Estoque CBU', 'endpoint': 'main.fqe_estoque_cbu'},
                {'text': 'Registrar Entrada', 'endpoint': 'main.fqe_estoque_cbu_entrada'},
                {'text': 'Registrar Saída', 'endpoint': 'main.fqe_estoque_cbu_saida'},
                {'text': 'Movimentação e Reendereçamento', 'endpoint': 'main.fqe_estoque_cbu_movimentacao'},
            ],
        },
        {
            'title': 'Importados',
            'items': [
                {'text': 'Consulta - Peças', 'endpoint': 'main.fqe_importados_consulta_pecas'},
                {'text': "Job - CBU's", 'endpoint': 'main.fqe_importados_job_cbus'},
                {'text': 'Solicitação de Peças', 'endpoint': 'main.fqe_importados_solicitacao_pecas'},
                {'text': 'Solicitações Realizadas', 'endpoint': 'main.fqe_importados_solicitacoes_realizadas'},
                {'text': 'Controle de Pedidos', 'endpoint': 'main.fqe_importados_controle_pedidos'},
            ],
        },
    ],
    'financeiro': [
        {
            'title': 'Geral',
            'items': [
                {'text': 'Início', 'endpoint': 'main.financeiro_index'},
            ],
        },
        {
            'title': 'Custos - Não Qualidade',
            'items': [
                {
                    'text': 'Custos - Retrabalho e Inspeção',
                    'endpoint': 'main.financeiro_custos_retrabalho_inspecao',
                },
                {
                    'text': 'Custos de Custom Clearance',
                    'endpoint': 'main.financeiro_custos_custom_clearance',
                },
                {
                    'text': 'Custos - Scrap',
                    'endpoint': 'main.financeiro_custos_scrap',
                },
                {
                    'text': 'Custos - Parada de Linha',
                    'endpoint': 'main.financeiro_custos_parada_linha',
                },
            ],
        },
        {
            'title': 'Dados',
            'items': [
                {'text': 'Dados Totvs', 'endpoint': 'main.financeiro_dados_totvs'},
            ],
        },
    ],
    'administrativo': [
        {
            'title': 'Geral',
            'items': [
                {'text': 'Início', 'endpoint': 'main.administrativo_index'},
            ],
        },
        {
            'title': 'Insumos',
            'items': [
                {'text': 'Estoque (armários)', 'endpoint': 'main.administrativo_insumos_estoque_armarios'},
                {'text': 'Cadastro de item', 'endpoint': 'main.administrativo_insumos_cadastro_item'},
                {'text': 'Entrada / Saída', 'endpoint': 'main.administrativo_insumos_entrada_saida'},
            ],
        },
    ],
    'body-shop': [
        {
            'title': 'Geral',
            'items': [
                {'text': 'Início', 'endpoint': 'main.body_shop_index'},
            ],
        },
        {
            'title': 'Retrabalho',
            'items': [
                {'text': 'Retrabalho (Linha)', 'endpoint': 'main.body_shop_retrabalho_linha'},
                {'text': 'Cadastro - Retrabalho', 'endpoint': 'main.body_shop_cadastro_retrabalho'},
            ],
        },
    ],
    'paint-shop': [
        {
            'title': 'Geral',
            'items': [
                {'text': 'Início', 'endpoint': 'main.paint_shop_index'},
            ],
        },
    ],
    'trim-shop': [
        {
            'title': 'Geral',
            'items': [
                {'text': 'Início', 'endpoint': 'main.trim_shop_index'},
            ],
        },
    ],
    'fai': [
        {
            'title': 'Geral',
            'items': [
                {'text': 'Início', 'endpoint': 'main.fai_index'},
            ],
        },
    ],
    'usuarios': [
        {
            'title': 'Conta',
            'items': [
                {'text': 'Perfil', 'endpoint': 'main.user_perfil'},
                {'text': 'Status', 'endpoint': 'main.usuarios_status'},
            ],
        },
        {
            'title': 'Gestão',
            'items': [
                {'text': 'Cadastrar Usuário', 'endpoint': 'main.usuarios_cadastro'},
                {'text': 'Acessos', 'endpoint': 'main.usuarios_acessos'},
                {'text': 'Solicitações de Senha', 'endpoint': 'main.usuarios_password_reset_requests'},
            ],
        },
    ],
    'nacionais': [
        {
            'title': 'Controle',
            'items': [
                {'text': 'Listagem', 'endpoint': 'main.nacionais_controle_listagem'},
                {'text': 'Reclamações Enviadas', 'endpoint': 'main.nacionais_controle_reclamacoes_enviadas'},
                {'text': 'Pendências', 'endpoint': 'main.nacionais_controle_pendencias'},
                {'text': 'RNC/AQ', 'endpoint': 'main.nacionais_controle_rnc_aq'},
                {"text": "Controle de RNC's", 'endpoint': 'main.nacionais_controle_rncs'},
                {'text': 'Triagem', 'endpoint': 'main.nacionais_controle_triagem'},
            ],
        },
        {
            'title': 'Banco de Dados',
            'items': [
                {'text': 'Registro de Fornecedor', 'endpoint': 'main.nacionais_registro_fornecedor'},
                {'text': 'Job Allotment Nacional', 'endpoint': 'main.nacionais_job_allotment'},
            ],
        },
    ],
    'banco-dados': [
        {
            'title': 'Peças',
            'items': [
                {'text': 'Tabelas', 'endpoint': 'main.bd_dados_marcas'},
                {'text': 'Job Carros', 'endpoint': 'main.visualizar_job_carros'},
                {'text': 'Cadastro NC', 'endpoint': 'main.bd_cadastro_nc'},
            ],
        },
        {
            'title': 'Banco',
            'items': [
                {'text': 'Registro_Geral', 'endpoint': 'main.bd_registro_geral'},
                {'text': 'DMS Fornecedores', 'endpoint': 'main.bd_dms_fornecedores'},
            ],
        },
        {
            'title': 'Impacto Manuftura',
            'items': [
                {'text': 'Dados SGQ', 'endpoint': 'main.bd_impacto_dados_sgq'},
                {'text': 'Paradas de Linha', 'endpoint': 'main.bd_impacto_paradas_linha'},
            ],
        },
        {
            'title': 'Sistema',
            'items': [
                {'text': 'Controle-Sistema', 'endpoint': 'main.bd_controle_sistema'},
            ],
        },
    ],
}


def build_endpoint_access(nav_config: dict):
    mapping = {}
    for sistema, sections in (nav_config or {}).items():
        for sec in sections or []:
            menu = sec.get('title') or ''
            for it in sec.get('items') or []:
                ep = it.get('endpoint')
                pagina = it.get('text') or ''
                if ep:
                    mapping[f"main.{ep.split('.')[-1]}"] = {
                        'sistema': sistema,
                        'menu': menu,
                        'pagina': pagina,
                    }
    return mapping


ENDPOINT_ACCESS = build_endpoint_access(NAV_CONFIG)

for endpoint in (
    'main.salvage_registros_catalogo',
    'main.salvage_registros_pecas',
    'main.salvage_registros_criar',
    'main.salvage_registros_vincular_bqr',
    'main.salvage_registros_cancelar',
    'main.salvage_registros_foto',
):
    ENDPOINT_ACCESS[endpoint] = dict(ENDPOINT_ACCESS['main.salvage_registros_ids'])

# Auxiliary downloads inherit the page permission instead of becoming public to
# every authenticated account merely because they are not navigation entries.
ENDPOINT_ACCESS['main.sq_registros_amostrais_export'] = dict(
    ENDPOINT_ACCESS['main.sq_registros_amostrais_registros']
)
