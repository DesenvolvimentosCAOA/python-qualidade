# Esfera Three.js custom-style — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Substituir a esfera Canvas 2D da home de Banco de Dados por um motor Three.js/WebGL nativo com o preset `custom-style` fornecido pelo usuário.

**Architecture:** Manter Flask/Jinja e o layout atual, sem React. Separar cálculos puros/configuração em `particle_sphere_model.mjs`, o runtime WebGL em `particle_sphere.mjs` e empacotar a entrada com esbuild em `particle_sphere.bundle.js`, carregado apenas em `/system/banco-dados`.

**Tech Stack:** Flask/Jinja, JavaScript ES Modules, Three.js `0.185.1`, WebGL, esbuild, Node.js `node:test`, Python `unittest`.

## Global Constraints

- Aplicar somente em `/system/banco-dados`; Logística e outras homes não carregam Three.js nem o bundle.
- Não adicionar React, ReactDOM, Framer ou CDN.
- Preset exato: count `2026`, size `5`, rotation `clockwise`/Left to Right, speed `15`, scale `10`, drag `true`, smoothing `0`, drag speed `12`, stop on hover `false`, cursor `true`, radius `75`, strength `10`, click force `10`, color `#0DFF00`.
- A rotação automática continua mesmo com `prefers-reduced-motion: reduce`.
- `Smoothing = 0`: resposta imediata durante o arraste e nenhuma inércia após soltar.
- Usar `InstancedMesh`, `SphereGeometry`, `MeshBasicMaterial` e `AdditiveBlending`.
- Canvas interno 2,5 vezes maior que o contêiner, centralizado, FOV ajustado e pixel ratio limitado a `2`.
- Reutilizar matrizes/vetores temporários; não criar objetos por partícula dentro do loop principal.
- Falha de WebGL mantém fundo, texto e navegação funcionais.
- O workspace não possui Git válido; commits são substituídos por checkpoints de testes e snapshots de revisão.

---

### Task 1: Modelo puro e preset definitivo

**Files:**
- Create: `static/js/system/particle_sphere_model.mjs`
- Modify: `tests/js/particle_sphere.test.mjs`

**Interfaces:**
- Produces: `PARTICLE_SPHERE_PRESET: Readonly<object>`
- Produces: `deriveParticleSphereSettings(preset): object`
- Produces: `createFibonacciPositions(count, radius): Float32Array`
- Produces: `mapLinear(value, inMin, inMax, outMin, outMax): number`
- Produces: `radialForce(distance, radius, strength): number`
- Produces: `clampPitch(value): number`

- [ ] **Step 1: Escrever testes falhos para o preset e os mapeamentos**

Substituir os testes exclusivos do motor Canvas 2D por testes do novo modelo:

