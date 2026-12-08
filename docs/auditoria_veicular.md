# Auditoria (auditoria veicular FAI)

Sistema **Auditoria**, no grupo Processo, depois de Trim Shop (`app/nav.py`: `SYSTEM_TITLES`, `NAV_CONFIG`, `SYSTEM_META`, `SYSTEM_GROUPS`).
É o AUDIT_FINAL (servidor próprio + PostgreSQL) portado para o padrão do QAPP, por etapas.

## O que já existe (etapa 1: base)

| Peça | Onde |
|---|---|
| Banco SQLite próprio (bind `audit_veicular`, `dbfiles/audit_veicular/app.db`) | `app/db_sqlite.py`, `app/schema/schema_audit_veicular.py` |
| Cadastros iniciais (6 modelos, 4 cores, 11 departamentos, parâmetros e metas, 44 peças com zona/sequência, 18 tipos de defeito, 149 pontos de medição, 19 características e 104 limites) | `app/schema/audit_veicular_dados.sql` (carregado só com o banco vazio; **não** traz os veículos TESTE001–018 nem as medições fictícias do original) |
| Regras que eram gatilhos do PostgreSQL | `app/services/audit_veicular/regras.py` |
| Tela inicial do sistema | `app/routes/audit_veicular/index.py` (`/auditoria`) |
| Ícone | `static/img/system-icon/sistema_aud.png` (provisório; troque pelo definitivo e rode `scripts/build_system_icon_thumbs.py`) |

Regras portadas e testadas (`tests/test_audit_veicular_regras.py`): score e nota por fase (PP1/PP2/PP3/SOP), ação só nasce ao fechar a
auditoria (reaberta e fechada de novo não cria ações), fechamento automático (quinta 16h, Brasília), defeitos falados pendentes
bloqueiam o fechamento manual, veredito da medição pelo limite mais específico, fluxo da ação ABERTA → EM ANDAMENTO → CONCLUÍDA com
prazo fixo de 5 dias e histórico.

## Telas e permissões (etapa 2)

| Página (matriz de acessos) | O que faz | Visualizar / Interagir |
|---|---|---|
| Auditoria › Auditorias (`/auditoria/auditorias`) | Cartões dos veículos (BARCODE/VIN, foto por modelo e cor), abrir ou cadastrar veículo e sua auditoria única | consultar / lançar veículo e defeito, fechar e reabrir |
| Veículo (`/auditoria/veiculo/<id>`, herda a anterior) | Pontos, nota, defeitos com foto, novo defeito, fechar e reabrir a auditoria | idem |
| Auditoria › Plano de Ação (`/auditoria/plano-de-acao`) | Lista e filtros, contenção, ação definitiva, S/O/D, andamento, anexos e histórico | consultar / preencher o plano |
| Regra especial "Auditoria: definir grupo e responsável da ação" | Trocar grupo e responsável (antes: só auditor e administrador) | liberada em Usuários › Acessos |

### Grupo, setor e estação (quem responde pela ação)

- Cada departamento tem **Setor** e **Estação** (Auditoria › Cadastros › Departamentos), que apontam para o cadastro de usuários do QAPP.
  O mapa inicial (BODY → BODY SHOP/BODY, PAINT, FA → TRIM SHOP/TRIM, FAI…) é semeado uma única vez; depois vale o que está no cadastro.
- **Lançamento do defeito** (formulário Novo defeito) tem três campos ligados ao departamento escolhido:
  **Turno** (obrigatório, 1°/2°/3°, escolhido pelo auditor: um auditor lança todos os defeitos de uma vez, então a hora do lançamento não vale),
  **Responsável do setor** (obrigatório quando o grupo tem usuários cadastrados no setor; vem sugerido) e **Responsável da Qualidade** (opcional,
  porque há falhas que a Qualidade não avalia). A tela guarda o último turno escolhido para os próximos defeitos.
- **Responsável do setor**: usuários cujo setor é o do grupo (se o departamento não tem setor, os da estação). **Responsável da Qualidade**:
  usuários do setor QUALIDADE QA da estação do departamento (Cadastros › Departamentos); departamento sem estação, toda a Qualidade, sem direcionar a ninguém. Nas duas listas, primeiro os do turno escolhido,
  depois os sem turno fixo (ADM, 12*36, vazio) e por último os de outro turno. Grava matrícula e nome.
- A ação nasce com esses dados copiados do defeito (se o defeito ficou sem responsável do setor, o sistema sugere um). No Plano de Ação, os dois
  podem ser trocados por quem tem a regra especial de designar; o da Qualidade pode ficar vazio.
