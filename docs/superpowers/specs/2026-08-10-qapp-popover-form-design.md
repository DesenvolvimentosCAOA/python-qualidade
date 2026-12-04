# QAPP Popover Form nativo

## Objetivo

Criar um componente reutilizável de formulário em popover, inspirado no Popover Form do Cult UI e implementado com HTML/Jinja, CSS e JavaScript nativo. Aplicar o componente somente aos fluxos de alteração de disponibilidade em Dados Marcas e de adição de ID em Coleta e Estoque.

## Escopo

### Incluído

- Componente visual e comportamental compartilhado para popovers de ação.
- Estados `idle`, `loading`, `success` e `error`.
- Alteração de disponibilidade de marca, carro e versão em Dados Marcas.
- Adição automática do próximo ID em Coleta.
- Adição automática do próximo ID em Estoque.
- Compatibilidade com os temas DaisyUI existentes no QAPP.
- Acessibilidade por teclado, gerenciamento de foco e comunicação de estados.
- Testes automatizados de contrato, validação de sintaxe e verificação visual dos fluxos.

### Fora do escopo

- Substituição do modal global de confirmação.
- Formulário global de feedback.
- Pendência rápida.
- Migração de outros modais.
- Introdução de React, shadcn, Radix ou Framer Motion.
- Alterações de schema, endpoints ou regras de negócio.

## Arquitetura

O componente será composto por um stylesheet global e um controlador JavaScript global, carregados por `templates/base.html`. Os templates consumidores declararão o gatilho e a superfície por atributos `data-qapp-popover-*`. Cada script de página continuará responsável pela regra de negócio e pela chamada de API.

Arquivos compartilhados:

- `static/css/qapp_popover_form.css`: superfície, posicionamento, transições, estados, responsividade e temas.
- `static/js/qapp_popover_form.js`: abertura, fechamento, foco, teclado, clique externo, posicionamento e API de estados.
- `templates/base.html`: carregamento versionado dos recursos compartilhados.

A API pública será exposta em `window.QappPopoverForm` e permitirá:

- localizar uma instância pelo elemento raiz;
- abrir a superfície a partir de um gatilho;
- fechar a superfície e devolver o foco;
- alterar o estado visual;
- atualizar título, mensagem, detalhe e mensagem de erro;
- agendar fechamento após sucesso;
- impedir fechamento durante carregamento.

Os scripts consumidores não acessarão detalhes internos de classes de animação ou posicionamento.

## Estrutura visual

O popover terá largura máxima de 380 px em desktop, cantos e sombras alinhados ao QAPP e uma transição curta de expansão a partir do gatilho. A superfície conterá:

1. ícone e título;
2. mensagem principal;
3. detalhe ou impacto opcional;
4. região de erro com `role="alert"`;
5. ações de cancelar e confirmar;
6. estado de carregamento no botão principal;
7. estado de sucesso com ícone e confirmação textual.

Em telas abaixo de 640 px, a superfície usará posicionamento fixo com margens laterais de 16 px e ficará próxima à parte inferior da viewport. O conteúdo nunca dependerá de largura fixa para permanecer legível.

## Comportamento compartilhado

- O gatilho receberá `aria-expanded` e `aria-controls`.
- A superfície usará `role="dialog"` e `aria-modal="false"`.
- Ao abrir, o foco irá para a primeira ação ou campo indicado.
- `Escape` e clique fora fecharão apenas nos estados `idle`, `error` e `success`.
- O fechamento devolverá o foco ao gatilho que abriu a instância.
- O estado `loading` desabilitará as ações e bloqueará fechamento e envio duplicado.
- As mensagens de loading, sucesso e erro serão anunciadas por uma região `aria-live="polite"`.
- Animações serão desativadas ou reduzidas com `prefers-reduced-motion: reduce`.
- Somente uma instância poderá permanecer aberta por vez.

## Piloto 1: Dados Marcas

### Entrada

O usuário altera um select de ciclo de marca, carro ou versão. O valor visual retorna imediatamente ao valor anterior enquanto a alteração aguarda confirmação.

### Popover

O popover será ancorado ao select alterado e exibirá:

