# Módulos do QAPP

Mapa do que cada sistema faz, na ordem do seletor de sistemas (`SYSTEM_GROUPS` em `app/nav.py`). O menu de cada sistema
vem de `NAV_CONFIG`; o que a pessoa vê depende da matriz de acessos ([acessos_e_notificacoes.md](acessos_e_notificacoes.md)).
Rotas em `app/routes/<pasta>/`, regras em `app/services/<pasta>/`, telas em `templates/<pasta>/`.

## Grupo Qualidade

### SQE — Supplier Quality Engineering (`sqe`)
| Menu | Páginas |
|---|---|
| Reclamações | Por ID (emitir BQR, evidências), Report Diário, Reclamações Enviadas, Pendências, Cancelamento |
| Consultas | Peças |
| Administrativo | Lista Mestra Reposição / Melhoria, Registros, Relatórios |
| Atividades Operacionais | Instruções de Trabalho (IT e vídeos de reparo; PDF via LibreOffice) |
| Galpão | Estoque, Coleta, Etiquetas (modelo `EtiquetaG6.xlsm`), Entradas, Endereçamento, Saídas |
| Sub-Partes | Cadastro, Controle de BQRs, Subcomponentes, SC Entradas/Saída/Histórico/Gestão, Estoque, Solicitar, Pedidos |
| Registros | Retrabalho, Inspeção, Lançamento, Cadastro de Atividades e Rotas, Histórico de Rotas, Amostrais (+Registros), Histórico de Atendimento à Linha |

### FQE — Field Quality Engineering (`fqe`)
Estoque CBU (entrada, saída, movimentação e reendereçamento), Importados (consulta de peças, Job CBUs, solicitação de
peças, solicitações realizadas, controle de pedidos), Campanhas (cadastrar, lançar dados por VIN, histórico).

### Nacionais (`nacionais`)
Job Allotment Nacional (base de peças/fornecedores), Controle (Registros de BQR), Fechamento IDF (Bases IDF e
Pré-fechamento) — veja [idf_nacionais_plano.md](idf_nacionais_plano.md).

### Salvage (`salvage`)
Registros: Gerar ID (`SVG-XXXX_YY`, fotos de etiqueta e peça), Validação, Histórico, Cancelar ID. Independente dos BQRs do SQE.

### Dashboards (`dashboards`)
KPI's (Impacto Manufatura, Parada de Linha) e SQE (Acompanhamento de Colaboradores, Estoque, Controle de Atividades,
Controle de Melhorias, Acompanhamento de Relatórios, Amostrais KPIs).

### FAI (`fai`)
Início do sistema FAI (a auditoria veicular detalhada está no sistema **Auditoria**).

## Grupo Processo

### Logística (`logistica`)
Reclamações (Por ID, Relatórios Enviados, Pendências, Cancelamento), Administrativo (Listas Mestras, Registros,
Relatórios) e Embarques (Lotes, Cadastro de Lotes). Espelho do fluxo SQE com banco e pastas próprios.

### Body Shop / Paint Shop / Trim Shop (`body-shop`, `paint-shop`, `trim-shop`)
Body Shop: retrabalho em linha e cadastro de retrabalho. Paint e Trim: página inicial (em construção).

### Auditoria (`auditoria`)
Auditoria veicular (FAI): Auditorias (veículos, pontos, defeitos com foto, fechamento), Plano de Ação, Análises, Cadastros.
Voz e tradução locais. Detalhe: [auditoria_veicular.md](auditoria_veicular.md).

## Grupo Staff

### Administrativo (`administrativo`)
Insumos: estoque (armários), cadastro de item, entrada/saída.

### Financeiro (`financeiro`)
Custos de Não Qualidade (Retrabalho e Inspeção, Custom Clearance, Scrap, Parada de Linha — sempre por marca, em USD com
cotação manual datada) e Dados Totvs (`bd_pecas_sb1/sb9`).

### Usuários (`usuarios`)
Conta: Perfil (senha, notificações), Status (quem está online), Chamados. Gestão: Cadastrar Usuário, **Acessos**, Catálogo
(setores/cargos/estações), Solicitações de Senha, Auditoria (trilha), Gestão de Chamados.

## Grupo Sistema

### Banco de Dados (`banco-dados`)
Peças: Tabelas por marca/modelo/versão, Job Carros e Master (consolidação; editar no Master sincroniza os `job_*`),
Cadastro NC. Banco: Registro_Geral (linhas de qualquer banco, só administrador) e DMS Fornecedores. Impacto Manufatura:
Dados SGQ e Paradas de Linha. Sistema: **Controle-Sistema** (marcar páginas em manutenção/quebradas/proibidas).

### Testes (DEV) (`testes-dev`)
Protótipos: Motor de Detecção, KPI de Previsão, Índice de Fornecedor e PPM Internacionais, Lotes no Mar (rastreio marítimo,
VesselFinder), Mapa CAOA Montadora, API's. Também ativo em produção.

## Transversais

| Recurso | Onde |
|---|---|
| Login, logout, recuperação de senha | `app/routes/auth.py`, `app/services/auth.py` |
| Seletor de sistemas, perfil, presença | `app/routes/__init__.py`, `app/routes/system.py` |
| Sino de notificações | `app/services/notificacoes.py`, `app/routes/notificacoes.py` |
| API de BI (Power BI) | `app/routes/api/bi.py` ([seguranca_e_autenticacao.md](seguranca_e_autenticacao.md)) |
| Mídia e evidências | [midia_e_evidencias.md](midia_e_evidencias.md) |
| Tradução de relatórios (MyMemory) | `app/report_translation.py` |

## Fluxo importante: Master → Job do veículo

No Banco de Dados, editar uma peça no **Master** (pela tela ou pela API) sincroniza os registros correspondentes nas tabelas
`job_*` do veículo.
