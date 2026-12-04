document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('subpartes-cadastro-root');
  if (!root) return;

  const modelosUrl = root.dataset.modelosUrl || '';
  const versoesUrl = root.dataset.versoesUrl || '';
  const pecasUrl = root.dataset.pecasUrl || '';
  const saveUrl = root.dataset.saveUrl || '';
  const brandOptions = JSON.parse(document.getElementById('subpartes-brand-options')?.textContent || '[]');

  const screens = {
    marca: document.getElementById('sp-screen-marca'),
    veiculo: document.getElementById('sp-screen-veiculo'),
    versao: document.getElementById('sp-screen-versao'),
    peca: document.getElementById('sp-screen-peca'),
    form: document.getElementById('sp-screen-form'),
  };

  const steps = {
    marca: document.getElementById('sp-step-marca'),
    veiculo: document.getElementById('sp-step-veiculo'),
    versao: document.getElementById('sp-step-versao'),
    peca: document.getElementById('sp-step-peca'),
    form: document.getElementById('sp-step-form'),
  };

  const els = {
    marcaGrid: document.getElementById('sp-marca-grid'),
    veiculoGrid: document.getElementById('sp-veiculo-grid'),
    veiculoEmpty: document.getElementById('sp-veiculo-empty'),
    versaoGrid: document.getElementById('sp-versao-grid'),
    versaoEmpty: document.getElementById('sp-versao-empty'),
    pecaSearch: document.getElementById('sp-peca-search'),
    pecaPrev: document.getElementById('sp-peca-prev'),
    pecaNext: document.getElementById('sp-peca-next'),
    pecaPageInfo: document.getElementById('sp-peca-page-info'),
    pecaList: document.getElementById('sp-peca-list'),
    pecaEmpty: document.getElementById('sp-peca-empty'),
    partNumber: document.getElementById('sp-part-number'),
    partName: document.getElementById('sp-part-name'),
    subName: document.getElementById('sp-sub-name'),
    foto: document.getElementById('sp-foto'),
    saveBtn: document.getElementById('sp-save-btn'),
    formError: document.getElementById('sp-form-error'),
    formSuccess: document.getElementById('sp-form-success'),
    sumBrand: document.getElementById('sp-summary-brand'),
    sumModel: document.getElementById('sp-summary-model'),
    sumVersion: document.getElementById('sp-summary-version'),
    sumPart: document.getElementById('sp-summary-part'),
    backVeiculo: document.getElementById('sp-back-veiculo'),
    backVersao: document.getElementById('sp-back-versao'),
    backPeca: document.getElementById('sp-back-peca'),
    backForm: document.getElementById('sp-back-form'),
  };

  const state = {
    marca: null,
    marcaLabel: '',
    modelo: null,
    modeloLabel: '',
    versao: null,
    versaoLabel: '',
    peca: null,
    pecas: [],
    pecaPagination: {
      limit: 24,
      offset: 0,
      total: 0,
      query: '',
    },
  };

  const modelImageMap = {
    tiggo5: 'tiggo5.png',
    tiggo7: 'tiggo7.png',
    tiggo8: 'tiggo8.png',
    s202: 'S202.png',
    c928: 'C928.png',
    hr: 'HR.png',
    tucson: 'tucson.png',
  };

  function showToast(type, message) {
    if (window.showToast) {
      window.showToast(type, message);
      return;
    }
    alert(message);
  }

  function setStep(current) {
    const order = ['marca', 'veiculo', 'versao', 'peca', 'form'];
    const currentIndex = order.indexOf(current);

    order.forEach((name, index) => {
      screens[name]?.classList.toggle('hidden', name !== current);
      steps[name]?.classList.toggle('step-primary', index <= currentIndex);
    });
  }

  function hideAlerts() {
    if (els.formError) {
      els.formError.classList.add('hidden');
      els.formError.textContent = '';
    }
    if (els.formSuccess) {
      els.formSuccess.classList.add('hidden');
      els.formSuccess.textContent = '';
    }
  }

  function showError(message) {
    if (!els.formError) return;
    els.formError.classList.remove('hidden');
    els.formError.textContent = message;
  }

  function showSuccess(message) {
    if (!els.formSuccess) return;
    els.formSuccess.classList.remove('hidden');
    els.formSuccess.textContent = message;
  }

  function imageNode(src, alt) {
    const img = document.createElement('img');
    img.src = src;
    img.alt = alt;
    img.className = 'w-20 h-20 object-contain';
    img.onerror = () => img.remove();
    return img;
  }

  function renderBrands() {
    if (!els.marcaGrid) return;
    els.marcaGrid.innerHTML = '';

    brandOptions.forEach((brand) => {
      const key = String(brand.key || '').toLowerCase();
      const label = String(brand.label || key);

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn relative h-auto min-h-0 py-4 px-4 flex flex-col gap-2 items-center justify-center';
      btn.appendChild(imageNode(`/static/img/brands/${key}.png`, label));

      const text = document.createElement('span');
      text.className = 'font-semibold';
      text.textContent = label;
      btn.appendChild(text);
      if (window.QAPPJobStatus?.createBadge) btn.appendChild(window.QAPPJobStatus.createBadge(brand.status || 'producao'));

      btn.addEventListener('click', async () => {
        state.marca = key;
        state.marcaLabel = label;
        state.modelo = null;
        state.versao = null;
        state.peca = null;
        await loadVeiculos();
        setStep('veiculo');
      });

      els.marcaGrid.appendChild(btn);
    });
  }

  async function loadVeiculos() {
    if (!modelosUrl || !state.marca || !els.veiculoGrid) return;
    els.veiculoGrid.innerHTML = '<span class="loading loading-spinner"></span>';
    els.veiculoEmpty?.classList.add('hidden');

    try {
      const url = new URL(modelosUrl, window.location.origin);
      url.searchParams.set('marca', state.marca);

      const res = await fetch(url.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const data = await res.json().catch(() => ({ ok: false }));
      if (!res.ok || !data.ok) throw new Error(data.error || `Erro HTTP ${res.status}`);

      const items = Array.isArray(data.items) ? data.items : [];
      if (!items.length) {
        els.veiculoGrid.innerHTML = '';
        els.veiculoEmpty?.classList.remove('hidden');
        return;
      }

      els.veiculoGrid.innerHTML = '';
      items.forEach((item) => {
        const key = String(item.key || '');
        const label = String(item.label || key);
        const imageFile = modelImageMap[key] || '';

        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'btn relative h-auto min-h-0 py-4 px-4 flex flex-col gap-2 items-center justify-center';
        if (imageFile) {
          btn.appendChild(imageNode(`/static/img/cars/${imageFile}`, label));
        }

        const text = document.createElement('span');
        text.className = 'font-semibold';
        text.textContent = label;
        btn.appendChild(text);
        if (window.QAPPJobStatus?.createBadge) btn.appendChild(window.QAPPJobStatus.createBadge(item.status || 'producao'));

        btn.addEventListener('click', async () => {
          state.modelo = key;
          state.modeloLabel = label;
          state.versao = null;
          state.peca = null;
          await loadVersoes();
          setStep('versao');
        });

        els.veiculoGrid.appendChild(btn);
      });
    } catch (error) {
      els.veiculoGrid.innerHTML = `<div class="alert alert-error">${error.message || 'Erro ao carregar veículos.'}</div>`;
    }
  }

  async function loadVersoes() {
    if (!versoesUrl || !state.marca || !state.modelo || !els.versaoGrid) return;
    els.versaoGrid.innerHTML = '<span class="loading loading-spinner"></span>';
    els.versaoEmpty?.classList.add('hidden');

    try {
      const url = new URL(versoesUrl, window.location.origin);
      url.searchParams.set('marca', state.marca);
      url.searchParams.set('modelo', state.modelo);

      const res = await fetch(url.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const data = await res.json().catch(() => ({ ok: false }));
      if (!res.ok || !data.ok) throw new Error(data.error || `Erro HTTP ${res.status}`);

      const items = Array.isArray(data.items) ? data.items : [];
      if (!items.length) {
        els.versaoGrid.innerHTML = '';
        els.versaoEmpty?.classList.remove('hidden');
        return;
      }

      els.versaoGrid.innerHTML = '';
      items.forEach((item) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'btn relative h-auto min-h-0 py-4 pl-4 pr-28 justify-start text-left';
        btn.textContent = String(item.label || item.key || '');
        if (window.QAPPJobStatus?.createBadge) btn.appendChild(window.QAPPJobStatus.createBadge(item.status || 'producao'));

        btn.addEventListener('click', async () => {
          state.versao = String(item.key || '');
          state.versaoLabel = String(item.label || state.versao);
          state.peca = null;
          state.pecaPagination.offset = 0;
          state.pecaPagination.query = '';
          if (els.pecaSearch) els.pecaSearch.value = '';
          await loadPecas({ resetOffset: true, query: '' });
          setStep('peca');
        });

        els.versaoGrid.appendChild(btn);
      });
    } catch (error) {
      els.versaoGrid.innerHTML = `<div class="alert alert-error">${error.message || 'Erro ao carregar versões.'}</div>`;
    }
  }

  function renderPecas() {
    if (!els.pecaList) return;
    const filtered = Array.isArray(state.pecas) ? state.pecas : [];

    els.pecaList.innerHTML = '';
    els.pecaEmpty?.classList.toggle('hidden', filtered.length > 0);
    if (!filtered.length) return;

    filtered.forEach((item) => {
      const card = document.createElement('div');
      card.className = 'card bg-base-200 border border-base-300 shadow-sm';

      const imageUrl = String(item.imagem_url || '').trim();
      const imageSrc = imageUrl ? (imageUrl.startsWith('http') ? imageUrl : `/${imageUrl}`) : '';
      const partNumber = String(item.part_number || '');
      const partName = String(item.part_name || '');

      card.innerHTML = `
        <div class="card-body p-3">
          <div class="flex items-center gap-3">
            <div class="w-16 h-16 rounded bg-base-300 flex items-center justify-center overflow-hidden js-piece-image"></div>
            <div class="min-w-0 flex-1">
              <div class="font-semibold truncate" title="${partNumber}">${partNumber}</div>
              <div class="text-sm truncate" title="${partName}">${partName || 'Sem nome'}</div>
            </div>
            <button type="button" class="btn btn-primary btn-sm js-piece-select">Selecionar</button>
          </div>
        </div>
      `;

      const imageWrap = card.querySelector('.js-piece-image');
      if (imageWrap) {
        if (imageSrc) {
          const img = imageNode(imageSrc, partName || partNumber);
          img.className = 'w-full h-full object-cover';
          imageWrap.appendChild(img);
        } else {
          imageWrap.innerHTML = '<span class="text-xs text-base-content/70">Sem foto</span>';
        }
      }

      card.querySelector('.js-piece-select')?.addEventListener('click', () => {
        state.peca = item;
        fillFormSummary();
        setStep('form');
      });

      els.pecaList.appendChild(card);
    });
  }

  function updatePecaPaginationControls() {
    const pageSize = Number(state.pecaPagination.limit || 24);
    const offset = Number(state.pecaPagination.offset || 0);
    const total = Number(state.pecaPagination.total || 0);
    const currentPage = Math.floor(offset / pageSize) + 1;
    const totalPages = Math.max(Math.ceil(total / pageSize), 1);

    if (els.pecaPageInfo) {
      const shownFrom = total > 0 ? offset + 1 : 0;
      const shownTo = Math.min(offset + pageSize, total);
      els.pecaPageInfo.textContent = `Página ${currentPage} de ${totalPages} (${shownFrom}-${shownTo} de ${total})`;
    }

    if (els.pecaPrev) {
      els.pecaPrev.disabled = offset <= 0;
    }
    if (els.pecaNext) {
      els.pecaNext.disabled = (offset + pageSize) >= total;
    }
  }

  async function loadPecas(options = {}) {
    if (!pecasUrl || !state.marca || !state.modelo || !state.versao || !els.pecaList) return;
    const resetOffset = !!options.resetOffset;
    if (resetOffset) {
      state.pecaPagination.offset = 0;
    }
    if (typeof options.offset === 'number' && options.offset >= 0) {
      state.pecaPagination.offset = options.offset;
    }
    if (typeof options.query === 'string') {
      state.pecaPagination.query = options.query;
    }

    els.pecaList.innerHTML = '<span class="loading loading-spinner"></span>';
    els.pecaEmpty?.classList.add('hidden');
    updatePecaPaginationControls();

    try {
      const url = new URL(pecasUrl, window.location.origin);
      url.searchParams.set('marca', state.marca);
      url.searchParams.set('modelo', state.modelo);
      url.searchParams.set('versao', state.versao);
      url.searchParams.set('limit', String(state.pecaPagination.limit));
      url.searchParams.set('offset', String(state.pecaPagination.offset));
      if (state.pecaPagination.query) {
        url.searchParams.set('q', state.pecaPagination.query);
      }

      const res = await fetch(url.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const data = await res.json().catch(() => ({ ok: false }));
      if (!res.ok || !data.ok) throw new Error(data.error || `Erro HTTP ${res.status}`);

      state.pecas = Array.isArray(data.items) ? data.items : [];
      state.pecaPagination.total = Number(data.total || 0);
      state.pecaPagination.limit = Number(data.limit || state.pecaPagination.limit || 24);
      state.pecaPagination.offset = Number(data.offset || 0);
      renderPecas();
      updatePecaPaginationControls();
    } catch (error) {
      els.pecaList.innerHTML = `<div class="alert alert-error">${error.message || 'Erro ao carregar peças.'}</div>`;
      state.pecaPagination.total = 0;
      updatePecaPaginationControls();
    }
  }

  function fillFormSummary() {
    const partNumber = String(state.peca?.part_number || '');
    const partName = String(state.peca?.part_name || '');

    if (els.sumBrand) els.sumBrand.textContent = `Marca: ${state.marcaLabel || '-'}`;
    if (els.sumModel) els.sumModel.textContent = `Veículo: ${state.modeloLabel || '-'}`;
    if (els.sumVersion) els.sumVersion.textContent = `Versão: ${state.versaoLabel || '-'}`;
    if (els.sumPart) els.sumPart.textContent = `Part Number: ${partNumber || '-'}`;

    if (els.partNumber) els.partNumber.value = partNumber;
    if (els.partName) els.partName.value = partName;
    if (els.subName) els.subName.value = '';
    if (els.foto) els.foto.value = '';

    hideAlerts();
  }

  async function saveSubParte() {
    if (!saveUrl || !state.peca) return;
    hideAlerts();

    const subName = String(els.subName?.value || '').trim();

    if (!subName) {
      showError('Sub Name é obrigatório.');
      return;
    }

    const formData = new FormData();
    formData.set('marca', state.marca || '');
    formData.set('modelo', state.modelo || '');
    formData.set('versao', state.versao || '');
    formData.set('part_number', String(state.peca.part_number || ''));
    formData.set('part_name', String(state.peca.part_name || ''));
    formData.set('sub_name', subName);

    const file = els.foto?.files?.[0];
    if (file) {
      formData.set('foto', file, file.name);
    }

    if (els.saveBtn) els.saveBtn.disabled = true;
    try {
      const res = await fetch(saveUrl, {
        method: 'POST',
        body: formData,
        credentials: 'same-origin',
      });
      const data = await res.json().catch(() => ({ ok: false }));
      if (!res.ok || !data.ok) throw new Error(data.error || `Erro HTTP ${res.status}`);

      showSuccess(`${data.message || 'Cadastro realizado.'} Sub Number: ${data.sub_number || '-'}`);
      showToast('success', data.message || 'Sub-parte cadastrada com sucesso.');
      if (els.subName) els.subName.value = '';
      if (els.foto) els.foto.value = '';
    } catch (error) {
      showError(error.message || 'Erro ao salvar sub-parte.');
      showToast('error', error.message || 'Erro ao salvar sub-parte.');
    } finally {
      if (els.saveBtn) els.saveBtn.disabled = false;
    }
  }

  els.backVeiculo?.addEventListener('click', () => setStep('marca'));
  els.backVersao?.addEventListener('click', () => setStep('veiculo'));
  els.backPeca?.addEventListener('click', () => setStep('versao'));
  els.backForm?.addEventListener('click', () => setStep('peca'));
  if (els.pecaSearch) {
    let searchTimer = null;
    els.pecaSearch.addEventListener('input', () => {
      clearTimeout(searchTimer);
      const query = String(els.pecaSearch?.value || '').trim();
      searchTimer = setTimeout(() => {
        loadPecas({ resetOffset: true, query });
      }, 250);
    });
  }

  els.pecaPrev?.addEventListener('click', () => {
    const nextOffset = Math.max(0, Number(state.pecaPagination.offset || 0) - Number(state.pecaPagination.limit || 24));
    loadPecas({ offset: nextOffset });
  });

  els.pecaNext?.addEventListener('click', () => {
    const currentOffset = Number(state.pecaPagination.offset || 0);
    const nextOffset = currentOffset + Number(state.pecaPagination.limit || 24);
    if (nextOffset >= Number(state.pecaPagination.total || 0)) return;
    loadPecas({ offset: nextOffset });
  });

  els.saveBtn?.addEventListener('click', saveSubParte);

  renderBrands();
  setStep('marca');
  updatePecaPaginationControls();
});
