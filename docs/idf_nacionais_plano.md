# Fechamento do IDF Nacional no QAPP — análise e plano de implementação

Preparado em 10/11/2026. Fonte analisada: `Z:\D-NACIONAIS\Planilha de fechamento do IDF` (somente leitura).
Nenhum código do QAPP foi alterado. Este documento serve de base para a implementação.

---

## 1. Como o processo funciona hoje

### 1.1 Resultado final
Todo mês o SQE fecha o **IDF (Índice de Desempenho de Fornecedores)** de cerca de 40 fornecedores nacionais.
Cada fornecedor tem uma planilha oficial no Q:

`Q:\Compras Produtivas\18. IDF\CAOA Chery - Anápolis\2026\F0803002 - Índice de Desempenho de Fornecedores - <FORNECEDOR>.xlsx`

E existe um consolidado, `BASE DE DADOS E GRÁFICOS - IDF CAOA CHERY OFICIAL`, com o ranking e a média geral.
O consolidado lê a célula `<aba fornecedor>!<mês>10` de cada planilha por meio de links externos.

### 1.2 Estrutura da planilha F0803002 (por fornecedor)

| Aba | Entrada mensal (colunas Jan→Dez) | Fórmula |
|---|---|---|
| **IQ** | L4 Peças produzidas · L5 Peças com NC · L6 Retorno de campo (colunas C…N) | `IQ% = (1 − (NC + Retorno)/Produzidas) × 100`; vazio se Produzidas = 0 |
| **IRNC** | L5 Não respondida / Em processo / Encerrada (3 colunas por mês: C:E Jan … AA:AC Set … AJ:AL Dez) · L7 Parada de linha/Recall | `IRNC% = (0·NR + 0,5·EP + 1·Enc)/Total × 100`; × 0,75 se houver parada; 100 se Total = 0 |
| **IE** | Lotes recebidos e NOK por motivo (Prazo, Quantidade, Doc fiscal, Embalagem): 2 colunas por mês | `IE% = Aprovados/Recebidos × 100`; "100" se vazio |
| **ISG** | B3…M3 (Jan…Dez) | Tabela: sem certificação 0; plano de ação 25; auditoria aprovada 50; ISO 9001 / IATF 16949 (± ISO 14001) 100 |
| **IGF** | C1–C3, D1–D3, R1 (Compras) | `IGF = média(C)·0,5 + média(D)·0,3 + R1·0,2`; 95 se vazio |
| **<FORNECEDOR>** (resumo) | — | `IDF% = (3·IQ + 2·IE + ISG + 2·IRNC + 2·IGF) / 10`; meta 95 |

### 1.3 Motor atual (`Fechamento do IDF.xlsm`, Power Query + fórmulas + VBA)

