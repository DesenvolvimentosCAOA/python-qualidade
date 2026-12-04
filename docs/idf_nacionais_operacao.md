# Fechamento IDF nacional — ativação e primeiro uso

Preparado em 10/11/2026. Complementa `docs/idf_nacionais_plano.md` e segue `docs/operacao_qapp_etapa1.md`.

## 1. Situação em 10/11/2026 (levantada sem alterar o serviço)

- **Como o serviço roda:** QAPP via NSSM (`C:\nssm\win64\nssm.exe`), `C:\QAPP\.venv\Scripts\python.exe run.py` em `C:\QAPP`, escutando em `172.16.47.139:8000`.
- **Reinício às 15:23:33:** o serviço foi reiniciado (nssm e Python recriados pelo gerenciador de serviços), **fora da sessão de desenvolvimento**.
  - Como o código é editado direto em `C:\QAPP`, o reinício ativou as Fases 1–3. Os arquivos foram gravados até 15:22.
  - Também entrou o `run.py` alterado em 09/11, se ainda não estava ativo.
- **Conferido depois do reinício:**
  - `/health/live` = 200;
  - as rotas novas respondem 403 sem login (existem e estão protegidas);
  - nenhum 5xx ou exceção em `logs/operations.jsonl`, e `err.log` vazio.
- **Banco de Nacionais:** as 15 tabelas `idf_*` já foram criadas, vazias (alguém abriu as telas). Elas são criadas sob demanda e de forma aditiva; nenhum dado existente foi alterado.
- **Backup:** o diário rodou hoje às 02:23 (`D:\Backup_QAPP\QAPP_20261110T050037_210253Z`).
- **Problema anterior, fora do IDF:** a tarefa de saúde falha em todas as verificações recentes, porque testa `127.0.0.1:8000` e o serviço só escuta em `172.16.47.139`. Tratar à parte.

### Pendente de ativação (precisa de um novo reinício)
Correção feita depois das 15:23: o manifesto do executor passou a trazer o **Caminho** gravado, e o QAPP recusa publicar quando ele difere do comando. Também entrou o modo **Testar em cópia** no executor.
- O executor `.bas` baixado na tela já é o novo (o arquivo é lido do disco a cada download).
- A regra no servidor (Python) só vale depois do próximo reinício.
- **Até lá, não registre no QAPP manifesto gerado por "Testar em cópia".**

## 2. Reinício (janela combinada, PowerShell como Administrador)

O agente não tem privilégio para parar ou iniciar o serviço. Não reinicie fora da janela combinada.

```powershell
# 1. Backup recente (o diário de 02:23 serve se não houve lançamento crítico depois; senão rode antes):
& C:\QAPP\scripts\run_qapp_backup.ps1
# 2. Reinício do serviço
Restart-Service -Name QAPP
# 3. Conferências
Invoke-WebRequest http://172.16.47.139:8000/health/live -UseBasicParsing | Select-Object StatusCode
Get-Content C:\QAPP\logs\err.log -Tail 20
```

Depois: login normal, abrir Nacionais › Fechamento IDF › Bases IDF e Pré-fechamento IDF, e mais uma tela de outro módulo (SQE › Estoque).

### Retorno (se algo der errado)
As Fases 1–3 são aditivas: rotas, telas e tabelas `idf_*` novas, sem alterar as existentes. Para desligar só o IDF:
1. Em `app/routes/nacionais/__init__.py`, comente as linhas `from . import idf` e `from . import idf_pre_fechamento`.
2. Em `app/nav.py`, remova o bloco `'title': 'Fechamento IDF'` e os dois laços `ENDPOINT_ACCESS` do IDF.
3. Reinicie o serviço.

As tabelas `idf_*` podem ficar: nenhuma outra tela as lê. **Não restaure bancos para um retorno só de código.**

## 3. Permissões

- **Administradores** veem e operam tudo.
- **Demais usuários:** liberar em Usuários › acessos as páginas Nacionais › Fechamento IDF › **Bases IDF** e **Pré-fechamento IDF**:
  - Visualizar: consultar e exportar;
  - Interagir: importar bases, corrigir correspondências e ajustar valores.
