# QAPP - Memoria do agente de IA

Atualizado em: 2026-05-15
Workspace: `C:\QAPP`

## Identidade do projeto

QAPP e uma aplicacao web interna para operacao de Qualidade e areas parceiras. O foco atual cobre SQE, Logistica, Banco de Dados, Nacionais, Usuarios, Dashboards e alguns modulos administrativos/de fabrica.

O app e um Flask tradicional: backend em Python, paginas Jinja em `templates/`, JavaScript/CSS em `static/`, e SQLite separado por dominio em `dbfiles/<modulo>/app.db`.

## Como rodar

- Desenvolvimento: `python run.py`
- URL padrao local: `http://127.0.0.1:5000`
- Producao: definir `FLASK_ENV=production` e rodar `python run.py`; nesse modo usa Waitress na porta `8000`.
- Dependencias Python: `requirements.txt`
- Build frontend especifico: `npm run build`, que empacota/ofusca `static/js/sqe/reclamacao/id.js`.

Observacao: o projeto parece pensado para Windows e uso offline; ha `wheelhouse/` e scripts em `scripts/offline_deps/`.

## Estrutura principal

- `run.py`: entrada da aplicacao, resolve host local/producao, muda o workdir para raiz do projeto e inicia um monitor CMD no Windows.
- `app/__init__.py`: factory `create_app()`, configura templates/static fora de `app/`, registra o blueprint principal, injeta navegacao/permissoes no contexto e inicializa bancos essenciais.
- `app/routes/__init__.py`: cria o blueprint unico `main`, define `login_required`, atualiza presenca online e aplica controle de acesso por endpoint.
- `app/nav.py`: fonte central da navegacao, titulos dos sistemas e mapeamento endpoint -> sistema/menu/pagina.
- `app/access_control.py`: monta perfil do usuario a partir da sessao e da tabela de usuarios; filtra menus e valida permissoes de visualizar/interagir.
- `app/db_sqlite.py`: helpers SQLite, binds principais e schema inicial de `core` e `sqe`.
- `templates/`: telas Jinja, organizadas por modulo.
- `static/js/`: scripts por modulo, geralmente pareados com templates.
- `static/css/`: CSS/Tailwind; `static/css/tw.build.css` e o CSS entregue.
- `dbfiles/`: bancos SQLite reais da aplicacao. Tratar como dados de operacao, nao como codigo descartavel.

## Bancos e binds

`app/db_sqlite.py` define estes binds principais:

- `core`: usuarios, senha, reset de senha, presenca e algumas estruturas legadas.
- `sqe`: reclamacoes simples e registros de takt time.
- `logistica`: dados do modulo Logistica.
- `banco_dados`: Master, jobs por marca/modelo/versao, reclamacoes e tabelas compartilhadas.
- `nacionais`: base de nacionais/job allotment/RNC.
- `fqe`, `salvage`: preparados para modulos especificos.

Existem varios schemas criados sob demanda dentro das rotas. Antes de mexer numa tabela, procurar `ensure_*`, `init_*` e constantes `TABLE_NAME` no modulo responsavel.

## Modulos importantes

- SQE reclamacoes:
  - `app/routes/sqe/reclamacoes/id.py`: cadastro por ID, BQR, evidencias, upload/conversao de midia e tabelas `id_ckd`, `id_subpartes` e arquivos.
  - `pendencias.py`, `enviadas.py`, `cancelamento.py`, `pecas.py`: fluxo de pendencias, historico, cancelamento e consulta de pecas.
- SQE galpao:
  - `app/routes/sqe/galpao/*`: estoque, coleta, etiquetas, entradas, enderecamento e saidas.
- SQE administrativo:
  - `lista_mestra.py`, `lista_reposicao.py`, `registros.py`, `relatorios.py`: consolidacao e historico dos registros.
- SQE subpartes:
  - `app/routes/sqe/subpartes.py`: modulo grande, com cadastro, subcomponentes, movimentacoes, estoque, solicitacao e pedidos.
- Logistica:
  - `app/routes/logistica/reclamacoes/*` e `app/routes/logistica/administrativo/*`: fluxo parecido com SQE, mas com tabelas e templates proprios.
- Banco de Dados:
  - `job_carros_model.py`: cria e sincroniza Master e tabelas `job_*`.
  - `tabelas.py`, `api.py`, `registro_geral.py`: importacao/exportacao, edicao e registro geral.
- Usuarios:
  - `app/routes/usuarios/bd_usuarios.py`: schema de usuarios, acessos por usuario/nivel/setor e presenca online.
  - `app/routes/usuarios/index.py`: telas e APIs de usuarios, acessos, reset de senha e perfil.
- Nacionais:
  - `controle.py`, `reclamacoes.py`, `rnc_aq.py`, `banco_dados.py`: triagem, RNC/AQ, pendencias e job nacional.

## Autenticacao e permissoes

