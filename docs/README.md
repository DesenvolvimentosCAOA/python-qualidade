# Documentação do QAPP

## Para quem opera o servidor

| Documento | Conteúdo |
|---|---|
| [instalacao_e_ambientes.md](instalacao_e_ambientes.md) | Pré-requisitos, instalação (online e offline), ambientes, portas, **todas as variáveis de ambiente**, pastas de dados |
| [certificado_https.md](certificado_https.md) | Como o HTTPS funciona, certificado autoassinado, certificado da TI, instalar nos PCs, renovar, IIS/ARR |
| [servico_windows.md](servico_windows.md) | Serviço `QAPP` (NSSM), monitor, logs, saúde (`/health`), tarefas agendadas |
| [backup_e_restauracao.md](backup_e_restauracao.md) | Backup verificado, retenção, segunda cópia, restauração e homologação isolada |
| [deploy_e_release.md](deploy_e_release.md) | Pacote de código (release), implantação com retorno automático |
| [manutencao.md](manutencao.md) | Rotina, checklists, scripts utilitários e solução de problemas |
| [seguranca_e_autenticacao.md](seguranca_e_autenticacao.md) | Login, senhas, sessão, SECRET_KEY, CSRF, cabeçalhos, auditoria, e-mail de recuperação, API de BI |
| [midia_e_evidencias.md](midia_e_evidencias.md) | Onde ficam fotos/vídeos, como são enviados e entregues, o que quebra se mover |

## Para quem programa

| Documento | Conteúdo |
|---|---|
| [arquitetura.md](arquitetura.md) | Camadas, fluxo de uma requisição, bancos, permissões, regras que os testes cobram |
| [desenvolvimento.md](desenvolvimento.md) | Receitas (tela nova, tabela, upload, Excel), testes, front-end, padrões |
| [modulos.md](modulos.md) | O que cada sistema/menu faz e onde está o código |
| [referencia_schema_sqlite.sql](referencia_schema_sqlite.sql) | Schema (DDL) dos bancos para a TI (réplica Oracle/SQL Server), colunas já no padrão `nome_coluna` |
| [acessos_e_notificacoes.md](acessos_e_notificacoes.md) | Matriz de acessos (global, setor+cargo, cargo, estação, usuário), regras especiais, sino |
| [design_tokens_temas.md](design_tokens_temas.md) | Temas e tokens de CSS |
| [../README_tabelas.md](../README_tabelas.md) | Tabelas de cada banco SQLite |
| [../modelo_nova_tela/LEIAME.md](../modelo_nova_tela/LEIAME.md) | Molde de tela nova |
| [../CLAUDE.md](../CLAUDE.md) | Decisões do dono do produto e regras de negócio que não podem regredir |

## Documentos de domínio

| Documento | Conteúdo |
|---|---|
| [auditoria_veicular.md](auditoria_veicular.md) | Sistema Auditoria (FAI): telas, regras, voz e tradução locais |
| [whatsapp.md](whatsapp.md) | Configurações › WhatsApp: ponte Node/Baileys, fluxos, respostas automáticas, notificações (como criar eventos), instalação offline |
| [idf_nacionais_plano.md](idf_nacionais_plano.md) | Fechamento do IDF Nacional: processo, tabelas `idf_*`, fases |
| `Apresentacao_QAPP.pptx`, `treinamento/` | Apresentação e treinamento (Sub-Partes/SQE) |
| `superpowers/specs/` | Especificação de design do formulário popover |

## Histórico

[legado/](legado/) guarda a documentação anterior sem alteração (etapa 1 de operação, modulação, migrações já
feitas, roteiros). Serve para entender decisões passadas; **não siga os passos de lá sem conferir o código**.
Em especial: `legado/tls_iis_arr.md` foi absorvido por [certificado_https.md](certificado_https.md) e
`legado/auditoria_arquivos_windows.md` descreve scripts (`scripts/auditoria_windows/`) que **não existem** neste
repositório.

## Mapa rápido da operação

```text
Navegador ──HTTPS──▶ cheroot (IP da máquina:8000) ──▶ Flask ──▶ SQLite (dbfiles/<dominio>/app.db)
   │                                                     └────▶ arquivos (D:\Evidências, D:\Salvage, …)
   └─ opcional: IIS 443 (URL Rewrite + ARR) ──HTTP──▶ Waitress 127.0.0.1:8000   (QAPP_BEHIND_PROXY=1)

Serviço Windows "QAPP" (NSSM) ─ run.py ─ logs/ ─ /health/live, /health/ready
Backup (scripts/backup_qapp.py → D:\Backup_QAPP) ─ release/deploy (scripts/*.py|ps1)
```
