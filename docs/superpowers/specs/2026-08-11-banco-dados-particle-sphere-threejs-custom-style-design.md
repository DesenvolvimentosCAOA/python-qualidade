# Esfera Three.js com preset custom-style

**Data:** 2026-08-11  
**Status:** Design aprovado; aguardando revisão da especificação  
**Fonte técnica:** `C:\Users\henrique.marques\.codex\attachments\c8ed479a-84c4-4c64-99e8-f1ddf9a43e30\pasted-text.txt`

## Objetivo

Substituir o motor Canvas 2D da esfera da home de **Banco de Dados** por uma adaptação nativa em Three.js/WebGL baseada no código OriginKit fornecido pelo usuário. A adaptação deve reproduzir o preset `custom-style` com seus valores explícitos, sem introduzir React no frontend Flask/Jinja do QAPP.

## Escopo

- Aplicar a mudança somente em `/system/banco-dados`.
- Preservar a superfície integral à direita do menu lateral e abaixo da barra superior.
- Preservar título, textos, gradientes, responsividade, menu, barra superior, rotas e permissões.
- Substituir somente o motor visual/interativo da esfera.
- Manter as outras homes, incluindo Logística, sem Three.js e sem o componente.

## Preset definitivo

| Controle | Valor |
|---|---:|
| Count | `2026` |
| Size | `5` |
| Rotation | `Left to Right` |
| Speed | `15` |
| Scale | `10` |
| Drag | `On` |
| Smoothing | `0` |
| Drag Speed | `12` |
| On Hover | `Rotate` |
| Cursor | `Yes` |
| Cursor Radius | `75 px` |
| Cursor Strength | `10` |
| Click Force | `10` |
| Color | `#0DFF00` |

`Left to Right` será representado como direção `clockwise`. `On Hover: Rotate` significa que a rotação automática não será pausada quando o ponteiro estiver sobre a esfera. Com `Smoothing: 0`, o arraste acompanhará o ponteiro imediatamente e não adicionará inércia após soltar.

## Arquitetura

O código fornecido é um componente React/TypeScript dependente de hooks. O QAPP usa Jinja e JavaScript nativo. Portanto, o comportamento será portado para uma unidade nativa com interface semelhante a:

```js
mountParticleSphere(container, options) -> { destroy() }
```

O componente nativo será responsável por:

- criar `Scene`, `PerspectiveCamera` e `WebGLRenderer`;
- criar as 2.026 posições com distribuição de Fibonacci;
- renderizar partículas esféricas via `InstancedMesh`, `SphereGeometry` e `MeshBasicMaterial` com `AdditiveBlending`;
- manter arrays de posições-base, deslocamentos e velocidades de dispersão;
- executar rotação automática frame-rate-independent da esquerda para a direita;
- aplicar arraste imediato nos dois eixos;
- projetar partículas no espaço da tela para repulsão pelo cursor;
- dispersar partículas radialmente em 3D no clique ou toque;
- aplicar fricção e retorno gradual após cursor ou explosão;
- responder a redimensionamento e recolhimento/expansão do menu;
- liberar renderer, geometria, material, frames, observadores e listeners em `destroy()`.

React, ReactDOM e Framer não serão adicionados. O código específico de `RenderTarget`, `useEffect`, `useRef`, `useMemo`, property controls e zoom probe do editor Originkit/Framer não será portado porque não pertence ao runtime do QAPP.

## Dependência e empacotamento

`three` será adicionado como dependência local do projeto. O módulo da esfera será empacotado com o `esbuild` já presente no QAPP, produzindo um arquivo estático autocontido carregado somente pela home de Banco de Dados. Não haverá importação por CDN nem solicitação de rede no navegador em produção.

O código-fonte continuará separado do bundle gerado para permitir testes unitários das funções matemáticas e da configuração. O `package.json` receberá um script de build específico para a esfera; o build geral continuará incluindo os artefatos existentes.

## Conversão dos controles

As funções de mapeamento do código fornecido serão preservadas:

- velocidade normalizada: `speed / 10`, mapeada do intervalo `0.1..1.0` para `0.01..0.05` sem clamp adicional, reproduzindo a extrapolação do preset `15`;
- escala normalizada: `scale / 10`, mapeada para multiplicador `0.25..1.25`;
- tamanho normalizado: `particleScale / 10`, mapeado para raio interno `0.01..0.1`;
- sensibilidade do arraste: `dragSpeed / 10`, mapeada para `0.001..0.02`;
- força do cursor: `cursorStrength / 10`, mapeada para `0..15`;
- raio do cursor limitado a `0..600 px`.

