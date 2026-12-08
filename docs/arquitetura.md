# Arquitetura do QAPP

Monólito modular Flask: **uma tela = uma rota + um template Jinja + um arquivo JavaScript**, gravando em SQLite.
Sem API separada, sem framework de front-end (sem React/Vue). Evoluir como monólito, não como microsserviços.

```text
Navegador ──HTTPS──▶ cheroot (porta 8000) ──▶ Flask (app/)      [IIS: IIS ──▶ Waitress 127.0.0.1]
                                                │
                    ┌───────────────────────────┼─────────────────────────┐
                    ▼                           ▼                         ▼
           SQLite por domínio          Arquivos em disco          Programas externos
           dbfiles/<dom>/app.db        (fotos, vídeos, xlsx)      (FFmpeg, LibreOffice, PowerShell)
```

## 1. Camadas

| Pasta | Responsabilidade | Pode importar | Não pode importar |
|---|---|---|---|
| `app/routes/<sistema>/` | HTTP: ler requisição, **checar permissão**, chamar a regra, responder | `services`, `common`, `schema`, núcleo | rotas de **outro** sistema |
| `app/services/<sistema>/` | Regra de negócio, consultas, importação e exportação | `services`, `common`, `schema`, núcleo | `routes`, `flask` |
| `app/schema/` | Criação e migração de tabelas (`schema_<dominio>.py`) | `common`, núcleo | `routes`, `flask` |
| `app/common/` | Utilitários genéricos (texto, datas, Excel, SQL, paginação, validação) | biblioteca padrão | `routes`, `flask` |
| núcleo (`app/*.py`) | Conexões, permissões, menu, auditoria, fusos, operação | — | — |

Sentido único: **rotas → serviços → schema/common**. A permissão (`403`, `_require_*`, `_can_*`) **fica na rota**:
`tests/test_seguranca_auditoria.py` lê o código da rota para garantir que ela existe.

### Arquivos do núcleo

| Arquivo | Função |
|---|---|
| `run.py` | Entrada: monitor, HTTPS (cheroot) ou Waitress atrás de proxy |
| `app/__init__.py` | `create_app()`: pastas, configuração, rotas, schema, catálogo, admin |
| `app/operations.py` | Perfis por ambiente, logs JSON, `/health/*`, `/csp-report`, cabeçalhos, requisição → log |
| `app/db_sqlite.py` | `_BINDS` (caminho de cada banco), `get_conn(bind)`, `init_core` |
| `app/paths.py` | **Todos** os caminhos fixos (bancos, modelos de planilha, mídia). Não monte caminhos com `__file__` em rotas/serviços |
| `app/nav.py` | `NAV_CONFIG` (menus), `SYSTEM_TITLES`, `SYSTEM_META`, `SYSTEM_GROUPS`, `ENDPOINT_ACCESS` |
| `app/access_control.py` | Perfil e permissões (`get_profile_and_permissions`, `user_can_access`) |
| `app/auth_security.py` | Limite de login, regras de senha |
| `app/audit_log.py` | Trilha de auditoria (`audit.db`) |
| `app/web.py` | Respostas HTTP repetidas (`responder`, `json_error`, `xlsx_download`) |
| `app/evidence_media.py` | Entrega segura de foto/vídeo (Range, ETag) |
| `app/timezone_utils.py`, `app/turnos.py` | Horário de Brasília e 1º/2º/3º turno |
| `app/dms_status.py` | Estados de fornecedor (DMS), centralizados |
| `app/idf_*.py`, `supplier_quality.py`, `detection_engine.py`, `forecast_engine.py`, `job_carros_model.py`, `report_translation.py`, `sqe_operational_assets.py`, `bqr_corrections.py` | Lógica de domínio compartilhada |

## 2. O caminho de uma requisição

Hooks globais (`app/routes/__init__.py` e `app/operations.py`). Trate a ordem como guia:

| # | Hook | Faz | Falha → |
|---|---|---|---|
| 1 | `operations.begin` | `request_id` e cronômetro | — |
| 2 | `audit_capture_user` | guarda o usuário do início (logout limpa a sessão) | — |
| 3 | `enforce_same_origin` | `Origin`/`Referer` em métodos de escrita | 403 JSON |
| 4 | `mark_user_online` | presença, só em navegação HTML, ≤ 1 gravação/30 s por usuário | ignora |
| 5 | `enforce_password_change` | conta com senha temporária só vai ao Perfil | redireciona/403 |
| 6 | `enforce_page_access` | permissão se o endpoint está em `ENDPOINT_ACCESS` | 403 |
| 7 | `enforce_controlled_page_mode` | página em manutenção/quebrada/proibida | 503/404/403 |
| — | **a rota** | valida, consulta/grava, responde | — |
| 8 | `after_request` | cabeçalhos, cache, `X-QAPP-Request-ID`, `operations.jsonl`, `audit.db` | — |

