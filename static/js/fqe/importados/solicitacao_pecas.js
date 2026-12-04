(() => {
  const root = document.getElementById('fqe-cbu-request');
  if (!root) return;

  const versions = JSON.parse(document.getElementById('fqe-cbu-request-versions')?.textContent || '[]');
  const versionMap = Object.fromEntries(versions.map((version) => [version.key, version]));
  const state = {
    screen: 'version',
    versionKey: '',
    selectedPart: null,
    parts: [],
    page: 1,
    pages: 1,
    total: 0,
    perPage: 18,
    query: '',
    timer: null,
    loading: false,
  };

  const els = {
    screens: [...document.querySelectorAll('[data-screen]')],
    stepCards: [...document.querySelectorAll('[data-step-indicator]')],
    stepVersion: document.getElementById('fqe-cbu-step-version'),
    stepPart: document.getElementById('fqe-cbu-step-part'),
    stepForm: document.getElementById('fqe-cbu-step-form'),
    versionButtons: [...document.querySelectorAll('[data-version-key]')],
    partsTitle: document.getElementById('fqe-cbu-parts-title'),
    search: document.getElementById('fqe-cbu-part-search'),
    grid: document.getElementById('fqe-cbu-parts-grid'),
    meta: document.getElementById('fqe-cbu-parts-meta'),
    page: document.getElementById('fqe-cbu-parts-page'),
    prev: document.getElementById('fqe-cbu-parts-prev'),
    next: document.getElementById('fqe-cbu-parts-next'),
    feedback: document.getElementById('fqe-cbu-feedback'),
    selectedPn: document.getElementById('fqe-cbu-selected-pn'),
    selectedName: document.getElementById('fqe-cbu-selected-name'),
    selectedVersion: document.getElementById('fqe-cbu-selected-version'),
    selectedCar: document.getElementById('fqe-cbu-selected-car'),
    form: document.getElementById('fqe-cbu-request-form'),
    qty: document.getElementById('fqe-cbu-qty'),
    vin: document.getElementById('fqe-cbu-vin'),
    problem: document.getElementById('fqe-cbu-problem'),
    save: document.getElementById('fqe-cbu-save'),
  };

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  const formatNumber = (value) => Number(value || 0).toLocaleString('pt-BR');

  const selectedVersion = () => versionMap[state.versionKey] || null;

  const setFeedback = (message = '', type = 'info') => {
    els.feedback.className = message ? `alert alert-${type}` : 'hidden alert';
    els.feedback.innerHTML = message ? `<span>${escapeHtml(message)}</span>` : '';
  };

  const setBusy = (button, busy, label = 'Salvando') => {
    if (!button) return;
    if (!button.dataset.originalHtml) button.dataset.originalHtml = button.innerHTML;
    button.disabled = busy;
    button.innerHTML = busy
      ? `<span class="loading loading-spinner loading-xs"></span>${escapeHtml(label)}`
      : button.dataset.originalHtml;
  };

  const buildPartsUrl = () => {
    const url = new URL(
      root.dataset.partsUrl.replace('__VERSION__', encodeURIComponent(state.versionKey)),
      window.location.origin,
    );
    url.searchParams.set('page', String(state.page));
    url.searchParams.set('per_page', String(state.perPage));
    if (state.query) url.searchParams.set('q', state.query);
    return url;
  };

  const setScreen = (screen) => {
    state.screen = screen;
    els.screens.forEach((section) => section.classList.toggle('hidden', section.dataset.screen !== screen));
    els.stepCards.forEach((card) => {
      const active = card.dataset.stepIndicator === screen
        || (screen === 'parts' && card.dataset.stepIndicator === 'part');
      card.classList.toggle('border-primary', active);
      card.classList.toggle('bg-primary/5', active);
      card.classList.toggle('bg-base-100', !active);
    });
  };

  const updateSteps = () => {
    const version = selectedVersion();
    els.stepVersion.textContent = version?.label || 'Selecione o carro';
    els.stepPart.textContent = state.selectedPart?.part_number || (version ? 'Escolha uma peça' : 'Aguardando versão');
    els.stepForm.textContent = state.selectedPart ? 'Preencha os dados' : 'Aguardando peça';
  };

  const renderParts = () => {
    if (!state.parts.length) {
      els.grid.innerHTML = `
        <div class="col-span-full grid min-h-72 place-items-center rounded-lg border border-dashed border-base-300 px-5 text-center text-base-content/55">
          <div>
            <span class="material-icons text-5xl">inventory_2</span>
            <p class="mt-2 font-semibold">Nenhuma peça encontrada.</p>
            <p class="mt-1 text-sm">Confira o JOB da versão ou ajuste a busca.</p>
          </div>
        </div>`;
    } else {
      els.grid.innerHTML = state.parts.map((part, index) => `
        <button
          type="button"
          class="group grid min-h-36 grid-cols-[4.5rem_minmax(0,1fr)] overflow-hidden rounded-lg border border-base-300 bg-base-100 text-left transition hover:border-primary hover:shadow-md"
          data-part-index="${index}"
        >
          <span class="grid place-items-center border-r border-base-300 bg-base-200/60 text-primary">
            <span class="material-icons text-4xl">precision_manufacturing</span>
          </span>
          <span class="flex min-w-0 flex-col p-4">
            <span class="font-mono text-sm font-black text-primary">${escapeHtml(part.part_number || '-')}</span>
            <span class="mt-2 line-clamp-2 font-semibold leading-5">${escapeHtml(part.part_name || part.part_name_eng || 'Sem nome')}</span>
            <span class="mt-auto flex flex-wrap gap-1.5 pt-3">
              ${part.part_name_eng ? `<span class="badge badge-sm badge-outline">${escapeHtml(part.part_name_eng)}</span>` : ''}
              ${part.carro ? `<span class="badge badge-sm badge-primary badge-outline">${escapeHtml(part.carro)}</span>` : ''}
              ${part.versao ? `<span class="badge badge-sm badge-ghost">${escapeHtml(part.versao)}</span>` : ''}
            </span>
          </span>
        </button>
      `).join('');
    }
    const start = state.total ? ((state.page - 1) * state.perPage) + 1 : 0;
    const end = Math.min(state.page * state.perPage, state.total);
    els.meta.textContent = state.total
      ? `${formatNumber(start)}-${formatNumber(end)} de ${formatNumber(state.total)} peça(s)`
      : '0 peças';
    els.page.textContent = `${state.page} / ${state.pages}`;
    els.prev.disabled = state.loading || state.page <= 1;
    els.next.disabled = state.loading || state.page >= state.pages;
  };

  const loadParts = async () => {
    if (!state.versionKey) return;
    state.loading = true;
    setFeedback('');
    els.grid.innerHTML = '<div class="col-span-full grid min-h-72 place-items-center"><span class="loading loading-spinner loading-md text-primary"></span></div>';
    const version = selectedVersion();
    els.partsTitle.textContent = `Peças do JOB - ${version?.label || ''}`;
    try {
      const response = await fetch(buildPartsUrl(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar as peças.');
      state.parts = payload.items || [];
      state.page = Number(payload.page || 1);
      state.pages = Number(payload.pages || 1);
      state.total = Number(payload.total || 0);
      renderParts();
    } catch (error) {
      state.parts = [];
      setFeedback(error.message || 'Falha ao carregar as peças.', 'error');
      renderParts();
    } finally {
      state.loading = false;
      renderParts();
    }
  };

  const selectVersion = (versionKey) => {
    if (!versionMap[versionKey]) return;
    state.versionKey = versionKey;
    state.selectedPart = null;
    state.query = '';
    state.page = 1;
    els.search.value = '';
    updateSteps();
    setScreen('parts');
    loadParts();
  };

  const selectPart = (index) => {
    const part = state.parts[Number(index)];
    if (!part) return;
    state.selectedPart = part;
    els.selectedPn.textContent = part.part_number || '-';
    els.selectedName.textContent = part.part_name || part.part_name_eng || '-';
    els.selectedVersion.textContent = selectedVersion()?.label || part.versao || '-';
    els.selectedCar.textContent = part.carro || '-';
    els.form.reset();
    els.qty.value = '1';
    updateSteps();
    setScreen('form');
    setFeedback('');
  };

  const resetFlow = () => {
    state.versionKey = '';
    state.selectedPart = null;
    state.parts = [];
    state.page = 1;
    state.query = '';
    els.search.value = '';
    els.form.reset();
    updateSteps();
    setFeedback('');
    setScreen('version');
  };

  els.versionButtons.forEach((button) => {
    button.addEventListener('click', () => selectVersion(button.dataset.versionKey));
  });

  document.querySelector('[data-back-version]')?.addEventListener('click', () => {
    state.selectedPart = null;
    updateSteps();
    setFeedback('');
    setScreen('version');
  });

  document.querySelector('[data-back-parts]')?.addEventListener('click', () => {
    state.selectedPart = null;
    updateSteps();
    setFeedback('');
    setScreen('parts');
  });

  document.querySelector('[data-reset-flow]')?.addEventListener('click', resetFlow);

  els.search.addEventListener('input', () => {
    window.clearTimeout(state.timer);
    state.timer = window.setTimeout(() => {
      state.query = els.search.value.trim();
      state.page = 1;
      loadParts();
    }, 300);
  });

  els.prev.addEventListener('click', () => {
    if (state.page <= 1 || state.loading) return;
    state.page -= 1;
    loadParts();
  });

  els.next.addEventListener('click', () => {
    if (state.page >= state.pages || state.loading) return;
    state.page += 1;
    loadParts();
  });

  els.grid.addEventListener('click', (event) => {
    const button = event.target.closest('[data-part-index]');
    if (button) selectPart(button.dataset.partIndex);
  });

  els.vin.addEventListener('input', () => {
    els.vin.value = els.vin.value.toUpperCase();
  });

  els.form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!state.selectedPart || !state.versionKey) return;
    if (!els.form.reportValidity()) return;

    setBusy(els.save, true);
    setFeedback('');
    try {
      const response = await fetch(root.dataset.saveUrl, {
        method: 'POST',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          version_key: state.versionKey,
          part_number: state.selectedPart.part_number,
          quantidade: els.qty.value,
          vin_cbu: els.vin.value,
          descricao_problema: els.problem.value,
        }),
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao salvar a solicitação.');
      setFeedback(payload.message || 'Solicitação salva com sucesso.', 'success');
      els.form.reset();
      els.qty.value = '1';
      state.selectedPart = null;
      updateSteps();
      setScreen('parts');
      await loadParts();
    } catch (error) {
      setFeedback(error.message || 'Falha ao salvar a solicitação.', 'error');
    } finally {
      setBusy(els.save, false);
    }
  });

  updateSteps();
  setScreen('version');
})();
