(() => {
  const root = document.getElementById('fqe-order-control');
  if (!root) return;

  const state = { items: [], page: 1, pages: 1, perPage: 25, total: 0, summary: {}, timer: null };
  const $ = (id) => document.getElementById(id);
  const els = {
    table: $('fqe-order-table'), total: $('fqe-order-total'), issued: $('fqe-order-issued'), invoiced: $('fqe-order-invoiced'),
    received: $('fqe-order-received'), feedback: $('fqe-order-feedback'), search: $('fqe-order-search'),
    dateStart: $('fqe-order-date-start'), dateEnd: $('fqe-order-date-end'), version: $('fqe-order-version'), status: $('fqe-order-status'),
    clear: $('fqe-order-clear'), refresh: $('fqe-order-refresh'), perPage: $('fqe-order-per-page'), meta: $('fqe-order-meta'),
    pageLabel: $('fqe-order-page-label'), prev: $('fqe-order-prev'), next: $('fqe-order-next'), modal: $('fqe-order-modal'),
    modalTitle: $('fqe-order-modal-title'), modalSubtitle: $('fqe-order-modal-subtitle'), form: $('fqe-order-form'),
    rowId: $('fqe-order-row-id'), number: $('fqe-order-number'), invoice: $('fqe-order-invoice'), arrival: $('fqe-order-arrival'),
    editStatus: $('fqe-order-edit-status'), notes: $('fqe-order-notes'), save: $('fqe-order-save'), exportLink: $('fqe-order-export'),
  };

  const safeText = (value) => String(value ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const text = (value) => String(value ?? '').trim();
  const fmt = (value) => Number(value || 0).toLocaleString('pt-BR');
  const toIsoDate = (value) => {
    const match = text(value).match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
    return match ? `${match[3]}-${match[2]}-${match[1]}` : text(value).slice(0, 10);
  };
  const statusClass = (value) => {
    const key = text(value).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    if (key.includes('receb') || key.includes('entreg') || key.includes('concl')) return 'badge-success';
    if (key.includes('transit') || key.includes('emitido')) return 'badge-info';
    if (key.includes('cancel')) return 'badge-error';
    if (key.includes('solicit') || key.includes('aguard')) return 'badge-warning';
    return 'badge-ghost';
  };

  const setFeedback = (message = '', type = 'info') => {
    els.feedback.className = message ? `alert alert-${type}` : 'hidden alert';
    els.feedback.innerHTML = message ? `<span>${safeText(message)}</span>` : '';
  };

  const applyFilters = (url) => {
    if (text(els.search.value)) url.searchParams.set('q', text(els.search.value));
    if (els.dateStart.value) url.searchParams.set('date_start', els.dateStart.value);
    if (els.dateEnd.value) url.searchParams.set('date_end', els.dateEnd.value);
    if (els.version.value) url.searchParams.set('versao', els.version.value);
    if (els.status.value) url.searchParams.set('status_pedido', els.status.value);
    return url;
  };

  const buildUrl = () => {
    const url = new URL(root.dataset.url, window.location.origin);
    url.searchParams.set('page', String(state.page));
    url.searchParams.set('per_page', String(state.perPage));
    return applyFilters(url);
  };

  const updateExportLink = () => {
    if (!els.exportLink || !root.dataset.exportUrl) return;
    const url = applyFilters(new URL(root.dataset.exportUrl, window.location.origin));
    els.exportLink.href = `${url.pathname}${url.search}`;
  };

  const renderFilters = (filters = {}) => {
    [[els.version, filters.versao || [], 'Todas'], [els.status, filters.status_pedido || [], 'Todos']]
      .forEach(([select, options, first]) => {
        const current = select.value;
        select.innerHTML = `<option value="">${first}</option>${options.map((value) => `<option value="${safeText(value)}">${safeText(value)}</option>`).join('')}`;
        if (options.includes(current)) select.value = current;
      });
  };

  const renderTable = () => {
    if (!state.items.length) {
      els.table.innerHTML = '<div class="grid min-h-[30rem] place-items-center text-center"><div><span class="material-icons text-4xl text-base-content/25">inbox</span><p class="mt-2 text-sm text-base-content/60">Nenhum pedido encontrado.</p></div></div>';
      return;
    }
    els.table.innerHTML = `<table class="table table-sm table-pin-rows min-w-[90rem]">
      <thead><tr class="bg-base-200"><th class="sticky left-0 z-20 bg-base-200 w-12"><span class="sr-only">Ação</span></th><th>Data</th><th>VIN</th><th>Modelo</th><th>Part Number</th><th>Part Name</th><th class="text-right">Qtd.</th><th>Pedido</th><th>NF</th><th>Status</th><th>Chegada</th><th>Observações</th></tr></thead>
      <tbody>${state.items.map((item, index) => `<tr class="hover">
        <td class="sticky left-0 z-10 bg-base-100"><button type="button" class="btn btn-xs btn-ghost btn-square text-primary" data-edit-index="${index}" title="Atualizar pedido" aria-label="Atualizar pedido de ${safeText(item.part_number || '')}"><span class="material-icons text-base">edit</span></button></td>
        <td class="whitespace-nowrap">${safeText(item.data_solicitacao || '-')}</td><td class="whitespace-nowrap font-mono font-semibold">${safeText(item.vin_cbu || '-')}</td>
        <td class="whitespace-nowrap">${safeText(item.model_cbu || item.versao || '-')}</td><td class="whitespace-nowrap font-mono text-xs">${safeText(item.part_number || '-')}</td>
        <td class="max-w-[19rem] truncate" title="${safeText(item.part_name || '')}">${safeText(item.part_name || '-')}</td><td class="text-right font-bold">${safeText(item.quantidade || 0)}</td>
        <td class="whitespace-nowrap font-semibold">${safeText(item.pedido_no || '-')}</td><td class="whitespace-nowrap">${safeText(item.nota_fiscal || '-')}</td>
        <td><span class="badge ${statusClass(item.status_pedido)} whitespace-nowrap">${safeText(item.status_pedido || '-')}</span></td><td class="whitespace-nowrap">${safeText(item.data_chegada_pedido || '-')}</td>
        <td class="max-w-[18rem] truncate" title="${safeText(item.observacao || '')}">${safeText(item.observacao || '-')}</td>
      </tr>`).join('')}</tbody></table>`;
  };

  const updateMeta = () => {
    els.total.textContent = fmt(state.total);
    els.issued.textContent = fmt(state.summary.com_pedido);
    els.invoiced.textContent = fmt(state.summary.com_nf);
    els.received.textContent = fmt(state.summary.recebidos);
    [['fqe-order-issued', state.summary.com_pedido], ['fqe-order-invoiced', state.summary.com_nf], ['fqe-order-received', state.summary.recebidos]]
      .forEach(([id, value]) => {
        const percent = state.total ? Math.round((Number(value || 0) / state.total) * 100) : 0;
        const label = $(`${id}-pct`);
        const bar = $(`${id}-bar`);
        if (label) label.textContent = `${percent}%`;
        if (bar) bar.value = percent;
      });
    els.meta.textContent = `${fmt(state.total)} registros`;
    els.pageLabel.textContent = `Página ${state.page} / ${state.pages}`;
    els.prev.disabled = state.page <= 1;
    els.next.disabled = state.page >= state.pages;
  };

  const loadData = async () => {
    updateExportLink();
    els.table.innerHTML = '<div class="grid min-h-[30rem] place-items-center"><span class="loading loading-spinner loading-md text-primary"></span></div>';
    try {
      const response = await fetch(buildUrl(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar os pedidos.');
      state.items = Array.isArray(payload.items) ? payload.items : [];
      state.total = Number(payload.total || 0); state.page = Number(payload.page || 1); state.pages = Number(payload.pages || 1);
      state.summary = payload.summary || {};
      renderFilters(payload.filters || {}); renderTable(); updateMeta(); setFeedback('');
    } catch (error) {
      state.items = []; renderTable(); updateMeta(); setFeedback(error.message || 'Falha ao carregar os pedidos.', 'error');
    }
  };

  const setStatusOption = (value) => {
    const current = text(value) || 'Solicitado';
    if (![...els.editStatus.options].some((option) => option.value === current)) {
      els.editStatus.add(new Option(current, current));
    }
    els.editStatus.value = current;
  };

  const openEdit = (index) => {
    const item = state.items[Number(index)];
    if (!item) return;
    els.rowId.value = item._row_id;
    els.modalTitle.textContent = `${item.part_number || '-'} · ${item.part_name || 'Solicitação'}`;
    els.modalSubtitle.textContent = [item.vin_cbu, item.model_cbu || item.versao, item.data_solicitacao].filter(Boolean).join(' · ');
    els.number.value = text(item.pedido_no); els.invoice.value = text(item.nota_fiscal);
    els.arrival.value = toIsoDate(item.data_chegada_pedido); els.notes.value = text(item.observacao);
    setStatusOption(item.status_pedido);
    els.modal.showModal();
  };

  const saveOrder = async (event) => {
    event.preventDefault();
    const rowId = Number(els.rowId.value || 0);
    if (!rowId) return;
    els.save.disabled = true;
    els.save.innerHTML = '<span class="loading loading-spinner loading-sm"></span>Salvando';
    try {
      const url = root.dataset.updateUrl.replace(/0$/, String(rowId));
      const response = await fetch(url, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ pedido_no: els.number.value, nota_fiscal: els.invoice.value, data_chegada_pedido: els.arrival.value, status_pedido: els.editStatus.value, observacao: els.notes.value }),
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao atualizar o pedido.');
      els.modal.close(); await loadData();
      if (typeof window.showToast === 'function') window.showToast('success', payload.message || 'Pedido atualizado com sucesso.');
    } catch (error) {
      if (typeof window.showToast === 'function') window.showToast('error', error.message || 'Falha ao atualizar o pedido.', 6000);
      else setFeedback(error.message || 'Falha ao atualizar o pedido.', 'error');
    } finally {
      els.save.disabled = false;
      els.save.innerHTML = '<span class="material-icons text-base">save</span>Salvar alterações';
    }
  };

  els.table.addEventListener('click', (event) => { const button = event.target.closest('[data-edit-index]'); if (button) openEdit(button.dataset.editIndex); });
  els.form.addEventListener('submit', saveOrder);
  document.querySelector('[data-close-order-modal]')?.addEventListener('click', () => els.modal.close());
  els.search.addEventListener('input', () => { window.clearTimeout(state.timer); state.timer = window.setTimeout(() => { state.page = 1; loadData(); }, 250); });
  [els.dateStart, els.dateEnd, els.version, els.status].forEach((input) => input.addEventListener('change', () => { state.page = 1; loadData(); }));
  els.clear.addEventListener('click', () => { [els.search, els.dateStart, els.dateEnd, els.version, els.status].forEach((input) => { input.value = ''; }); state.page = 1; loadData(); });
  els.refresh.addEventListener('click', loadData);
  els.perPage.addEventListener('change', () => { state.perPage = Number(els.perPage.value || 25); state.page = 1; loadData(); });
  els.prev.addEventListener('click', () => { if (state.page > 1) { state.page -= 1; loadData(); } });
  els.next.addEventListener('click', () => { if (state.page < state.pages) { state.page += 1; loadData(); } });

  loadData();
})();