- Login principal usa `core.users` e `werkzeug.security`.
- Matriculas numericas sao normalizadas para 7 digitos no login.
- Usuarios `0000000`, `admin` ou nivel `Administrador` viram admin.
- A navegacao visivel e filtrada por `filter_nav_config`.
- O backend aplica controle em `enforce_page_access()` para endpoints presentes em `nav.ENDPOINT_ACCESS`.
- Para POST/alteracoes, a permissao exigida e `interagir`; para GET, basta `visualizar` ou `interagir`.

Quando criar uma nova pagina protegida:

1. Adicionar rota no modulo correto.
2. Adicionar item em `app/nav.py` se ela deve aparecer no menu.
3. Confirmar que o endpoint entra em `ENDPOINT_ACCESS`.
4. Testar com admin e usuario restrito.

## Padroes de implementacao vistos

- Rotas importam o blueprint compartilhado com `from .. import bp` ou `from . import bp`, dependendo da profundidade.
- Muitas rotas retornam HTML para GET e JSON para APIs auxiliares.
- O projeto usa `sqlite3` direto; `row_factory = sqlite3.Row` e comum.
- Schemas sao migrados incrementalmente com `CREATE TABLE IF NOT EXISTS`, `PRAGMA table_info` e `ALTER TABLE ADD COLUMN`.
- Identificadores SQL dinamicos devem ser validados/quoteados com helpers locais como `_quote_identifier`, `_safe_identifier` ou allowlists.
- Uploads/evidencias e arquivos gerados devem respeitar os caminhos ja existentes e nomes sanitizados.
- Frontend usa Jinja + DaisyUI/Tailwind + Bootstrap Icons/Material Icons em algumas telas.
- `static/js/base.js` fornece toast global, heartbeat de presenca, tema Fallout/Robco, confirm dialog e notificacoes da navbar.

## Referencia de UI do QAPP

- Usar a documentacao de componentes do DaisyUI como referencia principal para os elementos de interface: https://daisyui.com/components/
- Antes de criar um controle visual personalizado, verificar se existe um componente DaisyUI adequado (button, modal, table, tabs, steps, dropdown, badge, alert, loading, pagination e similares).
- Adaptar os componentes ao contexto corporativo e operacional do QAPP, preservando clareza, densidade, responsividade e os padroes visuais ja usados no sistema.
- Manter estados de carregamento, vazio, erro, desabilitado, selecionado e confirmacao consistentes com os componentes DaisyUI.

## Pontos sensiveis da revisao

- `app/__init__.py` usa `SECRET_KEY = 'dev-change-me'`. Para producao, isso deve vir de variavel de ambiente.
- Existem senhas padrao/documentadas: admin inicial `0000000/admin`, legado `admin/password` e reset padrao `caoa2025@`. Evitar ampliar essa pratica; se alterar autentificacao, priorizar segredo configuravel e rotacao segura.
- Ha muitos `DELETE FROM`, `DROP TABLE` e operacoes de limpeza em rotas administrativas. Antes de mexer, verificar permissao, confirmacao na UI e se a tabela foi validada por allowlist.
- Algumas leituras no terminal mostraram textos com acentos corrompidos. Pode ser encoding do console, mas ao editar arquivos existentes com acentos, preservar a codificacao e revisar no navegador.
- O projeto nao estava em um repositorio Git no momento desta memoria. Antes de mudancas grandes, fazer backup ou combinar estrategia de versionamento.
- `run.py` abre uma janela CMD de monitor no Windows. Em ambiente automatizado, pode ser melhor desabilitar com `QAPP_SERVER_MONITOR=0`.
- Ha arquivos grandes e gerados (`node_modules/`, `build/`, `dist/`, `*.rar`, `__pycache__/`, bancos SQLite). Evitar revisar ou editar esses caminhos sem necessidade.

## Comandos uteis para futuros agentes

- Listar arquivos de codigo: `rg --files -g "*.py" app`
- Buscar rotas: `rg "@bp\\.|@.*route|def " app/routes -g "*.py"`
- Buscar templates de uma tela: `rg "nome_da_rota|texto_visivel" templates static/js`
- Rodar app: `python run.py`
- Build JS da tela de ID: `npm run build`
- Ver tabelas documentadas: `README_tabelas.md`

## Checklist antes de alterar codigo

1. Ler o modulo de rota, o template e o JS correspondente.
2. Conferir `app/nav.py` e permissoes se a mudanca envolve pagina/menu.
3. Identificar qual banco/tabela a tela usa e onde fica o `ensure_schema`.
4. Preservar dados em `dbfiles/`; nao limpar tabela para testar sem pedido explicito.
5. Para SQL dinamico, usar allowlist ou quoting local.
6. Se alterar frontend, validar desktop e mobile no navegador local.
7. Se alterar fluxo critico, testar pelo menos importacao/exportacao, permissao e resposta JSON/HTML afetada.

## Resumo da revisao feita

Foram lidos os pontos de entrada (`run.py`, `app/__init__.py`), controle de acesso, navegacao, autenticacao, banco SQLite, README, README de tabelas, package/requirements, templates base/parciais e amostras dos modulos grandes. A arquitetura esta funcional e organizada por dominio, mas ha risco operacional concentrado em segredos padrao, ausencia de Git neste workspace, operacoes destrutivas administrativas e grande quantidade de schema criado sob demanda.
