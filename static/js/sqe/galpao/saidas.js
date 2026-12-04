(function () {
  const root = document.getElementById('sqe-galpao-saidas-root');
  if (!root) return;

  const stockUrl = root.dataset.stockUrl;
  const registerUrl = root.dataset.registerUrl;
  const dataUrl = root.dataset.dataUrl;
  const returnUrlTemplate = root.dataset.returnUrlTemplate;
  const canReturn = root.dataset.canReturn === 'true';
  const viewColumnCount = canReturn ? 10 : 9;
  const stockColumnCount = 8;

  const $ = (id) => document.getElementById(id);
  const tabs = Array.from(root.querySelectorAll('[role="tab"][data-mode]'));
  const panels = { registrar: $('saida-panel-registrar'), ver: $('saida-panel-ver') };

  const register = {
    search: $('saida-register-search'),
    pageSize: $('saida-register-page-size'),
    pageLabel: $('saida-register-page-label'),
    range: $('saida-register-range'),
    body: $('saida-register-body'),
    checkAll: $('saida-register-check-all'),
    selectedLabel: $('saida-register-selected-label'),
    preview: $('saida-register-selection-preview'),
    clear: $('saida-register-clear'),
    first: $('saida-register-first'),
    prev: $('saida-register-prev'),
    next: $('saida-register-next'),
    last: $('saida-register-last'),
    form: $('saida-register-form'),
    obs: $('saida-register-obs'),
    submit: $('saida-register-submit'),
    hint: $('saida-register-hint'),
    page: 1,
    pages: 1,
    total: 0,
    items: [],
    timer: null,
    request: 0,
  };
  const view = {
    search: $('saida-view-search'),
    tipo: $('saida-view-tipo'),
    pageSize: $('saida-view-page-size'),
    pageLabel: $('saida-view-page-label'),
    totalLabel: $('saida-view-total-label'),
    body: $('saida-view-body'),
    first: $('saida-view-first'),
    prev: $('saida-view-prev'),
    next: $('saida-view-next'),
    last: $('saida-view-last'),
    page: 1,
    pages: 1,
    total: 0,
    timer: null,
    request: 0,
  };
  const stockCount = $('gs-stock-count');
  const saidasCount = $('gs-saidas-count');

  // Seleção pelo ID da linha do estoque (não pelo BQR); mantém os dados para o resumo.
  const selected = new Map();
  let submitting = false;

  const TIPO_BADGES = {
    DESCARTE: 'badge-error',
    REPARO: 'badge-info',
    'DEVOLUÇÃO PROCESSO': 'badge-secondary',
    'RETORNO FORNECEDOR': 'badge-warning',
    'BAIXA SISTEMICA': 'badge-neutral',
    CANCELAMENTO: 'badge-ghost',
  };

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function dash(value) {
    const text = String(value == null ? '' : value).trim();
    return text ? esc(text) : '<span class="text-base-content/35">—</span>';
  }

  function fmt(value) {
    try { return new Intl.NumberFormat('pt-BR').format(Number(value) || 0); } catch (_e) { return String(value || 0); }
  }

  function toast(kind, message, ms) {
    if (typeof window.showToast === 'function') window.showToast(kind, message, ms);
  }

  async function confirmAction(message) {
    if (typeof window.confirmDialog === 'function') return window.confirmDialog(message);
    return false;
  }

  async function fetchJson(url, options) {
    const response = await fetch(url, { headers: { Accept: 'application/json' }, ...options });
    const type = response.headers.get('content-type') || '';
    if (!type.includes('application/json')) {
      throw new Error(response.status === 401 || response.redirected
        ? 'Sessão expirada. Recarregue a página e entre novamente.'
        : `Resposta inesperada do servidor (${response.status}).`);
    }
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || `Falha na requisição (${response.status}).`);
    return payload;
  }

  function messageRow(colspan, html, tone) {
    return `<tr><td colspan="${colspan}" class="py-10 text-center ${tone || 'text-base-content/55'}">${html}</td></tr>`;
  }

  function rangeText(page, perPage, total, noun) {
    if (!total) return `0 ${noun}`;
    const start = (page - 1) * perPage + 1;
    const end = Math.min(page * perPage, total);
    return `${fmt(start)}–${fmt(end)} de ${fmt(total)} ${noun}`;
  }

  function setPager(state, perPage) {
    state.pageLabel.textContent = `${fmt(state.page)} / ${fmt(state.pages)}`;
    state.first.disabled = state.prev.disabled = state.page <= 1;
    state.next.disabled = state.last.disabled = state.page >= state.pages;
    return perPage;
  }

  /* ---------- Abas ---------- */
  function setMode(mode) {
    const active = mode === 'ver' ? 'ver' : 'registrar';
    tabs.forEach((tab) => {
      const on = tab.dataset.mode === active;
      tab.setAttribute('aria-selected', on ? 'true' : 'false');
      tab.tabIndex = on ? 0 : -1;
    });
    Object.entries(panels).forEach(([key, panel]) => panel && panel.classList.toggle('hidden', key !== active));
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('mode', active);
      window.history.replaceState(null, '', url);
    } catch (_e) { /* sem histórico: ignora */ }
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => setMode(tab.dataset.mode));
    tab.addEventListener('keydown', (event) => {
      if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
      const target = tabs[(index + (event.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length];
      target.focus();
      setMode(target.dataset.mode);
    });
  });

  /* ---------- Registrar ---------- */
  function selectedTipo() {
    const checked = register.form.querySelector('input[name="tipo_saida"]:checked');
    return checked ? checked.value : '';
  }

  function updateSelectionUI() {
    const items = Array.from(selected.values()).sort((a, b) => a.id - b.id);
    const pieces = items.reduce((sum, item) => sum + (Number(item.qtde) || 0), 0);
    register.selectedLabel.textContent = items.length
      ? `${fmt(items.length)} linha(s) · ${fmt(pieces)} peça(s)`
      : 'Nenhuma linha selecionada';
    register.clear.disabled = !items.length;
    register.preview.innerHTML = items.length
      ? items.map((item) => `
          <div class="gs-chip">
            <span class="font-mono font-bold">${esc(item.id)}</span>
            <span class="min-w-0 flex-1 truncate" title="${esc(item.part_name || '')}">${esc(item.part_number || item.bqr || '')}</span>
            <span class="text-base-content/55">${esc(item.qtde ?? '')} un</span>
            <button type="button" class="btn btn-ghost btn-xs btn-square" data-unselect="${item.id}" aria-label="Remover ID ${item.id} da seleção" title="Remover da seleção"><i class="bi bi-x-lg" aria-hidden="true"></i></button>
          </div>`).join('')
      : '<p class="rounded-md border border-dashed border-base-300 p-3 text-center text-xs text-base-content/55">Marque as linhas na tabela. A seleção é mantida ao trocar de página ou buscar.</p>';

    const tipo = selectedTipo();
    const ready = items.length > 0 && tipo && !submitting;
    register.submit.disabled = !ready;
    register.submit.querySelector('span').textContent = items.length
      ? `Registrar saída de ${fmt(items.length)} linha(s)`
      : 'Registrar saída';
    register.hint.textContent = !items.length
      ? 'Selecione ao menos uma linha e o tipo de saída.'
      : !tipo ? 'Escolha o tipo de saída.' : `Tipo: ${tipo}`;

    const visible = register.items.map((item) => Number(item.id));
    const marked = visible.filter((id) => selected.has(id)).length;
    register.checkAll.checked = visible.length > 0 && marked === visible.length;
    register.checkAll.indeterminate = marked > 0 && marked < visible.length;
    register.body.querySelectorAll('tr[data-id]').forEach((row) => {
      const on = selected.has(Number(row.dataset.id));
      row.classList.toggle('is-selected', on);
      row.setAttribute('aria-selected', on ? 'true' : 'false');
      const box = row.querySelector('input[type="checkbox"]');
      if (box) box.checked = on;
    });
  }

  function toggleRow(id, on) {
    const item = register.items.find((row) => Number(row.id) === id);
    if (on && item) selected.set(id, { ...item, id });
    else selected.delete(id);
    updateSelectionUI();
  }

  function renderStock(items) {
    register.items = items;
    if (!items.length) {
      register.body.innerHTML = messageRow(stockColumnCount, register.search.value.trim()
        ? 'Nenhuma linha do estoque corresponde à busca.'
        : 'Nenhuma linha disponível no estoque.');
    } else {
      register.body.innerHTML = items.map((item) => {
        const id = Number(item.id);
        return `
          <tr class="gs-row" data-id="${id}" aria-selected="false">
            <td class="text-center"><input type="checkbox" class="checkbox checkbox-sm" data-id="${id}" aria-label="Selecionar ID ${id}" /></td>
            <td class="font-mono font-bold">${esc(id)}</td>
            <td class="font-mono text-xs">${dash(item.bqr)}</td>
            <td class="font-mono text-xs">${dash(item.part_number)}</td>
            <td class="gs-wrap">${dash(item.part_name)}</td>
            <td class="text-right font-semibold">${dash(item.qtde)}</td>
            <td>${dash(item.endereco)}</td>
            <td class="text-xs">${dash(item.data_coleta)}</td>
          </tr>`;
      }).join('');
    }
    updateSelectionUI();
  }

  async function loadStock() {
    const perPage = Number(register.pageSize.value || 20);
    const url = new URL(stockUrl, window.location.origin);
    url.searchParams.set('page', String(register.page));
    url.searchParams.set('per_page', String(perPage));
    const q = register.search.value.trim();
    if (q) url.searchParams.set('q', q);
    const request = ++register.request;
    register.body.innerHTML = messageRow(stockColumnCount, '<span class="loading loading-spinner loading-sm"></span> Carregando estoque...');
    try {
      const payload = await fetchJson(url.toString());
      if (request !== register.request) return;
      register.pages = Number(payload.pages || 1);
      register.total = Number(payload.total || 0);
      if (register.page > register.pages) { register.page = register.pages; return loadStock(); }
      renderStock(payload.items || []);
      register.range.textContent = rangeText(register.page, perPage, register.total, 'linha(s) no estoque');
      if (!q) stockCount.textContent = fmt(register.total);
      setPager(register, perPage);
    } catch (error) {
      if (request !== register.request) return;
      register.items = [];
      register.body.innerHTML = messageRow(stockColumnCount, `<i class="bi bi-exclamation-triangle" aria-hidden="true"></i> ${esc(error.message || 'Falha ao carregar o estoque.')}`, 'text-error');
      register.range.textContent = '—';
      updateSelectionUI();
    }
  }

  async function submitSaidas(event) {
    event.preventDefault();
    const items = Array.from(selected.values()).sort((a, b) => a.id - b.id);
    const tipo = selectedTipo();
    if (!items.length || !tipo || submitting) return;
    const list = items.length > 12 ? `${items.slice(0, 12).map((i) => i.id).join(', ')} e mais ${items.length - 12}` : items.map((i) => i.id).join(', ');
    const ok = await confirmAction(`Registrar saída "${tipo}" de ${items.length} linha(s) do estoque? IDs: ${list}.`);
    if (!ok) return;

    submitting = true;
    register.submit.classList.add('loading');
    updateSelectionUI();
    try {
      const payload = await fetchJson(registerUrl, {
        method: 'POST',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ ids: items.map((item) => item.id), tipo_saida: tipo, obs: register.obs.value || '' }),
      });
      selected.clear();
      register.form.reset();
      toast('success', payload.message || 'Saída registrada com sucesso.');
      await Promise.all([loadStock(), loadSaidas()]);
    } catch (error) {
      toast('error', error.message || 'Falha ao registrar saída.', 7000);
      if (/não estão mais no estoque/i.test(error.message || '')) loadStock();
    } finally {
      submitting = false;
      register.submit.classList.remove('loading');
      updateSelectionUI();
    }
  }

  register.body.addEventListener('click', (event) => {
    const row = event.target.closest('tr[data-id]');
    if (!row) return;
    const id = Number(row.dataset.id);
    const box = event.target.closest('input[type="checkbox"]');
    toggleRow(id, box ? box.checked : !selected.has(id));
  });
  register.checkAll.addEventListener('change', () => {
    register.items.forEach((item) => {
      const id = Number(item.id);
      if (register.checkAll.checked) selected.set(id, { ...item, id });
      else selected.delete(id);
    });
    updateSelectionUI();
  });
  register.preview.addEventListener('click', (event) => {
    const button = event.target.closest('[data-unselect]');
    if (!button) return;
    selected.delete(Number(button.dataset.unselect));
    updateSelectionUI();
  });
  register.clear.addEventListener('click', () => { selected.clear(); updateSelectionUI(); });
  register.form.addEventListener('change', (event) => { if (event.target.name === 'tipo_saida') updateSelectionUI(); });
  register.form.addEventListener('submit', submitSaidas);
  register.search.addEventListener('input', () => {
    clearTimeout(register.timer);
    register.timer = setTimeout(() => { register.page = 1; loadStock(); }, 250);
  });
  register.pageSize.addEventListener('change', () => { register.page = 1; loadStock(); });
  register.first.addEventListener('click', () => { register.page = 1; loadStock(); });
  register.prev.addEventListener('click', () => { register.page = Math.max(1, register.page - 1); loadStock(); });
  register.next.addEventListener('click', () => { register.page = Math.min(register.pages, register.page + 1); loadStock(); });
  register.last.addEventListener('click', () => { register.page = register.pages; loadStock(); });

  /* ---------- Histórico ---------- */
  function tipoBadge(tipo) {
    const text = String(tipo || '').trim();
    if (!text) return dash('');
    return `<span class="badge badge-sm ${TIPO_BADGES[text.toUpperCase()] || 'badge-ghost'} whitespace-nowrap">${esc(text)}</span>`;
  }

  function renderSaidas(items) {
    if (!items.length) {
      const filtered = view.search.value.trim() || view.tipo.value;
      view.body.innerHTML = messageRow(viewColumnCount, filtered ? 'Nenhuma saída corresponde aos filtros.' : 'Nenhuma saída registrada.');
      return;
    }
    view.body.innerHTML = items.map((item) => {
      const stockId = Number(item.id_estoque || item.id);
      const key = Number(item.id);
      const keyNote = key !== stockId ? ` title="Registro de saída nº ${key}"` : '';
      const action = canReturn ? `
        <td class="gs-sticky-action text-right">
          <button type="button" class="btn btn-xs btn-outline btn-primary flex-nowrap gap-1 whitespace-nowrap" data-return-saida="${key}" data-stock-id="${stockId}" title="Retornar a linha ${stockId} ao estoque">
            <i class="bi bi-arrow-counterclockwise" aria-hidden="true"></i>Retornar
          </button>
        </td>` : '';
      return `
        <tr>
          <td class="font-mono font-bold"${keyNote}>${esc(stockId)}</td>
          <td class="font-mono text-xs">${dash(item.bqr)}</td>
          <td class="font-mono text-xs">${dash(item.part_number)}</td>
          <td class="gs-wrap">${dash(item.part_name)}</td>
          <td class="text-right font-semibold">${dash(item.qtde)}</td>
          <td>${tipoBadge(item.tipo_saida)}</td>
          <td class="text-xs">${dash(item.data_saida)}</td>
          <td>${dash(item.endereco)}</td>
          <td class="gs-wrap text-xs">${dash(item.obs)}</td>
          ${action}
        </tr>`;
    }).join('');
  }

  async function loadSaidas() {
    const perPage = Number(view.pageSize.value || 20);
    const url = new URL(dataUrl, window.location.origin);
    url.searchParams.set('page', String(view.page));
    url.searchParams.set('per_page', String(perPage));
    const q = view.search.value.trim();
    if (q) url.searchParams.set('q', q);
    if (view.tipo.value) url.searchParams.set('tipo', view.tipo.value);
    const request = ++view.request;
    view.body.innerHTML = messageRow(viewColumnCount, '<span class="loading loading-spinner loading-sm"></span> Carregando saídas...');
    try {
      const payload = await fetchJson(url.toString());
      if (request !== view.request) return;
      view.pages = Number(payload.pages || 1);
      view.total = Number(payload.total || 0);
      if (view.page > view.pages) { view.page = view.pages; return loadSaidas(); }
      renderSaidas(payload.items || []);
      view.totalLabel.textContent = rangeText(view.page, perPage, view.total, 'saída(s)');
      if (!q && !view.tipo.value) saidasCount.textContent = fmt(view.total);
      setPager(view, perPage);
    } catch (error) {
      if (request !== view.request) return;
      view.body.innerHTML = messageRow(viewColumnCount, `<i class="bi bi-exclamation-triangle" aria-hidden="true"></i> ${esc(error.message || 'Falha ao carregar saídas.')}`, 'text-error');
      view.totalLabel.textContent = '—';
    }
  }

  async function returnToStock(button) {
    const key = Number(button.dataset.returnSaida || 0);
    const stockId = Number(button.dataset.stockId || key);
    if (!canReturn || !key || !returnUrlTemplate) return;
    if (!(await confirmAction(`Retornar a linha ${stockId} ao estoque? O registro de saída será removido.`))) return;
    button.disabled = true;
    const original = button.innerHTML;
    button.innerHTML = '<span class="loading loading-spinner loading-xs"></span>';
    try {
      const url = returnUrlTemplate.replace(/\/0\/retornar$/, `/${key}/retornar`);
      const payload = await fetchJson(url, { method: 'POST' });
      toast('success', payload.message || 'Linha retornada ao estoque.');
      await Promise.all([loadStock(), loadSaidas()]);
    } catch (error) {
      toast('error', error.message || 'Falha ao retornar ao estoque.', 7000);
      button.disabled = false;
      button.innerHTML = original;
    }
  }

  view.body.addEventListener('click', (event) => {
    const button = event.target.closest('[data-return-saida]');
    if (button) returnToStock(button);
  });
  view.search.addEventListener('input', () => {
    clearTimeout(view.timer);
    view.timer = setTimeout(() => { view.page = 1; loadSaidas(); }, 250);
  });
  view.tipo.addEventListener('change', () => { view.page = 1; loadSaidas(); });
  view.pageSize.addEventListener('change', () => { view.page = 1; loadSaidas(); });
  view.first.addEventListener('click', () => { view.page = 1; loadSaidas(); });
  view.prev.addEventListener('click', () => { view.page = Math.max(1, view.page - 1); loadSaidas(); });
  view.next.addEventListener('click', () => { view.page = Math.min(view.pages, view.page + 1); loadSaidas(); });
  view.last.addEventListener('click', () => { view.page = view.pages; loadSaidas(); });

  $('gs-refresh')?.addEventListener('click', () => { loadStock(); loadSaidas(); });

  setMode(root.dataset.initialMode);
  loadStock();
  loadSaidas();
})();
