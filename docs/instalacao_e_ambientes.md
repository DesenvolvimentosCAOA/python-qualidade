# Instalação, ambientes e configuração

## 1. Pré-requisitos

- Windows (o projeto e os scripts de serviço/backup são para Windows; o monitor de console só funciona nele).
- **Python 3.14.x 64 bits** (o `requirements.txt` e o `wheelhouse/` são `cp314`/`win_amd64`).
- Disco `D:` com as pastas de dados (veja a seção 5) ou `QAPP_DATA_DIR` apontando para outro lugar.
- Opcional: Node.js (só para `npm run build`, que gera o bundle ofuscado da tela de Reclamação por ID);
  FFmpeg (já vem via `imageio-ffmpeg`); LibreOffice (visualizar Instruções de Trabalho em PDF, `LIBREOFFICE_PATH`).
- Para serviço: [NSSM](https://nssm.cc) (padrão em `C:\nssm\win64\nssm.exe`).

O servidor **não** executa Node. Tailwind, DaisyUI, Bootstrap Icons, Chart.js, Leaflet e fontes são servidos por
`static/vendor/`, então as telas funcionam sem internet no navegador.

## 2. Instalação

### 2.1 Com internet

```powershell
cd C:\QAPP
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 2.2 Sem internet (wheelhouse)

Em uma máquina com internet e Python 3.14 (os parâmetros forçam os pacotes do servidor):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\offline_deps\prepare_wheelhouse.ps1 `
  -RequirementsPath C:\QAPP\requirements.txt -OutputDir C:\QAPP\wheelhouse `
  -PythonExe python -TargetPythonVersion 3.14 -TargetPlatform win_amd64 -TargetAbi cp314
```

Copie `wheelhouse\` para o servidor e, lá:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\offline_deps\install_wheelhouse_local.ps1 `
  -RequirementsPath C:\QAPP\requirements.txt -WheelhouseDir C:\QAPP\wheelhouse `
  -PythonExe C:\QAPP\.venv\Scripts\python.exe
```

Se faltar um pacote, regenere o wheelhouse com o mesmo Python e a mesma arquitetura. As versões do
`requirements.txt` são **fixas** (iguais às do wheelhouse e dos testes); ao atualizar, rode
`prepare_wheelhouse.ps1` e a suíte de testes.

### 2.3 Recursos opcionais da Auditoria (voz e tradução locais)

Sem eles a Auditoria funciona; só não transcreve a voz nem traduz o texto digitado.

```powershell
.\.venv\Scripts\python.exe scripts\instalar_voz_audit.py        # Whisper small (~485 MB) em instance\audit_veicular_modelos\voz\small
.\.venv\Scripts\python.exe scripts\instalar_traducao_audit.py   # modelos OPUS-MT (~280 MB) em ...\traducao
```

Cada um aceita uma pasta já baixada como argumento (ou `wheelhouse\modelos\...`), confere SHA-256 e funciona
offline depois disso. O áudio nunca sai do computador. Caminhos alternativos: `QAPP_AUDIT_VOZ_DIR`,
`QAPP_AUDIT_TRADUCAO_DIR`.

## 3. Ambientes

`QAPP_ENV` (ou `FLASK_ENV`) escolhe o perfil. Valor **desconhecido** (ex.: `prod`) vira **production**;
sem nenhuma das duas variáveis o padrão do código é `development`.

| | development | homologation | production |
|---|---|---|---|
| Porta (JSON) | 5000 | 5032 | 8000 |
| Servidor | `app.run` (Flask) com recarga e depurador em `127.x` | Waitress em `127.0.0.1` (`homologate_qapp.py --serve`) | cheroot HTTPS no IP da máquina |
| Dados | **cópia ou temporários**, nunca os reais | cópia restaurada de um backup verificado | `dbfiles/` e pastas em `D:` |
| Monitor (janela CMD) | sim | — | sim, se rodar em sessão interativa; `QAPP_SERVER_MONITOR=0` no serviço |

Os perfis ficam em `config/operations.<ambiente>.json`:

```json
{ "QAPP_PORT": 8000, "QAPP_WAITRESS_THREADS": 4, "QAPP_LOG_DIR": "logs",
  "QAPP_REQUEST_LOGS": true, "QAPP_DATA_DIR": "D:\\" }
```

- Chaves aceitas: `QAPP_PORT` (1–65535), `QAPP_WAITRESS_THREADS` (1–128; também é o número de threads do cheroot),
  `QAPP_LOG_DIR`, `QAPP_REQUEST_LOGS` (bool), `QAPP_MAX_UPLOAD_MB` (1–4096, padrão **1024**), `QAPP_DATA_DIR`.
- Arquivo inválido gera aviso (`configuration_warning` em `logs/operations.jsonl`) e usam-se os padrões; não impede subir.
- `QAPP_OPERATIONS_CONFIG` aponta para um JSON alternativo.
- **A porta vem do JSON, não do ambiente.** Em produção, `QAPP_PORT` na variável do serviço é ignorada. Fora de
  produção, a variável `PORT` pode sobrescrever.
- O limite de upload tem de ser igual no IIS (`maxAllowedContentLength` em `deploy/iis/web.config`, 1 GB).

## 4. Variáveis de ambiente

Definidas no processo (ou em `AppEnvironmentExtra` do NSSM, no serviço).

### Núcleo

| Variável | Efeito |
|---|---|
| `QAPP_ENV` / `FLASK_ENV` | `development`, `homologation`, `production` |
| `QAPP_OPERATIONS_CONFIG` | JSON de perfil alternativo |
| `QAPP_INIT_DB` | `0`/`false`/`no`: sobe sem criar/migrar tabelas nem o admin (equivale a `create_app(init_db=False)`) |
| `QAPP_MAX_UPLOAD_MB` | Teto por requisição (1–4096); tem prioridade sobre o JSON |
| `QAPP_DATA_DIR` | Base das pastas de dados (padrão `D:\`); prioridade: variável > JSON do perfil > `D:\` |
| `HOST` / `PORT` | Só fora de produção |

### Rede, HTTPS e proxy

| Variável | Efeito |
|---|---|
| `QAPP_PRODUCTION_HOST` | Força o IP em que o QAPP escuta/anuncia (padrão: descoberto sozinho por `app/services/rede.py`) |
| `QAPP_NOME` | Apelido DNS que entra no certificado e é anunciado primeiro |
| `QAPP_TLS_SENHA` | Senha do `.pfx` ou da chave `.key` do certificado da TI |
| `QAPP_BEHIND_PROXY=1` | Atrás do IIS/ARR: Waitress HTTP em `127.0.0.1`, `ProxyFix` (1 salto), cookie `Secure`. **Nunca** com o servidor exposto na rede |
| `QAPP_TRUSTED_ORIGINS` | Hosts extras aceitos na checagem de origem (CSRF), `host[:porta],…` |
| `QAPP_COOKIE_SECURE` | `1`/`true` força cookie `Secure` mesmo sem proxy |
| `QAPP_PUBLIC_URL` | Força a URL usada nos links de e-mail |
| `QAPP_SERVER_MONITOR` | `0` desliga a janela do monitor (obrigatório no serviço) |
| `QAPP_MONITOR_HOST`, `QAPP_MONITOR_PORT` | Alvo do monitor (padrão: IP da máquina e a porta do app) |

### Segredos e segurança

| Variável | Efeito |
|---|---|
| `QAPP_USE_ENV_SECRET=1` + `QAPP_SECRET_KEY` | Troca a chave de sessão (≥ 32 caracteres). Sem o opt-in, vale a chave legada |
| `QAPP_BOOTSTRAP_ADMIN_PASSWORD` | Cria o admin `0000000` em banco novo (≥ 12 caracteres). Remova depois |
| `QAPP_BI_TOKEN` | Exige token na API `/api/bi/*`. **Sem ele, a API de BI não exige token** |
| `QAPP_AUDIT=0` | Desliga a trilha de auditoria (retorno rápido) |
| `QAPP_AUDIT_DB` | Caminho do `audit.db` |
| `QAPP_SMTP_USER`, `QAPP_SMTP_PASSWORD`, `QAPP_SMTP_HOST`, `QAPP_SMTP_PORT`, `QAPP_SMTP_FROM_NAME` | E-mail de recuperação de senha (têm prioridade sobre `config/email.private.json`) |

### Pastas e bancos

| Variável | Efeito |
|---|---|
| `QAPP_SQE_EVIDENCE_DIR`, `QAPP_LOG_EVIDENCE_DIR` | Evidências de BQR (SQE e Logística) |
| `QAPP_SALVAGE_PHOTO_DIR`, `QAPP_SUBPART_PHOTO_DIR` | Fotos do Salvage e de subcomponentes |
| `SQE_OPERATIONAL_ASSET_ROOT` | IT e vídeos de reparo |
| `QAPP_CHAMADOS_ANEXOS_DIR`, `QAPP_AUDIT_PHOTO_DIR` | Anexos de chamados e fotos da Auditoria |
| `QAPP_NACIONAIS_DB_PATH` | Força o banco de Nacionais (ex.: voltar ao caminho antigo) |
| `QAPP_BACKUP_DIR` | Destino padrão dos scripts auxiliares e do monitor (`D:\Backup_QAPP`) |
| `FFMPEG_BINARY`, `LIBREOFFICE_PATH` | Programas externos |

Se mudar qualquer pasta de dados, **atualize também** `scripts/backup_qapp_config.json`.

## 5. Onde ficam os dados

| O quê | Local |
|---|---|
| Bancos SQLite | `dbfiles/<dominio>/app.db` (core, sqe, fqe, logistica, financeiro, salvage, body_shop, banco_dados, nacionais, audit_veicular) e `dbfiles/auditoria/audit.db` |
| Evidências SQE / Logística | `D:\Evidências\SQE`, `D:\Evidências\LOG` |
| Fotos Salvage | `D:\Salvage\Registros de Peças\<ID>\` |
| Fotos de subcomponentes | `D:\Cadastros\Componente\<Marca>\` |
| IT e vídeos de reparo | `D:\Arquivo\Registro de Atividades\{IT,VIDEO}` |
| Anexos de chamados, fotos de defeito da Auditoria | `instance\chamados_anexos`, `instance\audit_veicular_fotos` |
| Certificados | `instance\certs\` |
| Logs | `logs\` |
| Backups | `D:\Backup_QAPP\` |

Os bancos guardam **só o nome** dos arquivos de mídia: mover o banco sem as pastas quebra as fotos
(veja [midia_e_evidencias.md](midia_e_evidencias.md)).

## 6. Como o sistema sobe

1. `run.py` chama `create_app()` já na importação. `create_app()`:
   - cria `dbfiles/<dominio>/`;
   - lê o perfil, configura logs JSON, `/health/*`, `/csp-report` e cabeçalhos de segurança (`app/operations.py`);
   - registra o blueprint `main` (todas as rotas), tratadores de 403/413 e a navegação;
   - se `init_db` (padrão): `init_core()`, depois `app.schema.init_all()` — **essenciais** (`core`, `salvage`, `fqe`,
     `sqe`; falha impede subir) e **opcionais** (usuarios, sqe_galpao, listas, logistica, financeiro, body_shop,
     chamados, qualidade_fornecedor, nacionais, banco_dados, testes_dev, auditoria, audit_veicular; falha só vai ao log);
   - carrega o catálogo de setores/cargos/estações e garante o schema de usuários e o admin.
2. Em `__main__`, `run.py`:
   - muda para a pasta do projeto;
   - em Windows e se `QAPP_SERVER_MONITOR` não for `0`, abre o monitor (`scripts/server_runtime_monitor.py`) em outra janela CMD;
   - **com proxy** (`QAPP_BEHIND_PROXY=1`): `waitress.serve` em `QAPP_PRODUCTION_HOST`/IP da máquina (no desenho do IIS, `127.0.0.1`);
   - **desenvolvimento**: `app.run` com `ssl_context` do certificado local;
   - **produção/homologação sem proxy**: `https_local.servir` (cheroot + certificado, veja [certificado_https.md](certificado_https.md)).

## 7. Primeiro uso e atualização de schema

- Banco novo: defina `QAPP_BOOTSTRAP_ADMIN_PASSWORD` (≥ 12 caracteres) para criar `0000000`, entre, **crie os usuários
  reais**, conceda acessos em Usuários › Acessos e remova a variável.
- Schema evolui sozinho a cada início (`CREATE TABLE IF NOT EXISTS` + `ALTER TABLE ADD COLUMN`). Não há Alembic. Colunas
  não são removidas por esse caminho (exige script próprio e backup). Única renomeação automática: antes de tudo,
  `app/schema/normalizar_colunas.py` passa colunas com espaço/acento/símbolo para `nome_coluna` (só na primeira vez em
  cada banco; depois não encontra nada). Faça cópia de `dbfiles` antes do primeiro início com o código de 08/12/2026
  ([arquitetura.md](arquitetura.md#nomes-de-coluna-padrão-nome_coluna)).
- `ensure_sob_demanda()` de alguns módulos **não** roda no boot: algumas tabelas são criadas ao abrir a tela.
- Migração única de níveis para estações: `app/schema/migracao_niveis.py` (já aplicada; veja
  [acessos_e_notificacoes.md](acessos_e_notificacoes.md)).
- Banco de Nacionais: o caminho oficial é `dbfiles/nacionais/app.db` (já migrado neste servidor). Por compatibilidade, enquanto esse arquivo
  estiver vazio e existir um arquivo antigo na pasta acima do projeto (`dbfiles/nacionais/app.db` fora de `QAPP`), o antigo é usado;
  `QAPP_NACIONAIS_DB_PATH` força um caminho. Num servidor novo, restaure o banco por backup para `dbfiles/nacionais/app.db`.

## 8. Build de front-end (opcional)

```powershell
npm install
npm run build        # gera static/js/sqe/reclamacao/id.bundle.min.js (esbuild + javascript-obfuscator)
```

Só é necessário ao editar `static/js/sqe/reclamacao/id.js`. Edite a fonte, nunca o bundle. O `package.json` lista
muitos pacotes herdados; os usados de fato são `esbuild`, `javascript-obfuscator`, `three` e as ferramentas de CSS.
Os ícones de sistema ficam em `static/img/system-icon/sistema_<SIGLA>.png`; depois de trocar um,
`scripts\build_system_icon_thumbs.py` regenera as miniaturas.
