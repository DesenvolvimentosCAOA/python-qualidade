# Esfera vermelha ampliada — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ampliar a esfera da home de Banco de Dados, aumentar sua densidade para até 8.000 partículas, aplicar uma paleta vermelha e reforçar a explosão provocada por clique ou toque.

**Architecture:** Manter o Canvas 2D e os arrays tipados existentes. Extrair os cálculos de raio e estilo das partículas para funções puras testáveis; o loop de renderização consumirá essas funções sem criar objetos por partícula. A explosão continuará usando os arrays de deslocamento e velocidade, com força, raio, mola, amortecimento e duração recalibrados.

**Tech Stack:** Flask/Jinja, JavaScript ES Modules, Canvas 2D, Node.js `node:test`, Python `unittest`.

## Global Constraints

- Alterar somente a home `/system/banco-dados` e o componente `static/js/system/particle_sphere.mjs`.
- Usar 8.000 partículas em desktop, 4.000 em telas intermediárias e 1.800 em telas estreitas.
- Usar fator de raio `0.50` no desktop e `0.40` em telas com largura inferior a 640 px.
- Usar somente uma paleta vermelha, com profundidade controlando brilho e opacidade.
- A explosão deve durar aproximadamente 700 ms e afetar somente partículas frontais próximas ao clique.
- Preservar rotação, arraste, toque, inércia, repulsão pelo cursor, observadores e limpeza de recursos.
- Respeitar `prefers-reduced-motion`: sem rotação contínua, mas com interação manual e explosão curta.
- Não adicionar React, Three.js, WebGL, CDN ou qualquer dependência externa.
- O workspace não possui um repositório Git válido; commits são substituídos por checkpoints de testes e inspeção dos arquivos alterados.

---

### Task 1: Densidade, raio e paleta vermelha

**Files:**
- Modify: `tests/js/particle_sphere.test.mjs`
- Modify: `static/js/system/particle_sphere.mjs`

**Interfaces:**
- Produces: `particleCountForWidth(width: number): number`
- Produces: `sphereRadiusForViewport(width: number, height: number): number`
- Produces: `applyParticleStyle(context: CanvasRenderingContext2D, depth: number): number`
- Consumes: Canvas 2D `arc()` e `fillStyle` já usados por `mountParticleSphere()`.

- [ ] **Step 1: Escrever testes falhos para os novos limites, raios e cores**

Atualizar as importações do teste e substituir o teste de densidade por:

```js
import {
  createFibonacciSphere,
  mountParticleSphere,
  particleCountForWidth,
  applyParticleStyle,
  rotatePoint,
  sphereRadiusForViewport,
} from '../../static/js/system/particle_sphere.mjs';

test('particleCountForWidth uses the approved adaptive density', () => {
  assert.equal(particleCountForWidth(390), 1800);
  assert.equal(particleCountForWidth(900), 4000);
  assert.equal(particleCountForWidth(1440), 8000);
});

test('sphereRadiusForViewport enlarges mobile and desktop spheres', () => {
  assert.equal(sphereRadiusForViewport(390, 400), 156);
  assert.equal(sphereRadiusForViewport(1000, 648), 324);
});

test('applyParticleStyle applies a red-only depth palette without allocations', () => {
  const backContext = {};
  const frontContext = {};
  const backSize = applyParticleStyle(backContext, 0);
  const frontSize = applyParticleStyle(frontContext, 1);

  assert.match(backContext.fillStyle, /^rgba\(\d+, 0, 0, /);
  assert.match(frontContext.fillStyle, /^rgba\(\d+, 0, 0, /);
  assert.ok(frontSize > backSize);
  assert.notEqual(frontContext.fillStyle, backContext.fillStyle);
});
```

- [ ] **Step 2: Executar os testes e confirmar a falha correta**

Run: `node --test tests/js/particle_sphere.test.mjs`  
Expected: FAIL porque `applyParticleStyle` e `sphereRadiusForViewport` ainda não são exportadas e os limites antigos são 1.200/2.600/4.200.

- [ ] **Step 3: Implementar funções puras e usá-las no renderizador**

Adicionar ao módulo:

```js
export function particleCountForWidth(width) {
  if (width < 640) return 1800;
  if (width < 1200) return 4000;
  return 8000;
}

export function sphereRadiusForViewport(width, height) {
  return Math.min(width, height) * (width < 640 ? 0.40 : 0.50);
}

export function applyParticleStyle(context, depth) {
  const normalizedDepth = Math.max(0, Math.min(1, Number(depth) || 0));
  const red = Math.round(120 + normalizedDepth * 135);
  const alpha = 0.12 + normalizedDepth * 0.84;
  context.fillStyle = `rgba(${red}, 0, 0, ${alpha})`;
  return 0.35 + normalizedDepth * 1.15;
}
```

Em `resize()`, substituir o cálculo inline do raio por `sphereRadiusForViewport(width, height)`. Em `renderOnce()`, chamar `applyParticleStyle(context, depth)` para obter `size` e configurar `fillStyle` sem criar objetos dentro do loop de 8.000 partículas.

- [ ] **Step 4: Executar os testes JavaScript**

Run: `node --test tests/js/particle_sphere.test.mjs`  
Expected: todos os testes PASS, incluindo densidade, raio, cor, arraste e movimento reduzido.

- [ ] **Step 5: Registrar o checkpoint**

Run: `node --check static/js/system/particle_sphere.mjs`  
Expected: saída vazia e código de saída 0.

