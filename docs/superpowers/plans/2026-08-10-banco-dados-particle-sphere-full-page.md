# Banco de Dados Full-Page Particle Sphere Revision Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fazer a esfera ocupar toda a área principal da home de Banco de Dados e garantir clique, arraste e toque mesmo com movimento reduzido.

**Architecture:** O template aplicará uma classe exclusiva ao elemento `main` de Banco de Dados, permitindo que o CSS transforme apenas essa home em uma superfície integral. O módulo Canvas separará movimento automático de interação manual: Pointer Events serão sempre registrados, enquanto `prefers-reduced-motion` bloqueará somente o loop automático e permitirá uma animação curta iniciada pelo usuário.

**Tech Stack:** Flask, Jinja2, CSS, Canvas 2D, JavaScript ES modules, Python `unittest`, Node.js `node:test`.

## Global Constraints

- Cobrir somente a área à direita do menu lateral e abaixo da barra superior.
- Não bloquear nem modificar o menu lateral e a barra superior.
- Manter o efeito exclusivo de `/system/banco-dados`.
- Não adicionar dependências ou alterar rotas, permissões e banco de dados.
- Preservar `prefers-reduced-motion`: sem rotação automática contínua, mas com interação manual.
- O workspace não possui metadados Git válidos; usar checkpoints de teste em vez de commits.

---

### Task 1: Transformar somente o main de Banco de Dados em superfície integral

**Files:**
- Modify: `tests/test_system_home_particle_sphere.py`
- Modify: `templates/system/index.html`
- Modify: `static/css/system/particle_sphere.css`

**Interfaces:**
- Consumes: bloco `main_extra_classes` de `templates/base.html` e `system_name`.
- Produces: classe `database-particle-home-main` apenas em `/system/banco-dados`.

- [ ] **Step 1: Acrescentar testes de isolamento da classe de página inteira**

```python
def test_database_home_expands_only_its_main_surface(self):
    response = self.client.get('/system/banco-dados')
    self.assertIn(b'database-particle-home-main', response.data)
    self.assertIn(b'database-particle-home-surface', response.data)

def test_other_system_home_does_not_expand_main_surface(self):
    response = self.client.get('/system/logistica')
    self.assertNotIn(b'database-particle-home-main', response.data)
    self.assertNotIn(b'database-particle-home-surface', response.data)
```

- [ ] **Step 2: Executar RED**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_system_home_particle_sphere -v`

Expected: os dois novos testes falham porque as classes ainda não existem.

- [ ] **Step 3: Aplicar a classe condicional ao main e à superfície**

```jinja2
{% block main_extra_classes %}{% if system_name == 'banco-dados' %}database-particle-home-main{% endif %}{% endblock %}

<div class="section database-particle-home-surface">
  <section class="database-particle-hero" ...>
```

A classe `database-particle-home-surface` deve existir somente dentro do ramo `system_name == 'banco-dados'`; os demais sistemas mantêm a estrutura atual.

- [ ] **Step 4: Substituir o card pelo preenchimento integral**

```css
main.main-content.database-particle-home-main {
  min-height: 100svh;
  padding-right: 0;
  padding-bottom: 0;
  padding-left: 0;
  background: #050505;
}

.database-particle-home-main .page-content-shell,
.database-particle-home-surface {
  width: 100%;
  min-height: calc(100svh - var(--nav-height) - 12px);
}

.database-particle-hero {
  width: 100%;
  max-width: none;
  min-height: calc(100svh - var(--nav-height) - 12px);
  margin: 0;
  border: 0;
  border-radius: 0;
  box-shadow: none;
}
```

Manter o canvas com `position: absolute; inset: 0; pointer-events: auto;` e o conteúdo/gradiente com `pointer-events: none`.

- [ ] **Step 5: Executar GREEN**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_system_home_particle_sphere -v`

Expected: todos os testes do arquivo passam.

### Task 2: Tornar Pointer Events independentes de movimento reduzido

**Files:**
- Modify: `tests/js/particle_sphere.test.mjs`
- Modify: `static/js/system/particle_sphere.mjs`

**Interfaces:**
- Consumes: `mountParticleSphere(canvas, environment)`.
- Produces: controlador com `destroy()` e `renderOnce()`; eventos registrados em todos os modos.

- [ ] **Step 1: Criar fake canvas capaz de despachar eventos e registrar partículas desenhadas**

```javascript
function createInteractiveCanvas({ width = 800, height = 480 } = {}) {
  const listeners = new Map();
  const frames = [];
  const context = {
    setTransform() {}, clearRect() { frames.push([]); }, beginPath() {}, fill() {},
    arc(x, y) { frames.at(-1).push([x, y]); },
    set fillStyle(value) {}, set globalCompositeOperation(value) {},
  };
  return {
    canvas: {
      width: 0, height: 0, getContext: () => context,
      getBoundingClientRect: () => ({ left: 0, top: 0, width, height }),
      addEventListener(type, handler) { listeners.set(type, handler); },
      removeEventListener(type) { listeners.delete(type); },
      setPointerCapture() {}, releasePointerCapture() {},
    },
    dispatch(type, event) { listeners.get(type)?.({ pointerId: 1, clientX: 600, clientY: 240, cancelable: false, ...event }); },
    frames,
    listeners,
  };
}
```

