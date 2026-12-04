document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('bd-cadastro-nc-root');
  if (!root) return;

  const createUrl = root.dataset.createUrl || '';
  const listUrl = root.dataset.listUrl || '';
  const translateUrl = root.dataset.translateUrl || '';
  const staticRoot = root.dataset.staticRoot || '/static/';
  const canDeleteNc = root.dataset.canDeleteNc === '1';
  const deleteUrlTemplate = root.dataset.deleteUrlTemplate || '';
  const catalog = JSON.parse(document.getElementById('bd-cadastro-nc-catalog')?.textContent || '{}');

  const fixedBrands = [
    { value: 'chery', label: 'Chery' },
    { value: 'changan', label: 'Changan' },
  ];

  const screens = {
    menu: document.getElementById('nc-screen-menu'),
    list: document.getElementById('nc-screen-list'),
    create: document.getElementById('nc-screen-create'),
  };

  const stages = {
    brand: document.getElementById('nc-stage-brand'),
    car: document.getElementById('nc-stage-car'),
    version: document.getElementById('nc-stage-version'),
    form: document.getElementById('nc-stage-form'),
  };

  const openCreateBtn = document.getElementById('nc-open-create');
  const openListBtn = document.getElementById('nc-open-list');
  const backMenuFromListBtn = document.getElementById('nc-back-menu-from-list');
  const backMenuFromCreateBtn = document.getElementById('nc-back-menu-from-create');
  const backToBrandBtn = document.getElementById('nc-back-to-brand');
  const backToCarBtn = document.getElementById('nc-back-to-car');
  const backToVersionBtn = document.getElementById('nc-back-to-version');

  const createCopy = document.getElementById('nc-create-copy');
  const brandButtons = Array.from(root.querySelectorAll('[data-brand-choice]'));
  const carOptions = document.getElementById('nc-car-options');
  const versionOptions = document.getElementById('nc-version-options');

  const currentBrand = document.getElementById('nc-current-brand');
  const currentCar = document.getElementById('nc-current-car');
  const currentVersion = document.getElementById('nc-current-version');
  const targetTable = document.getElementById('nc-target-table');
  const summaryBrand = document.getElementById('nc-summary-brand');
  const summaryCar = document.getElementById('nc-summary-car');
  const summaryVersion = document.getElementById('nc-summary-version');
  const summaryTable = document.getElementById('nc-summary-table');
  const confirmCard = document.getElementById('nc-confirm-card');
  const formStatus = document.getElementById('nc-form-status');

  const listaMarca = document.getElementById('nc-lista-marca');
  const listaSearch = document.getElementById('nc-lista-search');
  const listaRefresh = document.getElementById('nc-lista-refresh');
  const listaBody = document.getElementById('nc-lista-body');
  const listaStatus = document.getElementById('nc-lista-status');
  const listaCount = document.getElementById('nc-lista-count');

  const submitBtn = document.getElementById('nc-submit');
  const fields = {
    seq: document.getElementById('nc-seq'),
    data_it: document.getElementById('nc-data-it'),
    predio: document.getElementById('nc-predio'),
    aps: document.getElementById('nc-aps'),
    titulo_op: document.getElementById('nc-titulo-op'),
    part_number: document.getElementById('nc-part-number'),
    part_name: document.getElementById('nc-part-name'),
    part_name_eng: document.getElementById('nc-part-name-eng'),
    estacao: document.getElementById('nc-estacao'),
    lado: document.getElementById('nc-lado'),
    grupo_envio: document.getElementById('nc-grupo-envio'),
    range: document.getElementById('nc-range'),
    qtd_carro: document.getElementById('nc-qtd-carro'),
    imagem_url: document.getElementById('nc-imagem-url'),
    grau_peca: document.getElementById('nc-grau-peca'),
  };

  const state = {
    screen: 'menu',
    stage: 'brand',
    brand: '',
    car: '',
    version: '',
  };
  const listColumnCount = canDeleteNc ? 11 : 10;

  const brandImageMap = {
    chery: `${staticRoot}img/brands/chery.png`,
    changan: `${staticRoot}img/brands/changan.png`,
  };

  const carImageMap = {
    tiggo5: `${staticRoot}img/cars/tiggo5.png`,
    tiggo7: `${staticRoot}img/cars/tiggo7.png`,
    tiggo8: `${staticRoot}img/cars/tiggo8.png`,
    s202: `${staticRoot}img/cars/S202.png`,
    c928: `${staticRoot}img/cars/C928.png`,
    c655: `${staticRoot}img/brands/changan.png`,
  };

  function showToast(kind, message) {
    if (window.showToast) {
      window.showToast(kind, message);
      return;
    }
    alert(message);
  }

  function safeText(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function emptyText(value, fallback = '-') {
    const text = String(value == null ? '' : value).trim();
    return text || fallback;
  }

  function setStatus(element, message, tone = 'info') {
    if (!element) return;
    if (!message) {
      element.className = 'nc-status hidden';
      element.textContent = '';
      return;
    }
    element.className = `nc-status is-${tone}`;
    element.textContent = message;
  }

  function availableBrands() {
    const known = fixedBrands.filter((item) => catalog[item.value]);
    if (known.length) return known;
    return Object.keys(catalog || {}).map((value) => ({ value, label: value.charAt(0).toUpperCase() + value.slice(1) }));
  }

  function brandLabel(value) {
    const match = availableBrands().find((item) => item.value === value);
    return match ? match.label : value;
  }

  function brandImage(value) {
    return brandImageMap[String(value || '').trim().toLowerCase()] || `${staticRoot}img/brands/chery.png`;
  }

  function normalizeCarKey(value) {
    return String(value || '')
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '');
  }

  function carImage(value) {
    return carImageMap[normalizeCarKey(value)] || brandImage(state.brand);
  }

  function deleteUrlForRow(brand, rowId) {
    if (!deleteUrlTemplate) return '';
    return deleteUrlTemplate
      .replace('__brand__', encodeURIComponent(String(brand || '').trim().toLowerCase()))
      .replace('123456789', encodeURIComponent(String(rowId || '')));
  }

  function toneClassForBrand(value) {
    const normalized = String(value || '').trim().toLowerCase();
    if (normalized === 'chery') return 'tone-chery';
    if (normalized === 'changan') return 'tone-changan';
    return 'tone-neutral';
  }

  function currentTableName() {
    return state.brand ? `job_nc_${state.brand}` : '-';
  }

  function carsForBrand() {
    return state.brand && catalog[state.brand] && catalog[state.brand].cars
      ? Object.keys(catalog[state.brand].cars)
      : [];
  }

  function versionsForSelection() {
    return state.brand && state.car && catalog[state.brand] && catalog[state.brand].cars
      ? (catalog[state.brand].cars[state.car] || [])
      : [];
  }

  function fillBrandFilter() {
    if (!listaMarca) return;
    const options = ['<option value="">Selecione a marca</option>'];
    availableBrands().forEach((item) => {
      options.push(`<option value="${safeText(item.value)}">${safeText(item.label)}</option>`);
    });
    listaMarca.innerHTML = options.join('');
  }

  function updateSelectionSummary() {
    const brandText = state.brand ? brandLabel(state.brand) : '-';
    const carText = state.car || '-';
    const versionText = state.version || '-';
    const tableText = currentTableName();

    if (currentBrand) currentBrand.textContent = brandText;
    if (currentCar) currentCar.textContent = carText;
    if (currentVersion) currentVersion.textContent = versionText;
    if (targetTable) targetTable.textContent = tableText;
    if (summaryBrand) summaryBrand.textContent = brandText;
    if (summaryCar) summaryCar.textContent = carText;
    if (summaryVersion) summaryVersion.textContent = versionText;
    if (summaryTable) summaryTable.textContent = tableText;
  }

  function renderBrandButtons() {
    brandButtons.forEach((button) => {
      const value = button.dataset.brandChoice || '';
      const exists = Boolean(catalog[value]);
      button.disabled = !exists;
      button.classList.toggle('hidden', !exists);
      button.classList.add('relative');
      button.querySelector('[data-job-status-badge]')?.remove();
      if (exists && window.QAPPJobStatus?.createBadge) {
        button.appendChild(window.QAPPJobStatus.createBadge(catalog[value].status || 'producao'));
      }
      button.classList.toggle('is-selected', state.brand === value);
    });
  }

  function renderCars() {
    if (!carOptions) return;
    const cars = carsForBrand();
    if (!cars.length) {
      carOptions.innerHTML = '<div class="nc-empty">Nenhum carro encontrado para a marca selecionada.</div>';
      return;
    }
    const toneClass = toneClassForBrand(state.brand);
    carOptions.innerHTML = cars.map((car) => `
      <button type="button" class="nc-choice-btn nc-card-btn relative ${toneClass}${state.car === car ? ' is-selected' : ''}" data-car-choice="${safeText(car)}">
        <span class="nc-choice-media">
          <img src="${safeText(carImage(car))}" alt="${safeText(car)}" class="nc-choice-image" loading="lazy" onerror="this.onerror=null;this.src='${safeText(brandImage(state.brand))}';">
        </span>
        <span class="nc-choice-label">${safeText(car)}</span>
        <span class="badge badge-sm absolute right-2 top-2 z-10 font-semibold ${(catalog[state.brand]?.car_statuses?.[car]?.status || 'producao') === 'phase_out' ? 'badge-warning' : 'badge-success'}">${safeText(catalog[state.brand]?.car_statuses?.[car]?.status_label || 'Produção')}</span>
      </button>
    `).join('');

    carOptions.querySelectorAll('[data-car-choice]').forEach((button) => {
      button.addEventListener('click', () => {
        state.car = button.dataset.carChoice || '';
        state.version = '';
        if (fields.titulo_op) fields.titulo_op.value = state.car;
        updateSelectionSummary();
        showCreateStage('version');
      });
    });
  }

  function renderVersions() {
    if (!versionOptions) return;
    const versions = versionsForSelection();
    if (!versions.length) {
      versionOptions.innerHTML = '<div class="nc-empty">Nenhuma versão encontrada para o carro selecionado.</div>';
      return;
    }
    const toneClass = toneClassForBrand(state.brand);
    versionOptions.innerHTML = versions.map((version) => `
      <button type="button" class="nc-choice-btn relative pr-28 ${toneClass}${state.version === version ? ' is-selected' : ''}" data-version-choice="${safeText(version)}">
        ${safeText(version)}
        <span class="badge badge-sm absolute right-2 top-2 z-10 font-semibold ${(catalog[state.brand]?.version_statuses?.[state.car]?.[version]?.status || 'producao') === 'phase_out' ? 'badge-warning' : 'badge-success'}">${safeText(catalog[state.brand]?.version_statuses?.[state.car]?.[version]?.status_label || 'Produção')}</span>
      </button>
    `).join('');

    versionOptions.querySelectorAll('[data-version-choice]').forEach((button) => {
      button.addEventListener('click', () => {
        state.version = button.dataset.versionChoice || '';
        updateSelectionSummary();
        showCreateStage('form');
      });
    });
  }

  function showScreen(screen) {
    state.screen = screen;
    Object.entries(screens).forEach(([key, element]) => {
      element?.classList.toggle('hidden', key !== screen);
    });
  }

  function showCreateStage(stage) {
    state.stage = stage;
    Object.entries(stages).forEach(([key, element]) => {
      element?.classList.toggle('hidden', key !== stage);
    });

    if (createCopy) {
      if (stage === 'brand') createCopy.textContent = 'Selecione a marca.';
      if (stage === 'car') createCopy.textContent = 'Selecione o carro.';
      if (stage === 'version') createCopy.textContent = 'Selecione a versão.';
      if (stage === 'form') createCopy.textContent = 'Preencha e salve.';
    }

    renderBrandButtons();
    updateSelectionSummary();
    if (stage === 'car') renderCars();
    if (stage === 'version') renderVersions();
    if (stage === 'form') fields.part_number?.focus?.();
  }

  function clearFormFields() {
    if (fields.seq) fields.seq.value = '';
    if (fields.predio) fields.predio.value = '';
    if (fields.aps) fields.aps.value = '';
    if (fields.part_number) fields.part_number.value = '';
    if (fields.part_name) fields.part_name.value = '';
    if (fields.part_name_eng) fields.part_name_eng.value = '';
    if (fields.estacao) fields.estacao.value = '';
    if (fields.lado) fields.lado.value = '';
    if (fields.range) fields.range.value = '';
    if (fields.qtd_carro) fields.qtd_carro.value = '0';
    if (fields.imagem_url) fields.imagem_url.value = '';
    if (fields.data_it) fields.data_it.value = new Date().toISOString().slice(0, 10);
    if (fields.grau_peca) fields.grau_peca.value = 'NC';
    if (fields.titulo_op) fields.titulo_op.value = '';
    if (fields.grupo_envio) fields.grupo_envio.value = '';
  }

  function resetCreateFlow() {
    state.stage = 'brand';
    state.brand = '';
    state.car = '';
    state.version = '';
    clearFormFields();
    setStatus(formStatus, '');
    showCreateStage('brand');
  }

  async function translatePartName(value) {
    const text = String(value || '').trim();
    if (!text || !translateUrl || !fields.part_name_eng) {
      if (fields.part_name_eng) fields.part_name_eng.value = '';
      return;
    }
    try {
      const response = await fetch(translateUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify({ text, source: 'pt', target: 'en' }),
      });
      const data = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${response.status}`);
      }
      fields.part_name_eng.value = String(data.text_translated || '').trim();
    } catch (_error) {
      fields.part_name_eng.value = '';
    }
  }

  function validateCadastro() {
    if (!state.brand) {
      setStatus(formStatus, 'Selecione a marca antes de salvar.', 'error');
      showCreateStage('brand');
      return false;
    }
    if (!state.car) {
      setStatus(formStatus, 'Selecione o carro antes de salvar.', 'error');
      showCreateStage('car');
      return false;
    }
    if (!state.version) {
      setStatus(formStatus, 'Selecione a versão antes de salvar.', 'error');
      showCreateStage('version');
      return false;
    }
    if (!String(fields.part_number?.value || '').trim() || !String(fields.part_name?.value || '').trim()) {
      setStatus(formStatus, 'Part Number e Part Name são obrigatórios.', 'error');
      showCreateStage('form');
      showToast('error', 'Part Number e Part Name são obrigatórios.');
      return false;
    }
    return true;
  }

  async function submitCadastro() {
    if (!createUrl || !validateCadastro()) return;

    const payload = {
      marca: state.brand,
      carro: state.car,
      versao: state.version,
      seq: String(fields.seq?.value || '').trim(),
      data_it: String(fields.data_it?.value || '').trim(),
      predio: String(fields.predio?.value || '').trim(),
      aps: String(fields.aps?.value || '').trim(),
      titulo_op: String(fields.titulo_op?.value || '').trim(),
      part_number: String(fields.part_number?.value || '').trim(),
      part_name: String(fields.part_name?.value || '').trim(),
      part_name_eng: String(fields.part_name_eng?.value || '').trim(),
      estacao: String(fields.estacao?.value || '').trim(),
      lado: String(fields.lado?.value || '').trim(),
      grupo_envio: String(fields.grupo_envio?.value || '').trim(),
      range: String(fields.range?.value || '').trim(),
      qtd_carro: Number.parseInt(String(fields.qtd_carro?.value || '0'), 10) || 0,
      imagem_url: String(fields.imagem_url?.value || '').trim(),
      grau_peca: String(fields.grau_peca?.value || '').trim(),
    };

    const savedBrand = brandLabel(state.brand);
    const savedCar = state.car;
    const savedVersion = state.version;
    const savedTable = currentTableName();

    submitBtn.disabled = true;
    setStatus(formStatus, 'Salvando cadastro NC...', 'info');

    try {
      const response = await fetch(createUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify(payload),
      });
      const data = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${response.status}`);
      }

      if (listaMarca) listaMarca.value = payload.marca;

      const message = data.message || `Cadastro salvo em ${savedTable} para ${savedBrand} / ${savedCar} / ${savedVersion}.`;
      setStatus(confirmCard, message, 'success');
      showToast('success', message);
      resetCreateFlow();
      showScreen('menu');
    } catch (error) {
      setStatus(formStatus, String(error.message || 'Falha ao salvar cadastro NC.'), 'error');
      showToast('error', String(error.message || 'Falha ao salvar cadastro NC.'));
    } finally {
      submitBtn.disabled = false;
    }
  }

  async function deleteCadastroRow(brand, rowId) {
    if (!canDeleteNc || !deleteUrlTemplate) return;
    const safeBrand = String(brand || '').trim().toLowerCase();
    const safeRowId = Number.parseInt(String(rowId || ''), 10) || 0;
    if (!safeBrand || safeRowId <= 0) return;

    if (!window.confirm(`Excluir o registro ${safeRowId} da marca ${brandLabel(safeBrand)}?`)) {
      return;
    }

    listaStatus.textContent = 'Excluindo registro...';
    try {
      const response = await fetch(deleteUrlForRow(safeBrand, safeRowId), {
        method: 'DELETE',
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
      });
      const data = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${response.status}`);
      }
      showToast('success', data.message || 'Registro NC excluído com sucesso.');
      await loadCadastros();
    } catch (error) {
      listaStatus.textContent = String(error.message || '');
      showToast('error', String(error.message || 'Falha ao excluir registro NC.'));
    }
  }

  async function loadCadastros() {
    if (!listUrl || !listaBody || !listaStatus) return;

    const brandItems = availableBrands();
    if (listaMarca && !listaMarca.value && brandItems.length) {
      listaMarca.value = brandItems[0].value;
    }

    const marca = String(listaMarca?.value || '').trim();
    if (!marca) {
      listaBody.innerHTML = `<tr><td colspan="${listColumnCount}" class="text-center py-8 text-base-content/70">Selecione uma marca para visualizar os cadastros.</td></tr>`;
      listaStatus.textContent = '';
      if (listaCount) listaCount.textContent = '0 registro(s)';
      return;
    }

    const url = new URL(listUrl, window.location.origin);
    url.searchParams.set('marca', marca);

    const query = String(listaSearch?.value || '').trim();
    if (query) url.searchParams.set('q', query);
    url.searchParams.set('limit', '200');
    url.searchParams.set('offset', '0');

    listaBody.innerHTML = `<tr><td colspan="${listColumnCount}" class="text-center py-8 text-base-content/70">Carregando...</td></tr>`;

    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const data = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${response.status}`);
      }

      const items = Array.isArray(data.items) ? data.items : [];
      if (!items.length) {
        listaBody.innerHTML = `<tr><td colspan="${listColumnCount}" class="text-center py-8 text-base-content/70">Nenhum cadastro encontrado.</td></tr>`;
      } else {
        listaBody.innerHTML = items.map((row) => `
          <tr>
            <td>${safeText(emptyText(row.row_id, ''))}</td>
            <td>${safeText(emptyText(row.data_it))}</td>
            <td>${safeText(emptyText(row.marca_label || row.marca))}</td>
            <td>${safeText(emptyText(row.carro))}</td>
            <td>${safeText(emptyText(row.titulo_op))}</td>
            <td>${safeText(emptyText(row.part_number))}</td>
            <td>${safeText(emptyText(row.part_name))}</td>
            <td>${safeText(emptyText(row.part_name_eng))}</td>
            <td>${safeText(emptyText(row.versao))}</td>
            <td>${safeText(emptyText(row.grupo_envio))}</td>
            ${canDeleteNc ? `<td><button type="button" class="btn btn-error btn-xs" data-nc-delete-row="${safeText(row.row_id)}" data-nc-delete-brand="${safeText(row.marca || marca)}">Excluir</button></td>` : ''}
          </tr>
        `).join('');

        if (canDeleteNc) {
          listaBody.querySelectorAll('[data-nc-delete-row]').forEach((button) => {
            button.addEventListener('click', () => {
              deleteCadastroRow(button.dataset.ncDeleteBrand || marca, button.dataset.ncDeleteRow || '');
            });
          });
        }
      }

      listaStatus.textContent = `${items.length} registro(s) exibido(s) de ${data.total || 0}.`;
      if (listaCount) listaCount.textContent = `${items.length} registro(s)`;
    } catch (error) {
      listaBody.innerHTML = `<tr><td colspan="${listColumnCount}" class="text-center py-8 text-error">Erro ao carregar cadastros.</td></tr>`;
      listaStatus.textContent = String(error.message || '');
      if (listaCount) listaCount.textContent = 'Erro na consulta';
    }
  }

  brandButtons.forEach((button) => {
    button.addEventListener('click', () => {
      const brand = button.dataset.brandChoice || '';
      if (!catalog[brand]) return;
      state.brand = brand;
      state.car = '';
      state.version = '';
      if (fields.grupo_envio) fields.grupo_envio.value = brand.toUpperCase();
      if (fields.titulo_op) fields.titulo_op.value = '';
      updateSelectionSummary();
      showCreateStage('car');
    });
  });

  if (openCreateBtn) {
    openCreateBtn.addEventListener('click', () => {
      setStatus(confirmCard, '');
      resetCreateFlow();
      showScreen('create');
    });
  }

  if (openListBtn) {
    openListBtn.addEventListener('click', () => {
      showScreen('list');
      loadCadastros();
    });
  }

  if (backMenuFromListBtn) {
    backMenuFromListBtn.addEventListener('click', () => showScreen('menu'));
  }

  if (backMenuFromCreateBtn) {
    backMenuFromCreateBtn.addEventListener('click', () => {
      resetCreateFlow();
      showScreen('menu');
    });
  }

  if (backToBrandBtn) {
    backToBrandBtn.addEventListener('click', () => {
      state.car = '';
      state.version = '';
      if (fields.titulo_op) fields.titulo_op.value = '';
      updateSelectionSummary();
      showCreateStage('brand');
    });
  }

  if (backToCarBtn) {
    backToCarBtn.addEventListener('click', () => {
      state.version = '';
      updateSelectionSummary();
      showCreateStage('car');
    });
  }

  if (backToVersionBtn) {
    backToVersionBtn.addEventListener('click', () => showCreateStage('version'));
  }

  if (submitBtn) submitBtn.addEventListener('click', submitCadastro);

  if (fields.part_name) {
    let timer = null;
    fields.part_name.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(() => translatePartName(fields.part_name?.value || ''), 350);
    });
    fields.part_name.addEventListener('blur', () => translatePartName(fields.part_name?.value || ''));
  }

  if (listaMarca) listaMarca.addEventListener('change', loadCadastros);
  if (listaRefresh) listaRefresh.addEventListener('click', loadCadastros);
  if (listaSearch) {
    let timer = null;
    listaSearch.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(loadCadastros, 250);
    });
  }

  fillBrandFilter();
  resetCreateFlow();
  showScreen('menu');
});
