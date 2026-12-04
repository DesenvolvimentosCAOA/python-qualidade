# QAPP UML do Sistema

Este arquivo descreve uma visao de alto nivel da arquitetura do QAPP.
O primeiro diagrama mostra bootstrap, camada web, servicos compartilhados e persistencia.
O segundo diagrama expande todo o dominio SQE em pacotes funcionais, artefatos de interface e bancos relacionados.

```mermaid
classDiagram
  direction TB

  class UsuarioWeb {
    <<external>>
    Navegador / Operador
  }

  class RunPy {
    <<component>>
    run.py
    Flask dev / Waitress prod
    resolve host e inicia servidor
  }

  class CreateApp {
    <<component>>
    app.create_app()
    bootstrap da aplicacao
  }

  class MainBlueprint {
    <<component>>
    app.routes.bp (main)
    login_required
    before_app_request
    controle de acesso
  }

  class AuthRoutes {
    <<component>>
    auth.py
    login logout reset de senha
  }

  class SystemRoutes {
    <<component>>
    system.py
    seletor de sistemas e raiz
  }

  class UserRoutes {
    <<component>>
    usuarios/
    cadastro perfil status online
  }

  class SQERoutes {
    <<component>>
    sqe/
    reclamacoes registros galpao
  }

  class LogisticaRoutes {
    <<component>>
    logistica/
    operacoes e reclamacoes
  }

  class DataRoutes {
    <<component>>
    banco_dados/
    catalogos e repositorios
  }

  class OtherRoutes {
    <<component>>
    dashboards nacionais financeiro
    administrativo salvage fai fqe
    body_shop paint_shop trim_shop
    notificacoes
  }

  class AccessControl {
    <<service>>
    access_control.py
    perfil permissoes RBAC
  }

  class NavConfig {
    <<service>>
    nav.py
    NAV_CONFIG
    SYSTEM_TITLES
    ENDPOINT_ACCESS
  }

  class TimezoneUtils {
    <<service>>
    timezone_utils.py
    horario de Brasilia
  }

  class CoreDb {
    <<database>>
    dbfiles/core/app.db
    auth usuarios resets
  }

  class DomainDbs {
    <<database>>
    dbfiles/<dominio>/*.db
    sqe logistica financeiro
    administrativo salvage
    banco_dados nacionais fqe
  }

  class TemplatesStatic {
    <<artifact>>
    templates/ e static/
    UI HTML CSS JS
  }

  class AssetsFiles {
    <<artifact>>
    assets/ logs/ instance/
    xlsx xlsm imagens apoio
  }

  UsuarioWeb --> RunPy : HTTP
  RunPy --> CreateApp : create_app()
  CreateApp --> MainBlueprint : registra blueprint
  CreateApp --> NavConfig : injeta contexto global
  CreateApp --> CoreDb : init_core()
  CreateApp --> DomainDbs : init_sqe() + binds

  MainBlueprint --> AuthRoutes : despacha rotas
  MainBlueprint --> SystemRoutes : despacha rotas
  MainBlueprint --> UserRoutes : despacha rotas
  MainBlueprint --> SQERoutes : despacha rotas
  MainBlueprint --> LogisticaRoutes : despacha rotas
  MainBlueprint --> DataRoutes : despacha rotas
  MainBlueprint --> OtherRoutes : despacha rotas

  MainBlueprint --> AccessControl : autentica e autoriza
  MainBlueprint --> NavConfig : resolve endpoint e menu
  MainBlueprint --> TimezoneUtils : timestamps e horario

  AuthRoutes --> CoreDb : credenciais e reset
  UserRoutes --> CoreDb : usuarios e sessoes online
  SQERoutes --> DomainDbs : operacoes SQE
  LogisticaRoutes --> DomainDbs : operacoes Logistica
  DataRoutes --> DomainDbs : catalogos e consultas
  OtherRoutes --> DomainDbs : dados por dominio

  AuthRoutes --> TemplatesStatic : renderiza views
  SystemRoutes --> TemplatesStatic : renderiza views
  UserRoutes --> TemplatesStatic : renderiza views
  SQERoutes --> TemplatesStatic : renderiza views
  LogisticaRoutes --> TemplatesStatic : renderiza views
  DataRoutes --> TemplatesStatic : renderiza views
  OtherRoutes --> TemplatesStatic : renderiza views

  DomainDbs --> AssetsFiles : importa e exporta arquivos
  TemplatesStatic --> UsuarioWeb : HTML CSS JS
```

