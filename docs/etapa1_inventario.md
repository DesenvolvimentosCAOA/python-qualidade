# Etapa 1: inventario inicial - 08/10/2026

- Aplicacao: C:\QAPP; Flask, Waitress; dependencias em requirements.txt.
- Servico QAPP: em execucao, conta LocalSystem, wrapper NSSM em
  C:\nssm\win64\nssm.exe. Nenhuma alteracao no servico neste incremento.
- Bancos: dbfiles por dominio e instance\data.db; backup descobre SQLite
  pelo cabecalho e nao importa/inicializa o aplicativo.
- Dados externos: D:\Evidencias (nome real com acento), D:\Cadastros,
  D:\Arquivo e D:\Salvage. Caminhos exatos no backup_qapp_config.json.
- Destino local solicitado: D:\Backup_QAPP; aproximadamente 1,93 TB livres
  no inicio da operacao. Conta de backup tem acesso a essa pasta.
- Variaveis de caminhos personalizadas SQE_OPERATIONAL_ASSET_ROOT e
  QAPP_SALVAGE_PHOTO_DIR nao encontradas nos escopos Process/User/Machine.
  Overrides internos do NSSM ainda precisam ser inventariados separadamente,
  sem expor eventuais segredos em logs ou documentacao.

## Status dos incrementos

1. Inventario NSSM/tarefas exportado para pastas operacionais protegidas.
2. Backup diario 02:00 e saude a cada cinco minutos preparados; tarefas ainda
   nao registradas por falta de privilegio administrativo. Retencao de 14
   snapshots testada em PREVIEW, sem exclusao automatica. Destino externo pendente.
3. Restauracao completa, conferencia de arquivos/bancos e smoke tests concluidos.
4. Perfis production/development/homologation e validacao implementados.
5. Logs estruturados com redacao, rotacao e live/ready funcionando em homologacao;
   ativacao no servico produtivo pendente.
6. Releases versionados; retorno/reinstalacao ensaiados na copia restaurada,
   com hashes dos bancos preservados.

O backup verifica integridade, mas nao cria um snapshot simultaneo de todos
os bancos e evidencias. Uma janela sem gravacoes e necessaria para o ensaio
de restauracao temporalmente consistente.

## Resultado do primeiro backup

- Pasta: D:\Backup_QAPP\QAPP_20261008T101826_875441Z.
- Execucao em 08/10/2026, 07:18 a 07:42 (America/Sao_Paulo).
- Manifesto com status verified: 47.051 arquivos, aproximadamente 21,14 GiB,
  incluindo 10 arquivos SQLite validos. Arquivos de bancos vazios tambem
  foram preservados como arquivos comuns.
- Conferencia SHA-256 de todos os arquivos e integrity_check dos snapshots.
- Quatro testes automatizados passaram: recuperacao de dados/deteccao de
  corrupcao, rejeicao de fontes invalidas, banco WAL ativo e falha de copia.
- Snapshot SQE consultado separadamente: 32 tabelas, integridade ok.
- Servico QAPP permaneceu Running; nao houve reinicializacao ou mudanca
  de autenticacao. Fontes originais nao foram alteradas.
- Ensaio completo de restauracao da aplicacao concluido no incremento seguinte.

## Validacao final e impedimentos

- 77 testes passaram, incluindo autenticacao, permissao, evidencias, Salvage,
  backups, copia secundaria, logs/saude, retencao e retorno de codigo.
- Copia em artifacts/operations/homologation_20261008: 47.051 arquivos e 10
  bancos restaurados/conferidos. Smoke test passou antes e depois do retorno
  de codigo e novamente com o release final.
- Login renderizado no navegador, sem erros no console; live/ready HTTP OK.
- Homologacao local: http://127.0.0.1:5032/login; processo de teste 15604.
- Release anterior: release_20261008T104929_867042Z.
- Release implementado: release_20261008T111925_691809Z.
- Windows negou OpenService ao configurar NSSM. Nenhuma reinicializacao,
  alteracao NSSM ou tarefa produtiva foi realizada. Solicitacao UAC cancelada.
- Servico QAPP original continua Running. A etapa NAO esta 100% concluida:
  ativacao administrativa e segunda copia externa continuam pendentes.
- Executar complete_qapp_stage1_admin.ps1 -Manual em PowerShell Administrador,
  numa janela aprovada. A solicitacao automatica tardia esta bloqueada por flag.
- Manual completo: docs/operacao_qapp_etapa1.md.
