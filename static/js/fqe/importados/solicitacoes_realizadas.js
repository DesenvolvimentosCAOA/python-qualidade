(() => {
  const root = document.getElementById('fqe-importados-solicitacoes');
  if (!root) return;

  const state = {
    view: 'individual',
    items: [],
    groups: [],
    page: 1,
    pages: 1,
    perPage: 12,
    total: 0,
    summary: { quantidade: 0, vins: 0, com_status: 0 },
    filtersOpen: true,
    timer: null,
  };

  const $ = (id) => document.getElementById(id);
  const els = {
    container: $('fqe-req-table'), total: $('fqe-req-total'), qty: $('fqe-req-qty'), vins: $('fqe-req-vins'),
    ordered: $('fqe-req-ordered'), received: $('fqe-req-received'),
    feedback: $('fqe-req-feedback'), filterToggle: $('fqe-req-filter-toggle'), filterCount: $('fqe-req-filter-count'),
    filterPanel: $('fqe-req-filter-panel'), search: $('fqe-req-search'), dateStart: $('fqe-req-date-start'),
    dateEnd: $('fqe-req-date-end'), version: $('fqe-req-filter-version'), status: $('fqe-req-filter-status'),
    clear: $('fqe-req-clear'), refresh: $('fqe-req-refresh'), perPage: $('fqe-req-per-page'),
    pageMeta: $('fqe-req-page-meta'), pageLabel: $('fqe-req-page-label'), prev: $('fqe-req-prev'), next: $('fqe-req-next'),
    viewTitle: $('fqe-req-view-title'), modal: $('fqe-req-detail-modal'), detailTitle: $('fqe-req-detail-title'),
    detailSubtitle: $('fqe-req-detail-subtitle'), detailBody: $('fqe-req-detail-body'), vinModal: $('fqe-req-vin-modal'),
    vinImage: $('fqe-req-vin-image'), vinTitle: $('fqe-req-vin-title'), vinSubtitle: $('fqe-req-vin-subtitle'), vinBody: $('fqe-req-vin-body'),
  };

  const safeText = (value) => String(value ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const text = (value) => String(value ?? '').trim();
  const fmt = (value) => Number(value || 0).toLocaleString('pt-BR');

  const statusClass = (value) => {
    const key = text(value).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    if (key.includes('entreg') || key.includes('receb') || key.includes('concl')) return 'badge-success';
    if (key.includes('transit') || key.includes('emitido')) return 'badge-info';
    if (key.includes('cancel') || key.includes('rejeit')) return 'badge-error';
    if (key.includes('pend') || key.includes('aguard')) return 'badge-warning';
    return 'badge-ghost';
  };

  const setFeedback = (message = '', type = 'info') => {
    if (!els.feedback) return;
    els.feedback.className = message ? `alert alert-${type}` : 'hidden alert';
    els.feedback.innerHTML = message ? `<span>${safeText(message)}</span>` : '';
  };

  const updateFilterButton = () => {
    const count = [els.search?.value, els.dateStart?.value, els.dateEnd?.value, els.version?.value, els.status?.value]
      .filter((value) => text(value)).length;
    els.filterPanel?.classList.toggle('hidden', !state.filtersOpen);
    els.filterToggle?.setAttribute('aria-expanded', state.filtersOpen ? 'true' : 'false');
    if (els.filterCount) {
      els.filterCount.textContent = String(count);
      els.filterCount.classList.toggle('hidden', count < 1);
    }
  };

  const buildUrl = () => {
    const url = new URL(root.dataset.url, window.location.origin);
    url.searchParams.set('page', String(state.page));
    url.searchParams.set('per_page', String(state.perPage));
    if (state.view === 'vin') url.searchParams.set('view', 'vin');
    if (text(els.search?.value)) url.searchParams.set('q', text(els.search.value));
    if (els.dateStart?.value) url.searchParams.set('date_start', els.dateStart.value);
    if (els.dateEnd?.value) url.searchParams.set('date_end', els.dateEnd.value);
    if (els.version?.value) url.searchParams.set('versao', els.version.value);
    if (els.status?.value) url.searchParams.set('status_pedido', els.status.value);
    return url;
  };

  const renderFilterOptions = (filters = {}) => {
    [[els.version, filters.versao || [], 'Todas'], [els.status, filters.status_pedido || [], 'Todos']]
      .forEach(([select, options, firstLabel]) => {
        if (!select) return;
        const current = select.value;
        select.innerHTML = `<option value="">${firstLabel}</option>${options.map((option) => `<option value="${safeText(option)}">${safeText(option)}</option>`).join('')}`;
        if (options.includes(current)) select.value = current;
      });
  };

  const emptyState = (label) => `
    <div class="grid min-h-[28rem] place-items-center px-6 text-center">
      <div><span class="material-icons text-4xl text-base-content/25">search_off</span><p class="mt-2 text-sm text-base-content/60">${safeText(label)}</p></div>
    </div>`;

  const renderIndividual = () => {
    if (!state.items.length) return emptyState('Nenhuma solicitação encontrada.');
    return `<div class="max-h-[62vh] overflow-auto"><table class="table table-sm table-pin-rows min-w-[80rem]">
      <thead><tr class="bg-base-200"><th class="w-12"><span class="sr-only">Detalhe</span></th><th>Data</th><th>Versão</th><th>VIN</th><th>Part Number</th><th>Part Name</th><th class="text-right">Qtd.</th><th>Status</th><th>Pedido</th><th>NF</th><th>Chegada</th></tr></thead>
      <tbody>${state.items.map((item, index) => `<tr class="hover">
        <td><button type="button" class="btn btn-xs btn-ghost btn-square" data-detail-index="${index}" title="Ver detalhes" aria-label="Ver detalhes da solicitação ${safeText(item.part_number || '')}"><span class="material-icons text-base">visibility</span></button></td>
        <td class="whitespace-nowrap">${safeText(item.data_solicitacao || '-')}</td>
        <td><span class="badge badge-primary badge-outline whitespace-nowrap">${safeText(item.versao || '-')}</span></td>
        <td class="whitespace-nowrap font-mono font-semibold">${safeText(item.vin_cbu || '-')}</td>
        <td class="whitespace-nowrap font-mono text-xs">${safeText(item.part_number || '-')}</td>
        <td class="max-w-[22rem] truncate" title="${safeText(item.part_name || '')}">${safeText(item.part_name || '-')}</td>
        <td class="text-right font-bold">${safeText(item.quantidade || '0')}</td>
        <td><span class="badge ${statusClass(item.status_pedido)} whitespace-nowrap">${safeText(item.status_pedido || '-')}</span></td>
        <td class="whitespace-nowrap">${safeText(item.pedido_no || '-')}</td><td class="whitespace-nowrap">${safeText(item.nota_fiscal || '-')}</td><td class="whitespace-nowrap">${safeText(item.data_chegada_pedido || '-')}</td>
      </tr>`).join('')}</tbody></table></div>`;
  };

  const renderVinGroups = () => {
    if (!state.groups.length) return emptyState('Nenhum VIN encontrado.');
    return `<div class="grid grid-cols-1 gap-3 p-4 xl:grid-cols-2">${state.groups.map((group, index) => `
      <button type="button" data-vin-index="${index}" class="group grid min-h-[9.5rem] grid-cols-[9rem_minmax(0,1fr)] overflow-hidden rounded-lg border border-base-300 bg-base-100 text-left transition hover:border-primary hover:shadow-md focus:outline-none focus:ring-2 focus:ring-primary/40">
        <div class="grid h-full place-items-center border-r border-base-300 bg-base-200/55 p-3"><img src="${safeText(group.image)}" alt="${safeText(group.model_cbu || group.versao || 'Veículo')}" class="h-24 w-full object-contain transition group-hover:scale-105"></div>
        <div class="min-w-0 p-4">
          <div class="flex items-start justify-between gap-3"><div class="min-w-0"><p class="text-xs font-semibold uppercase tracking-[0.14em] text-base-content/50">VIN CBU</p><h3 class="mt-1 truncate font-mono text-lg font-black">${safeText(group.vin)}</h3></div><span class="material-icons text-base-content/35">chevron_right</span></div>
          <p class="mt-1 truncate text-sm font-semibold text-base-content/70">${safeText(group.model_cbu || group.versao || '-')}</p>
          <div class="mt-3 flex flex-wrap gap-2"><span class="badge badge-outline">${fmt(group.request_count)} solicitações</span><span class="badge badge-outline">${fmt(group.quantity)} peças</span><span class="badge badge-primary badge-outline">${fmt(group.order_count)} pedidos</span></div>
        </div>
      </button>`).join('')}</div>`;
  };

  const renderContent = () => {
    if (els.container) els.container.innerHTML = state.view === 'vin' ? renderVinGroups() : renderIndividual();
  };

  const updateMeta = () => {
    const requestTotal = Number(state.summary.requests ?? (state.view === 'individual' ? state.total : 0));
    if (els.total) els.total.textContent = fmt(requestTotal);
    if (els.qty) els.qty.textContent = fmt(state.summary.quantidade);
    if (els.vins) els.vins.textContent = fmt(state.summary.vins);
    if (els.ordered) els.ordered.textContent = fmt(state.summary.com_pedido);
    if (els.received) els.received.textContent = fmt(state.summary.recebidos);
    const label = state.view === 'vin' ? 'VINs' : 'solicitações';
    if (els.viewTitle) els.viewTitle.textContent = state.view === 'vin' ? 'Agrupadas por VIN' : 'Solicitações individuais';
    if (els.pageMeta) els.pageMeta.textContent = `${fmt(state.total)} ${label}`;
    if (els.pageLabel) els.pageLabel.textContent = `Página ${state.page} / ${state.pages}`;
    if (els.prev) els.prev.disabled = state.page <= 1;
    if (els.next) els.next.disabled = state.page >= state.pages;
  };

  const loadData = async () => {
    updateFilterButton();
    if (els.container) els.container.innerHTML = '<div class="grid min-h-[28rem] place-items-center"><span class="loading loading-spinner loading-md text-primary"></span></div>';
    try {
      const response = await fetch(buildUrl(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar solicitações.');
      state.items = Array.isArray(payload.items) ? payload.items : [];
      state.groups = Array.isArray(payload.groups) ? payload.groups : [];
      state.total = Number(payload.total || 0);
      state.page = Number(payload.page || 1);
      state.pages = Number(payload.pages || 1);
      state.summary = payload.summary || { quantidade: 0, vins: 0, com_status: 0 };
      renderFilterOptions(payload.filters || {});
      renderContent(); updateMeta(); setFeedback('');
    } catch (error) {
      state.items = []; state.groups = []; renderContent(); updateMeta();
      setFeedback(error.message || 'Falha ao carregar solicitações.', 'error');
    }
  };

  const detailRow = (label, value, wide = false) => `<div class="rounded-lg border border-base-300 bg-base-100 p-3 ${wide ? 'md:col-span-2' : ''}"><p class="text-xs font-semibold uppercase tracking-[0.12em] text-base-content/50">${safeText(label)}</p><p class="mt-1 whitespace-pre-wrap break-words font-semibold">${safeText(text(value) || '-')}</p></div>`;

  const openDetail = (index) => {
    const item = state.items[Number(index)];
    if (!item || !els.modal) return;
    els.detailTitle.textContent = `${item.part_number || '-'} · ${item.part_name || 'Solicitação'}`;
    els.detailSubtitle.textContent = [item.vin_cbu, item.versao, item.data_solicitacao].filter(Boolean).join(' · ');
    els.detailBody.innerHTML = [
      detailRow('Part Number', item.part_number), detailRow('Part Name', item.part_name), detailRow('Part Name Eng', item.part_name_eng),
      detailRow('Quantidade', item.quantidade), detailRow('Modelo CBU', item.model_cbu), detailRow('VIN CBU', item.vin_cbu),
      detailRow('Pedido', item.pedido_no), detailRow('Nota Fiscal', item.nota_fiscal), detailRow('Status', item.status_pedido),
      detailRow('Solicitação', item.data_solicitacao), detailRow('Chegada', item.data_chegada_pedido),
      detailRow('Descrição do Problema', item.descricao_problema, true), detailRow('Observação', item.observacao, true),
    ].join('');
    els.modal.showModal();
  };

  const openVin = (index) => {
    const group = state.groups[Number(index)];
    if (!group || !els.vinModal) return;
    els.vinImage.src = group.image || '/static/img/cars/m1d.png';
    els.vinTitle.textContent = group.vin || 'Sem VIN';
    els.vinSubtitle.textContent = `${group.model_cbu || group.versao || '-'} · ${fmt(group.request_count)} solicitações · ${fmt(group.quantity)} peças`;
    els.vinBody.innerHTML = `<table class="table table-zebra min-w-[70rem]"><thead><tr><th>Data</th><th>Part Number</th><th>Part Name</th><th>QTY</th><th>Pedido</th><th>NF</th><th>Status</th><th>Chegada</th></tr></thead><tbody>${(group.items || []).map((item) => `<tr><td>${safeText(item.data_solicitacao || '-')}</td><td class="font-mono text-xs">${safeText(item.part_number || '-')}</td><td>${safeText(item.part_name || '-')}</td><td class="font-bold">${safeText(item.quantidade || 0)}</td><td>${safeText(item.pedido_no || '-')}</td><td>${safeText(item.nota_fiscal || '-')}</td><td><span class="badge ${statusClass(item.status_pedido)}">${safeText(item.status_pedido || '-')}</span></td><td>${safeText(item.data_chegada_pedido || '-')}</td></tr>`).join('')}</tbody></table>`;
    els.vinModal.showModal();
  };

  document.querySelectorAll('[data-request-view]').forEach((button) => button.addEventListener('click', () => {
    state.view = button.dataset.requestView;
    state.page = 1;
    document.querySelectorAll('[data-request-view]').forEach((tab) => {
      const active = tab === button;
      tab.classList.toggle('tab-active', active);
      tab.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    loadData();
  }));
  els.filterToggle?.addEventListener('click', () => { state.filtersOpen = !state.filtersOpen; updateFilterButton(); });
  els.clear?.addEventListener('click', () => { [els.search, els.dateStart, els.dateEnd, els.version, els.status].forEach((input) => { if (input) input.value = ''; }); state.page = 1; loadData(); });
  els.search?.addEventListener('input', () => { window.clearTimeout(state.timer); state.timer = window.setTimeout(() => { state.page = 1; loadData(); }, 250); updateFilterButton(); });
  [els.dateStart, els.dateEnd, els.version, els.status].forEach((input) => input?.addEventListener('change', () => { state.page = 1; loadData(); }));
  els.refresh?.addEventListener('click', loadData);
  els.perPage?.addEventListener('change', () => { state.perPage = Number(els.perPage.value || 12); state.page = 1; loadData(); });
  els.prev?.addEventListener('click', () => { if (state.page > 1) { state.page -= 1; loadData(); } });
  els.next?.addEventListener('click', () => { if (state.page < state.pages) { state.page += 1; loadData(); } });
  els.container?.addEventListener('click', (event) => {
    const detailButton = event.target.closest('[data-detail-index]');
    const vinButton = event.target.closest('[data-vin-index]');
    if (detailButton) openDetail(detailButton.dataset.detailIndex);
    if (vinButton) openVin(vinButton.dataset.vinIndex);
  });

  loadData();
})();
