(() => {
  const state = {
    trabalho: null,
    marca: null,
    modelo: null,
    versao: null,
    predio: null,
    selected: null,
    versionRows: [],
    modelKeys: {},
    modelStatuses: {},
    page: 1,
  };

  const PAGE_SIZE = 24;

  const BRAND_MODEL_CATALOG = {
    changan: ['S202', 'C928', 'C655'],
    chery: ['Tiggo 5', 'Tiggo 7', 'Tiggo 8'],
  };

  const MODEL_KEY_MAP = {
    'S202': 's202',
    'C928': 'c928',
    'C655': 'c655',
    'Tiggo 5': 'tiggo5',
    'Tiggo 7': 'tiggo7',
    'Tiggo 8': 'tiggo8',
  };

  document.addEventListener('DOMContentLoaded', async () => {
    const trabalhoBtns = document.querySelectorAll('[data-trabalho]');
    const brandBtns = document.querySelectorAll('.brand-btn');
    const modeloGrid = document.getElementById('modelo-grid');
    const versaoGrid = document.getElementById('versao-grid');
    const predioGrid = document.getElementById('predio-grid');

    const backMarca = document.getElementById('back-marca');
    const backModelo = document.getElementById('back-modelo');
    const backVersao = document.getElementById('back-versao');
    const backPredio = document.getElementById('back-predio');
    const backPeca = document.getElementById('back-peca-list');
    const backForm = document.getElementById('back-form-step');

    const searchPeca = document.getElementById('peca-search');
    const form = document.getElementById('amostrais-form');
    const btnReset = document.getElementById('btn-reset');

    await loadProcessAvailability(brandBtns);

    enforceUppercase(['input-lote', 'input-case']);
    initLoteInfoCards();

    trabalhoBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        state.trabalho = btn.dataset.trabalho || null;
        showStep('marca');
      });
    });

    brandBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        state.marca = btn.dataset.marca || null;
        state.modelo = null;
        state.versao = null;
        state.predio = null;
        state.selected = null;
        state.versionRows = [];
        state.page = 1;
        renderModeloButtons();
        renderVersaoButtons([]);
        showStep('modelo');
      });
    });

    if (modeloGrid) {
      modeloGrid.addEventListener('click', async (ev) => {
        const btn = ev.target.closest('[data-modelo]');
        if (!btn) return;
        const modelo = btn.dataset.modelo || '';
        if (!modelo) return;
        state.modelo = modelo;
        state.versao = null;
        state.selected = null;
        state.predio = null;
        state.versionRows = [];
        state.page = 1;
        setActiveChoice(modeloGrid, 'data-modelo', state.modelo);
        await loadVersoesByModelo();
        showStep('versao');
      });
    }

    if (versaoGrid) {
      versaoGrid.addEventListener('click', async (ev) => {
        const btn = ev.target.closest('[data-versao]');
        if (!btn) return;
        const versao = btn.dataset.versao || '';
        if (!versao) return;
        state.versao = versao;
        state.selected = null;
        state.predio = null;
        state.page = 1;
        setActiveChoice(versaoGrid, 'data-versao', state.versao);
        await loadPecasByVersao();
        renderPecas();
        showStep('peca');
      });
    }

    if (predioGrid) {
      predioGrid.addEventListener('click', (ev) => {
        const target = ev.target.closest('[data-predio]');
        if (!target) return;
        state.predio = target.dataset.predio;
        highlightPredio(target.dataset.predio);
        updateSummary();
        showStep('form');
      });
    }

    if (backMarca) backMarca.addEventListener('click', () => showStep('trabalho'));
    if (backModelo) backModelo.addEventListener('click', () => showStep('marca'));
    if (backVersao) backVersao.addEventListener('click', () => showStep('modelo'));
    if (backPeca) backPeca.addEventListener('click', () => showStep('versao'));
    if (backPredio) backPredio.addEventListener('click', () => showStep('peca'));
    if (backForm) backForm.addEventListener('click', () => showStep('predio'));

    if (searchPeca) {
      searchPeca.addEventListener('input', () => {
        state.page = 1;
        renderPecas();
      });
    }

    if (form) form.addEventListener('submit', handleSubmit);
    if (btnReset) btnReset.addEventListener('click', resetWizard);

    showStep('trabalho');
  });

  function showStep(step) {
    document.getElementById('step-trabalho')?.classList.toggle('hidden', step !== 'trabalho');
    document.getElementById('step-marca')?.classList.toggle('hidden', step !== 'marca');
    document.getElementById('step-modelo')?.classList.toggle('hidden', step !== 'modelo');
    document.getElementById('step-versao')?.classList.toggle('hidden', step !== 'versao');
    document.getElementById('step-predio')?.classList.toggle('hidden', step !== 'predio');
    document.getElementById('step-peca')?.classList.toggle('hidden', step !== 'peca');
    document.getElementById('step-form')?.classList.toggle('hidden', step !== 'form');
  }

  function normalizeBrandKey(value) {
    const v = String(value || '').trim().toLowerCase();
    if (v.includes('changan')) return 'changan';
    if (v.includes('chery')) return 'chery';
    return '';
  }

  function getModelKey(modelo) {
    return state.modelKeys[modelo] || MODEL_KEY_MAP[modelo] || '';
  }

  async function loadProcessAvailability(brandBtns) {
    const root = document.getElementById('amostrais-page');
    const url = root?.dataset.processCatalogUrl || '/banco-dados/api/job-process-availability';
    try {
      const response = await fetch(url, {headers: {'Accept': 'application/json'}});
      const result = await response.json();
      if (!response.ok || !result.ok) throw new Error(result.error || 'Catálogo indisponível.');
      const enabledBrands = new Set();
      (result.brands || []).forEach((brand) => {
        const brandKey = normalizeBrandKey(brand.key);
        const cars = (brand.cars || []).filter((car) => car.enabled && (car.versions || []).some((version) => version.enabled));
        BRAND_MODEL_CATALOG[brandKey] = cars.map((car) => car.label);
        cars.forEach((car) => {
          state.modelKeys[car.label] = car.key;
          state.modelStatuses[car.label] = car.status;
        });
        if (brand.enabled && brand.status !== 'obsoleto' && cars.length) enabledBrands.add(brandKey);
      });
      brandBtns.forEach((button) => {
        button.classList.toggle('hidden', !enabledBrands.has(normalizeBrandKey(button.dataset.marca)));
      });
    } catch (error) {
      console.warn('Não foi possível aplicar a disponibilidade dos jobs.', error);
    }
  }

  function renderModeloButtons() {
    const grid = document.getElementById('modelo-grid');
    const empty = document.getElementById('modelo-empty');
    if (!grid || !empty) return;

    const brandKey = normalizeBrandKey(state.marca);
    const models = BRAND_MODEL_CATALOG[brandKey] || [];

    grid.innerHTML = '';
    models.forEach((model) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-outline relative justify-start pr-28 text-left';
      btn.dataset.modelo = model;
      btn.textContent = model;
      if (window.QAPPJobStatus?.createBadge) btn.appendChild(window.QAPPJobStatus.createBadge(state.modelStatuses[model] || 'producao'));
      if (state.modelo === model) {
        btn.classList.add('btn-primary');
        btn.classList.remove('btn-outline');
      }
      grid.appendChild(btn);
    });

    empty.classList.toggle('hidden', models.length > 0);
  }

  function renderVersaoButtons(items) {
    const grid = document.getElementById('versao-grid');
    const empty = document.getElementById('versao-empty');
    if (!grid || !empty) return;

    grid.innerHTML = '';
    (items || []).forEach((item) => {
      const key = (item?.key || '').toString().trim();
      if (!key) return;
      const label = (item?.label || key).toString().trim();
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-outline relative justify-center';
      btn.dataset.versao = key;
      btn.textContent = label;
      if (window.QAPPJobStatus?.createBadge) btn.appendChild(window.QAPPJobStatus.createBadge(item.status || 'producao'));
      if (state.versao === key) {
        btn.classList.add('btn-primary');
        btn.classList.remove('btn-outline');
      }
      grid.appendChild(btn);
    });

    empty.classList.toggle('hidden', (items || []).length > 0);
  }

  async function loadVersoesByModelo() {
    renderVersaoButtons([]);
    const modelKey = getModelKey(state.modelo);
    if (!state.marca || !modelKey) return;

    try {
      const qs = new URLSearchParams({
        marca: state.marca,
        modelo: modelKey,
      });
      const res = await fetch(`/sqe/registros/amostrais/job_versoes?${qs.toString()}`);
      const js = await res.json();
      if (!res.ok || !js.ok) throw new Error(js.error || 'Falha ao carregar versoes');
      renderVersaoButtons(js.items || []);
    } catch (err) {
      console.error(err);
      showError(err.message || 'Erro ao carregar versoes.');
      renderVersaoButtons([]);
    }
  }

  async function loadPecasByVersao() {
    state.versionRows = [];
    const modelKey = getModelKey(state.modelo);
    if (!state.marca || !modelKey || !state.versao) return;

    toggle(document.getElementById('peca-loading'), true);
    try {
      const qs = new URLSearchParams({
        marca: state.marca,
        modelo: modelKey,
        versao: state.versao,
      });
      const res = await fetch(`/sqe/registros/amostrais/job_pecas?${qs.toString()}`);
      const js = await res.json();
      if (!res.ok || !js.ok) throw new Error(js.error || 'Falha ao carregar pecas da versao');
      state.versionRows = Array.isArray(js.items) ? js.items : [];
    } catch (err) {
      console.error(err);
      showError(err.message || 'Erro ao carregar pecas da versao.');
      state.versionRows = [];
    } finally {
      toggle(document.getElementById('peca-loading'), false);
    }
  }

  function renderPecas() {
    const grid = document.getElementById('peca-grid');
    const empty = document.getElementById('peca-empty');
    const query = (document.getElementById('peca-search')?.value || '').trim().toLowerCase();
    if (!grid || !empty) return;

    grid.innerHTML = '';

    if (!state.modelo || !state.versao) {
      empty.classList.remove('hidden');
      empty.querySelector('span:last-child').textContent = 'Selecione modelo e versao para listar as pecas.';
      renderPagination(0, 1);
      return;
    }

    const filtered = (state.versionRows || []).filter((item) => {
      if (!query) return true;
      return [item.part_number, item.part_name, item.titulo_op, item.versao]
        .filter(Boolean)
        .some((val) => val.toString().toLowerCase().includes(query));
    });

    const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    if (state.page > totalPages) state.page = totalPages;
    const start = (state.page - 1) * PAGE_SIZE;
    const pageItems = filtered.slice(start, start + PAGE_SIZE);

    empty.classList.toggle('hidden', pageItems.length > 0);
    if (!pageItems.length) {
      empty.querySelector('span:last-child').textContent = 'Nenhuma peca encontrada para os filtros selecionados.';
    }

    pageItems.forEach((item) => {
      const card = document.createElement('div');
      card.className = 'card bg-base-100 shadow-sm hover:shadow-md transition';

      const body = document.createElement('div');
      body.className = 'card-body gap-3 flex flex-row items-start';

      const imgWrap = document.createElement('div');
      imgWrap.className = 'w-24 h-24 rounded-xl bg-base-200 flex items-center justify-center overflow-hidden shrink-0';
      if (item.imagem_url) {
        const img = document.createElement('img');
        img.src = item.imagem_url;
        img.alt = item.part_number || '';
        img.className = 'object-contain w-full h-full';
        img.loading = 'lazy';
        imgWrap.appendChild(img);
      } else {
        imgWrap.innerHTML = '<span class="material-icons text-3xl text-base-content/40">image</span>';
      }

      const text = document.createElement('div');
      text.className = 'flex-1 min-w-0 space-y-1 text-sm';

      const title = document.createElement('div');
      title.className = 'font-semibold truncate text-base';
      title.textContent = item.part_name || '-';

      const pn = document.createElement('div');
      pn.className = 'text-xs text-base-content/80 truncate';
      pn.textContent = `PN: ${item.part_number || '-'}`;

      const modelo = document.createElement('div');
      modelo.className = 'text-xs text-base-content/70 truncate';
      modelo.textContent = `Modelo: ${state.modelo || item.titulo_op || '-'}`;

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-primary btn-sm';
      btn.textContent = 'Selecionar';
      btn.addEventListener('click', () => selectPeca(item));

      text.append(title, pn, modelo, btn);
      body.append(imgWrap, text);
      card.appendChild(body);
      grid.appendChild(card);
    });

    renderPagination(filtered.length, totalPages);
  }

  function renderPagination(totalItems, totalPages) {
    const container = document.getElementById('peca-pagination');
    if (!container) return;
    if (totalPages <= 1) {
      container.classList.add('hidden');
      container.innerHTML = '';
      return;
    }
    container.classList.remove('hidden');
    container.innerHTML = '';

    const info = document.createElement('span');
    info.className = 'text-sm text-base-content/70';
    info.textContent = `Pagina ${state.page} de ${totalPages} (${totalItems} pecas)`;

    const controls = document.createElement('div');
    controls.className = 'flex items-center gap-2';

    const prev = document.createElement('button');
    prev.type = 'button';
    prev.className = 'btn btn-sm';
    prev.textContent = 'Anterior';
    prev.disabled = state.page <= 1;
    prev.addEventListener('click', () => {
      if (state.page > 1) {
        state.page -= 1;
        renderPecas();
      }
    });

    const next = document.createElement('button');
    next.type = 'button';
    next.className = 'btn btn-sm';
    next.textContent = 'Proxima';
    next.disabled = state.page >= totalPages;
    next.addEventListener('click', () => {
      if (state.page < totalPages) {
        state.page += 1;
        renderPecas();
      }
    });

    controls.append(prev, next);
    container.append(info, controls);
  }

  function setActiveChoice(container, attrName, selectedValue) {
    if (!container) return;
    container.querySelectorAll(`button[${attrName}]`).forEach((btn) => {
      const active = btn.getAttribute(attrName) === selectedValue;
      btn.classList.toggle('btn-primary', active);
      btn.classList.toggle('btn-outline', !active);
    });
  }

  function highlightPredio(predio) {
    document.querySelectorAll('#predio-grid [data-predio]').forEach((btn) => {
      const active = btn.dataset.predio === predio;
      btn.classList.toggle('btn-primary', active);
      btn.classList.toggle('btn-outline', !active);
    });
  }

  function enforceUppercase(ids) {
    (ids || []).forEach((id) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.addEventListener('input', () => {
        el.value = el.value.toUpperCase();
      });
    });
  }

  function initLoteInfoCards() {
    const closeAll = () => document.querySelectorAll('.js-lote-card').forEach((c) => c.classList.add('hidden'));
    document.querySelectorAll('.js-lote-info').forEach((btn) => {
      btn.addEventListener('click', (ev) => {
        ev.stopPropagation();
        const card = btn.parentElement?.querySelector('.js-lote-card');
        if (!card) return;
        const isOpen = !card.classList.contains('hidden');
        closeAll();
        if (!isOpen) card.classList.remove('hidden');
      });
    });
    document.addEventListener('click', (ev) => {
      if (!ev.target.closest('.js-lote-card') && !ev.target.closest('.js-lote-info')) closeAll();
    });
  }

  function validateLoteByMarca(marca, modelo, lote) {
    const brand = (marca || '').trim().toUpperCase();
    const model = (modelo || '').trim().toUpperCase().replace(/\s+/g, '');
    const lot = (lote || '').trim().toUpperCase();

    if (!lot) return 'Lote e obrigatorio.';

    if (brand.includes('HYUNDAI')) {
      return 'Lancamentos para Hyundai estao bloqueados.';
    }

    if (brand.includes('CHERY')) {
      const re1 = /^[CB]T1[AE89]\d{8}$/;
      const re2 = /^C\d{8}$/;

      if (!re1.test(lot) && !re2.test(lot)) {
        return 'Lote invalido para Chery. Use formato CT1Y######## ou C########.';
      }
      return '';
    }

    return '';
  }

  function selectPeca(item) {
    state.selected = item;
    showStep('predio');
  }

  function updateSummary() {
    const set = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.textContent = val;
    };
    const trabalhoLabel = state.trabalho === 'retrabalho' ? 'Retrabalho' : state.trabalho === 'inspecao' ? 'Inspecao' : '-';
    set('sum-trabalho', trabalhoLabel);
    set('sum-marca', state.marca || '-');
    set('sum-modelo', state.modelo || '-');
    set('sum-versao', state.versao || '-');
    set('sum-predio', state.predio || '-');
    set('sum-pn', state.selected?.part_number || '-');
    set('sum-name', state.selected?.part_name || '-');
  }

  function validateWizard() {
    if (!state.trabalho) return 'Selecione o trabalho';
    if (!state.marca) return 'Selecione a marca';
    if (!state.modelo) return 'Selecione o modelo';
    if (!state.versao) return 'Selecione a versao';
    if (!state.selected) return 'Selecione a peca';
    if (!state.predio) return 'Selecione o predio';
    const qtd = Number(document.getElementById('input-qtd')?.value || 0);
    const qtdNg = Number(document.getElementById('input-qtd-ng')?.value || 0);
    if (!Number.isInteger(qtd) || qtd < 0 || !Number.isInteger(qtdNg) || qtdNg < 0) {
      return 'Quantidade e QTD NG devem ser números inteiros iguais ou maiores que zero';
    }
    if (qtd === 0 && qtdNg === 0) return 'Informe uma quantidade ou uma QTD NG maior que zero';
    return '';
  }

  async function handleSubmit(ev) {
    ev.preventDefault();
    hideAlerts();
    const error = validateWizard();
    if (error) return showError(error);

    const payload = {
      part_number: state.selected.part_number,
      part_name: state.selected.part_name,
      predio: state.predio,
      qtd: document.getElementById('input-qtd')?.value || '0',
      lote: (document.getElementById('input-lote')?.value || '').toUpperCase(),
      lote_case: (document.getElementById('input-case')?.value || '').toUpperCase(),
      qtd_ng: document.getElementById('input-qtd-ng')?.value || '0',
      problema: document.getElementById('input-problema')?.value || '',
      tipo: state.trabalho === 'retrabalho' ? 'Retrabalho' : 'Inspecao',
      trabalho: state.trabalho,
      marca: state.marca,
      carro: state.modelo,
      versao: state.versao,
    };

    const loteErr = validateLoteByMarca(state.marca, state.modelo, payload.lote);
    if (loteErr) return showError(loteErr);

    try {
      const res = await fetch('/sqe/registros/amostrais', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const js = await res.json();
      if (!res.ok || !js.ok) throw new Error(js.error || 'Falha ao salvar.');
      showSuccess();
      resetWizard();
    } catch (err) {
      console.error(err);
      showError(err.message || 'Erro ao salvar.');
    }
  }

  function resetWizard() {
    state.trabalho = null;
    state.marca = null;
    state.modelo = null;
    state.versao = null;
    state.predio = null;
    state.selected = null;
    state.versionRows = [];
    state.page = 1;

    highlightPredio(null);

    ['input-qtd', 'input-lote', 'input-case', 'input-qtd-ng', 'input-problema', 'peca-search'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.value = '';
    });

    const modeloGrid = document.getElementById('modelo-grid');
    if (modeloGrid) modeloGrid.innerHTML = '';
    const versaoGrid = document.getElementById('versao-grid');
    if (versaoGrid) versaoGrid.innerHTML = '';

    document.getElementById('modelo-empty')?.classList.add('hidden');
    document.getElementById('versao-empty')?.classList.add('hidden');

    updateSummary();
    showStep('trabalho');
  }

  function hideAlerts() {
    document.getElementById('form-alert')?.classList.add('hidden');
    document.getElementById('form-success')?.classList.add('hidden');
  }

  function showError(msg) {
    const box = document.getElementById('form-alert');
    const text = document.getElementById('form-alert-text');
    if (text) text.textContent = msg;
    if (box) box.classList.remove('hidden');
  }

  function showSuccess() {
    const box = document.getElementById('form-success');
    if (box) box.classList.remove('hidden');
  }

  function toggle(el, show) {
    if (!el) return;
    el.classList.toggle('hidden', !show);
  }
})();
