/* Tema Steins;Gate: HUD do laboratório com divergence meter, engrenagens, efeito
   "Reading Steiner" ao navegar, oscilação rara do medidor e abertura.
   Tudo é decorativo (aria-hidden), desliga com prefers-reduced-motion e fora deste tema. */
(function () {
  const BOOT_KEY = 'qapp:sg-boot';
  const WORLDLINE = '1.048596';
  const WEEKDAYS = ['DOM', 'SEG', 'TER', 'QUA', 'QUI', 'SEX', 'SÁB'];
  const state = { clock: null, rare: null, observer: null };

  const isSteinsGate = () => (document.documentElement.getAttribute('data-theme') || '').toLowerCase() === 'steinsgate';
  const reduceMotion = () => {
    try { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { return false; }
  };
  const randomDigit = () => String(Math.floor(Math.random() * 10));

  function buildMeter(value) {
    const meter = document.createElement('span');
    meter.className = 'sg-meter';
    meter.setAttribute('aria-hidden', 'true');
    [...value].forEach((char) => {
      const tube = document.createElement('span');
      tube.className = `sg-tube${char === '.' ? ' is-dot' : ''}`;
      tube.textContent = char;
      meter.appendChild(tube);
    });
    return meter;
  }

  // Os dígitos "giram" e param um a um no valor final, como no medidor do laboratório.
  function scrambleMeter(meter, target, duration, done) {
    if (!meter) return;
    const tubes = [...meter.querySelectorAll('.sg-tube:not(.is-dot)')];
    const finalDigits = target.replace('.', '').split('');
    if (reduceMotion()) {
      tubes.forEach((tube, i) => { tube.textContent = finalDigits[i]; });
      if (done) done();
      return;
    }
    meter.classList.add('is-shifting');
    const start = performance.now();
    const tick = (now) => {
      const progress = Math.min(1, (now - start) / duration);
      const settled = Math.floor(progress * tubes.length);
      tubes.forEach((tube, i) => { tube.textContent = i < settled ? finalDigits[i] : randomDigit(); });
      if (progress < 1) {
        window.requestAnimationFrame(tick);
      } else {
        meter.classList.remove('is-shifting');
        if (done) done();
      }
    };
    window.requestAnimationFrame(tick);
  }

  function formatNow() {
    const now = new Date();
    const pad = (value) => String(value).padStart(2, '0');
    return `${pad(now.getDate())}.${pad(now.getMonth() + 1)}.${now.getFullYear()} (${WEEKDAYS[now.getDay()]}) ${pad(now.getHours())}:${pad(now.getMinutes())}`;
  }

  function updateHudClock() {
    const clock = document.getElementById('sg-hud-clock');
    if (clock) clock.textContent = formatNow();
  }

  function ensureHud() {
    const main = document.querySelector('main.main-content');
    if (!main || document.getElementById('sg-hud')) return;
    const hud = document.createElement('div');
    hud.id = 'sg-hud';
    hud.className = 'sg-hud';
    hud.setAttribute('aria-hidden', 'true');
    const info = document.createElement('div');
    info.className = 'sg-hud-info';
    const lab = document.createElement('span');
    lab.className = 'sg-hud-lab';
    lab.textContent = 'FUTURE GADGET LAB // QAPP';
    const system = document.createElement('span');
    system.append('SISTEMA: ');
    const systemValue = document.createElement('strong');
    systemValue.textContent = String(document.body?.dataset?.currentSystem || 'central').toUpperCase();
    system.append(systemValue);
    const clock = document.createElement('span');
    clock.id = 'sg-hud-clock';
    info.append(lab, system, clock);
    const meterWrap = document.createElement('div');
    meterWrap.className = 'sg-hud-meter';
    const label = document.createElement('span');
    label.textContent = 'DIVERGÊNCIA';
    meterWrap.append(label, buildMeter(WORLDLINE));
    hud.append(info, meterWrap);
    main.prepend(hud);
    updateHudClock();
    scrambleMeter(hud.querySelector('.sg-meter'), WORLDLINE, 900);
  }

  function ensureGears() {
    if (document.querySelector('.sg-gears')) return;
    const gears = document.createElement('div');
    gears.className = 'sg-gears';
    gears.setAttribute('aria-hidden', 'true');
    gears.append(document.createElement('i'), document.createElement('i'), document.createElement('i'));
    document.body.prepend(gears);
  }

  function worldlineShift(duration) {
    if (!isSteinsGate() || reduceMotion() || document.hidden) return;
    const layer = document.createElement('div');
    layer.className = 'sg-shift';
    layer.setAttribute('aria-hidden', 'true');
    document.body.appendChild(layer);
    document.documentElement.classList.add('sg-shifting');
    const meter = document.querySelector('#sg-hud .sg-meter');
    scrambleMeter(meter, `${randomDigit() === '0' ? '0' : '1'}.${randomDigit()}${randomDigit()}${randomDigit()}${randomDigit()}${randomDigit()}${randomDigit()}`, 260);
    window.setTimeout(() => {
      layer.remove();
      document.documentElement.classList.remove('sg-shifting');
      scrambleMeter(meter, WORLDLINE, 600);
    }, duration || 560);
  }

  function scheduleRareFlicker() {
    window.clearTimeout(state.rare);
    if (!isSteinsGate() || reduceMotion()) return;
    // A cada 60 a 120 s o medidor oscila e volta para a linha de mundo Steins;Gate.
    state.rare = window.setTimeout(() => {
      const meter = document.querySelector('#sg-hud .sg-meter');
      if (meter && !document.hidden) {
        scrambleMeter(meter, `0.${randomDigit()}${randomDigit()}${randomDigit()}${randomDigit()}${randomDigit()}${randomDigit()}`, 400, () => {
          window.setTimeout(() => scrambleMeter(meter, WORLDLINE, 700), 500);
        });
      }
      scheduleRareFlicker();
    }, 60000 + Math.random() * 60000);
  }

  function runBoot() {
    if (!isSteinsGate() || reduceMotion()) return;
    try {
      if (window.sessionStorage.getItem(BOOT_KEY)) return;
      window.sessionStorage.setItem(BOOT_KEY, '1');
    } catch (e) { return; }
    const boot = document.createElement('div');
    boot.id = 'sg-boot';
    boot.setAttribute('aria-hidden', 'true');
    const meter = buildMeter('0.000000');
    const line = document.createElement('p');
    line.className = 'sg-boot-line';
    line.textContent = 'MEDINDO LINHA DE MUNDO...';
    boot.append(meter, line);
    document.body.appendChild(boot);

    let done = false;
    let timer = null;
    const finish = () => {
      if (done) return;
      done = true;
      window.clearTimeout(timer);
      document.removeEventListener('keydown', finish, true);
      boot.classList.add('is-done');
      window.setTimeout(() => boot.remove(), 380);
    };
    boot.addEventListener('click', finish);
    document.addEventListener('keydown', finish, true);
    scrambleMeter(meter, WORLDLINE, 1000, () => {
      if (done) return;
      line.textContent = 'EL PSY KONGROO.';
      line.classList.add('is-final');
      timer = window.setTimeout(finish, 650);
    });
  }

  function stop() {
    window.clearInterval(state.clock);
    window.clearTimeout(state.rare);
    state.clock = null;
    ['sg-hud', 'sg-boot'].forEach((id) => document.getElementById(id)?.remove());
    document.querySelectorAll('.sg-gears, .sg-shift').forEach((el) => el.remove());
    document.documentElement.classList.remove('sg-shifting');
  }

  function refresh() {
    stop();
    if (!isSteinsGate()) return;
    ensureGears();
    ensureHud();
    state.clock = window.setInterval(updateHudClock, 30000);
    if (reduceMotion()) return;
    runBoot();
    scheduleRareFlicker();
  }

  // Reading Steiner ao sair para outra página do QAPP.
  document.addEventListener('click', (event) => {
    if (!isSteinsGate()) return;
    const anchor = event.target instanceof Element ? event.target.closest('a[href]') : null;
    if (!anchor || (anchor.target && anchor.target !== '_self') || anchor.hasAttribute('download')) return;
    const href = anchor.getAttribute('href') || '';
    if (!href || href.startsWith('#') || href.startsWith('javascript:')) return;
    try {
      if (new URL(anchor.href, window.location.href).origin !== window.location.origin) return;
    } catch (e) { return; }
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    worldlineShift(560);
  }, true);

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) window.clearTimeout(state.rare);
    else scheduleRareFlicker();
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
  window.QAPPSteinsGateFx = { refresh, shift: worldlineShift };
})();