- [ ] **Step 2: Escrever testes que reproduzem a falha atual**

```javascript
test('reduced motion still registers manual pointer interaction', () => {
  const fake = createInteractiveCanvas();
  mountParticleSphere(fake.canvas, {
    reducedMotion: true, devicePixelRatio: 1,
    requestFrame: () => 1, cancelFrame() {}, now: () => 0,
  });
  assert.ok(fake.listeners.has('pointerdown'));
  assert.ok(fake.listeners.has('pointermove'));
  assert.ok(fake.listeners.has('pointerup'));
});

test('dragging changes the projected sphere in reduced motion', () => {
  const fake = createInteractiveCanvas();
  mountParticleSphere(fake.canvas, {
    reducedMotion: true, devicePixelRatio: 1,
    requestFrame: () => 1, cancelFrame() {}, now: () => 0,
  });
  const before = fake.frames.at(-1)[100];
  fake.dispatch('pointerdown', { clientX: 600, clientY: 240 });
  fake.dispatch('pointermove', { clientX: 680, clientY: 240 });
  const after = fake.frames.at(-1)[100];
  assert.notDeepEqual(after, before);
});
```

- [ ] **Step 3: Executar RED**

Run: `node --test tests/js/particle_sphere.test.mjs`

Expected: falha porque o ramo `if (!reducedMotion)` ainda impede o registro dos três listeners.

- [ ] **Step 4: Registrar eventos sempre e redesenhar durante interação manual**

Remover o condicional que envolve `listen(canvas, ...)`. Nos handlers:

```javascript
function requestInteractionFrame(duration = 0) {
  state.interactionUntil = Math.max(state.interactionUntil, now() + duration);
  if (reducedMotion && duration === 0) renderOnce(now());
  else schedule();
}

function onPointerMove(event) {
  const position = pointerPosition(event);
  state.pointerX = position.x;
  state.pointerY = position.y;
  if (!state.pointerDown || event.pointerId !== state.activePointerId) return;
  const deltaX = position.x - state.pointerLastX;
  const deltaY = position.y - state.pointerLastY;
  const totalX = position.x - state.pointerStartX;
  const totalY = position.y - state.pointerStartY;
  state.pointerMoved ||= Math.hypot(totalX, totalY) > 4;
  state.yaw += deltaX * 0.006;
  state.pitch = Math.max(-1.25, Math.min(1.25, state.pitch + deltaY * 0.006));
  state.yawVelocity = reducedMotion ? 0 : deltaX * 0.0016;
  state.pitchVelocity = reducedMotion ? 0 : deltaY * 0.0016;
  state.pointerLastX = position.x;
  state.pointerLastY = position.y;
  requestInteractionFrame();
}

function finishPointer(event) {
  if (!state.pointerMoved) {
    applyClickImpulse(state.pointerX, state.pointerY);
    requestInteractionFrame(reducedMotion ? 480 : 0);
  }
  canvas.releasePointerCapture?.(event.pointerId);
  state.pointerDown = false;
  state.activePointerId = null;
}
```

Atualizar `schedule()` para permitir frames em movimento reduzido somente enquanto `state.interactionUntil > now()`. Ao expirar, zerar offsets e velocidades residuais, desenhar o estado final e não agendar novo frame.

- [ ] **Step 5: Tornar a esfera maior na superfície integral**

Em `resize()`, usar raio de `0.42` da menor dimensão no desktop e centro em `74%` da largura; manter raio móvel em torno de `0.34` e centro superior.

- [ ] **Step 6: Executar GREEN e sintaxe**

Run: `node --test tests/js/particle_sphere.test.mjs`

Run: `node --check static\js\system\particle_sphere.mjs`

Expected: todos os testes passam e a sintaxe termina com exit code 0.

### Task 3: Verificação integrada

**Files:**
- Verify: `templates/system/index.html`
- Verify: `static/css/system/particle_sphere.css`
- Verify: `static/js/system/particle_sphere.mjs`
- Verify: `tests/test_system_home_particle_sphere.py`
- Verify: `tests/js/particle_sphere.test.mjs`

- [ ] **Step 1: Executar suítes dedicadas e regressão completa**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_system_home_particle_sphere -v`

Run: `node --test tests/js/particle_sphere.test.mjs`

Run: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`

Expected: zero falhas.

- [ ] **Step 2: Validar cobertura e hit target no navegador**

Em `/system/banco-dados`, verificar que o retângulo da superfície começa abaixo da barra, ocupa toda a largura do `main`, termina no fim visível da janela e que `document.elementFromPoint()` sobre a esfera retorna o canvas.

- [ ] **Step 3: Validar interação manual**

Arrastar a esfera e clicar no centro; confirmar mudança visual, dispersão e retorno. Repetir com movimento reduzido quando a superfície permitir emulação, ou usar o teste Node como evidência determinística.

- [ ] **Step 4: Validar menu e regressão visual**

Recolher/reabrir o menu e confirmar redimensionamento do canvas. Abrir `/system/logistica` e confirmar ausência das classes, do canvas e do módulo.
