/* Tema Cyberpunk: HUD, glitch do título, glitch de tela ao navegar, falhas raras e abertura.
   Tudo é decorativo (aria-hidden), desliga com prefers-reduced-motion e fora deste tema. */
(function () {
  const BOOT_KEY = 'qapp:cp-boot';
  const state = { clock: null, rare: null, observer: null };

  const isCyberpunk = () => (document.documentElement.getAttribute('data-theme') || '').toLowerCase() === 'cyberpunk';
  const reduceMotion = () => {
    try { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { return false; }
  };

  function formatNow() {
    const now = new Date();
    const pad = (value) => String(value).padStart(2, '0');
    return `${pad(now.getDate())}.${pad(now.getMonth() + 1)}.${now.getFullYear()} // ${pad(now.getHours())}:${pad(now.getMinutes())}`;
  }

  function updateHud() {
    const hud = document.getElementById('cp-hud');
    if (!hud) return;
    const system = String(document.body?.dataset?.currentSystem || 'central').toUpperCase();
    const parts = [
      ['span', 'cp-hud-tag', 'QAPP//OS'],
      ['span', '', `SISTEMA: `, system],
      ['span', '', formatNow()],
      ['span', 'cp-hud-live', 'REDE: ESTÁVEL'],
    ];
    hud.replaceChildren(...parts.map(([tag, className, text, strong]) => {
      const node = document.createElement(tag);
      if (className) node.className = className;
      node.append(document.createTextNode(text));
      if (strong) {
        const value = document.createElement('strong');
        value.textContent = strong;
        node.append(value);
      }
      return node;
    }));
  }

  function ensureHud() {
    const main = document.querySelector('main.main-content');
    if (!main) return;
    let hud = document.getElementById('cp-hud');
    if (!hud) {
      hud = document.createElement('div');
      hud.id = 'cp-hud';
      hud.className = 'cp-hud';
      hud.setAttribute('aria-hidden', 'true');
      main.prepend(hud);
    }
    updateHud();
  }

  function applyTitleGlitch(enable) {
    document.querySelectorAll('.cp-glitch').forEach((el) => {
      el.classList.remove('cp-glitch');
      el.removeAttribute('data-text');
    });
    if (!enable) return;
    const title = document.querySelector('main .page-title, main h1');
    if (!title || title.children.length > 1) return;
    const text = (title.textContent || '').trim();
    if (!text) return;
    title.dataset.text = text;
    title.classList.add('cp-glitch');
  }

  function screenGlitch(duration) {
    if (!isCyberpunk() || reduceMotion() || document.hidden) return;
    const layer = document.createElement('div');
    layer.className = 'cp-screen-glitch';
    layer.setAttribute('aria-hidden', 'true');
    const colors = ['rgba(0,240,255,.35)', 'rgba(255,42,109,.35)', 'rgba(252,238,10,.28)', 'rgba(255,255,255,.12)'];
    for (let i = 0; i < 7; i += 1) {
      const slice = document.createElement('i');
      slice.style.top = `${Math.round(Math.random() * 96)}%`;
      slice.style.height = `${2 + Math.round(Math.random() * 18)}px`;
      slice.style.background = colors[i % colors.length];
      slice.style.animationDelay = `${Math.round(Math.random() * 80)}ms`;
      layer.appendChild(slice);
    }
    document.body.appendChild(layer);
    document.documentElement.classList.add('cp-glitching');
    window.setTimeout(() => {
      layer.remove();
      document.documentElement.classList.remove('cp-glitching');
    }, duration || 320);
  }

  function scheduleRareGlitch() {
    window.clearTimeout(state.rare);
    if (!isCyberpunk() || reduceMotion()) return;
    // Falha rara e curta: a cada 45 a 90 segundos, só com a aba visível.
    state.rare = window.setTimeout(() => {
      screenGlitch(280);
      scheduleRareGlitch();
    }, 45000 + Math.random() * 45000);
  }

  function runBoot() {
    if (!isCyberpunk() || reduceMotion()) return;
    try {
      if (window.sessionStorage.getItem(BOOT_KEY)) return;
      window.sessionStorage.setItem(BOOT_KEY, '1');
    } catch (e) { return; }
    const boot = document.createElement('div');
    boot.id = 'cp-boot';
    boot.setAttribute('aria-hidden', 'true');
    const logo = document.createElement('p');
    logo.className = 'cp-boot-logo';
    logo.textContent = 'QAPP';
    const line = document.createElement('p');
    line.className = 'cp-boot-line';
    const bar = document.createElement('div');
    bar.className = 'cp-boot-bar';
    bar.appendChild(document.createElement('span'));
    boot.append(logo, bar, line);
    document.body.appendChild(boot);

    const messages = ['CONECTANDO À REDE DA PLANTA...', 'ICE NETWATCH: OK', 'ACESSO LIBERADO'];
    let index = 0;
    let done = false;
    let timer = null;
    const finish = () => {
      if (done) return;
      done = true;
      window.clearTimeout(timer);
      document.removeEventListener('keydown', finish, true);
      boot.classList.add('is-done');
      screenGlitch(260);
      window.setTimeout(() => boot.remove(), 260);
    };
    const next = () => {
      if (done) return;
      if (index >= messages.length) { timer = window.setTimeout(finish, 180); return; }
      line.textContent = messages[index];
      index += 1;
      timer = window.setTimeout(next, 280);
    };
    boot.addEventListener('click', finish);
    document.addEventListener('keydown', finish, true);
    next();
  }

  function stop() {
    window.clearInterval(state.clock);
    window.clearTimeout(state.rare);
    state.clock = null;
    document.getElementById('cp-hud')?.remove();
    document.getElementById('cp-boot')?.remove();
    applyTitleGlitch(false);
  }

  function refresh() {
    stop();
    if (!isCyberpunk()) return;
    ensureHud();
    state.clock = window.setInterval(updateHud, 30000);
    if (reduceMotion()) return;
    applyTitleGlitch(true);
    runBoot();
    scheduleRareGlitch();
  }

  // Glitch rápido ao sair para outra página do QAPP.
  document.addEventListener('click', (event) => {
    if (!isCyberpunk()) return;
    const anchor = event.target instanceof Element ? event.target.closest('a[href]') : null;
    if (!anchor || anchor.target && anchor.target !== '_self' || anchor.hasAttribute('download')) return;
    const href = anchor.getAttribute('href') || '';
    if (!href || href.startsWith('#') || href.startsWith('javascript:')) return;
    try {
      if (new URL(anchor.href, window.location.href).origin !== window.location.origin) return;
    } catch (e) { return; }
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    screenGlitch(320);
  }, true);

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) window.clearTimeout(state.rare);
    else scheduleRareGlitch();
  });

  const init = () => {
    refresh();
    if (typeof MutationObserver !== 'undefined' && !state.observer) {
      state.observer = new MutationObserver((mutations) => {
        if (mutations.some((m) => m.attributeName === 'data-theme')) refresh();
      });
      state.observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    }
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
  window.addEventListener('pageshow', (event) => { if (event.persisted) refresh(); });
  window.QAPPCyberpunkFx = { refresh, glitch: screenGlitch };
})();