Bases (exportadas para `IDF_SQE_DATA\`):

| Base | Origem | Uso |
|---|---|---|
| `BD - Master List-Nacional - Registro` | Lista SharePoint SQE2 (RNC/AQ nacionais, 65 colunas) | Contagem de RNC/AQ e status |
| `Master List-Nacional - Frequencia 2023` | Lista SharePoint | Quantidade reclamada por ocorrência/mês → Peças com NC |
| `Veículos Produzidos` (Report (n).xlsx) | Relatório de movimentação (OP, VIN, Data, Endereço, Produto…) | Veículos produzidos por família/mês |
| `BOM.csv` (aba Bill of materials) | Mantida manualmente | Qtd/veículo por PN, fornecedor e versão |
| `FORNECEDOR.csv` | Lista SharePoint de cadastro | Certificações (ISG) |
| `LISTA_IDF.csv` | Varredura da pasta Q: | Carteira oficial: fornecedor ↔ planilha |

Regras implementadas (estas são as que o QAPP precisa reproduzir):

1. **Status p/ IDF** (Power Query): `2- Contenção ≠ Done` → *Não Respondido*; senão `3 - Retorno de 8D ≠ Done` → *Em Andamento*; senão *Concluído*. Filtra `Ano = 2026`. Deduplica por `RNC/AQ2` e mantém a primeira linha.
2. **Contagens por fornecedor** (aba `IDF - CHERY`, Tabela8):
   AQ e RNC no mês · Não respondida no mês e acumulada (AC) · Em processo (AC) · Encerrada no mês e AC · Total do ano = AC NR + AC EP + AC Enc.
3. **Veículos produzidos**: VIN único + `Endereço = LIBERAÇÃO FINAL` (VBA). A família vem do texto do Produto: TIGGO 8→T1A, TIGGO 7→T1E, TIGGO 5X→T19, UNI-T→UNI-T, CS75→C928.
4. **Peças produzidas**: para cada PN da BOM, a qtd/veículo da família é o **máximo** entre as versões da família (ex.: T19 = máx de ICE HIGH, HIGH2, 48V, LOW), multiplicado pelos veículos da família no mês e somado por fornecedor.
5. **Peças com NC**: soma da `Qtt Reclamada` da Frequência no mês, para as RNC/AQ do ano do fornecedor.
6. **ISG**: coluna de certificação do cadastro; vazio ou não encontrado = "Não". Na prática a decisão do mês sai como `ATUALIZAR_ISG_100`.
7. **Proteção**: o VBA `IDF_SQE_Criar_Snapshot_IDF` copia as 40 planilhas, o consolidado e os CSVs para `IDF_SQE_HISTORICO\<ano>\<mês>\<carimbo>_ANTES_ATUALIZACAO`, com manifesto. Se o snapshot falhar, a atualização fica bloqueada.
8. **Fluxo de decisão**: pré-fechamento → validação (PRONTO/VALIDAR) → arquivo de comando (`_COMANDOS_IDF\IDF_COMANDO_<carimbo>.csv`, com decisão ATUALIZAR / VALIDAR / ATUALIZAR_ISG_100) → simulação célula a célula (`IDF_SQE_SIMULACAO`). **A escrita no Q: ainda está bloqueada.**

Também existe um protótipo HTML (`IDF_SQE_v3.6_LEVE`), com os JS ausentes na pasta. Ele aponta a direção pretendida: dashboard, indicador RNC, ficha por PN, BOM, fornecedores, produção, fechamento e dossiê do fornecedor.

### 1.4 Reconciliação feita nesta análise (setembro/2026)
Recalculei as Peças produzidas a partir de `Veículos Produzidos 2026.csv` + `BOM.csv` e bati com o comando de 14/10:
3M 31,238 ✔ · APTIV 6.334 ✔ · MARELLI 19.002 ✔ · SAINT GOBAIN 46.728 ✔ · TORO 228.586 ✔.
AXALTA 239.238,337 = Chery 225.468,388 + Changan 13.769,949 ✔. Ou seja, o comando somou também UNI-T/C928.
As regras acima reproduzem os números do processo atual.

---

## 2. Divergências encontradas (decidir antes de codificar)

| # | Ponto | Evidência | Proposta |
|---|---|---|---|
| D1 | **Peças produzidas: só Chery ou Chery + Changan?** | Planilha (`CHERY - Dados`) usa só T19/T1E/T1A; o comando/HTML somou UNI-T e C928 (AXALTA 225.468 × 239.238) | Parâmetro por fechamento; padrão a definir pelo usuário |
| D2 | "Em processo" **mensal** sem filtro de mês | `IDF - CHERY!F7` = mesma fórmula do AC (G7) | Calcular mensal de verdade; mostrar os dois |
| D3 | AQ nunca bate pelo rótulo | Fórmula procura `"Alerta de Qualidade"`; o CSV traz `ALERTAS DA QUALIDADE` | Normalizar categoria (RNC / AQ) na importação |
| D4 | Coluna RNC do comando parece anual | Saint Gobain: comando 69 × 2 RNCs em set/2026 no Registro | Calcular mensal e AC separados e exibir os dois |
| D5 | **Qual valor vai para o mês no IRNC (mensal ou AC)?** | Métrica diz "(acumulado)"; comando grava AC | Confirmar; padrão sugerido = AC |
| D6 | Simulação grava em colunas erradas | Set/IRNC simulado em AC5:AE5 (correto AA5:AC5); ISG em K3 (Set = J3) | Mapa de células fixo e testado por mês |
| D7 | IDF anual usa outra fórmula | Mensal: `/10` com IRNC×2; anual P10: `/9` com IRNC×1 | Confirmar com o dono do formulário; QAPP não reproduz a anual sem aval |
| D8 | IE de dezembro aponta para novembro | `O6 = IE!W11` | Apenas registrar; não afeta o mensal |
| D9 | Famílias fora da BOM | C655 (2.977 VINs) e "Não identificado" (492) | Exibir como "sem BOM"; não descartar em silêncio |
| D10 | RNC/AQ2 duplicado | 6 chaves repetidas no Registro (413 linhas) | Chave real + relatório de duplicatas, sem apagar em silêncio |
| D11 | Retorno de campo sem fonte | Simulação: "sem fonte validada" | Lançamento manual com auditoria até existir fonte |
| D12 | Nomes de fornecedor diferentes por base | "Marelli", "Pirelli Pneus LTDA", "BOSCH (flex)" ↔ "BOSCH FLEX" | Tabela de aliases mantida na tela |
| D13 | Tiggo 7 Pro 48V ADAS fora do T1E no CSV do protótipo | 492 VINs (fev–jun) com Familia "Não identificado" no CSV; pela regra do Power Query (Produto contém TIGGO 7) são T1E | QAPP segue a regra do Power Query (setembro não muda) |
| D14 | Nome do ponto final mudou nos relatórios | Reports até set/2026: Endereço "KEEPER FINAL SUV"; depois "LIBERAÇÃO FINAL". O VBA só aceita o segundo | QAPP aceita os dois; Reports brutos reproduzem o CSV tratado de jan–set exatamente |
| D15 | "Bosch" no Registro/Frequência sem distinguir flex/wiper | 3 RNC/AQ e 4 ocorrências com fornecedor "Bosch" | Correspondência manual na tela (ou por PN na Fase 2) |

---

## 3. Proposta no QAPP

### 3.1 Onde fica
- Sistema **Nacionais** (grupo Qualidade, sigla BR), novo menu **Fechamento IDF** em `app/nav.py`:
  - *Bases IDF*: importação e saúde das bases
  - *Fornecedores IDF*: carteira, aliases e certificações
  - *Fechamento IDF*: pré-fechamento, validação e publicação
  - *Indicadores IDF*: ranking, histórico mensal e dossiê do fornecedor
- Código: `app/routes/nacionais/idf.py` (rotas finas) e `app/idf_nacional.py` (regras puras e testáveis, no padrão de `app/supplier_quality.py`).
- Banco: bind `nacionais` (`dbfiles/nacionais/app.db`, já resolvido em `app/db_sqlite.py`). Schema por `ensure_idf_tables()`, idempotente, com `get_schema_lock`.
- Permissões: `ENDPOINT_ACCESS` existente, com ação separada da visualização:
  - ver: acesso à página
  - importar / calcular / editar manuais: *Interagir*
  - validar / publicar / reabrir: nível Avançado na página

### 3.2 Tabelas (prefixo `idf_`)
| Tabela | Conteúdo | Chave / regra |
|---|---|---|
| `idf_import_lote` | arquivo, tipo, sha256, linhas lidas/aceitas/rejeitadas, avisos, usuário, data | Bloqueia reimportação idêntica pelo sha256 |
| `idf_rnc` | RNC/AQ2, ID_APP (NBR), data, ano, mês, fornecedor bruto/chave, PN, categoria normalizada (RNC/AQ), qtd, contenção, 8D, `status_idf` derivado, lote | Upsert por RNC/AQ2; duplicatas vão para o relatório |
| `idf_rnc_frequencia` | RNC/AQ2, data, mês, qtd reclamada, fornecedor, PN | Substitui o conjunto inteiro a cada importação, em uma transação (é um export de lista) |
| `idf_producao_vin` | VIN, data, ano, mês, família, produto, OP, arquivo de origem | Upsert por VIN; só LIBERAÇÃO FINAL; família pela regra do item 1.3 |
| `idf_bom` / `idf_bom_qtd` | PN, descrição, unidade, fornecedor; qtd por versão e família | Versão por importação (`vigente_desde`) para o fechamento usar a BOM do mês |
| `idf_fornecedor` | chave, nome de exibição, arquivo/caminho da planilha oficial, ativo | Carteira = LISTA_IDF |
| `idf_fornecedor_alias` | alias normalizado → fornecedor | Usada por RNC, BOM e cadastro |
| `idf_fornecedor_cert` | tipo (IATF, ISO 9001, ISO 14001, outra), validade, situação ISG | **Não importar contatos, e-mails ou telefones** do FORNECEDOR.csv |
| `idf_fechamento` | ano, mês, status (RASCUNHO → CALCULADO → VALIDADO → PUBLICADO → REABERTO), parâmetros (D1/D5), lotes usados, versão da regra, auditoria | UNIQUE(ano, mês) |
| `idf_fechamento_item` | por fornecedor: todas as contagens, peças, ISG, IE, IGF, IQ%, IRNC%, IDF%, validação, observação, memória de cálculo (JSON) | Campos manuais com usuário/data; derivados só no backend |

Integrações já existentes que agregam valor:
- **ID_APP = NBR** de `id_ckd` (SQE › Reclamações; já lido em Nacionais › Registros de BQR). O detalhe da RNC pode abrir o BQR com evidências.
- `job_nacionais` (Job Allotment) traz PN e fornecedor: serve para conferir fornecedor e PN da BOM.

### 3.3 Fluxo do usuário
1. **Bases IDF**: upload múltiplo (CSV/XLSX). O tipo é reconhecido pelo cabeçalho, não pelo nome; encoding UTF-8, UTF-8-BOM e UTF-16 tratados. Relatório por base com linhas, rejeições, duplicatas, fornecedores sem alias e famílias sem BOM. Os Reports de veículos entram no formato bruto, e o QAPP aplica o filtro de LIBERAÇÃO FINAL (dispensa o VBA de produção).
2. **Fechamento IDF** (mês/ano): *Calcular pré-fechamento* → tabela por fornecedor no modelo da aba `IDF - CHERY`. Filtros Validação/RNC/AQ; drill-down das RNC, peças por PN×família e veículos. Ajustes manuais (IE, IGF, Retorno de campo, ISG excepcional) exigem justificativa.
3. **Validar** congela as entradas e grava `idf_fechamento_item` com a memória de cálculo. **Reabrir** mantém o histórico.
4. **Publicar** (ver 3.4) e **Indicadores**: ranking do mês, média geral × meta 95, série Jan–Dez por fornecedor e dossiê com RNCs, PNs, certificações e validade.
5. **Exportação XLSX** do fechamento filtrado inteiro, com proteção contra fórmula em texto e datas `DD/MM/YYYY`.

### 3.4 Gravação nas planilhas oficiais do Q: — recomendação
As F0803002 têm **5 gráficos e 1 imagem**. O openpyxl descarta gráficos ao salvar, então **o servidor não deve editar essas planilhas diretamente**. Além disso, o serviço Waitress dificilmente enxerga a unidade mapeada Q:.

Proposta:
- O QAPP gera o **arquivo de comando** já validado (mesmo layout de `_COMANDOS_IDF`), mais um **mapa de células por mês**: IQ linhas 4–6, coluna C+(m−1); IRNC linha 5, colunas 3m…3m+2; ISG linha 3, coluna B+(m−1). Todos os valores vêm do QAPP.
- Um **VBA executor** na estação do usuário: snapshot obrigatório (o que já existe) → grava só as células de entrada → relê e confere → manifesto. Os gráficos ficam intactos. O QAPP registra a publicação quando recebe o manifesto de volta.
- O consolidado continua atualizando pelos links. A tela Indicadores do QAPP passa a ser a fonte de consulta.

### 3.5 Fases

**Fase 1 implementada em 10/11/2026** (sem ativação em produção; o serviço precisa ser reiniciado para carregar as rotas):
`app/idf_nacional.py`, `app/routes/nacionais/idf.py`, `templates/nacionais/idf/bases.html`,
`static/js/nacionais/idf_bases.js`, `tests/test_idf_nacional.py`, menu Nacionais › Fechamento IDF › Bases IDF.
Validação com cópia das bases reais em banco temporário:
- produção jan–set idêntica entre os Reports brutos e o CSV tratado;
- setembro: T19 914 · T1E 5.276 · T1A 144 · UNI-T 415 · C928 576;
- Registro: 413 linhas, 7 RNC/AQ2 repetidos, 80 RNC e 2 AQ em 2026;
- Frequência: 63 linhas sem RNC/AQ2 ignoradas.

| Fase | Entrega | Critério de aceite |
|---|---|---|
| 1 | Schema + importadores (RNC, Frequência, Veículos, BOM, LISTA_IDF, certificações) + tela Bases | Contagens iguais às do CSV; duplicatas e aliases reportados |
| 2 | Motor de cálculo + Pré-fechamento + exportação | Setembro/2026 bate com o comando de 14/10 (com D1–D5 decididos) |
| 3 | Validação/reabertura, manuais com auditoria, arquivo de comando + VBA executor | Simulação célula a célula correta para todos os meses (D6) |
| 4 | Indicadores: ranking, série anual, dossiê, link com NBR | Média geral confere com o consolidado oficial |

### 3.5.1 Fase 3 implementada em 10/11/2026

**Status do mês.** Os estados são ABERTO → VALIDADO → PUBLICADO, com reabertura motivada. Ficam nas tabelas `idf_fechamento`, `idf_fechamento_ajuste`, `idf_fechamento_versao`, `idf_fechamento_item` e `idf_fechamento_evento`, no bind `nacionais`. A regra está em `app/idf_fechamento_controle.py`.
- **ABERTO:** cálculo ao vivo + ajustes ativos.
  - Os 8 campos de célula podem ser ajustados, sempre com justificativa de ao menos 10 caracteres.
  - "Aceite de pendências" também exige justificativa.
  - Um ajuste de peças produzidas resolve a pendência de BOM/produção.
  - Toda criação ou remoção de ajuste fica no histórico.
- **Validar:** exige todos os fornecedores PRONTO e congela uma versão numerada. A versão guarda itens, células, memória de cálculo e as entradas usadas (lotes importados, veículos, versão da BOM, ajustes).
  - Importações posteriores não mudam a versão congelada.
  - A tela mostra quais valores divergem do cálculo atual das bases.
- **Comando:** CSV UTF-8 `IDF_QAPP_COMANDO_<ano>_<mm>_v<n>.csv`, com uma linha por célula. A coluna `Verificacao` traz o cabeçalho do mês (`IQ!K3=Set`, `IRNC!AA3=Set`, `ISG!J2=Set`). O mapa de células corrige o deslocamento da simulação antiga (D6).
- **Executor VBA:** `scripts/vba/IDF_QAPP_Executor.bas`, também baixável na tela.
  - **Simular:** abre as planilhas somente leitura e confere tudo.
  - **Aplicar:** faz snapshot obrigatório em `IDF_SQE_HISTORICO\<ano>\<mm>_QAPP\...`, confere a planilha inteira antes de gravar, recusa célula com fórmula ou cabeçalho divergente, grava, salva e relê.
  - Gera manifesto CSV nos dois modos.
- **Registrar manifesto:** o mês só vira PUBLICADO se todas as células voltarem `OK` e iguais ao comando. Manifesto de simulação, célula ausente ou divergente é recusado e registrado.
- **Permissões:**
  - ajustar exige Interagir;
  - validar, reabrir, gerar comando e registrar manifesto exigem Interagir + nível avançado/liderança/alta liderança/administrador (`MANAGE_LEVELS`).

**Validação com dados reais (cópia):** setembro/2026 validado gera 320 células em 40 planilhas. Conferidas em Python contra as 40 F0803002 reais (snapshot 08/10, somente leitura): todas as abas existem, o cabeçalho do mês confere e nenhuma célula de destino tem fórmula. Os cabeçalhos de verificação conferem para os 12 meses.

**Não executado:** o módulo VBA não foi rodado no Excel. O primeiro uso deve ser o **Simular** sobre cópias, e depois o Aplicar.

### 3.6 Testes (isolados, sem `create_app()` sobre dados reais)
- `tests/test_idf_regras.py`: Status p/ IDF, fórmulas IQ/IRNC/IE/IGF/ISG/IDF (inclusive vazios e parada de linha), família por produto, máximo por família, mapa de células.
- `tests/test_idf_importacao.py`: SQLite em memória; encodings, cabeçalhos variantes, duplicatas, reimportação idêntica, aliases.
- Fixture de reconciliação de setembro/2026 com **cópia** das bases em pasta temporária. Os valores esperados são os do item 1.4.
- Autorização: visualização × Interagir × Avançado; respostas JSON com erro em JSON.

---

## 4. Decisões

Decisões confirmadas pelos valores já lançados nas planilhas oficiais (snapshot de 08/10/2026), na Fase 2:
- **D1 – só Chery.** Junho/2026 bate exatamente usando apenas T19/T1E/T1A: EFTEC 104.500,5, HENKEL 21.383,57, PIRELLI 31.608, PETRONAS 87.234,17. Jul/ago ficam a menos de 1% por VINs lançados depois do fechamento. O arquivo de comando de 14/10 somava Changan por engano; o QAPP mostra Changan só como informação.
- **D5 – acumulado.** O IRNC do mês recebe o AC de janeiro até o mês (ex.: Saint Gobain 0/23/0 em mar → 66/1/0 em ago).
- **Peças com NC.** Frequência do mês × RNC/AQ do ano do fornecedor; confere com Henkel (mar 2, jun 6) e Marelli (jun 20).
- **ISG – manter 100** (decisão do usuário em 10/11/2026). As planilhas oficiais têm 100 em todos os meses de 2026.
  - Com IATF 16949 ou ISO 9001 válida no cadastro, a origem é a certificação.
  - Sem certificação válida (cadastro vencido, sem certificação ou fornecedor não localizado), mantém 100 pela prática. A tela marca com * e registra uma observação que não bloqueia a validação.

Ainda pendentes:
1. **D7**: a fórmula anual (`/9`) deve ser reproduzida ou corrigida pelo dono do formulário?
2. **Gravação no Q:**: pelo VBA executor (recomendado) ou só exportação/consulta no QAPP?
3. **IE e IGF**: continuam manuais nas planilhas, ou passam a ser lançados no QAPP (IE poderia vir de Logística/recebimento)?

**Fase 2 implementada em 10/11/2026**: `app/idf_fechamento.py`, `app/routes/nacionais/idf_pre_fechamento.py`,
`templates/nacionais/idf/pre_fechamento.html`, `static/js/nacionais/idf_pre_fechamento.js`,
`tests/test_idf_pre_fechamento.py`; menu Nacionais › Fechamento IDF › Pré-fechamento IDF. Somente leitura.
- **Exportação XLSX:** abas Pré-fechamento, Células do mês, Peças por PN, RNC-AQ e Parâmetros.
- **AC:** considera de janeiro até o mês do fechamento. A planilha atual usava o ano inteiro no momento do cálculo.
