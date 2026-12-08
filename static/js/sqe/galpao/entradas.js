(function () {
  const root = document.getElementById('sqe-galpao-entradas-root');
  if (!root) return;

  const marcasUrl = root.dataset.marcasUrl;
  const carrosUrl = root.dataset.carrosUrl;
  const versoesUrl = root.dataset.versoesUrl;
  const pecasUrl = root.dataset.pecasUrl;
  const createIdmovUrl = root.dataset.createIdmovUrl;
  const registrosUrl = root.dataset.registrosUrl;
  const registrosExportUrl = root.dataset.registrosExportUrl;
  const registrosDeleteUrlTemplate = root.dataset.registrosDeleteUrlTemplate || '';
  const registrosUpdateUrlTemplate = root.dataset.registrosUpdateUrlTemplate || '';
  const entradaPecaDataUrl = root.dataset.entradaPecaDataUrl;
  const entradaPecaExportUrl = root.dataset.entradaPecaExportUrl;
  const cancelDataUrl = root.dataset.cancelDataUrl;
  const cancelUrlTemplate = root.dataset.cancelUrlTemplate || '';
  const isAdmin = root.dataset.isAdmin === 'true';
  const initialMode = ['criar-id', 'entrada-peca', 'registros', 'cancelar'].includes(root.dataset.initialMode)
    ? root.dataset.initialMode
    : 'launcher';

  const modeButtons = Array.from(document.querySelectorAll('[data-mode]'));
  const launcherScreen = document.getElementById('entradas-launcher-screen');
  const workspaceScreen = document.getElementById('entradas-workspace-screen');
  const workspaceKicker = document.getElementById('entradas-workspace-kicker');
  const workspaceTitle = document.getElementById('entradas-workspace-title');
  const workspaceCopy = document.getElementById('entradas-workspace-copy');
  const backBtn = document.getElementById('entradas-back-btn');
  const panelCriarId = document.getElementById('entradas-panel-criar-id');
  const panelEntradaPeca = document.getElementById('entradas-panel-entrada-peca');
  const panelRegistros = document.getElementById('entradas-panel-registros');
  const panelCancelar = document.getElementById('entradas-panel-cancelar');

  const stepBadge = document.getElementById('idmov-step-badge');
  const wizardFeedback = document.getElementById('idmov-feedback');
  const step1 = document.getElementById('idmov-step-1');
  const step2 = document.getElementById('idmov-step-2');
  const step3 = document.getElementById('idmov-step-3');
  const step4 = document.getElementById('idmov-step-4');
  const step5 = document.getElementById('idmov-step-5');
  const progressNodes = Array.from(document.querySelectorAll('[data-step-node]'));
  const selectionStrip = document.getElementById('idmov-selection-strip');
  const marcasGrid = document.getElementById('idmov-marcas-grid');
  const carrosGrid = document.getElementById('idmov-carros-grid');
  const versoesGrid = document.getElementById('idmov-versoes-grid');
  const pecasSearch = document.getElementById('idmov-pecas-search');
  const pecasPageSize = document.getElementById('idmov-pecas-page-size');
  const pecasBody = document.getElementById('idmov-pecas-body');
  const pecasPageLabel = document.getElementById('idmov-pecas-page-label');
  const pecasFirstBtn = document.getElementById('idmov-pecas-first');
  const pecasPrevBtn = document.getElementById('idmov-pecas-prev');
  const pecasNextBtn = document.getElementById('idmov-pecas-next');
  const pecasLastBtn = document.getElementById('idmov-pecas-last');
  const step2BackBtn = document.getElementById('idmov-step2-back');
  const step3BackBtn = document.getElementById('idmov-step3-back');
  const step4BackBtn = document.getElementById('idmov-step4-back');
  const step5BackBtn = document.getElementById('idmov-step5-back');
  const selectedResume = document.getElementById('idmov-selected-resume');
  const createForm = document.getElementById('idmov-create-form');
  const motivoInput = document.getElementById('idmov-motivo');
  const qtdInput = document.getElementById('idmov-qtd');
  const createSubmitBtn = document.getElementById('idmov-create-submit');
  const createSuccessModal = document.getElementById('idmov-success-modal');
  const createSuccessMessage = document.getElementById('idmov-success-message');
  const createSuccessSummary = document.getElementById('idmov-success-summary');
  const createSuccessCode = document.getElementById('idmov-success-code');
  const createSuccessNewBtn = document.getElementById('idmov-success-new');
  const createSuccessViewRecordsBtn = document.getElementById('idmov-success-view-records');

  const registrosFeedback = document.getElementById('entradas-registros-feedback');
  const registrosSearch = document.getElementById('entradas-registros-search');
  const registrosPageSize = document.getElementById('entradas-registros-page-size');
  const registrosTotal = document.getElementById('entradas-registros-total');
  const registrosPageLabel = document.getElementById('entradas-registros-page-label');
  const registrosBody = document.getElementById('entradas-registros-body');
  const registrosFirstBtn = document.getElementById('entradas-registros-first');
  const registrosPrevBtn = document.getElementById('entradas-registros-prev');
  const registrosNextBtn = document.getElementById('entradas-registros-next');
  const registrosLastBtn = document.getElementById('entradas-registros-last');
  const registrosExportBtn = document.getElementById('entradas-registros-export');

  const editModal = document.getElementById('idmov-edit-modal');
  const editForm = document.getElementById('idmov-edit-form');
  const editCancelBtn = document.getElementById('idmov-edit-cancel');
  const editSaveBtn = document.getElementById('idmov-edit-save');
  const editBqrmovInput = document.getElementById('idmov-edit-bqrmov');
  const editTipoInput = document.getElementById('idmov-edit-tipo');
  const editPartNumberInput = document.getElementById('idmov-edit-part-number');
  const editPartNameInput = document.getElementById('idmov-edit-part-name');
  const editModeloInput = document.getElementById('idmov-edit-modelo');
  const editPredioInput = document.getElementById('idmov-edit-predio');
  const editQtdInput = document.getElementById('idmov-edit-qtd');
  const editDataInput = document.getElementById('idmov-edit-data');
  const editMarcaInput = document.getElementById('idmov-edit-marca');
  const editColaboradorInput = document.getElementById('idmov-edit-colaborador');
  const editMotivoInput = document.getElementById('idmov-edit-motivo');

  const entradaPecaFeedback = document.getElementById('entradas-peca-feedback');
  const entradaPecaSearch = document.getElementById('entradas-peca-search');
  const entradaPecaPageSize = document.getElementById('entradas-peca-page-size');
  const entradaPecaTotal = document.getElementById('entradas-peca-total');
  const entradaPecaPageLabel = document.getElementById('entradas-peca-page-label');
  const entradaPecaBody = document.getElementById('entradas-peca-body');
  const entradaPecaFirstBtn = document.getElementById('entradas-peca-first');
  const entradaPecaPrevBtn = document.getElementById('entradas-peca-prev');
  const entradaPecaNextBtn = document.getElementById('entradas-peca-next');
  const entradaPecaLastBtn = document.getElementById('entradas-peca-last');
  const entradaPecaExportBtn = document.getElementById('entradas-peca-export');

  const cancelFeedback = document.getElementById('entradas-cancel-feedback');
  const cancelSearch = document.getElementById('entradas-cancel-search');
  const cancelPageSize = document.getElementById('entradas-cancel-page-size');
  const cancelTotal = document.getElementById('entradas-cancel-total');
  const cancelPageLabel = document.getElementById('entradas-cancel-page-label');
  const cancelBody = document.getElementById('entradas-cancel-body');
  const cancelFirstBtn = document.getElementById('entradas-cancel-first');
  const cancelPrevBtn = document.getElementById('entradas-cancel-prev');
  const cancelNextBtn = document.getElementById('entradas-cancel-next');
  const cancelLastBtn = document.getElementById('entradas-cancel-last');
  const cancelConfirmCard = document.getElementById('entradas-cancel-confirm');
  const cancelConfirmText = document.getElementById('entradas-cancel-confirm-text');

  let activeMode = initialMode;
  let wizardStep = 1;
  let selectedMarca = '';
  let selectedCarro = '';
  let selectedVersao = '';
  let selectedPeca = null;
  let currentPecasItems = [];

  let pecasPage = 1;
  let pecasPages = 1;
  let pecasPerPage = parseInt(pecasPageSize?.value || '20', 10);
  let pecasSearchTimer = null;

  let registrosPage = 1;
  let registrosPages = 1;
  let registrosTotalCount = 0;
  let registrosPerPage = parseInt(registrosPageSize?.value || '20', 10);
  let registrosSearchTimer = null;
  let registrosItemsById = new Map();
  let editingRid = null;

  let entradaPecaPage = 1;
  let entradaPecaPages = 1;
  let entradaPecaTotalCount = 0;
  let entradaPecaPerPage = parseInt(entradaPecaPageSize?.value || '20', 10);
  let entradaPecaSearchTimer = null;

  let cancelPage = 1;
  let cancelPages = 1;
  let cancelTotalCount = 0;
  let cancelPerPage = parseInt(cancelPageSize?.value || '20', 10);
  let cancelSearchTimer = null;
  let cancelItemsById = new Map();

  const BRAND_META = {
    CH: {
      label: 'Chery',
      image: '/static/img/brands/chery.png',
    },
    CG: {
      label: 'Changan',
      image: '/static/img/brands/changan.png',
    },
  };

  const CAR_META = {
    TIGGO5: {
      label: 'Tiggo 5',
      image: '/static/img/cars/tiggo5.png',
    },
    TIGGO7: {
      label: 'Tiggo 7',
      image: '/static/img/cars/tiggo7.png',
    },
    TIGGO8: {
      label: 'Tiggo 8',
      image: '/static/img/cars/tiggo8.png',
    },
    S202: {
      label: 'S202',
      image: '/static/img/cars/S202.png',
    },
    C928: {
      label: 'C928',
      image: '/static/img/cars/C928.png',
    },
    C655: {
      label: 'C655',
      image: '/static/img/brands/changan.png',
    },
    TUCSON: {
      label: 'Tucson',
      image: '/static/img/cars/tucson.png',
    },
    HR: {
      label: 'HR',
      image: '/static/img/cars/HR.png',
    },
  };

  const MODE_META = {
    launcher: {
      kicker: 'Entradas',
      title: 'Entradas',
      copy: 'Selecione uma ação.',
    },
    'criar-id': {
      kicker: 'Cadastro de movimentação',
      title: 'Gerar ID de movimentação',
      copy: 'Identifique a peça em cinco etapas e confirme os dados antes de salvar.',
    },
    'entrada-peca': {
      kicker: 'Consulta',
      title: 'Entrada de Peça',
      copy: 'Consulte os IDs de movimentação disponíveis no estoque.',
    },
    registros: {
      kicker: 'Registros',
      title: 'Registros de Entrada',
      copy: 'Consulte e exporte o histórico completo de IDs criados.',
    },
    cancelar: {
      kicker: 'Cancelamento',
      title: 'Cancelar IDs Não Coletados',
      copy: 'Cancele somente IDs que ainda não foram coletados.',
    },
  };

  function safeText(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function emptyText(value) {
    const text = String(value == null ? '' : value).trim();
    return text || '—';
  }

  function formatNumber(value) {
    try {
      return new Intl.NumberFormat('pt-BR').format(Number(value) || 0);
    } catch (_error) {
      return String(value || 0);
    }
  }

  function brandLabel(token) {
    const key = String(token || '').trim().toUpperCase();
    return BRAND_META[key]?.label || key || 'Marca';
  }

  function brandImage(token) {
    const key = String(token || '').trim().toUpperCase();
    return BRAND_META[key]?.image || '/static/img/brands/chery.png';
  }

  function carKey(token) {
    return String(token || '').trim().toUpperCase().replace(/\s+/g, '');
  }

  function carLabel(token) {
    const key = carKey(token);
    if (CAR_META[key]?.label) return CAR_META[key].label;
    const raw = String(token || '').trim();
    if (!raw) return 'Carro';
    return raw
      .replace(/_/g, ' ')
      .toLowerCase()
      .replace(/\b\w/g, (char) => char.toUpperCase());
  }

  function carImage(token) {
    const key = carKey(token);
    return CAR_META[key]?.image || '/static/img/brands/chery.png';
  }

  function versionLabel(token) {
    const raw = String(token || '').trim();
    if (!raw) return 'Versão';
    return raw
      .replace(/_/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function sameToken(left, right) {
    return String(left || '').trim().toUpperCase() === String(right || '').trim().toUpperCase();
  }

  function updateChoiceState(container, selector, button) {
    if (!container) return;
    container.querySelectorAll(selector).forEach((item) => {
      const selected = item === button;
      item.classList.toggle('is-selected', selected);
      item.setAttribute('aria-pressed', selected ? 'true' : 'false');
      const icon = item.querySelector('[data-choice-check]');
      if (icon) icon.textContent = selected ? 'task_alt' : 'chevron_right';
    });
  }

  function renderSelectionTokens(target, tokens, itemClassName, valueClassName) {
    if (!target) return;
    target.innerHTML = tokens.map((item) => {
      const filled = Boolean(String(item.value || '').trim());
      return `
        <div class="${itemClassName}${filled ? ' is-filled' : ''}">
          <span class="material-icons">${safeText(item.icon)}</span>
          <span class="${valueClassName}">${safeText(filled ? item.value : '—')}</span>
        </div>
      `;
    }).join('');
  }

  function renderPecasState(kind) {
    if (!pecasBody) return;
    if (kind === 'loading') {
      pecasBody.innerHTML = '<div class="wizard-empty-state"><span class="loading loading-spinner loading-md"></span></div>';
      return;
    }
    if (kind === 'error') {
      pecasBody.innerHTML = '<div class="wizard-empty-state text-error"><span class="material-icons">error</span></div>';
      return;
    }
    pecasBody.innerHTML = '<div class="wizard-empty-state"><span class="material-icons">inventory_2</span></div>';
  }

  function setFeedback(target, message, type) {
    if (!target) return;
    if (!message) {
      target.className = 'entradas-feedback hidden alert mt-4';
      target.textContent = '';
      return;
    }
    const alertType = type === 'error' ? 'alert-error' : type === 'success' ? 'alert-success' : 'alert-info';
    target.className = `entradas-feedback alert ${alertType} mt-4`;
    target.textContent = message;
  }

  function setMode(mode) {
    activeMode = ['criar-id', 'entrada-peca', 'registros', 'cancelar'].includes(mode) ? mode : 'launcher';
    const modeMeta = MODE_META[activeMode] || MODE_META.launcher;
    modeButtons.forEach((button) => {
      button.classList.toggle('is-active', button.dataset.mode === activeMode);
    });
    launcherScreen?.classList.toggle('hidden', activeMode !== 'launcher');
    workspaceScreen?.classList.toggle('hidden', activeMode === 'launcher');
    panelCriarId?.classList.toggle('hidden', activeMode !== 'criar-id');
    panelEntradaPeca?.classList.toggle('hidden', activeMode !== 'entrada-peca');
    panelRegistros?.classList.toggle('hidden', activeMode !== 'registros');
    panelCancelar?.classList.toggle('hidden', activeMode !== 'cancelar');
    if (workspaceKicker) workspaceKicker.textContent = modeMeta.kicker;
    if (workspaceTitle) workspaceTitle.textContent = modeMeta.title;
    if (workspaceCopy) workspaceCopy.textContent = modeMeta.copy;
    if (activeMode === 'registros') {
      loadRegistros();
    }
    if (activeMode === 'entrada-peca') {
      loadEntradaPeca();
    }
    if (activeMode === 'criar-id') {
      loadMarcas();
    }
    if (activeMode === 'cancelar') {
      loadCancelamento();
    } else {
      hideCancelConfirm();
    }
  }

  function setWizardStep(step) {
    wizardStep = [1, 2, 3, 4, 5].includes(step) ? step : 1;
    step1?.classList.toggle('hidden', wizardStep !== 1);
    step2?.classList.toggle('hidden', wizardStep !== 2);
    step3?.classList.toggle('hidden', wizardStep !== 3);
    step4?.classList.toggle('hidden', wizardStep !== 4);
    step5?.classList.toggle('hidden', wizardStep !== 5);
    if (stepBadge) {
      stepBadge.textContent = `Etapa ${wizardStep} de 5`;
    }
    progressNodes.forEach((node) => {
      const stepNumber = Number(node.dataset.stepNode || 0);
      node.classList.toggle('is-active', stepNumber === wizardStep);
      node.classList.toggle('is-done', stepNumber < wizardStep);
      if (stepNumber === wizardStep) {
        node.setAttribute('aria-current', 'step');
      } else {
        node.removeAttribute('aria-current');
      }
    });
  }

  function resetWizard() {
    selectedMarca = '';
    selectedCarro = '';
    selectedVersao = '';
    selectedPeca = null;
    currentPecasItems = [];
    pecasPage = 1;
    if (pecasSearch) pecasSearch.value = '';
    if (motivoInput) motivoInput.value = '';
    if (qtdInput) qtdInput.value = '';
    setFeedback(wizardFeedback, '', 'info');
    renderSelectedPeca();
    renderPecasState('idle');
    setWizardStep(1);
  }

  function renderSelectedPeca() {
    const tokens = [
      { icon: 'flag', value: selectedMarca ? brandLabel(selectedMarca) : '' },
      { icon: 'directions_car', value: selectedCarro ? carLabel(selectedCarro) : '' },
      { icon: 'tune', value: selectedVersao ? versionLabel(selectedVersao) : '' },
      { icon: 'qr_code_2', value: selectedPeca?.part_number || '' },
      { icon: 'inventory_2', value: selectedPeca?.part_name || '' },
    ];
    renderSelectionTokens(selectionStrip, tokens, 'wizard-token', '');
    renderSelectionTokens(selectedResume, tokens, 'wizard-summary-item', 'wizard-summary-item-value');
  }

  function renderPecas(items) {
    if (!pecasBody) return;
    if (!items.length) {
      pecasBody.innerHTML = '<div class="wizard-empty-state"><span class="material-icons">hide_source</span></div>';
      return;
    }
    pecasBody.innerHTML = items.map((item) => {
      const selected = sameToken(selectedPeca?.part_number, item.part_number) && sameToken(selectedPeca?.part_name, item.part_name);
      return `
        <button
          class="wizard-peca-card idmov-select-peca${selected ? ' is-selected' : ''}"
          type="button"
          data-part-number="${safeText(item.part_number)}"
          data-part-name="${safeText(item.part_name)}"
          aria-pressed="${selected ? 'true' : 'false'}"
        >
          <div class="wizard-peca-head">
            <span class="wizard-peca-code">${safeText(emptyText(item.part_number))}</span>
            <span class="wizard-peca-action"><span class="material-icons">${selected ? 'task_alt' : 'add'}</span></span>
          </div>
          <div class="wizard-peca-name">${safeText(emptyText(item.part_name))}</div>
        </button>
      `;
    }).join('');
  }

  function updatePecasPagination() {
    if (pecasPageLabel) pecasPageLabel.textContent = `${pecasPage} / ${pecasPages}`;
    if (pecasFirstBtn) pecasFirstBtn.disabled = pecasPage <= 1;
    if (pecasPrevBtn) pecasPrevBtn.disabled = pecasPage <= 1;
    if (pecasNextBtn) pecasNextBtn.disabled = pecasPage >= pecasPages;
    if (pecasLastBtn) pecasLastBtn.disabled = pecasPage >= pecasPages;
  }

  async function loadMarcas() {
    try {
      setFeedback(wizardFeedback, '', 'info');
      marcasGrid.innerHTML = '<div class="wizard-empty-state"><span class="loading loading-spinner loading-md"></span></div>';
      const response = await fetch(marcasUrl, { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar marcas.');
      }
      const items = payload.items || [];
      if (!items.length) {
        marcasGrid.innerHTML = '<div class="wizard-empty-state"><span class="material-icons">layers_clear</span></div>';
        return;
      }
      marcasGrid.innerHTML = items.map((item) => `
        <button class="wizard-choice-btn relative idmov-select-marca${sameToken(selectedMarca, item.marca) ? ' is-selected' : ''}" type="button" data-marca="${safeText(item.marca)}" aria-pressed="${sameToken(selectedMarca, item.marca) ? 'true' : 'false'}">
          <span class="badge badge-sm absolute right-2 top-2 z-10 font-semibold ${item.status === 'phase_out' ? 'badge-warning' : 'badge-success'}">${safeText(item.status_label || 'Produção')}</span>
          <div class="wizard-choice-media">
            <img src="${safeText(brandImage(item.marca))}" alt="${safeText(brandLabel(item.marca))}" loading="lazy" />
          </div>
          <div class="wizard-choice-body">
            <div class="font-semibold">${safeText(brandLabel(item.marca))}</div>
          </div>
          <div class="wizard-choice-trail">
            <span class="wizard-choice-count">${safeText(formatNumber(item.total || 0))}</span>
            <span class="material-icons wizard-choice-check" data-choice-check>${sameToken(selectedMarca, item.marca) ? 'task_alt' : 'chevron_right'}</span>
          </div>
        </button>
      `).join('');
    } catch (error) {
      setFeedback(wizardFeedback, error.message || 'Falha ao carregar marcas.', 'error');
    }
  }

  async function loadCarros() {
    if (!selectedMarca) return;
    try {
      setFeedback(wizardFeedback, '', 'info');
      carrosGrid.innerHTML = '<div class="wizard-empty-state"><span class="loading loading-spinner loading-md"></span></div>';
      const url = new URL(carrosUrl, window.location.origin);
      url.searchParams.set('marca', selectedMarca);
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar carros.');
      }
      const items = payload.items || [];
      if (!items.length) {
        carrosGrid.innerHTML = '<div class="wizard-empty-state"><span class="material-icons">directions_car</span></div>';
        return;
      }
      carrosGrid.innerHTML = items.map((item) => `
        <button class="wizard-choice-btn relative idmov-select-carro${sameToken(selectedCarro, item.carro) ? ' is-selected' : ''}" type="button" data-carro="${safeText(item.carro)}" aria-pressed="${sameToken(selectedCarro, item.carro) ? 'true' : 'false'}">
          <span class="badge badge-sm absolute right-2 top-2 z-10 font-semibold ${item.status === 'phase_out' ? 'badge-warning' : 'badge-success'}">${safeText(item.status_label || 'Produção')}</span>
          <div class="wizard-choice-media">
            <img src="${safeText(carImage(item.carro))}" alt="${safeText(carLabel(item.carro))}" loading="lazy" />
          </div>
          <div class="wizard-choice-body">
            <div class="font-semibold">${safeText(carLabel(item.carro))}</div>
          </div>
          <div class="wizard-choice-trail">
            <span class="wizard-choice-count">${safeText(formatNumber(item.total || 0))}</span>
            <span class="material-icons wizard-choice-check" data-choice-check>${sameToken(selectedCarro, item.carro) ? 'task_alt' : 'chevron_right'}</span>
          </div>
        </button>
      `).join('');
    } catch (error) {
      setFeedback(wizardFeedback, error.message || 'Falha ao carregar carros.', 'error');
    }
  }

  async function loadVersoes() {
    if (!selectedMarca || !selectedCarro) return;
    try {
      setFeedback(wizardFeedback, '', 'info');
      versoesGrid.innerHTML = '<div class="wizard-empty-state"><span class="loading loading-spinner loading-md"></span></div>';
      const url = new URL(versoesUrl, window.location.origin);
      url.searchParams.set('marca', selectedMarca);
      url.searchParams.set('carro', selectedCarro);
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar versões.');
      }
      const items = payload.items || [];
      if (!items.length) {
        versoesGrid.innerHTML = `
          <div class="wizard-empty-state col-span-full">
            <div class="text-center px-4">
              <span class="material-icons text-3xl">tune</span>
              <p class="font-semibold text-base-content/75 mt-2">Nenhuma versão disponível</p>
              <p class="text-sm text-base-content/50 mt-1">Verifique o status do Job deste veículo em Banco de Dados.</p>
            </div>
          </div>
        `;
        return;
      }
      versoesGrid.innerHTML = items.map((item) => `
        <button class="wizard-choice-btn relative idmov-select-versao${sameToken(selectedVersao, item.versao) ? ' is-selected' : ''}" type="button" data-versao="${safeText(item.versao)}" aria-pressed="${sameToken(selectedVersao, item.versao) ? 'true' : 'false'}">
          <span class="badge badge-sm absolute right-2 top-2 z-10 font-semibold ${item.status === 'phase_out' ? 'badge-warning' : 'badge-success'}">${safeText(item.status_label || 'Produção')}</span>
          <div class="wizard-choice-media">
            <span class="material-icons">tune</span>
          </div>
          <div class="wizard-choice-body">
            <div class="font-semibold">${safeText(versionLabel(item.versao))}</div>
          </div>
          <div class="wizard-choice-trail">
            <span class="wizard-choice-count">${safeText(formatNumber(item.total || 0))}</span>
            <span class="material-icons wizard-choice-check" data-choice-check>${sameToken(selectedVersao, item.versao) ? 'task_alt' : 'chevron_right'}</span>
          </div>
        </button>
      `).join('');
    } catch (error) {
      setFeedback(wizardFeedback, error.message || 'Falha ao carregar versões.', 'error');
    }
  }

  async function loadPecas() {
    if (!selectedMarca || !selectedCarro || !selectedVersao) return;
    try {
      const query = (pecasSearch?.value || '').trim();
      const url = new URL(pecasUrl, window.location.origin);
      url.searchParams.set('marca', selectedMarca);
      url.searchParams.set('carro', selectedCarro);
      url.searchParams.set('versao', selectedVersao);
      url.searchParams.set('page', String(pecasPage));
      url.searchParams.set('per_page', String(pecasPerPage));
      if (query) url.searchParams.set('q', query);
      renderPecasState('loading');
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar peças.');
      }
      pecasPages = Number(payload.pages || 1);
      currentPecasItems = Array.isArray(payload.items) ? payload.items : [];
      renderPecas(currentPecasItems);
      updatePecasPagination();
    } catch (error) {
      setFeedback(wizardFeedback, error.message || 'Falha ao carregar peças.', 'error');
      currentPecasItems = [];
      renderPecasState('error');
    }
  }

  async function submitCreateIdmov(event) {
    event.preventDefault();
    if (!selectedMarca || !selectedCarro || !selectedVersao || !selectedPeca) {
      setFeedback(wizardFeedback, 'Selecione marca, carro, versão e peça antes de criar o ID.', 'error');
      return;
    }
    const motivo = (motivoInput?.value || '').trim();
    const qtd = Number(qtdInput?.value || 0);
    if (!motivo) {
      setFeedback(wizardFeedback, 'Informe o motivo.', 'error');
      return;
    }
    if (!Number.isInteger(qtd) || qtd < 1) {
      setFeedback(wizardFeedback, 'Informe uma quantidade válida.', 'error');
      return;
    }

    const submitLabel = createSubmitBtn?.querySelector('[data-submit-label]');
    const originalSubmitLabel = submitLabel?.textContent || 'Criar ID de movimentação';
    const submitIcon = createSubmitBtn?.querySelector('i');
    createSubmitBtn.disabled = true;
    createSubmitBtn.classList.add('is-loading');
    if (submitLabel) submitLabel.textContent = 'Criando ID...';
    if (submitIcon) submitIcon.className = 'loading loading-spinner loading-sm';
    try {
      const response = await fetch(createIdmovUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({
          marca: selectedMarca,
          carro: selectedCarro,
          versao: selectedVersao,
          part_number: selectedPeca.part_number,
          part_name: selectedPeca.part_name,
          motivo,
          qtd,
        }),
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao criar ID de movimento.');
      }

      const created = payload.item || {};
      if (createSuccessMessage) {
        createSuccessMessage.textContent = 'O registro foi salvo e enviado ao estoque.';
      }
      if (createSuccessCode) createSuccessCode.textContent = emptyText(created.bqrmov);
      if (createSuccessSummary) {
        createSuccessSummary.innerHTML = `
          <div><span class="block text-xs text-base-content/50">Part Number</span><strong>${safeText(emptyText(created.part_number))}</strong></div>
          <div><span class="block text-xs text-base-content/50">Peça</span><strong>${safeText(emptyText(created.part_name))}</strong></div>
          <div><span class="block text-xs text-base-content/50">Modelo</span><strong>${safeText(emptyText(created.modelo))}</strong></div>
          <div><span class="block text-xs text-base-content/50">Quantidade</span><strong>${safeText(emptyText(created.qtd))}</strong></div>
          <div><span class="block text-xs text-base-content/50">Marca</span><strong>${safeText(emptyText(created.marca))}</strong></div>
          <div><span class="block text-xs text-base-content/50">Data</span><strong>${safeText(emptyText(created.data))}</strong></div>
        `;
      }
      if (createSuccessModal?.showModal) {
        createSuccessModal.showModal();
      }

      setFeedback(wizardFeedback, payload.message || 'ID de movimento criado com sucesso.', 'success');
    } catch (error) {
      setFeedback(wizardFeedback, error.message || 'Falha ao criar ID de movimento.', 'error');
    } finally {
      createSubmitBtn.disabled = false;
      createSubmitBtn.classList.remove('is-loading');
      if (submitLabel) submitLabel.textContent = originalSubmitLabel;
      if (submitIcon) submitIcon.className = 'bi bi-upc-scan';
    }
  }

  function coletadoBadge(value) {
    const text = String(value || '').trim().toUpperCase();
    if (!text) return '<span class="badge badge-ghost badge-sm">—</span>';
    if (text === 'SIM') return '<span class="badge badge-success badge-sm">SIM</span>';
    if (text === 'NAO') return '<span class="badge badge-ghost badge-sm">NAO</span>';
    return `<span class="badge badge-outline badge-sm">${safeText(text)}</span>`;
  }

  function renderEntradaPeca(items) {
    if (!entradaPecaBody) return;
    if (!items.length) {
      entradaPecaBody.innerHTML = '<tr><td colspan="9" class="text-center py-10 text-base-content/55">Nenhum ID de movimentação encontrado no estoque.</td></tr>';
      return;
    }
    entradaPecaBody.innerHTML = items.map((item) => `
      <tr>
        <td class="font-mono font-semibold">${safeText(emptyText(item.estoque_id))}</td>
        <td class="font-mono text-xs">${safeText(emptyText(item.bqrmov))}</td>
        <td class="font-mono text-xs">${safeText(emptyText(item.part_number))}</td>
        <td class="max-w-[280px] truncate" title="${safeText(item.part_name || '')}">${safeText(emptyText(item.part_name))}</td>
        <td>${safeText(emptyText(item.qtde))}</td>
        <td>${coletadoBadge(item.coletado)}</td>
        <td>${safeText(emptyText(item.colaborador))}</td>
        <td class="max-w-[260px] truncate" title="${safeText(item.motivo || '')}">${safeText(emptyText(item.motivo))}</td>
        <td>${safeText(emptyText(item.data_movimentacao))}</td>
      </tr>
    `).join('');
  }

  function updateEntradaPecaPagination() {
    if (entradaPecaTotal) entradaPecaTotal.textContent = `${formatNumber(entradaPecaTotalCount)} registro(s)`;
    if (entradaPecaPageLabel) entradaPecaPageLabel.textContent = `${entradaPecaPage} / ${entradaPecaPages}`;
    if (entradaPecaFirstBtn) entradaPecaFirstBtn.disabled = entradaPecaPage <= 1;
    if (entradaPecaPrevBtn) entradaPecaPrevBtn.disabled = entradaPecaPage <= 1;
    if (entradaPecaNextBtn) entradaPecaNextBtn.disabled = entradaPecaPage >= entradaPecaPages;
    if (entradaPecaLastBtn) entradaPecaLastBtn.disabled = entradaPecaPage >= entradaPecaPages;
  }

  async function loadEntradaPeca() {
    if (!entradaPecaDataUrl) return;
    try {
      const query = (entradaPecaSearch?.value || '').trim();
      const url = new URL(entradaPecaDataUrl, window.location.origin);
      url.searchParams.set('page', String(entradaPecaPage));
      url.searchParams.set('per_page', String(entradaPecaPerPage));
      if (query) url.searchParams.set('q', query);

      entradaPecaBody.innerHTML = '<tr><td colspan="9" class="text-center py-10 text-base-content/55">Carregando IDs de movimentação...</td></tr>';
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar IDs de movimentação.');
      }
      entradaPecaTotalCount = Number(payload.total || 0);
      entradaPecaPages = Number(payload.pages || 1);
      renderEntradaPeca(payload.items || []);
      updateEntradaPecaPagination();
      setFeedback(entradaPecaFeedback, '', 'info');
    } catch (error) {
      entradaPecaBody.innerHTML = '<tr><td colspan="9" class="text-center py-10 text-error">Falha ao carregar IDs de movimentação.</td></tr>';
      setFeedback(entradaPecaFeedback, error.message || 'Falha ao carregar IDs de movimentação.', 'error');
    }
  }

  function exportEntradaPeca() {
    if (!entradaPecaExportUrl) {
      setFeedback(entradaPecaFeedback, 'Exportação não configurada.', 'error');
      return;
    }
    const url = new URL(entradaPecaExportUrl, window.location.origin);
    url.searchParams.set('all', '1');
    window.location.href = url.toString();
  }

  function hideCancelConfirm() {
    cancelConfirmCard?.classList.add('hidden');
    if (cancelConfirmText) cancelConfirmText.textContent = 'O registro foi removido.';
  }

  function showCancelConfirm(item, payload) {
    if (!cancelConfirmCard || !cancelConfirmText) return;
    const registro = item || {};
    const bqrmov = emptyText(registro.bqrmov || payload?.bqrmov);
    const partNumber = emptyText(registro.part_number);
    const partName = emptyText(registro.part_name);
    cancelConfirmText.textContent = `ID ${bqrmov} cancelado. PN ${partNumber} | ${partName}.`;
    cancelConfirmCard.classList.remove('hidden');
  }

  function renderCancelamento(items) {
    if (!cancelBody) return;
    cancelItemsById = new Map((items || []).map((item) => [Number(item.registro_id), item]));
    if (!items.length) {
      cancelBody.innerHTML = '<tr><td colspan="9" class="text-center py-10 text-base-content/55">Nenhum ID pendente de cancelamento.</td></tr>';
      return;
    }
    cancelBody.innerHTML = items.map((item) => {
      const registroId = Number(item.registro_id || 0);
      const canCancel = Number.isInteger(registroId) && registroId > 0;
      return `
        <tr>
          <td class="text-center">
            ${canCancel
              ? `<button class="btn btn-error btn-outline btn-xs entradas-cancel-action" type="button" data-rid="${safeText(registroId)}">Cancelar</button>`
              : '<span class="badge badge-ghost badge-sm">Sem registro</span>'}
          </td>
          <td class="font-mono text-xs">${safeText(emptyText(item.registro_id || '-'))}</td>
          <td class="font-mono text-xs">${safeText(emptyText(item.bqrmov))}</td>
          <td class="font-mono text-xs">${safeText(emptyText(item.part_number))}</td>
          <td class="max-w-[260px] truncate" title="${safeText(item.part_name || '')}">${safeText(emptyText(item.part_name))}</td>
          <td>${safeText(emptyText(item.qtde))}</td>
          <td>${coletadoBadge(item.coletado)}</td>
          <td>${safeText(emptyText(item.colaborador))}</td>
          <td>${safeText(emptyText(item.data_movimentacao))}</td>
        </tr>
      `;
    }).join('');
  }

  function updateCancelPagination() {
    if (cancelTotal) cancelTotal.textContent = `${formatNumber(cancelTotalCount)} registro(s)`;
    if (cancelPageLabel) cancelPageLabel.textContent = `${cancelPage} / ${cancelPages}`;
    if (cancelFirstBtn) cancelFirstBtn.disabled = cancelPage <= 1;
    if (cancelPrevBtn) cancelPrevBtn.disabled = cancelPage <= 1;
    if (cancelNextBtn) cancelNextBtn.disabled = cancelPage >= cancelPages;
    if (cancelLastBtn) cancelLastBtn.disabled = cancelPage >= cancelPages;
  }

  async function loadCancelamento() {
    if (!cancelDataUrl) return;
    try {
      const query = (cancelSearch?.value || '').trim();
      const url = new URL(cancelDataUrl, window.location.origin);
      url.searchParams.set('page', String(cancelPage));
      url.searchParams.set('per_page', String(cancelPerPage));
      if (query) url.searchParams.set('q', query);

      cancelBody.innerHTML = '<tr><td colspan="9" class="text-center py-10 text-base-content/55">Carregando IDs não coletados...</td></tr>';
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar IDs para cancelamento.');
      }

      cancelTotalCount = Number(payload.total || 0);
      cancelPages = Number(payload.pages || 1);
      renderCancelamento(payload.items || []);
      updateCancelPagination();
      setFeedback(cancelFeedback, '', 'info');
    } catch (error) {
      cancelBody.innerHTML = '<tr><td colspan="9" class="text-center py-10 text-error">Falha ao carregar IDs para cancelamento.</td></tr>';
      setFeedback(cancelFeedback, error.message || 'Falha ao carregar IDs para cancelamento.', 'error');
    }
  }

  async function cancelarIdNaoColetado(rid) {
    const numericId = Number(rid || 0);
    if (!Number.isInteger(numericId) || numericId < 1) {
      setFeedback(cancelFeedback, 'ID inválido para cancelamento.', 'error');
      return;
    }
    if (!cancelUrlTemplate) {
      setFeedback(cancelFeedback, 'Cancelamento não configurado.', 'error');
      return;
    }

    const selectedItem = cancelItemsById.get(numericId) || null;
    const label = emptyText(selectedItem?.bqrmov || numericId);
    if (!(await window.confirmDialog(`Deseja cancelar o ID ${label}? Esta ação remove o registro e o item do estoque.`))) {
      return;
    }

    try {
      const cancelUrl = buildRegistroActionUrl(cancelUrlTemplate, numericId, 'cancelar');
      if (!cancelUrl) {
        setFeedback(cancelFeedback, 'Cancelamento não configurado.', 'error');
        return;
      }

      const response = await fetch(cancelUrl, {
        method: 'POST',
        headers: { Accept: 'application/json' },
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao cancelar ID.');
      }

      setFeedback(cancelFeedback, payload.message || 'ID cancelado com sucesso.', 'success');
      showCancelConfirm(selectedItem, payload);

      if (cancelPage > 1 && cancelTotalCount <= 1) {
        cancelPage -= 1;
      }
      await loadCancelamento();
      await loadEntradaPeca();
      await loadRegistros();
    } catch (error) {
      setFeedback(cancelFeedback, error.message || 'Falha ao cancelar ID.', 'error');
    }
  }

  function renderRegistros(items) {
    const colspan = isAdmin ? 11 : 10;
    registrosItemsById = new Map((items || []).map((item) => [Number(item.id), item]));
    if (!registrosBody) return;
    if (!items.length) {
      registrosBody.innerHTML = `<tr><td colspan="${colspan}" class="text-center py-10 text-base-content/55">Nenhum registro encontrado.</td></tr>`;
      return;
    }
    registrosBody.innerHTML = items.map((item) => `
      <tr>
        ${isAdmin ? `<td class="text-center"><div class="flex items-center justify-center gap-1"><button class="btn btn-warning btn-outline btn-xs entradas-reg-edit" type="button" data-rid="${safeText(item.id)}" title="Editar registro">Editar</button><button class="btn btn-error btn-outline btn-xs entradas-reg-delete" type="button" data-rid="${safeText(item.id)}" title="Deletar registro">Excluir</button></div></td>` : ''}
        <td class="font-mono text-xs">${safeText(emptyText(item.bqrmov))}</td>
        <td>${safeText(emptyText(item.tipo))}</td>
        <td class="font-mono text-xs">${safeText(emptyText(item.part_number))}</td>
        <td>${safeText(emptyText(item.part_name))}</td>
        <td>${safeText(emptyText(item.modelo))}</td>
        <td>${safeText(emptyText(item.predio))}</td>
        <td>${safeText(emptyText(item.qtd))}</td>
        <td>${safeText(emptyText(item.data))}</td>
        <td>${safeText(emptyText(item.marca))}</td>
        <td>${safeText(emptyText(item.colaborador))}</td>
      </tr>
    `).join('');
  }

  function buildRegistroActionUrl(template, rid, actionSuffix) {
    const numericId = Number(rid || 0);
    if (!template || !Number.isInteger(numericId) || numericId < 1) return '';
    const fallback = template.replace('/0/', `/${numericId}/`);
    return fallback
      .replace(`/0/${actionSuffix}`, `/${numericId}/${actionSuffix}`)
      .replace('__RID__', String(numericId));
  }

  function openEditModal(item) {
    if (!isAdmin || !item || !editModal) return;
    editingRid = Number(item.id || 0);
    if (!Number.isInteger(editingRid) || editingRid < 1) {
      editingRid = null;
      setFeedback(registrosFeedback, 'ID inválido para edição.', 'error');
      return;
    }

    if (editBqrmovInput) editBqrmovInput.value = String(item.bqrmov || '');
    if (editTipoInput) editTipoInput.value = String(item.tipo || 'MOVIMENTACAO');
    if (editPartNumberInput) editPartNumberInput.value = String(item.part_number || '');
    if (editPartNameInput) editPartNameInput.value = String(item.part_name || '');
    if (editModeloInput) editModeloInput.value = String(item.modelo || '');
    if (editPredioInput) editPredioInput.value = String(item.predio || 'Prédio 11');
    if (editQtdInput) editQtdInput.value = String(item.qtd || '');
    if (editDataInput) editDataInput.value = String(item.data || '');
    if (editMarcaInput) editMarcaInput.value = String(item.marca || 'Nacional');
    if (editColaboradorInput) editColaboradorInput.value = String(item.colaborador || '');
    if (editMotivoInput) editMotivoInput.value = String(item.motivo || '');

    if (editModal.showModal) editModal.showModal();
  }

  function closeEditModal() {
    if (editModal?.close) editModal.close();
    editingRid = null;
  }

  async function submitEditRegistro() {
    if (!isAdmin) return;
    if (!Number.isInteger(editingRid) || editingRid < 1) {
      setFeedback(registrosFeedback, 'Selecione um registro válido para edição.', 'error');
      return;
    }
    const updateUrl = buildRegistroActionUrl(registrosUpdateUrlTemplate, editingRid, 'update');
    if (!updateUrl) {
      setFeedback(registrosFeedback, 'Edição não configurada.', 'error');
      return;
    }

    const payload = {
      bqrmov: (editBqrmovInput?.value || '').trim(),
      tipo: (editTipoInput?.value || '').trim() || 'MOVIMENTACAO',
      part_number: (editPartNumberInput?.value || '').trim(),
      part_name: (editPartNameInput?.value || '').trim(),
      modelo: (editModeloInput?.value || '').trim(),
      predio: (editPredioInput?.value || '').trim(),
      qtd: Number(editQtdInput?.value || 0),
      data: (editDataInput?.value || '').trim(),
      marca: (editMarcaInput?.value || '').trim(),
      colaborador: (editColaboradorInput?.value || '').trim(),
      motivo: (editMotivoInput?.value || '').trim(),
    };

    editSaveBtn && (editSaveBtn.disabled = true);
    try {
      const response = await fetch(updateUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify(payload),
      });
      const result = await response.json();
      if (!response.ok || !result.ok) {
        throw new Error(result.error || 'Falha ao atualizar registro.');
      }

      closeEditModal();
      setFeedback(registrosFeedback, result.message || 'Registro atualizado com sucesso.', 'success');
      await loadRegistros();
      if (activeMode === 'entrada-peca') {
        await loadEntradaPeca();
      }
    } catch (error) {
      setFeedback(registrosFeedback, error.message || 'Falha ao atualizar registro.', 'error');
    } finally {
      editSaveBtn && (editSaveBtn.disabled = false);
    }
  }

  function updateRegistrosPagination() {
    if (registrosTotal) registrosTotal.textContent = `${formatNumber(registrosTotalCount)} registro(s)`;
    if (registrosPageLabel) registrosPageLabel.textContent = `${registrosPage} / ${registrosPages}`;
    if (registrosFirstBtn) registrosFirstBtn.disabled = registrosPage <= 1;
    if (registrosPrevBtn) registrosPrevBtn.disabled = registrosPage <= 1;
    if (registrosNextBtn) registrosNextBtn.disabled = registrosPage >= registrosPages;
    if (registrosLastBtn) registrosLastBtn.disabled = registrosPage >= registrosPages;
  }

  async function loadRegistros() {
    const colspan = isAdmin ? 11 : 10;
    try {
      const query = (registrosSearch?.value || '').trim();
      const url = new URL(registrosUrl, window.location.origin);
      url.searchParams.set('page', String(registrosPage));
      url.searchParams.set('per_page', String(registrosPerPage));
      if (query) url.searchParams.set('q', query);
      registrosBody.innerHTML = `<tr><td colspan="${colspan}" class="text-center py-10 text-base-content/55">Carregando registros...</td></tr>`;
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar registros.');
      }
      registrosTotalCount = Number(payload.total || 0);
      registrosPages = Number(payload.pages || 1);
      renderRegistros(payload.items || []);
      updateRegistrosPagination();
      setFeedback(registrosFeedback, '', 'info');
    } catch (error) {
      registrosBody.innerHTML = `<tr><td colspan="${colspan}" class="text-center py-10 text-error">Falha ao carregar registros.</td></tr>`;
      setFeedback(registrosFeedback, error.message || 'Falha ao carregar registros.', 'error');
    }
  }

  function exportRegistros() {
    if (!registrosExportUrl) {
      setFeedback(registrosFeedback, 'Exportação não configurada.', 'error');
      return;
    }
    const url = new URL(registrosExportUrl, window.location.origin);
    const query = (registrosSearch?.value || '').trim();
    if (query) url.searchParams.set('q', query);
    window.location.href = url.toString();
  }

  async function deleteRegistro(rid) {
    if (!isAdmin) return;
    const numericId = Number(rid || 0);
    if (!Number.isInteger(numericId) || numericId < 1) {
      setFeedback(registrosFeedback, 'ID inválido para exclusão.', 'error');
      return;
    }
    if (!registrosDeleteUrlTemplate) {
      setFeedback(registrosFeedback, 'Exclusão não configurada.', 'error');
      return;
    }
    if (!(await window.confirmDialog(`Deseja deletar o registro ${numericId}?`))) {
      return;
    }

    try {
      const deleteUrl = buildRegistroActionUrl(registrosDeleteUrlTemplate, numericId, 'delete');
      if (!deleteUrl) {
        setFeedback(registrosFeedback, 'Exclusão não configurada.', 'error');
        return;
      }
      const response = await fetch(deleteUrl, {
        method: 'POST',
        headers: { Accept: 'application/json' },
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao deletar registro.');
      }
      const estoqueDeleted = Number(payload.estoque_deleted || 0);
      const feedbackText = estoqueDeleted > 0
        ? `Registro deletado com sucesso. Estoque sincronizado (${estoqueDeleted} item(ns) removido(s)).`
        : 'Registro deletado com sucesso. Nenhum item de estoque vinculado foi encontrado.';
      setFeedback(registrosFeedback, feedbackText, 'success');
      if (registrosPage > 1 && registrosTotalCount <= 1) {
        registrosPage -= 1;
      }
      await loadRegistros();
      if (activeMode === 'entrada-peca') {
        await loadEntradaPeca();
      }
    } catch (error) {
      setFeedback(registrosFeedback, error.message || 'Falha ao deletar registro.', 'error');
    }
  }

  marcasGrid?.addEventListener('click', (event) => {
    const button = event.target.closest('.idmov-select-marca');
    if (!button) return;
    updateChoiceState(marcasGrid, '.idmov-select-marca', button);
    selectedMarca = button.dataset.marca || '';
    selectedCarro = '';
    selectedVersao = '';
    selectedPeca = null;
    currentPecasItems = [];
    renderSelectedPeca();
    setWizardStep(2);
    loadCarros();
  });

  carrosGrid?.addEventListener('click', (event) => {
    const button = event.target.closest('.idmov-select-carro');
    if (!button) return;
    updateChoiceState(carrosGrid, '.idmov-select-carro', button);
    selectedCarro = button.dataset.carro || '';
    selectedVersao = '';
    selectedPeca = null;
    currentPecasItems = [];
    renderSelectedPeca();
    setWizardStep(3);
    loadVersoes();
  });

  versoesGrid?.addEventListener('click', (event) => {
    const button = event.target.closest('.idmov-select-versao');
    if (!button) return;
    updateChoiceState(versoesGrid, '.idmov-select-versao', button);
    selectedVersao = button.dataset.versao || '';
    selectedPeca = null;
    pecasPage = 1;
    renderSelectedPeca();
    setWizardStep(4);
    loadPecas();
  });

  pecasBody?.addEventListener('click', (event) => {
    const button = event.target.closest('.idmov-select-peca');
    if (!button) return;
    selectedPeca = {
      part_number: button.dataset.partNumber || '',
      part_name: button.dataset.partName || '',
    };
    renderSelectedPeca();
    renderPecas(currentPecasItems);
    setWizardStep(5);
  });

  step2BackBtn?.addEventListener('click', () => {
    selectedCarro = '';
    selectedVersao = '';
    selectedPeca = null;
    renderSelectedPeca();
    setWizardStep(1);
  });

  step3BackBtn?.addEventListener('click', () => {
    selectedVersao = '';
    selectedPeca = null;
    renderSelectedPeca();
    setWizardStep(2);
  });

  step4BackBtn?.addEventListener('click', () => {
    selectedPeca = null;
    renderSelectedPeca();
    setWizardStep(3);
  });

  step5BackBtn?.addEventListener('click', () => {
    selectedPeca = null;
    renderSelectedPeca();
    renderPecas(currentPecasItems);
    setWizardStep(4);
  });

  pecasSearch?.addEventListener('input', () => {
    clearTimeout(pecasSearchTimer);
    pecasSearchTimer = window.setTimeout(() => {
      pecasPage = 1;
      loadPecas();
    }, 220);
  });

  pecasPageSize?.addEventListener('change', () => {
    pecasPerPage = parseInt(pecasPageSize.value || '20', 10);
    pecasPage = 1;
    loadPecas();
  });

  pecasFirstBtn?.addEventListener('click', () => {
    if (pecasPage <= 1) return;
    pecasPage = 1;
    loadPecas();
  });
  pecasPrevBtn?.addEventListener('click', () => {
    if (pecasPage <= 1) return;
    pecasPage -= 1;
    loadPecas();
  });
  pecasNextBtn?.addEventListener('click', () => {
    if (pecasPage >= pecasPages) return;
    pecasPage += 1;
    loadPecas();
  });
  pecasLastBtn?.addEventListener('click', () => {
    if (pecasPage >= pecasPages) return;
    pecasPage = pecasPages;
    loadPecas();
  });

  createForm?.addEventListener('submit', submitCreateIdmov);
  createSuccessNewBtn?.addEventListener('click', async () => {
    createSuccessModal?.close();
    resetWizard();
    await loadMarcas();
  });
  createSuccessViewRecordsBtn?.addEventListener('click', () => {
    createSuccessModal?.close();
    resetWizard();
    setMode('registros');
  });

  registrosSearch?.addEventListener('input', () => {
    clearTimeout(registrosSearchTimer);
    registrosSearchTimer = window.setTimeout(() => {
      registrosPage = 1;
      loadRegistros();
    }, 220);
  });

  registrosPageSize?.addEventListener('change', () => {
    registrosPerPage = parseInt(registrosPageSize.value || '20', 10);
    registrosPage = 1;
    loadRegistros();
  });

  registrosFirstBtn?.addEventListener('click', () => {
    if (registrosPage <= 1) return;
    registrosPage = 1;
    loadRegistros();
  });
  registrosPrevBtn?.addEventListener('click', () => {
    if (registrosPage <= 1) return;
    registrosPage -= 1;
    loadRegistros();
  });
  registrosNextBtn?.addEventListener('click', () => {
    if (registrosPage >= registrosPages) return;
    registrosPage += 1;
    loadRegistros();
  });
  registrosLastBtn?.addEventListener('click', () => {
    if (registrosPage >= registrosPages) return;
    registrosPage = registrosPages;
    loadRegistros();
  });

  registrosExportBtn?.addEventListener('click', exportRegistros);

  registrosBody?.addEventListener('click', (event) => {
    const editButton = event.target.closest('.entradas-reg-edit');
    if (editButton) {
      const rid = Number(editButton.dataset.rid || 0);
      const item = registrosItemsById.get(rid);
      if (!item) {
        setFeedback(registrosFeedback, 'Registro não encontrado na página atual.', 'error');
        return;
      }
      openEditModal(item);
      return;
    }

    const button = event.target.closest('.entradas-reg-delete');
    if (!button) return;
    deleteRegistro(button.dataset.rid || '');
  });

  editSaveBtn?.addEventListener('click', submitEditRegistro);
  editForm?.addEventListener('submit', (event) => {
    event.preventDefault();
    submitEditRegistro();
  });
  editCancelBtn?.addEventListener('click', closeEditModal);

  entradaPecaSearch?.addEventListener('input', () => {
    clearTimeout(entradaPecaSearchTimer);
    entradaPecaSearchTimer = window.setTimeout(() => {
      entradaPecaPage = 1;
      loadEntradaPeca();
    }, 220);
  });

  entradaPecaPageSize?.addEventListener('change', () => {
    entradaPecaPerPage = parseInt(entradaPecaPageSize.value || '20', 10);
    entradaPecaPage = 1;
    loadEntradaPeca();
  });

  entradaPecaFirstBtn?.addEventListener('click', () => {
    if (entradaPecaPage <= 1) return;
    entradaPecaPage = 1;
    loadEntradaPeca();
  });
  entradaPecaPrevBtn?.addEventListener('click', () => {
    if (entradaPecaPage <= 1) return;
    entradaPecaPage -= 1;
    loadEntradaPeca();
  });
  entradaPecaNextBtn?.addEventListener('click', () => {
    if (entradaPecaPage >= entradaPecaPages) return;
    entradaPecaPage += 1;
    loadEntradaPeca();
  });
  entradaPecaLastBtn?.addEventListener('click', () => {
    if (entradaPecaPage >= entradaPecaPages) return;
    entradaPecaPage = entradaPecaPages;
    loadEntradaPeca();
  });

  entradaPecaExportBtn?.addEventListener('click', exportEntradaPeca);

  cancelSearch?.addEventListener('input', () => {
    clearTimeout(cancelSearchTimer);
    cancelSearchTimer = window.setTimeout(() => {
      cancelPage = 1;
      loadCancelamento();
    }, 220);
  });

  cancelPageSize?.addEventListener('change', () => {
    cancelPerPage = parseInt(cancelPageSize.value || '20', 10);
    cancelPage = 1;
    loadCancelamento();
  });

  cancelFirstBtn?.addEventListener('click', () => {
    if (cancelPage <= 1) return;
    cancelPage = 1;
    loadCancelamento();
  });
  cancelPrevBtn?.addEventListener('click', () => {
    if (cancelPage <= 1) return;
    cancelPage -= 1;
    loadCancelamento();
  });
  cancelNextBtn?.addEventListener('click', () => {
    if (cancelPage >= cancelPages) return;
    cancelPage += 1;
    loadCancelamento();
  });
  cancelLastBtn?.addEventListener('click', () => {
    if (cancelPage >= cancelPages) return;
    cancelPage = cancelPages;
    loadCancelamento();
  });

  cancelBody?.addEventListener('click', (event) => {
    const button = event.target.closest('.entradas-cancel-action');
    if (!button) return;
    cancelarIdNaoColetado(button.dataset.rid || '');
  });

  modeButtons.forEach((button) => {
    button.addEventListener('click', () => {
      if (button.dataset.mode === 'criar-id') {
        resetWizard();
      }
      if (button.dataset.mode === 'cancelar') {
        hideCancelConfirm();
      }
      setMode(button.dataset.mode || 'launcher');
    });
  });

  backBtn?.addEventListener('click', () => {
    setMode('launcher');
  });

  resetWizard();
  setMode(activeMode);
})();
