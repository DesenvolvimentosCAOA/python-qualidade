# Manual tecnico do QAPP

Este guia explica a arquitetura, os fluxos de dados, os modulos e a operacao do
QAPP a partir do codigo-fonte desta pasta. Foi escrito para quem esta conhecendo
o sistema e precisa saber onde comecar uma investigacao ou manutencao.

> **Escopo e limites:** o QAPP tem muitos modulos e centenas de rotas. Este
> documento mapeia o funcionamento compartilhado e os principais fluxos de cada
> dominio; nao substitui a leitura da regra de negocio de uma rota especifica.
> O codigo e os testes sao a fonte final para contratos e regras detalhadas. Os
> arquivos dos bancos, logs, evidencias e credenciais nao foram consultados para
> produzir este guia.

## 1. Resumo da arquitetura

O QAPP e uma aplicacao web monolitica:

- **Servidor:** Python, Flask e Jinja. As rotas Python validam requisicoes,
  verificam acesso, aplicam regras de negocio e consultam/gravam SQLite.
- **Interface:** HTML renderizado pelo servidor, CSS e JavaScript no navegador.
  As chamadas dinamicas usam endpoints Flask que retornam JSON.
- **Persistencia:** varios arquivos SQLite por dominio, mais arquivos de
  evidencia e outros assets em pastas locais.
- **Processo web:** `run.py` inicia Flask em desenvolvimento ou Waitress em
  producao. IIS/ARR pode atuar como proxy reverso, mas isso depende de
  configuracao externa.
- **Organizacao:** os modulos de rota compartilham a aplicacao Flask e a
  navegacao/permissao centralizadas; nao sao servicos independentes.

```mermaid
flowchart LR
    U[Usuario no navegador] --> R[run.py]
    R --> F[app.create_app]
    F --> C[Configuracao e operacao]
    F --> H[Rotas de saude]
    F --> B[Blueprint principal e modulos]
    C --> D{Ambiente}
    D -->|development| DEV[Flask local]
    D -->|production| W[Waitress]
    D -->|homologation| HOM[Waitress local no fluxo isolado]
    U -->|opcional HTTPS| IIS[IIS / ARR]
    IIS -->|proxy local| W
    DEV --> B
    W --> B
    HOM --> B
    B --> AUTH[Login e autorizacao]
    AUTH --> V[Rotas e regras de dominio]
    V --> DB[(Bancos SQLite)]
    V --> FS[(Arquivos e evidencias)]
    V --> OUT[HTML / JSON / XLSX / CSV / arquivos]
    OUT --> U
```

### Fluxo de inicializacao

1. `run.py` importa e cria a aplicacao por `app.create_app()`.
2. `app/operations.py` escolhe `QAPP_ENV` ou `FLASK_ENV`, le o perfil
   `config/operations.<ambiente>.json` (ou `QAPP_OPERATIONS_CONFIG`) e prepara
   limites de upload, logs, cabecalhos de seguranca e rotas de saude.
3. `app/routes/__init__.py` cria o blueprint principal e importa os submodulos;
   os imports registram as rotas no blueprint compartilhado.
4. `app/__init__.py` registra o blueprint, configura templates/arquivos estaticos
   e inicializa diretorios e alguns schemas essenciais.
5. Se o arquivo for executado diretamente, `run.py` escolhe o servidor:
   - Desenvolvimento: host `127.0.0.1` por padrao, porta do perfil (5000) e
     debugger do Flask.
   - Producao: Waitress, porta do perfil (8000); o host e resolvido pela
     configuracao `QAPP_PRODUCTION_HOST` ou pelo endereco IPv4 da maquina.
   - Homologacao: a configuracao define a porta 5032. O fluxo seguro de
     homologacao e o script `scripts/homologate_qapp.py`, que exige uma
     restauracao verificada e inicia em loopback.

**Importante:** o item de navegacao `Testes (DEV)` e uma area de prototipos
dentro do QAPP. Nao e o mesmo que o ambiente de servidor `QAPP_ENV=homologation`.
Rodar diretamente `run.py` na pasta atual usa os bancos que essa copia aponta;
nao transforma automaticamente a pasta em uma copia isolada de testes.

## 2. Como uma requisicao percorre o sistema

As paginas normalmente sao renderizadas por Jinja. JavaScript usa `fetch` ou
formularios para consultar e alterar dados por rotas Flask. As respostas podem
ser HTML, JSON, planilhas ou arquivos de evidencia.