```js
import {
  PARTICLE_SPHERE_PRESET,
  clampPitch,
  createFibonacciPositions,
  deriveParticleSphereSettings,
  radialForce,
} from '../../static/js/system/particle_sphere_model.mjs';

test('custom-style preset keeps every approved control value', () => {
  assert.deepEqual(PARTICLE_SPHERE_PRESET, {
    particlesCount: 2026,
    particleScale: 5,
    rotationDirection: 'clockwise',
    speed: 15,
    scale: 10,
    drag: true,
    smoothing: 0,
    dragSpeed: 12,
    stopOnHover: false,
    cursorOn: true,
    cursorRadiusUI: 75,
    cursorStrengthUI: 10,
    clickForce: 10,
    sphereColor: '#0DFF00',
  });
});

test('derived settings reproduce Originkit mappings', () => {
  const settings = deriveParticleSphereSettings(PARTICLE_SPHERE_PRESET);
  assert.ok(Math.abs(settings.rotationSpeed - 0.07222222222222223) < 1e-12);
  assert.equal(settings.scaleMultiplier, 1.25);
  assert.equal(settings.particleSize, 0.05);
  assert.ok(Math.abs(settings.dragSensitivity - 0.0238) < 1e-12);
  assert.equal(settings.cursorRadius, 75);
  assert.equal(settings.cursorStrength, 15);
  assert.equal(settings.lerpFactor, 1);
  assert.equal(settings.velocityDecay, 0.7);
});

test('Fibonacci positions contain exactly 2026 points on the scaled sphere', () => {
  const positions = createFibonacciPositions(2026, 1.25);
  assert.equal(positions.length, 2026 * 3);
  for (const index of [0, 1012, 2025]) {
    const offset = index * 3;
    assert.ok(Math.abs(Math.hypot(
      positions[offset], positions[offset + 1], positions[offset + 2],
    ) - 1.25) < 1e-5);
  }
});

test('radial force falls to zero at the edge and pitch stays bounded', () => {
  assert.equal(radialForce(0, 75, 10), 10);
  assert.equal(radialForce(75, 75, 10), 0);
  assert.equal(radialForce(80, 75, 10), 0);
  assert.equal(clampPitch(Math.PI), Math.PI / 2);
  assert.equal(clampPitch(-Math.PI), -Math.PI / 2);
});
```

- [ ] **Step 2: Executar o RED**

Run: `node --test tests/js/particle_sphere.test.mjs`  
Expected: FAIL porque `particle_sphere_model.mjs` ainda não existe.

- [ ] **Step 3: Implementar o modelo mínimo**

Criar o preset congelado e preservar os mapeamentos do arquivo fornecido:

```js
export const PARTICLE_SPHERE_PRESET = Object.freeze({
  particlesCount: 2026,
  particleScale: 5,
  rotationDirection: 'clockwise',
  speed: 15,
  scale: 10,
  drag: true,
  smoothing: 0,
  dragSpeed: 12,
  stopOnHover: false,
  cursorOn: true,
  cursorRadiusUI: 75,
  cursorStrengthUI: 10,
  clickForce: 10,
  sphereColor: '#0DFF00',
});
```

`deriveParticleSphereSettings()` deve dividir controles por 10 e usar os intervalos do código fornecido, sem limitar `speedN` ou `dragN` a 1. `createFibonacciPositions()` deve tratar contagem menor que 2 sem divisão por zero e retornar `Float32Array`.

- [ ] **Step 4: Executar o GREEN**

Run: `node --test tests/js/particle_sphere.test.mjs`  
Expected: todos os testes do modelo PASS.

- [ ] **Step 5: Checkpoint sintático**

Run: `node --check static/js/system/particle_sphere_model.mjs`  
Expected: código de saída 0.

---

### Task 2: Dependência Three.js e runtime WebGL

**Files:**
- Modify: `package.json`
- Modify: `package-lock.json`
- Replace: `static/js/system/particle_sphere.mjs`
- Modify: `tests/js/particle_sphere.test.mjs`

**Interfaces:**
- Consumes: todas as exportações de `particle_sphere_model.mjs`.
- Produces: `mountParticleSphere(container, options?, environment?): { destroy(): void }`
- Produces: bundle-compatible ES module importing `three` locally.

- [ ] **Step 1: Instalar a dependência exata**

Run: `npm install three@0.185.1 --save-exact`  
Expected: `package.json` and `package-lock.json` record `three: "0.185.1"`.

- [ ] **Step 2: Escrever testes falhos de montagem, rotação e teardown**

Adicionar um renderer falso cujo `domElement` implementa listeners e cujo `render(scene, camera)` guarda referências. Usar classes reais de Three para Scene, Camera, Group, InstancedMesh e matrizes:

