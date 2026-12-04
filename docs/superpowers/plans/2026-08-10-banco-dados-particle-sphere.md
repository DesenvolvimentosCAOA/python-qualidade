# Banco de Dados Particle Sphere Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Exibir uma esfera de partículas interativa como fundo do hero da home de Banco de Dados, sem alterar as demais homes do QAPP.

**Architecture:** O template genérico de sistemas terá um ramo exclusivo para `banco-dados`, carregando CSS e JavaScript próprios. Um módulo ECMAScript autocontido renderizará uma esfera projetada em Canvas 2D, com núcleo matemático testável, interação por Pointer Events e controles de ciclo de vida para responsividade, visibilidade e movimento reduzido.

**Tech Stack:** Flask, Jinja2, CSS, Canvas 2D, JavaScript ES modules, Python `unittest`, Node.js `node:test`.

## Global Constraints

- Aplicar o efeito apenas quando `system_name == 'banco-dados'` na rota `/system/banco-dados`.
- Remover a ilustração estática `img/system/Banco-Dados.png` somente da home de Banco de Dados.
- Não adicionar React, Three.js, bibliotecas de animação ou dependências de rede.
- Manter título e orientação como HTML semântico e o canvas como decorativo com `aria-hidden="true"`.
- Respeitar `prefers-reduced-motion: reduce`, toque, redimensionamento e aba/página oculta.
- Preservar rotas, permissões, menus e homes dos demais módulos.
- O workspace não possui metadados Git válidos (`git status` retorna “not a git repository”); substituir passos de commit por checkpoints de testes e inspeção dos arquivos alterados.

---

### Task 1: Integrar o hero exclusivamente à home de Banco de Dados

**Files:**
- Create: `tests/test_system_home_particle_sphere.py`
- Modify: `templates/system/index.html`
- Create: `static/css/system/particle_sphere.css`

**Interfaces:**
- Consumes: `system_name` e `system_title` fornecidos por `app/routes/system.py::system_home`.
- Produces: `#database-particle-sphere`, `[data-particle-sphere-hero]` e carregamento condicional dos assets da esfera.

- [ ] **Step 1: Escrever testes de rota que distingam Banco de Dados dos demais sistemas**

```python
import unittest

from app import create_app


class SystemHomeParticleSphereTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config.update(TESTING=True)
        self.client = self.app.test_client()
        with self.client.session_transaction() as user_session:
            user_session["user_id"] = 1
            user_session["username"] = "0000000"
            user_session["perfil"] = "Administrador"

    def test_database_home_renders_interactive_particle_hero(self):
        response = self.client.get("/system/banco-dados")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'data-particle-sphere-hero', response.data)
        self.assertIn(b'id="database-particle-sphere"', response.data)
        self.assertIn(b'aria-hidden="true"', response.data)
        self.assertIn(b'js/system/particle_sphere.mjs', response.data)
        self.assertNotIn(b'img/system/Banco-Dados.png', response.data)

    def test_other_system_home_keeps_existing_static_artwork(self):
        response = self.client.get("/system/logistica")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b'data-particle-sphere-hero', response.data)
        self.assertNotIn(b'id="database-particle-sphere"', response.data)
        self.assertNotIn(b'js/system/particle_sphere.mjs', response.data)
        self.assertIn(b'img/system/Logistica.png', response.data)
```

- [ ] **Step 2: Executar os testes e confirmar a falha pelo hero ausente**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_system_home_particle_sphere -v`

Expected: o primeiro teste falha porque o canvas e o módulo ainda não existem; o segundo continua passando.

- [ ] **Step 3: Criar o ramo Jinja exclusivo do Banco de Dados**

Atualizar o mapa para não associar uma imagem estática a Banco de Dados e renderizar o hero no lugar do cabeçalho simples:

```jinja2
{% set system_image_map = {
  'logistica': 'img/system/Logistica.png',
  'sqe': 'img/system/SQE.png'
} %}

