"use strict";

(function(){
  try{
    const toasts = document.querySelectorAll('.toast .alert');
    toasts.forEach((el, i) => {
      setTimeout(() => { try { el.classList.add('opacity-0'); setTimeout(()=>el.remove(), 300); } catch(e){} }, 4000 + i*300);
    });
  }catch(e){}
})();

(function(){
  if (window.showToast) return;
  window.showToast = function(kind, message, duration){
    try{
      const tone = kind === 'error' ? 'alert-error' : (kind === 'warning' ? 'alert-warning' : 'alert-success');
      let host = document.querySelector('.toast.toast-end.toast-top');
      if (!host){
        host = document.createElement('div');
        host.className = 'toast toast-end toast-top z-[60]';
        host.style.top = 'calc(var(--nav-height) + 8px)';
        host.style.right = '12px';
        document.body.appendChild(host);
      }
      const el = document.createElement('div');
      el.className = `alert ${tone} shadow cursor-pointer`;
      const text = document.createElement('span');
      text.textContent = String(message || '');
      el.appendChild(text);
      el.addEventListener('click', function(){ el.remove(); });
      host.appendChild(el);
      const ms = Math.max(1500, Number(duration || 3000));
      setTimeout(()=>{ try{ el.classList.add('opacity-0'); setTimeout(()=>el.remove(), 300); }catch(e){} }, ms);
      return el;
    }catch(e){ console && console.warn && console.warn('showToast failed', e); }
  };
})();

(function(){
  const body = document.body;
  if (!body || body.dataset.presenceEnabled !== '1') return;

  const presenceUrl = String(body.dataset.presenceUrl || '').trim();
  if (!presenceUrl) return;

  const intervalMs = 45000;
  const minGapMs = 15000;
  let timer = null;
  let inFlight = false;
  let lastPingAt = 0;

  function stopHeartbeat(){
    if (timer) {
      window.clearInterval(timer);
      timer = null;
    }
  }

  async function pingPresence(force){
    if (!force && document.hidden) return;
    if (inFlight) return;

    const now = Date.now();
    if (!force && now - lastPingAt < minGapMs) return;

    inFlight = true;
    lastPingAt = now;
    try {
      const pageLabel = String(
        document.querySelector('.navbar-page-label')?.textContent
        || document.querySelector('h1')?.textContent
        || document.title
        || 'Início'
      ).trim();
      await fetch(presenceUrl, {
        method: 'POST',
        cache: 'no-store',
        credentials: 'same-origin',
        keepalive: true,
        headers: {
          'X-Requested-With': 'XMLHttpRequest',
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          system: String(body.dataset.currentSystem || '').trim(),
          page: pageLabel,
          path: window.location.pathname,
        }),
      });
    } catch (err) {
      // Presence heartbeat is best effort and must never block the UI.
    } finally {
      inFlight = false;
    }
  }

  function startHeartbeat(forceImmediate){
    stopHeartbeat();
    if (document.hidden) return;
    if (forceImmediate) {
      pingPresence(true);
    }
    timer = window.setInterval(function(){
      pingPresence(false);
    }, intervalMs);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function(){
      startHeartbeat(true);
    }, { once: true });
  } else {
    startHeartbeat(true);
  }

  document.addEventListener('visibilitychange', function(){
    if (document.hidden) {
      stopHeartbeat();
      return;
    }
    startHeartbeat(true);
  });

  window.addEventListener('pageshow', function(){
    startHeartbeat(true);
  });

  window.addEventListener('beforeunload', stopHeartbeat);
})();

