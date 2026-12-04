(() => {
  const root = document.getElementById('route-root');
  if (!root) return;

  const STEPS = ['model', 'version', 'part', 'details'];
  const STEP_TITLES = {
    model: 'Selecione o modelo',
    version: 'Selecione a versão',
    part: 'Selecione o Part Number',
    details: 'Descrição e prédio',
  };
  const STEP_LABELS = { model: 'Modelo', version: 'Versão', part: 'Part Number', details: 'Detalhes' };
  const state = {
    view: 'menu', step: 'model', routes: [], models: [], parts: [], partsTable: '',
    model: null, version: null, part: null, loading: false, partsRequest: 0,
    permissions: { can_manage: false, is_admin: false },
  };
  const byId = (id) => document.getElementById(id);
  const els = {
    refresh: byId('route-refresh'), menuCount: byId('route-menu-count'), loading: byId('route-loading'), content: byId('route-content'),
    error: byId('route-error'), errorText: byId('route-error-text'), retry: byId('route-retry'),
    search: byId('route-search'), predioFilter: byId('route-predio-filter'), body: byId('route-body'), empty: byId('route-empty'), count: byId('route-count'),
    stepTitle: byId('route-step-title'), summary: byId('route-summary-items'), modelGrid: byId('route-model-grid'), versionGrid: byId('route-version-grid'),
    partSearch: byId('route-part-search'), partBody: byId('route-part-body'), partState: byId('route-part-state'), partMeta: byId('route-part-meta'),
    createForm: byId('route-create-form'), description: byId('route-description'), predio: byId('route-predio'), createSubmit: byId('route-create-submit'),
    back: byId('route-back'), backLabel: byId('route-back-label'), cancel: byId('route-cancel'),
    editModal: byId('route-edit-modal'), editForm: byId('route-edit-form'), editId: byId('route-edit-id'), editTitle: byId('route-edit-title'),
    editContext: byId('route-edit-context'), editPredio: byId('route-edit-predio'), editDescription: byId('route-edit-description'),
    editSubmit: byId('route-edit-submit'), editClose: byId('route-edit-close'), editCancel: byId('route-edit-cancel'),
    archiveFilter: byId('route-archive-filter'), menuCreate: byId('route-menu-create'),
  };
  let carImages = {};
  try { carImages = JSON.parse(root.dataset.carImages || '{}'); } catch (_error) { carImages = {}; }

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const normalize = (value) => String(value || '').trim().toLocaleUpperCase('pt-BR');
  const toast = (kind, message) => {
    if (typeof window.showToast === 'function') window.showToast(kind, message, kind === 'error' ? 6000 : 3500);
  };

  async function requestJson(url, options = {}) {
    const response = await fetch(url, { ...options, headers: { Accept: 'application/json', ...(options.headers || {}) } });
    const isJson = (response.headers.get('content-type') || '').includes('application/json');
    const data = isJson ? await response.json().catch(() => ({})) : {};
    if (!isJson) {
      throw new Error(response.status === 403
        ? 'Você não possui permissão para esta operação.'
        : 'Resposta inesperada do servidor. Recarregue a página e tente novamente.');
    }
    if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível concluir a operação.');
    return data;
  }

  function busyButton(button, label) {
    const original = button.innerHTML;
    button.disabled = true;
    button.innerHTML = `<span class="loading loading-spinner loading-xs"></span>${escapeHtml(label)}`;
    return () => { button.disabled = false; button.innerHTML = original; };
  }

  // ----- Lista de rotas -----

  function filteredRoutes() {
    const query = normalize(els.search.value);
    const predio = els.predioFilter.value;
    const archive = els.archiveFilter.value;
    return state.routes.filter((item) => {
      const matchesQuery = !query || normalize([
        item.id_rota, item.modelo, item.part_number, item.part_name, item.descricao, item.predio,
      ].join(' ')).includes(query);
      const matchesArchive = archive === 'todas' || (archive === 'arquivadas') === Boolean(item.arquivada);
      return matchesQuery && matchesArchive && (!predio || item.predio === predio);
    });
  }

  function routeActions(item) {
    if (!state.permissions.can_manage) return '<span class="text-xs text-base-content/40">-</span>';
    const id = escapeHtml(item.id_rota);
    const archiveButton = item.arquivada
      ? `<button type="button" class="btn btn-ghost btn-sm btn-square" data-archive-route="${id}" data-archive="0" title="Restaurar rota" aria-label="Restaurar rota ${id}"><span class="material-icons text-base">unarchive</span></button>`
      : `<button type="button" class="btn btn-ghost btn-sm btn-square" data-archive-route="${id}" data-archive="1" title="Arquivar rota" aria-label="Arquivar rota ${id}"><span class="material-icons text-base">archive</span></button>`;
    return `<span class="inline-flex gap-1">
      <button type="button" class="btn btn-ghost btn-sm btn-square" data-edit-route="${id}" title="Configurar rota" aria-label="Configurar rota ${id}"><span class="material-icons text-base">edit</span></button>
      ${archiveButton}
      <button type="button" class="btn btn-ghost btn-sm btn-square text-error" data-delete-route="${id}" title="Excluir rota" aria-label="Excluir rota ${id}"><span class="material-icons text-base">delete</span></button>
    </span>`;
  }

  function renderRoutes(highlightId = '') {
    const items = filteredRoutes();
    els.body.innerHTML = items.map((item) => `
      <tr class="${item.id_rota === highlightId ? 'bg-primary/10' : ''} ${item.arquivada ? 'opacity-70' : ''}">
        <td class="whitespace-nowrap"><strong class="font-mono text-primary">${escapeHtml(item.id_rota)}</strong>
          ${item.arquivada ? `<span class="mt-1 block"><span class="badge badge-ghost badge-sm" title="Arquivada em ${escapeHtml(item.arquivada_em_display || '-')} por ${escapeHtml(item.arquivada_por || '-')}">Arquivada</span></span>` : ''}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.modelo || '-')}</td>
        <td class="font-mono text-xs font-bold">${escapeHtml(item.part_number || '-')}</td>
        <td class="min-w-[14rem]">${escapeHtml(item.part_name || '-')}</td>
        <td class="route-description">${escapeHtml(item.descricao || '-')}</td>
        <td><span class="badge badge-outline badge-sm whitespace-nowrap">${escapeHtml(item.predio || '-')}</span></td>
        <td class="whitespace-nowrap text-right">${routeActions(item)}</td>
      </tr>`).join('');
    const active = state.routes.filter((item) => !item.arquivada).length;
    const archived = state.routes.length - active;
    els.count.textContent = `${items.length} rota(s) exibida(s) · ${active} ativa(s) · ${archived} arquivada(s)`;
    els.menuCount.textContent = `${active} rota(s) ativa(s)${archived ? ` · ${archived} arquivada(s)` : ''}`;
    els.empty.classList.toggle('hidden', items.length > 0);
    els.empty.textContent = state.routes.length ? 'Nenhuma rota corresponde aos filtros.' : 'Nenhuma rota cadastrada.';
  }

  async function archiveRoute(routeId, archive) {
    const verb = archive ? 'Arquivar' : 'Restaurar';
    const message = archive
      ? `Arquivar a rota ${routeId}? Ela deixa de aparecer no Lançamento, mas continua no histórico e pode ser restaurada.`
      : `Restaurar a rota ${routeId}? Ela volta a aparecer no Lançamento.`;
    if (!(await confirmAction(message))) return;
    try {
      const data = await requestJson(`${root.dataset.routeUrl}/${encodeURIComponent(routeId)}/arquivar`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ arquivar: archive }),
      });
      toast('success', data.message);
      await load(routeId);
    } catch (error) {
      toast('error', `${verb}: ${error.message}`);
    }
  }

  async function deleteRoute(routeId) {
    const message = `Excluir definitivamente a rota ${routeId}? Esta ação não pode ser desfeita. `
      + 'Os registros de execução já lançados permanecem no histórico. Se quiser apenas tirá-la de uso, prefira Arquivar.';
    if (!(await confirmAction(message))) return;
    try {
      const data = await requestJson(`${root.dataset.routeUrl}/${encodeURIComponent(routeId)}`, { method: 'DELETE' });
      toast('success', data.message);
      await load();
    } catch (error) {
      toast('error', error.message);
    }
  }

  async function confirmAction(message) {
    if (typeof window.confirmDialog === 'function') return window.confirmDialog(message);
    toast('error', 'Confirmação indisponível. Recarregue a página.');
    return false;
  }

  // ----- Seleção progressiva -----

  function carMedia(model) {
    const src = carImages[String(model.car || '').toLowerCase()];
    const fallback = '<span class="material-icons text-4xl text-base-content/30" aria-hidden="true">directions_car</span>';
    if (!src) return `<span class="route-car-media">${fallback}</span>`;
    return `<span class="route-car-media"><img src="${escapeHtml(src)}" alt="" loading="lazy" decoding="async" data-car-fallback></span>`;
  }

  function renderModels() {
    els.modelGrid.innerHTML = state.models.length ? state.models.map((model) => `
      <button type="button" class="route-card ${state.model?.key === model.key ? 'is-selected' : ''}" data-select-model="${escapeHtml(model.key)}">
        ${carMedia(model)}
        <strong class="mt-2 block">${escapeHtml(model.label)}</strong>
        <span class="block text-xs text-base-content/55">${escapeHtml(model.brand)} · ${model.versions.length} versão(ões)</span>
      </button>`).join('')
      : '<div class="col-span-full rounded-lg border border-dashed border-base-300 p-8 text-center text-sm text-base-content/55">Nenhum modelo disponível no catálogo JOB.</div>';
  }

  function renderVersions() {
    const versions = state.model?.versions || [];
    els.versionGrid.innerHTML = versions.map((version) => `
      <button type="button" class="route-card ${state.version?.table === version.table ? 'is-selected' : ''}" data-select-version="${escapeHtml(version.table)}">
        <strong class="block">${escapeHtml(version.label)}</strong>
        <span class="mt-1 block text-xs text-base-content/55">${escapeHtml(version.status_label || 'Produção')} · ${Number(version.row_count || 0).toLocaleString('pt-BR')} item(ns)</span>
      </button>`).join('');
  }

  function renderParts() {
    const query = normalize(els.partSearch.value);
    const filtered = state.parts.filter((item) => !query || normalize(`${item.part_number} ${item.part_name}`).includes(query));
    const visible = filtered.slice(0, 300);
    els.partBody.innerHTML = visible.map((item) => {
      const selected = state.part && normalize(state.part.part_number) === normalize(item.part_number);
      return `
      <tr class="${selected ? 'bg-primary/10' : ''}">
        <td class="font-mono text-xs font-bold">${escapeHtml(item.part_number)}</td>
        <td>${escapeHtml(item.part_name || '-')}</td>
        <td><span class="badge badge-ghost badge-sm">${item.source === 'NC' ? 'Não cadastrada (NC)' : 'JOB'}</span></td>
        <td class="text-right"><button type="button" class="btn btn-primary btn-xs" data-select-part="${escapeHtml(item.part_number)}">Selecionar</button></td>
      </tr>`;
    }).join('');
    const hasRows = visible.length > 0;
    els.partState.classList.toggle('hidden', hasRows);
    if (!hasRows) els.partState.textContent = state.parts.length ? 'Nenhum Part Number encontrado para a busca.' : 'Nenhum Part Number cadastrado nesta versão.';
    els.partMeta.textContent = filtered.length > visible.length
      ? `Exibindo ${visible.length} de ${filtered.length}. Refine a busca.`
      : `${filtered.length} Part Number(s).`;
  }

  async function loadParts() {
    const table = state.version?.table;
    if (!table) return;
    if (state.partsTable === table) { renderParts(); return; }
    const requestId = ++state.partsRequest;
    state.parts = [];
    els.partBody.innerHTML = '';
    els.partState.classList.remove('hidden');
    els.partState.innerHTML = '<span class="loading loading-spinner loading-md text-primary"></span><p class="mt-2">Carregando Part Numbers...</p>';
    els.partMeta.textContent = '';
    try {
      const url = `${root.dataset.partsUrl}?tabela=${encodeURIComponent(table)}`;
      const data = await requestJson(url);
      if (requestId !== state.partsRequest) return;
      state.parts = data.items || [];
      state.partsTable = table;
      renderParts();
    } catch (error) {
      if (requestId !== state.partsRequest) return;
      els.partState.textContent = error.message;
      toast('error', error.message);
    }
  }

  function renderSummary() {
    const chips = [
      state.model && `${state.model.label} (${state.model.brand})`,
      state.version && state.version.label,
      state.part && `${state.part.part_number} · ${state.part.part_name || 'Sem nome'}`,
    ].filter(Boolean);
    els.summary.innerHTML = chips.length
      ? chips.map((chip) => `<span class="badge badge-primary badge-outline h-auto py-1">${escapeHtml(chip)}</span>`).join('')
      : '<span class="text-xs text-base-content/50">Nada selecionado ainda.</span>';
  }

  function selectStep(step) {
    state.step = step;
    const index = STEPS.indexOf(step);
    document.querySelectorAll('[data-step]').forEach((node) => node.classList.toggle('hidden', node.dataset.step !== step));
    document.querySelectorAll('[data-step-indicator]').forEach((node) => {
      node.classList.toggle('step-primary', STEPS.indexOf(node.dataset.stepIndicator) <= index);
    });
    els.stepTitle.textContent = STEP_TITLES[step];
    els.backLabel.textContent = index === 0 ? 'Voltar ao início' : `Voltar para ${STEP_LABELS[STEPS[index - 1]]}`;
    renderSummary();
    if (step === 'model') renderModels();
    if (step === 'version') renderVersions();
    if (step === 'part') { loadParts(); window.setTimeout(() => els.partSearch.focus(), 0); }
    if (step === 'details') window.setTimeout(() => els.description.focus(), 0);
  }

  function resetCreate() {
    state.model = null; state.version = null; state.part = null;
    els.partSearch.value = '';
    els.createForm.reset();
  }

  function hasDraft() {
    return Boolean(state.model || els.description.value.trim() || els.predio.value);
  }

  function selectView(view) {
    state.view = view;
    document.querySelectorAll('.route-view').forEach((node) => node.classList.toggle('hidden', node.id !== `route-view-${view}`));
    if (view === 'create') selectStep(state.step);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function startCreate() {
    resetCreate();
    state.step = 'model';
    selectView('create');
  }

  async function cancelCreate() {
    if (hasDraft()) {
      const confirmed = typeof window.confirmDialog === 'function'
        ? await window.confirmDialog('Descartar o cadastro em andamento? As seleções feitas serão perdidas.')
        : true;
      if (!confirmed) return;
    }
    resetCreate();
    state.step = 'model';
    selectView('menu');
  }

  // ----- Carregamento e gravação -----

  function setLoading(active) {
    state.loading = active;
    els.loading.classList.toggle('hidden', !active);
    if (active) { els.content.classList.add('hidden'); els.error.classList.add('hidden'); }
    els.refresh.disabled = active;
  }

  async function load(highlightId = '') {
    if (state.loading) return;
    setLoading(true);
    try {
      const data = await requestJson(root.dataset.dataUrl);
      state.routes = data.routes || [];
      state.models = data.models || [];
      state.permissions = data.permissions || state.permissions;
      els.menuCreate.classList.toggle('hidden', !state.permissions.can_manage);
      if (!state.permissions.can_manage && state.view === 'create') state.view = 'menu';
      if (state.model) state.model = state.models.find((model) => model.key === state.model.key) || null;
      els.content.classList.remove('hidden');
      renderRoutes(highlightId);
      selectView(state.view);
    } catch (error) {
      els.errorText.textContent = error.message;
      els.error.classList.remove('hidden');
    } finally {
      setLoading(false);
    }
  }

  async function createRoute(event) {
    event.preventDefault();
    if (!state.version || !state.part) { toast('warning', 'Selecione modelo, versão e Part Number.'); selectStep('model'); return; }
    if (!els.description.value.trim()) { toast('warning', 'Informe a descrição da rota.'); els.description.focus(); return; }
    if (!els.predio.value) { toast('warning', 'Selecione o prédio.'); els.predio.focus(); return; }
    const restore = busyButton(els.createSubmit, 'Salvando');
    try {
      const data = await requestJson(root.dataset.routeUrl, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tabela: state.version.table,
          part_number: state.part.part_number,
          descricao: els.description.value,
          predio: els.predio.value,
        }),
      });
      toast('success', data.message);
      resetCreate();
      state.step = 'model';
      state.view = 'list';
      els.search.value = '';
      els.predioFilter.value = '';
      await load(data.id_rota);
    } catch (error) {
      toast('error', error.message);
    } finally {
      restore();
    }
  }

  function openEdit(routeId) {
    const item = state.routes.find((route) => route.id_rota === routeId);
    if (!item) return;
    els.editId.value = item.id_rota;
    els.editTitle.textContent = item.id_rota;
    els.editContext.textContent = `${item.modelo || '-'} · ${item.part_number || '-'} · ${item.part_name || '-'}`;
    els.editPredio.value = item.predio || '';
    els.editDescription.value = item.descricao || '';
    els.editModal.showModal();
  }

  async function saveEdit(event) {
    event.preventDefault();
    const routeId = els.editId.value;
    const restore = busyButton(els.editSubmit, 'Salvando');
    try {
      const data = await requestJson(`${root.dataset.routeUrl}/${encodeURIComponent(routeId)}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ descricao: els.editDescription.value, predio: els.editPredio.value }),
      });
      els.editModal.close();
      toast('success', data.message);
      await load(routeId);
    } catch (error) {
      toast('error', error.message);
    } finally {
      restore();
    }
  }

  // ----- Eventos -----

  document.addEventListener('error', (event) => {
    const img = event.target;
    if (!(img instanceof HTMLImageElement) || !img.hasAttribute('data-car-fallback')) return;
    img.parentElement.innerHTML = '<span class="material-icons text-4xl text-base-content/30" aria-hidden="true">directions_car</span>';
  }, true);

  root.addEventListener('click', (event) => {
    const model = event.target.closest('[data-select-model]');
    if (model) {
      const selected = state.models.find((item) => item.key === model.dataset.selectModel) || null;
      if (selected?.key !== state.model?.key) { state.version = null; state.part = null; }
      state.model = selected;
      selectStep('version');
      return;
    }
    const version = event.target.closest('[data-select-version]');
    if (version) {
      const selected = (state.model?.versions || []).find((item) => item.table === version.dataset.selectVersion) || null;
      if (selected?.table !== state.version?.table) { state.part = null; els.partSearch.value = ''; }
      state.version = selected;
      selectStep('part');
      return;
    }
    const part = event.target.closest('[data-select-part]');
    if (part) {
      state.part = state.parts.find((item) => item.part_number === part.dataset.selectPart) || null;
      selectStep('details');
      return;
    }
    const edit = event.target.closest('[data-edit-route]');
    if (edit) { openEdit(edit.dataset.editRoute); return; }
    const archive = event.target.closest('[data-archive-route]');
    if (archive) { archiveRoute(archive.dataset.archiveRoute, archive.dataset.archive === '1'); return; }
    const removeRoute = event.target.closest('[data-delete-route]');
    if (removeRoute) { deleteRoute(removeRoute.dataset.deleteRoute); return; }
    const destination = event.target.closest('[data-route-destination]');
    if (destination) {
      const target = destination.dataset.routeDestination;
      if (target === 'create') startCreate();
      else selectView(target);
    }
  });

  els.back.addEventListener('click', () => {
    const index = STEPS.indexOf(state.step);
    if (index > 0) selectStep(STEPS[index - 1]);
    else cancelCreate();
  });
  els.cancel.addEventListener('click', cancelCreate);
  els.refresh.addEventListener('click', () => load());
  els.retry.addEventListener('click', () => load());
  els.search.addEventListener('input', () => renderRoutes());
  els.predioFilter.addEventListener('change', () => renderRoutes());
  els.archiveFilter.addEventListener('change', () => renderRoutes());
  els.partSearch.addEventListener('input', renderParts);
  els.createForm.addEventListener('submit', createRoute);
  els.editForm.addEventListener('submit', saveEdit);
  els.editClose.addEventListener('click', () => els.editModal.close());
  els.editCancel.addEventListener('click', () => els.editModal.close());
  load();
})();