---

### Task 2: Explosão visível no clique e retorno elástico

**Files:**
- Modify: `tests/js/particle_sphere.test.mjs`
- Modify: `static/js/system/particle_sphere.mjs`

**Interfaces:**
- Consumes: `mountParticleSphere(canvas, environment)` e o helper de canvas falso existente.
- Produces: clique sem arraste aplica impulso de força `9`, dentro de raio `170`, e agenda interação reduzida por `700` ms.

- [ ] **Step 1: Instrumentar o teste para executar frames agendados**

No helper de teste, manter as coordenadas desenhadas por frame. No novo teste, controlar o relógio e guardar callbacks:

```js
test('click explosion displaces particles and returns after its short animation', () => {
  const fake = createInteractiveCanvas({ width: 1000, height: 648 });
  const callbacks = [];
  let clock = 100;
  const controller = mountParticleSphere(fake.canvas, {
    reducedMotion: true,
    devicePixelRatio: 1,
    requestFrame(callback) {
      callbacks.push(callback);
      return callbacks.length;
    },
    cancelFrame() {},
    now: () => clock,
  });
  const before = fake.frames.at(-1).map(([x, y]) => [x, y]);

  fake.dispatch('pointerdown', { clientX: 740, clientY: 324 });
  fake.dispatch('pointerup', { clientX: 740, clientY: 324 });
  clock = 116;
  callbacks.shift()(clock);
  const exploded = fake.frames.at(-1);

  assert.ok(exploded.some(([x, y], index) => (
    Math.hypot(x - before[index][0], y - before[index][1]) > 1
  )));

  controller.destroy();
});
```

Atualizar o teste existente de clique para verificar que um frame é agendado, sem acoplar o teste ao identificador numérico do frame.

- [ ] **Step 2: Executar o teste e confirmar que a explosão atual é insuficiente**

Run: `node --test --test-name-pattern="click explosion" tests/js/particle_sphere.test.mjs`  
Expected: FAIL porque o impulso atual usa raio 132, força 5 e pode não deslocar nenhuma partícula mais de 1 px no primeiro frame.

- [ ] **Step 3: Recalibrar impulso, mola e duração**

Alterar os parâmetros no módulo:

```js
const CLICK_RADIUS = 170;
const CLICK_FORCE = 9;
const CLICK_ANIMATION_MS = 700;
const SPRING_FORCE = 0.038;
const VELOCITY_DAMPING = 0.90;
```

Usar `CLICK_FORCE` como valor padrão de `applyClickImpulse()`, substituir os valores inline de mola/amortecimento pelas constantes e trocar `requestInteractionFrame(reducedMotion ? 480 : 0)` por `requestInteractionFrame(reducedMotion ? CLICK_ANIMATION_MS : 0)`.

Manter o filtro `rotatedZ > -0.15`, o decaimento radial da força e o acúmulo nos arrays `velocitiesX`/`velocitiesY` para que somente partículas frontais próximas sejam dispersadas.

- [ ] **Step 4: Executar todos os testes JavaScript**

Run: `node --test tests/js/particle_sphere.test.mjs`  
Expected: todos os testes PASS e nenhuma regressão em arraste, eventos ou limpeza.

- [ ] **Step 5: Registrar o checkpoint**

Run: `node --check static/js/system/particle_sphere.mjs`  
Expected: saída vazia e código de saída 0.

---

### Task 3: Regressão completa e validação visual

**Files:**
- Verify: `static/js/system/particle_sphere.mjs`
- Verify: `static/css/system/particle_sphere.css`
- Verify: `templates/system/index.html`
- Verify: `tests/js/particle_sphere.test.mjs`
- Verify: `tests/test_system_home_particle_sphere.py`

**Interfaces:**
- Consumes: home autenticada `/system/banco-dados` e assets locais do componente.
- Produces: evidência de testes e inspeção visual sem alterações em outros módulos.

- [ ] **Step 1: Executar a regressão Python**

Run: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`  
Expected: 48 testes PASS.

- [ ] **Step 2: Executar a regressão JavaScript e sintática**

Run: `node --test tests/js/particle_sphere.test.mjs`  
Expected: todos os testes PASS.

Run: `node --check static/js/system/particle_sphere.mjs`  
Expected: código de saída 0.

- [ ] **Step 3: Validar a home de Banco de Dados no navegador**

Abrir `/system/banco-dados` com viewport desktop e confirmar:

- esfera vermelha ocupa aproximadamente metade da menor dimensão da área útil;
- densidade é visivelmente maior, sem formar uma superfície sólida;
- clique no centro/frente produz dispersão evidente e retorno suave;
- arraste, inércia e repulsão pelo cursor continuam funcionando;
- menu lateral e barra superior continuam clicáveis;
- recolher e expandir o menu redimensiona o canvas;
- console não contém erro do componente e não existe rolagem horizontal.

- [ ] **Step 4: Validar responsividade e movimento reduzido**

Em viewport estreita, confirmar esfera centralizada, 1.800 partículas e rolagem vertical natural. Com movimento reduzido ativo, confirmar ausência de rotação automática e presença de arraste e explosão curta iniciada pelo usuário.

- [ ] **Step 5: Confirmar isolamento**

Abrir uma segunda home, como `/system/logistica`, e confirmar que ela mantém a imagem estática, não carrega o canvas nem o módulo da esfera e não recebe as classes de superfície integral.
