# WhatsApp (Configurações)

Integração do QAPP com o WhatsApp para **notificações** e **respostas automáticas** (fluxos com menu numerado).
Atualizado em 08/12/2026.

> **Conexão não oficial.** A ponte usa a biblioteca Baileys (o mesmo protocolo do WhatsApp Web, pareado por QR
> Code). Não é a API oficial da Meta: o número pode ser bloqueado pelo WhatsApp. Use um **número dedicado** ao
> QAPP e mantenha o limite de envio (4 s entre mensagens, no máximo 8 por minuto).

## Onde fica e quem acessa

Sistema **Configurações** (seletor › grupo Sistema), menu **WhatsApp**:

| Página | O que faz |
|---|---|
| Conexão | status, QR Code para parear, reconectar/desconectar, mensagem de teste, últimas 200 mensagens |
| Fluxos de Resposta | cadastro de fluxos: gatilhos + etapas com opções (tecla → próxima etapa ou encerrar), com prévia |
| Respostas Automáticas | liga/desliga, fluxo padrão, mensagem quando não entender, tempo de sessão, quem pode conversar |
| Notificações e Contatos | ativa cada evento e escolhe destinatários; cadastra o WhatsApp de cada usuário |

**Somente administrador**: as páginas e todas as APIs estão com `admin_only` em `app/nav.py`
(`enforce_page_access` recusa no backend) e o sistema inteiro é ocultado para quem não é administrador
(`ADMIN_ONLY_SYSTEMS` em `app/access_control.py`). Conceder a página em Acessos não libera.

## Como funciona

```
run.py ──inicia──► app/services/whatsapp/runtime.py ──Popen──► node whatsapp/server.mjs (127.0.0.1:3101/3102)
                         │  a cada 2 s: GET /inbox                     │  Baileys ⇄ WhatsApp
                         ▼                                              │  fila: 4 s entre envios, máx. 8/min
              fluxos.responder()  → POST /send ────────────────────────┘
telas/notificar() → cliente.py → POST /send
```

- A **ponte Node** (`whatsapp/server.mjs`) só conecta, recebe e envia. Ouve **apenas em 127.0.0.1**, com token
  aleatório gerado a cada início (cabeçalho `x-qapp-token`). Ela **encerra sozinha** quando o processo do QAPP
  termina e é reiniciada pelo QAPP se cair.
- As **regras** (quem pode receber, fluxos, configuração, histórico) ficam no QAPP, em `app/services/whatsapp/`,
  e os dados no banco `core` (tabelas `wa_config`, `wa_fluxos`, `wa_sessoes`, `wa_notificacoes`, `wa_mensagens`,
  criadas por `app/schema/schema_whatsapp.py`) e na coluna `usuarios.telefone_whatsapp`.
- **Limite de envio** (fixo, na fila da ponte): intervalo mínimo de 4 s entre mensagens e no máximo 8 por minuto,
  para tudo que sai (respostas, notificações, testes). Excedente espera na fila (máx. 500).
- **Grupos, status e canais são ignorados**; só conversas individuais com texto.

### Teste x produção

O comportamento segue `QAPP_ENV` do servidor que está rodando:

| | Servidor de testes (`development`, homologação…) | Servidor de produção (`production`) |
|---|---|---|
| Notificações | só para **administradores** com número cadastrado (se o evento estiver ativo) | destinatários configurados no evento |
| Respostas automáticas | só para **administradores** com número | conforme "Quem pode conversar" |
| Porta da ponte | 3102 | 3101 |
| Sessão (pareamento) | `instance/whatsapp/<ambiente>/sessao` | `instance/whatsapp/production/sessao` |

Cada ambiente tem a **sua** sessão: é preciso ler o QR Code em cada um. Os dois ligados no mesmo número contam
como dois aparelhos conectados (o WhatsApp permite até 4). Variáveis: `QAPP_WHATSAPP=0` desliga a ponte,
`QAPP_WHATSAPP_PORT` troca a porta, `QAPP_NODE_EXE` aponta outro `node.exe`. Log da ponte:
`logs/whatsapp_<ambiente>.log`.