- **Departamentos** (Cadastros): o botão **Salvar todas alterações (N)** no topo da aba grava de uma vez todas as linhas que você mexeu (ficam marcadas em amarelo); é tudo ou nada: se uma linha for inválida, nenhuma é gravada e o aviso diz qual. O botão "Salvar" de cada linha continua existindo. qualquer um com Interagir edita tetos, tipo, grupo, setor e estação. **Administrador** também cria departamento (botão "Novo departamento": código, nome, tetos, tipo, grupo, setor, estação) e altera o nome; o código não muda. O `audit_veicular_dados.sql` só é lido quando o banco está vazio, então departamentos novos entram por essa tela.
- **Início** (`/auditoria`, também aberto por `/system/auditoria`): painel do dia com meta do ano, indicadores, auditorias abertas, o que precisa de atenção, ações do meu grupo e gráficos (auditorias por mês e score das últimas).
- **Detalhe do defeito**: tocar no pino do carro 3D ou no defeito da lista abre foto, peça, tipo, pontuação, turno, responsáveis e a ação.
- **Para mim** (Plano de Ação): ações do meu grupo (meu setor/estação) ou com a minha matrícula. O sino "Ações da Auditoria" conta as não concluídas
  desse mesmo recorte (segue a permissão da página; o usuário pode desligar em Perfil › Notificações).
- **Quem pode atuar**: contenção, ação, S/O/D, andamento, comentários e anexos exigem Interagir no Plano de Ação **ou** ser do setor/estação do
  grupo da ação (a página ainda precisa estar liberada para ver). Designar (grupo/responsável) continua só pela regra especial acima.
- As auditorias com prazo vencido (quinta 16h) são fechadas na primeira abertura de tela após o prazo, no máximo a cada 10 minutos (não há agendador).
- Estações novas: `app/common/estacoes.py` (`ESTACOES_POR_SETOR`); precisa reiniciar o QAPP.

- Todo defeito novo exige foto; a tela converte para WEBP (até 1600 px) e o servidor só aceita WEBP (conteúdo conferido, até 10 MB).
  Anexos do plano: WEBP, PDF, Excel, Word ou CSV. Arquivos em `instance/audit_veicular_fotos` (override `QAPP_AUDIT_PHOTO_DIR`).
- O sistema desativa defeitos em vez de apagar. Ação concluída e auditoria fechada ficam só para consulta.
- Código: `app/routes/audit_veicular/` (rotas), `app/services/audit_veicular/consultas.py` e `regras.py`, `templates/audit_veicular/`,
  `static/js/audit_veicular/`, `static/css/audit_veicular.css`. Testes: `tests/test_audit_veicular_*.py`.

## Testes técnicos (etapa 3)

`/auditoria/veiculo/<id>/testes` (botão "Testes técnicos" no veículo; herda a permissão da página Auditorias): uma aba por processo
(Gap, Flush, Camada, Cor, Alastramento, Torque, Air leakage, Fechamento de porta) e o Naked test.
- Cada campo mostra o limite vigente (item, lado, cor, orientação e modelo, nessa ordem de especificidade) e já marca OK/NOK ao digitar;
  o servidor grava o veredito com o limite da data da medição. Aprovação no padrão do BI (dentro do limite ÷ com limite; Gap soma o paralelismo LH × RH).
- Com a auditoria fechada o que já foi lançado fica só para consulta; teste ainda pendente pode ser lançado.
- Código: `app/services/audit_veicular/medicoes.py`, `app/routes/audit_veicular/testes.py`, `static/js/audit_veicular/testes.js`.
- Não portado: máscara do carro nas medições e "colar da planilha" (o original também deixa a máscara desligada).

## Cadastros e regras (etapa 4)

Página **Auditoria › Cadastros** (`/auditoria/cadastros`; "Interagir" na matriz = pode alterar). Abas: metas anuais, parâmetros e metas dos processos,
teto de demérito por fase (PP1/PP2/PP3/SOP), departamentos (tetos por fase, tipo e grupo responsável), tipos de defeito, peças (região 1–16 e
sequência, número tipo 1.1, reordenar, desativar), pontos de medição com seus limites (código automático e editável; renomear leva o código
a limites e medições) e o **histórico de alterações** (campo, antes, depois e quem mudou).
Limites são versionados: alterar encerra o atual e cria outro a partir de hoje; medições antigas mantêm o limite da época.
Código: `app/services/audit_veicular/cadastros_admin.py`, `app/routes/audit_veicular/cadastros.py`, `static/js/audit_veicular/cadastros.js`.

