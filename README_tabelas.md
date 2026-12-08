# Tabelas SQLite do QAPP

Inventário dos bancos em `dbfiles/<dominio>/app.db`, conferido em 08/12/2026 abrindo os arquivos **em somente leitura**.
A fonte de verdade das colunas é o código: `app/schema/schema_<dominio>.py` (criação e migração) e, para os bancos mais
antigos, `app/db_sqlite.py`. Nunca crie tabela fora de `app/schema/`. Colunas, tipos e índices: `PRAGMA table_info(<tabela>)`.

Colunas seguem o padrão `nome_coluna` (sem espaço, acento ou símbolo). As que tinham esses caracteres ("Part Number",
"Peça", "Issue No.", `status_peça`…) são renomeadas sozinhas no primeiro início do código de 08/12/2026
(`app/schema/normalizar_colunas.py`); a tela continua mostrando o nome antigo. Detalhes em
[docs/arquitetura.md](docs/arquitetura.md#nomes-de-coluna-padrão-nome_coluna).

Cada domínio é um arquivo separado: **não há chave estrangeira entre bancos**; as relações são lógicas (matrícula, BQR,
part number, ID). Os arquivos `app.db-journal` ao lado são normais (`journal_mode=PERSIST`).

| Bind | Arquivo | Módulo do schema |
|---|---|---|
| `core` | `dbfiles/core/app.db` | `schema_core`, `schema_usuarios`, `schema_chamados`, `schema_testes_dev` |
| `sqe` | `dbfiles/sqe/app.db` | `schema_sqe`, `schema_sqe_galpao`, `schema_listas` |
| `logistica` | `dbfiles/logistica/app.db` | `schema_logistica`, `schema_listas` |
| `fqe` | `dbfiles/fqe/app.db` | `schema_fqe` |
| `banco_dados` | `dbfiles/banco_dados/app.db` | `schema_banco_dados`, `schema_qualidade_fornecedor`, `schema_testes_dev` |
| `nacionais` | `dbfiles/nacionais/app.db` (ou o caminho legado, veja [docs/instalacao_e_ambientes.md](docs/instalacao_e_ambientes.md)) | `schema_nacionais` |
| `financeiro` | `dbfiles/financeiro/app.db` | `schema_financeiro` |
| `salvage` | `dbfiles/salvage/app.db` | `schema_salvage` |
| `body_shop` | `dbfiles/body_shop/app.db` | `schema_body_shop` |
| `audit_veicular` | `dbfiles/audit_veicular/app.db` | `schema_audit_veicular` (+ carga inicial `audit_veicular_dados.sql`) |
| — | `dbfiles/auditoria/audit.db` | `schema_auditoria` (trilha de auditoria; só inserção) |

## core
- **Acesso e usuários**: `users` (matrícula + hash), `usuarios` (perfil: nome, setor, cargo, estações, turno, e-mail),
  `global_acessos`, `setor_cargo_acessos`, `cargo_acessos`, `estacao_acessos`, `usuario_acessos` (matriz, com `visualizar`/`interagir`),
  `capacidades_semeadas` (regras especiais já semeadas), `usuario_notificacoes_desativadas`, `catalogo_setor`, `catalogo_cargo`, `catalogo_estacao`,
  `user_sessions`, `user_access_daily` (presença/uso), `_usuarios_meta` (marcas de migração).
- **Recuperação de senha**: `password_reset_requests`, `password_resets`.
- **Legado preservado (não apagar)**: `legado_nivel_acessos`, `legado_setor_nivel_acessos` (antigos níveis), `user`, `job_carros`.
- **Chamados**: `bd_chamados`, `bd_chamados_anexos`, `bd_chamados_historico`, `bd_chamados_leitura`.
- **Testes DEV**: `testes_dev_detection_feedback`.

## sqe
- **Reclamações**: `id_ckd`, `id_ckd_arquivo` (IDs ativos/arquivados de reposição e melhoria), `id_ckd_sequence` (legada),
  `id_subpartes`, `id_subpartes_arquivo`, `reclamacao_ids`, `reclamacoes`, `pendencias_sqe`, `relatorios_status`.
- **Listas mestras**: `bd_sqe_lm_reposicao`, `bd_sqe_lm_reposicao_arquivo`, `bd_sqe_lm_melhoria`, `bd_sqe_lm_melhoria_arquivo`.
- **Registros**: `bd_cadastro_retr_insp`, `bd_cadastros_retr_insp_arquivo`, `bd_input_retrabalho`, `bd_input_inspecao`,
  `bd_inputdados_retrabalho`, `bd_inputdados_inspecao`, `bd_atividades_amostrais`, `bd_atendimento_linha`,
  `bd_rotas_atividades_sqe`, `bd_rotas_registro_sqe`, `registros_takttime`, `bd_campanhas_reparo_inspecao` (campanhas antigas;
  preservada, a numeração `CAM-XXX-YY` continua dela).
- **Galpão**: `bd_galpao_estoque`, `bd_galpao_idmov`, `bd_galpao_saidas`.
- **Sub-partes**: `bd_subpartes`, `bd_subpartes_estoque`, `bd_subpartes_movimentacao`, `bd_subpartes_pedidos`, `bd_subpartes_exclusoes`.
- **Ativos**: `sqe_operational_assets` (IT e vídeos de reparo; guarda caminho relativo); `user` (legada).

## logistica
`id_logistica`, `id_logistica_arquivo`, `reclamacoes_logistica`, `pendencias_logistica`, `relatorios_status_logistica`,
`bd_log_lm_reposicao(_arquivo)`, `bd_log_lm_melhoria(_arquivo)`, e os lotes `bd_log_lotescaoa` e `bd_log_lotescaoa_{c655,c928,s202,t18,t19,t1e}`.

## fqe
`job_fqe_master`, `job_fqe_{t1e_24lphev,t18_fl4phev,m1d_cbu,avatr_cbu,c655_phev}`, `solicitacao_pecas_cbu`,
`bd_estoque_cbus`, `bd_estoque_cbus_enderecos`, `bd_estoque_cbus_movimentacoes`, `bd_fqe_campanhas`,
`bd_fqe_campanhas_vins`, `bd_fqe_campanhas_lancamentos`.

## banco_dados
- **Peças**: `Master` e `job_<marca>_<modelo>_<versão>` (Chery Tiggo 5/7/8, Changan C655/C928/S202, Hyundai HR/Tucson), `job_chery_nc`,
  `job_changan_nc`, `job_hyundai_nc`, `job_nc_chery`, `job_nc_changan`, `pecas_caoa`, `_job_model_meta`, `_job_process_control`,
  `_job_process_scope`. Todas as `job_*` compartilham o mesmo formato (`seq, data_it, predio, aps, titulo_op, part_number, part_name_eng,
  part_name, versao, estacao, lado, grupo_envio, range, qtd_carro, imagem_url, grau_peca`). `job_nc_*` = peças **não cadastradas** no JOB oficial.
- **Impacto Manufatura**: `BD_Impacto_Master`, `BD_Impacto_Master_Map`, `BD_Impacto_{Body,Paint,FA,FAI,PDI}`, `bd_impacto_paradas_linha`.
- **DMS/fornecedor**: `audit_idms_chery`, `audit_idms_changan`.
- **Presentes também aqui** (cópia/legado do mesmo formato do SQE): `id_ckd`, `id_ckd_arquivo`, `id_ckd_sequence`, `pendencias_sqe`,
  `relatorios_status`, `bd_sqe_lm_reposicao(_arquivo)`. Confira qual banco a tela usa antes de consultar.
- **Sistema**: `controle_sistema_paginas`, `bd_testes_dev_mapa_elementos`, `bd_testes_dev_mapa_meta`, `bd_testes_dev_ppm_marca`, `bd_testes_dev_ppm_producao`.
- ⚠ Existe `backup_impacto_master_before_dedupe_20260928_063312.db` (≈ 220 MB) na mesma pasta: sobra de uma deduplicação; entra
  nos backups. Avalie movê-lo para fora de `dbfiles/` depois de confirmar com o responsável.

## nacionais
`job_nacionais` (Job Allotment), `bd_triagem_nacional`, `bd_nacionais_rnc_aq`, `bd_nacionais_rnc_aq_registro`, e o fechamento IDF
(prefixo `idf_`): `idf_fornecedor`, `idf_fornecedor_alias`, `idf_fornecedor_cert`, `idf_bom_versao`, `idf_bom_item`, `idf_bom_qtd`,
`idf_producao_vin`, `idf_import_lote`, `idf_rnc_registro`, `idf_rnc_frequencia`, `idf_fechamento`, `idf_fechamento_versao`,
`idf_fechamento_item`, `idf_fechamento_ajuste`, `idf_fechamento_evento` ([docs/idf_nacionais_plano.md](docs/idf_nacionais_plano.md)).

## financeiro
`bd_pecas_sb1` (IPI), `bd_pecas_sb9` (preço), `financeiro_cotacao_dolar`, `financeiro_custos_padrao`, `financeiro_custom_clearance_costs`,
`financeiro_scrap_items`, `financeiro_scrap_settings`, `financeiro_line_stop_monthly_inputs`.

## salvage
`bd_svg_registros`, `bd_svg_arquivo`, `bd_svg_sequence`, `bd_svg_reusable_ids` (IDs liberados para reuso), `reclamacoes_salvage`.
Nomes legados de coluna `part_numer` e `Part_name` devem ser preservados; `status_peça` virou `status_peca` (08/12/2026).

## body_shop
`bd_body_retrabalho`.

## audit_veicular (Auditoria / FAI)
`veiculo`, `auditoria`, `defeito`, `defeito_tipo`, `rascunho_defeito`, `acao`, `acao_evento`, `medicao`, `sessao_medicao`, `ponto_medicao`,
`ponto_posicao`, `caracteristica`, `especificacao`, `naked_test`, `peca_catalogo`, `modelo`, `cor`, `departamento`, `parametro`, `meta_anual`,
`historico_alteracao`, `traducao_cache` ([docs/auditoria_veicular.md](docs/auditoria_veicular.md)).

## auditoria (`audit.db`)
`audit_eventos` — quem, o quê e quando (sem corpo de requisição, senha, cookie ou token). Sem rota de edição ou exclusão.

## Como consultar sem risco
```powershell
.\.venv\Scripts\python.exe -I -c "import sqlite3,pathlib; p=pathlib.Path(r'dbfiles\sqe\app.db').resolve(); c=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True); print(c.execute('select count(*) from id_ckd').fetchone())"
```
Nunca use `create_app()` nem `run.py` só para inspecionar dados reais (eles criam/alteram tabelas).