Respostas JSON: `{'ok': True, ...}` ou `{'ok': False, 'error': '...'}` com 400 (validação), 401 (sessão), 403
(permissão), 409 (duplicado), 413 (upload), 429 (limite). O front (`static/js/base.js`) espera JSON; evite devolver HTML
a uma chamada `fetch` (causa `Unexpected token '<'`).

## 3. Bancos de dados

SQLite **por domínio**, em `dbfiles/<bind>/app.db` (`app/db_sqlite.py::_BINDS`):

| Bind | Conteúdo principal |
|---|---|
| `core` | Usuários, acessos (matriz), catálogo setor/cargo/estação, sessões/presença, redefinição de senha, preferências de notificação |
| `sqe` | Reclamações (`id_ckd`/arquivo), pendências, registros (retrabalho/inspeção/amostrais/atendimento à linha), rotas, galpão, sub-partes, listas mestras |
| `logistica` | IDs, listas mestras e embarques de Logística |
| `fqe` | JOBs FQE, solicitações CBU, estoque/movimentações CBU, campanhas |
| `banco_dados` | `Master`, `job_*` por marca/modelo, `job_nc_*`, Impacto de Manufatura, auditoria IDMS/DMS, controle de páginas |
| `nacionais` | Job Allotment Nacional, RNC/AQ, IDF (`idf_*`) |
| `financeiro` | TOTVS (`bd_pecas_sb1/sb9`), custos, scrap, parada de linha, custom clearance |
| `body_shop`, `salvage` | Retrabalho Body Shop; IDs e fotos do Salvage |
| `audit_veicular` | Sistema Auditoria (FAI): veículos, auditorias, defeitos, ações, medições |
| *(fora do `_BINDS`)* `dbfiles/auditoria/audit.db` | Trilha de auditoria de acesso (`QAPP_AUDIT_DB`) |

Mais `instance/data.db` (legado). Tabelas: [../README_tabelas.md](../README_tabelas.md).

- `get_conn(bind)`: `timeout=30`, `busy_timeout=30000`, **`journal_mode=PERSIST`** e `row_factory=Row`. Por isso os arquivos
  `app.db-journal` ficam **sempre** ao lado dos bancos: é normal, não indica transação interrompida.
- `audit.db` usa WAL e timeout curto (3 s) para nunca travar a requisição.
- Alguns módulos abrem o banco por conta própria (`sqlite3.connect`); nem toda conexão tem o mesmo PRAGMA.
- **Não há chaves estrangeiras entre bancos**; relações são lógicas (matrícula, BQR, part number, ID).
- Gravações críticas usam `BEGIN IMMEDIATE`. Valores sempre com `?`; nomes de tabela/coluna só de constantes ou allowlist.

### Schema
`CREATE TABLE` **só** em `app/schema/schema_<dominio>.py` (o teste `test_schema_layer` impede de outra forma). Cada módulo
tem funções `ensure_*` idempotentes e `ensure_all()`; `app.schema.init_all()` roda no boot: `ESSENCIAIS`
(`core`, `salvage`, `fqe`, `sqe`) e `OPCIONAIS` (usuarios, sqe_galpao, listas, logistica, financeiro, body_shop, chamados,
qualidade_fornecedor, nacionais, banco_dados, testes_dev, auditoria, audit_veicular). Padrão para coluna nova:
adicionar ao dicionário `*_COLUMNS` (no fim); `ALTER TABLE ADD COLUMN` faz o resto. Remover/renomear coluna exige script
e backup. Testes e scripts podem apontar `_BINDS` para uma pasta temporária e chamar `init_all()`.

