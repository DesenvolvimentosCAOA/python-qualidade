// Sub-Partes: utilidades comuns de Solicitar, Movimentações e Pedidos (DOM sem innerHTML para dados).
(() => {
  const toast = (kind, message, ms) => { if (typeof window.showToast === 'function') window.showToast(kind, message, ms); };
  const fmt = (value) => new Intl.NumberFormat('pt-BR').format(Number(value || 0));
  const dash = (value) => String(value ?? '').trim() || '—';
  const norm = (value) => String(value || '').trim().replace(/\s+/g, ' ').toLocaleLowerCase('pt-BR');

  function h(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    Object.entries(attrs).forEach(([key, value]) => {
      if (value === undefined || value === null || value === false) return;
      if (key === 'class') node.className = value;
      else if (key === 'text') node.textContent = value;
      else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? '' : value);
    });
    (Array.isArray(children) ? children : [children]).filter((child) => child !== null && child !== undefined && child !== false)
      .forEach((child) => node.append(child instanceof Node ? child : document.createTextNode(String(child))));
    return node;
  }

  async function fetchJson(url, options = {}) {
    const headers = { Accept: 'application/json', ...(options.headers || {}) };
    let body = options.body;
    if (body && !(body instanceof FormData) && typeof body !== 'string') {
      headers['Content-Type'] = 'application/json';
      body = JSON.stringify(body);
    }
    const response = await fetch(url, { credentials: 'same-origin', ...options, headers, body });
    if (!(response.headers.get('content-type') || '').includes('application/json')) {
      throw new Error(response.redirected || response.status === 401
        ? 'Sessão expirada. Recarregue a página e entre novamente.'
        : response.status === 403 ? 'Você não tem permissão para esta ação.' : `Resposta inesperada do servidor (${response.status}).`);
    }
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || `Falha na requisição (${response.status}).`);
    return data;
  }

  // Datas gravadas pelo servidor ("YYYY-MM-DD HH:MM:SS" de Brasília) ou legadas ("DD/MM/YYYY ...") → "DD/MM/YYYY HH:MM".
  function brDateTime(value, withTime = true) {
    const raw = String(value || '').trim();
    let match = raw.match(/^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/);
    if (match) return `${match[3]}/${match[2]}/${match[1]}${withTime && match[4] ? ` ${match[4]}:${match[5]}` : ''}`;
    match = raw.match(/^(\d{2})\/(\d{2})\/(\d{4})(?:\s+(\d{2}):(\d{2}))?/);
    if (match) return `${match[1]}/${match[2]}/${match[3]}${withTime && match[4] ? ` ${match[4]}:${match[5]}` : ''}`;
    return dash(raw);
  }

  function photo(src, alt, className = 'sp-thumb') {
    const fallback = h('span', { class: `${className} sp-thumb-fallback`, text: 'Sem foto' });
    if (!String(src || '').trim()) return fallback;
    const img = h('img', { src, alt: alt || '', class: className, loading: 'lazy' });
    img.addEventListener('error', () => img.replaceWith(fallback), { once: true });
    return img;
  }

  function fillSelect(select, values, current, emptyLabel) {
    const all = [...values];
    if (current && !all.some((value) => value.toLowerCase() === current.toLowerCase())) all.push(current);
    select.replaceChildren(new Option(emptyLabel, ''), ...all.map((value) => new Option(value, value)));
    select.value = all.find((value) => value.toLowerCase() === String(current || '').toLowerCase()) || '';
  }

  function debounce(fn, ms = 300) {
    let timer = null;
    return (...args) => { window.clearTimeout(timer); timer = window.setTimeout(() => fn(...args), ms); };
  }

  function messageRow(colspan, kind, message, action) {
    const cell = h('td', { colspan: String(colspan), class: `py-10 text-center text-sm ${kind === 'error' ? 'text-error' : 'text-base-content/60'}` });
    if (kind === 'loading') cell.append(h('span', { class: 'loading loading-spinner loading-sm mr-2 align-middle' }));
    cell.append(message);
    if (action) cell.append(h('div', { class: 'mt-3' }, h('button', { type: 'button', class: 'btn btn-sm btn-outline', text: action.label, onclick: action.run })));
    return h('tr', {}, cell);
  }

  function pager(els, state, reload) {
    els.first?.addEventListener('click', () => { state.page = 1; reload(); });
    els.prev?.addEventListener('click', () => { state.page = Math.max(1, state.page - 1); reload(); });
    els.next?.addEventListener('click', () => { state.page = Math.min(state.pages, state.page + 1); reload(); });
    els.last?.addEventListener('click', () => { state.page = state.pages; reload(); });
    return () => {
      if (els.first) els.first.disabled = state.page <= 1;
      if (els.prev) els.prev.disabled = state.page <= 1;
      if (els.next) els.next.disabled = state.page >= state.pages;
      if (els.last) els.last.disabled = state.page >= state.pages;
      if (els.label) els.label.textContent = state.total ? `Página ${state.page} de ${state.pages}` : '—';
    };
  }

  const PEDIDO_STATUS = {
    PENDENTE: { label: 'Pendente', tone: 'badge-info', icon: 'bi-hourglass' },
    AGUARDANDO_ESTOQUE: { label: 'Aguardando estoque', tone: 'badge-warning', icon: 'bi-box-seam' },
    APROVADO: { label: 'Aprovado', tone: 'badge-success', icon: 'bi-check2-circle' },
    NEGADO: { label: 'Negado', tone: 'badge-error', icon: 'bi-x-circle' },
    ENTREGUE: { label: 'Entregue', tone: 'badge-neutral', icon: 'bi-truck' },
  };

  function statusBadge(status) {
    const meta = PEDIDO_STATUS[status] || { label: dash(status), tone: 'badge-ghost', icon: 'bi-dot' };
    return h('span', { class: `badge ${meta.tone} gap-1 whitespace-nowrap font-semibold` }, [h('i', { class: `bi ${meta.icon}`, 'aria-hidden': 'true' }), meta.label]);
  }

  // Histórico gravado como "YYYY-MM-DD HH:MM:SS - Colaborador: ação (observação)", uma linha por evento.
  function historyTimeline(text) {
    const lines = String(text || '').split('\n').map((line) => line.trim()).filter(Boolean);
    if (!lines.length) return h('p', { class: 'text-xs text-base-content/60', text: 'Sem histórico registrado.' });
    return h('ol', { class: 'space-y-2' }, lines.map((line) => {
      const match = line.match(/^(\d{4}-\d{2}-\d{2} \d{2}:\d{2})(?::\d{2})? - (.+?): (.*)$/);
      return h('li', { class: 'flex gap-3 text-xs' }, [
        h('span', { class: 'mt-1 h-2 w-2 shrink-0 rounded-full bg-primary', 'aria-hidden': 'true' }),
        match
          ? h('span', { class: 'min-w-0' }, [
            h('span', { class: 'font-semibold', text: brDateTime(match[1]) }), ' · ', h('span', { text: match[2] }),
            h('span', { class: 'block text-base-content/70', text: match[3] }),
          ])
          : h('span', { class: 'min-w-0 break-words', text: line }),
      ]);
    }));
  }

  window.SPUI = { toast, fmt, dash, norm, h, fetchJson, brDateTime, photo, fillSelect, debounce, messageRow, pager, PEDIDO_STATUS, statusBadge, historyTimeline };
})();