- **Validar, reabrir, baixar comando e registrar manifesto:** além de Interagir, exigem nível **avançado, liderança, alta liderança ou administrador** (`MANAGE_LEVELS` em `app/routes/nacionais/idf_pre_fechamento.py`).

## 4. Primeira carga (Bases IDF)

Importe de uma vez, de `Z:\D-NACIONAIS\Planilha de fechamento do IDF\IDF_SQE_DATA`:
- `BD - Master List-Nacional - Registro.csv` (ou o `.xlsx` da raiz);
- `Master List-Nacional - Frequencia 2023 (1).csv`;
- `BOM.csv`, `LISTA_IDF.csv` e `FORNECEDOR.csv` (só as certificações são guardadas);
- os relatórios brutos `Veículos Produzidos\Report (n).xlsx`. São cumulativos por VIN: pode reimportar todos, inclusive novos meses. O `Veículos Produzidos 2026.csv` também é aceito.

Depois, na aba **Correspondência**:
- confirme os 7 nomes automáticos: Baterias Moura, Bueno Teixeira, EFTEC Brasil, Petronas, Pirelli, Sika e Tirreno;
- decida o "Bosch" do Registro: flex, wiper ou "não pertence à carteira";
- marque como "não pertence à carteira" os nomes que realmente não são da carteira (FIAMM, por exemplo).

## 5. Primeiro teste do executor (sem tocar no Q:)

1. **Instalar o módulo:** num Excel com macros habilitadas, abra uma pasta de trabalho **pessoal** (nunca uma F0803002). Em Alt+F11 › Arquivo › Importar arquivo, escolha `IDF_QAPP_Executor.bas`, baixado no botão *Executor VBA* da tela.
2. **Validar o mês no QAPP:** Pré-fechamento IDF, mês de teste (ex.: outubro/2026). Resolva ou aceite as pendências com justificativa e clique em **Validar fechamento**. Depois, **Baixar comando**.
3. **`IDF_QAPP_Simular`:** abre as planilhas do Q: **somente leitura** e gera `..._MANIFESTO_SIMULACAO_...csv`. Esperado:
   - todas as linhas `SIMULADO` e nenhuma `ERRO`;
   - `Valor_anterior` mostra o que hoje está na planilha.
4. **`IDF_QAPP_Testar_Em_Copia`:** escolha uma pasta local de teste. O executor cria `IDF_QAPP_TESTE_<data>`, copia as planilhas, grava e relê lá. Abra 2 ou 3 cópias e confira:
   - IQ/IRNC/ISG do mês com os valores do QAPP;
   - IDF% recalculado;
   - **gráficos e imagem intactos**;
   - nenhuma outra célula alterada.
5. **Não registre** o manifesto do teste em cópia. Depois do próximo reinício, o QAPP o recusa de qualquer forma.

### Primeira aplicação real (na janela do fechamento)
1. Rode `IDF_QAPP_Aplicar` com o comando da versão validada. O executor:
   - pede confirmação;
   - copia **todas** as planilhas para `IDF_SQE_HISTORICO\<ano>\<mm>_QAPP\<data>_v<n>_ANTES_GRAVACAO`;
   - confere cada planilha inteira antes de gravar;
   - grava, salva e relê.
2. Planilhas em uso por outra pessoa ficam `ERRO` e não são gravadas. Peça para fecharem e rode de novo: o comando é idempotente.
3. Em **Registrar manifesto**, envie `..._MANIFESTO_APLICACAO_...csv`. Com todas as células OK, o mês vira **Publicado**.
4. **Para desfazer:** copie de volta as planilhas da pasta `..._ANTES_GRAVACAO\PLANILHAS_IDF` e **reabra** o mês no QAPP, informando o motivo.

O módulo VBA foi revisado e testado só por análise estática e testes de consistência com o QAPP; ainda **não rodou no Excel**. Por isso, siga a ordem Simular → Testar em cópia → Aplicar.