{% if system_name == 'banco-dados' %}
<link rel="stylesheet" href="{{ url_for('static', filename='css/system/particle_sphere.css', v='20260810a') }}">
<section class="database-particle-hero" data-particle-sphere-hero aria-labelledby="database-home-title">
  <canvas id="database-particle-sphere" class="database-particle-hero__canvas" aria-hidden="true"></canvas>
  <div class="database-particle-hero__veil" aria-hidden="true"></div>
  <div class="database-particle-hero__content">
    <div class="database-particle-hero__badge"><i class="bi bi-database" aria-hidden="true"></i><span>Sistema</span></div>
    <h1 id="database-home-title" class="database-particle-hero__title">{{ system_title }}</h1>
    <p class="database-particle-hero__description">Use o menu à esquerda para navegar.</p>
    <p class="database-particle-hero__hint" aria-hidden="true"><i class="bi bi-hand-index-thumb"></i> Arraste para explorar</p>
  </div>
</section>
{% else %}
<div class="mx-auto flex w-full max-w-5xl flex-col items-center text-center">
  <div class="mb-6 inline-flex items-center gap-2 rounded-full border border-primary/20 bg-primary/10 px-4 py-2 text-sm font-semibold text-primary shadow-sm">
    <i class="bi bi-grid text-lg"></i><span>Sistema</span>
  </div>
  <h1 class="page-title m-0 max-w-4xl text-center text-4xl font-extrabold tracking-tight text-base-content md:text-5xl">
    {{ system_title or (system_name|upper) }}
  </h1>
  <p class="mt-4 max-w-2xl text-lg font-medium leading-relaxed text-base-content/70 md:text-xl">
    Use o menu à esquerda para navegar.
  </p>
</div>
{% if system_image %}
<div class="mt-10 flex justify-center">
  <div class="w-full max-w-5xl overflow-hidden rounded-[2rem] border border-base-300/70 bg-gradient-to-b from-base-100 via-base-100 to-base-200/70 px-6 py-10 shadow-[0_20px_60px_rgba(15,23,42,0.10)] md:px-10">
    <div class="mb-8 flex justify-center"><div class="h-px w-full max-w-md bg-gradient-to-r from-transparent via-primary/40 to-transparent"></div></div>
    <img src="{{ url_for('static', filename=system_image) }}" alt="{{ system_title or (system_name|upper) }}" class="mx-auto block max-h-[420px] w-auto max-w-full object-contain" loading="eager">
  </div>