```mermaid
flowchart TD
    A[Requisicao HTTP] --> B[Inicio operacional: request ID e cronometro]
    B --> C[Captura de identidade para auditoria]
    C --> D{Metodo altera dados?}
    D -->|Sim| E[Checagem de Origin ou Referer]
    D -->|Nao| F[Resolucao da rota]
    E --> F
    F --> G{Rota exige login?}
    G -->|Sim, sem sessao| L[Redireciona para login]
    G -->|Nao ou autenticado| H[Regras globais da sessao]
    H --> I[Senha temporaria exige troca?]
    I -->|Sim| P[Limita acesso ao Perfil]
    I -->|Nao| J[Permissao da rota, quando catalogada]
    J -->|Negada| X[403]
    J -->|Permitida ou sem metadata| K[Funcao da rota]
    K --> DB[(SQLite)]
    K --> FILES[(Filesystem)]
    K --> R[HTML / JSON / download]
    R --> Z[Cabecalhos, request log e auditoria]
    Z --> A
```

O desenho mostra as etapas conceituais. A implementacao esta distribuida entre
decorators de rota, `before_app_request` e `after_request` em
`app/routes/__init__.py` e `app/operations.py`.

### Autenticacao e permissoes

- A sessao Flask identifica o usuario autenticado. `users` guarda o nome de
  usuario e o hash de senha; as rotas de autenticacao ficam em
  `app/routes/auth.py`.
- Matriculas numericas curtas sao normalizadas para sete digitos no login.
  Senhas sao verificadas por Werkzeug; a regra de troca/senha minima e o limite
  de tentativas estao em `app/auth_security.py`.
- O limitador de login e em memoria: ate 5 falhas por combinacao IP/usuario e
  30 por IP em uma janela de 15 minutos. Ele nao bloqueia a conta no banco.
- Contas pendentes nao entram. Senhas temporarias/padroes exigem troca pelo
  Perfil antes de continuar.
- A tabela de perfil `usuarios` e as tabelas de acesso ficam no banco `core`.
  O acesso pode ser global, herdado do nivel/setor ou concedido a uma matricula.
  Cada pagina separa `visualizar` de `interagir`.
- `app/nav.py` define titulos, menus e metadados endpoint -> sistema/pagina.
  A navegacao e filtrada para ocultar paginas sem permissao, mas a protecao real
  depende da validacao no servidor. Rotas com metadata passam pelo controle em
  `app/routes/__init__.py`; rotas sem metadata precisam de suas proprias
  verificacoes. Nao se deve assumir que esconder um link substitui autorizacao.
- Administradores tem bypass das permissoes por pagina. As operacoes de usuarios
  incluem cadastro, status/presenca, permissoes e solicitacoes de redefinicao.
- Metodos de escrita (`POST`, `PUT`, `PATCH`, `DELETE`) sao recusados quando
  `Origin`/`Referer` diverge do host da requisicao; hosts adicionais podem ser
  configurados por `QAPP_TRUSTED_ORIGINS`.

### Presenca, logs e auditoria

- A presenca e atualizada em navegacoes de paginas HTML autenticadas, nao em
  cada arquivo estatico ou chamada XHR. O heartbeat da interface mantem o
  estado ativo; a escrita e limitada por usuario/caminho.
- O log operacional `logs/operations.jsonl` registra eventos tecnicos, request
  ID, endpoint, metodo, status e duracao. O formatador evita registrar corpo,
  cookies, senha ou texto arbitrario da excecao.
- A auditoria de negocio usa `dbfiles/auditoria/audit.db`, tabela
  `audit_eventos`, separada dos bancos de negocio. Registra categorias como
  login, falha, criacao/edicao/exclusao, upload, permissao, download, visualizacao
  de arquivo e acesso negado. Nao grava senha, cookie ou token; pode guardar
  matricula, IP, rota/caminho e nome do arquivo.
- `/health/live` verifica se o processo responde. `/health/ready` verifica
  leitura dos bancos em modo somente leitura e e restrito a enderecos locais.
  Esses endpoints nao substituem um teste funcional.

## 3. Modulos funcionais

Os nomes abaixo correspondem a pacotes em `app/routes/`; os nomes das paginas e
menus detalhados ficam centralizados em `app/nav.py`.