- entidade afetada;
- estado anterior e novo estado;
- impacto já calculado pelo fluxo atual;
- botões Cancelar e Confirmar alteração.

### Fluxo

1. O script preenche o conteúdo e abre a instância.
2. Cancelar fecha a instância e mantém o valor anterior.
3. Confirmar muda o estado para `loading` e chama o endpoint atual.
4. Em erro, o estado muda para `error`, o valor anterior permanece e a confirmação pode ser tentada novamente.
5. Em sucesso, o estado muda para `success`, anuncia a conclusão e recarrega a página após 900 ms.

O impacto de tornar uma entidade obsoleta continuará explícito. Nenhuma mudança será aplicada antes da confirmação.

## Piloto 2: Adicionar ID em Coleta e Estoque

### Entrada

O usuário administrador abre Ferramentas e aciona Adicionar ID. A superfície será ancorada à ação Adicionar ID dentro da área de ferramentas; o menu permanecerá aberto enquanto a confirmação estiver ativa.

### Popover

O conteúdo explicará que o próximo ID sequencial será criado automaticamente e oferecerá Cancelar e Adicionar.

### Fluxo

1. Adicionar ID abre a confirmação sem fechar a área de ferramentas.
2. Confirmar muda para `loading` e chama o endpoint atual com o mesmo payload vazio.
3. Em erro, o popover permanece aberto e mostra a mensagem retornada.
4. Em sucesso, o popover mostra a mensagem da API e o identificador criado quando esse dado estiver disponível.
5. Após 1.200 ms, a instância e a área de ferramentas fecham, o feedback existente é atualizado e as listas atuais são recarregadas.

Coleta e Estoque usarão a mesma estrutura de estado, preservando suas funções atuais de atualização.

## Tratamento de erros

- Falha HTTP ou resposta sem `ok` produzirá o estado `error` com texto legível.
- Exceções de rede usarão a mensagem de fallback já existente em cada página.
- O botão confirmar será reabilitado depois do erro.
- A superfície não fechará automaticamente em erro.
- Se a API não retornar o ID criado, o sucesso exibirá apenas a mensagem confirmada pela API.
- Erros não serão apresentados apenas por cor; haverá ícone, texto e `role="alert"`.

## Compatibilidade e temas

As cores usarão tokens DaisyUI como `--b1`, `--b2`, `--b3`, `--bc`, `--p`, `--pc`, `--su` e `--er`. O componente não terá cores fixas específicas de Light, Dark, Fallout, Retro, Synthwave, Cyberpunk ou Steins;Gate. Os temas de jogo poderão aplicar ajustes pontuais pelo stylesheet global existente sem duplicar a estrutura do componente.

## Testes

### Automatizados

- Teste inicialmente falho para exigir os novos arquivos compartilhados e seus carregamentos em `base.html`.
- Teste de contrato dos atributos ARIA e regiões de estado do componente.
- Teste de contrato garantindo a remoção dos três dialogs substituídos.
- Teste de contrato garantindo que Dados Marcas use a API compartilhada nos estados loading, error e success.
- Teste de contrato garantindo que Coleta e Estoque preservem os endpoints e usem a API compartilhada.
- `node --check` nos scripts novos e modificados.
- Execução dos testes existentes de temas e Galpão.

### Visual e interativo

- Abrir e cancelar cada piloto.
- Confirmar o bloqueio de envio duplicado.
- Confirmar erro visível e nova tentativa.
- Confirmar sucesso e atualização dos dados.
- Testar `Escape`, clique externo e retorno de foco.
- Verificar desktop e viewport menor que 640 px.
- Verificar Light, Dark e ao menos um tema de jogo.
- Confirmar ausência de erros no console.

## Critérios de aceitação

- Os três modais substituídos deixam de existir nos templates.
- Os dois pilotos funcionam com os endpoints e regras de negócio atuais.
- O componente não adiciona dependências JavaScript.
- Loading, sucesso e erro são visíveis e anunciados.
- Envio duplicado é impedido.
- O foco retorna ao gatilho no fechamento.
- O layout não é cortado em desktop ou mobile.
- Os testes automatizados relacionados passam.
- A validação visual dos três pontos de entrada não encontra problema P0, P1 ou P2.
