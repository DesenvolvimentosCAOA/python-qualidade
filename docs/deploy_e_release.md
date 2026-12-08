# Publicar código novo: release, implantação e retorno


## 1. O que entra no release

`scripts\release_qapp.py` empacota, com SHA-256 de cada arquivo (`release.json`):

- diretórios: `app/`, `templates/`, `static/`, `scripts/`, `config/`;
- raiz: `run.py`, `requirements.txt`, `package.json`, `package-lock.json`, `tailwind.config.js`.

Recusa pastas `secrets`/`.env` e **pula** `*.private.json` (ex.: `config/email.private.json`), `*.key`, `*.pem`, `*.pfx`,
`*.p12` e `.env*`: segredos nunca entram no release (ajuste de 08/12/2026). Como o instalador só copia o que está no
release, o `email.private.json` do servidor não é tocado numa implantação. Releases gerados **antes** dessa data podem conter
o arquivo: apague-os ou proteja a pasta.

```powershell
.\.venv\Scripts\python.exe scripts\release_qapp.py                         # gera artifacts\operations\releases\release_<data>Z
.\.venv\Scripts\python.exe scripts\release_qapp.py --verify <pasta do release>
```

## 2. Antes de implantar (checklist)

1. Testes passando (`tests/`), em ambiente isolado ([desenvolvimento.md](desenvolvimento.md#testes)).
2. Se `requirements.txt` mudou: gere o wheelhouse e instale no `.venv` **antes** (o instalador de código **não** roda pip).
3. Se mudou schema: ele se aplica sozinho no início, de forma aditiva; migração irreversível exige plano próprio.
   **Primeira implantação com o código de 08/12/2026 em diante:** no início o QAPP renomeia as colunas com espaço/acento
   para `nome_coluna` (`app/schema/normalizar_colunas.py`; só renomeia, não copia nem apaga dados). Faça cópia de
   `dbfiles` antes; depois disso, voltar ao código antigo exige restaurar também os bancos.
4. Backup recente verificado ([backup_e_restauracao.md](backup_e_restauracao.md); hoje bloqueado: faça cópia manual).
5. Teste em homologação restaurada (login e fluxos principais).
6. Janela combinada, sem lançamentos/uploads críticos. **O serviço será parado e reiniciado.**

## 3. Implantar

PowerShell **Administrador**:

```powershell
# só verifica o release (não altera nada)
.\scripts\deploy_qapp_service.ps1 -Release C:\QAPP\artifacts\operations\releases\release_... -BaseUrl https://NOME:8000
# aplica
.\scripts\deploy_qapp_service.ps1 -Release ... -BaseUrl https://NOME:8000 -Apply
```

Com `-Apply`: o serviço precisa estar `Running`; é parado; `deploy_qapp_code.py` instala os arquivos de forma atômica,
guardando os anteriores num **journal** (`artifacts\operations\deployments\deploy_<data>Z`); o serviço é iniciado e o
script espera `/health/ready` = `ok` (até ~60 s). **Se não ficar pronto, retorna sozinho** ao código anterior e religa o
serviço. O retorno **recusa** sobrescrever arquivo alterado depois da implantação (revise o journal).

Retorno manual:
```powershell
Stop-Service QAPP
.\.venv\Scripts\python.exe scripts\deploy_qapp_code.py --journal artifacts\operations\deployments\deploy_... --rollback
Start-Service QAPP
```

Regras do instalador: só instala caminhos de código (nunca `.db`/`.sqlite`), nunca sai da raiz, não apaga arquivos
removidos do release (remova à mão se preciso). Pastas de dados não são tocadas — **nunca restaure bancos como parte de
um retorno de código**.

> O `BaseUrl` é consultado do **próprio servidor** (`/health/ready` só aceita origem local) e precisa ter o nome/IP em que o
> QAPP escuta, com certificado confiável nesse PC ([certificado_https.md](certificado_https.md)).

## 4. Depois

- `Get-Service QAPP`, `/health/live` e `/health/ready`, login real, uma tela de cada módulo tocado.
- `logs\operations.jsonl`: procure `request_exception` e `status` 5xx.
- Guarde o release e o journal (são o seu ponto de retorno).

## 5. Atenção ao histórico de releases

Releases antigos (por exemplo os da etapa 1, de 08/10/2026) **não** contêm alterações posteriores (DMS, estoque, Nacionais,
Auditoria…). **Não instale release antigo sobre código atual** sem avaliar regressões. Um release **não substitui Git**:
organize um repositório remoto e revisão de mudanças quando possível.

## 6. Scripts de apoio ao desenvolvimento

| Script | Função |
|---|---|
| `scripts\preview_system_ui.py [porta]` | Prévia **somente leitura** da interface com bancos temporários (nunca abre `dbfiles/`). Usada pelo `.claude/launch.json` na porta 5026 |
| `scripts\db_test_isolation.py` | Auxiliar de testes que alteram o formato de uma tabela |
| `scripts\build_system_icon_thumbs.py` | Miniaturas dos ícones de sistema |
| `scripts\vba\IDF_QAPP_Executor.bas` | Macro VBA do fechamento IDF ([idf_nacionais_plano.md](idf_nacionais_plano.md)) |
