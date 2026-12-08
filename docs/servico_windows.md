# Serviço Windows, logs, monitor e saúde

## 1. O serviço `QAPP` (NSSM)

Em produção o QAPP roda como serviço Windows `QAPP`, criado pelo NSSM, executando
`C:\QAPP\.venv\Scripts\python.exe C:\QAPP\run.py`, com início automático e reinício em caso de queda (5 s).
Conta padrão: `LocalSystem` (veja o item 1.3).

### 1.1 Criar ou recriar o serviço

PowerShell **como Administrador**, no servidor:

```powershell
cd C:\QAPP
.\scripts\recreate_qapp_service.ps1 -NssmExe C:\nssm\win64\nssm.exe
# já existe? o script para sem mexer; use -Replace para recriar
.\scripts\recreate_qapp_service.ps1 -Replace
```

O script confere o `.venv` (`flask, waitress, cheroot, cryptography`), cria `logs\`, instala o serviço e configura:

| Item | Valor |
|---|---|
| Diretório de trabalho | raiz do projeto |
| Início | `SERVICE_AUTO_START`; `AppExit Default Restart`; `AppRestartDelay 5000` |
| stdout/stderr | `logs\service_stdout.log`, `logs\service_stderr.log` (rotação online a cada 10 MiB) |
| Ambiente (`AppEnvironmentExtra`) | `QAPP_ENV=production`, `QAPP_PORT=<porta>` (**ignorada pelo app**: a porta vem de `config/operations.production.json`), `QAPP_SERVER_MONITOR=0` |

`QAPP_ENV=production` é obrigatório: sem ele o app sobe em desenvolvimento (porta 5000). `QAPP_SERVER_MONITOR=0` porque o
serviço roda na sessão 0 e não mostra janelas.

### 1.2 Comandos do dia a dia

```powershell
Get-Service QAPP
Restart-Service QAPP        # aplica código novo, certificado novo, variáveis novas
Stop-Service QAPP; Start-Service QAPP
```

**Nunca reinicie o serviço em horário de uso sem combinar:** a sessão de todos continua (a chave é fixa), mas uploads e
operações em andamento são interrompidos. O limite de tentativas de login (em memória) zera ao reiniciar.

### 1.3 Variáveis e conta do serviço

- Variáveis ficam em `HKLM:\SYSTEM\CurrentControlSet\Services\QAPP\Parameters` (`AppEnvironmentExtra`, multi-string).
  Ao acrescentar, **preserve as existentes**. Conferir sem expor segredos: `scripts\inventory_qapp_service.ps1` (grava
  o inventário em `instance\operations\service-inventory*.private.json` — **contém valores de ambiente; não publique**).
- `-RunAsUser DOMINIO\conta` (pede a senha) roda o serviço com outra conta. Ela precisa de "Fazer logon como serviço" e
  escrita em `dbfiles`, `logs`, `instance` e nas pastas de mídia.
- Caminhos de mídia fora de `D:\`: defina `QAPP_DATA_DIR` (ou as variáveis específicas) e ajuste o backup
  ([instalacao_e_ambientes.md](instalacao_e_ambientes.md)).

## 2. Logs

| Arquivo | O que tem | Rotação |
|---|---|---|
| `logs\operations.jsonl` | Uma linha JSON por requisição (`request_completed`), exceções (`request_exception`: tipo e frames, sem mensagem), avisos de configuração, violações de CSP | 10 MiB × 7 arquivos (`.1` … `.7`) |
| `logs\health.jsonl` | Resultado de cada checagem de saúde (`check_qapp_health.ps1`) | move para `.AAAAMMDDThhmmssfffZ` acima de 10 MB |
| `logs\service_stdout.log`, `service_stderr.log` | Saída do processo capturada pelo NSSM (se o serviço foi criado pelo script) | 10 MiB |
| `logs\out.log`, `logs\err.log` | Saídas antigas de execução manual | — |
| `dbfiles\auditoria\audit.db` | **Trilha de auditoria** (quem/quê/quando; tela Usuários › Auditoria) | — |

Campos de uma linha de requisição: `timestamp` (UTC), `level`, `logger`, `event`, `request_id`, `endpoint` (nome da função,
não a URL), `method`, `status`, `duration_ms`. **Não** são gravados corpo, query string, cookies, senhas, tokens nem o
texto das mensagens. A resposta traz `X-QAPP-Request-ID`: use-o para achar a linha correspondente.

Consultas úteis:
```powershell
Get-Content C:\QAPP\logs\operations.jsonl -Tail 50
Select-String -Path C:\QAPP\logs\operations.jsonl -Pattern '"status": 5'            # erros 5xx
Select-String -Path C:\QAPP\logs\operations.jsonl -Pattern 'request_exception'
Select-String -Path C:\QAPP\logs\operations.jsonl -Pattern 'configuration_warning'  # config inválida, segredo legado, etc.
```

Códigos de `configuration_warning`: `invalid_operations_config_defaults_used`, `invalid_upload_limit_default_used`,
`legacy_secret_preserved` (chave de sessão legada em uso), `invalid_optional_secret_legacy_preserved`,
`log_file_unavailable_stderr_used`.

`csp_violation_report_only`: o navegador reporta (uma vez por combinação e por processo) o que a política de segurança
alvo bloquearia. Zerar essas violações é o caminho para endurecer o CSP.

Logs e `instance\operations` devem ter ACL restrita (SYSTEM, Administradores e quem opera). Não os exponha por HTTP
nem compartilhamento geral.

## 3. Saúde

| URL | Quem acessa | Resposta |
|---|---|---|
| `GET /health/live` | qualquer origem | `{"status":"ok"}` se o processo responde (não prova que os bancos estão ok) |
| `GET /health/ready` | só loopback e IPs da própria máquina | `ok` (200) se todos os bancos abrem em leitura (`mode=ro`, não cria nada); `unavailable` (503); `forbidden` (403) se vier de fora |

Verificação manual:
```powershell
.\scripts\check_qapp_health.ps1 -BaseUrl https://NOME-DO-SERVIDOR:8000
```
Ela chama live e ready, grava em `logs\health.jsonl` e sai com código ≠ 0 se falhar. Com certificado autoassinado não
confiável, a chamada do PowerShell 5.1 falha por TLS: instale o certificado no servidor
([certificado_https.md](certificado_https.md)). **Nunca reinicia o serviço sozinha.**

> O `/health/ready` só aceita chamadas feitas **da própria máquina**; rode a checagem no servidor, e use a URL com o
> nome/IP em que o QAPP escuta (em produção direta ele **não** escuta em `127.0.0.1`).

## 4. Tarefas agendadas

Criadas pelos scripts abaixo (PowerShell Administrador), uma a uma:

| Tarefa | Script | Frequência |
|---|---|---|
| `QAPP - Backup diario` | `register_qapp_backup_task.ps1 -Time 02:00` → `run_qapp_backup.ps1` | Diária (SYSTEM, janela oculta, limite 6 h). **Hoje o backup está bloqueado** ([backup_e_restauracao.md](backup_e_restauracao.md)) |
| `QAPP - Saude do servico` | `register_qapp_health_task.ps1 -BaseUrl <url>` → `check_qapp_health.ps1` | A cada 5 min; só registra falhas |

Os scripts de registro **não sobrescrevem** tarefa existente (erro "Tarefa ja existe"); remova antes de recriar
(`Unregister-ScheduledTask`). Exportar as definições para o inventário: `inventory_qapp_service.ps1`.

## 5. Monitor de console

`scripts\server_runtime_monitor.py` abre uma janela CMD com: uso de CPU/memória/disco (`D:\`), requisições por janela de
5 min, últimos erros, saúde e idade do último backup (`--backup-dir`, padrão `D:\Backup_QAPP`). É aberto automaticamente
pelo `run.py` quando o QAPP roda em sessão interativa (e `QAPP_SERVER_MONITOR` ≠ `0`), e fecha junto com o servidor
(`--parent-pid`).

Para ver o monitor com o serviço rodando (sessão 0 não mostra janelas):
```cmd
C:\QAPP\scripts\qapp_monitor.cmd           (usa a porta de QAPP_MONITOR_PORT, padrão 8000; aceita --once, --no-color etc.)
```
Parâmetros: `--host`, `--port`, `--scheme`, `--disk`, `--interval`, `--log-dir`, `--backup-dir`, `--window`, `--no-color`, `--once`.

## 6. Eventos do Windows (investigação)

`scripts\investigar_eventos_windows.ps1` (PowerShell **Administrador**) apenas **lê** os logs do Windows (logons, RDP,
acesso a arquivos se a auditoria estiver ligada, USB, conexões de saída) num intervalo e grava CSVs e `resumo.txt` numa
pasta nova. Não liga auditoria, não limpa logs, não muda permissões. O Windows só registra acesso/cópia de arquivo se a
auditoria "Sistema de Arquivos" estiver habilitada pela TI.
