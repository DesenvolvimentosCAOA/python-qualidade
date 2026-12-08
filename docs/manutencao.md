# Manutenção e solução de problemas

Runbook do dia a dia. Os detalhes estão nos documentos citados.

## 1. Rotina

| Quando | O quê | Como |
|---|---|---|
| Todo dia | Serviço no ar | `Get-Service QAPP`; `https://NOME:8000/login` abre; monitor sem alertas ([servico_windows.md](servico_windows.md)) |
| Todo dia | Erros | `Select-String logs\operations.jsonl -Pattern '"status": 5'` e `request_exception` |
| Todo dia | Saúde | `logs\health.jsonl` (se a tarefa existir): só `ready: true` |
| Semana | Espaço em `D:` e tamanho de `dbfiles\` | `Get-PSDrive D`; bancos grandes: `banco_dados` (~230 MB) e `sqe` |
| Semana | Backup | Hoje **bloqueado**: faça cópia manual ([backup_e_restauracao.md](backup_e_restauracao.md)) |
| Mês | Quem tem acesso | Usuários › Acessos, estações `ADMINISTRADOR`; revisar usuários inativos |
| Mês | Validade do certificado | [certificado_https.md](certificado_https.md) (825 dias; renovar com 60 dias) |
| Mês | Trilha de auditoria | Usuários › Auditoria: acessos negados e logins com falha em excesso |
| Trimestre | Ensaio de restauração | Restaurar + homologar em pasta nova |
| A cada atualização | Release com retorno | [deploy_e_release.md](deploy_e_release.md) |

## 2. Procedimentos frequentes

| Tarefa | Como |
|---|---|
| Reiniciar o QAPP | `Restart-Service QAPP` (janela combinada) |
| Novo usuário | Usuários › Cadastrar Usuário (e-mail obrigatório); estações e cargo definem o acesso |
| Redefinir senha | Usuários › Solicitações de Senha › Gerar link (e-mail) ou senha temporária |
| Dar/tirar acesso a uma tela | Usuários › Acessos (aba global, setor+cargo, cargo, estação ou individual) |
| Novo setor/cargo/estação | Usuários › Catálogo (só administrador) |
| Tirar uma tela do ar | Banco de Dados › Controle-Sistema (manutenção/quebrada/proibida) |
| Trocar o certificado | [certificado_https.md](certificado_https.md) (reinício do serviço) |
| Mudar porta/threads/limite de upload | `config\operations.production.json` + reinício |
| Mudar variável de ambiente do serviço | `AppEnvironmentExtra` (preservando as outras) + reinício |
| Trocar pasta de mídia | variável `QAPP_*_DIR`/`QAPP_DATA_DIR` **+ `scripts\backup_qapp_config.json`** + copiar a árvore |
| Atualizar dependências | Wheelhouse, testes em ambiente isolado e release ([instalacao_e_ambientes.md](instalacao_e_ambientes.md)) |
| Trocar ícone de sistema | `static\img\system-icon\sistema_<SIGLA>.png` + `scripts\build_system_icon_thumbs.py` |
| Desligar a trilha de auditoria (emergência) | `QAPP_AUDIT=0` no serviço |
| Migrar a SECRET_KEY | [seguranca_e_autenticacao.md](seguranca_e_autenticacao.md#2-sessão-e-secret_key) |

## 3. Diagnóstico

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Ninguém acessa; serviço `Stopped` | Queda/erro na subida | `logs\service_stderr.log`; `logs\operations.jsonl`; execute `run.py` manualmente numa janela para ver o erro; corrija e `Start-Service QAPP` |
| Sobe em `https://…:5000` em vez de 8000 | Faltou `QAPP_ENV=production` no serviço | Corrija `AppEnvironmentExtra` e reinicie |
| Mudei `QAPP_PORT` no serviço e nada mudou | A porta vem do JSON do perfil | `config\operations.production.json` |
| Alerta de certificado | `.crt` não instalado/regerado | [certificado_https.md](certificado_https.md) |
| Falha ao iniciar: `cryptography`/`cheroot` | `.venv` incompleto | `pip install -r requirements.txt` ou wheelhouse |
| Tela sem estilo/ícones | Arquivos de `static\vendor` ausentes ou cache | Conferir `static\vendor`; Ctrl+F5 |
| `database is locked` / lentidão em horário de pico | Escritas concorrentes no SQLite (um arquivo por domínio) | Checar `duration_ms` no log; evitar importações grandes em pico; ver se há backup/antivírus lendo `dbfiles` |
| Todos recebem 429 no login | `QAPP_BEHIND_PROXY` sem proxy real, ou proxy sem `ProxyFix` | Veja IIS em [certificado_https.md](certificado_https.md); reiniciar zera o contador |
| 403 `Origem da requisição não permitida` | Acesso por um nome/IP diferente (ou proxy) | Acessar pelo nome oficial; adicionar o host em `QAPP_TRUSTED_ORIGINS` |
| 413 ao enviar vídeo | Acima de `QAPP_MAX_UPLOAD_MB` (ou do IIS) | Reduzir o vídeo ou subir o limite nos dois lados |
| `Unexpected token '<'` no front | Backend devolveu HTML (redirect de sessão, erro 500, 403) a um `fetch` | Ver `operations.jsonl` pelo `X-QAPP-Request-ID`; logar de novo |
| Foto/vídeo não aparece (404) | Pasta de mídia ausente, BQR renumerado, `D:` fora do ar | [midia_e_evidencias.md](midia_e_evidencias.md) |
| Vídeo sem compressão | FFmpeg ausente | Conferir `imageio-ffmpeg` ou `FFMPEG_BINARY` |
| Instrução de Trabalho sem PDF | LibreOffice ausente | Instalar ou `LIBREOFFICE_PATH` |
| Microfone da Auditoria bloqueado | Página sem HTTPS confiável | [certificado_https.md](certificado_https.md) |
| Auditoria não transcreve/traduz | Modelos locais não instalados | `scripts\instalar_voz_audit.py`, `scripts\instalar_traducao_audit.py` |
| E-mail de recuperação não sai | `config\email.private.json` ausente/errado; porta 587 bloqueada | [seguranca_e_autenticacao.md](seguranca_e_autenticacao.md) |
| `/health/ready` 403/503 | 403: chamado de outra máquina; 503: algum banco não abre | Chamar do servidor; `logs\operations.jsonl`; permissões em `dbfiles` |
| BQR repetido após restauração | Numeração = menor livre | [backup_e_restauracao.md](backup_e_restauracao.md) |
| Aviso `legacy_secret_preserved` no log | Chave de sessão legada em uso | Conhecido; plano de migração em [seguranca_e_autenticacao.md](seguranca_e_autenticacao.md) |
| Servidor sem `D:` | Padrões apontam para `D:\` | `QAPP_DATA_DIR`, e atualizar backup |
| API de BI aberta | `QAPP_BI_TOKEN` não definido | Definir o token e reiniciar |

## 4. Arquivos que merecem atenção

| Arquivo | Por quê |
|---|---|
| `config\email.private.json` | Contém senha de e-mail em texto; ACL restrita; vai nos backups (não nos releases) |
| `instance\certs\*.key` | Chave privada do HTTPS; nunca copiar para fora |
| `instance\operations\service-inventory*.private.json` | Pode ter segredos do serviço |
| `dbfiles\banco_dados\backup_impacto_master_before_dedupe_*.db` | Banco de ~220 MB deixado por uma deduplicação; pesa nos backups |
| `instance\certs\qapp-<ip>.*` | Sobras de certificados antigos (não usados) |
| `logs\out.log`, `err.log` | Saídas antigas de execução manual |
| `.git` | Existe com mudanças não confirmadas; confira `git status` antes de presumir versionamento |

## 5. Situação operacional (08/12/2026) — revalidar antes de afirmar

- Backup automático **bloqueado** desde 27/11/2026.
- Chave de sessão **legada** em uso (opt-in para trocar).
- Segunda cópia de backup **fora do servidor**: não configurada.
- Tarefa de saúde: se testar `127.0.0.1:8000` enquanto o serviço escuta no IP da rede, falha sempre; use o IP/nome do servidor.
- `config\operations.production.json` define `QAPP_DATA_DIR = D:\`.

## 6. Onde está cada coisa quando algo quebra

```text
Sobe? ........ run.py → app/__init__.py → app/schema (init_all) → logs/operations.jsonl
HTTPS? ....... app/services/https_local.py → instance/certs
Quem acessa? . app/access_control.py + app/nav.py (ENDPOINT_ACCESS) + Usuários › Acessos
Dado? ........ app/db_sqlite.py (_BINDS) → dbfiles/<dominio>/app.db → app/schema/schema_<dominio>.py
Mídia? ....... app/paths.py → D:\Evidências … → app/evidence_media.py
Log? ......... logs/operations.jsonl (técnico) e dbfiles/auditoria/audit.db (quem/o quê)
```

## 7. GitHub e migração para outro servidor

- O `.gitignore` deixa **fora** do GitHub: `dbfiles/`, `instance/`, `logs/`, `artifacts/`, `.venv`, `node_modules`, `wheelhouse`,
  `__pycache__`, bancos (`*.db*`), segredos e certificados (`*.private.json`, `*.key`, `*.pem`, `*.pfx`, `*.crt`), `.env*` e backups.
- Fica **dentro**: código (`app/`, `run.py`), `templates/`, `static/` (inclui `static/vendor` e `static/audit3d`), `assets/` (modelos de planilha),
  `config/operations.*.json` e `config/email.exemplo.json`, `deploy/`, `scripts/`, `requirements.txt`, `package*.json`, `docs/`, `tests/`.
- **Para migrar para um servidor novo**: clone o repositório; crie o `.venv` e instale (`requirements.txt` ou wheelhouse regenerado);
  copie **por backup verificado** `dbfiles/`, as pastas de mídia (`D:\Evidências`, `D:\Salvage`, `D:\Cadastros`, `D:\Arquivo`) e `instance/`
  (fotos e modelos da Auditoria); crie `config/email.private.json` a partir do exemplo; o certificado HTTPS é gerado no primeiro início;
  recrie o serviço (`scripts/recreate_qapp_service.ps1`). Sem os bancos, o app sobe com schema vazio.
