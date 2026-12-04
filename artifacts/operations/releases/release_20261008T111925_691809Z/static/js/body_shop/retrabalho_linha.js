(function(){
  const root = document.getElementById('body-retrabalho-linha');
  if (!root) return;

  const urls = {
    activities: root.dataset.activitiesUrl,
    cadastro: root.dataset.cadastroUrl,
  };
  const brands = readJson('body-brand-options', []);

  const state = {
    brand: '',
    brandLabel: '',
    activity: '',
    screen: 'marca',
    activities: [],
    items: [],
    q: '',
    loading: false,
  };

  const els = {
    screens: Array.from(root.querySelectorAll('[data-line-screen]')),
    steps: Array.from(root.querySelectorAll('[data-line-step]')),
    brandGrid: root.querySelector('[data-brand-grid]'),
    activityGrid: root.querySelector('[data-activity-grid]'),
    itemGrid: root.querySelector('[data-item-grid]'),
    activityCount: root.querySelector('[data-activity-count]'),
    itemCount: root.querySelector('[data-item-count]'),
    currentBrand: Array.from(root.querySelectorAll('[data-current-brand]')),
    currentActivity: Array.from(root.querySelectorAll('[data-current-activity]')),
    search: root.querySelector('[data-search-input]'),
  };

  function readJson(id, fallback){
    const node = document.getElementById(id);
    if (!node) return fallback;
    try {
      return JSON.parse(node.textContent || '[]');
    } catch (_err) {
      return fallback;
    }
  }

  function escapeHtml(value){
    return String(value || '').replace(/[&<>"']/g, char => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[char]));
  }

  function debounce(fn, delay){
    let timer = null;
    return function(...args){
      window.clearTimeout(timer);
      timer = window.setTimeout(() => fn.apply(this, args), delay);
    };
  }

  function renderBrands(){
    els.brandGrid.innerHTML = brands.map(brand => {
      const active = state.brand === brand.key;
      return `
        <button
          type="button"
          class="group relative rounded-lg border p-4 text-left transition ${active ? 'border-primary bg-primary/10' : 'border-base-300 bg-base-100 hover:border-primary/45 hover:bg-base-200/60'}"
          data-brand="${escapeHtml(brand.key)}"
        >
          <span class="mb-4 block h-1.5 w-16 rounded-full bg-gradient-to-r ${escapeHtml(brand.accent || 'from-primary to-secondary')}"></span>
          <span class="block text-lg font-bold">${escapeHtml(brand.label)}</span>
          <span class="mt-1 block text-sm text-base-content/55">Selecionar marca</span>
          ${brand.status ? `<span class="badge badge-sm absolute right-2 top-2 font-semibold ${brand.status === 'producao' ? 'badge-success' : 'badge-warning'}">${escapeHtml(brand.status_label || brand.status)}</span>` : ''}
        </button>
      `;
    }).join('');
  }

  function showScreen(name){
    state.screen = name;
    els.screens.forEach(screen => {
      screen.classList.toggle('hidden', screen.dataset.lineScreen !== name);
    });
    const order = ['marca', 'atividade', 'pecas'];
    const currentIndex = order.indexOf(name);
    els.steps.forEach(step => {
      const index = order.indexOf(step.dataset.lineStep);
      step.classList.toggle('step-primary', index >= 0 && index <= currentIndex);
    });
  }

  function setSummary(){
    els.currentBrand.forEach(node => {
      node.textContent = state.brandLabel || 'Nenhuma marca selecionada';
    });
    els.currentActivity.forEach(node => {
      node.textContent = state.activity || 'Escolha uma atividade para continuar';
    });
  }

  function renderActivities(){
    els.activityCount.textContent = String(state.activities.length);
    if (!state.brand) {
      els.activityGrid.innerHTML = '<div class="rounded-lg border border-dashed border-base-300 p-5 text-sm text-base-content/60">Selecione uma marca para carregar as atividades.</div>';
      return;
    }
    if (state.loading) {
      els.activityGrid.innerHTML = '<div class="rounded-lg border border-base-300 p-5 text-sm text-base-content/60">Carregando atividades...</div>';
      return;
    }
    if (!state.activities.length) {
      els.activityGrid.innerHTML = `
        <div class="rounded-lg border border-dashed border-base-300 p-5 text-sm text-base-content/60">
          Nenhuma atividade cadastrada para esta marca.
          <a class="link link-primary font-semibold" href="${escapeHtml(urls.cadastro)}">Cadastrar agora</a>.
        </div>
      `;
      return;
    }
    els.activityGrid.innerHTML = state.activities.map(item => {
      const active = state.activity === item.atividade;
      const codes = (item.codes || []).join(', ') || 'Sem código';
      return `
        <button
          type="button"
          class="rounded-lg border p-4 text-left transition ${active ? 'border-primary bg-primary/10' : 'border-base-300 hover:border-primary/45 hover:bg-base-200/70'}"
          data-activity="${escapeHtml(item.atividade)}"
        >
          <span class="flex items-start justify-between gap-3">
            <span class="min-w-0">
              <span class="block font-semibold">${escapeHtml(item.atividade)}</span>
              <span class="mt-1 block text-xs text-base-content/55">${escapeHtml(codes)}</span>
            </span>
            <span class="badge badge-neutral badge-outline">${item.count}</span>
          </span>
          <span class="mt-3 flex flex-wrap gap-2 text-xs text-base-content/55">
            <span>${item.parts_count || 0} peças</span>
            ${(item.tempos || []).slice(0, 2).map(time => `<span>${escapeHtml(time)}</span>`).join('')}
          </span>
        </button>
      `;
    }).join('');
  }

  function renderItems(){
    const visibleItems = state.activity
      ? state.items.filter(item => item.atividade === state.activity)
      : state.items;
    els.itemCount.textContent = `${visibleItems.length} ${visibleItems.length === 1 ? 'item' : 'itens'}`;
    if (!state.brand) {
      els.itemGrid.innerHTML = '<div class="rounded-lg border border-dashed border-base-300 p-6 text-sm text-base-content/60">Aguardando marca e atividade.</div>';
      return;
    }
    if (state.loading) {
      els.itemGrid.innerHTML = '<div class="rounded-lg border border-base-300 p-6 text-sm text-base-content/60">Carregando peças...</div>';
      return;
    }
    if (!visibleItems.length) {
      els.itemGrid.innerHTML = '<div class="rounded-lg border border-dashed border-base-300 p-6 text-sm text-base-content/60">Nenhuma peça encontrada para a seleção atual.</div>';
      return;
    }
    els.itemGrid.innerHTML = visibleItems.map(item => `
      <article class="rounded-lg border border-base-300 bg-base-100 p-4">
        <div class="mb-3 flex items-start justify-between gap-3">
          <div class="min-w-0">
            <p class="m-0 font-mono text-sm font-semibold text-primary">${escapeHtml(item.part_number)}</p>
            <h3 class="m-0 mt-1 text-base font-semibold">${escapeHtml(item.part_name || 'Sem descrição')}</h3>
          </div>
          <span class="badge badge-outline">${escapeHtml(item.display_id || item.code || 'RET')}</span>
        </div>
        <dl class="grid gap-2 text-sm sm:grid-cols-2">
          <div>
            <dt class="text-xs font-semibold uppercase tracking-wide text-base-content/45">Modelo</dt>
            <dd class="m-0">${escapeHtml(item.modelo || '-')}</dd>
          </div>
          <div>
            <dt class="text-xs font-semibold uppercase tracking-wide text-base-content/45">Tempo</dt>
            <dd class="m-0">${escapeHtml(item.tempo || '-')}</dd>
          </div>
          <div class="sm:col-span-2">
            <dt class="text-xs font-semibold uppercase tracking-wide text-base-content/45">Problema</dt>
            <dd class="m-0">${escapeHtml(item.problema || '-')}</dd>
          </div>
          <div class="sm:col-span-2">
            <dt class="text-xs font-semibold uppercase tracking-wide text-base-content/45">Observação</dt>
            <dd class="m-0">${escapeHtml(item.observacao || '-')}</dd>
          </div>
        </dl>
      </article>
    `).join('');
  }

  async function loadActivities(){
    if (!state.brand) {
      state.activities = [];
      state.items = [];
      renderActivities();
      renderItems();
      return;
    }
    state.loading = true;
    renderActivities();
    renderItems();
    const params = new URLSearchParams({ marca: state.brand });
    if (state.q) params.set('q', state.q);
    const response = await fetch(`${urls.activities}?${params.toString()}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Falha ao carregar atividades.');
    state.activities = data.activities || [];
    state.items = data.items || [];
    if (state.activity && !state.activities.some(item => item.atividade === state.activity)) {
      state.activity = '';
    }
    state.loading = false;
    renderActivities();
    renderItems();
    setSummary();
  }

  els.brandGrid.addEventListener('click', event => {
    const button = event.target.closest('[data-brand]');
    if (!button) return;
    const brand = brands.find(item => item.key === button.dataset.brand);
    state.brand = brand ? brand.key : '';
    state.brandLabel = brand ? brand.label : '';
    state.activity = '';
    renderBrands();
    setSummary();
    showScreen('atividade');
    loadActivities().catch(error => {
      state.loading = false;
      window.showToast && window.showToast('error', error.message);
      renderActivities();
      renderItems();
    });
  });

  els.activityGrid.addEventListener('click', event => {
    const button = event.target.closest('[data-activity]');
    if (!button) return;
    state.activity = button.dataset.activity || '';
    setSummary();
    renderActivities();
    renderItems();
    showScreen('pecas');
  });

  els.search.addEventListener('input', debounce(() => {
    state.q = els.search.value.trim();
    loadActivities().catch(error => {
      state.loading = false;
      window.showToast && window.showToast('error', error.message);
    });
  }, 280));

  root.querySelectorAll('[data-back-brand]').forEach(button => {
    button.addEventListener('click', () => {
      state.activity = '';
      setSummary();
      renderActivities();
      renderItems();
      showScreen('marca');
    });
  });

  root.querySelector('[data-back-activity]')?.addEventListener('click', () => {
    showScreen('atividade');
  });

  renderBrands();
  renderActivities();
  renderItems();
  setSummary();
  showScreen('marca');
})();
