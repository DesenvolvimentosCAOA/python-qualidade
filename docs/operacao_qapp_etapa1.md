# Operacao QAPP - etapa 1

## Configuracao

Perfis em config/operations.production.json, operations.development.json e
operations.homologation.json. QAPP_ENV seleciona o perfil; FLASK_ENV continua
funcionando para preservar o servico existente. QAPP_OPERATIONS_CONFIG permite
um arquivo alternativo. Campos numericos e booleanos sao validados; arquivo
invalido gera aviso e usa defaults seguros, sem impedir a inicializacao.

Producao: Waitress, porta 8000, quatro threads, sem debugger. Homologacao:
porta 5032, somente loopback, dados restaurados isolados e bloqueio de escritas
fora da copia. Desenvolvimento nao deve apontar para bancos/evidencias reais.

Senha e permissoes nao foram alteradas. A SECRET_KEY existente foi preservada.
Migracao da chave e opt-in com QAPP_USE_ENV_SECRET=1 e QAPP_SECRET_KEY valida;
exige janela/provisionamento e testes de sessoes antes de ativar. O uso da chave
legada continua sendo uma divida de seguranca, nao uma configuracao recomendada.

Variaveis de caminhos: QAPP_SQE_EVIDENCE_DIR, QAPP_LOG_EVIDENCE_DIR,
QAPP_SUBPART_PHOTO_DIR, QAPP_SALVAGE_PHOTO_DIR e SQE_OPERATIONAL_ASSET_ROOT.
Os defaults produtivos em D: foram mantidos. Se personalizar caminhos,
atualize tambem scripts/backup_qapp_config.json.

## Logs e saude

- logs/operations.jsonl: JSON UTC, request ID, endpoint (nao URL), metodo,
  status e duracao. Excecoes incluem tipo e frames, sem mensagem/argumentos.
- Rotacao em 10 MiB, sete arquivos antigos (aproximadamente 80 MiB no total).
- Sem corpos de requisicao, query string, cookies, senhas ou tokens.
- X-QAPP-Request-ID correlaciona a resposta com o log.
- /health/live: processo responde; nao garante disponibilidade dos bancos.
- /health/ready: acesso local ao servidor, verifica leitura SQLite com mode=ro;
  nao cria bancos ausentes. Nao confia em X-Forwarded-For.
- check_qapp_health.ps1 verifica live/ready e registra falha em health.jsonl.
  Falha retorna exit code nao-zero; nao reinicia automaticamente o servico.

NSSM continua capturando stdout/stderr; o script administrativo configura sua
rotacao de tamanho quando executado com privilegios elevados.
Logs e artefatos operacionais tem ACL restrita a SYSTEM, Administradores e
CAOA\henrique.marques. Nao exponha essas pastas via HTTP/compartilhamento geral.
Nao ha notificacao externa de incidentes sem um canal configurado.

## Backup e retencao

run_qapp_backup.ps1 usa mutex global para impedir concorrencia, guarda log no
D:\Backup_QAPP\logs e falha com exit code nao-zero em erro. A tarefa Windows
usa SYSTEM e janela invisivel; servico nao e parado para backups diarios.

Retencao preparada para 14 snapshots, em modo PREVIEW por padrao. --apply e
explicito. Somente pastas com nome esperado, creator qapp-backup/v1 e status
verified podem ser removidas. O primeiro backup, anterior a esse identificador,
backups desconhecidos e pastas .partial nunca sao removidos pela retencao.
Nao ha exclusao automatica de dados existentes neste incremento.

secondary_destination no JSON ativa a segunda copia depois do backup local.
secondary_qapp_backup.py usa destino explicito, nunca sobrescreve uma pasta,
confere hashes e integridade antes de finalizar. Se falhar, preserva a copia
local e sinaliza falha da tarefa. Uma pasta no mesmo servidor NAO e off-site.
Destino externo e acesso da conta SYSTEM precisam ser fornecidos/validados.

Snapshots sao consistentes por banco; bancos e evidencias nao sao atomicos
entre si. Para uma recuperacao temporalmente estrita, execute uma copia numa
janela sem lancamentos/uploads ou implemente snapshot de volume coordenado.

