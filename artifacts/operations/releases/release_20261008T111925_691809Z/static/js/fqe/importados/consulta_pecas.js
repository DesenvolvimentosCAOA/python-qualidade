document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('fqe-importados-catalog');
  if (!root) return;

  const els = {
    search: document.getElementById('fqe-catalog-search'),
    brand: document.getElementById('fqe-catalog-brand'),
    car: document.getElementById('fqe-catalog-car'),
    version: document.getElementById('fqe-catalog-version'),
    clear: document.getElementById('fqe-catalog-clear'),
    grid: document.getElementById('fqe-catalog-grid'),
    feedback: document.getElementById('fqe-catalog-feedback'),
    meta: document.getElementById('fqe-catalog-meta'),
    size: document.getElementById('fqe-catalog-size'),
    prev: document.getElementById('fqe-catalog-prev'),
    next: document.getElementById('fqe-catalog-next'),
    page: document.getElementById('fqe-catalog-page'),
    modal: document.getElementById('fqe-catalog-detail'),
    detailPn: document.getElementById('fqe-detail-pn'),
    detailName: document.getElementById('fqe-detail-name'),
    detailGrid: document.getElementById('fqe-detail-grid'),
  };
  const state = { items: [], page: 1, pages: 1, perPage: 24, total: 0, timer: null, loadId: 0 };

  const escapeHtml = (value) => String(value ?? '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const formatNumber = (value) => new Intl.NumberFormat('pt-BR').format(Number(value || 0));

  function setFeedback(message) {
    els.feedback.classList.toggle('hidden', !message);
    els.feedback.className = message ? 'alert alert-error mb-4' : 'hidden alert mb-4';
    els.feedback.textContent = message || '';
  }

  function populateSelect(select, values, allLabel) {
    const current = select.value;
    select.innerHTML = [
      `<option value="">${escapeHtml(allLabel)}</option>`,
      ...(values || []).map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`),
    ].join('');
    if ((values || []).includes(current)) select.value = current;
  }

  function render() {
    if (!state.items.length) {
      els.grid.innerHTML = `
        <div class="col-span-full grid min-h-72 place-items-center border border-dashed border-base-300 px-5 text-center text-base-content/55">
          <div><span class="material-icons text-5xl">inventory_2</span><p class="mt-2">Nenhuma peça encontrada.</p></div>
        </div>`;
    } else {
      els.grid.innerHTML = state.items.map((item, index) => `
        <button type="button" class="group grid min-h-40 grid-cols-[5rem_minmax(0,1fr)] overflow-hidden rounded-lg border border-base-300 bg-base-100 text-left transition hover:border-primary hover:shadow-md" data-catalog-item="${index}">
          <span class="grid place-items-center border-r border-base-300 bg-base-200/60 text-primary">
            <span class="material-icons text-4xl">precision_manufacturing</span>
          </span>
          <span class="flex min-w-0 flex-col p-4">
            <span class="font-mono text-sm font-black text-primary">${escapeHtml(item.part_number || '-')}</span>
            <span class="mt-2 line-clamp-2 font-semibold leading-5">${escapeHtml(item.part_name || item.part_name_eng || 'Sem nome')}</span>
            <span class="mt-auto flex flex-wrap gap-1.5 pt-3">
              ${item.marca ? `<span class="badge badge-sm badge-outline">${escapeHtml(item.marca)}</span>` : ''}
              ${item.carro ? `<span class="badge badge-sm badge-primary badge-outline">${escapeHtml(item.carro)}</span>` : ''}
              ${item.versao ? `<span class="badge badge-sm badge-ghost">${escapeHtml(item.versao)}</span>` : ''}
            </span>
          </span>
        </button>
      `).join('');
    }
    els.meta.textContent = `${formatNumber(state.total)} peça(s)`;
    els.page.textContent = `${state.page} / ${state.pages}`;
    els.prev.disabled = state.page <= 1;
    els.next.disabled = state.page >= state.pages;
  }

  function detailCell(label, value) {
    return `<div class="rounded-lg border border-base-300 bg-base-200/35 p-3"><p class="text-xs font-semibold uppercase tracking-wide text-base-content/50">${escapeHtml(label)}</p><p class="mt-1 break-words font-medium">${escapeHtml(value || '-')}</p></div>`;
  }

  function openDetail(index) {
    const item = state.items[Number(index)];
    if (!item) return;
    els.detailPn.textContent = item.part_number || '-';
    els.detailName.textContent = item.part_name || item.part_name_eng || 'Sem nome';
    els.detailGrid.innerHTML = [
      detailCell('Part Name ENG', item.part_name_eng),
      detailCell('Quantidade por carro', formatNumber(item.qtd_carro)),
      detailCell('Carro', item.carro),
      detailCell('Versão', item.versao),
      detailCell('Marca', item.marca),
    ].join('');
    els.modal.showModal();
  }

  async function load() {
    const loadId = ++state.loadId;
    setFeedback('');
    els.grid.innerHTML = '<div class="col-span-full grid min-h-72 place-items-center"><span class="loading loading-spinner loading-md"></span></div>';
    const url = new URL(root.dataset.url, window.location.origin);
    url.searchParams.set('page', String(state.page));
    url.searchParams.set('per_page', String(state.perPage));
    if (els.search.value.trim()) url.searchParams.set('q', els.search.value.trim());
    if (els.brand.value) url.searchParams.set('marca', els.brand.value);
    if (els.car.value) url.searchParams.set('carro', els.car.value);
    if (els.version.value) url.searchParams.set('versao', els.version.value);
    try {
      const response = await fetch(url, { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar o catálogo.');
      if (loadId !== state.loadId) return;
      state.items = payload.items || [];
      state.total = Number(payload.total || 0);
      state.page = Number(payload.page || 1);
      state.pages = Number(payload.pages || 1);
      populateSelect(els.brand, payload.filters?.marca, 'Todas');
      populateSelect(els.car, payload.filters?.carro, 'Todos');
      populateSelect(els.version, payload.filters?.versao, 'Todas');
      root.querySelector('[data-catalog-kpi="total"]').textContent = formatNumber(state.total);
      root.querySelector('[data-catalog-kpi="qtd"]').textContent = formatNumber(payload.summary?.qtd_carro);
      root.querySelector('[data-catalog-kpi="marcas"]').textContent = formatNumber(payload.summary?.marcas);
      root.querySelector('[data-catalog-kpi="carros"]').textContent = formatNumber(payload.summary?.carros);
      render();
    } catch (error) {
      if (loadId !== state.loadId) return;
      state.items = [];
      setFeedback(error.message || 'Falha ao carregar o catálogo.');
      render();
    }
  }

  els.search.addEventListener('input', () => {
    clearTimeout(state.timer);
    state.timer = setTimeout(() => { state.page = 1; load(); }, 250);
  });
  [els.brand, els.car, els.version].forEach((select) => select.addEventListener('change', () => { state.page = 1; load(); }));
  els.size.addEventListener('change', () => { state.perPage = Number(els.size.value || 24); state.page = 1; load(); });
  els.prev.addEventListener('click', () => { if (state.page > 1) { state.page -= 1; load(); } });
  els.next.addEventListener('click', () => { if (state.page < state.pages) { state.page += 1; load(); } });
  els.clear.addEventListener('click', () => {
    els.search.value = ''; els.brand.value = ''; els.car.value = ''; els.version.value = ''; state.page = 1; load();
  });
  els.grid.addEventListener('click', (event) => {
    const button = event.target.closest('[data-catalog-item]');
    if (button) openDetail(button.dataset.catalogItem);
  });
  load();
});