```js
test('mount creates the exact green 2026-particle instanced sphere', () => {
  const fake = createThreeEnvironment();
  const controller = mountParticleSphere(fake.container, undefined, fake.environment);
  const mesh = fake.latestScene.getObjectByName('database-particle-sphere');

  assert.equal(mesh.count, 2026);
  assert.equal(mesh.material.color.getHexString().toUpperCase(), '0DFF00');
  assert.equal(mesh.material.blending, AdditiveBlending);
  assert.equal(fake.rendererSize.width, 1000 * 2.5);
  assert.equal(fake.rendererSize.height, 648 * 2.5);
  controller.destroy();
});

test('auto rotation remains active when reduced motion is reported', () => {
  const fake = createThreeEnvironment({ reducedMotion: true });
  const controller = mountParticleSphere(fake.container, undefined, fake.environment);
  fake.runFrame(16.67);
  const group = fake.latestScene.getObjectByName('database-particle-group');
  const firstRotation = group.rotation.y;
  fake.runFrame(33.34);
  assert.ok(group.rotation.y > firstRotation);
  controller.destroy();
});

test('destroy cancels frames, removes listeners and disposes WebGL resources', () => {
  const fake = createThreeEnvironment();
  const controller = mountParticleSphere(fake.container, undefined, fake.environment);
  controller.destroy();
  assert.ok(fake.cancelledFrames.length > 0);
  assert.equal(fake.canvasListeners.size, 0);
  assert.equal(fake.rendererDisposed, true);
  assert.equal(fake.container.children.length, 0);
});
```

- [ ] **Step 3: Executar o RED do runtime**

Run: `node --test tests/js/particle_sphere.test.mjs`  
Expected: FAIL porque o módulo atual não importa Three.js nem cria `InstancedMesh`.

- [ ] **Step 4: Implementar montagem e loop mínimo**

`mountParticleSphere()` deve:

1. mesclar `options` sobre `PARTICLE_SPHERE_PRESET` e derivar settings;
2. medir o contêiner e criar renderer com alpha/antialias;
3. criar canvas interno 2,5x, FOV ajustado e câmera fora da esfera;
4. criar `SphereGeometry(settings.particleSize * 0.15, 8, 8)`;
5. criar `MeshBasicMaterial` verde com `AdditiveBlending`;
6. popular `InstancedMesh` com exatamente 2.026 matrizes;
7. adicionar mesh ao Group e Group à Scene;
8. iniciar requestAnimationFrame e atualizar `group.rotation.y` com delta time;
9. ignorar `prefers-reduced-motion` para auto-rotação;
10. pausar/cancelar na aba oculta, redimensionar via ResizeObserver e liberar todos os recursos em `destroy()`;
11. capturar erro de renderer/WebGL e retornar controlador noop sem remover conteúdo textual.

Use `Float32Array` para posições, deslocamentos e velocidades; reutilize uma `Matrix4` e vetores temporários.

- [ ] **Step 5: Executar testes e sintaxe**

Run: `node --test tests/js/particle_sphere.test.mjs`  
Expected: testes do modelo e runtime PASS.

Run: `node --check static/js/system/particle_sphere.mjs`  
Expected: código de saída 0.

---

### Task 3: Arraste, cursor e explosão 3D

**Files:**
- Modify: `static/js/system/particle_sphere.mjs`
- Modify: `tests/js/particle_sphere.test.mjs`

**Interfaces:**
- Consumes: controlador e estruturas criadas por `mountParticleSphere()`.
- Produces: Pointer Events para drag, hover tracking, cursor repulsion, click/touch scatter e retorno.

- [ ] **Step 1: Escrever testes falhos das interações**

Adicionar testes comportamentais ao ambiente falso:

```js
test('drag speed 12 rotates immediately and smoothing zero adds no throw', () => {
  const fake = createThreeEnvironment();
  const controller = mountParticleSphere(fake.container, undefined, fake.environment);
  fake.dispatchCanvas('pointerdown', { clientX: 500, clientY: 300, pointerId: 1 });
  fake.dispatchCanvas('pointermove', { clientX: 560, clientY: 330, pointerId: 1 });
  fake.runFrame(16.67);
  const group = fake.latestScene.getObjectByName('database-particle-group');
  const dragged = { x: group.rotation.x, y: group.rotation.y };
  fake.dispatchCanvas('pointerup', { clientX: 560, clientY: 330, pointerId: 1 });
  fake.runFrame(33.34);
  assert.equal(group.rotation.x, dragged.x);
  assert.ok(group.rotation.y > dragged.y); // only automatic Left-to-Right rotation
  controller.destroy();
});

test('cursor repels only front particles within 75 pixels', () => {
  const fake = createThreeEnvironment();
  const controller = mountParticleSphere(fake.container, undefined, fake.environment);
  const before = fake.captureInstanceMatrices();
  fake.dispatchCanvas('pointermove', { clientX: 740, clientY: 324, pointerId: 1 });
  fake.runFrame(16.67);
  const after = fake.captureInstanceMatrices();
  assert.ok(hasMovedFrontParticleInsideRadius(before, after, 75));
  assert.equal(hasMovedBackParticle(before, after), false);
  controller.destroy();
});

test('click force 10 scatters in 3D, accumulates, and returns', () => {
  const fake = createThreeEnvironment();
  const controller = mountParticleSphere(fake.container, undefined, fake.environment);
  const baseline = fake.captureInstanceMatrices();
  fake.dispatchCanvas('click', { clientX: 740, clientY: 324 });
  fake.dispatchCanvas('click', { clientX: 740, clientY: 324 });
  fake.runFramesThrough(1500);
  assert.ok(fake.maximumDisplacementAfterFirstFrame(baseline) > 0);
  assert.ok(fake.doubleClickDisplacement() > fake.singleClickDisplacement());
  assert.ok(fake.maximumCurrentDisplacement(baseline) < 0.01);
  controller.destroy();
});
```

Os helpers devem derivar frente/fundo e distância usando as matrizes reais, câmera e projeção Three.js; não podem apenas verificar callbacks.

- [ ] **Step 2: Executar o RED**

Run: `node --test --test-name-pattern="drag|cursor|click force" tests/js/particle_sphere.test.mjs`  
Expected: FAIL porque listeners e física interativa ainda não existem no runtime Three.js.

- [ ] **Step 3: Implementar interações do preset**

- Pointer down/move/up: atualizar target yaw/pitch usando sensibilidade derivada de drag speed 12; lerp factor 1; velocity zero após soltar.
- Hover: rastrear ponteiro, mas `stopOnHover=false` nunca pausa auto-rotação.
- Cursor: projetar posição atual, exigir camada frontal, distância menor que 75 px e aplicar força derivada de strength 10.
- Clique/toque: converter coordenada para NDC, unproject pela câmera, calcular vetor radial 3D, acumular velocidade com click force 10.
- Física: friction `0.94`, return force `0.015`, scatter friction `0.95`; atualizar displacement e matrizes a cada frame.
- Touch/pointer: não bloquear rolagem vertical normal; usar `touch-action: pan-y` e cancelar apenas gesto de arraste claro.

- [ ] **Step 4: Executar GREEN e regressão JavaScript**

Run: `node --test tests/js/particle_sphere.test.mjs`  
Expected: todos os testes PASS.

Run: `node --check static/js/system/particle_sphere.mjs`  
Expected: código de saída 0.

---

### Task 4: Bundle e integração condicional no template

**Files:**
- Modify: `package.json`
- Create (generated): `static/js/system/particle_sphere.bundle.js`
- Modify: `templates/system/index.html`
- Modify: `static/css/system/particle_sphere.css`
- Modify: `tests/test_system_home_particle_sphere.py`

**Interfaces:**
- Consumes: `mountParticleSphere()` e `PARTICLE_SPHERE_PRESET`.
- Produces: bundle IIFE carregado somente na home de Banco de Dados.

- [ ] **Step 1: Escrever teste de template falho para o bundle e host WebGL**