(function(){
  const state = {
    glitchTimer: null,
    clockTimer: null,
    pulseObserver: null,
    navDelayBound: false,
    visibilityBound: false,
    themeObserver: null,
  };

  function isFalloutTheme(){
    return (document.documentElement.getAttribute('data-theme') || '').toLowerCase() === 'fallout';
  }

  function reduceMotion(){
    try{ return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches); }catch(e){ return false; }
  }

  function clearRobcoTimers(){
    if (state.glitchTimer) { clearInterval(state.glitchTimer); state.glitchTimer = null; }
    if (state.clockTimer) { clearInterval(state.clockTimer); state.clockTimer = null; }
  }

  function removeRobcoStatusline(){
    const current = document.getElementById('robco-statusline');
    if (current) current.remove();
  }

  function updateRobcoStatusline(){
    const line = document.getElementById('robco-statusline');
    if (!line) return;
    const now = new Date();
    const date = new Intl.DateTimeFormat('pt-BR', {
      day: '2-digit', month: 'short', year: 'numeric',
    }).format(now).replace('.', '').toUpperCase();
    const time = new Intl.DateTimeFormat('pt-BR', {
      hour: '2-digit', minute: '2-digit', hour12: false,
    }).format(now);
    const system = String(document.body?.dataset?.currentSystem || 'Central').toUpperCase();
    const title = document.createElement('p');
    title.className = 'robco-title';
    title.textContent = 'ROBCO INDUSTRIES (TM) TERMLINK PROTOCOL';
    const meta = document.createElement('div');
    meta.className = 'robco-meta';
    const values = [
      { text: 'QAPP // SERVIDOR DA PLANTA', strong: true },
      { text: `TERMINAL: ${system}` },
      { text: `${date} // ${time}` },
      { text: 'STATUS: ONLINE', strong: true, className: 'robco-online' },
    ];
    meta.replaceChildren(...values.map(function(item){
      const node = document.createElement(item.strong ? 'strong' : 'span');
      node.textContent = item.text;
      if (item.className) node.className = item.className;
      return node;
    }));
    line.replaceChildren(title, meta);
  }

  // Sequência de inicialização do terminal: uma vez por sessão do navegador, curta e pulável.
  const BOOT_KEY = 'qapp:robco-boot';
  const BOOT_LINES = [
    { text: 'ROBCO INDUSTRIES UNIFIED OPERATING SYSTEM', head: true },
    { text: 'COPYRIGHT 2075-2077 ROBCO INDUSTRIES', head: true },
    { text: '- SERVIDOR QAPP -', head: true },
    { text: '' },
    { text: '> INICIANDO TERMLINK...' },
    { text: '> CARREGANDO MODULOS DE QUALIDADE E PROCESSO... OK' },
    { text: '> SINCRONIZANDO DADOS DA PLANTA... OK' },
    { text: '> ACESSO CONCEDIDO.' },
  ];

  function runRobcoBoot(){
    if (!isFalloutTheme() || reduceMotion()) return;
    try {
      if (window.sessionStorage.getItem(BOOT_KEY)) return;
      window.sessionStorage.setItem(BOOT_KEY, '1');
    } catch (e) { return; }
    if (document.getElementById('robco-boot')) return;
    const overlay = document.createElement('div');
    overlay.id = 'robco-boot';
    overlay.setAttribute('aria-hidden', 'true');
    document.body.appendChild(overlay);
    const lines = BOOT_LINES.map(function(item){
      const p = document.createElement('p');
      if (item.head) p.className = 'robco-boot-head';
      overlay.appendChild(p);
      return { node: p, text: item.text };
    });
    const skip = document.createElement('p');
    skip.className = 'robco-boot-skip';
    skip.textContent = 'CLIQUE OU PRESSIONE QUALQUER TECLA PARA CONTINUAR';
    overlay.appendChild(skip);

    let finished = false;
    let timer = null;
    const finish = function(){
      if (finished) return;
      finished = true;
      window.clearTimeout(timer);
      lines.forEach(function(item){ item.node.textContent = item.text; item.node.classList.remove('is-typing'); });
      overlay.classList.add('is-done');
      window.setTimeout(function(){ overlay.remove(); }, 300);
      document.removeEventListener('keydown', finish, true);
    };
    overlay.addEventListener('click', finish);
    document.addEventListener('keydown', finish, true);

    // ~1,2 s no total: cabeçalho aparece de uma vez, as linhas de status são digitadas.
    let index = 0;
    let chars = 0;
    const step = function(){
      if (finished) return;
      if (index >= lines.length) { timer = window.setTimeout(finish, 260); return; }
      const current = lines[index];
      if (BOOT_LINES[index].head || !current.text) {
        current.node.textContent = current.text;
        index += 1;
        timer = window.setTimeout(step, 70);
        return;
      }
      chars += 3;
      current.node.classList.add('is-typing');
      current.node.textContent = current.text.slice(0, chars);
      if (chars >= current.text.length) {
        current.node.classList.remove('is-typing');
        index += 1;
        chars = 0;
      }
      timer = window.setTimeout(step, 16);
    };
    step();
  }

  function ensureRobcoStatusline(){
    const main = document.querySelector('main.main-content');
    if (!main) return;
    let line = document.getElementById('robco-statusline');
    if (!line) {
      line = document.createElement('div');
      line.id = 'robco-statusline';
      line.className = 'robco-statusline';
      line.setAttribute('role', 'status');
      line.setAttribute('aria-label', 'Estado do terminal QAPP');
      main.prepend(line);
    }
    updateRobcoStatusline();
  }

  function disconnectPulseObserver(){
    if (state.pulseObserver){
      try{ state.pulseObserver.disconnect(); }catch(e){}
      state.pulseObserver = null;
    }
  }

  function pulseUpdate(el){
    if (!el) return;
    el.classList.remove('robco-pulse-update');
    void el.offsetWidth;
    el.classList.add('robco-pulse-update');
  }

  function triggerGlitch(){
    if (!isFalloutTheme() || reduceMotion()) return;
    if (Math.random() > 0.4) return;
    document.documentElement.classList.add('robco-rare-glitch');
    window.setTimeout(function(){
      document.documentElement.classList.remove('robco-rare-glitch');
    }, 260);
  }

  function setupPulseObserver(){
    disconnectPulseObserver();
    if (!isFalloutTheme() || reduceMotion()) return;
    const root = document.querySelector('main.main-content');
    if (!root || typeof MutationObserver === 'undefined') return;
    state.pulseObserver = new MutationObserver(function(mutations){
      let pulses = 0;
      for (let i = 0; i < mutations.length; i++) {
        if (pulses > 12) break;
        const m = mutations[i];
        const node = m.target && m.target.nodeType === 1 ? m.target : (m.target && m.target.parentElement ? m.target.parentElement : null);
        if (!node || !node.closest) continue;
        const pulseTarget = node.closest('tr, .robco-panel-line, .card, .alert');
        if (!pulseTarget) continue;
        pulseUpdate(pulseTarget);
        pulses += 1;
      }
    });
    state.pulseObserver.observe(root, { childList: true, subtree: true, characterData: true });
  }

  function applyFalloutTitleFx(){
    const inFallout = isFalloutTheme();
    document.querySelectorAll('.fallout-fx-title').forEach(function(el){
      el.classList.remove('fallout-fx-title');
      el.style.removeProperty('--typing-steps');
      el.style.removeProperty('--typing-width');
    });
    if (!inFallout) return;
    const target = document.querySelector('.page-title, h1');
    if (!target) return;
    const text = (target.textContent || '').trim();
    if (!text) return;
    target.classList.add('fallout-fx-title');
    target.style.setProperty('--typing-steps', String(Math.max(text.length, 8)));
    target.style.setProperty('--typing-width', String(Math.max(text.length, 8)) + 'ch');
  }

  function resetRobcoClasses(){
    document.documentElement.classList.remove('robco-rare-glitch');
    document.documentElement.classList.remove('robco-nav-transition');
  }

  function refreshRobco(){
    applyFalloutTitleFx();
    clearRobcoTimers();
    disconnectPulseObserver();
    resetRobcoClasses();

    if (!isFalloutTheme()) {
      removeRobcoStatusline();
      return;
    }

    ensureRobcoStatusline();
    runRobcoBoot();
    state.clockTimer = window.setInterval(updateRobcoStatusline, 30 * 1000);
    setupPulseObserver();

    if (!reduceMotion()) {
      state.glitchTimer = window.setInterval(triggerGlitch, 5 * 60 * 1000);
    }
  }

  function bindNavigationDelay(){
    if (state.navDelayBound) return;
    state.navDelayBound = true;
    document.addEventListener('click', function(ev){
      if (!isFalloutTheme()) return;
      const anchor = ev.target && ev.target.closest ? ev.target.closest('a[href]') : null;
      if (!anchor) return;
      const href = anchor.getAttribute('href') || '';
      if (!href || href.startsWith('#') || href.startsWith('javascript:')) return;
      if (anchor.target && anchor.target !== '_self') return;
      if (anchor.hasAttribute('download')) return;
      let url;
      try{ url = new URL(anchor.href, window.location.href); }catch(e){ return; }
      if (url.origin !== window.location.origin) return;
      document.documentElement.classList.add('robco-nav-transition');
    }, true);
  }

  function bindVisibilityHandler(){
    if (state.visibilityBound) return;
    state.visibilityBound = true;
    document.addEventListener('visibilitychange', function(){
      if (document.hidden) {
        clearRobcoTimers();
        disconnectPulseObserver();
      } else {
        refreshRobco();
      }
    });
  }

  function bindThemeObserver(){
    if (state.themeObserver || typeof MutationObserver === 'undefined') return;
    state.themeObserver = new MutationObserver(function(mutations){
      for (let i = 0; i < mutations.length; i++) {
        if (mutations[i].attributeName === 'data-theme') {
          refreshRobco();
          break;
        }
      }
    });
    try{ state.themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] }); }catch(e){}
  }

  function initRobco(){
    bindNavigationDelay();
    bindVisibilityHandler();
    bindThemeObserver();
    refreshRobco();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initRobco, { once: true });
  } else {
    initRobco();
  }
  window.addEventListener('pageshow', refreshRobco);
  window.robcoRefresh = refreshRobco;
})();

