# Guia de desenvolvimento

Leia antes [arquitetura.md](arquitetura.md) (camadas e hooks) e [../CLAUDE.md](../CLAUDE.md) (decisões do dono do produto).

## 1. Stack e o que saber

| Peça | Uso |
|---|---|
| Python 3.14, Flask 3.1, Werkzeug 3.1 | Servidor, rotas, sessão, senha (hash), `ProxyFix` |
| cheroot 11 + cryptography | HTTPS direto (`app/services/https_local.py`) |
| Waitress 3 | Só atrás de proxy (IIS) e na homologação |
| openpyxl | Ler/gerar `.xlsx`/`.xlsm` (importações e exportações) |
| Pillow, pillow-heif | Miniaturas/conversão de fotos (HEIC do iPhone no Salvage) |
| imageio-ffmpeg | Binário FFmpeg para comprimir vídeos de evidência em MP4 |
| faster-whisper, ctranslate2, sentencepiece, onnxruntime, av… | Voz e tradução **locais** da Auditoria (opcionais) |
| SQLite (`sqlite3`) | Todos os dados; SQL escrito à mão, valores sempre com `?` |
| Jinja2, JS puro, Tailwind + DaisyUI (local), Bootstrap Icons, Chart.js, Leaflet | Interface |

Conceitos Flask no projeto: **um único blueprint `main`** (`from app.routes import bp`); o nome da função da rota é o
*endpoint* (`main.<função>`) e é a chave de permissões e menu; `session`, `g`; `@login_required` explícito.

## 2. Ambiente de desenvolvimento seguro

`create_app()` **escreve em disco** (cria bancos e tabelas, carrega catálogo, garante admin). Importar `app` ou rodar
`run.py` nos dados reais **altera** `dbfiles/`. Regras:

- Nunca use `dbfiles/`, `instance/`, evidências e fotos como fixtures; são dados reais.
- Para rodar a interface: `scripts\preview_system_ui.py [porta]` (bancos temporários, somente leitura; é o que
  `.claude/launch.json` usa, porta 5026) ou uma **cópia** do projeto com cópia dos bancos.
- Para subir o app sem escrever: `QAPP_INIT_DB=0` ou `create_app(init_db=False)`.
- Servidor de dev isolado, com mídia de teste:
  ```powershell
  $env:QAPP_ENV='development'; $env:QAPP_SERVER_MONITOR='0'
  .\.venv\Scripts\python.exe run.py
  ```
  Configure antes `QAPP_DATA_DIR` e os bancos de teste. Abre em `https://NOME:5000`.
- Investigar dado real: abra o SQLite em somente leitura (`file:…?mode=ro`, `uri=True`).
- Antes de corrigir duplicatas ou migrar dados reais: backup verificado, análise de chaves, plano reversível e
  conferência de totais. ROWID diferente não prova ocorrência diferente.

## 3. Testes