</div>
{% endif %}
{% endif %}
```

No bloco `scripts`, carregar o módulo apenas para o sistema correto:

```jinja2
{% block scripts %}
  {% if system_name == 'banco-dados' %}
  <script type="module" src="{{ url_for('static', filename='js/system/particle_sphere.mjs', v='20260810a') }}"></script>
  {% endif %}
{% endblock %}
```

- [ ] **Step 4: Criar os estilos visuais e responsivos do hero**

Implementar em `static/css/system/particle_sphere.css`:

```css
.database-particle-hero {
  position: relative;
  isolation: isolate;
  display: grid;
  min-height: clamp(22.5rem, 58vh, 32.5rem);
  overflow: hidden;
  border: 1px solid rgba(251, 146, 60, .24);
  border-radius: 2rem;
  background: radial-gradient(circle at 72% 42%, #311205 0, #120a08 34%, #050505 72%);
  box-shadow: 0 24px 70px rgba(15, 23, 42, .22);
  color: #fff;
}

.database-particle-hero__canvas,
.database-particle-hero__veil {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.database-particle-hero__canvas { cursor: grab; touch-action: pan-y; }
.database-particle-hero__canvas:active { cursor: grabbing; }
.database-particle-hero__veil {
  pointer-events: none;
  background: linear-gradient(90deg, rgba(3, 3, 3, .88) 0%, rgba(3, 3, 3, .55) 48%, rgba(3, 3, 3, .08) 100%);
}

.database-particle-hero__content {
  position: relative;
  z-index: 2;
  align-self: center;
  width: min(100%, 45rem);
  padding: clamp(2rem, 6vw, 5rem);
  pointer-events: none;
}

.database-particle-hero__badge,
.database-particle-hero__hint {
  display: inline-flex;
  align-items: center;
  gap: .5rem;
  width: max-content;
  border: 1px solid rgba(251, 146, 60, .38);
  border-radius: 999px;
  background: rgba(124, 45, 18, .22);
  color: #fed7aa;
  backdrop-filter: blur(10px);
}
.database-particle-hero__badge { padding: .5rem .85rem; font-size: .82rem; font-weight: 700; }
.database-particle-hero__title { max-width: 42rem; margin: 1.25rem 0 0; color: #fff; font-size: clamp(2.35rem, 6vw, 4.75rem); line-height: .96; letter-spacing: -.05em; text-shadow: 0 8px 32px #000; }
.database-particle-hero__description { max-width: 34rem; margin-top: 1.25rem; color: rgba(255,255,255,.76); font-size: clamp(1rem, 2vw, 1.2rem); font-weight: 600; }
.database-particle-hero__hint { margin-top: 1.5rem; padding: .42rem .72rem; border-color: rgba(255,255,255,.16); background: rgba(0,0,0,.24); color: rgba(255,255,255,.66); font-size: .75rem; }

@media (max-width: 640px) {
  .database-particle-hero { min-height: 25rem; border-radius: 1.5rem; }
  .database-particle-hero__content { align-self: end; display: flex; flex-direction: column; align-items: center; padding: 2rem 1.5rem; text-align: center; }
  .database-particle-hero__veil { background: linear-gradient(180deg, rgba(3,3,3,.08), rgba(3,3,3,.9) 72%); }
}

@media (prefers-reduced-motion: reduce) {
  .database-particle-hero__hint { display: none; }
}
```

- [ ] **Step 5: Executar os testes e confirmar o ramo correto**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_system_home_particle_sphere -v`

Expected: 2 testes PASS; Banco de Dados contém o hero e Logística mantém a imagem existente.

- [ ] **Step 6: Checkpoint sem Git**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_system_home_particle_sphere -v`

Expected: 2 testes PASS antes de iniciar a lógica Canvas.

### Task 2: Implementar e testar a esfera Canvas

**Files:**
- Create: `tests/js/particle_sphere.test.mjs`
- Create: `static/js/system/particle_sphere.mjs`

**Interfaces:**
- Consumes: canvas `#database-particle-sphere` e seu retângulo responsivo.
- Produces: `particleCountForWidth(width)`, `createFibonacciSphere(count)`, `rotatePoint(point, pitch, yaw)` e `mountParticleSphere(canvas, environment?)`.

- [ ] **Step 1: Escrever testes do núcleo matemático e do primeiro frame real**

```javascript
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  createFibonacciSphere,
  mountParticleSphere,
  particleCountForWidth,
  rotatePoint,
} from '../../static/js/system/particle_sphere.mjs';

test('particleCountForWidth reduces work on narrow screens', () => {
  assert.equal(particleCountForWidth(390), 1200);
  assert.equal(particleCountForWidth(900), 2600);
  assert.equal(particleCountForWidth(1440), 4200);
});

test('createFibonacciSphere returns unit vectors distributed across both hemispheres', () => {
  const points = createFibonacciSphere(101);
  assert.equal(points.length, 101);
  assert.ok(points.some((point) => point.y < 0));
  assert.ok(points.some((point) => point.y > 0));
  for (const point of [points[0], points[50], points[100]]) {
    assert.ok(Math.abs(Math.hypot(point.x, point.y, point.z) - 1) < 1e-9);
  }
});

test('rotatePoint applies yaw without changing vector length', () => {
  const rotated = rotatePoint({ x: 1, y: 0, z: 0 }, 0, Math.PI / 2);
  assert.ok(Math.abs(rotated.x) < 1e-9);
  assert.ok(Math.abs(rotated.z + 1) < 1e-9);
  assert.ok(Math.abs(Math.hypot(rotated.x, rotated.y, rotated.z) - 1) < 1e-9);
});

test('mountParticleSphere draws a frame and releases owned resources', () => {
  const calls = { arc: 0, added: [], removed: [], cancelled: [] };
  const context = {
    setTransform() {}, clearRect() {}, beginPath() {}, fill() {},
    arc() { calls.arc += 1; },
    createRadialGradient() { return { addColorStop() {} }; },
    set fillStyle(value) {}, set globalCompositeOperation(value) {},
  };
  const canvas = {
    width: 0, height: 0,
    getContext: () => context,
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 800, height: 480 }),
    addEventListener: (type) => calls.added.push(type),
    removeEventListener: (type) => calls.removed.push(type),
    setPointerCapture() {}, releasePointerCapture() {},
  };
  let scheduled;
  const controller = mountParticleSphere(canvas, {
    devicePixelRatio: 1,
    reducedMotion: false,
    requestFrame: (callback) => { scheduled = callback; return 17; },
    cancelFrame: (id) => calls.cancelled.push(id),
    now: () => 0,
  });

  scheduled(16);
  assert.ok(calls.arc > 0);
  assert.ok(calls.added.includes('pointerdown'));
  controller.destroy();
  assert.ok(calls.removed.includes('pointerdown'));
  assert.ok(calls.cancelled.length > 0);
});

test('mountParticleSphere renders once when reduced motion is requested', () => {
  let scheduledCount = 0;
  const context = {
    setTransform() {}, clearRect() {}, beginPath() {}, arc() {}, fill() {},
    createRadialGradient() { return { addColorStop() {} }; },
    set fillStyle(value) {}, set globalCompositeOperation(value) {},
  };
  const canvas = {
    width: 0, height: 0,
    getContext: () => context,
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 390, height: 400 }),
    addEventListener() {}, removeEventListener() {},
  };

  const controller = mountParticleSphere(canvas, {
    devicePixelRatio: 1,
    reducedMotion: true,
    requestFrame: () => { scheduledCount += 1; return 1; },
    cancelFrame() {},
    now: () => 0,
  });

  assert.equal(scheduledCount, 0);
  controller.destroy();
});
```

- [ ] **Step 2: Executar os testes Node e confirmar a falha pelo módulo ausente**

Run: `node --test tests/js/particle_sphere.test.mjs`

Expected: FAIL com `ERR_MODULE_NOT_FOUND` para `particle_sphere.mjs`.

- [ ] **Step 3: Implementar as funções puras mínimas**

```javascript
export function particleCountForWidth(width) {
  if (width < 640) return 1200;
  if (width < 1200) return 2600;
  return 4200;
}

export function createFibonacciSphere(count) {
  const points = [];
  const goldenAngle = Math.PI * (3 - Math.sqrt(5));
  for (let index = 0; index < count; index += 1) {
    const y = 1 - (index / Math.max(1, count - 1)) * 2;
    const radius = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = goldenAngle * index;
    points.push({ x: Math.cos(theta) * radius, y, z: Math.sin(theta) * radius });
  }
  return points;
}

export function rotatePoint(point, pitch, yaw) {
  const cosYaw = Math.cos(yaw);
  const sinYaw = Math.sin(yaw);
  const yawX = point.x * cosYaw + point.z * sinYaw;
  const yawZ = -point.x * sinYaw + point.z * cosYaw;
  const cosPitch = Math.cos(pitch);
  const sinPitch = Math.sin(pitch);
  return {
    x: yawX,
    y: point.y * cosPitch - yawZ * sinPitch,
    z: point.y * sinPitch + yawZ * cosPitch,
  };
}
```

- [ ] **Step 4: Implementar `mountParticleSphere` com ciclo de vida controlado**

Usar a assinatura abaixo e manter todas as dependências do navegador substituíveis no teste:

```javascript
export function mountParticleSphere(canvas, environment = {}) {
  const context = canvas?.getContext?.('2d', { alpha: true });
  if (!context) return { destroy() {}, renderOnce() {} };

  const requestFrame = environment.requestFrame ?? window.requestAnimationFrame.bind(window);
  const cancelFrame = environment.cancelFrame ?? window.cancelAnimationFrame.bind(window);
  const reducedMotion = environment.reducedMotion
    ?? window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const pixelRatio = Math.min(environment.devicePixelRatio ?? window.devicePixelRatio ?? 1, 1.75);

  const state = {
    width: 0, height: 0, radius: 0, centerX: 0, centerY: 0,
    pitch: -.12, yaw: 0, pitchVelocity: 0, yawVelocity: 0,
    pointerX: -10_000, pointerY: -10_000, pointerDown: false,
    pointerStartX: 0, pointerStartY: 0, pointerMoved: false,
    visible: true, destroyed: false, frameId: null, lastTime: 0,
    points: [], offsetsX: null, offsetsY: null, velocitiesX: null, velocitiesY: null,
  };

  function resize() {
    const rect = canvas.getBoundingClientRect();
    state.width = Math.max(1, rect.width);
    state.height = Math.max(1, rect.height);
    canvas.width = Math.round(state.width * pixelRatio);
    canvas.height = Math.round(state.height * pixelRatio);
    context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    state.radius = Math.min(state.width, state.height) * (state.width < 640 ? .31 : .37);
    state.centerX = state.width < 640 ? state.width * .5 : state.width * .7;
    state.centerY = state.width < 640 ? state.height * .36 : state.height * .5;
    state.points = createFibonacciSphere(particleCountForWidth(state.width));
    state.offsetsX = new Float32Array(state.points.length);
    state.offsetsY = new Float32Array(state.points.length);
    state.velocitiesX = new Float32Array(state.points.length);
    state.velocitiesY = new Float32Array(state.points.length);
  }

  function renderOnce(timestamp = 0) {
    const elapsed = Math.min(32, Math.max(0, timestamp - state.lastTime));
    state.lastTime = timestamp;
    if (!reducedMotion && !state.pointerDown) state.yaw += elapsed * .00018 + state.yawVelocity;
    state.pitch += state.pitchVelocity;
    state.yawVelocity *= .93;
    state.pitchVelocity *= .93;
    context.clearRect(0, 0, state.width, state.height);
    context.globalCompositeOperation = 'lighter';
    for (let index = 0; index < state.points.length; index += 1) {
      const rotated = rotatePoint(state.points[index], state.pitch, state.yaw);
      const perspective = 1 / (1.7 - rotated.z * .42);
      const baseX = state.centerX + rotated.x * state.radius * perspective;
      const baseY = state.centerY + rotated.y * state.radius * perspective;
      const dx = baseX - state.pointerX;
      const dy = baseY - state.pointerY;
      const distance = Math.hypot(dx, dy) || 1;
      if (!reducedMotion && rotated.z > -.15 && distance < 75) {
        const force = (1 - distance / 75) * 1.8;
        state.velocitiesX[index] += (dx / distance) * force;
        state.velocitiesY[index] += (dy / distance) * force;
      }
      state.velocitiesX[index] += -state.offsetsX[index] * .045;
      state.velocitiesY[index] += -state.offsetsY[index] * .045;
      state.velocitiesX[index] *= .88;
      state.velocitiesY[index] *= .88;
      state.offsetsX[index] += state.velocitiesX[index];
      state.offsetsY[index] += state.velocitiesY[index];
      const depth = Math.max(.08, (rotated.z + 1) * .5);
      context.beginPath();
      context.arc(baseX + state.offsetsX[index], baseY + state.offsetsY[index], .45 + depth * 1.45, 0, Math.PI * 2);
      context.fillStyle = `rgba(255, ${Math.round(224 + depth * 31)}, ${Math.round(204 + depth * 51)}, ${.18 + depth * .72})`;
      context.fill();
    }
  }

  // schedule() chama renderOnce(), agenda outro frame somente quando visível e
  // registra o id em state.frameId. Pointer handlers atualizam coordenadas,
  // yaw/pitch e velocidades; um clique curto adiciona força radial aos buffers.
  // Observers chamam resize()/schedule(), e destroy() desfaz cada registro.

  return { destroy, renderOnce };
}
```

Regras exatas da implementação:

- raio visual entre 30% e 38% da menor dimensão, deslocado para a direita em desktop e centralizado no topo em mobile;
- rotação automática aproximada de `0.00018` rad/ms, suspensa com movimento reduzido;
- `pointermove` dentro de um raio de 75 px desloca somente pontos com `z > -0.15` e o offset retorna por amortecimento;
- `pointerdown` + movimento horizontal/vertical altera yaw/pitch; `pointerup` preserva velocidade com amortecimento entre frames;
- clique/toque curto aplica impulso radial equivalente ao `clickForce` de referência;
- `IntersectionObserver` e `visibilitychange` impedem novos frames quando o hero/aba não estiver visível;
- `ResizeObserver` refaz dimensões e densidade; fallback usa `window.resize`;
- com movimento reduzido, desenhar um frame estático e não manter loop contínuo;
- nenhuma alocação de array de partículas dentro de `renderFrame()`.

Ao final do módulo, montar somente se o canvas existir:

```javascript
const canvas = typeof document === 'undefined'
  ? null
  : document.getElementById('database-particle-sphere');

if (canvas) mountParticleSphere(canvas);
```

- [ ] **Step 5: Executar os testes Node e corrigir somente o necessário até ficarem verdes**

Run: `node --test tests/js/particle_sphere.test.mjs`

Expected: 5 testes PASS, sem warnings ou handles pendentes.

- [ ] **Step 6: Verificar sintaxe e o teste Flask após integrar o módulo**

Run: `node --check static/js/system/particle_sphere.mjs`

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_system_home_particle_sphere -v`

Expected: ambos os comandos terminam com exit code 0.

### Task 3: Verificação integrada, acessível e responsiva

**Files:**
- Verify: `templates/system/index.html`
- Verify: `static/css/system/particle_sphere.css`
- Verify: `static/js/system/particle_sphere.mjs`
- Verify: `tests/test_system_home_particle_sphere.py`
- Verify: `tests/js/particle_sphere.test.mjs`

**Interfaces:**
- Consumes: rota autenticada `/system/banco-dados` e assets locais.
- Produces: evidência automatizada e visual da experiência aprovada.

- [ ] **Step 1: Executar a suíte dedicada completa**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_system_home_particle_sphere -v`

Run: `node --test tests/js/particle_sphere.test.mjs`

Expected: todos os testes PASS.

- [ ] **Step 2: Executar regressão Python completa**

Run: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`

Expected: exit code 0 e nenhum teste com erro ou falha.

- [ ] **Step 3: Validar no navegador em desktop**

Abrir `/system/banco-dados` autenticado em aproximadamente 1440×900 e confirmar:

- hero contido, sem sobrepor o menu lateral;
- texto legível e esfera posicionada à direita;
- rotação automática, arraste, inércia, repulsão e clique;
- ausência de erros no console;
- animação suspensa ao trocar de aba ou rolar o hero para fora da viewport.

- [ ] **Step 4: Validar no navegador em viewport móvel**

Usar aproximadamente 390×844 e confirmar:

- hero compacto e texto dentro da área segura;
- esfera não cobre o título;
- rolagem vertical continua funcionando;
- toque curto dispersa e gesto claro arrasta a esfera;
- densidade visual é menor que em desktop.

- [ ] **Step 5: Validar movimento reduzido e fallback**

Emular `prefers-reduced-motion: reduce`, recarregar e confirmar esfera estática e dica de arraste oculta. Desabilitar Canvas 2D durante uma verificação isolada e confirmar que o gradiente e o conteúdo continuam visíveis sem erro não tratado.

- [ ] **Step 6: Confirmar ausência de regressão em outra home**

Abrir `/system/logistica` e confirmar que a imagem `Logistica.png` permanece, sem canvas, CSS visual aplicado ao conteúdo ou módulo da esfera carregado.

- [ ] **Step 7: Checkpoint final sem Git**

Repetir os comandos dos Steps 1 e 2 e registrar os totais de testes no relatório de entrega. Inspecionar os cinco arquivos do escopo para confirmar que nenhuma rota, permissão ou dependência foi alterada.