(function(){
  const modal = document.getElementById('js-confirm-modal');
  const msgEl = document.getElementById('js-confirm-message');
  const okBtn = document.getElementById('js-confirm-ok');
  const cancelBtn = document.getElementById('js-confirm-cancel');
  let onOk = null;
  function openConfirm(message, ok){
    onOk = ok;
    if (msgEl) msgEl.textContent = message || 'Confirmar ação?';
    if (modal && modal.showModal) { modal.showModal(); } else if (modal) { modal.classList.add('modal-open'); }
  }
  function closeConfirm(){
    try { if (modal) modal.close(); } catch(e){}
    if (modal) modal.classList.remove('modal-open');
  }
  if (okBtn) okBtn.addEventListener('click', function(){ const cb = onOk; onOk = null; closeConfirm(); if (cb) cb(); });
  if (cancelBtn) cancelBtn.addEventListener('click', function(){ onOk = null; closeConfirm(); });

  document.addEventListener('submit', function(ev){
    const form = ev.target;
    if (form && form.dataset && form.dataset.confirm){
      ev.preventDefault();
      openConfirm(form.dataset.confirm, function(){ form.submit(); });
    }
  }, true);

  document.addEventListener('click', function(ev){
    const el = ev.target.closest('[data-confirm]');
    if (!el) return;
    if (el.tagName === 'BUTTON' && (el.type || '').toLowerCase() === 'submit') return;
    const msg = el.dataset.confirm;
    const href = el.getAttribute('href') || el.dataset.href || null;
    if (href){
      ev.preventDefault();
      openConfirm(msg, function(){ window.location.href = href; });
    }
  }, true);

  if (!window.confirmDialog){
    window.confirmDialog = function(message){
      return new Promise(function(resolve){
        let done = false;
        function resolveTrue(){ if (!done){ done = true; resolve(true); } }
        function resolveFalse(){ if (!done){ done = true; resolve(false); } }
        openConfirm(message, resolveTrue);
        if (cancelBtn) cancelBtn.addEventListener('click', resolveFalse, { once: true });
        if (modal){
          modal.addEventListener('cancel', resolveFalse, { once: true });
          modal.addEventListener('close', resolveFalse, { once: true });
        }
      });
    };
  }
})();

