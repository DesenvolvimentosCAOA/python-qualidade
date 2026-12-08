# Navegação e títulos sistema

SYSTEM_TITLES = {
    'sqe': 'Supplier Quality Engineering',
    'fqe': 'Field Quality Engineering',
    'financeiro': 'Financeiro',
    'administrativo': 'Administrativo',
    'body-shop': 'Body Shop',
    'paint-shop': 'Paint Shop',
    'trim-shop': 'Trim Shop',
    'auditoria': 'Auditoria',
    'fai': 'FAI',
    'logistica': 'Logística',
    'salvage': 'Salvage',
    'dashboards': 'Dashboards',
    'banco-dados': 'Banco de Dados',
    'usuarios': 'Usuários',
    'nacionais': 'Nacionais',
    'testes-dev': 'Testes (DEV)',
    'configuracoes': 'Configurações',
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
                {'text': 'SC - Entradas', 'endpoint': 'main.sq_subpartes_sc_entradas'},
                {'text': 'SC - Saída', 'endpoint': 'main.sq_subpartes_sc_saida'},
                {'text': 'SC - Histórico de Movimentação', 'endpoint': 'main.sq_subpartes_sc_historico'},
                {'text': 'SC - Gestão de Movimentação', 'endpoint': 'main.sq_subpartes_sc_gestao'},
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
                {'text': 'Cadastro - Atividades', 'endpoint': 'main.sq_registros_cadastro'},
                {'text': 'Cadastro - Rotas', 'endpoint': 'main.sq_registros_cadastro_rotas'},
                {'text': 'Histórico - Registro de Rotas', 'endpoint': 'main.sq_registros_historico_rotas'},
                {'text': 'Amostrais', 'endpoint': 'main.sq_registros_amostrais'},
                {'text': 'Amostrais - Registros', 'endpoint': 'main.sq_registros_amostrais_registros'},
                {'text': 'Histórico - Atendimento a Linha', 'endpoint': 'main.sq_registros_atendimento_linha_historico'},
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
                {'text': 'Gerar ID', 'endpoint': 'main.salvage_registros_gerar_id'},
                {'text': 'Validação', 'endpoint': 'main.salvage_registros_validacao'},
                {'text': 'Histórico', 'endpoint': 'main.salvage_registros_historico'},
                {'text': 'Cancelar ID', 'endpoint': 'main.salvage_registros_cancelar_ids'},
            ],
        },
    ],
    'testes-dev': [
        {
            'title': 'Inteligência Operacional',
            'items': [
                {'text': 'Motor de Detecção', 'endpoint': 'main.testes_dev_motor_deteccao'},
                {'text': 'KPI de Previsão', 'endpoint': 'main.testes_dev_kpi_previsao'},
            ],
        },
        {
            'title': 'Fornecedores',
            'items': [
                {'text': 'Índice de Fornecedor - Internacional', 'endpoint': 'main.testes_dev_indice_fornecedor'},
                {'text': 'PPM - Internacional', 'endpoint': 'main.testes_dev_ppm_internacional'},
            ],
        },
        {
            'title': 'Rastreamento Maritimo',
            'items': [
                {'text': 'Lotes no Mar', 'endpoint': 'main.testes_dev_acompanhamento_maritimo'},
            ],
        },
        {
            'title': 'Mapas',
            'items': [
                {'text': 'Mapa CAOA Montadora', 'endpoint': 'main.testes_dev_mapa_caoa'},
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
        {
            'title': 'Campanhas',
            'items': [
                {'text': 'Cadastrar Campanhas', 'endpoint': 'main.fqe_campanhas_cadastrar'},
                {'text': 'Lançar Dados', 'endpoint': 'main.fqe_campanhas_lancar'},
                {'text': 'Verificar Campanhas/Histórico', 'endpoint': 'main.fqe_campanhas_historico'},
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
                    'text': 'Custos - Custom Clearance',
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
    'auditoria': [
        {
            'title': 'Geral',
            'items': [
                {'text': 'Início', 'endpoint': 'main.auditoria_index'},
            ],
        },
        {
            'title': 'Auditoria',
            'items': [
                {'text': 'Auditorias', 'endpoint': 'main.auditoria_auditorias'},
                {'text': 'Plano de Ação', 'endpoint': 'main.auditoria_acoes'},
                {'text': 'Análises', 'endpoint': 'main.auditoria_analises'},
                {'text': 'Cadastros', 'endpoint': 'main.auditoria_cadastros'},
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
                {'text': 'Chamados', 'endpoint': 'main.usuarios_chamados'},
            ],
        },
        {
            'title': 'Gestão',
            'items': [
                {'text': 'Cadastrar Usuário', 'endpoint': 'main.usuarios_cadastro'},
                {'text': 'Acessos', 'endpoint': 'main.usuarios_acessos'},
                {'text': 'Catálogo', 'endpoint': 'main.usuarios_catalogo'},
                {'text': 'Solicitações de Senha', 'endpoint': 'main.usuarios_password_reset_requests'},
                {'text': 'Auditoria', 'endpoint': 'main.usuarios_auditoria'},
                {'text': 'Gestão de Chamados', 'endpoint': 'main.usuarios_chamados_gestao'},
            ],
        },
    ],
    'nacionais': [
        {
            'title': 'Banco de Dados',
            'items': [
                {'text': 'Job Allotment Nacional', 'endpoint': 'main.nacionais_job_allotment'},
            ],
        },
        {
            'title': 'Controle',
            'items': [
                {'text': 'Registros de BQR', 'endpoint': 'main.nacionais_controle_registros_bqr'},
            ],
        },
        {
            'title': 'Fechamento IDF',
            'items': [
                {'text': 'Bases IDF', 'endpoint': 'main.nacionais_idf_bases'},
                {'text': 'Pré-fechamento IDF', 'endpoint': 'main.nacionais_idf_pre_fechamento'},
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
    # Configurações: todas as páginas e APIs são só de administrador (admin_only abaixo).
    'configuracoes': [
        {
            'title': 'WhatsApp',
            'items': [
                {'text': 'Conexão', 'endpoint': 'main.configuracoes_whatsapp_conexao'},
                {'text': 'Fluxos de Resposta', 'endpoint': 'main.configuracoes_whatsapp_fluxos'},
                {'text': 'Respostas Automáticas', 'endpoint': 'main.configuracoes_whatsapp_respostas'},
                {'text': 'Notificações e Contatos', 'endpoint': 'main.configuracoes_whatsapp_notificacoes'},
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


# Herança de downloads por autenticação da página
ENDPOINT_ACCESS['main.sq_subpartes_estoque_exportar'] = dict(ENDPOINT_ACCESS['main.sq_subpartes_estoque'])
ENDPOINT_ACCESS['main.sq_subpartes_subcomponentes_excluir'] = dict(ENDPOINT_ACCESS['main.sq_subpartes_subcomponentes'])
ENDPOINT_ACCESS['main.sq_subpartes_subcomponentes_editar'] = dict(ENDPOINT_ACCESS['main.sq_subpartes_subcomponentes'])
ENDPOINT_ACCESS['main.sq_subpartes_solicitar_estoque'] = dict(ENDPOINT_ACCESS['main.sq_subpartes_solicitar'])
ENDPOINT_ACCESS['main.sq_subpartes_movimentacoes_historico_exportar'] = dict(ENDPOINT_ACCESS['main.sq_subpartes_sc_historico'])
for endpoint in ('main.sq_subpartes_sc_gestao_data', 'main.sq_subpartes_sc_gestao_pedidos',
                 'main.sq_subpartes_sc_gestao_atender'):  
    ENDPOINT_ACCESS[endpoint] = dict(ENDPOINT_ACCESS['main.sq_subpartes_sc_gestao'])
ENDPOINT_ACCESS['main.sq_registros_amostrais_export'] = dict(
    ENDPOINT_ACCESS['main.sq_registros_amostrais_registros']
)
ENDPOINT_ACCESS['main.sq_registros_atendimento_linha_historico_data'] = dict(
    ENDPOINT_ACCESS['main.sq_registros_atendimento_linha_historico']
)
for endpoint in (
    'main.testes_dev_motor_deteccao_resumo',
    'main.testes_dev_motor_deteccao_alertas',
    'main.testes_dev_motor_deteccao_buscar',
    'main.testes_dev_motor_deteccao_analisar',
    'main.testes_dev_motor_deteccao_feedback',  
):
    ENDPOINT_ACCESS[endpoint] = dict(ENDPOINT_ACCESS['main.testes_dev_motor_deteccao'])
for endpoint in ('main.testes_dev_kpi_previsao_visao', 'main.testes_dev_kpi_previsao_pns'):
    ENDPOINT_ACCESS[endpoint] = dict(ENDPOINT_ACCESS['main.testes_dev_kpi_previsao'])
for endpoint in (
    'main.testes_dev_ppm_internacional_data',
    'main.testes_dev_ppm_internacional_producao',
    'main.testes_dev_ppm_internacional_producao_salvar',  
    'main.testes_dev_ppm_internacional_pecas_salvar',  
):
    ENDPOINT_ACCESS[endpoint] = dict(ENDPOINT_ACCESS['main.testes_dev_ppm_internacional'])
ENDPOINT_ACCESS['main.testes_dev_indice_fornecedor_data'] = dict(ENDPOINT_ACCESS['main.testes_dev_indice_fornecedor'])
for endpoint in ('main.sq_registros_historico_rotas_data', 'main.sq_registros_historico_rotas_delete'):
    ENDPOINT_ACCESS[endpoint] = dict(ENDPOINT_ACCESS['main.sq_registros_historico_rotas'])
for endpoint in (
    'main.nacionais_controle_registros_bqr_data',
    'main.nacionais_controle_registros_bqr_export',
    'main.nacionais_controle_registros_bqr_detail',
    'main.nacionais_controle_registros_bqr_evidence',
    'main.nacionais_controle_registros_bqr_evidence_file',
    'main.nacionais_controle_registros_bqr_evidence_zip',
):
    ENDPOINT_ACCESS[endpoint] = dict(ENDPOINT_ACCESS['main.nacionais_controle_registros_bqr'])
for endpoint in (
    'main.nacionais_idf_bases_resumo',
    'main.nacionais_idf_bases_importar',  
    'main.nacionais_idf_bases_correspondencia',  
):
    ENDPOINT_ACCESS[endpoint] = dict(ENDPOINT_ACCESS['main.nacionais_idf_bases'])
for endpoint in (
    'main.nacionais_idf_pre_fechamento_dados',
    'main.nacionais_idf_pre_fechamento_fornecedor',
    'main.nacionais_idf_pre_fechamento_export',
    'main.nacionais_idf_pre_fechamento_executor',
    'main.nacionais_idf_pre_fechamento_comando',  
    'main.nacionais_idf_pre_fechamento_ajuste',  
    'main.nacionais_idf_pre_fechamento_ajuste_remover',  
    'main.nacionais_idf_pre_fechamento_validar',  
    'main.nacionais_idf_pre_fechamento_reabrir', 
    'main.nacionais_idf_pre_fechamento_manifesto', 
):
    ENDPOINT_ACCESS[endpoint] = dict(ENDPOINT_ACCESS['main.nacionais_idf_pre_fechamento'])
# APIs de gestão de usuários herdam a página Usuários › Gestão › Acessos
for endpoint in (
    'main.usuarios_api_list',
    'main.usuarios_api_catalog',
    'main.usuarios_api_get_access',
    'main.usuarios_api_save_access',
    'main.usuarios_api_get_access_estacao',
    'main.usuarios_api_save_access_estacao',
    'main.usuarios_api_get_access_cargo',
    'main.usuarios_api_save_access_cargo',
    'main.usuarios_api_get_access_global',
    'main.usuarios_api_save_access_global',
    'main.usuarios_api_get_access_scope',
    'main.usuarios_api_save_access_scope',
    'main.usuarios_api_access_summary',
    'main.usuarios_api_update',
    'main.usuarios_api_delete',
    'main.usuarios_api_reset_password',
):
    ENDPOINT_ACCESS[endpoint] = dict(ENDPOINT_ACCESS['main.usuarios_acessos'])


def _inherit_page_access(endpoint: str, *pages: str, admin_only: bool = False) -> None:
    """Rota auxiliar herda a permissão da(s) página(s) que a usam.

    Com várias páginas, basta ter acesso em qualquer uma (`any_of`). As chaves sistema/menu/pagina
    ficam com a primeira página para presença e modo controlado. `admin_only` libera só administrador.
    """
    rules = [dict(ENDPOINT_ACCESS[page]) for page in pages]
    entry = dict(rules[0])
    if len(rules) > 1:
        entry['any_of'] = rules
    if admin_only:
        entry['admin_only'] = True
    ENDPOINT_ACCESS[endpoint] = entry

_WRITE_ROUTE_PAGES = {
    # Banco de Dados
    'main.api_check_nacionais': ('main.reclamacoes_id_sqe', 'main.reclamacoes_id_logistica',
                                 'main.sq_reclamacoes_pendencias', 'main.log_reclamacoes_pendencias'),
    'main.api_create_row': ('main.bd_dados_marcas',),
    'main.api_update_row': ('main.bd_dados_marcas',),
    'main.api_delete_row': ('main.bd_dados_marcas',),
    'main.api_import_xlsx': ('main.bd_dados_marcas',),
    'main.api_clear_table': ('main.bd_dados_marcas',),
    'main.bd_cadastro_nc_cadastrar': ('main.bd_cadastro_nc',),
    'main.importar_job_carros': ('main.visualizar_job_carros',),
    'main.deletar_job_carros': ('main.visualizar_job_carros',),
    'main.master_update_row': ('main.visualizar_job_carros',),
    'main.master_delete_row': ('main.visualizar_job_carros',),
    'main.master_rebuild': ('main.visualizar_job_carros',),
    # Nacionais
    'main.api_nac_job_create': ('main.nacionais_job_allotment',),
    'main.api_nac_job_update': ('main.nacionais_job_allotment',),
    'main.api_nac_job_delete': ('main.nacionais_job_allotment',),
    'main.api_nac_job_import': ('main.nacionais_job_allotment',),
    'main.api_nac_job_clear': ('main.nacionais_job_allotment',),
    # Body Shop
    'main.body_shop_cadastro_retrabalho_save': ('main.body_shop_cadastro_retrabalho',),
    'main.body_shop_cadastro_retrabalho_delete': ('main.body_shop_cadastro_retrabalho',),
    # Financeiro
    'main.financeiro_custos_custom_clearance_create': ('main.financeiro_custos_custom_clearance',),
    'main.financeiro_custos_custom_clearance_update': ('main.financeiro_custos_custom_clearance',),
    'main.financeiro_custos_custom_clearance_delete': ('main.financeiro_custos_custom_clearance',),
    'main.financeiro_custos_custom_clearance_dollar_rate': ('main.financeiro_custos_custom_clearance',),
    'main.financeiro_custos_parada_linha_dollar_rate': ('main.financeiro_custos_parada_linha',),
    'main.financeiro_custos_parada_linha_monthly_input': ('main.financeiro_custos_parada_linha',),
    'main.financeiro_custos_retrabalho_inspecao_dollar_rate': ('main.financeiro_custos_retrabalho_inspecao',),
    'main.financeiro_custos_retrabalho_inspecao_standard_cost': ('main.financeiro_custos_retrabalho_inspecao',),
    # FQE
    'main.fqe_estoque_cbu_entrada_salvar': ('main.fqe_estoque_cbu_entrada',),
    'main.fqe_estoque_cbu_saida_salvar': ('main.fqe_estoque_cbu_saida',),
    'main.fqe_estoque_cbu_movimentar': ('main.fqe_estoque_cbu_movimentacao',),
    'main.fqe_estoque_cbu_reenderecar': ('main.fqe_estoque_cbu_movimentacao',),
    # FQE > Campanhas
    'main.fqe_campanhas_criar': ('main.fqe_campanhas_cadastrar',),
    'main.fqe_campanhas_lancar_vin': ('main.fqe_campanhas_lancar',),
    'main.fqe_importados_controle_pedidos_update': ('main.fqe_importados_controle_pedidos',),
    'main.fqe_importados_job_cbus_rebuild': ('main.fqe_importados_job_cbus',),
    
    'main.fqe_importados_job_cbus_import': ('main.fqe_importados_job_cbus',),
    'main.fqe_importados_job_cbus_delete_row': ('main.fqe_importados_job_cbus',),
    'main.fqe_importados_job_cbus_clear': ('main.fqe_importados_job_cbus',),
    'main.fqe_importados_solicitacao_pecas_salvar': ('main.fqe_importados_solicitacao_pecas',),
    # Logística
    'main.log_lista_mestra_reposicao_save': ('main.log_lista_mestra_reposicao',),
    'main.log_lista_mestra_melhoria_save': ('main.log_lista_mestra_melhoria',),
    'main.log_reclamacoes_cancelamento_cancel': ('main.log_reclamacoes_cancelamento',),
    'main.log_reclamacoes_enviadas_create_folder': ('main.log_reclamacoes_enviadas',),
    'main.log_reclamacoes_enviadas_upload_evidence': ('main.log_reclamacoes_enviadas',),
    'main.log_reclamacoes_pendencias_save': ('main.log_reclamacoes_pendencias',),
    'main.log_reclamacoes_pendencias_corrigir': ('main.log_reclamacoes_pendencias',),
    'main.log_registros_archive': ('main.log_registros', 'main.log_relatorios'),
    'main.log_registros_delete': ('main.log_registros', 'main.log_relatorios'),
    'main.log_registros_archive_bulk': ('main.log_registros',),
    'main.log_registros_arquivo_delete': ('main.log_registros',),
    'main.log_registros_arquivo_import': ('main.log_registros',),
    'main.log_registros_import': ('main.log_registros',),
    'main.log_relatorios_mark_downloaded': ('main.log_relatorios',),
    'main.log_relatorios_translate': ('main.log_relatorios',),
    'main.log_relatorios_xlsx': ('main.log_relatorios',),
    'main.reclamacoes_id_logistica_submit': ('main.reclamacoes_id_logistica',),
    'main.reclamacoes_id_logistica_create_evidence_folder': ('main.reclamacoes_id_logistica',),
    'main.reclamacoes_id_logistica_upload_evidence_files': ('main.reclamacoes_id_logistica',),
    # SQE › Reclamações
    'main.api_create_reclamacao': ('main.reclamacoes_id_sqe',),
    'main.api_update_reclamacao': ('main.reclamacoes_id_sqe',),
    'main.api_delete_reclamacao': ('main.reclamacoes_id_sqe',),
    'main.reclamacoes_id_submit': ('main.reclamacoes_id_sqe',),
    'main.reclamacoes_id_subpartes_submit': ('main.reclamacoes_id_sqe',),
    'main.reclamacoes_id_create_evidence_folder': ('main.reclamacoes_id_sqe',),
    'main.reclamacoes_id_upload_evidence_files': ('main.reclamacoes_id_sqe',),
    'main.sq_reclamacoes_cancelamento_cancel': ('main.sq_reclamacoes_cancelamento',),
    'main.sq_reclamacoes_enviadas_create_folder': (
        'main.sq_reclamacoes_enviadas', 'main.sq_reclamacoes_pendencias', 'main.reclamacoes_id_sqe'),
    'main.sq_reclamacoes_enviadas_upload_evidence': (
        'main.sq_reclamacoes_enviadas', 'main.sq_reclamacoes_pendencias', 'main.reclamacoes_id_sqe'),
    'main.sq_reclamacoes_enviadas_upload_pending_evidence': (
        'main.sq_reclamacoes_enviadas', 'main.sq_reclamacoes_pendencias', 'main.reclamacoes_id_sqe'),
    'main.sq_reclamacoes_pendencias_open': ('main.sq_reclamacoes_pendencias',),
    'main.sq_reclamacoes_pendencias_save': ('main.sq_reclamacoes_pendencias', 'main.sq_registros'),
    'main.sq_reclamacoes_pendencias_corrigir': ('main.sq_reclamacoes_pendencias',),
    # SQE › Administrativo
    'main.sq_lista_mestra_reposicao_save': ('main.sq_lista_mestra_reposicao',),
    'main.sq_lista_mestra_melhoria_save': ('main.sq_lista_mestra_melhoria',),
    'main.sq_adm_instrucoes_trabalho_upload_asset': ('main.sq_adm_instrucoes_trabalho', 'main.sq_registros_cadastro'),
    'main.sq_adm_instrucoes_trabalho_asset_links': (
        'main.sq_adm_instrucoes_trabalho', 'main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_adm_instrucoes_trabalho_asset_title': (
        'main.sq_adm_instrucoes_trabalho', 'main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_registros_archive': ('main.sq_registros', 'main.sq_relatorios'),
    'main.sq_registros_delete': ('main.sq_registros', 'main.sq_relatorios'),
    'main.sq_registros_archive_bulk': ('main.sq_registros',),
    'main.sq_registros_arquivo_delete': ('main.sq_registros',),
    'main.sq_registros_arquivo_import': ('main.sq_registros',),
    'main.sq_registros_import': ('main.sq_registros',),
    'main.sq_relatorio_generate_xlsx': ('main.sq_relatorios',),
    'main.sq_relatorios_mark_downloaded': ('main.sq_relatorios',),
    'main.sq_relatorios_translate': ('main.sq_relatorios', 'main.bd_cadastro_nc'),
    # SQE › Registros
    'main.sq_registros_amostrais_create': ('main.sq_registros_amostrais', 'main.sq_registros_amostrais_registros'),
    'main.sq_registros_cadastro_atividade_save': ('main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_registros_cadastro_atividade_update': ('main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_registros_cadastro_atividade_delete': ('main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_registros_cadastro_atividade_archive': ('main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_registros_cadastro_create': ('main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_registros_cadastro_update': ('main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_registros_cadastro_delete': ('main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_registros_lancamento_inspecao_save': ('main.sq_registros_lancamento',),
    'main.sq_registros_lancamento_retrabalho_save': ('main.sq_registros_lancamento',),
    # SQE › Galpão
    'main.sq_galpao_coleta_collect': ('main.sq_galpao_coleta',),
    'main.sq_galpao_coleta_collect_bulk': ('main.sq_galpao_coleta',),
    'main.sq_galpao_coleta_save': ('main.sq_galpao_coleta',),
    'main.sq_galpao_enderecamento_save': ('main.sq_galpao_enderecamento',),
    'main.sq_galpao_enderecamento_save_bulk': ('main.sq_galpao_enderecamento',),
    'main.sq_galpao_enderecamento_reenderecar': ('main.sq_galpao_enderecamento',),
    'main.sq_galpao_enderecamento_reenderecar_bulk': ('main.sq_galpao_enderecamento',),
    'main.sq_galpao_entradas_idmov_create': ('main.sq_galpao_entradas',),
    'main.sq_galpao_entradas_cancelamento_cancelar': ('main.sq_galpao_entradas',),
    'main.sq_galpao_etiquetas_preview': ('main.sq_galpao_etiquetas',),
    'main.sq_galpao_etiquetas_preview_pdf': ('main.sq_galpao_etiquetas',),
    'main.sq_galpao_etiquetas_print': ('main.sq_galpao_etiquetas',),
    'main.sq_galpao_saidas_register': ('main.sq_galpao_saidas',),
    # SQE › Sub-Partes
    'main.sq_subpartes_cadastro_salvar': ('main.sq_subpartes_cadastro',),
    'main.sq_subpartes_movimentacoes_entrada': ('main.sq_subpartes_sc_entradas',),

    'main.sq_subpartes_movimentacoes_saida': ('main.sq_subpartes_sc_saida',),
    'main.sq_subpartes_solicitar_pedido': ('main.sq_subpartes_solicitar',),
    'main.sq_subpartes_subcomponentes_foto': ('main.sq_subpartes_subcomponentes',),
}
for _endpoint, _pages in _WRITE_ROUTE_PAGES.items():
    _inherit_page_access(_endpoint, *_pages)

for _endpoint in ('main.usuarios_auditoria', 'main.usuarios_api_auditoria', 'main.usuarios_auditoria_export'):
    _inherit_page_access(_endpoint, 'main.usuarios_auditoria', admin_only=True)
# Catálogo de setores, cargos e estações: somente administrador.
for _endpoint in ('main.usuarios_catalogo', 'main.usuarios_api_catalogo', 'main.usuarios_api_catalogo_salvar',
                  'main.usuarios_api_catalogo_excluir'):
    _inherit_page_access(_endpoint, 'main.usuarios_catalogo', admin_only=True)
# Chamados: rotas do usuário herdam a página "Chamados" 
for _endpoint in ('main.usuarios_chamados_data', 'main.usuarios_chamados_criar',
                  'main.usuarios_chamados_responder', 'main.usuarios_chamados_anexo',
                  'main.usuarios_chamados_visto', 'main.usuarios_chamados_usuarios'):
    _inherit_page_access(_endpoint, 'main.usuarios_chamados')
for _endpoint in ('main.usuarios_chamados_gestao', 'main.usuarios_chamados_gestao_data',
                  'main.usuarios_chamados_gestao_atualizar', 'main.usuarios_chamados_gestao_excluir'):
    _inherit_page_access(_endpoint, 'main.usuarios_chamados_gestao', admin_only=True)
# Manutenção destrutiva/migração sem tela: somente administrador.
_inherit_page_access('main.bd_drop_legacy_tables', 'main.bd_dados_marcas', admin_only=True)
_inherit_page_access('main.migrate_id_ckd_table', 'main.reclamacoes_id_sqe', admin_only=True)

# Salvage > Registros
_SALVAGE_GERAR = 'main.salvage_registros_gerar_id'
_SALVAGE_VALIDACAO = 'main.salvage_registros_validacao'
_SALVAGE_HISTORICO = 'main.salvage_registros_historico'
_SALVAGE_CANCELAR = 'main.salvage_registros_cancelar_ids'
for _endpoint, _pages in {
    'main.salvage_registros_catalogo': (_SALVAGE_GERAR,),
    'main.salvage_registros_pecas': (_SALVAGE_GERAR,),
    'main.salvage_registros_criar': (_SALVAGE_GERAR,),
    'main.salvage_registros_validacao1': (_SALVAGE_VALIDACAO,),
    'main.salvage_registros_validacao2': (_SALVAGE_VALIDACAO,),
    'main.salvage_registros_cancelar': (_SALVAGE_CANCELAR,),
    'main.salvage_registros_vincular_bqr': (_SALVAGE_HISTORICO,),
    'main.salvage_registros_foto': (_SALVAGE_VALIDACAO, _SALVAGE_HISTORICO),
    
    'main.salvage_registros_ids': (_SALVAGE_HISTORICO, _SALVAGE_GERAR, _SALVAGE_VALIDACAO, _SALVAGE_CANCELAR),
}.items():
    _inherit_page_access(_endpoint, *_pages)

ADMIN_ONLY_IMPORT_ENDPOINTS = frozenset({'main.fqe_importados_job_cbus_import'})

ADMIN_ONLY_DELETE_ENDPOINTS = frozenset({
    'main.api_clear_table',
    'main.api_delete_reclamacao',
    'main.api_delete_row',
    'main.api_nac_job_clear',
    'main.api_nac_job_delete',
    'main.bd_cadastro_nc_deletar',
    'main.bd_impacto_paradas_linha_delete',
    'main.bd_registro_geral_clear_table',
    'main.bd_registro_geral_delete_bulk',
    'main.bd_registro_geral_delete_row',
    'main.usuarios_chamados_gestao_excluir',
    'main.body_shop_cadastro_retrabalho_delete',
    'main.deletar_job_carros',
    'main.financeiro_custos_custom_clearance_delete',
    'main.financeiro_custos_scrap_delete',
    'main.fqe_importados_job_cbus_clear',
    'main.fqe_importados_job_cbus_delete_row',
    'main.log_lista_mestra_melhoria_delete',
    'main.log_lista_mestra_reposicao_delete',
    'main.log_registros_arquivo_clear_table',
    'main.log_registros_arquivo_delete',
    'main.log_registros_clear_table',
    'main.log_registros_delete',
    'main.logistica_embarques_cadastro_lotes_delete',
    'main.logistica_embarques_lotes_delete',
    'main.master_delete_row',
    'main.salvage_registros_excluir',
    'main.sq_galpao_entradas_registros_delete',
    'main.sq_lista_mestra_melhoria_delete',
    'main.sq_lista_mestra_reposicao_delete',
    'main.sq_registros_amostrais_delete',
    'main.sq_registros_arquivo_clear_table',
    'main.sq_registros_arquivo_delete',
    'main.sq_registros_cadastro_atividade_archive_delete',
    'main.sq_registros_cadastro_atividade_delete',
    'main.sq_registros_cadastro_delete',
    'main.sq_registros_cadastro_rotas_delete',
    'main.sq_registros_clear_table',
    'main.sq_registros_delete',
    'main.sq_registros_historico_rotas_delete',
    'main.sq_registros_inspecao_delete',
    'main.sq_registros_retrabalho_delete',
    'main.sq_subpartes_subcomponentes_excluir',
    'main.sq_subpartes_subcomponentes_limpar',
    'main.testes_dev_mapa_caoa_delete',
    'main.testes_dev_mapa_caoa_reset',
    'main.usuarios_api_delete',
    'main.usuarios_api_catalogo_excluir',
})

# notification_preference_update: cada usuário liga/desliga só as próprias notificações (matrícula da sessão).
PUBLIC_OR_SELF_WRITE_ENDPOINTS = frozenset({
    'main.usuarios_registro', 'main.usuarios_api_presence', 'main.notification_preference_update',
})

# Rotas de leitura (GET) que só exigiam login (auditoria 16/11/2026, 2ª etapa). Páginas levantadas pelos
# templates/JS e pelo módulo da rota; com várias, basta Visualizar em qualquer uma (any_of).
_READ_ROUTE_PAGES = {
    # FQE > Campanhas
    'main.fqe_campanhas_catalogo': ('main.fqe_campanhas_cadastrar',),
    'main.fqe_campanhas_lista': ('main.fqe_campanhas_lancar', 'main.fqe_campanhas_historico', 'main.fqe_campanhas_cadastrar'),
    'main.fqe_campanhas_vins': ('main.fqe_campanhas_historico',),
    'main.fqe_campanhas_consultar': ('main.fqe_campanhas_lancar',),
    # Endereço antigo SQE > Registros > Campanhas: redireciona para o histórico do FQE.
    'main.sq_registros_campanhas': ('main.fqe_campanhas_historico', 'main.fqe_campanhas_lancar', 'main.fqe_campanhas_cadastrar'),
    'main.api_export_xlsx': ('main.visualizar_job_carros', 'main.bd_dados_marcas', 'main.reclamacoes_id_sqe', 'main.reclamacoes_id_logistica'),
    'main.api_get_reclamacao_by_external_id': ('main.reclamacoes_id_sqe',),
    'main.api_get_reclamacao_by_id': ('main.reclamacoes_id_sqe',),
    'main.api_list_reclamacoes': ('main.reclamacoes_id_sqe',),
    'main.api_list_rows': ('main.reclamacoes_id_sqe', 'main.reclamacoes_id_logistica', 'main.visualizar_job_carros', 'main.bd_dados_marcas',
                           'main.sq_reclamacoes_pendencias', 'main.log_reclamacoes_pendencias'),
    'main.api_list_tables': ('main.bd_dados_marcas', 'main.visualizar_job_carros', 'main.reclamacoes_id_sqe', 'main.reclamacoes_id_logistica'),
    'main.api_nac_is_nacional': ('main.nacionais_job_allotment', 'main.reclamacoes_id_sqe', 'main.reclamacoes_id_logistica'),
    'main.api_nac_job_columns': ('main.nacionais_job_allotment',),
    'main.api_nac_job_export': ('main.nacionais_job_allotment',),
    'main.api_nac_job_list': ('main.nacionais_job_allotment',),
    'main.api_table_columns': ('main.reclamacoes_id_sqe', 'main.reclamacoes_id_logistica', 'main.visualizar_job_carros', 'main.bd_dados_marcas'),
    'main.bd_cadastro_nc_listar': ('main.bd_cadastro_nc', 'main.bd_dados_marcas', 'main.visualizar_job_carros'),
    'main.body_shop_cadastro_retrabalho_data': ('main.body_shop_cadastro_retrabalho', 'main.body_shop_retrabalho_linha'),
    'main.body_shop_cadastro_retrabalho_job_master': ('main.body_shop_cadastro_retrabalho', 'main.body_shop_retrabalho_linha'),
    'main.body_shop_retrabalho_linha_atividades': ('main.body_shop_retrabalho_linha', 'main.body_shop_cadastro_retrabalho'),
    'main.dashboards_impacto_manufatura_data': ('main.dashboards_impacto_manufatura',),
    'main.dashboards_kpis_parada_linha_data': ('main.dashboards_kpis_parada_linha',),
    'main.exportar_job_carros': ('main.visualizar_job_carros',),
    'main.financeiro_custos_custom_clearance_data': ('main.financeiro_custos_custom_clearance',),
    'main.financeiro_custos_parada_linha_data': ('main.financeiro_custos_parada_linha',),
    'main.financeiro_custos_retrabalho_inspecao_data': ('main.financeiro_custos_retrabalho_inspecao',),
    'main.fqe_estoque_cbu_catalogo': ('main.fqe_estoque_cbu_entrada', 'main.fqe_estoque_cbu', 'main.fqe_estoque_cbu_movimentacao', 'main.fqe_estoque_cbu_saida'),
    'main.fqe_estoque_cbu_data': ('main.fqe_estoque_cbu', 'main.fqe_estoque_cbu_movimentacao', 'main.fqe_estoque_cbu_saida', 'main.fqe_estoque_cbu_entrada'),
    'main.fqe_estoque_cbu_historico': ('main.fqe_estoque_cbu', 'main.fqe_estoque_cbu_entrada', 'main.fqe_estoque_cbu_movimentacao', 'main.fqe_estoque_cbu_saida'),
    'main.fqe_estoque_cbu_movimentacoes': ('main.fqe_estoque_cbu_saida', 'main.fqe_estoque_cbu', 'main.fqe_estoque_cbu_entrada', 'main.fqe_estoque_cbu_movimentacao'),
    'main.fqe_importados_consulta_pecas_data': ('main.fqe_importados_consulta_pecas', 'main.fqe_importados_controle_pedidos', 'main.fqe_importados_job_cbus', 'main.fqe_importados_solicitacao_pecas', 'main.fqe_importados_solicitacoes_realizadas'),
    'main.fqe_importados_controle_pedidos_data': ('main.fqe_importados_controle_pedidos', 'main.fqe_importados_consulta_pecas', 'main.fqe_importados_job_cbus', 'main.fqe_importados_solicitacao_pecas', 'main.fqe_importados_solicitacoes_realizadas'),
    'main.fqe_importados_controle_pedidos_export': ('main.fqe_importados_controle_pedidos', 'main.fqe_importados_consulta_pecas', 'main.fqe_importados_job_cbus', 'main.fqe_importados_solicitacao_pecas', 'main.fqe_importados_solicitacoes_realizadas'),
    'main.fqe_importados_solicitacao_pecas_data': ('main.fqe_importados_solicitacao_pecas', 'main.fqe_importados_consulta_pecas', 'main.fqe_importados_controle_pedidos', 'main.fqe_importados_job_cbus', 'main.fqe_importados_solicitacoes_realizadas'),
    'main.fqe_importados_solicitacoes_realizadas_data': ('main.fqe_importados_solicitacoes_realizadas', 'main.fqe_importados_consulta_pecas', 'main.fqe_importados_controle_pedidos', 'main.fqe_importados_job_cbus', 'main.fqe_importados_solicitacao_pecas'),
    'main.log_lista_mestra_melhoria_bqr_detail': ('main.log_lista_mestra_melhoria', 'main.log_lista_mestra_reposicao'),
    'main.log_lista_mestra_melhoria_data': ('main.log_lista_mestra_melhoria', 'main.log_lista_mestra_reposicao'),
    'main.log_lista_mestra_melhoria_export': ('main.log_lista_mestra_melhoria', 'main.log_lista_mestra_reposicao'),
    'main.log_lista_mestra_reposicao_arquivo': ('main.log_lista_mestra_melhoria', 'main.log_lista_mestra_reposicao'),
    'main.log_lista_mestra_reposicao_arquivo_data': ('main.log_lista_mestra_melhoria', 'main.log_lista_mestra_reposicao'),
    'main.log_lista_mestra_reposicao_arquivo_export': ('main.log_lista_mestra_melhoria', 'main.log_lista_mestra_reposicao'),
    'main.log_lista_mestra_reposicao_bqr_detail': ('main.log_lista_mestra_melhoria', 'main.log_lista_mestra_reposicao'),
    'main.log_lista_mestra_reposicao_data': ('main.log_lista_mestra_melhoria', 'main.log_lista_mestra_reposicao'),
    'main.log_lista_mestra_reposicao_dms_preview': ('main.log_lista_mestra_melhoria', 'main.log_lista_mestra_reposicao'),
    'main.log_lista_mestra_reposicao_export': ('main.log_lista_mestra_melhoria', 'main.log_lista_mestra_reposicao'),
    'main.log_reclamacoes_cancelamento_data': ('main.log_reclamacoes_cancelamento',),
    'main.log_reclamacoes_enviadas_data': ('main.log_reclamacoes_enviadas',),
    'main.log_reclamacoes_enviadas_download_evidence_zip': ('main.log_reclamacoes_enviadas',),
    'main.log_reclamacoes_enviadas_evidence_file': ('main.log_reclamacoes_enviadas',),
    'main.log_reclamacoes_pendencias_data': ('main.log_reclamacoes_pendencias',),
    'main.log_reclamacoes_pendencias_get': ('main.log_reclamacoes_pendencias',),
    'main.log_reclamacoes_pendencias_status': ('main.log_reclamacoes_pendencias',),
    'main.log_registros_arquivo_data': ('main.log_registros',),
    'main.log_registros_arquivo_detail': ('main.log_registros',),
    'main.log_registros_arquivo_export': ('main.log_registros',),
    'main.log_registros_data': ('main.log_registros', 'main.log_relatorios'),
    'main.log_registros_detail': ('main.log_registros', 'main.log_relatorios'),
    'main.log_registros_export': ('main.log_registros',),
    'main.log_relatorios_data': ('main.log_relatorios',),
    'main.log_relatorios_status': ('main.log_relatorios',),
    'main.master_editar_row_form': ('main.visualizar_job_carros',),
    'main.reclamacoes_id_subpartes_list': ('main.reclamacoes_id_sqe', 'main.sq_reclamacoes_report_diario'),
    'main.sq_adm_instrucoes_trabalho_activities': ('main.sq_adm_instrucoes_trabalho',),
    'main.sq_adm_instrucoes_trabalho_assets': ('main.sq_adm_instrucoes_trabalho', 'main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_adm_instrucoes_trabalho_download_asset': ('main.sq_adm_instrucoes_trabalho', 'main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_adm_instrucoes_trabalho_preview_asset': ('main.sq_adm_instrucoes_trabalho', 'main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_adm_instrucoes_trabalho_preview_pdf': ('main.sq_adm_instrucoes_trabalho', 'main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_consultas_pecas_data': ('main.sq_consultas_pecas',),
    'main.sq_dashboards_acompanhamento_relatorios_data': ('main.sq_dashboards_acompanhamento_relatorios',),
    'main.sq_dashboards_controle_atividades_data': ('main.sq_dashboards_controle_atividades',),
    'main.sq_dashboards_controle_atividades_data_legacy': ('main.sq_dashboards_controle_atividades',),
    'main.sq_dashboards_controle_atividades_export': ('main.sq_dashboards_controle_atividades',),
    'main.sq_dashboards_estoque_data': ('main.sq_dashboards_estoque',),
    'main.sq_dashboards_estoque_export': ('main.sq_dashboards_estoque',),
    'main.sq_galpao_coleta_entradas': ('main.sq_galpao_coleta',),
    'main.sq_galpao_coleta_entradas_export': ('main.sq_galpao_coleta',),
    'main.sq_galpao_coleta_ids': ('main.sq_galpao_coleta',),
    'main.sq_galpao_enderecamento_pendentes': ('main.sq_galpao_enderecamento',),
    'main.sq_galpao_enderecamento_reenderecaveis': ('main.sq_galpao_enderecamento',),
    'main.sq_galpao_entradas_cancelamento_data': ('main.sq_galpao_entradas',),
    'main.sq_galpao_entradas_entrada_peca_data': ('main.sq_galpao_entradas',),
    'main.sq_galpao_entradas_entrada_peca_export': ('main.sq_galpao_entradas',),
    'main.sq_galpao_entradas_registros_data': ('main.sq_galpao_entradas',),
    'main.sq_galpao_entradas_registros_export': ('main.sq_galpao_entradas',),
    'main.sq_galpao_entradas_wizard_carros': ('main.sq_galpao_entradas',),
    'main.sq_galpao_entradas_wizard_marcas': ('main.sq_galpao_entradas',),
    'main.sq_galpao_entradas_wizard_pecas': ('main.sq_galpao_entradas',),
    'main.sq_galpao_entradas_wizard_veiculos_alias': ('main.sq_galpao_entradas',),
    'main.sq_galpao_entradas_wizard_versoes': ('main.sq_galpao_entradas',),
    'main.sq_galpao_estoque_data': ('main.sq_galpao_coleta', 'main.sq_galpao_estoque'),
    'main.sq_galpao_estoque_detail': ('main.sq_galpao_estoque',),
    'main.sq_galpao_estoque_export': ('main.sq_galpao_coleta', 'main.sq_galpao_estoque'),
    'main.sq_galpao_etiquetas_export': ('main.sq_galpao_etiquetas',),
    'main.sq_galpao_etiquetas_ids': ('main.sq_galpao_etiquetas',),
    'main.sq_galpao_saidas_data': ('main.sq_galpao_saidas',),
    'main.sq_galpao_saidas_estoque_ids': ('main.sq_galpao_saidas',),
    'main.sq_lista_mestra_melhoria_bqr_detail': ('main.sq_lista_mestra_melhoria', 'main.sq_lista_mestra_reposicao'),
    'main.sq_lista_mestra_melhoria_data': ('main.sq_lista_mestra_melhoria', 'main.sq_lista_mestra_reposicao'),
    'main.sq_lista_mestra_melhoria_export': ('main.sq_lista_mestra_melhoria', 'main.sq_lista_mestra_reposicao'),
    'main.sq_lista_mestra_reposicao_arquivo': ('main.sq_lista_mestra_melhoria', 'main.sq_lista_mestra_reposicao'),
    'main.sq_lista_mestra_reposicao_arquivo_data': ('main.sq_lista_mestra_melhoria', 'main.sq_lista_mestra_reposicao'),
    'main.sq_lista_mestra_reposicao_arquivo_export': ('main.sq_lista_mestra_melhoria', 'main.sq_lista_mestra_reposicao'),
    'main.sq_lista_mestra_reposicao_bqr_detail': ('main.sq_lista_mestra_melhoria', 'main.sq_lista_mestra_reposicao'),
    'main.sq_lista_mestra_reposicao_data': ('main.sq_lista_mestra_melhoria', 'main.sq_lista_mestra_reposicao'),
    'main.sq_lista_mestra_reposicao_dms_preview': ('main.sq_lista_mestra_melhoria', 'main.sq_lista_mestra_reposicao'),
    'main.sq_lista_mestra_reposicao_export': ('main.sq_lista_mestra_melhoria', 'main.sq_lista_mestra_reposicao'),
    'main.sq_reclamacoes_cancelamento_data': ('main.sq_reclamacoes_cancelamento',),
    'main.sq_reclamacoes_enviadas_data': ('main.sq_reclamacoes_enviadas',),
    'main.sq_reclamacoes_enviadas_download_evidence_zip': ('main.reclamacoes_id_sqe', 'main.sq_reclamacoes_enviadas', 'main.sq_reclamacoes_pendencias'),
    'main.sq_reclamacoes_enviadas_evidence_file': ('main.reclamacoes_id_sqe', 'main.sq_reclamacoes_enviadas', 'main.sq_reclamacoes_pendencias'),
    'main.sq_reclamacoes_pecas': ('main.sq_consultas_pecas',),
    'main.sq_reclamacoes_pendencias_data': ('main.sq_reclamacoes_pendencias',),
    'main.sq_reclamacoes_pendencias_get': ('main.sq_reclamacoes_pendencias', 'main.sq_registros'),
    'main.sq_reclamacoes_pendencias_status': ('main.sq_reclamacoes_pendencias', 'main.sq_relatorios'),
    'main.sq_reclamacoes_report_diario_data': ('main.sq_reclamacoes_report_diario', 'main.reclamacoes_id_sqe'),
    'main.sq_reclamacoes_report_diario_export': ('main.sq_reclamacoes_report_diario', 'main.reclamacoes_id_sqe'),
    'main.sq_registros_amostrais_data': ('main.sq_dashboards_amostrais_kpis', 'main.sq_registros_amostrais_registros', 'main.sq_registros_amostrais'),
    'main.sq_registros_amostrais_job_pecas': ('main.sq_registros_amostrais', 'main.sq_dashboards_amostrais_kpis', 'main.sq_registros_amostrais_registros'),
    'main.sq_registros_amostrais_job_versoes': ('main.sq_registros_amostrais', 'main.sq_dashboards_amostrais_kpis', 'main.sq_registros_amostrais_registros'),
    'main.sq_registros_arquivo_data': ('main.sq_registros',),
    'main.sq_registros_arquivo_detail': ('main.sq_registros',),
    'main.sq_registros_arquivo_export': ('main.sq_registros',),
    'main.sq_registros_cadastro_atividades': ('main.sq_registros_lancamento', 'main.sq_registros_cadastro'),
    'main.sq_registros_cadastro_job_master': ('main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_registros_cadastro_list': ('main.sq_registros_cadastro', 'main.sq_registros_lancamento'),
    'main.sq_registros_cadastro_melhoria_bqrs': ('main.sq_registros_cadastro',),
    'main.sq_registros_controle_atividades_legacy': ('main.sq_dashboards_controle_atividades',),
    'main.sq_registros_data': ('main.sq_registros', 'main.sq_relatorios'),
    'main.sq_registros_detail': ('main.sq_registros', 'main.sq_relatorios'),
    'main.sq_registros_export': ('main.sq_registros',),
    'main.sq_registros_inspecao_data': ('main.sq_registros_inspecao',),
    'main.sq_registros_inspecao_export': ('main.sq_registros_inspecao',),
    'main.sq_registros_retrabalho_data': ('main.sq_registros_retrabalho',),
    'main.sq_registros_retrabalho_export': ('main.sq_registros_retrabalho',),
    'main.sq_relatorio_download_videos_zip': ('main.sq_relatorios',),
    'main.sq_relatorios_status': ('main.sq_relatorios',),
    'main.sq_subpartes_cadastro_modelos': ('main.sq_subpartes_cadastro', 'main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_estoque', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar', 'main.sq_subpartes_subcomponentes'),
    'main.sq_subpartes_cadastro_pecas': ('main.sq_subpartes_cadastro', 'main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_estoque', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar', 'main.sq_subpartes_subcomponentes'),
    'main.sq_subpartes_cadastro_versoes': ('main.sq_subpartes_cadastro', 'main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_estoque', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar', 'main.sq_subpartes_subcomponentes'),
    'main.sq_subpartes_controle_bqrs_data': ('main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_cadastro', 'main.sq_subpartes_estoque', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar', 'main.sq_subpartes_subcomponentes'),
    'main.sq_subpartes_controle_bqrs_detail': ('main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_cadastro', 'main.sq_subpartes_estoque', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar', 'main.sq_subpartes_subcomponentes'),
    'main.sq_subpartes_controle_bqrs_evidence_file': ('main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_cadastro', 'main.sq_subpartes_estoque', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar', 'main.sq_subpartes_subcomponentes'),
    'main.sq_subpartes_controle_bqrs_exportar': ('main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_cadastro', 'main.sq_subpartes_estoque', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar', 'main.sq_subpartes_subcomponentes'),
    'main.sq_subpartes_estoque_data': ('main.sq_subpartes_estoque', 'main.sq_subpartes_cadastro', 'main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar', 'main.sq_subpartes_subcomponentes'),
    'main.sq_subpartes_foto': ('main.sq_subpartes_cadastro', 'main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_estoque', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar', 'main.sq_subpartes_subcomponentes'),
    'main.sq_subpartes_movimentacoes_estoque_data': ('main.sq_subpartes_cadastro', 'main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_estoque', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar', 'main.sq_subpartes_subcomponentes'),
    'main.sq_subpartes_movimentacoes_subpartes': ('main.sq_subpartes_cadastro', 'main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_estoque', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar', 'main.sq_subpartes_subcomponentes'),
    'main.sq_subpartes_subcomponentes_data': ('main.sq_subpartes_cadastro', 'main.sq_subpartes_subcomponentes', 'main.sq_subpartes_controle_bqrs', 'main.sq_subpartes_estoque', 'main.sq_subpartes_pedidos', 'main.sq_subpartes_sc_entradas', 'main.sq_subpartes_sc_gestao', 'main.sq_subpartes_sc_historico', 'main.sq_subpartes_sc_saida', 'main.sq_subpartes_solicitar'),
    'main.testes_dev_acompanhamento_maritimo_track': ('main.testes_dev_acompanhamento_maritimo', 'main.testes_dev_apis'),
    'main.testes_dev_mapa_caoa_list': ('main.testes_dev_mapa_caoa',),
    'main.usuarios_api_online': ('main.usuarios_status',),
}
LOGGED_IN_READ_ENDPOINTS = {  # leitura liberada a qualquer usuário logado, com motivo
    'main.api_job_process_availability': 'catálogo de disponibilidade carregado pelo base.html em toda tela',
    'main.aviso_maintenance': 'aviso de manutenção',
    'main.banco_dados_index': 'hub do sistema; cards já filtrados pelo menu',
    'main.dashboards_index': 'hub do sistema; cards já filtrados pelo menu',
    'main.fqe_index': 'hub do sistema; cards já filtrados pelo menu',
    'main.nacionais_index': 'hub do sistema; cards já filtrados pelo menu',
    'main.sq_galpao_coleta_multi': 'redireciona para página que já exige permissão',
    'main.sq_galpao_coleta_unica': 'redireciona para página que já exige permissão',
    'main.sq_galpao_enderecamento_multiplo': 'redireciona para página que já exige permissão',
    'main.sq_galpao_enderecamento_reenderecar_multiplo': 'redireciona para página que já exige permissão',
    'main.sq_galpao_enderecamento_reenderecar_unico': 'redireciona para página que já exige permissão',
    'main.sq_galpao_enderecamento_unico': 'redireciona para página que já exige permissão',
    'main.sq_galpao_entradas_cancelar': 'redireciona para página que já exige permissão',
    'main.sq_galpao_entradas_criar_id': 'redireciona para página que já exige permissão',
    'main.sq_galpao_entradas_entrada_peca': 'redireciona para página que já exige permissão',
    'main.sq_galpao_entradas_registros': 'redireciona para página que já exige permissão',
    'main.sq_galpao_saidas_registrar': 'redireciona para página que já exige permissão',
    'main.sq_galpao_saidas_ver': 'redireciona para página que já exige permissão',
    'main.sq_insumos_cadastro_item': 'redireciona para página que já exige permissão',
    'main.sq_insumos_entrada_saida': 'redireciona para página que já exige permissão',
    'main.sq_insumos_estoque_armarios': 'redireciona para página que já exige permissão',
    'main.sq_subpartes_index': 'hub do sistema; cards já filtrados pelo menu',
    'main.sq_subpartes_movimentacoes': 'rota legada: redireciona para as abas SC, que já exigem permissão',
    'main.usuarios_index': 'hub do sistema; cards já filtrados pelo menu',
}
for _endpoint, _pages in _READ_ROUTE_PAGES.items():
    _inherit_page_access(_endpoint, *_pages)

# Shared presentation metadata for system pickers (Central, NavBar and Sidebar).
# Icons live in static/img/system-icon/sistema_<abbr>.png; `icon` is the fallback.
SYSTEM_META = {
    'sqe': {'abbr': 'SQE', 'label': 'SQE', 'icon': 'bi-clipboard-check', 'description': 'Reclamações a fornecedores, galpão, sub-partes e registros'},
    'logistica': {'abbr': 'LOG', 'label': 'Logística', 'icon': 'bi-truck', 'description': 'Reclamações, listas mestras e lotes de embarque', 'stage': 'Recebimento e embarques'},
    'fqe': {'abbr': 'FQE', 'label': 'FQE', 'icon': 'bi-gear-wide-connected', 'description': 'Estoque CBU e peças importadas'},
    'banco-dados': {'abbr': 'DB', 'label': 'Banco de Dados', 'icon': 'bi-database', 'description': 'JOBs, DMS de fornecedores, dados SGQ e controle do sistema'},
    'salvage': {'abbr': 'SVG', 'label': 'Salvage', 'icon': 'bi-tools', 'description': 'Registro e destino de peças recuperadas'},
    'administrativo': {'abbr': 'ADM', 'label': 'Administrativo', 'icon': 'bi-building-gear', 'description': 'Insumos e estoque de armários'},
    'trim-shop': {'abbr': 'TRIM', 'label': 'Trim Shop', 'icon': 'bi-scissors', 'description': 'Montagem final', 'stage': 'Montagem final'},
    'auditoria': {'abbr': 'AUD', 'label': 'Auditoria', 'icon': 'bi-clipboard2-check', 'description': 'Auditoria veicular: defeitos, medições e plano de ação', 'stage': 'Auditoria final'},
    'body-shop': {'abbr': 'BODY', 'label': 'Body Shop', 'icon': 'bi-car-front-fill', 'description': 'Armação da carroceria e retrabalho', 'stage': 'Armação da carroceria'},
    'paint-shop': {'abbr': 'PAINT', 'label': 'Paint Shop', 'icon': 'bi-brush-fill', 'description': 'Pintura', 'stage': 'Pintura'},
    'usuarios': {'abbr': 'USERS', 'label': 'Usuários', 'icon': 'bi-people', 'description': 'Perfis, acessos e solicitações de senha'},
    'financeiro': {'abbr': 'FIN', 'label': 'Financeiro', 'icon': 'bi-cash-coin', 'description': 'Custos de não qualidade, scrap e dados Totvs'},
    'dashboards': {'abbr': 'DASH', 'label': 'Dashboards', 'icon': 'bi-bar-chart-line', 'description': 'Impacto manufatura, paradas de linha e KPIs SQE'},
    'testes-dev': {'abbr': 'DEV', 'label': 'Testes DEV', 'icon': 'bi-code-square', 'description': 'Protótipos e integrações em teste'},
    'nacionais': {'abbr': 'BR', 'label': 'Nacionais', 'icon': 'bi-flag', 'description': 'Job Allotment e registros de BQR nacionais (NBR)'},
    'configuracoes': {'abbr': 'CFG', 'label': 'Configurações', 'icon': 'bi-sliders', 'description': 'WhatsApp: conexão, fluxos, respostas automáticas e notificações'},
    'fai': {'abbr': 'FAI', 'label': 'FAI', 'icon': 'bi-clipboard2-data-fill', 'description': 'Área FAI'},
}

SYSTEM_GROUPS = [
    {'key': 'qualidade', 'name': 'Qualidade', 'description': 'Fornecedores, inspeção, nacionais e indicadores.', 'icon': 'bi-patch-check', 'layout': 'grid', 'modules': ['sqe', 'fqe', 'nacionais', 'salvage', 'dashboards', 'fai']},
    {'key': 'processo', 'name': 'Processo', 'description': 'Fluxo da planta, do recebimento à montagem final.', 'icon': 'bi-diagram-3', 'layout': 'flow', 'modules': ['logistica', 'body-shop', 'paint-shop', 'trim-shop', 'auditoria']},
    {'key': 'staff', 'name': 'Staff', 'description': 'Administração, finanças e usuários.', 'icon': 'bi-people', 'layout': 'list', 'modules': ['administrativo', 'financeiro', 'usuarios']},
    {'key': 'sistema', 'name': 'Sistema', 'description': 'Dados e ferramentas técnicas.', 'icon': 'bi-cpu', 'layout': 'list', 'modules': ['banco-dados', 'testes-dev', 'configuracoes']},
]


def system_meta(key: str) -> dict:
    meta = SYSTEM_META.get(key)
    if meta:
        return meta
    return {'abbr': (key or '').upper(), 'label': SYSTEM_TITLES.get(key, key), 'icon': 'bi-grid', 'description': ''}


def available_systems(nav_config: dict, is_admin: bool) -> list:
    """Systems the user can open, mirroring the /select_system rule."""
    if is_admin:
        return list(NAV_CONFIG.keys())
    return [name for name, sections in (nav_config or {}).items() if sections]

# Auditoria: rotas auxiliares herdam a permissão da página que as usa.
for _endpoint in ('main.auditoria_veiculo', 'main.auditoria_api_auditorias', 'main.auditoria_api_cadastros',
                  'main.auditoria_api_veiculo', 'main.auditoria_api_abrir_veiculo', 'main.auditoria_api_adicionar_defeito',
                  'main.auditoria_api_desativar_defeito', 'main.auditoria_api_editar_defeito', 'main.auditoria_api_fechar', 'main.auditoria_api_reabrir',
                  'main.auditoria_testes', 'main.auditoria_api_testes_resumo', 'main.auditoria_api_testes_estrutura',
                  'main.auditoria_api_testes_historico', 'main.auditoria_api_testes_gravar', 'main.auditoria_api_naked',
                  'main.auditoria_api_naked_gravar', 'main.auditoria_api_voz_status', 'main.auditoria_api_voz_transcrever',
                  'main.auditoria_api_traducao_status', 'main.auditoria_api_traduzir', 'main.auditoria_api_traducao_atualizar',
                  'main.auditoria_api_responsaveis', 'main.auditoria_api_rascunhos_criar', 'main.auditoria_api_rascunho_texto', 'main.auditoria_api_rascunho_descartar'):
    _inherit_page_access(_endpoint, 'main.auditoria_auditorias')
for _endpoint in ('main.auditoria_api_acoes', 'main.auditoria_api_acao', 'main.auditoria_api_acao_atualizar',
                  'main.auditoria_api_acao_comentar', 'main.auditoria_api_acao_anexar', 'main.auditoria_api_acao_remover_anexo'):
    _inherit_page_access(_endpoint, 'main.auditoria_acoes')

WRITE_DECIDED_BY_ROUTE = frozenset({'main.auditoria_api_acao_atualizar', 'main.auditoria_api_acao_comentar',
                                    'main.auditoria_api_acao_anexar', 'main.auditoria_api_acao_remover_anexo'})
_inherit_page_access('main.auditoria_api_analises', 'main.auditoria_analises')
_inherit_page_access('main.auditoria_api_inicio', 'main.auditoria_index')
_inherit_page_access('main.auditoria_relatorio', 'main.auditoria_auditorias')
for _endpoint in ('main.auditoria_api_cadastros_admin', 'main.auditoria_api_cadastros_admin_gravar'):
    _inherit_page_access(_endpoint, 'main.auditoria_cadastros')

# Configurações (WhatsApp): páginas e APIs somente administrador.
_CONFIGURACOES_PAGINAS = ('main.configuracoes_whatsapp_conexao', 'main.configuracoes_whatsapp_fluxos',
                          'main.configuracoes_whatsapp_respostas', 'main.configuracoes_whatsapp_notificacoes')
for _endpoint in _CONFIGURACOES_PAGINAS:
    _inherit_page_access(_endpoint, _endpoint, admin_only=True)
for _endpoint in ('main.configuracoes_api_wa_status', 'main.configuracoes_api_wa_acao', 'main.configuracoes_api_wa_teste',
                  'main.configuracoes_api_wa_fluxos', 'main.configuracoes_api_wa_fluxos_salvar',
                  'main.configuracoes_api_wa_fluxos_excluir', 'main.configuracoes_api_wa_config',
                  'main.configuracoes_api_wa_config_salvar', 'main.configuracoes_api_wa_notificacoes',
                  'main.configuracoes_api_wa_notificacoes_salvar', 'main.configuracoes_api_wa_telefone',
                  'main.configuracoes_api_wa_mensagens', 'main.configuracoes_api_wa_execucoes'):
    _inherit_page_access(_endpoint, *_CONFIGURACOES_PAGINAS, admin_only=True)

_inherit_page_access('main.auditoria_arquivo', 'main.auditoria_auditorias', 'main.auditoria_acoes')