O canvas WebGL usará a estratégia de área excedente do código fornecido: dimensões internas equivalentes a 2,5 vezes o contêiner, centralizadas sobre a área visível, com FOV ajustado para impedir recorte da esfera. O pixel ratio será limitado a `2`.

## Interações

### Rotação e arraste

- A rotação automática permanecerá ativa continuamente em `Left to Right`.
- Passar o cursor sobre a esfera não interromperá a rotação.
- Pressionar e arrastar girará a esfera imediatamente.
- Como `Smoothing = 0`, não haverá throw momentum após soltar.
- O movimento vertical será limitado a `-π/2..π/2`.

### Cursor e explosão

- Somente partículas da camada frontal reagirão à proximidade do cursor.
- A influência do cursor terá raio de 75 px e força configurada em 10.
- Clique ou toque aplicará força de dispersão 10 às partículas dentro do raio.
- A dispersão será calculada radialmente em três dimensões a partir do ponto projetado do clique.
- Velocidades de cliques sucessivos serão acumuladas.
- Fricção e força de retorno conduzirão as partículas de volta à esfera.

### Movimento reduzido

Para corresponder ao código fornecido e à decisão aprovada, o componente não desativará sua rotação automática quando `prefers-reduced-motion: reduce` estiver ativo. A indicação de interação permanecerá visível e todas as ações de cursor, clique, arraste e toque continuarão disponíveis.

## Desempenho

- A contagem será fixa em 2.026 partículas, conforme o preset, inclusive no desktop.
- Usar uma única geometria instanciada em vez de um mesh separado por partícula.
- Reutilizar `Matrix4` e vetores temporários dentro do loop sempre que possível, evitando as alocações por partícula existentes no código de referência.
- Suspender o loop quando a aba estiver oculta e retomá-lo quando voltar a ficar visível.
- Usar `ResizeObserver` para mudanças do contêiner e fallback de `resize`.
- Limitar o pixel ratio a 2 e liberar todos os recursos WebGL no teardown.

## Compatibilidade e falhas

- Se WebGL ou Three.js não puder inicializar, o fundo, o conteúdo textual, o menu e a barra superior permanecerão funcionais.
- A falha não poderá afetar outras homes ou lançar erro quando o contêiner não existir.
- O componente deverá evitar contexto WebGL perdido após múltiplas inicializações/destruições.
- O bundle será carregado somente no template condicional de Banco de Dados.

## Testes

### Automatizados

- Testar o objeto do preset com todos os valores exatos.
- Testar mapeamento de velocidade, escala, tamanho, arraste, força e raio.
- Testar distribuição de Fibonacci e quantidade exata de 2.026 posições.
- Testar direção da rotação, ausência de pausa no hover e ausência de inércia com smoothing zero.
- Testar seleção de partículas frontais no raio do cursor.
- Testar acúmulo de velocidade na explosão e retorno gradual.
- Testar registro/remoção de listeners, cancelamento de frames e descarte de recursos.
- Preservar testes de escopo do template e regressão das demais homes.
- Executar build do bundle, checagem sintática, testes JavaScript e toda a suíte Python.

### Visual e funcional

- Validar cor `#0DFF00`, tamanho, densidade e brilho aditivo em desktop e viewport estreita.
- Confirmar rotação automática Left to Right, inclusive com movimento reduzido ativo.
- Confirmar reação por proximidade, explosão no clique/toque e retorno.
- Confirmar arraste imediato sem inércia após soltar.
- Recolher e expandir o menu e confirmar redimensionamento do renderer.
- Confirmar que menu e barra superior permanecem clicáveis e que não há overflow horizontal.
- Confirmar ausência de erros do componente no console.
- Abrir Logística e confirmar ausência do bundle/renderer e manutenção da imagem estática.

## Fora de escopo

- Exibir os controles do Originkit na interface do QAPP.
- Adicionar React, ReactDOM ou Framer.
- Aplicar o componente a outras páginas.
- Alterar textos, permissões, rotas ou dados do Banco de Dados.
- Copiar código do editor Originkit que não participa do comportamento em produção.