## Análises e relatório (etapa 5)

- **Auditoria › Análises** (`/auditoria/analises`), com filtros de período, marca e modelo: Resultados (aprovação por processo contra a meta, quadro de nota por modelo e mês,
  auditorias realizadas × meta do ano, demérito por departamento × teto da fase), Tendências, Pareto (por peça, tipo, departamento, classe ou modelo; pontos ou ocorrências),
  Pontos de medição (aprovação e pontos mais críticos por processo), Defeitos por peça e Plano de ação (tempo médio, dentro do prazo, aging, por grupo).
  Números calculados no servidor (`app/services/audit_veicular/analises.py`); gráficos em SVG (`static/js/audit_veicular/graficos.js`).
- **Relatório de impressão** (`/auditoria/veiculo/<id>/relatorio`, botão "Relatório" no veículo): resultado geral, demérito por departamento, naked test, defeitos e ações
  e pontos fora do limite do último lançamento de cada teste; o botão Imprimir esconde menus e usa o layout de papel.
- Fora por enquanto: mapa de calor das medições (a máscara do carro está desligada no original) e o mapa dos defeitos no carro 3D.

## Carros 3D (etapa 6)

Portados do original sem alterar a lógica (`static/audit3d/js/`: `carro3d.js`, `carro_glb.js`, `carro_unit.js`, `carro_unik.js`, `carro_tiggo7.js`, `carro_tiggo8.js`, `cofre_unit.js`;
biblioteca three.js em `static/audit3d/three/`; modelos em `static/audit3d/modelos3d/`, 33 MB). Só os caminhos dos arquivos foram trocados por absolutos do QAPP.

| Modelo | Carro 3D |
|---|---|
| S202 (UNI-T) | `unit.glb` (portas, tampa e capô abrem; interior e cofre clicáveis; cores GRB, WAP, BLP, BLU) |
| T18 (TIGGO 8) | `tiggo8.fbx` |
| T1E (TIGGO 7) | `tiggo7.glb` |
| C655, C928, T19 | UNI-K genérico (`unik.glb`) com o aviso "Veículo meramente ilustrativo" |

- **No veículo**: o carro fica ao lado da lista de defeitos. "Novo defeito" pede para tocar na peça e depois no ponto do defeito; o formulário abre com a peça e o ponto
  preenchidos (ponto opcional: dá para lançar sem marcar). Os defeitos viram pinos numerados e, ao passar o mouse, mostram um balão com a foto. Botões de vistas e de abrir portas, porta-malas e capô.
- **Análises › Defeitos no carro**: todos os pinos do período no carro (do modelo filtrado ou genérico) e o defeito ao tocar no pino.
- Verificado no navegador com o Tiggo 7: carro carrega, peça escolhida e ponto marcado preenchem o formulário.
- **Licença**: os modelos do UNI-T, UNI-K, Tiggo 7 e Tiggo 8 vêm de arquivos de terceiros sem licença informada (ver LEIAME do AUDIT_FINAL); uso interno, a substituir pelos modelos oficiais da montadora.
  Para trocar um modelo, substitua o arquivo em `static/audit3d/modelos3d/` (se os nomes das partes mudarem, ajuste as regras do `carro_<modelo>.js`).

## Defeitos falados (etapa 7)

Opcional: o botão **Gravar defeitos falados** só aparece no veículo (auditoria aberta) quando a voz está instalada neste servidor.
- **Instalação** (feita em 07/12/2026 neste servidor): `faster-whisper==1.2.1` e dependências fixadas no `requirements.txt` e baixadas no `wheelhouse/` (cp314, win_amd64);
  o modelo Whisper small (cerca de 485 MB) também está no wheelhouse, em `wheelhouse/modelos/voz/small`, e `python scripts/instalar_voz_audit.py` o instala em
  `instance/audit_veicular_modelos/voz/small` (override `QAPP_AUDIT_VOZ_DIR`) sem internet, conferindo o SHA-256 de cada arquivo. Em outro servidor: `pip install --no-index --find-links wheelhouse -r requirements.txt`
  e rodar o script. Sem o modelo no wheelhouse, o script baixa da internet.