## Inventario do servico

inventory_qapp_service.ps1 exporta NSSM e tarefas QAPP para instance/operations.
Essa pasta entra nos backups seguintes. Valores de ambiente podem ser secretos:
o arquivo private.json e protegido e nao deve ir para repositorio/publicacao.
A captura original tambem foi preservada em D:\Backup_QAPP\operations.
Nao restaure variaveis automaticamente sobre um servico atual sem revisar.

## Implantacao e retorno

1. Gere release com scripts/release_qapp.py. Pacote inclui codigo/UI/config,
   nunca dbfiles, instance, evidencias, ambientes virtuais ou dados de negocio.
2. Valide o manifesto com --verify. Reinstale dependencias em ambiente separado
   se requirements.txt mudou; o instalador de codigo nao faz pip install.
3. Teste em homologacao restaurada, incluindo login e fluxos prioritarios.
4. Confirme backup recente e janela curta sem novos lancamentos.
5. Use deploy_qapp_service.ps1 -Release CAMINHO -BaseUrl URL -Apply.
   Sem -Apply, somente verifica. Com -Apply, para servico, instala codigo,
   inicia e exige readiness; em falha tenta retornar o codigo anterior.
6. Journal em artifacts/operations/deployments preserva arquivos anteriores.
   Retorno recusa sobrescrever arquivo alterado depois da implantacao.
7. Verifique live/ready e login apos a troca. Nunca restaure bancos como parte
   de um retorno apenas de codigo. Migracoes irreversiveis exigem outro plano.

Arquivos removidos de um release nao sao apagados automaticamente do destino.
O primeiro incremento ja editado em C:\QAPP exige ativacao controlada e usa
o release pre-etapa1 como referencia de retorno. Releases nao substituem Git:
um repositorio remoto e revisao de alteracoes ainda devem ser organizados.

## Restauracao comprovada

restore_qapp_drill.py exige destino novo e backup verified. Recupera todos os
arquivos, compara hashes e verifica bancos; grava contagens por tabela no
restore-report.json. homologate_qapp.py sobe a copia com producao bloqueada,
testa login, acesso autenticado/desautenticado, estoque/dados, dashboard,
usuarios e Salvage. Credenciais sinteticas sao criadas somente na copia.

Em 08/10/2026: 47.051 arquivos (~21,14 GiB), 10 bancos recuperados; smoke tests
passaram. Retorno de codigo foi ensaiado nessa copia e preservou hashes dos
bancos; reinstalacao e segundo smoke test tambem passaram. Isso valida o
backup escolhido, nao equivale a testes funcionais de todas as paginas.

## Limites e fechamento

RPO proposto: ate 24 horas para backup diario. RTO deve ser definido pela
operacao; nao prometer SLA antes de ensaio no hardware de recuperacao.
Windows permanece o host, sem introduzir Docker/microservicos nesta etapa.
TLS/proxy e migracao da chave de sessao exigem provisionamento separado.
Para fechar a exigencia de copia fora do servidor, falta indicar e testar o
destino externo. Retencao destrutiva permanece desativada ate confirmacao.

## Ativacao administrativa

A sessao do agente nao tem privilegios Windows suficientes para alterar o
servico ou registrar tarefas SYSTEM. Depois dos testes, executar num
PowerShell como Administrador, na janela de implantacao:

```powershell
& C:\QAPP\scripts\complete_qapp_stage1_admin.ps1 -Manual -BackupTime '02:00'
```

O script configura rotacao NSSM, reinicia uma vez, verifica readiness/login,
compara IDs/usuarios/hashes de senha e cria backup diario e saude a cada cinco
minutos. Tarefas existentes nunca sao sobrescritas automaticamente.
Resultado em logs/stage1-activation.log. Uma solicitacao UAC automatica
cancelada nao deve executar depois; -Manual e uma nova execucao explicita.

Referencias operacionais: Flask logging
(https://flask.palletsprojects.com/en/stable/logging/), Waitress no Windows
(https://flask.palletsprojects.com/en/stable/deploying/waitress/) e triggers
Windows (https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/new-scheduledtasktrigger).