| Sistema / pacote | Responsabilidades principais identificadas no codigo |
|---|---|
| `sqe/` | Reclamações e IDs, pendencias/cancelamentos, consultas de pecas, registros de inspecao/retrabalho/amostrais, atendimento a linha, rotas de atividades, instrucoes, listas mestras, relatorios, galpao/estoque e subpartes. |
| `logistica/` | IDs e reclamacoes de Logistica, pendencias, listas mestras, relatorios e lotes/embarques. |
| `banco_dados/` | Tabelas e catalogos de pecas/job, APIs de dados, registro geral, impacto de manufatura e controle de disponibilidade/manutencao de paginas. |
| `fqe/` | Campanhas, importados, solicitacoes de pecas, JOBs e estoque CBU com movimentacoes/localizacoes. |
| `nacionais/` | Dados de fornecedores/pecas nacionais, controle e registros BQR/RNC, bases e fluxo de IDF/pre-fechamento. |
| `financeiro/` | Importacao/consulta TOTVS, custos de scrap, parada de linha, nao qualidade e custom clearance. |
| `dashboards/` | Indicadores e visoes consolidadas, incluindo estoque, custos, impacto de manufatura, paradas e acompanhamento de colaboradores. |
| `salvage/` | Geracao/validacao/historico/cancelamento de IDs e registros de recuperacao, com fotos e validacoes. |
| `body_shop/`, `paint_shop/`, `trim_shop/`, `fai/` | Sistemas de area; o pacote Body Shop inclui fluxos de retrabalho. |
| `administrativo/insumos/` e `sqe/insumos/` | Cadastro, entrada/saida e estoque de insumos/armarios. |
| `usuarios/` | Perfil, cadastro/status/acessos, auditoria, presenca e solicitacoes de redefinicao de senha. |
| `testes_dev*.py` | Prototipos de mapa, deteccao, previsao, fornecedor/PPM, acompanhamento maritimo e outras paginas experimentais. |
| `system.py`, `notificacoes.py`, `api/` | Seletor/hubs de sistemas, navegacao, notificacoes e APIs auxiliares/BI. |

O mapa e intencionalmente por dominio: uma mesma tela pode usar mais de uma
funcao de apoio, banco ou arquivo. Consulte a rota e o teste correspondentes
antes de alterar uma regra operacional.

## 4. Dados: entradas, armazenamento e saidas

### Entradas

1. **Navegador:** campos de formularios e consultas; o servidor tambem recebe
   JSON para operacoes dinamicas.
2. **Planilhas:** varios modulos leem `.xlsx` e geram `.xlsx`; ha importacao de
   planilhas de pecas, custos, producao, registros e operacao. Alguns fluxos
   preservam templates `.xlsm`.
3. **Arquivos enviados:** fotos, evidencias, documentos e videos associados a
   registros. O tamanho maximo padrao por requisicao e 1024 MB, configuravel
   por `QAPP_MAX_UPLOAD_MB` ate 4096 MB.
4. **Bases locais:** consultas e calculos leem as tabelas SQLite do dominio.
5. **Servicos externos:** a traducao de relatorios usa a API GET do MyMemory;
   um prototipo de acompanhamento maritimo consulta VesselFinder. O navegador
   tambem carrega algumas bibliotecas/fontes por CDN.

### Onde os dados ficam

| Local | Conteudo/responsabilidade |
|---|---|
| `dbfiles/core/app.db` | Conta de autenticacao, perfil de usuario, permissoes, status/presenca e redefinicao de senha. |
| `dbfiles/sqe/app.db` | Registros e reclamacoes ligados ao SQE, incluindo schemas inicializados pelo codigo SQE. |
| `dbfiles/logistica/app.db` | Dados de reclamacoes, relatorios e embarques de Logistica. |
| `dbfiles/fqe/app.db` | JOBs, solicitacoes e estoque/movimentacoes CBU e dados FQE. |
| `dbfiles/banco_dados/app.db` | Catalogos/job/master e dados de apoio compartilhados por Banco de Dados e algumas analises. |
| `dbfiles/nacionais/app.db` | Dados de fornecedores/pecas nacionais, controle, registros e IDF. O caminho pode ser sobrescrito por `QAPP_NACIONAIS_DB_PATH`; existe compatibilidade com um caminho legado se o arquivo novo ainda nao tiver dados. |
| `dbfiles/financeiro/app.db` | Persistencia de tabelas do dominio Financeiro. |
| `dbfiles/body_shop/app.db` | Persistencia do dominio Body Shop. |
| `dbfiles/salvage/app.db` | Dados de registros/validacoes do fluxo Salvage. |
| `dbfiles/auditoria/audit.db` | Eventos de auditoria, separado do registro geral de negocio. |
| Pastas de arquivos | Evidencias, fotos, videos e assets operacionais. Metadados podem estar no SQLite, mas o arquivo binario fica em disco. |