Atualizar o teste Banco de Dados para exigir:

```python
self.assertIn(b'id="database-particle-sphere"', response.data)
self.assertIn(b'data-particle-sphere-webgl', response.data)
self.assertIn(b'js/system/particle_sphere.bundle.js', response.data)
self.assertNotIn(b'js/system/particle_sphere.mjs', response.data)
```

No teste de Logística, exigir ausência de `data-particle-sphere-webgl` e do bundle.

- [ ] **Step 2: Executar o RED do template**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_system_home_particle_sphere -v`  
Expected: FAIL porque o template ainda usa canvas e módulo `.mjs`.

- [ ] **Step 3: Adicionar entrada automática e script de build**

No final de `particle_sphere.mjs`, montar somente quando o host existir:

```js
const host = typeof document === 'undefined'
  ? null
  : document.querySelector('[data-particle-sphere-webgl]');

if (host) mountParticleSphere(host);
```

Adicionar scripts:

```json
"build:particle-sphere": "esbuild static/js/system/particle_sphere.mjs --bundle --minify --format=iife --platform=browser --target=es2018 --outfile=static/js/system/particle_sphere.bundle.js",
"build": "npm run build:id && npm run build:particle-sphere"
```

Run: `npm run build:particle-sphere`  
Expected: bundle criado sem imports externos.

- [ ] **Step 4: Atualizar template e CSS**

Trocar o canvas por host decorativo:

```html
<div
  id="database-particle-sphere"
  class="database-particle-hero__canvas"
  data-particle-sphere-webgl
  aria-hidden="true"
></div>
```

Carregar `particle_sphere.bundle.js` com `defer`. Garantir que o canvas inserido pelo renderer ocupe o host, receba `pointer-events: auto` e `touch-action: pan-y`; conteúdo, veil, menu e top bar preservam os z-index atuais.

- [ ] **Step 5: Executar GREEN do template e build**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_system_home_particle_sphere -v`  
Expected: 4 testes PASS.

Run: `npm run build:particle-sphere`  
Expected: código de saída 0.

---

### Task 5: Regressão completa e validação visual

**Files:**
- Verify: todos os arquivos das Tasks 1–4.

**Interfaces:**
- Consumes: `/system/banco-dados`, bundle gerado e assets locais.
- Produces: evidência automatizada e visual da implementação completa.

- [ ] **Step 1: Executar verificações automatizadas frescas**

Run: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`  
Expected: pelo menos 48 testes Python PASS.

Run: `node --test tests/js/particle_sphere.test.mjs`  
Expected: todos os testes JavaScript PASS.

Run: `npm run build:particle-sphere`  
Expected: bundle recompilado com código de saída 0.

Run: `node --check static/js/system/particle_sphere.mjs`  
Expected: código de saída 0.

- [ ] **Step 2: Validar desktop no navegador**

Confirmar em `/system/banco-dados`:

- WebGL canvas presente e bundle carregado uma vez;
- exatamente 2.026 instâncias verdes `#0DFF00` com brilho aditivo;
- rotação Left to Right contínua, inclusive com movimento reduzido;
- hover não interrompe rotação;
- arraste responde imediatamente e, após soltar, mantém apenas auto-rotação;
- cursor afasta somente partículas frontais no raio de 75 px;
- clique/toque com força 10 dispersa, acumula e retorna;
- menu/top bar clicáveis, zero overflow horizontal e console sem erro do componente.

- [ ] **Step 3: Validar responsividade e isolamento**

Recolher/reabrir o menu e confirmar resize do renderer. Validar viewport estreita, rolagem vertical e interação. Abrir `/system/logistica` e confirmar ausência do host/bundle/WebGL e presença da imagem estática.

- [ ] **Step 4: Limpar recursos temporários**

Encerrar somente o servidor temporário identificado, liberar a porta, remover launcher/logs temporários e finalizar todas as abas do navegador.