### Nomes de coluna: padrão `nome_coluna`
Toda coluna usa só letras sem acento, números e `_` (ex.: `part_number`, `status_melhoria`, `peca`, `issue_no`); **nunca**
espaço, acento, ponto, barra ou parênteses. Desde 08/12/2026 `init_all()` começa por `app/schema/normalizar_colunas.py`,
que renomeia (`ALTER TABLE … RENAME COLUMN`, sem copiar dados) qualquer coluna fora do padrão em todos os bancos de
`_BINDS`; o novo nome é derivado do antigo (`'Part Number'` → `part_number`, `'Peça'` → `peca`), e três cabeçalhos em
chinês da planilha IDMS Chery têm nome fixo (`auditor`, `english_audit_opinion`, `frame_engine_gearbox`). É idempotente:
na segunda vez não encontra nada.

O **texto da tela não muda**: o rótulo ("Part Number", "Peça", "Issue No.") fica só na visualização.
- `app.common.sql.quote_identifier('Part Number')` devolve `"part_number"`: listas de colunas que também são cabeçalho
  de planilha/tela (Impacto Manufatura, Paradas, DMS) continuam com o rótulo, e o SQL vai para a coluna real.
- `coluna_select('Peça')` → `"peca" AS "Peça"` (linha volta com a chave de tela); `rotular_linha(dict, rotulos)` faz o
  mesmo depois de um `SELECT *`; `LinhaRotulada` (row_factory) aceita `linha['Peça']` para a coluna `peca`.
- DMS Fornecedores: `DMS_SUPPLIER_TABLES[...]['labels']` guarda o cabeçalho IDMS de cada coluna; a importação aceita o
  cabeçalho da planilha e a tela/exportação mostram o rótulo. Listas mestras: `'db'` é a coluna, `'label'` o texto.
- Nomes que só têm maiúsculas (`BQR`, `Modelo`, `Part_name`) e tabelas (`BD_Impacto_*`, `job_*`) não foram alterados.

> Depois que o banco foi migrado, código anterior a 08/12/2026 não funciona com ele: o retorno exige restaurar os
> bancos junto com o código ([deploy_e_release.md](deploy_e_release.md)).

### Numeração de BQR
`id_ano` e o sequencial (`CH-BQRC`, `CG-BQRC`…) são o **menor número livre**, olhando `id_ckd` **e** `id_ckd_arquivo`, dentro de
`BEGIN IMMEDIATE`, respeitando pisos (`BQR_SEQUENCE_FLOORS`). `id_ckd_sequence` é legada. Efeitos: BQR de registro apagado
volta a ser usado; backup antigo restaurado reemite números.

## 4. Permissões

```text
nav.py NAV_CONFIG ──build_endpoint_access──▶ ENDPOINT_ACCESS   'main.sq_x' → {sistema, menu, pagina}
Requisição ─ enforce_page_access ─ achou? → user_can_access(sistema, menu, pagina, need_interact)
                                   não achou → só vale @login_required
```

Camadas somadas por `access_control._build_permissions` (global, setor+cargo, cargo, **estação**, usuário), cada página com
`visualizar`/`interagir`, e **regras especiais** (`app/common/capacidades.py`). Detalhe:
[acessos_e_notificacoes.md](acessos_e_notificacoes.md). `PAGE_PERMISSION_FALLBACK` faz página nova herdar a permissão da que
a substituiu; `_inherit_page_access` faz rotas auxiliares (`/data`, exportar) herdarem a da tela.

## 5. Front-end

- `templates/base.html`, partials e templates por sistema espelhando `app/routes/`.
- JS por página em `static/js/<sistema>/…`; utilidades globais em `static/js/base.js` (toasts, confirmações, tema),
  `daisy_auto_enhance.js`, `evidence_media.js`.
- CSS: `static/css/` (tokens, shell, corporate, por sistema); bibliotecas locais em `static/vendor/`
  (tailwindcss, daisyui, bootstrap-icons, lucide, chartjs, leaflet, fontes) — **sem CDN**. Temas e tokens:
  [design_tokens_temas.md](design_tokens_temas.md).

## 6. O que os testes impõem

| Teste | Regra |
|---|---|
| `test_architecture.py` | `services`, `common`, `schema` não importam rotas nem Flask; sem **novas** importações entre rotas de sistemas diferentes; nenhum arquivo de rota/serviço passa de **600 linhas** (os que já passam não crescem) |
| `test_schema_layer.py` | Nenhum `CREATE TABLE` fora de `app/schema/` |
| `test_seguranca_auditoria.py` | A rota mantém as checagens de permissão |

As listas de exceções dentro dos testes só podem encolher.

## 7. Serviços que recebem dependências

Quando a regra depende de algo da rota (conexão, caminho, permissão), o serviço recebe por parâmetro nomeado e a rota
mantém uma função de uma linha:

```python
# app/services/<sistema>/<modulo>.py
def listar(marca, *, _get_conn):
    conn = _get_conn(); ...

# app/routes/<sistema>/<modulo>.py
def listar(marca):
    return _servico.listar(marca, _get_conn=_get_conn)
```

Serviço testável com qualquer conexão. Em código novo prefira nomes sem sublinhado (`connect=`), como em
`modelo_nova_tela/`. Serviços JSON devolvem `(corpo, status)`; a rota faz `responder(*servico.f(...))`. Downloads: o
serviço devolve os argumentos de `send_file`.

## 8. Peças reutilizáveis (use antes de escrever de novo)

| Preciso de | Use |
|---|---|
| Erro `{'ok': False, 'error': …}` / responder `(corpo, status)` | `app.web.json_error`, `app.web.responder` |
| `page`/`per_page`, `limit`/`offset` | `app.common.paging` (`ler_pagina`, `ler_limite`, `total_paginas`, `faixa`, `paginate_items`, `page_payload`, `page_slice`) |
| Montar/baixar XLSX | `app.common.excel` (`montar_planilha`, `anexo_xlsx`, `abrir_modelo`, `Formatado`, `texto_seguro`, `XLSX_MIMETYPE`), `app.web.xlsx_download` |
| Validação com mensagem própria | `app.common.validacao` (`primeira_falha`, `exigir`, `quantidade_positiva`) |
| Conferir tabelas uma vez por banco | `app.common.bancos.uma_vez_por_banco` |
| Receber fotos/vídeos de um formulário | `app.services.midia`, `app.services.evidencias` |
| Pendências de BQR (SQE e Logística) | `app.services.pendencias_gravacao.Pendencias(tabela)`, `pendencias_entradas` |
| Situação de relatórios | `app.services.relatorio_status.consultar` |
| Filtrar fila de reclamações, rótulos de cancelamento | `app.common.reclamacoes` |
| Importação de planilha de Registros | `app.services.registros_importacao` |
| Catálogo de setores/cargos/estações; regras especiais | `app.services.usuarios.catalogo`, `app.common.capacidades.pode(profile, chave)` |
| Sino de notificações | `app.services.notificacoes` |
| Enviar e-mail | `app.services.email_envio` |
| IP/nome do servidor, HTTPS | `app.services.rede`, `app.services.https_local` |
| Coluna real a partir do rótulo de tela; SELECT com rótulo | `app.common.sql` (`quote_identifier`, `coluna_db`, `coluna_select`, `rotular_linha`, `LinhaRotulada`) |

## 9. Serviços por sistema (onde está a regra)

| Sistema | Serviços |
|---|---|
| SQE / Logística | `services/sqe/`, `services/logistica/` (reclamações, pendências, cancelamento, relatórios, galpão, sub-partes, registros) |
| Banco de Dados | `services/banco_dados/` (`api`, `registro_geral_linhas`, `controle_sistema`, `tabelas`, `impacto_manufatura/`) |
| FQE | `services/fqe/` (`estoque_cbu_acoes`, `importados_acoes`, `campanhas_acoes`) |
| Usuários / Chamados | `services/usuarios/` (`chamados_acoes`, `index_acoes`, `catalogo`) |
| Financeiro | `services/financeiro/` (cada tela + `cotacao.gravar_cotacao`) |
| Salvage, Nacionais, Body Shop | `services/salvage/registros_acoes`, `services/nacionais/…`, `services/body_shop/retrabalho` |
| Auditoria (FAI) | `services/audit_veicular/` |
| Dashboards, BI, Testes DEV | `services/dashboards/…`, `services/api/bi`, `services/testes_dev*.py` |
| Login/recuperação | `services/auth` |

## 10. Dívida técnica conhecida

- Handlers HTTP que ainda misturam `request`/`session`, SQL e resposta (reescrita manual, um sistema por vez).
- Importações entre sistemas e arquivos grandes listados em `tests/test_architecture.py` (só podem diminuir).
- Código duplicado entre SQE e Logística (`_normalize_bqr_candidate`, listas mestras): corrija os dois lados.
- Módulo `testes_dev*` (menu "Testes (DEV)") está registrado também em produção.
- Limite de login só em memória; `SECRET_KEY` legada ([seguranca_e_autenticacao.md](seguranca_e_autenticacao.md)).
- Tradução de relatórios usa MyMemory (rede externa, cota); a tradução da Auditoria é local.