Os caminhos de evidencia/asset podem ser ajustados com variaveis como
`QAPP_SQE_EVIDENCE_DIR`, `QAPP_LOG_EVIDENCE_DIR`, `QAPP_SUBPART_PHOTO_DIR`,
`QAPP_SALVAGE_PHOTO_DIR` e `SQE_OPERATIONAL_ASSET_ROOT`. Alguns defaults
produtivos ficam em `D:\`; confira o ambiente do servico antes de mover dados.

Os bancos sao separados por arquivo e acessados principalmente por `sqlite3`.
`app/db_sqlite.py` mantem caminhos/ajudantes e inicializa alguns schemas; varios
outros schemas sao garantidos pelo proprio modulo que os utiliza. As mudancas de
schema sao feitas por `CREATE TABLE IF NOT EXISTS`, verificacoes de colunas e
`ALTER TABLE` em codigo. Nao foi identificado um framework unico de migracoes
como Alembic. `README_tabelas.md` documenta exemplos de tabelas, mas nao deve
ser tratado como inventario exaustivo.

### Fluxo de dados mais comum

```mermaid
flowchart LR
    FORM[Formulario / JSON / XLSX] --> ROUTE[Rota Flask]
    ROUTE --> VALID[Validacao e regra do dominio]
    VALID --> SQL[(SQLite do dominio)]
    VALID --> FS[(Evidencia ou asset em disco)]
    SQL --> REPORT[Consulta / calculo / dashboard]
    FS --> MEDIA[Entrega autenticada de arquivo]
    REPORT --> HTML[Pagina HTML]
    REPORT --> JSON[Resposta JSON]
    REPORT --> XLSX[Exportacao XLSX / CSV / ZIP]
    HTML --> BROWSER[Navegador]
    JSON --> BROWSER
    XLSX --> BROWSER
    MEDIA --> BROWSER