## Leitura rapida

- `run.py` e o ponto de entrada da aplicacao e escolhe Flask em desenvolvimento ou Waitress em producao.
- `create_app()` monta a aplicacao Flask, registra o blueprint principal, inicializa bancos SQLite e injeta navegacao/permissoes no contexto global.
- O blueprint `main` centraliza middlewares e distribui as rotas para os modulos de negocio.
- `access_control.py`, `nav.py` e `timezone_utils.py` formam a camada transversal usada por praticamente todo o sistema.
- A persistencia e distribuida em varios arquivos SQLite por dominio, mantendo `core` para autenticacao e dados compartilhados.
- `templates/` e `static/` compoem a camada de interface web, enquanto `assets/`, `logs/` e `instance/` suportam arquivos operacionais do sistema.

## Escopo do diagrama

Este UML foca em componentes e integracao entre camadas. Ele nao detalha classes internas nem tabelas especificas de cada modulo.

## UML detalhado do SQE

O bloco abaixo detalha o dominio SQE por pacotes ativos. Ele cobre backend, frontend, persistencia e os arquivos legados que ainda existem na arvore, mas nao compoem o fluxo principal.

```mermaid
classDiagram
  direction TB

  class SQEViews {
    <<artifact>>
    templates/sqe/*
    reclamacoes, administrativo,
    registros, galpao,
    insumos e subpartes
  }

  class SQEJs {
    <<artifact>>
    static/js/sqe/*
    reclamacao, registros,
    galpao, administrativo,
    subpartes
  }

  class SQEDb {
    <<database>>
    dbfiles/sqe/app.db
    reclamacoes, id_ckd,
    id_subpartes,
    registros_takttime,
    listas mestras e estoque
  }

  class BancoDadosRef {
    <<database>>
    dbfiles/banco_dados/app.db
    catalogos e referencias
  }

  class LogisticaRef {
    <<database>>
    dbfiles/logistica/app.db
    sync de lista mestra
  }

  class EvidenciasSQE {
    <<artifact>>
    D:/Evidencias/SQE
    fotos e videos
  }

  class FotosComponentes {
    <<artifact>>
    D:/Cadastros/Componente
    fotos de pecas
  }

  class AccessControlSQE {
    <<service>>
    access_control.py
    perfil e permissoes
  }

  class TimezoneSQE {
    <<service>>
    timezone_utils.py
    horario de Brasilia
  }

  class DbFactorySQE {
    <<service>>
    db_sqlite.py
    get_conn('sqe')
    init_sqe()
  }

  class LegacySQE {
    <<artifact>>
    arquivos legados
    administrativo/lista_reposicao.py
    administrativo/lista_melhoria.py
    registros/controle.py
  }

  namespace SQE_Core {
    class SQEIndex {
      <<component>>
      index.py
      portal do sistema
    }

    class SQESubpartes {
      <<component>>
      subpartes.py
      cadastro, estoque,
      movimentacoes e pedidos
    }

    class SQEApiReclamacao {
      <<component>>
      api/reclamacao.py
      CRUD REST de reclamacoes
    }
  }

  namespace SQE_Reclamacoes {
    class ReclamacaoID {
      <<component>>
      reclamacoes/id.py
      CKD, subpartes,
      report-diario e evidencias
    }

    class ReclamacaoEnviadas {
      <<component>>
      reclamacoes/enviadas.py
      fila e historico
    }

    class ReclamacaoPendencias {
      <<component>>
      reclamacoes/pendencias.py
      pendencias operacionais
    }

    class ReclamacaoCancelamento {
      <<component>>
      reclamacoes/cancelamento.py
      workflow de cancelamento
    }

    class ReclamacaoPecas {
      <<component>>
      reclamacoes/pecas.py
      pecas, modelos e vinculos
    }
  }

  namespace SQE_Administrativo {
    class ListaMestra {
      <<component>>
      administrativo/lista_mestra.py
      reposicao e melhoria
    }

    class RegistrosAdmin {
      <<component>>
      administrativo/registros.py
      IDs, auditoria,
      import e export
    }

    class RelatoriosSQE {
      <<component>>
      administrativo/relatorios.py
      Excel, ZIP e status
    }
  }

  namespace SQE_Registros {
    class LancamentoBase {
      <<component>>
      registros/lancamento.py
      base de lancamento
    }

    class CadastroRegistros {
      <<component>>
      registros/cadastro.py
      cadastro e lookup de BQR
    }

    class Inspecao {
      <<component>>
      registros/inspecao.py
      registro de inspecao
    }

    class Retrabalho {
      <<component>>
      registros/retrabalho.py
      registro de retrabalho
    }

    class Amostrais {
      <<component>>
      registros/amostrais.py
      controle amostral
    }

    class ControleAtividades {
      <<component>>
      registros/controle_atividades.py
      dashboard operacional
    }

    class ControleMelhorias {
      <<component>>
      registros/controle_melhorias.py
      dashboard de melhorias
    }

    class DbTaktTime {
      <<component>>
      registros/db_takttime.py
      takt time por atividade
    }
  }

  namespace SQE_Galpao {
    class Coleta {
      <<component>>
      galpao/coleta.py
      coleta de pecas
    }

    class Enderecamento {
      <<component>>
      galpao/enderecamento.py
      localizacao no galpao
    }

    class Entradas {
      <<component>>
      galpao/entradas.py
      entrada de pecas
    }

    class Saidas {
      <<component>>
      galpao/saidas.py
      saida de pecas
    }

    class EstoqueGalpao {
      <<component>>
      galpao/estoque.py
      consulta de estoque
    }

    class Etiquetas {
      <<component>>
      galpao/etiquetas.py
      geracao de etiquetas
    }
  }

  namespace SQE_Insumos {
    class CadastroItem {
      <<component>>
      insumos/cadastro_item.py
      cadastro em manutencao
    }

    class EntradaSaidaInsumos {
      <<component>>
      insumos/entrada_saida.py
      movimentacao de insumos
    }

    class EstoqueArmarios {
      <<component>>
      insumos/estoque_armarios.py
      estoque de armarios
    }
  }

  SQEViews --> SQEJs : carrega scripts
  SQEJs --> SQEApiReclamacao : fetch /api/sqe/*

  SQEIndex --> ReclamacaoID : navega
  SQEIndex --> ListaMestra : navega
  SQEIndex --> Inspecao : navega
  SQEIndex --> Coleta : navega
  SQEIndex --> SQESubpartes : navega

  SQEApiReclamacao --> ReclamacaoID : CRUD de reclamacoes
  SQEApiReclamacao --> ReclamacaoEnviadas : lista e busca
  SQEApiReclamacao --> ReclamacaoPendencias : lista pendencias
  SQEApiReclamacao --> ReclamacaoCancelamento : cancela fluxos
  SQEApiReclamacao --> ReclamacaoPecas : vincula pecas

  ReclamacaoID --> ListaMestra : sincroniza BQR
  ReclamacaoID --> RelatoriosSQE : alimenta relatorios
  ReclamacaoID --> EvidenciasSQE : fotos e videos
  ReclamacaoID --> SQEDb : id_ckd e id_subpartes

  ReclamacaoEnviadas --> SQEDb : consulta reclamacoes
  ReclamacaoPendencias --> SQEDb : consulta pendencias
  ReclamacaoCancelamento --> SQEDb : atualiza status
  ReclamacaoPecas --> SQEDb : consulta vinculacoes

  ListaMestra --> SQEDb : reposicao e melhoria
  ListaMestra --> LogisticaRef : sync de reposicao
  RegistrosAdmin --> ListaMestra : consulta e exclusao de BQR
  RegistrosAdmin --> SQEDb : IDs e auditoria
  RelatoriosSQE --> SQEDb : relatorios_status

  Inspecao --> LancamentoBase : reaproveita base
  Retrabalho --> LancamentoBase : reaproveita base
  Amostrais --> DbTaktTime : consulta takt time
  CadastroRegistros --> ListaMestra : lookup de BQR
  CadastroRegistros --> DbTaktTime : consulta tempos
  LancamentoBase --> SQEDb : registros operacionais
  Inspecao --> SQEDb : grava inspecoes
  Retrabalho --> SQEDb : grava retrabalhos
  Amostrais --> SQEDb : grava amostragens
  ControleAtividades --> SQEDb : consolida indicadores
  ControleMelhorias --> ListaMestra : consolida melhorias
  DbTaktTime --> SQEDb : registros_takttime

  Coleta --> SQEDb : coleta e estoque
  Enderecamento --> SQEDb : localizacao
  Entradas --> SQEDb : entradas
  Saidas --> SQEDb : saidas
  EstoqueGalpao --> SQEDb : consultas
  Etiquetas --> ReclamacaoID : usa id_subpartes
  Etiquetas --> LogisticaRef : integra fluxos
  Etiquetas --> SQEDb : etiquetas e estoque

  SQESubpartes --> SQEDb : estoque, pedidos e movimentacoes
  SQESubpartes --> BancoDadosRef : catalogos e modelos
  SQESubpartes --> FotosComponentes : fotos de componente

  CadastroItem --> SQEDb : cadastro de insumos
  EntradaSaidaInsumos --> SQEDb : entradas e saidas
  EstoqueArmarios --> SQEDb : estoque de armarios

  ReclamacaoID --> AccessControlSQE : permissao
  ListaMestra --> AccessControlSQE : permissao
  LancamentoBase --> TimezoneSQE : timestamps
  ReclamacaoID --> TimezoneSQE : timestamps
  DbFactorySQE --> SQEDb : bootstrap e conexao

  LegacySQE ..> ListaMestra : rotas antigas ou duplicadas
  LegacySQE ..> ControleAtividades : substituido no fluxo atual
```