- **Como funciona**: o navegador grava o microfone (o QAPP atende em `https://NOME-DO-PC:porta`: 5000 desenvolvimento, 5032 homologação, 8000 produção), converte para WAV 16 kHz e o servidor transcreve (`app/services/audit_veicular/voz.py`);
  o áudio nunca é guardado nem sai da rede. O texto é separado em defeitos ("próximo defeito" divide), e cada um reconhece a peça e o tipo no catálogo
  (`static/js/audit_veicular/voz.js`, lógica igual à do original) e vira um **rascunho** ("Para completar").
- **Completar**: "Completar no carro" abre a peça no 3D, o auditor marca o ponto e o formulário já vem com tipo e texto; ao salvar o rascunho vira defeito.
  "Editar texto" corrige o que foi entendido e "Descartar" apaga o rascunho. Enquanto houver rascunho pendente a auditoria não fecha; no fechamento automático
  os pendentes ficam como "Não completados" e nenhuma ação nasce deles.
- Tabela `rascunho_defeito`. Rotas em `app/routes/audit_veicular/voz.py`.
- Verificado: uma frase sintetizada em pt-BR ("Risco na porta dianteira esquerda. Próximo defeito. Amassado no capô.") foi transcrita corretamente em cerca de 5 s na CPU deste servidor.

## Tradução do texto digitado (etapa 8)

Opcional, como a voz. O texto digitado (nota e descrição do defeito, defeitos falados, naked test, comentários e histórico da ação, contenção e ação definitiva) é traduzido
**neste computador** para português, inglês ou chinês; nada sai pela rede e o original nunca muda (`app/services/audit_veicular/traducao.py`, tabela `traducao_cache`).
- Nas telas Veículo, Testes técnicos e Plano de Ação há um seletor de idioma (aparece só se a tradução estiver instalada); a tradução aparece sob o texto, marcada como
  "tradução automática (aproximada)". A escolha fica guardada no navegador. Entre português e chinês a tradução passa pelo inglês.
- Em **Cadastros**, o botão **Atualizar traduções** traduz de uma vez tudo o que ainda não tem tradução (mostra quantos faltam).
- A tradução automática é aproximada e erra termos de oficina em frases curtas (ex.: "risco" pode virar "risk"); para decidir, confira o original.
- **Instalação** (07/12/2026): `sentencepiece==0.2.3` (CTranslate2 já veio com a voz) no `requirements.txt` e no wheelhouse; os 4 modelos OPUS-MT (cerca de 280 MB, CC-BY 4.0, empacotados pelo Argos)
  em `wheelhouse/modelos/traducao`; `python scripts/instalar_traducao_audit.py` os instala em `instance/audit_veicular_modelos/traducao` (override `QAPP_AUDIT_TRADUCAO_DIR`), conferindo o SHA-256.
- **Telas em inglês e chinês** (etapa 9): o seletor de idioma no alto de cada página do módulo (Português, English, 中文) troca os rótulos, botões, mensagens, tabelas e gráficos.
  A página recarrega; a escolha fica no navegador e vale também para a tradução do texto digitado. Funciona sem os modelos de tradução instalados (o dicionário é local).
  - Dicionário: `static/js/audit_veicular/idiomas.js`, uma frase por linha no formato `português|inglês|chinês` (`{}` = trecho que muda; `{n}` casa só número). A base é o dicionário do
    AUDIT_FINAL (peças, tipos de defeito, processos, status, termos de qualidade) mais as frases das telas deste módulo. Frase sem linha continua em português.
  - Motor: `static/js/audit_veicular/i18n.js` troca o texto depois de montado (inclusive o que o JS desenha depois), só dentro do conteúdo da página; textos digitados (`data-livre`) e
    campos de formulário não mudam. As mensagens (toasts e confirmações) também são traduzidas.
  - Não traduzidos: o menu lateral e a barra do QAPP (seguem em português) e os nomes cadastrados que não estão no dicionário (ex.: descrições de parâmetros novos).
  - Para uma tela nova: escreva o texto em português e acrescente a linha no dicionário. Dica para achar o que faltou: com o idioma em inglês, procure texto ainda em português na página.

## Decisões da migração
- Sem login nem usuários próprios: quem acessa e o que pode fazer vem da matriz de acessos do QAPP (setor, cargo, estações).
- Os níveis do Audit (Visualização, Plano de ação, Auditor, Administrador) viram permissões de página/ação na matriz.
- Fora do banco ficam: fotos e anexos (pasta própria, como Salvage/Chamados), carros 3D, voz (Whisper) e tradução.

## Próximas etapas
(nenhuma: todas as etapas do plano foram feitas)
