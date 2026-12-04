(() => {
  'use strict';
  const states = new Map();
  let running = 0;
  const limit = 2;

  function visible(node) {
    return !document.hidden && node.isConnected && node.getClientRects().length > 0;
  }

  function stopVideo(node) {
    node.pause();
    if (node.hasAttribute('src')) {
      node.removeAttribute('src');
      node.load();
    }
    const button = node.parentElement?.querySelector('[data-evidence-play]');
    if (button) button.hidden = false;
  }

  function release(node, state) {
    state.controller?.abort();
    if (node.tagName === 'VIDEO') stopVideo(node);
    if (state.blob) URL.revokeObjectURL(state.blob);
    observer?.unobserve(node);
    states.delete(node);
  }

  async function loadImage(node, state) {
    running++;
    state.controller = new AbortController();
    node.setAttribute('aria-busy', 'true');
    try {
      const response = await fetch(node.dataset.evidenceSrc, {
        signal: state.controller.signal, credentials: 'same-origin', cache: 'no-cache'
      });
      if (!response.ok || !response.headers.get('Content-Type')?.startsWith('image/')) {
        throw new Error('Imagem indisponivel');
      }
      const blob = await response.blob();
      if (!states.has(node) || !visible(node) || !state.near) return;
      state.blob = URL.createObjectURL(blob);
      node.src = state.blob;
      state.loaded = true;
    } catch (error) {
      if (error.name !== 'AbortError') {
        state.failed = true;
        node.alt = 'Falha ao carregar imagem. Utilize Abrir para tentar novamente.';
      }
    } finally {
      node.removeAttribute('aria-busy');
      state.controller = null;
      running--;
      pump();
    }
  }

  function pump() {
    for (const [node, state] of states) {
      if (running >= limit) break;
      if (node.tagName === 'IMG' && state.near && visible(node) &&
          !state.loaded && !state.failed && !state.controller) loadImage(node, state);
    }
  }

  const observer = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
    for (const entry of entries) {
      const state = states.get(entry.target);
      if (!state) continue;
      state.near = entry.isIntersecting;
      if (!state.near) {
        state.controller?.abort();
        if (entry.target.tagName === 'VIDEO') stopVideo(entry.target);
      }
    }
    pump();
  }, { rootMargin: '80px' }) : null;

  function scan() {
    for (const [node, state] of states) {
      if (!node.isConnected) release(node, state);
      else if (!visible(node)) {
        state.controller?.abort();
        if (node.tagName === 'VIDEO') stopVideo(node);
      }
    }
    document.querySelectorAll('img[data-evidence-src], video[data-evidence-src]').forEach(node => {
      if (states.has(node)) return;
      const state = { near: !observer, loaded: false, failed: false, controller: null, blob: null };
      states.set(node, state);
      observer?.observe(node);
    });
    pump();
  }

  document.addEventListener('click', event => {
    const button = event.target.closest('[data-evidence-play]');
    if (!button) return;
    const video = button.parentElement.querySelector('video[data-evidence-src]');
    if (!video || !visible(video)) return;
    for (const [node] of states) {
      if (node.tagName === 'VIDEO' && node !== video) stopVideo(node);
    }
    video.src = video.dataset.evidenceSrc;
    button.hidden = true;
    video.play().catch(() => { button.hidden = false; });
  });
  document.addEventListener('visibilitychange', scan);
  // Hidden tabs/dialogs and replaced galleries must release pending downloads.
  new MutationObserver(scan).observe(document.body, {
    childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'open']
  });
  window.addEventListener('pagehide', () => {
    for (const [node, state] of states) release(node, state);
  });
  window.addEventListener('pageshow', scan);
  scan();
})();