(function(){
  const root = document.getElementById('navbar-notifications');
  if (!root) return;

  const fetchUrl = root.getAttribute('data-url') || '';
  if (!fetchUrl) return;

  const listEl = document.getElementById('navbar-notifications-list');
  const badgeEl = document.getElementById('navbar-notifications-badge');
  const emptyEl = document.getElementById('navbar-notifications-empty');
  const updatedEl = document.getElementById('navbar-notifications-updated');
  const refreshButton = root.querySelector('.js-navbar-notifications-refresh');
  if (!listEl || !badgeEl || !emptyEl || !updatedEl) return;

  const itemStyles = {
    pendencias: { icon: 'bi-exclamation-triangle', tone: 'is-warning' },
    password_reset_requests: { icon: 'bi-shield-lock', tone: 'is-security' },
    cadastros_pendentes: { icon: 'bi-person-plus', tone: 'is-security' },
    salvage_validacao: { icon: 'bi-patch-check', tone: 'is-warning' },
    subpartes_pedidos: { icon: 'bi-box-seam', tone: 'is-warning' },
    fqe_pedidos: { icon: 'bi-truck', tone: 'is-warning' },
    chamados: { icon: 'bi-chat-dots', tone: '' }
  };
  let loading = false;

  function formatCount(value){
    const num = Math.max(0, Number(value || 0));
    if (!Number.isFinite(num)) return '0';
    if (num > 99) return '99+';
    return String(num);
  }

  function setLoading(isLoading){
    loading = isLoading;
    root.setAttribute('aria-busy', isLoading ? 'true' : 'false');
    if (refreshButton){
      refreshButton.disabled = isLoading;
      refreshButton.classList.toggle('is-loading', isLoading);
    }
  }

  function renderItems(items){
    const safeItems = Array.isArray(items) ? items : [];
    listEl.innerHTML = '';

    if (!safeItems.length){
      emptyEl.classList.remove('hidden');
      return;
    }

    emptyEl.classList.add('hidden');

    safeItems.forEach(function(item){
      const key = String(item && item.key ? item.key : '');
      const style = itemStyles[key] || { icon: 'bi-bell', tone: '' };
      const href = String(item && item.href ? item.href : '').trim();
      const label = String(item && item.label ? item.label : 'Notificação');
      const detail = String(item && item.detail ? item.detail : '');
      const count = Math.max(0, Number(item && item.count ? item.count : 0));

      const li = document.createElement('li');
      li.className = 'navbar-notification-list-item';

      const shell = document.createElement(href ? 'a' : 'div');
      if (href) shell.setAttribute('href', href);
      shell.className = 'navbar-notification-item' + (count > 0 ? ' has-count' : '');

      const icon = document.createElement('span');
      icon.className = 'navbar-notification-icon' + (style.tone ? ' ' + style.tone : '');
      icon.setAttribute('aria-hidden', 'true');
      const iconGlyph = document.createElement('i');
      iconGlyph.className = 'bi ' + style.icon;
      icon.appendChild(iconGlyph);

      const copy = document.createElement('div');
      copy.className = 'navbar-notification-item-copy';

      const title = document.createElement('strong');
      title.textContent = label;
      copy.appendChild(title);

      if (detail){
        const subtitle = document.createElement('span');
        subtitle.textContent = detail;
        copy.appendChild(subtitle);
      }

      const badge = document.createElement('span');
      badge.className = 'navbar-notification-count' + (count > 0 ? ' has-count' : '');
      badge.textContent = formatCount(count);
      badge.setAttribute('aria-label', count === 1 ? '1 item pendente' : String(count) + ' itens pendentes');

      shell.appendChild(icon);
      shell.appendChild(copy);
      shell.appendChild(badge);
      li.appendChild(shell);
      listEl.appendChild(li);
    });
  }

  function renderPayload(payload){
    const items = Array.isArray(payload && payload.items) ? payload.items : [];
    const total = Math.max(0, Number(payload && payload.summary ? payload.summary.total : 0));

    root.classList.remove('hidden');
    renderItems(items);

    if (total > 0){
      badgeEl.textContent = formatCount(total);
      badgeEl.classList.remove('hidden');
    } else {
      badgeEl.classList.add('hidden');
      badgeEl.textContent = '0';
    }

    updatedEl.textContent = payload && payload.updated_at_label
      ? ('Atualizado em ' + String(payload.updated_at_label))
      : 'Atualizado agora';
  }

  async function fetchNotifications(){
    if (loading) return;
    setLoading(true);
    try{
      const response = await fetch(fetchUrl, {
        method: 'GET',
        credentials: 'same-origin',
        headers: {
          'X-Requested-With': 'XMLHttpRequest'
        }
      });
      if (!response.ok) throw new Error('Falha ao carregar notificações.');
      const payload = await response.json();
      if (!payload || !payload.ok) throw new Error(payload && payload.error ? payload.error : 'Falha ao carregar notificações.');
      renderPayload(payload);
    }catch(_err){
      root.classList.remove('hidden');
      updatedEl.textContent = 'Não foi possível atualizar';
      if (!listEl.children.length) emptyEl.classList.remove('hidden');
    }finally{
      setLoading(false);
    }
  }

  if (refreshButton) refreshButton.addEventListener('click', fetchNotifications);

  // Depois de qualquer gravação (POST/PUT/PATCH/DELETE) bem-sucedida, o sino é atualizado sem esperar o próximo ciclo.
  const nativeFetch = window.fetch;
  if (typeof nativeFetch === 'function'){
    let refreshTimer = null;
    window.fetch = function(input, init){
      const method = String((init && init.method) || (input && input.method) || 'GET').toUpperCase();
      const result = nativeFetch.apply(this, arguments);
      if (method !== 'GET' && method !== 'HEAD'){
        result.then(function(response){
          if (response && response.ok){
            window.clearTimeout(refreshTimer);
            refreshTimer = window.setTimeout(fetchNotifications, 1500);
          }
        }).catch(function(){});
      }
      return result;
    };
  }

  fetchNotifications();
  window.setInterval(fetchNotifications, 60000);
  document.addEventListener('visibilitychange', function(){
    if (!document.hidden) fetchNotifications();
  });
})();
