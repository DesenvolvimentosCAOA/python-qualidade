# Particle Sphere na home de Banco de Dados

**Data:** 2026-08-10  
**Status:** Revisão de página inteira aprovada para planejamento  
**Referência visual:** https://www.originkit.dev/components/particlesphere?from=%2F%3Fsort%3Dfeatured&preset=base

## Objetivo

Transformar toda a área principal da home do módulo **Banco de Dados** em uma superfície interativa com uma esfera de partículas ao fundo, inspirada no componente Particle Sphere do OriginKit. A superfície deve ocupar a área à direita do menu lateral e abaixo da barra superior, sem cobrir ou bloquear esses dois elementos de navegação.

## Escopo aprovado

- Aplicar o efeito apenas quando `system_name == 'banco-dados'` na rota `/system/banco-dados`.
- Ocupar toda a área útil do elemento `main`, acompanhando automaticamente a abertura e o recolhimento do menu lateral.
- Manter o menu lateral e a barra superior fora da superfície interativa e completamente clicáveis.
- Manter título, identificação do sistema e texto de orientação sobre o efeito: alinhados à esquerda no desktop e centralizados em telas estreitas.
- Remover da home de Banco de Dados a ilustração estática `img/system/Banco-Dados.png`, evitando conteúdo visual duplicado.
- Preservar o comportamento atual das homes de Logística, SQE e dos demais módulos.
- Não modificar menus, permissões, rotas ou dados do módulo.

## Abordagem técnica

O QAPP usa Flask/Jinja e JavaScript nativo, sem uma aplicação React ou Three.js compartilhada. Por isso, a esfera será implementada como um componente isolado em **Canvas 2D**, com projeção tridimensional calculada em JavaScript. Essa abordagem mantém o efeito autocontido e evita incluir um runtime de interface ou uma biblioteca 3D apenas para essa home.

O componente terá:

- distribuição aproximadamente uniforme dos pontos por esfera usando a sequência de Fibonacci;
- projeção com perspectiva e profundidade visual;
- rotação automática contínua;
- arraste com mouse ou toque para girar a esfera;
- inércia suave após o arraste;
- repulsão de partículas próximas ao cursor;
- impulso de dispersão ao clicar ou tocar;
- retorno gradual das partículas às posições da esfera;
- redimensionamento responsivo com `ResizeObserver` ou evento de `resize` como fallback.

O JavaScript será carregado somente na home que renderiza o canvas. O código encerrará o loop e removerá observadores e listeners ao executar `destroy()`; também suspenderá novos frames quando a aba ou a superfície estiver oculta.

### Correção da interação

A implementação inicial registrava Pointer Events somente dentro do ramo `if (!reducedMotion)`. Como consequência, usuários com `prefers-reduced-motion: reduce` viam a esfera estática, mas não conseguiam clicar nem arrastar. A revisão separará rotação automática de interação manual: movimento reduzido desativará o loop automático, não os eventos iniciados pelo usuário.

## Estrutura visual

A home de Banco de Dados ocupará toda a área principal disponível:

- altura mínima igual ao espaço visível abaixo da barra superior;
- largura integral da área à direita do menu lateral, inclusive quando ele for aberto ou recolhido;
- sem margens externas, bordas ou cantos arredondados que façam o efeito parecer um card;
- fundo em tons muito escuros, com gradientes discretos em laranja para acompanhar o acento visual do módulo;
- partículas predominantemente claras, com variação sutil de opacidade e brilho pela profundidade;
- camada de gradiente entre canvas e conteúdo para garantir contraste;
- canvas cobrindo toda a superfície e recebendo diretamente eventos de ponteiro;
- título e texto acima do canvas com `pointer-events: none`, sem bloquear clique, arraste ou toque;
- indicação visual discreta de que a esfera pode ser arrastada, sem criar instruções invasivas.

Em desktop, a esfera será maior e ficará à direita do conteúdo textual. Em telas estreitas, será centralizada na região superior para não competir com o título. O conteúdo textual continuará dentro da área segura da página.

## Desempenho

- Usar contagem adaptativa de partículas conforme largura da tela e capacidade disponível.
- Limitar o `devicePixelRatio` utilizado pelo canvas para evitar renderização excessiva em telas de alta densidade.
- Suspender a animação quando a superfície não estiver visível por meio de `IntersectionObserver`, com fallback seguro.
- Suspender ou reduzir trabalho quando a aba estiver oculta.
- Evitar alocações grandes dentro do loop de animação; posições e velocidades devem ser reutilizadas.
- Não depender de rede ou CDN para executar o efeito.

Os valores exatos de partículas e velocidade serão calibrados na validação visual. Como ponto inicial, prevê-se uma densidade menor em celulares e uma densidade intermediária em desktop, priorizando fluidez em vez de reproduzir literalmente as 10.000 partículas do exemplo.

## Acessibilidade e preferências do usuário

- O canvas será decorativo e terá `aria-hidden="true"`.
- O título e a orientação continuarão sendo HTML semântico e selecionável.
- Quando `prefers-reduced-motion: reduce` estiver ativo, não haverá rotação automática contínua, mas os eventos de clique, arraste e toque continuarão registrados.
- Em movimento reduzido, arrastar atualizará a esfera diretamente e clicar iniciará apenas uma animação curta, provocada pelo usuário, para dispersão e retorno das partículas.
- Interações do canvas não poderão impedir rolagem vertical normal em dispositivos de toque, exceto durante um gesto claro de arraste horizontal dentro da área principal.
- Contraste do texto será verificado nos temas suportados pelo QAPP.

## Estados de falha e compatibilidade

- Se Canvas 2D não estiver disponível ou o script falhar, a superfície manterá o fundo em gradiente e todo o conteúdo textual funcional.
- O componente não deve lançar erros quando o canvas não existir, pois o mesmo template atende outras homes.
- O efeito deve respeitar redimensionamento, troca de orientação e navegação por histórico.

## Validação

### Automatizada

- Teste do template confirma que o canvas e o script aparecem apenas para `banco-dados`.
- Teste do template confirma que a imagem estática de Banco de Dados não é mais renderizada nessa home.
- Teste do template confirma a classe que transforma somente o `main` de Banco de Dados em superfície integral.
- Testes existentes das rotas e permissões continuam passando.
- Testes JavaScript simulam `pointerdown`, `pointermove` e `pointerup`, verificando mudança visual observável no canvas.
- Teste JavaScript confirma que os eventos continuam registrados com `prefers-reduced-motion` e que não existe rotação automática contínua nesse modo.
- Verificação sintática do JavaScript e testes unitários das funções matemáticas puras.

### Visual e funcional

- Abrir `/system/banco-dados` em viewport desktop e móvel.
- Confirmar cobertura integral da área principal, legibilidade, responsividade e ausência de sobreposição com menu lateral e barra superior.
- Recolher e reabrir o menu lateral, confirmando que o canvas acompanha a largura disponível.
- Testar rotação, arraste, inércia, repulsão pelo cursor e impulso no clique/toque.
- Confirmar que a rolagem móvel permanece natural.
- Confirmar o comportamento com movimento reduzido.
- Verificar console do navegador e fluidez durante a animação.
- Abrir pelo menos uma outra home de sistema para confirmar ausência do componente e nenhuma regressão visual.

## Fora de escopo

- Uso da esfera em outras páginas ou módulos.
- Alteração do menu lateral ou da central de sistemas.
- Inclusão de controles públicos para quantidade, velocidade ou cor.
- Migração do frontend para React, Three.js ou outro framework.
- Alteração de banco de dados, APIs ou regras de permissão.