~100 arquivos `unittest` em `tests/` (sem `__init__.py`; importam `scripts.*` e `app.*` da raiz) + 2 testes de navegador
(`*.browser.cjs`, Node). Rode da raiz:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_architecture tests.test_schema_layer tests.test_auth_hardening
.\.venv\Scripts\python.exe -m unittest tests.test_master_reposicao_manual_dms tests.test_dms_status_normalization tests.test_dms_changan tests.test_stock_disposal_monthly tests.test_sqe_galpao_estoque_export
```

- Muitos testes importam `scripts.preview_system_ui` primeiro, o que aponta os bancos para uma pasta temporária. **Alguns
  testes antigos chamam `create_app()`** e podem inicializar bancos reais: confira as fixtures antes de rodar
  `discover` completo.
- `scripts/db_test_isolation.preserve_tables` protege tabelas cujo formato um teste troca no banco temporário.
- Teste: autorização (admin × restrito), fluxo feliz, dados ausentes, erros, duplicação e concorrência, conforme o risco.
  Exportações: abra o XLSX e confira colunas/valores. UI: navegador, desktop e mobile.
- Para serviços (sem Flask): importe e chame a função; se acessa banco, importe `scripts.preview_system_ui` antes.
- Teste de uma tela nova: parta de `modelo_nova_tela/tests/test_modelo_tela.py`.

## 4. Receitas

### 4.1 Tela nova
Parta de [`modelo_nova_tela/`](../modelo_nova_tela/LEIAME.md) (copie os arquivos para o mesmo caminho e faça as 4
edições). Resumo:
1. **Serviço** `app/services/<sistema>/<modulo>.py` (regra e SQL), **rota** `app/routes/<sistema>/<modulo>.py`
   (`@bp.get/post` + `@login_required`), **template** `templates/<sistema>/<modulo>.html` (`{% extends 'base.html' %}`),
   **JS** `static/js/<sistema>/<modulo>.js` (carregado com `?v=`).
2. Importe o módulo no `__init__.py` do pacote de rotas — senão a rota não existe.
3. **Menu e permissão**: item em `NAV_CONFIG['<sistema>']` (`app/nav.py`) cria o menu **e** a regra de acesso.
4. **Rotas auxiliares** (`/data`, `/exportar`, `POST`): `ENDPOINT_ACCESS['main.x_data'] = dict(ENDPOINT_ACCESS['main.x'])`
   (ou `_inherit_page_access`). **Sem isso qualquer usuário logado as acessa.**
5. Conceda a página em Usuários › Acessos (sem isso só o administrador vê).
6. Tabela nova em `app/schema/schema_<dominio>.py` (e o domínio em `app/schema/__init__.py`).
7. Teste e checklist do `LEIAME.md`.

### 4.2 Tabela ou coluna
Dicionário `*_COLUMNS` + função `ensure_*` idempotente (`CREATE TABLE IF NOT EXISTS`, depois `ALTER TABLE ADD COLUMN` para
colunas ausentes, `CREATE INDEX IF NOT EXISTS`). `ADD COLUMN` do SQLite não aceita `PRIMARY KEY` nem `NOT NULL` sem
`DEFAULT`. Nunca `CREATE TABLE` fora de `app/schema/`. Alterações compatíveis com tabelas já preenchidas.
Nome de coluna **sempre** `nome_coluna` (minúsculas, sem espaço/acento/símbolo); o texto amigável fica no template, no
`label` da configuração ou num alias de SELECT (`coluna_select`). Veja [arquitetura.md](arquitetura.md#nomes-de-coluna-padrão-nome_coluna).

### 4.3 Gravação segura
```python
conn = get_conn('sqe')
try:
    conn.execute('BEGIN IMMEDIATE')
    # checar duplicidade/regra
    conn.execute('INSERT INTO "tabela" (a, b) VALUES (?, ?)', [a, b])
    conn.commit()
except Exception:
    conn.rollback(); raise
finally:
    conn.close()