A ponte **não** sobe por `create_app()` (testes e scripts não conectam WhatsApp), só pelo `run.py`.

## Instalação sem internet

Tudo fica no `wheelhouse/` (fora do Git, como as wheels):

- `wheelhouse/node/node-v26.14.0-x64.msi` — instalador oficial do Node.js (SHA256
  `15733229f9d24a1f152926ec7fe0ecde91060df53f260eef24ddcb24767237c5`);
- `wheelhouse/npm-cache/` — cache npm com as dependências exatas de `whatsapp/package-lock.json`
  (baileys 7.1.1, pino 10.4.0, qrcode 1.5.4 e dependências).

Não há pacote Python novo (`requirements.txt` só traz a observação).

```powershell
# no servidor, como administrador do Windows (instala o Node se faltar e as dependências da ponte)
powershell -ExecutionPolicy Bypass -File scripts\instalar_whatsapp.ps1
```

Para regenerar o pacote offline numa máquina com internet: `scripts/offline_deps/prepare_wheelhouse.ps1` (também
baixa o MSI do Node e preenche o `npm-cache`).

### Ativar em produção

1. Copiar `wheelhouse/` e o código; rodar `scripts\instalar_whatsapp.ps1`.
2. **Reiniciar o serviço QAPP em janela combinada** (a ponte sobe junto com o `run.py`).
3. Configurações › WhatsApp › Conexão: ler o QR Code com o celular do número dedicado.
4. Cadastrar telefones em Notificações e Contatos; montar fluxos; ligar Respostas Automáticas.

## Fluxos de resposta

Tela **Fluxos de Resposta**: à esquerda o formulário; à direita o **fluxograma** gerado automaticamente das etapas
(somente visualização; clicar num bloco abre a etapa) e a aba **Execuções**.

### Como o fluxo começa

- **Mensagem recebida**: gatilhos (palavras separadas por vírgula); a mensagem inteira precisa ser igual a um
  gatilho (sem diferenciar maiúsculas/acentos). Gatilho sempre reinicia o fluxo. Só inicia com Respostas
  Automáticas ligadas e remetente permitido ("Quem pode conversar").
- **Evento do app** (ex.: *Auditoria fechada*): o QAPP inicia o fluxo sozinho quando o evento acontece.
  Destinatários: **envolvidos do evento** e/ou **usuários fixos** (só quem tem número). Fora de produção, vai só
  para administradores com número. **Prazo para responder** em minutos (0 = tempo de sessão da configuração).
  Quem recebeu um fluxo de evento pode respondê-lo mesmo que não esteja em "Quem pode conversar".

### Etapas

| Tipo | O que faz |
|---|---|
| Informativa | envia a mensagem e segue para a próxima etapa (ou encerra) sem esperar resposta — fluxos só de aviso |
| Menu | envia opções (tecla → próxima etapa ou encerrar); a escolha fica gravada (no campo informado ou no id da etapa) |
| Pergunta | espera resposta livre e grava no **campo** (ex.: `causa_raiz`); depois segue ou encerra |

- **Variáveis** `{nome}` nas mensagens: dados do evento (lista na tela, por evento), `{nome}`/`{matricula}` do
  destinatário e as respostas já dadas (`{causa_raiz}`). Variável desconhecida fica como está.
- Palavras fixas: `menu`/`inicio`/`voltar` (recomeça pelo fluxo padrão), `sair`/`encerrar`/`fim` (encerra).
- Sem gatilho e sem conversa em andamento: **fluxo padrão**; sem ele, a **mensagem quando não entender**.
- **Número desconhecido** nunca recebe resposta.
- As respostas ficam gravadas **no QAPP** (tabela `wa_execucoes`); o WhatsApp não altera outros módulos (status de
  ação etc.). Isso pode ser acrescentado depois, evento a evento, com permissão própria.

### Execuções

