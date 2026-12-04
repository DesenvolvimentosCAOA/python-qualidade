(() => {
  const stockRoot = document.getElementById('fqe-cbu-stock');
  const entryRoot = document.getElementById('fqe-cbu-entry');
  const exitRoot = document.getElementById('fqe-cbu-exit');
  if (!stockRoot && !entryRoot && !exitRoot) return;

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const formatNumber = (value) => Number(value || 0).toLocaleString('pt-BR');
  const itemLocations = (item) => Array.isArray(item?.enderecos) && item.enderecos.length
    ? item.enderecos
    : (Number(item?.qtd || 0) > 0 ? [{ endereco: item?.endereco || '', quantidade: item?.qtd || 0 }] : []);
  const renderAddresses = (item) => {
    const locations = itemLocations(item);
    if (!locations.length) return '<span class="text-base-content/45">-</span>';
    return `<div class="flex max-w-72 flex-wrap gap-1">${locations.map((location) => `<span class="badge badge-outline badge-sm gap-1 whitespace-nowrap"><i class="bi bi-geo-alt"></i>${escapeHtml(location.endereco || 'Sem endereço')}<strong>${formatNumber(location.quantidade)}</strong></span>`).join('')}</div>`;
  };
  const movementVisual = (movement) => {
    const type = String(movement?.tipo || '').toUpperCase();
    if (type === 'ENTRADA') return { icon: 'bi-box-arrow-in-down', surface: 'bg-success/15 text-success', badge: 'badge-success', sign: '+' };
    if (type === 'SAIDA') return { icon: 'bi-box-arrow-up', surface: 'bg-warning/15 text-warning-content', badge: 'badge-warning', sign: '-' };
    if (type === 'REENDERECAMENTO') return { icon: 'bi-pin-map', surface: 'bg-secondary/15 text-secondary', badge: 'badge-secondary', sign: '' };
    return { icon: 'bi-arrow-left-right', surface: 'bg-info/15 text-info', badge: 'badge-info', sign: '' };
  };
  const movementRoute = (movement) => {
    if (!movement?.endereco_origem && !movement?.endereco_destino) return '';
    return `<p class="mt-2 flex flex-wrap items-center gap-2 text-sm"><span class="badge badge-ghost">${escapeHtml(movement.endereco_origem || 'Sem endereço')}</span><i class="bi bi-arrow-right text-primary"></i><span class="badge badge-outline">${escapeHtml(movement.endereco_destino || movement.endereco || '-')}</span></p>`;
  };

  const fetchJson = async (url, options = {}) => {
    const response = await fetch(url, {
      credentials: 'same-origin',
      ...options,
      headers: { Accept: 'application/json', ...(options.headers || {}) },
    });
    const payload = await response.json().catch(() => ({ ok: false, error: 'Resposta inválida do servidor.' }));
    if (!response.ok || !payload.ok) throw new Error(payload.error || `Erro HTTP ${response.status}`);
    return payload;
  };

  const setFeedback = (element, message = '', type = 'info') => {
    if (!element) return;
    element.className = message ? `alert alert-${type}` : 'alert hidden';
    element.innerHTML = message
      ? `<i class="bi ${type === 'error' ? 'bi-exclamation-triangle' : type === 'success' ? 'bi-check-circle' : 'bi-info-circle'}"></i><span>${escapeHtml(message)}</span>`
      : '';
  };

  const setBusy = (button, busy, label = 'Processando') => {
    if (!button) return;
    if (!button.dataset.originalHtml) button.dataset.originalHtml = button.innerHTML;
    button.disabled = busy;
    button.innerHTML = busy
      ? `<span class="loading loading-spinner loading-xs"></span>${escapeHtml(label)}`
      : button.dataset.originalHtml;
  };

  const fillSelect = (select, values, placeholder, selected = '') => {
    if (!select) return;
    select.innerHTML = `<option value="">${escapeHtml(placeholder)}</option>` + (values || []).map((value) => {
      const text = String(value ?? '');
      return `<option value="${escapeHtml(text)}" ${text === selected ? 'selected' : ''}>${escapeHtml(text)}</option>`;
    }).join('');
  };

  const initStock = () => {
    if (!stockRoot) return;
    const state = { page: 1, pages: 1, timer: null, loading: false };
    const els = {
      refresh: document.getElementById('cbu-stock-refresh'), feedback: document.getElementById('cbu-stock-feedback'),
      search: document.getElementById('cbu-stock-search'), status: document.getElementById('cbu-stock-status'),
      car: document.getElementById('cbu-stock-car'), model: document.getElementById('cbu-stock-model'),
      size: document.getElementById('cbu-stock-size'), clear: document.getElementById('cbu-stock-clear'),
      body: document.getElementById('cbu-stock-body'), loading: document.getElementById('cbu-stock-loading'),
      meta: document.getElementById('cbu-stock-meta'), pageInfo: document.getElementById('cbu-stock-page-info'),
      pageLabel: document.getElementById('cbu-stock-page'), prev: document.getElementById('cbu-stock-prev'), next: document.getElementById('cbu-stock-next'),
      historyModal: document.getElementById('cbu-stock-history-modal'), historyTitle: document.getElementById('cbu-history-title'),
      historySubtitle: document.getElementById('cbu-history-subtitle'), historyContent: document.getElementById('cbu-history-content'),
    };

    const buildUrl = () => {
      const url = new URL(stockRoot.dataset.url, window.location.origin);
      url.searchParams.set('page', state.page); url.searchParams.set('per_page', els.size.value || '25');
      if (els.search.value.trim()) url.searchParams.set('q', els.search.value.trim());
      if (els.status.value) url.searchParams.set('status', els.status.value);
      if (els.car.value) url.searchParams.set('carro', els.car.value);
      if (els.model.value) url.searchParams.set('modelo', els.model.value);
      return url;
    };

    const renderRows = (items) => {
      if (!items.length) {
        els.body.innerHTML = '<tr><td colspan="11"><div class="grid min-h-64 place-items-center text-center text-base-content/55"><div><i class="bi bi-inbox text-4xl"></i><p class="mt-2 font-semibold">Nenhum item encontrado.</p></div></div></td></tr>';
        return;
      }
      els.body.innerHTML = items.map((item) => {
        const available = Number(item.qtd || 0) > 0;
        return `<tr><td><button type="button" class="btn btn-ghost btn-sm btn-square tooltip tooltip-right" data-history-id="${escapeHtml(item.id_cbu)}" data-tip="Ver histórico"><i class="bi bi-clock-history"></i></button></td><td><span class="badge badge-primary badge-outline font-mono font-bold">${escapeHtml(item.id_cbu)}</span></td><td>${escapeHtml(item.carro || '-')}</td><td>${escapeHtml(item.modelo || '-')}</td><td class="font-mono font-semibold">${escapeHtml(item.part_number || '-')}</td><td><div class="max-w-72 truncate" title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || '-')}</div></td><td class="text-center"><span class="badge ${available ? 'badge-success' : 'badge-ghost'} font-bold">${formatNumber(item.qtd)}</span></td><td class="whitespace-nowrap">${escapeHtml(item.data_entrada || '-')}</td><td>${renderAddresses(item)}</td><td><span class="badge badge-sm ${available ? 'badge-success badge-outline' : 'badge-ghost'}">${escapeHtml(item.status)}</span></td><td><div class="max-w-64 truncate" title="${escapeHtml(item.observacao || '')}">${escapeHtml(item.observacao || '-')}</div></td></tr>`;
      }).join('');
    };

    const load = async () => {
      if (state.loading) return;
      state.loading = true; els.loading.classList.remove('hidden'); els.loading.classList.add('grid'); setFeedback(els.feedback);
      try {
        const payload = await fetchJson(buildUrl());
        state.page = Number(payload.page || 1); state.pages = Number(payload.pages || 1);
        renderRows(payload.items || []);
        els.meta.textContent = `${formatNumber(payload.total)} registro(s) filtrado(s)`;
        els.pageInfo.textContent = `Página ${state.page} de ${state.pages}`; els.pageLabel.textContent = `${state.page} / ${state.pages}`;
        els.prev.disabled = state.page <= 1; els.next.disabled = state.page >= state.pages;
        fillSelect(els.car, payload.filters?.carros, 'Todos', els.car.value);
        fillSelect(els.model, payload.filters?.modelos, 'Todos', els.model.value);
      } catch (error) { renderRows([]); setFeedback(els.feedback, error.message, 'error'); }
      finally { state.loading = false; els.loading.classList.add('hidden'); els.loading.classList.remove('grid'); }
    };

    const openHistory = async (idCbu) => {
      els.historyTitle.textContent = idCbu; els.historySubtitle.textContent = 'Carregando movimentações...';
      els.historyContent.innerHTML = '<div class="grid min-h-48 place-items-center"><span class="loading loading-spinner loading-md text-primary"></span></div>';
      els.historyModal.showModal();
      try {
        const payload = await fetchJson(stockRoot.dataset.historyUrl.replace('__ID__', encodeURIComponent(idCbu)));
        els.historySubtitle.textContent = `${payload.item?.part_number || ''} · Saldo atual: ${formatNumber(payload.item?.qtd)}`;
        els.historyContent.innerHTML = (payload.movimentacoes || []).map((movement) => {
          const visual = movementVisual(movement);
          return `<article class="mb-2 grid grid-cols-[2.5rem_minmax(0,1fr)] gap-3 rounded-lg border border-base-300 p-3"><span class="grid h-9 w-9 place-items-center rounded-lg ${visual.surface}"><i class="bi ${visual.icon}"></i></span><div><div class="flex flex-wrap justify-between gap-2"><p class="font-bold">${escapeHtml(movement.tipo)}${movement.motivo ? ` · ${escapeHtml(movement.motivo)}` : ''}</p><span class="badge badge-sm ${visual.badge}">${visual.sign}${formatNumber(movement.quantidade)}</span></div><p class="mt-1 text-sm text-base-content/60">${escapeHtml(movement.data_movimentacao || '-')} · ${escapeHtml(movement.usuario || '-')}</p>${movementRoute(movement)}${movement.observacao ? `<p class="mt-2 text-sm">${escapeHtml(movement.observacao)}</p>` : ''}</div></article>`;
        }).join('') || '<div class="alert"><i class="bi bi-info-circle"></i><span>Nenhuma movimentação encontrada.</span></div>';
      } catch (error) { els.historySubtitle.textContent = ''; els.historyContent.innerHTML = `<div class="alert alert-error">${escapeHtml(error.message)}</div>`; }
    };

    els.body.addEventListener('click', (event) => { const button = event.target.closest('[data-history-id]'); if (button) openHistory(button.dataset.historyId); });
    els.refresh.addEventListener('click', () => { state.page = 1; load(); });
    [els.status, els.car, els.model, els.size].forEach((element) => element.addEventListener('change', () => { state.page = 1; load(); }));
    els.search.addEventListener('input', () => { clearTimeout(state.timer); state.timer = setTimeout(() => { state.page = 1; load(); }, 300); });
    els.clear.addEventListener('click', () => { els.search.value = ''; els.status.value = ''; els.car.value = ''; els.model.value = ''; state.page = 1; load(); });
    els.prev.addEventListener('click', () => { if (state.page > 1) { state.page -= 1; load(); } });
    els.next.addEventListener('click', () => { if (state.page < state.pages) { state.page += 1; load(); } });
    load();
  };

  const initEntry = () => {
    if (!entryRoot) return;
    const state = { screen: 'vehicle', car: null, model: null, part: null, parts: [], partPage: 1, partSize: 18, query: '' };
    const els = {
      screens: [...document.querySelectorAll('[data-entry-screen]')], steps: [...document.querySelectorAll('[data-entry-step]')],
      feedback: document.getElementById('cbu-entry-feedback'), vehicleGrid: document.getElementById('cbu-entry-vehicle-grid'),
      modelGrid: document.getElementById('cbu-entry-model-grid'), partGrid: document.getElementById('cbu-entry-part-grid'),
      partSearch: document.getElementById('cbu-entry-part-search'), partMeta: document.getElementById('cbu-entry-part-meta'),
      partPrev: document.getElementById('cbu-entry-part-prev'), partNext: document.getElementById('cbu-entry-part-next'), partPage: document.getElementById('cbu-entry-part-page'),
      stepCar: document.getElementById('cbu-entry-step-car'), stepModel: document.getElementById('cbu-entry-step-model'), stepPart: document.getElementById('cbu-entry-step-part'),
      form: document.getElementById('cbu-entry-form'), qty: document.getElementById('cbu-entry-qty'), address: document.getElementById('cbu-entry-address'), notes: document.getElementById('cbu-entry-notes'),
      reset: document.getElementById('cbu-entry-reset'), save: document.getElementById('cbu-entry-save'), summaryImage: document.getElementById('cbu-entry-summary-image'),
      previewPn: document.getElementById('cbu-entry-preview-pn'), previewName: document.getElementById('cbu-entry-preview-name'), previewCar: document.getElementById('cbu-entry-preview-car'), previewModel: document.getElementById('cbu-entry-preview-model'),
      successModal: document.getElementById('cbu-entry-success-modal'), successId: document.getElementById('cbu-entry-success-id'), successText: document.getElementById('cbu-entry-success-text'),
    };

    const setScreen = (screen) => {
      state.screen = screen; setFeedback(els.feedback);
      els.screens.forEach((element) => element.classList.toggle('hidden', element.dataset.entryScreen !== screen));
      els.steps.forEach((element) => {
        const active = element.dataset.entryStep === screen;
        element.classList.toggle('border-primary', active); element.classList.toggle('bg-primary/5', active); element.classList.toggle('bg-base-100', !active);
      });
    };
    const catalog = async (params = {}) => {
      const url = new URL(entryRoot.dataset.catalogUrl, window.location.origin);
      Object.entries(params).forEach(([key, value]) => { if (value) url.searchParams.set(key, value); });
      return fetchJson(url);
    };
    const vehicleCard = (vehicle, action, model = false) => `<button type="button" class="group overflow-hidden rounded-lg border border-base-300 bg-base-100 text-left shadow-sm transition hover:border-primary hover:shadow-md" ${action}><span class="block aspect-[16/9] bg-base-200"><img src="${escapeHtml(vehicle.imagem)}" alt="${escapeHtml(vehicle.nome)}" class="h-full w-full object-contain p-4" loading="lazy"></span><span class="flex items-center justify-between gap-3 border-t border-base-300 p-4"><span><strong class="block text-lg">${escapeHtml(vehicle.nome)}</strong>${model ? `<small class="mt-1 block text-base-content/55">${escapeHtml(state.car?.nome || '')}</small>` : '<small class="mt-1 block text-base-content/55">Selecionar veículo</small>'}</span><i class="bi bi-arrow-right text-primary transition group-hover:translate-x-1"></i></span></button>`;

    const selectCar = async (name, image) => {
      state.car = { nome: name, imagem: image }; state.model = null; state.part = null;
      els.stepCar.textContent = name; els.stepModel.textContent = 'Selecionar'; els.stepPart.textContent = 'Aguardando';
      els.modelGrid.innerHTML = '<div class="col-span-full grid min-h-72 place-items-center"><span class="loading loading-spinner loading-md text-primary"></span></div>'; setScreen('model');
      try { const payload = await catalog({ carro: name }); els.modelGrid.innerHTML = (payload.modelos || []).map((item) => vehicleCard(item, `data-entry-model="${escapeHtml(item.nome)}" data-entry-image="${escapeHtml(item.imagem)}"`, true)).join('') || '<div class="alert">Nenhum modelo encontrado.</div>'; }
      catch (error) { setFeedback(els.feedback, error.message, 'error'); }
    };
    const selectModel = async (name, image) => {
      state.model = { nome: name, imagem: image }; state.part = null; state.partPage = 1; state.query = '';
      els.partSearch.value = ''; els.stepModel.textContent = name; els.stepPart.textContent = 'Selecionar';
      els.partGrid.innerHTML = '<div class="col-span-full grid min-h-72 place-items-center"><span class="loading loading-spinner loading-md text-primary"></span></div>'; setScreen('part');
      try { const payload = await catalog({ carro: state.car.nome, modelo: name }); state.parts = payload.pecas || []; renderParts(); }
      catch (error) { state.parts = []; renderParts(); setFeedback(els.feedback, error.message, 'error'); }
    };
    const filteredParts = () => {
      const query = state.query.toLowerCase();
      return state.parts.filter((part) => !query || [part.part_number, part.part_name, part.part_name_eng].some((value) => String(value || '').toLowerCase().includes(query)));
    };
    const renderParts = () => {
      const filtered = filteredParts(); const pages = Math.max(Math.ceil(filtered.length / state.partSize), 1); state.partPage = Math.min(state.partPage, pages);
      const visible = filtered.slice((state.partPage - 1) * state.partSize, state.partPage * state.partSize);
      els.partGrid.innerHTML = visible.map((part, index) => `<button type="button" data-entry-part-index="${(state.partPage - 1) * state.partSize + index}" class="group grid min-h-32 grid-cols-[4rem_minmax(0,1fr)] overflow-hidden rounded-lg border border-base-300 bg-base-100 text-left transition hover:border-primary hover:shadow-md"><span class="grid h-full place-items-center border-r border-base-300 bg-base-200/60 text-primary"><i class="bi bi-gear-wide-connected text-3xl"></i></span><span class="p-4"><strong class="font-mono text-primary">${escapeHtml(part.part_number)}</strong><span class="mt-2 block line-clamp-2 font-semibold">${escapeHtml(part.part_name || part.part_name_eng || '-')}</span>${part.part_name_eng ? `<small class="mt-2 block truncate text-base-content/50">${escapeHtml(part.part_name_eng)}</small>` : ''}</span></button>`).join('') || '<div class="col-span-full grid min-h-64 place-items-center text-center text-base-content/55"><div><i class="bi bi-search text-4xl"></i><p class="mt-2 font-semibold">Nenhuma peça encontrada.</p></div></div>';
      els.partMeta.textContent = `${formatNumber(filtered.length)} peça(s)`; els.partPage.textContent = `${state.partPage} / ${pages}`; els.partPrev.disabled = state.partPage <= 1; els.partNext.disabled = state.partPage >= pages;
    };
    const selectPart = (index) => {
      const part = filteredParts()[Number(index)]; if (!part) return;
      state.part = part; els.stepPart.textContent = part.part_number; els.form.reset(); els.qty.value = '1';
      els.summaryImage.src = state.model.imagem; els.previewPn.textContent = part.part_number; els.previewName.textContent = part.part_name || part.part_name_eng || '-'; els.previewCar.textContent = state.car.nome; els.previewModel.textContent = state.model.nome; setScreen('form');
    };
    const resetFlow = () => { state.car = null; state.model = null; state.part = null; state.parts = []; state.query = ''; state.partPage = 1; els.stepCar.textContent = 'Selecionar'; els.stepModel.textContent = 'Aguardando'; els.stepPart.textContent = 'Aguardando'; els.form.reset(); setScreen('vehicle'); };

    els.vehicleGrid.addEventListener('click', (event) => { const button = event.target.closest('[data-entry-car]'); if (button) selectCar(button.dataset.entryCar, button.dataset.entryImage); });
    els.modelGrid.addEventListener('click', (event) => { const button = event.target.closest('[data-entry-model]'); if (button) selectModel(button.dataset.entryModel, button.dataset.entryImage); });
    els.partGrid.addEventListener('click', (event) => { const button = event.target.closest('[data-entry-part-index]'); if (button) selectPart(button.dataset.entryPartIndex); });
    document.querySelectorAll('[data-entry-back]').forEach((button) => button.addEventListener('click', () => setScreen(button.dataset.entryBack)));
    els.partSearch.addEventListener('input', () => { state.query = els.partSearch.value.trim(); state.partPage = 1; renderParts(); });
    els.partPrev.addEventListener('click', () => { if (state.partPage > 1) { state.partPage -= 1; renderParts(); } });
    els.partNext.addEventListener('click', () => { state.partPage += 1; renderParts(); });
    els.address.addEventListener('input', () => { els.address.value = els.address.value.toUpperCase(); }); els.reset.addEventListener('click', resetFlow);
    els.form.addEventListener('submit', async (event) => {
      event.preventDefault(); if (!state.car || !state.model || !state.part) return;
      setBusy(els.save, true, 'Registrando');
      try {
        const payload = await fetchJson(entryRoot.dataset.saveUrl, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ carro: state.car.nome, modelo: state.model.nome, part_number: state.part.part_number, quantidade: Number(els.qty.value || 0), endereco: els.address.value.trim(), observacao: els.notes.value.trim() }) });
        els.successId.textContent = payload.id_cbu; els.successText.textContent = `${payload.item.part_number} · ${payload.item.part_name} · ${formatNumber(payload.item.qtd)} peça(s)`; resetFlow(); els.successModal.showModal();
      } catch (error) { setFeedback(els.feedback, error.message, 'error'); }
      finally { setBusy(els.save, false); }
    });
    catalog().then((payload) => { els.vehicleGrid.innerHTML = (payload.veiculos || []).map((vehicle) => vehicleCard(vehicle, `data-entry-car="${escapeHtml(vehicle.nome)}" data-entry-image="${escapeHtml(vehicle.imagem)}"`)).join('') || '<div class="alert">Nenhum veículo encontrado no JOB.</div>'; }).catch((error) => setFeedback(els.feedback, error.message, 'error'));
  };

  const initExit = () => {
    if (!exitRoot) return;
    const state = { screen: 'home', page: 1, pages: 1, items: [], selected: new Map(), timer: null, historyPage: 1, historyPages: 1, historyTimer: null };
    const els = {
      screens: [...document.querySelectorAll('[data-exit-screen]')], feedback: document.getElementById('cbu-exit-feedback'),
      search: document.getElementById('cbu-exit-search'), refresh: document.getElementById('cbu-exit-refresh'), body: document.getElementById('cbu-exit-body'), loading: document.getElementById('cbu-exit-loading'), meta: document.getElementById('cbu-exit-meta'), page: document.getElementById('cbu-exit-page'), prev: document.getElementById('cbu-exit-prev'), next: document.getElementById('cbu-exit-next'), selectAll: document.getElementById('cbu-exit-select-all'), selectedCount: document.getElementById('cbu-exit-selected-count'), continue: document.getElementById('cbu-exit-continue'),
      form: document.getElementById('cbu-exit-form'), selectedItems: document.getElementById('cbu-exit-selected-items'), notes: document.getElementById('cbu-exit-notes'), save: document.getElementById('cbu-exit-save'),
      historySearch: document.getElementById('cbu-history-search'), historyType: document.getElementById('cbu-history-type'), historyReason: document.getElementById('cbu-history-reason'), historyClear: document.getElementById('cbu-history-clear'), historyBody: document.getElementById('cbu-history-body'), historyLoading: document.getElementById('cbu-history-loading'), historyMeta: document.getElementById('cbu-history-meta'), historyPage: document.getElementById('cbu-history-page'), historyPrev: document.getElementById('cbu-history-prev'), historyNext: document.getElementById('cbu-history-next'),
    };
    const setScreen = (screen) => { state.screen = screen; setFeedback(els.feedback); els.screens.forEach((element) => element.classList.toggle('hidden', element.dataset.exitScreen !== screen)); if (screen === 'selection') loadStock(); if (screen === 'history') loadHistory(); };
    const stockUrl = (all = false) => { const url = new URL(exitRoot.dataset.stockUrl, window.location.origin); url.searchParams.set('only_available', '1'); url.searchParams.set('page', state.page); url.searchParams.set('per_page', '25'); if (all) url.searchParams.set('all', '1'); if (els.search.value.trim()) url.searchParams.set('q', els.search.value.trim()); return url; };
    const updateSelection = () => { els.selectedCount.textContent = `${formatNumber(state.selected.size)} selecionado(s)`; els.continue.disabled = state.selected.size === 0; if (els.selectAll) { const allVisible = state.items.length > 0 && state.items.every((item) => state.selected.has(item.id_cbu)); els.selectAll.checked = allVisible; els.selectAll.indeterminate = !allVisible && state.items.some((item) => state.selected.has(item.id_cbu)); } };
    const renderStock = () => {
      els.body.innerHTML = state.items.map((item) => `<tr><td><input type="checkbox" class="checkbox checkbox-sm" data-exit-check="${escapeHtml(item.id_cbu)}" ${state.selected.has(item.id_cbu) ? 'checked' : ''}></td><td><span class="badge badge-primary badge-outline font-mono">${escapeHtml(item.id_cbu)}</span></td><td class="font-mono font-semibold">${escapeHtml(item.part_number)}</td><td><div class="max-w-72 truncate" title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || '-')}</div></td><td>${escapeHtml(item.carro || '-')}<br><span class="text-xs text-base-content/55">${escapeHtml(item.modelo || '-')}</span></td><td class="text-center"><span class="badge badge-success font-bold">${formatNumber(item.qtd)}</span></td><td>${renderAddresses(item)}</td></tr>`).join('') || '<tr><td colspan="7"><div class="grid min-h-72 place-items-center text-base-content/55">Nenhum ID disponível.</div></td></tr>'; updateSelection();
    };
    const loadStock = async () => { els.loading.classList.remove('hidden'); els.loading.classList.add('grid'); try { const payload = await fetchJson(stockUrl()); state.items = payload.items || []; state.page = Number(payload.page || 1); state.pages = Number(payload.pages || 1); els.meta.textContent = `${formatNumber(payload.total)} ID(s) disponível(is)`; els.page.textContent = `${state.page} / ${state.pages}`; els.prev.disabled = state.page <= 1; els.next.disabled = state.page >= state.pages; renderStock(); } catch (error) { setFeedback(els.feedback, error.message, 'error'); } finally { els.loading.classList.add('hidden'); els.loading.classList.remove('grid'); } };
    const renderSelected = () => { els.selectedItems.innerHTML = [...state.selected.values()].map((item) => `<div class="grid grid-cols-1 gap-3 p-4 md:grid-cols-[minmax(0,1fr)_10rem] md:items-center"><div><div class="flex flex-wrap gap-2"><span class="badge badge-primary badge-outline font-mono">${escapeHtml(item.id_cbu)}</span><span class="font-mono font-semibold">${escapeHtml(item.part_number)}</span></div><p class="mt-2 font-semibold">${escapeHtml(item.part_name || '-')}</p><p class="mt-1 text-xs text-base-content/55">${escapeHtml(item.carro || '-')} · ${escapeHtml(item.modelo || '-')} · Saldo ${formatNumber(item.qtd)}</p></div><label class="form-control"><span class="label-text mb-1 text-xs font-semibold">Quantidade</span><input type="number" min="1" max="${Number(item.qtd)}" value="${Number(item.qtd)}" class="input input-bordered input-sm" data-exit-quantity="${escapeHtml(item.id_cbu)}"></label></div>`).join(''); };
    const historyUrl = () => { const url = new URL(exitRoot.dataset.historyUrl, window.location.origin); url.searchParams.set('page', state.historyPage); url.searchParams.set('per_page', '25'); if (els.historySearch.value.trim()) url.searchParams.set('q', els.historySearch.value.trim()); if (els.historyType.value) url.searchParams.set('tipo', els.historyType.value); if (els.historyReason.value) url.searchParams.set('motivo', els.historyReason.value); return url; };
    const loadHistory = async () => { els.historyLoading.classList.remove('hidden'); els.historyLoading.classList.add('grid'); try { const payload = await fetchJson(historyUrl()); state.historyPage = Number(payload.page || 1); state.historyPages = Number(payload.pages || 1); els.historyBody.innerHTML = (payload.items || []).map((item) => { const visual = movementVisual(item); const address = item.endereco_origem || item.endereco_destino ? `${item.endereco_origem || 'Sem endereço'} → ${item.endereco_destino || item.endereco || '-'}` : item.endereco || '-'; return `<tr><td class="whitespace-nowrap">${escapeHtml(item.data_movimentacao || '-')}</td><td><span class="badge badge-sm ${visual.badge}">${escapeHtml(item.tipo)}</span></td><td>${escapeHtml(item.motivo || '-')}</td><td><span class="font-mono font-semibold">${escapeHtml(item.id_cbu)}</span></td><td class="font-mono">${escapeHtml(item.part_number || '-')}</td><td><div class="max-w-64 truncate">${escapeHtml(item.part_name || '-')}</div></td><td>${escapeHtml(item.carro || '-')}<br><span class="text-xs text-base-content/55">${escapeHtml(item.modelo || '-')}</span></td><td class="text-center font-bold">${visual.sign}${formatNumber(item.quantidade)}</td><td><div class="max-w-72" title="${escapeHtml(address)}">${escapeHtml(address)}</div></td><td>${escapeHtml(item.usuario || '-')}</td><td><div class="max-w-64 truncate" title="${escapeHtml(item.observacao || '')}">${escapeHtml(item.observacao || '-')}</div></td></tr>`; }).join('') || '<tr><td colspan="11"><div class="grid min-h-72 place-items-center text-base-content/55">Nenhuma movimentação encontrada.</div></td></tr>'; els.historyMeta.textContent = `${formatNumber(payload.total)} movimentação(ões)`; els.historyPage.textContent = `${state.historyPage} / ${state.historyPages}`; els.historyPrev.disabled = state.historyPage <= 1; els.historyNext.disabled = state.historyPage >= state.historyPages; } catch (error) { setFeedback(els.feedback, error.message, 'error'); } finally { els.historyLoading.classList.add('hidden'); els.historyLoading.classList.remove('grid'); } };

    document.querySelectorAll('[data-exit-action]').forEach((button) => button.addEventListener('click', () => setScreen(button.dataset.exitAction)));
    document.querySelectorAll('[data-exit-back]').forEach((button) => button.addEventListener('click', () => setScreen(button.dataset.exitBack)));
    els.body.addEventListener('change', (event) => { const checkbox = event.target.closest('[data-exit-check]'); if (!checkbox) return; const item = state.items.find((candidate) => candidate.id_cbu === checkbox.dataset.exitCheck); if (!item) return; if (checkbox.checked) state.selected.set(item.id_cbu, item); else state.selected.delete(item.id_cbu); updateSelection(); });
    els.selectAll.addEventListener('change', async () => { if (!els.selectAll.checked) { state.selected.clear(); renderStock(); return; } setBusy(els.continue, true, 'Selecionando'); try { const payload = await fetchJson(stockUrl(true)); (payload.items || []).forEach((item) => state.selected.set(item.id_cbu, item)); renderStock(); } catch (error) { setFeedback(els.feedback, error.message, 'error'); } finally { setBusy(els.continue, false); updateSelection(); } });
    els.continue.addEventListener('click', () => { if (!state.selected.size) return; renderSelected(); setScreen('form'); });
    els.refresh.addEventListener('click', () => { state.page = 1; loadStock(); }); els.search.addEventListener('input', () => { clearTimeout(state.timer); state.timer = setTimeout(() => { state.page = 1; loadStock(); }, 300); }); els.prev.addEventListener('click', () => { if (state.page > 1) { state.page -= 1; loadStock(); } }); els.next.addEventListener('click', () => { if (state.page < state.pages) { state.page += 1; loadStock(); } });
    [els.historyType, els.historyReason].forEach((element) => element.addEventListener('change', () => { state.historyPage = 1; loadHistory(); })); els.historySearch.addEventListener('input', () => { clearTimeout(state.historyTimer); state.historyTimer = setTimeout(() => { state.historyPage = 1; loadHistory(); }, 300); }); els.historyClear.addEventListener('click', () => { els.historySearch.value = ''; els.historyType.value = ''; els.historyReason.value = ''; state.historyPage = 1; loadHistory(); }); els.historyPrev.addEventListener('click', () => { if (state.historyPage > 1) { state.historyPage -= 1; loadHistory(); } }); els.historyNext.addEventListener('click', () => { if (state.historyPage < state.historyPages) { state.historyPage += 1; loadHistory(); } });
    els.form.addEventListener('submit', async (event) => { event.preventDefault(); const reason = document.querySelector('[name="cbu-exit-reason"]:checked')?.value || ''; const items = [...document.querySelectorAll('[data-exit-quantity]')].map((input) => ({ id_cbu: input.dataset.exitQuantity, quantidade: Number(input.value || 0) })); if (!reason) { setFeedback(els.feedback, 'Selecione o motivo da saída.', 'error'); return; } if (items.some((item) => item.quantidade <= 0 || item.quantidade > Number(state.selected.get(item.id_cbu)?.qtd || 0))) { setFeedback(els.feedback, 'Revise as quantidades selecionadas.', 'error'); return; } if (!window.confirm(`Confirmar a saída de ${items.length} ID(s) por ${reason}?`)) return; setBusy(els.save, true, 'Registrando'); try { const payload = await fetchJson(exitRoot.dataset.saveUrl, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ itens: items, motivo: reason, observacao: els.notes.value.trim() }) }); state.selected.clear(); document.querySelectorAll('[name="cbu-exit-reason"]').forEach((radio) => { radio.checked = false; }); els.notes.value = ''; setScreen('home'); setFeedback(els.feedback, `${payload.message} Quantidade total: ${formatNumber(payload.quantidade)}.`, 'success'); } catch (error) { setFeedback(els.feedback, error.message, 'error'); } finally { setBusy(els.save, false); } });
    setScreen('home');
  };

  initStock(); initEntry(); initExit();
})();