## Cobertura do SQE neste UML

- Core SQE: `index.py`, `subpartes.py`, `api/reclamacao.py`.
- Reclamacoes: `id.py`, `enviadas.py`, `pendencias.py`, `cancelamento.py`, `pecas.py`.
- Administrativo ativo: `lista_mestra.py`, `registros.py`, `relatorios.py`.
- Registros ativos: `lancamento.py`, `cadastro.py`, `inspecao.py`, `retrabalho.py`, `amostrais.py`, `controle_atividades.py`, `controle_melhorias.py`, `db_takttime.py`.
- Galpao: `coleta.py`, `enderecamento.py`, `entradas.py`, `saidas.py`, `estoque.py`, `etiquetas.py`.
- Insumos: `cadastro_item.py`, `entrada_saida.py`, `estoque_armarios.py`.
- Legado/compatibilidade: `administrativo/lista_reposicao.py`, `administrativo/lista_melhoria.py`, `registros/controle.py`.

## Leitura do SQE

- O fluxo principal de SQE parte do portal `index.py`, distribui para os pacotes funcionais e usa `lista_mestra.py` como um dos eixos de integracao entre reclamacoes, administrativo e dashboards.
- `reclamacoes/id.py` e o modulo mais central do dominio, porque conecta CKD, subpartes, report-diario, evidencias e sincronizacao de BQR.
- O pacote `registros/` compartilha uma base de lancamento e se apoia em `db_takttime.py` e `lista_mestra.py` para enriquecer operacao e indicadores.
- `galpao/` e `insumos/` fecham a malha operacional do SQE, consumindo o banco SQE e, no caso de etiquetas e listas mestras, trocando dados com Logistica e Banco de Dados.