```

Exemplos representativos:

- **Reclamacao/ID:** usuario envia campos e, conforme o formulario, evidencias
  ou videos; a rota valida e persiste o registro e referencias aos arquivos;
  outras telas consultam, completam, exportam ou apresentam o historico.
- **Estoque/CBU/Subpartes:** uma entrada, saida ou movimentacao altera saldo e
  historico no banco do dominio. Algumas operacoes usam transacao SQLite
  `BEGIN IMMEDIATE` para serializar alteracoes concorrentes.
- **Importacao/exportacao:** o arquivo e lido em memoria ou por `openpyxl`,
  mapeado para registros e gravado no banco; relatorios podem ser gerados em
  memoria e enviados como download.
- **Dashboards/analise:** os dados sao consultados e agregados; por exemplo,
  deteccao/previsao constroem um indice analitico de fontes internas e previsao
  trabalha com series mensais/backtest. A pagina apresenta resultados sem
  necessariamente gravar cada calculo.
- **Midia:** as rotas autorizam o registro e chamam `app/evidence_media.py`,
  que valida nome/caminho e transmite o arquivo com suporte a Range/ETag. A
  autorizacao do registro deve acontecer antes da entrega da midia.

## 5. Relacao entre os principais dados

```mermaid
erDiagram
    USERS ||--o{ PASSWORD_RESETS : solicita
    USERS ||--o{ PASSWORD_RESET_REQUESTS : abre
    USERS ||--o{ USUARIO_ACESSOS : recebe
    NIVEL ||--o{ NIVEL_ACESSOS : define
    DOMINIO_SQE ||--o{ EVIDENCIAS : referencia
    DOMINIO_LOGISTICA ||--o{ EVIDENCIAS : referencia
    DOMINIO_ESTOQUE ||--o{ MOVIMENTACOES : registra
    DOMINIO_IDF ||--o{ LOTES_IMPORTADOS : consolida
    ROTAS_INSPECAO ||--o{ EXECUCOES_ROTA : acompanha
```

O diagrama representa relacoes conceituais, nao uma declaracao de foreign keys
entre todos os bancos. Como cada dominio pode estar em arquivo SQLite distinto,
algumas relacoes sao feitas pelo codigo usando matricula, BQR, PN, ID, modelo,
marca ou outro identificador funcional.

## 6. Bibliotecas e ferramentas

### Python declaradas em `requirements.txt`

| Biblioteca | Uso identificado |
|---|---|
| Flask | Aplicacao WSGI, rotas, sessoes, request/response e renderizacao Jinja. |
| Werkzeug | Hash/verificacao de senha, utilitarios HTTP e middleware de proxy. |
| Waitress | Servidor WSGI usado por `run.py` em producao e pelo fluxo de homologacao isolada. |
| openpyxl | Leitura e criacao de planilhas XLSX; alguns fluxos trabalham com templates XLSM. |
| Pillow | Leitura/manipulacao de imagens e geracao de miniaturas. |
| pillow-heif | Registra suporte HEIF/HEIC para o processamento de imagens do Salvage. |
| imageio-ffmpeg | Fallback para localizar FFmpeg ao comprimir/normalizar videos de evidencias. |
| deep-translator | Declarada no manifesto; nao encontrei importacao direta no codigo Python inspecionado. A implementacao atual de traducao em `app/report_translation.py` usa `urllib` da biblioteca padrao para chamar MyMemory. |

O sistema tambem usa a biblioteca padrao do Python, em especial `sqlite3`,
`urllib`, `json`, `pathlib`, `logging`, `datetime`, `threading`, `subprocess`,
`hashlib` e `ipaddress`.

### JavaScript, CSS e ferramentas Node

- O codigo do navegador e majoritariamente JavaScript/CSS proprio, organizado
  em `static/js/` e `static/css/`; os templates Jinja escolhem os assets da tela.
- `three` e importado pelo efeito 3D de particulas do seletor de sistemas.
- `esbuild` gera bundles JavaScript. `javascript-obfuscator` aplica ofuscacao ao
  bundle da tela de reclamacao por ID. Os comandos ficam em `package.json`.
- `tailwindcss`, `daisyUI`, Bootstrap Icons, Material Icons e fontes Google sao
  carregados no template base, em parte por CDN. Isso significa que algumas
  telas dependem de conexao aos CDNs para o visual completo.
- `autoprefixer`, `postcss` e `tailwindcss` estao declarados como ferramentas
  de desenvolvimento, mas os scripts `build` declarados executam os bundles de
  JavaScript; nao ha neles um passo explicito de compilacao do CSS.
- `package.json` lista muitas outras dependencias Node. A presenca no manifesto
  nao prova que cada pacote seja importado pelo QAPP em runtime; a aplicacao web
  Python nao inicia um servidor Node.

### Ferramentas de desenvolvimento/operação

- `unittest` e usado pelos testes Python; os testes ficam em `tests/`. Ha tambem
  testes de navegador/JavaScript.
- Scripts em `scripts/` cobrem backup, restauracao, homologacao, releases,
  implantacao, manutencao, monitoramento e build/preview de UI.
- O servico Windows usa NSSM conforme os roteiros operacionais. IIS/ARR e
  opcional como proxy HTTPS.

## 7. Interface e construcao de assets

- `templates/` contem paginas Jinja. `templates/base.html` fornece cabecalho,
  navegacao, seletor de tema, dados do usuario e pontos comuns de CSS/JS.
- `static/js/base*.js`, `qapp_shell.js`, `theme.js` e equivalentes sustentam a
  interface compartilhada; subpastas por dominio implementam interacoes
  especificas.
- `static/css/` contem layout/temas globais; subpastas especializam dominios.
- `npm run build` executa os scripts presentes em `package.json`. O backend nao
  precisa de Node para servir as paginas ja compiladas; Node e relevante para
  reconstruir determinados assets.
- A aplicacao inclui tema corporativo e temas visuais adicionais. O tema
  selecionado e lembrado no navegador por cookie/local storage, sem mudar a
  persistencia de negocio.

## 8. Ambientes, testes e implantacao

### Desenvolvimento local

`run.py` usa `QAPP_ENV` (ou `FLASK_ENV`) e os arquivos
`config/operations.*.json`. O perfil development configura porta 5000; o host
padrao de `run.py` e `127.0.0.1`. Neste modo o debugger do Flask fica ativo.
Esta pasta pode apontar para `dbfiles/` existente: executar desenvolvimento
nao cria automaticamente uma copia dos dados.

### Homologacao isolada

O caminho suportado e restaurar um backup verificado e executar
`scripts/homologate_qapp.py --restore <pasta> --serve`. O diretorio informado
precisa conter `restore-report.json` com status verificado e uma subpasta
`application`. O script:

- muda para a aplicacao restaurada e a importa daquela copia;
- aponta evidencias/assets para pastas dentro da restauracao;
- bloqueia escrita fora da raiz isolada, acesso a dados produtivos, processos
  externos e conexoes de rede fora de loopback;
- roda smoke tests de saude, login e paginas criticas;
- se `--serve` for usado, inicia Waitress em `127.0.0.1` na porta 5032 por
  padrao.

Portanto, colocar apenas `QAPP_ENV=homologation` ao executar a pasta normal nao
equivale a esse isolamento.

### Producao e retorno

- Producao usa Waitress, sem debugger, normalmente na porta 8000. O host pode
  ser fixado em `QAPP_PRODUCTION_HOST`.
- `scripts/release_qapp.py`, `deploy_qapp_service.py` e
  `deploy_qapp_code.py` participam da preparacao/implantacao de codigo.
- Os roteiros de backup/restauracao separam codigo dos bancos/evidencias e
  exigem validacao. Codigo e dados nao devem ser retornados juntos sem plano
  especifico.
- `deploy/iis/web.config` encaminha IIS/ARR para `127.0.0.1:8000`. O roteiro
  `docs/tls_iis_arr.md` descreve pre-requisitos e configuracao; a existencia
  desses arquivos nao comprova que IIS/ARR esteja instalado ou ativo.

### Testes

Os testes Python usam `unittest` e cobrem autenticacao, permissoes, APIs,
modulos SQE/FQE/Financeiro/Nacionais, planilhas, midia, dashboards, interface e
operacao. Ha testes adicionais em JavaScript/navegador. O inventario de testes
nao equivale a cobertura integral de todas as rotas: valide os fluxos criticos
apos mudancas.

## 9. Seguranca e limites operacionais a conhecer

- O limite de acesso ao servidor e separado das permissoes internas do QAPP.
  Para compartilhar homologacao, use copia isolada e controle de rede; nao basta
  ocultar itens do menu.
- O segredo de sessao tem caminho de migracao opt-in por
  `QAPP_USE_ENV_SECRET=1` e `QAPP_SECRET_KEY` com comprimento valido. Confirme
  a configuracao real do servico antes de expor qualquer ambiente.
- `QAPP_BEHIND_PROXY=1` so deve ser ativado quando Waitress escuta em loopback
  atras do proxy confiavel. Exposto diretamente, cabecalhos encaminhados podem
  ser falsificados.
- O CSP efetivo reforca `frame-ancestors`, `object-src`, `base-uri` e
  `form-action`; uma politica mais ampla esta em `Report-Only` enquanto a UI
  ainda depende de scripts/estilos externos e inline.
- Uploads e banco podem conter dados de negocio, identificadores pessoais,
  fotos, videos e evidencias. `dbfiles/`, `instance/`, `logs/`, `artifacts/`,
  pastas de evidencia e ambientes instalados nao sao codigo-fonte e nao devem
  ser enviados a GitHub sem revisao e autorizacao especificas.
- SQLite simplifica a operacao local, mas exige atencao a concorrencia,
  backups consistentes, disco e integridade. O backup por arquivo nao garante
  snapshot atomico entre varios bancos e evidencias.

## 10. Onde continuar a leitura

| Pergunta | Arquivo para comecar |
|---|---|
| Como a aplicacao sobe? | [`run.py`](../run.py), [`app/__init__.py`](../app/__init__.py) |
| Como ambiente, logs e health funcionam? | [`app/operations.py`](../app/operations.py), [`config/`](../config/) |
| Como login e permissoes funcionam? | [`app/routes/auth.py`](../app/routes/auth.py), [`app/auth_security.py`](../app/auth_security.py), [`app/access_control.py`](../app/access_control.py), [`app/nav.py`](../app/nav.py) |
| Onde estao bancos e schemas iniciais? | [`app/db_sqlite.py`](../app/db_sqlite.py), [`README_tabelas.md`](../README_tabelas.md) |
| Como rastrear um fluxo especifico? | `app/routes/<dominio>/...` e o teste correspondente em `tests/` |
| Como evidencias sao entregues? | [`app/evidence_media.py`](../app/evidence_media.py) e as rotas de upload/consulta |
| Como operar backup/homologacao? | [`docs/operacao_qapp_etapa1.md`](./operacao_qapp_etapa1.md), [`scripts/homologate_qapp.py`](../scripts/homologate_qapp.py) |
| Como IIS/HTTPS foi planejado? | [`docs/tls_iis_arr.md`](./tls_iis_arr.md), [`deploy/iis/web.config`](../deploy/iis/web.config) |
