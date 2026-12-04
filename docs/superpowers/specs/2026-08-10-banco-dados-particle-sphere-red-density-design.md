# Esfera de partículas vermelha e ampliada

**Data:** 2026-08-10  
**Status:** Aprovada conceitualmente; aguardando revisão da especificação  
**Referência:** https://www.originkit.dev/components/particlesphere?from=%2F%3Fsort%3Dfeatured&preset=base

## Objetivo

Recalibrar a esfera interativa da home de **Banco de Dados** para torná-la maior, mais densa e visualmente vermelha, além de deixar a explosão provocada por clique claramente perceptível. A alteração continua restrita à rota `/system/banco-dados` e preserva o enquadramento atual: toda a área à direita do menu lateral e abaixo da barra superior.

## Comportamento aprovado

- Aumentar em aproximadamente 20% o raio visual da esfera no desktop em relação ao valor atual.
- Usar 8.000 partículas em telas desktop, 4.000 em telas intermediárias e 1.800 em telas estreitas.
- Manter a distribuição uniforme pela sequência de Fibonacci e a projeção tridimensional atual.
- Renderizar as partículas em uma paleta exclusivamente vermelha, variando de vermelho escuro/translúcido nas regiões profundas a vermelho vivo nas partículas frontais.
- Preservar rotação automática, arraste por mouse ou toque, inércia e repulsão por proximidade já existentes.
- Ao clicar ou tocar sem arrastar, aplicar uma explosão radial às partículas frontais próximas ao ponteiro.
- Tornar a explosão mais forte e visível que a implementação atual, seguida de retorno elástico e suave das partículas às posições originais.
- Não adicionar controles visíveis, novas dependências ou recursos carregados pela rede.

## Parâmetros visuais

No desktop, o raio passa do fator atual de `0.42` para `0.50` da menor dimensão disponível, limitado naturalmente pelo recorte do canvas. Em telas estreitas, o fator passa de `0.34` para `0.40`, mantendo a esfera centralizada na região superior.

A cor de cada partícula continuará reagindo à profundidade, mas sem componentes verdes ou azuis que descaracterizem o vermelho. A faixa prevista vai de vermelho escuro com baixa opacidade até vermelho claro e luminoso, usando composição aditiva para o brilho.

O tamanho individual das partículas será calibrado junto com a maior densidade para evitar que a esfera se transforme em uma massa sólida. Partículas frontais poderão ser ligeiramente maiores e mais opacas que as traseiras.

## Explosão no clique

A explosão será calculada a partir da posição do clique no canvas. Somente partículas frontais dentro do raio de influência receberão impulso. A força será maior perto do clique e diminuirá progressivamente até a borda da área afetada.

Após o impulso, as molas e o amortecimento existentes conduzirão cada partícula de volta à superfície da esfera. A duração visual esperada é de aproximadamente 700 milissegundos, suficiente para o efeito ser reconhecido sem atrasar interações seguintes. Cliques sucessivos poderão acumular impulso sem recriar os arrays de partículas.

## Desempenho e acessibilidade

- Os arrays tipados continuarão sendo reutilizados dentro do loop de animação.
- O limite de densidade será adaptativo: 8.000 partículas somente em telas desktop.
- A animação continuará suspensa quando a página estiver oculta ou fora da área visível.
- Em `prefers-reduced-motion: reduce`, não haverá rotação automática contínua, mas clique, toque e arraste continuarão funcionando.
- Nesse modo, a explosão iniciada pelo usuário executará apenas o período curto necessário para dispersão e retorno.
- O canvas permanecerá decorativo para tecnologias assistivas e não bloqueará menu, barra superior ou conteúdo textual.

## Escopo técnico

As mudanças ficarão concentradas no módulo JavaScript existente `static/js/system/particle_sphere.mjs`. O CSS somente será alterado se a calibração visual exigir ajuste de enquadramento; a estrutura Jinja e as rotas não precisam mudar.

## Validação

- Testar os novos limites de partículas para celular, tablet e desktop.
- Confirmar por teste de renderização que a paleta gerada contém vermelho dominante, sem tons verdes ou azuis predominantes.
- Simular clique e confirmar que partículas próximas mudam de posição em múltiplos frames e depois retornam.
- Preservar os testes atuais de arraste, movimento reduzido, limpeza de listeners e escopo exclusivo da home de Banco de Dados.
- Executar toda a suíte Python, os testes JavaScript e a checagem sintática do módulo.
- Validar no navegador o tamanho, a densidade, a cor, a explosão, a responsividade e a ausência de erros no console.

## Fora de escopo

- Copiar literalmente o código proprietário do OriginKit.
- Adicionar React, Three.js, WebGL ou dependências externas.
- Alterar a aparência de outras homes do QAPP.
- Ignorar a preferência de movimento reduzido do sistema operacional.