```
Responda `201 {'ok': True, 'item': …}`; erro `{'ok': False, 'error': …}` com status certo. F-string em SQL só para nome fixo
de tabela/coluna; valor do usuário nunca.

### 4.4 Excel
Montar em memória (`app.common.excel.montar_planilha` ou `Workbook` do openpyxl) → `BytesIO` → `xlsx_download`. Inclua **toda**
a seleção filtrada (não só a página), datas e números corretos, e `texto_seguro` em texto não confiável. O openpyxl
**descarta gráficos e imagens** ao salvar: não regrave planilhas oficiais com gráficos (por isso o IDF usa macro VBA).

### 4.5 Upload / mídia
`request.files`, valide tipo/tamanho, grave com nome **gerado** (não o do usuário), guarde só o nome no banco e sirva por
`evidence_media.send_evidence` **depois** de autorizar o registro. Veja [midia_e_evidencias.md](midia_e_evidencias.md).

### 4.6 Permissão especial (ação dentro de uma página)
Acrescente em `CAPACIDADES` (`app/common/capacidades.py`) e use `pode(profile, 'chave')` na rota. **Nunca** compare cargo
ou estação no código ([acessos_e_notificacoes.md](acessos_e_notificacoes.md)).

### 4.7 Notificação do sino
Entrada em `CATALOGO` (`app/services/notificacoes.py`), contagem em `montar_navbar` e, se quiser ícone, em `itemStyles` de
`static/js/base.js`.

### 4.8 Usar o e-mail, a rede e o horário
`email_envio.configuracao()` (None = desligado); `rede.ip_do_servidor()`; `timezone_utils.brasilia_now()` (sempre fuso de
Brasília; datas ao usuário em `DD/MM/YYYY`).

## 5. Front-end

- Tabelas operacionais primeiro; poucas "cards decorativos". Tabelas largas rolam dentro do contêiner.
- Use os toasts/confirmações do sistema (`base.js`), não `alert()`/`confirm()`. Ícones: Bootstrap Icons (já presentes).
- Estados de carregando, vazio, erro, selecionado e desabilitado; ícones sem texto precisam de nome acessível/tooltip.
- Modais com altura limitada ao viewport e scroll interno.
- KPIs: macro `partials/_kpi.html`, classe `.qk`; o JS só preenche `[data-kpi]`.
- Cores/fontes/formas: tokens em `static/css/tokens.css` ([design_tokens_temas.md](design_tokens_temas.md)); telas novas
  usam tokens, não cores fixas.
- Ícones de sistema: `static/img/system-icon/sistema_<SIGLA>.png` (SQE, LOG, FQE, DB, SVG, ADM, TRIM, BODY, PAINT, USERS,
  FIN, DASH, DEV, BR, AUD); depois de trocar, `scripts\build_system_icon_thumbs.py`.
- Evidências: `data-evidence-src` + `static/js/evidence_media.js` (carregamento progressivo).
- Build do bundle da tela de Reclamação por ID: `npm run build` (edite `id.js`, nunca o bundle).

## 6. Padrões do código

- Datas gravadas no formato já usado pela tabela; exibidas `DD/MM/YYYY` (+ hora quando pertinente).
- Permissão **sempre** no backend; menu escondido é só visual.
- Mudanças pequenas e compatíveis; não introduza React nem dependências novas sem necessidade; preserve a codificação.
- `Colaborador` gravado nos registros é `"<matrícula> - <nome>"` (`_current_colaborador()`); `usuario`/`created_by` guardam a
  matrícula de 7 dígitos.
- Regras de negócio que não podem regredir (DMS, galpão, FQE, Salvage, Financeiro…): [../CLAUDE.md](../CLAUDE.md).

## 7. Glossário

| Termo | Significado |
|---|---|
| **BQR** | Número de reclamação/ID de qualidade, `PREFIXO-SEQ-AA` (ex.: `CH-BQRC-1682-26`). `CH`/`CG`: Chery/Changan |
| **BQRC / BQRI / LQRC** | Tipos de ID: reposição, melhoria e entradas de galpão |
| **id_ckd / id_ckd_arquivo** | IDs ativos / arquivados |
| **Lista Mestra** | Listas de reposição e melhoria por marca (`bd_sqe_lm_*`, `bd_log_lm_*`) |
| **DMS / IDMS** | Registro de envio ao fornecedor; estados em `app/dms_status.py` |
| **Master / JOB** | Cadastro mestre de peças por carro e jobs por modelo/versão (`job_*`). `job_nc_*` = peças **não cadastradas** no JOB oficial (não são nacionais) |
| **CBU / CKD** | Carro completo importado / kit desmontado |
| **IDF** | Fechamento/pré-fechamento de nacionais (`app/idf_*.py`) |
| **RNC / AQ** | Registro de não conformidade / qualidade de aquisição |
| **Salvage (SVG)** | Recuperação de peças; ID `SVG-XXXX_YY` |
| **Galpão** | Estoque físico de peças: coleta, entradas, endereçamento, saídas |
| **FAI / Auditoria** | Auditoria veicular (sistema próprio `audit_veicular`) |
| **Turno** | `turnos.py`: 1º/2º/3º conforme a hora |
| **Estação** | Cargo operacional do usuário (BODY, PAINT, TRIM, FAI, PDI, GALPÃO, STAFF…) que concede acessos |