Cada vez que um fluxo roda vira uma execução: destinatário, referência do evento (ex.: *Auditoria 12*), status
(em andamento, concluída, expirada, interrompida por outro fluxo, encerrada), caminho e respostas. Na aba
**Execuções**, clicar numa linha destaca no fluxograma o caminho percorrido (verde), a etapa que aguarda resposta
(tracejado) e mostra cada resposta no bloco e numa tabela abaixo.

## Eventos do app

Catálogo em `app/services/whatsapp/eventos.py`. Cada evento pode servir a **fluxos** (`'fluxo': True`) e/ou a
**notificações** de texto simples (`'notificacao': True`).

| Evento | Quando | Envolvidos | Variáveis |
|---|---|---|---|
| `auditoria_fechada` | fechamento manual (Auditorias) e automático (prazo da quinta 16h) | responsáveis e qualidade dos defeitos e das ações | `auditoria_id`, `vin`, `modelo`, `data_auditoria`, `fechamento`, `total_defeitos`, `pontuacao`, `defeitos`, `total_acoes`, `acoes` |

### Como criar um evento para fluxos

1. Em `eventos.py`, acrescente o evento com `chave` permanente, `nome`, `descricao`, `'fluxo': True` e
   `variaveis` ({nome: descrição}, aparecem como botões na tela).
2. Em `app/services/whatsapp/contextos.py`, crie a função que lê os dados (só leitura) e devolve
   `(contexto, envolvidos, referencia)`: `contexto` com as variáveis em texto, `envolvidos` as matrículas ligadas
   ao fato, `referencia` um rótulo legível (ex.: `'Auditoria 12'`).
3. Em `app/services/whatsapp/gatilhos.py`, acrescente a função do evento:

   ```python
   def meu_evento(registro_id: int) -> None:
       disparar_em_segundo_plano('meu_evento', lambda: _contextos.meu_evento(registro_id))
   ```

4. Chame `gatilhos.meu_evento(id)` na rota/serviço **depois do commit** (ver `auditoria_api_fechar`). O disparo
   roda em segundo plano, nunca levanta exceção, não faz nada sem a ponte e só monta o contexto se houver fluxo
   ativo do evento.
5. Em Fluxos de Resposta, crie o fluxo com gatilho **Evento do app**.

### Como criar um evento de notificação (texto simples)

1. Acrescente em `eventos.py` com `'notificacao': True` (padrão quando a chave não existe).
2. Dispare **depois do commit**:

   ```python
   from app.services.whatsapp.notificar import notificar
   notificar('salvage_validacao_pendente', f'Salvage: o ID {id_svg} aguarda validação.')
   ```

   Nunca levanta exceção nem bloqueia quem chamou. Não coloque dados sensíveis no texto.
3. Em **Notificações e Contatos**, ative o evento (nasce desativado) e escolha **Todos com número** ou
   **Usuários específicos**. No servidor de testes, só administradores recebem.

## Arquivos

| Arquivo | Papel |
|---|---|
| `whatsapp/server.mjs`, `whatsapp/package*.json` | ponte Node (Baileys) |
| `app/services/whatsapp/runtime.py` | inicia/reinicia a ponte e lê as mensagens recebidas |
| `app/services/whatsapp/cliente.py` | HTTP para a ponte |
| `app/services/whatsapp/fluxos.py` | motor das mensagens recebidas |
| `app/services/whatsapp/execucoes.py` | execuções: início, avanço, respostas gravadas |
| `app/services/whatsapp/gatilhos.py`, `contextos.py` | eventos do app que iniciam fluxos e seus dados |
| `app/services/whatsapp/notificar.py`, `eventos.py` | API e catálogo de notificações |
| `app/services/whatsapp/dados.py` | configuração, fluxos, notificações, telefones, histórico |
| `app/schema/schema_whatsapp.py` | tabelas `wa_*` (core), inclusive `wa_execucoes` |
| `app/routes/configuracoes/whatsapp.py` | páginas e APIs (admin) |
| `templates/configuracoes/`, `static/js/configuracoes/` (`wa_fluxograma.js` = fluxograma SVG), `static/css/configuracoes_wa.css` | telas |
| `scripts/instalar_whatsapp.ps1` | instalação offline |
