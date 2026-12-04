document.addEventListener('DOMContentLoaded', () => {
  const tabs = Array.from(document.querySelectorAll('.tab-btn'));
  const panels = Array.from(document.querySelectorAll('.tab-panel'));
  const listTabs = Array.from(document.querySelectorAll('[data-list-tab]'));
  const listPanels = Array.from(document.querySelectorAll('[data-list-panel]'));
  const root = document.getElementById('tt-root');
  const isAdmin = ((root?.dataset.isAdmin) || '').toLowerCase() === 'true';
  const canDelete = ((root?.dataset.canDelete) || '').toLowerCase() === 'true';
  const canArchive = ((root?.dataset.canArchive) || '').toLowerCase() === 'true';
  const melhoriaBqrsUrl = (root?.dataset.melhoriaBqrsUrl) || '/sqe/registros/cadastro/melhoria-bqrs';
  const operationalAssetsUrl = (root?.dataset.operationalAssetsUrl) || '/sqe/administrativo/instrucoes-trabalho/assets';
  const operationalAssetUploadUrl = (root?.dataset.operationalAssetUploadUrl) || '/sqe/administrativo/instrucoes-trabalho/assets/upload';
  const alertBox = document.getElementById('tt-alert');
  const tableBodyCodes = document.querySelector('#tt-table-codes tbody');
  const tableBodyActivities = document.querySelector('#tt-table-activities tbody');
  const form = document.getElementById('tt-form');
  const statusEl = document.getElementById('tt-status');
  const codeInput = document.getElementById('tt-code');
  const tempoInput = document.getElementById('tt-tempo');
  const itemSelect = document.getElementById('tt-item') || form?.item;
  const tipoSelect = document.getElementById('tt-tipo') || form?.tipo;
  const uploadToggle = document.getElementById('tt-upload-toggle');
  const uploadCard = document.getElementById('tt-upload-card');
  const uploadFile = document.getElementById('tt-upload-file');
  const uploadReplace = document.getElementById('tt-upload-replace');
  const uploadSubmit = document.getElementById('tt-upload-submit');
  const uploadStatus = document.getElementById('tt-upload-status');
  const exportBtn = document.getElementById('tt-export');
  const exportAdminBtn = document.getElementById('tt-export-admin');
  const searchCodesInput = document.getElementById('tt-search-codes');
  const filterCodesTipo = document.getElementById('tt-filter-codes-tipo');
  const filterCodesItem = document.getElementById('tt-filter-codes-item');
  const refreshCodesBtn = document.getElementById('tt-refresh-codes');
  const searchActivitiesInput = document.getElementById('tt-search-activities');
  const filterActivitiesTipo = document.getElementById('tt-filter-activities-tipo');
  const filterActivitiesMarca = document.getElementById('tt-filter-activities-marca');
  const filterActivitiesStatus = document.getElementById('tt-filter-activities-status');
  const filterActivitiesPredio = document.getElementById('tt-filter-activities-predio');
  const filterActivitiesCode = document.getElementById('tt-filter-activities-code');
  const filterActivitiesAsset = document.getElementById('tt-filter-activities-asset');
  const refreshActivitiesBtn = document.getElementById('tt-refresh-activities');
  const activitiesPaginationEl = document.getElementById('tt-activities-pagination');
  const activityEditCard = document.getElementById('tt-activity-edit-card');
  const activityEditTitle = document.getElementById('tt-activity-edit-title');
  const activityEditSubtitle = document.getElementById('tt-activity-edit-subtitle');
  const activityEditProblem = document.getElementById('tt-activity-edit-problem');
  const activityEditBqri = document.getElementById('tt-activity-edit-bqri');
  const activityEditMelhoriaCard = document.getElementById('tt-activity-edit-melhoria-card');
  const activityEditMelhoriaCount = document.getElementById('tt-activity-edit-melhoria-count');
  const activityEditMelhoriaItems = document.getElementById('tt-activity-edit-melhoria-items');
  const activityEditModelo = document.getElementById('tt-activity-edit-modelo');
  const activityEditItSelect = document.getElementById('tt-activity-edit-it-select');
  const activityEditItPreview = document.getElementById('tt-activity-edit-it-preview');
  const activityEditItTitle = document.getElementById('tt-activity-edit-it-title');
  const activityEditItUpload = document.getElementById('tt-activity-edit-it-upload');
  const activityEditItUploadBtn = document.getElementById('tt-activity-edit-it-upload-btn');
  const activityEditItStatus = document.getElementById('tt-activity-edit-it-status');
  const activityEditVideoSelect = document.getElementById('tt-activity-edit-video-select');
  const activityEditVideoPreview = document.getElementById('tt-activity-edit-video-preview');
  const activityEditVideoTitle = document.getElementById('tt-activity-edit-video-title');
  const activityEditVideoUpload = document.getElementById('tt-activity-edit-video-upload');
  const activityEditVideoUploadBtn = document.getElementById('tt-activity-edit-video-upload-btn');
  const activityEditVideoStatus = document.getElementById('tt-activity-edit-video-status');
  const activityEditSave = document.getElementById('tt-activity-edit-save');
  const activityEditCancel = document.getElementById('tt-activity-edit-cancel');
  const activityEditClose = document.getElementById('tt-activity-edit-close');
  const activityEditStatus = document.getElementById('tt-activity-edit-status');
  const confirmBackdrop = document.getElementById('tt-confirm-backdrop');
  const confirmMessage = document.getElementById('tt-confirm-message');
  const confirmOk = document.getElementById('tt-confirm-ok');
  const confirmCancel = document.getElementById('tt-confirm-cancel');
  const actStepLabel = document.getElementById('tt-act-step-label');
  const actSummary = document.getElementById('tt-act-summary');
  const actStepType = document.getElementById('tt-act-step-type');
  const actStepBrand = document.getElementById('tt-act-step-brand');
  const actStepParts = document.getElementById('tt-act-step-parts');
  const actSearch = document.getElementById('tt-activity-search');
  const actList = document.getElementById('tt-activity-list');
  const actPagination = document.getElementById('tt-activity-pagination');
  const actNextType = document.getElementById('tt-act-next-type');
  const actNextBrand = document.getElementById('tt-act-next-brand');
  const actBackBrand = document.getElementById('tt-act-back-brand');
  const actBackParts = document.getElementById('tt-act-back-parts');
  const actStepProblem = document.getElementById('tt-act-step-problem');
  const actProblemInput = document.getElementById('tt-act-problem');
  const actPredioSelect = document.getElementById('tt-act-predio');
  const actNextProblem = document.getElementById('tt-act-next-problem');
  const actBackProblem = document.getElementById('tt-act-back-problem');
  const actStepCode = document.getElementById('tt-act-step-code');
  const actCodeSearch = document.getElementById('tt-act-code-search');
  const actCodeList = document.getElementById('tt-act-code-list');
  const actItSelect = document.getElementById('tt-act-it-select');
  const actItPreview = document.getElementById('tt-act-it-preview');
  const actItTitle = document.getElementById('tt-act-it-title');
  const actItUpload = document.getElementById('tt-act-it-upload');
  const actItUploadBtn = document.getElementById('tt-act-it-upload-btn');
  const actItStatus = document.getElementById('tt-act-it-status');
  const actVideoSelect = document.getElementById('tt-act-video-select');
  const actVideoPreview = document.getElementById('tt-act-video-preview');
  const actVideoTitle = document.getElementById('tt-act-video-title');
  const actVideoUpload = document.getElementById('tt-act-video-upload');
  const actVideoUploadBtn = document.getElementById('tt-act-video-upload-btn');
  const actVideoStatus = document.getElementById('tt-act-video-status');
  const actBackCode = document.getElementById('tt-act-back-code');
  const actSave = document.getElementById('tt-act-save');
  const activityEditPredio = document.getElementById('tt-activity-edit-predio');
  let itemsCache = [];
  let atividadesCache = [];
  let atividadesArchiveCache = [];
  let editingActivityId = null;
  let editingActivityItem = null;
  let selectedMelhoriaBqr = '';
  let confirmResolver = null;
  let activityType = '';
  let activityBrand = '';
  let activityStep = 'type';
  const masterCache = {}; // cache by brand (string)
  const pageState = { page: 1, pageSize: 48 };
  const activityListPageState = { page: 1, pageSize: 12 };
  let selectedPart = null;
  let selectedCode = '';
  let selectedItAssetId = '';
  let selectedVideoRepAssetId = '';
  let problemText = '';
  let selectedPredio = (actPredioSelect?.value || '').trim();
  const melhoriaBqriCache = new Map();
  const operationalAssetCache = { it: [], video_rep: [] };

  const ITEM_OPTIONS = [
    'Limpeza',
    'Colagem',
    'Solda',
    'Aquecimento',
    'Reparo',
    'Montagem/Desmontagem',
    'Pintura',
    'Polimento',
    'Elétrica',
    'Outros',
  ];
  const ITEM_OPTIONS_INSPECAO = ['Inspeção'];
  const PREDIO_OPTIONS = [
    'BODY SHOP',
    'PAINT SHOP',
    'TRIM SHOP',
    'F. ASSEMBLY',
    'SMALL PARTS',
    'FAI',
    'PDI',
    'WH01',
    'WH180',
    'PRÉDIO 11',
    'DOOWON',
    'RG LOG',
  ];
  const BASE_BQRI_OPTIONS = ['MELHORIA', 'LOGISTICA', 'MOVIMENTAÇÃO', 'PROCESSO', 'ENGENHARIA', 'SOLICITAÇÃO FORNECEDOR'];
  const BASE_BQRI_OPTION_KEYS = new Set(BASE_BQRI_OPTIONS.map((value) => String(value || '').trim().toUpperCase()));
  const OPERATIONAL_ASSET_META = {
    it: {
      label: 'IT',
      empty: 'Nenhuma IT vinculada.',
      selectEmpty: 'Sem IT vinculada',
    },
    video_rep: {
      label: 'Video Rep.',
      empty: 'Nenhum vídeo vinculado.',
      selectEmpty: 'Sem vídeo vinculado',
    },
  };
  const createAssetControls = {
    it: { select: actItSelect, preview: actItPreview, title: actItTitle, upload: actItUpload, button: actItUploadBtn, status: actItStatus },
    video_rep: { select: actVideoSelect, preview: actVideoPreview, title: actVideoTitle, upload: actVideoUpload, button: actVideoUploadBtn, status: actVideoStatus },
  };
  const editAssetControls = {
    it: { select: activityEditItSelect, preview: activityEditItPreview, title: activityEditItTitle, upload: activityEditItUpload, button: activityEditItUploadBtn, status: activityEditItStatus },
    video_rep: { select: activityEditVideoSelect, preview: activityEditVideoPreview, title: activityEditVideoTitle, upload: activityEditVideoUpload, button: activityEditVideoUploadBtn, status: activityEditVideoStatus },
  };

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function normalizeBqriKey(value) {
    return String(value || '').trim().toUpperCase();
  }

  function activityTypeFromDisplayId(item) {
    const displayId = String(item?.display_id || '').trim().toUpperCase();
    return displayId.endsWith('/INSP') ? 'inspecao' : 'retrabalho';
  }

  function uniqueSorted(values) {
    return Array.from(new Set((values || [])
      .map((value) => String(value || '').trim())
      .filter((value) => value)))
      .sort((a, b) => a.localeCompare(b, 'pt-BR', { sensitivity: 'base' }));
  }

  function keepSelectValue(selectEl, html, fallback = '') {
    if (!selectEl) return;
    const previous = selectEl.value || fallback || '';
    selectEl.innerHTML = html;
    if (previous && Array.from(selectEl.options).some((option) => option.value === previous)) {
      selectEl.value = previous;
    }
  }

  function syncCodeFilters(items = []) {
    if (!filterCodesItem) return;
    const options = ['<option value="">Atividade/Item (todos)</option>']
      .concat(uniqueSorted((items || []).map((item) => item.item))
        .map((item) => `<option value="${escapeHtml(item)}">${escapeHtml(item)}</option>`));
    keepSelectValue(filterCodesItem, options.join(''));
  }

  function syncActivityFilters() {
    const source = [...(atividadesCache || []), ...(atividadesArchiveCache || [])];
    if (filterActivitiesPredio) {
      const options = ['<option value="">Prédio (todos)</option>']
        .concat(uniqueSorted(source.map((item) => item.predio))
          .map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`));
      keepSelectValue(filterActivitiesPredio, options.join(''));
    }
    if (filterActivitiesCode) {
      const options = ['<option value="">Código (todos)</option>']
        .concat(uniqueSorted(source.map((item) => item.code))
          .map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`));
      keepSelectValue(filterActivitiesCode, options.join(''));
    }
  }

  function normalizeAssetId(value) {
    const parsed = Number.parseInt(String(value || '').trim(), 10);
    return Number.isFinite(parsed) && parsed > 0 ? String(parsed) : '';
  }

  function setAssetControlStatus(control, message = '') {
    if (control?.status) control.status.textContent = message || '';
  }

  function findOperationalAsset(kind, assetId) {
    const normalizedId = normalizeAssetId(assetId);
    if (!normalizedId) return null;
    return (operationalAssetCache[kind] || []).find((item) => normalizeAssetId(item?.id) === normalizedId) || null;
  }

  function populateAssetSelect(control, kind, selectedId = '') {
    if (!control?.select) return;
    const meta = OPERATIONAL_ASSET_META[kind];
    const items = operationalAssetCache[kind] || [];
    const normalizedSelected = normalizeAssetId(selectedId);
    const options = [`<option value="">${escapeHtml(meta.selectEmpty)}</option>`];
    items.forEach((item) => {
      const itemId = normalizeAssetId(item?.id);
      if (!itemId) return;
      const label = String(item?.title || item?.original_name || `${meta.label} ${itemId}`).trim();
      options.push(`<option value="${escapeHtml(itemId)}">${escapeHtml(label)}</option>`);
    });
    control.select.innerHTML = options.join('');
    control.select.value = normalizedSelected;
  }

  function renderAssetPreview(control, kind, assetId) {
    if (!control?.preview) return;
    const meta = OPERATIONAL_ASSET_META[kind];
    const asset = findOperationalAsset(kind, assetId);
    if (!asset) {
      control.preview.innerHTML = escapeHtml(meta.empty);
      return;
    }
    const label = String(asset.title || asset.original_name || `${meta.label} ${asset.id || ''}`).trim();
    const originalName = String(asset.original_name || '').trim();
    const downloadUrl = String(asset.download_url || '').trim();
    control.preview.innerHTML = downloadUrl
      ? `<a class="link link-primary font-medium" href="${escapeHtml(downloadUrl)}" target="_blank" rel="noopener">${escapeHtml(label)}</a>${originalName ? `<div class="text-xs text-base-content/60 mt-1">${escapeHtml(originalName)}</div>` : ''}`
      : escapeHtml(label);
  }

  async function loadOperationalAssets(kind, force = false) {
    if (!force && (operationalAssetCache[kind] || []).length) {
      return operationalAssetCache[kind] || [];
    }
    const url = new URL(operationalAssetsUrl, window.location.origin);
    url.searchParams.set('kind', kind);
    const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
    const payload = await response.json();
    if (!response.ok || !payload.ok) {
      throw new Error(payload.error || 'Falha ao carregar arquivos operacionais.');
    }
    operationalAssetCache[kind] = Array.isArray(payload.items) ? payload.items : [];
    return operationalAssetCache[kind];
  }

  function prependOperationalAsset(kind, item) {
    const current = Array.isArray(operationalAssetCache[kind]) ? operationalAssetCache[kind] : [];
    const targetId = normalizeAssetId(item?.id);
    operationalAssetCache[kind] = [item, ...current.filter((entry) => normalizeAssetId(entry?.id) !== targetId)];
  }

  async function hydrateAssetControl(kind, control, selectedId = '', force = false) {
    if (!control) return;
    try {
      await loadOperationalAssets(kind, force);
      populateAssetSelect(control, kind, selectedId);
      renderAssetPreview(control, kind, selectedId);
      setAssetControlStatus(control, '');
    } catch (error) {
      populateAssetSelect(control, kind, '');
      renderAssetPreview(control, kind, '');
      setAssetControlStatus(control, error?.message || 'Falha ao carregar arquivos.');
    }
  }

  function clearAssetControl(kind, control) {
    if (!control) return;
    if (control.title) control.title.value = '';
    if (control.upload) control.upload.value = '';
    setAssetControlStatus(control, '');
    populateAssetSelect(control, kind, '');
    renderAssetPreview(control, kind, '');
  }

  async function uploadAssetFromControl(kind, control) {
    const file = control?.upload?.files?.[0];
    if (!file) {
      setAssetControlStatus(control, 'Selecione um arquivo.');
      toast('warning', `Selecione um arquivo para ${OPERATIONAL_ASSET_META[kind].label}.`);
      return null;
    }

    const formData = new FormData();
    formData.append('kind', kind);
    formData.append('file', file);
    const title = (control?.title?.value || '').trim();
    if (title) formData.append('title', title);

    if (control?.button) {
      control.button.disabled = true;
      control.button.classList.add('loading');
    }
    setAssetControlStatus(control, 'Enviando...');
    try {
      const response = await fetch(operationalAssetUploadUrl, { method: 'POST', body: formData });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao enviar arquivo.');
      }
      const item = payload.item || null;
      if (item) prependOperationalAsset(kind, item);
      if (control.upload) control.upload.value = '';
      if (control.title) control.title.value = '';
      setAssetControlStatus(control, 'Upload concluído.');
      return item;
    } catch (error) {
      const message = error?.message || 'Falha ao enviar arquivo.';
      setAssetControlStatus(control, message);
      toast('error', message);
      return null;
    } finally {
      if (control?.button) {
        control.button.disabled = false;
        control.button.classList.remove('loading');
      }
    }
  }

  function bindAssetControl(kind, control, onSelected) {
    if (!control) return;
    if (control.select) {
      control.select.addEventListener('change', () => {
        const value = normalizeAssetId(control.select.value);
        renderAssetPreview(control, kind, value);
        setAssetControlStatus(control, '');
        onSelected(value);
        updateEditAssetSummaries();
      });
    }
    if (control.button) {
      control.button.addEventListener('click', async () => {
        const item = await uploadAssetFromControl(kind, control);
        if (!item) return;
        const value = normalizeAssetId(item.id);
        populateAssetSelect(control, kind, value);
        renderAssetPreview(control, kind, value);
        onSelected(value);
        updateEditAssetSummaries();
        toast('success', `${OPERATIONAL_ASSET_META[kind].label} enviada com sucesso.`);
      });
    }
  }

  async function hydrateCreateAssetControls(force = false) {
    await Promise.all([
      hydrateAssetControl('it', createAssetControls.it, selectedItAssetId, force),
      hydrateAssetControl('video_rep', createAssetControls.video_rep, selectedVideoRepAssetId, force),
    ]);
  }

  async function hydrateEditAssetControls(item, force = false) {
    await Promise.all([
      hydrateAssetControl('it', editAssetControls.it, item?.it_asset_id, force),
      hydrateAssetControl('video_rep', editAssetControls.video_rep, item?.video_rep_asset_id, force),
    ]);
    updateEditAssetSummaries();
  }

  let editAssetModal = null;
  let editAssetModalTitle = null;
  let editAssetModalBody = null;
  let editAssetItSummary = null;
  let editAssetVideoSummary = null;
  let activityEditModal = null;
  let activityEditModalBody = null;

  function editAssetSummaryText(kind) {
    const control = editAssetControls[kind];
    const value = normalizeAssetId(control?.select?.value || '');
    const asset = findOperationalAsset(kind, value);
    if (!asset) return kind === 'it' ? 'Nenhuma IT vinculada' : 'Nenhum video vinculado';
    return String(asset.title || asset.original_name || `${OPERATIONAL_ASSET_META[kind].label} ${value}`).trim();
  }

  function updateEditAssetSummaries() {
    if (editAssetItSummary) editAssetItSummary.textContent = editAssetSummaryText('it');
    if (editAssetVideoSummary) editAssetVideoSummary.textContent = editAssetSummaryText('video_rep');
  }

  function showActivityEditModal() {
    if (!activityEditModal) return;
    activityEditModal.hidden = false;
    activityEditModal.style.display = 'flex';
    document.body.classList.add('overflow-hidden');
  }

  function hideActivityEditModal() {
    if (!activityEditModal) return;
    activityEditModal.hidden = true;
    activityEditModal.style.display = 'none';
    document.body.classList.remove('overflow-hidden');
  }

  function setupActivityEditModal() {
    if (!activityEditCard || activityEditModal) return;
    activityEditModal = document.createElement('div');
    activityEditModal.id = 'tt-activity-edit-modal';
    activityEditModal.className = 'fixed inset-0 z-40 hidden items-center justify-center bg-base-300/60 p-4';
    activityEditModal.hidden = true;
    activityEditModal.style.display = 'none';
    activityEditModal.innerHTML = `
      <div class="w-full max-w-5xl max-h-[92vh] overflow-hidden rounded-xl border border-base-300 bg-base-100 shadow-xl">
        <div class="flex items-center justify-between gap-3 border-b border-base-300 p-4">
          <div>
            <p class="text-xs uppercase tracking-[0.18em] text-base-content/50">Cadastro de Atividade</p>
            <h3 class="text-lg font-bold">Editar atividade</h3>
          </div>
          <button type="button" class="btn btn-ghost btn-sm" data-activity-edit-modal-close>Fechar</button>
        </div>
        <div id="tt-activity-edit-modal-body" class="max-h-[calc(92vh-4.5rem)] overflow-auto p-4"></div>
      </div>
    `;
    document.body.appendChild(activityEditModal);
    activityEditModalBody = document.getElementById('tt-activity-edit-modal-body');
    activityEditModalBody.appendChild(activityEditCard);
    activityEditCard.classList.remove('border', 'border-base-300', 'bg-base-100', 'p-4');
    activityEditCard.classList.add('p-0');
    activityEditModal.addEventListener('click', (event) => {
      if (event.target === activityEditModal || event.target.closest('[data-activity-edit-modal-close]')) {
        closeActivityEdit();
      }
    });
  }

  function openEditAssetModal(kind) {
    if (!editAssetModal || !editAssetModalBody) return;
    const targetPane = editAssetModalBody.querySelector(`[data-edit-asset-pane="${kind}"]`);
    if (!targetPane) return;
    Array.from(editAssetModalBody.querySelectorAll('[data-edit-asset-pane]')).forEach((pane) => {
      pane.hidden = pane !== targetPane;
    });
    if (editAssetModalTitle) editAssetModalTitle.textContent = kind === 'it' ? 'Vincular IT' : 'Vincular Video';
    editAssetModal.hidden = false;
    editAssetModal.style.display = 'flex';
    const firstSelect = targetPane.querySelector('select');
    if (firstSelect?.focus) firstSelect.focus();
  }

  function closeEditAssetModal() {
    if (!editAssetModal) return;
    editAssetModal.hidden = true;
    editAssetModal.style.display = 'none';
    updateEditAssetSummaries();
  }

  function setupEditAssetPopups() {
    if (!activityEditCard || editAssetModal) return;
    const itCard = activityEditItSelect?.closest('.rounded-xl');
    const videoCard = activityEditVideoSelect?.closest('.rounded-xl');
    if (!itCard || !videoCard) return;
    const assetGrid = itCard.parentElement;

    const compact = document.createElement('div');
    compact.className = 'grid grid-cols-1 md:grid-cols-2 gap-3';
    compact.innerHTML = `
      <button type="button" class="rounded-xl border border-base-300 bg-base-200/50 p-4 text-left hover:border-primary hover:bg-primary/10 transition" data-edit-asset-open="it">
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0">
            <p class="font-semibold">IT</p>
            <p id="tt-activity-edit-it-summary" class="text-sm text-base-content/65 mt-1 truncate">Nenhuma IT vinculada</p>
          </div>
          <span class="material-icons text-primary">description</span>
        </div>
      </button>
      <button type="button" class="rounded-xl border border-base-300 bg-base-200/50 p-4 text-left hover:border-primary hover:bg-primary/10 transition" data-edit-asset-open="video_rep">
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0">
            <p class="font-semibold">Video Rep.</p>
            <p id="tt-activity-edit-video-summary" class="text-sm text-base-content/65 mt-1 truncate">Nenhum video vinculado</p>
          </div>
          <span class="material-icons text-secondary">smart_display</span>
        </div>
      </button>
    `;
    assetGrid.parentElement.insertBefore(compact, assetGrid);
    assetGrid.classList.add('hidden');

    editAssetModal = document.createElement('div');
    editAssetModal.id = 'tt-activity-edit-asset-modal';
    editAssetModal.className = 'fixed inset-0 z-50 hidden items-center justify-center bg-base-300/60 p-4';
    editAssetModal.hidden = true;
    editAssetModal.style.display = 'none';
    editAssetModal.innerHTML = `
      <div class="w-full max-w-2xl rounded-xl border border-base-300 bg-base-100 shadow-xl">
        <div class="flex items-center justify-between gap-3 border-b border-base-300 p-4">
          <div>
            <p class="it-kicker text-xs uppercase tracking-[0.18em] text-base-content/50">Arquivo operacional</p>
            <h3 id="tt-activity-edit-asset-modal-title" class="text-lg font-bold">Vincular arquivo</h3>
          </div>
          <button type="button" class="btn btn-ghost btn-sm" data-edit-asset-close>Fechar</button>
        </div>
        <div id="tt-activity-edit-asset-modal-body" class="p-4"></div>
      </div>
    `;
    document.body.appendChild(editAssetModal);
    editAssetModalTitle = document.getElementById('tt-activity-edit-asset-modal-title');
    editAssetModalBody = document.getElementById('tt-activity-edit-asset-modal-body');
    editAssetItSummary = document.getElementById('tt-activity-edit-it-summary');
    editAssetVideoSummary = document.getElementById('tt-activity-edit-video-summary');

    itCard.dataset.editAssetPane = 'it';
    videoCard.dataset.editAssetPane = 'video_rep';
    editAssetModalBody.appendChild(itCard);
    editAssetModalBody.appendChild(videoCard);
    videoCard.hidden = true;

    compact.addEventListener('click', (event) => {
      const button = event.target.closest('[data-edit-asset-open]');
      if (!button) return;
      openEditAssetModal(button.dataset.editAssetOpen || 'it');
    });
    editAssetModal.addEventListener('click', (event) => {
      if (event.target === editAssetModal || event.target.closest('[data-edit-asset-close]')) {
        closeEditAssetModal();
      }
    });
  }

  function renderActivityAssetCell(item, kind) {
    const rawLabel = kind === 'it'
      ? (item?.it_asset_label || item?.it_asset_name || '')
      : (item?.video_rep_asset_label || item?.video_rep_asset_name || '');
    const rawUrl = kind === 'it'
      ? (item?.it_asset_url || '')
      : (item?.video_rep_asset_url || '');
    const label = String(rawLabel || '').trim();
    const url = String(rawUrl || '').trim();
    if (!url) {
      return '<span class="text-xs text-base-content/45">-</span>';
    }
    return `<a class="link link-primary text-sm" href="${escapeHtml(url)}" target="_blank" rel="noopener">${escapeHtml(label || 'Abrir')}</a>`;
  }

  function hideMelhoriaCard() {
    if (activityEditMelhoriaCard) activityEditMelhoriaCard.classList.add('hidden');
    if (activityEditMelhoriaCount) activityEditMelhoriaCount.textContent = '';
    if (activityEditMelhoriaItems) activityEditMelhoriaItems.innerHTML = '';
    selectedMelhoriaBqr = '';
  }

  function renderMelhoriaCard(melhoriaItems, selectedValue) {
    if (!activityEditMelhoriaCard || !activityEditMelhoriaItems || !activityEditMelhoriaCount) return;
    const items = Array.isArray(melhoriaItems) ? melhoriaItems : [];
    const selectedKey = normalizeBqriKey(selectedValue);
    const selectedBqrKey = normalizeBqriKey(selectedMelhoriaBqr || selectedValue);
    const shouldShow = selectedKey === 'MELHORIA' || items.some((entry) => normalizeBqriKey(entry?.bqr) === selectedBqrKey);
    if (!shouldShow) {
      hideMelhoriaCard();
      return;
    }

    activityEditMelhoriaCard.classList.remove('hidden');
    activityEditMelhoriaCount.textContent = items.length ? `${items.length} melhoria(s)` : '0 melhoria';

    if (!items.length) {
      activityEditMelhoriaItems.innerHTML = '<div class="rounded-xl border border-dashed border-base-300 bg-base-100/70 p-4 text-sm text-base-content/70">Nenhuma melhoria encontrada para este part number.</div>';
      return;
    }

    activityEditMelhoriaItems.innerHTML = items.map((entry) => {
      const bqr = String(entry?.bqr || '').trim();
      const isSelected = normalizeBqriKey(bqr) === selectedBqrKey;
      const partNumber = String(entry?.part_number || editingActivityItem?.part_number || '-').trim() || '-';
      const partName = String(entry?.part_name || editingActivityItem?.part_name || '-').trim() || '-';
      const modelo = String(entry?.modelo || editingActivityItem?.modelo || '-').trim() || '-';
      const descricao = String(entry?.descricao || editingActivityItem?.problema || '-').trim() || '-';
      const bp = String(entry?.bp || '-').trim() || '-';
      return `
        <button
          type="button"
          class="w-full rounded-xl border p-4 text-left transition ${isSelected ? 'border-primary bg-primary/10 shadow-sm' : 'border-base-300 bg-base-100 hover:border-primary/40 hover:bg-base-100'}"
          data-melhoria-bqr="${escapeHtml(bqr)}"
        >
          <div class="flex flex-wrap items-start justify-between gap-2">
            <div>
              <p class="text-xs uppercase tracking-[0.18em] text-base-content/50">BQR</p>
              <p class="mt-1 font-mono font-semibold">${escapeHtml(bqr || '-')}</p>
            </div>
            ${isSelected ? '<span class="badge badge-primary badge-sm">Selecionado</span>' : '<span class="badge badge-ghost badge-sm">Usar este BQR</span>'}
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3 mt-3">
            <div>
              <p class="text-xs uppercase tracking-[0.18em] text-base-content/50">Part Number</p>
              <p class="mt-1 text-sm font-semibold">${escapeHtml(partNumber)}</p>
            </div>
            <div>
              <p class="text-xs uppercase tracking-[0.18em] text-base-content/50">Part Name</p>
              <p class="mt-1 text-sm">${escapeHtml(partName)}</p>
            </div>
            <div>
              <p class="text-xs uppercase tracking-[0.18em] text-base-content/50">Modelo</p>
              <p class="mt-1 text-sm">${escapeHtml(modelo)}</p>
            </div>
            <div>
              <p class="text-xs uppercase tracking-[0.18em] text-base-content/50">BP</p>
              <p class="mt-1 text-sm whitespace-pre-wrap">${escapeHtml(bp)}</p>
            </div>
            <div>
              <p class="text-xs uppercase tracking-[0.18em] text-base-content/50">Descrição do Problema</p>
              <p class="mt-1 text-sm">${escapeHtml(descricao)}</p>
            </div>
          </div>
        </button>
      `;
    }).join('');
  }

  function getFilteredActivities() {
    const search = (searchActivitiesInput?.value || '').toLowerCase();
    const tipoFilter = (filterActivitiesTipo?.value || '').toLowerCase();
    const marcaFilter = (filterActivitiesMarca?.value || '').toLowerCase();
    const statusFilter = (filterActivitiesStatus?.value || 'ativos').toLowerCase();
    const predioFilter = (filterActivitiesPredio?.value || '').toLowerCase();
    const codeFilter = (filterActivitiesCode?.value || '').toLowerCase();
    const assetFilter = (filterActivitiesAsset?.value || '').toLowerCase();
    const source = statusFilter === 'arquivados'
      ? atividadesArchiveCache
      : statusFilter === ''
        ? [...(atividadesCache || []), ...(atividadesArchiveCache || [])]
        : atividadesCache;

    return (source || []).filter((item) => {
      const tipo = activityTypeFromDisplayId(item);
      const hasIt = !!normalizeAssetId(item.it_asset_id);
      const hasVideo = !!normalizeAssetId(item.video_rep_asset_id);
      const matchesTipo = !tipoFilter || tipo === tipoFilter;
      const matchesMarca = !marcaFilter || (item.marca || '').toLowerCase() === marcaFilter;
      const matchesPredio = !predioFilter || (item.predio || '').toLowerCase() === predioFilter;
      const matchesCode = !codeFilter || (item.code || '').toLowerCase() === codeFilter;
      const matchesAsset = !assetFilter
        || (assetFilter === 'it' && hasIt)
        || (assetFilter === 'no-it' && !hasIt)
        || (assetFilter === 'video' && hasVideo)
        || (assetFilter === 'no-video' && !hasVideo)
        || (assetFilter === 'both' && hasIt && hasVideo)
        || (assetFilter === 'none' && !hasIt && !hasVideo);
      const hay = [
        item.display_id,
        item.marca,
        item.modelo,
        item.part_number,
        item.part_name,
        item.problema,
        item.predio,
        item.code,
        item.bqri,
        item.bp,
        item.it_asset_label,
        item.video_rep_asset_label,
      ]
        .map((value) => (value || '').toLowerCase())
        .join(' ');
      const matchesSearch = !search || hay.includes(search);
      return matchesTipo && matchesMarca && matchesPredio && matchesCode && matchesAsset && matchesSearch;
    });
  }

  function renderActivitiesPagination(totalItems) {
    if (!activitiesPaginationEl) return;
    if (!totalItems) {
      activitiesPaginationEl.innerHTML = '';
      return;
    }

    const totalPages = Math.max(1, Math.ceil(totalItems / activityListPageState.pageSize));
    activityListPageState.page = Math.min(Math.max(1, activityListPageState.page), totalPages);
    const start = ((activityListPageState.page - 1) * activityListPageState.pageSize) + 1;
    const end = Math.min(activityListPageState.page * activityListPageState.pageSize, totalItems);
    const prevDisabled = activityListPageState.page <= 1;
    const nextDisabled = activityListPageState.page >= totalPages;

    activitiesPaginationEl.innerHTML = `
      <span class="text-sm text-base-content/70">Exibindo ${start}-${end} de ${totalItems} atividade(s)</span>
      <div class="join">
        <button type="button" class="btn btn-sm join-item" data-activities-page="prev" ${prevDisabled ? 'disabled' : ''}>Anterior</button>
        <button type="button" class="btn btn-sm btn-ghost join-item pointer-events-none">Página ${activityListPageState.page} / ${totalPages}</button>
        <button type="button" class="btn btn-sm join-item" data-activities-page="next" ${nextDisabled ? 'disabled' : ''}>Próxima</button>
      </div>
    `;
  }

  function populatePredioSelect(selectEl, selected = '') {
    if (!selectEl) return;
    const options = ['<option value="">Selecione</option>'].concat(PREDIO_OPTIONS.map((p) => `<option>${p}</option>`));
    selectEl.innerHTML = options.join('');
    if (selected) {
      selectEl.value = selected;
    }
  }

  const navButtons = Array.from(document.querySelectorAll('[data-nav]'));
  let currentTab = 'ver';
  let currentListTab = 'activities';

  function syncNav() {
    const key = currentTab === 'ver' ? currentListTab : currentTab;
    navButtons.forEach((btn) => {
      const isActive = btn.dataset.nav === key;
      btn.classList.toggle('is-active', isActive);
      btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
    });
  }

  function showTab(name) {
    currentTab = name;
    panels.forEach((p) => {
      const isActive = p.dataset.tabPanel === name;
      p.hidden = !isActive;
    });
    tabs.forEach((t) => {
      const isActive = t.dataset.tab === name;
      t.classList.toggle('active', isActive);
      t.setAttribute('aria-selected', isActive ? 'true' : 'false');
    });
    syncNav();
  }

  tabs.forEach((btn) => {
    btn.addEventListener('click', () => showTab(btn.dataset.tab));
  });
  navButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      const key = btn.dataset.nav;
      if (key === 'activities' || key === 'codes') {
        showListTab(key);
        showTab('ver');
      } else {
        showTab(key);
      }
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
  });
  // Default tab
  showTab('ver');

  function populateItemOptions(tipoValue, currentValue = '') {
    if (!itemSelect) return;
    const normalized = (tipoValue || '').toLowerCase();
    const options = normalized === 'inspecao' ? ITEM_OPTIONS_INSPECAO : ITEM_OPTIONS;
    const includePlaceholder = normalized !== 'inspecao';
    const parts = [];
    if (includePlaceholder) {
      parts.push('<option value="">Selecione</option>');
    }
    options.forEach((opt) => {
      const selected = currentValue === opt ? ' selected' : '';
      parts.push(`<option${selected}>${opt}</option>`);
    });
    itemSelect.innerHTML = parts.join('');
    if (!itemSelect.value && normalized === 'inspecao') {
      itemSelect.value = 'Inspeção';
    }
  }

  if (tipoSelect) {
    populateItemOptions(tipoSelect.value, itemSelect?.value);
    tipoSelect.addEventListener('change', () => {
      populateItemOptions(tipoSelect.value, itemSelect?.value);
    });
  }

  function formatTempo(rawValue, finalize = false) {
    const digits = String(rawValue || '').replace(/\D/g, '').slice(0, 6);
    if (!digits) return '';
    if (digits.length <= 2) {
      if (digits.length === 2 && !finalize) return `${digits}:`;
      return digits;
    }
    if (digits.length <= 4) {
      const hh = digits.slice(0, 2);
      const mm = digits.slice(2);
      if (digits.length === 4 && !finalize) return `${hh}:${mm}:`;
      return `${hh}:${mm}`;
    }
    return `${digits.slice(0, 2)}:${digits.slice(2, 4)}:${digits.slice(4)}`;
  }

  if (tempoInput) {
    tempoInput.addEventListener('input', () => {
      const formatted = formatTempo(tempoInput.value, false);
      tempoInput.value = formatted;
    });

    tempoInput.addEventListener('blur', () => {
      tempoInput.value = formatTempo(tempoInput.value, true);
    });
  }

  populatePredioSelect(actPredioSelect, selectedPredio);
  populatePredioSelect(activityEditPredio);

  function setAlert(message, type = 'info') {
    if (!alertBox) return;
    const tone = {
      info: 'alert-info',
      success: 'alert-success',
      warning: 'alert-warning',
      error: 'alert-error',
    }[type] || 'alert-info';
    if (!message) {
      alertBox.className = 'alert hidden';
      alertBox.textContent = '';
      return;
    }
    alertBox.className = `alert ${tone} shadow-sm`;
    alertBox.textContent = message;
  }

  // Force confirm overlay hidden on load to avoid any flash
  setConfirmVisible(false);

  function toast(type, message) {
    if (window.showToast) {
      showToast(type, message);
      return;
    }
    const fallback = type === 'error' ? 'error' : type === 'warning' ? 'warning' : type === 'success' ? 'success' : 'info';
    setAlert(message, fallback);
  }

  function setConfirmVisible(show) {
    if (!confirmBackdrop) return;
    confirmBackdrop.hidden = !show;
    confirmBackdrop.style.display = show ? 'flex' : 'none';
    confirmBackdrop.style.pointerEvents = show ? 'auto' : 'none';
  }

  function hideConfirm() {
    setConfirmVisible(false);
    confirmResolver = null;
  }

  function appConfirm(message) {
    if (!confirmBackdrop || !confirmOk || !confirmCancel || !confirmMessage) {
      return Promise.resolve(window.confirm ? window.confirm(message || 'Confirmar?') : false);
    }
    hideConfirm();
    return new Promise((resolve) => {
      confirmResolver = resolve;
      confirmMessage.textContent = message || 'Confirmar?';
      setConfirmVisible(true);
      confirmOk.focus();
    });
  }

  function setStatus(message) {
    if (!statusEl) return;
    statusEl.textContent = message || '';
  }

  function setUploadStatus(message) {
    if (!uploadStatus) return;
    uploadStatus.textContent = message || '';
  }

  function setSubmitting(isSubmitting) {
    const btn = document.getElementById('tt-submit');
    if (!btn) return;
    btn.disabled = isSubmitting;
    btn.classList.toggle('loading', isSubmitting);
  }

  function setUploadSubmitting(isSubmitting) {
    if (!uploadSubmit) return;
    uploadSubmit.disabled = isSubmitting || !(uploadFile?.files?.length);
    uploadSubmit.classList.toggle('loading', isSubmitting);
  }

  async function fetchList() {
    try {
      const res = await fetch('/sqe/registros/cadastro/takttime');
      const data = await res.json();
      itemsCache = data.items || [];
      atividadesCache = data.atividades || [];
      atividadesArchiveCache = data.atividades_arquivadas || [];
      syncCodeFilters(itemsCache);
      syncActivityFilters();
      renderTables(itemsCache);
    } catch (err) {
      renderTables([]);
      setAlert('Não foi possível carregar a lista.', 'error');
    }
  }

  async function refreshLists(btn) {
    try {
      if (btn) {
        btn.disabled = true;
        btn.classList.add('loading');
      }
      await fetchList();
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.classList.remove('loading');
      }
    }
  }

  function renderTables(items) {
    // Lista de Códigos
    if (tableBodyCodes) {
      const search = (searchCodesInput?.value || '').toLowerCase();
      const tipoFilter = (filterCodesTipo?.value || '').toLowerCase();
      const itemFilter = (filterCodesItem?.value || '').toLowerCase();
      const filtered = (items || []).filter((item) => {
        const matchesTipo = !tipoFilter || (item.tipo || '').toLowerCase() === tipoFilter;
        const matchesItem = !itemFilter || (item.item || '').toLowerCase() === itemFilter;
        const hay = [item.code, item.atividade, item.conteudo, item.item].map((v) => (v || '').toLowerCase()).join(' ');
        const matchesSearch = !search || hay.includes(search);
        return matchesTipo && matchesItem && matchesSearch;
      });
      if (!filtered.length) {
        tableBodyCodes.innerHTML = '<tr><td colspan="8" class="py-10 text-center text-base-content/55">Nenhum código encontrado.</td></tr>';
      } else {
        tableBodyCodes.innerHTML = filtered
          .map((item) => {
            const tipo = item.tipo === 'inspecao' ? 'Inspeção' : item.tipo === 'retrabalho' ? 'Retrabalho' : '';
            const conteudo = item.conteudo || '';
            const tempo = item.tempo || '';
            const atividade = item.atividade || '';
            const atividadeEng = item.atividade_eng || '';
            const code = item.code || '';
            const itemLabel = item.item || '';
            return `<tr>
              <td class="whitespace-nowrap"><strong class="font-mono text-primary">${escapeHtml(code)}</strong></td>
              <td><span class="badge badge-sm ${item.tipo === 'inspecao' ? 'badge-info' : 'badge-warning'} badge-outline whitespace-nowrap">${escapeHtml(tipo)}</span></td>
              <td class="whitespace-nowrap">${escapeHtml(itemLabel)}</td>
              <td class="tt-text-cell">${escapeHtml(conteudo)}</td>
              <td class="tt-text-cell">${escapeHtml(atividade)}</td>
              <td class="tt-text-cell text-base-content/70">${escapeHtml(atividadeEng)}</td>
              <td class="whitespace-nowrap font-mono">${escapeHtml(tempo)}</td>
              <td class="whitespace-nowrap text-right">
                <button class="btn btn-ghost btn-sm btn-square" data-action="edit" data-code="${escapeHtml(code)}" title="Editar código" aria-label="Editar código ${escapeHtml(code)}"><span class="material-icons text-base">edit</span></button>
                ${canDelete ? `<button class="btn btn-ghost btn-sm btn-square text-error" data-action="delete" data-code="${escapeHtml(code)}" title="Excluir código" aria-label="Excluir código ${escapeHtml(code)}"><span class="material-icons text-base">delete</span></button>` : ''}
              </td>
            </tr>`;
          })
          .join('');
      }
    }

    // Lista de Atividades
    if (tableBodyActivities) {
      const statusFilter = (filterActivitiesStatus?.value || 'ativos').toLowerCase();
      const list = getFilteredActivities();
      const totalPages = Math.max(1, Math.ceil(list.length / activityListPageState.pageSize));
      activityListPageState.page = Math.min(Math.max(1, activityListPageState.page), totalPages);
      const startIndex = (activityListPageState.page - 1) * activityListPageState.pageSize;
      const pageItems = list.slice(startIndex, startIndex + activityListPageState.pageSize);
      if (!list.length) {
        tableBodyActivities.innerHTML = '<tr><td colspan="13" class="py-10 text-center text-base-content/55">Nenhuma atividade encontrada.</td></tr>';
        renderActivitiesPagination(0);
      } else {
        tableBodyActivities.innerHTML = pageItems
          .map((item) => {
            const isArchive = statusFilter === 'arquivados';
            const id = escapeHtml(item.id);
            const label = escapeHtml(item.display_id || item.id);
            const iconButton = (action, icon, title, extra = '') => `<button type="button" class="btn btn-ghost btn-sm btn-square ${extra}" data-act-action="${action}" data-activity-id="${id}" title="${title}" aria-label="${title} ${label}"><span class="material-icons text-base">${icon}</span></button>`;
            return `<tr class="${isArchive ? 'opacity-75' : ''}">
              <td class="whitespace-nowrap"><strong class="font-mono text-primary">${escapeHtml(item.display_id || '')}</strong></td>
              <td class="whitespace-nowrap">${escapeHtml(item.marca || '')}</td>
              <td class="whitespace-nowrap">${escapeHtml(item.modelo || '')}</td>
              <td class="whitespace-nowrap font-mono text-xs font-bold">${escapeHtml(item.part_number || '')}</td>
              <td class="tt-text-cell">${escapeHtml(item.part_name || '')}</td>
              <td class="tt-text-cell">${escapeHtml(item.problema || '')}</td>
              <td class="whitespace-nowrap">${item.predio ? `<span class="badge badge-outline badge-sm">${escapeHtml(item.predio)}</span>` : '-'}</td>
              <td class="whitespace-nowrap font-mono text-xs">${escapeHtml(item.code || '')}</td>
              <td class="whitespace-nowrap font-mono text-xs">${escapeHtml(item.bqri || '')}</td>
              <td class="whitespace-nowrap">${escapeHtml(item.bp || '')}</td>
              <td>${renderActivityAssetCell(item, 'it')}</td>
              <td>${renderActivityAssetCell(item, 'video_rep')}</td>
              <td class="whitespace-nowrap text-right">
                ${isArchive
                  ? `${canDelete ? iconButton('delete-archive', 'delete', 'Excluir atividade arquivada', 'text-error') : '<span class="badge badge-ghost badge-sm">Arquivada</span>'}`
                  : `${iconButton('edit', 'edit', 'Editar atividade')}${canArchive ? iconButton('archive', 'archive', 'Arquivar atividade') : ''}${canDelete ? iconButton('delete', 'delete', 'Excluir atividade', 'text-error') : ''}`}
              </td>
            </tr>`;
          })
          .join('');
        renderActivitiesPagination(list.length);
      }
    }
  }

  function populateBqriOptions(selected = '', melhoriaItems = []) {
    if (!activityEditBqri) return;
    const selectedValue = String(selected || '').trim();
    const selectedKey = normalizeBqriKey(selectedValue);
    const selectValue = selectedKey && !BASE_BQRI_OPTION_KEYS.has(selectedKey) ? 'MELHORIA' : selectedValue;

    const parts = ['<option value="">Selecione</option>'];
    BASE_BQRI_OPTIONS.forEach((value) => {
      parts.push(`<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`);
    });

    activityEditBqri.innerHTML = parts.join('');
    activityEditBqri.value = selectValue || '';
  }

  async function fetchMelhoriaBqrs(partNumber) {
    const normalizedPartNumber = String(partNumber || '').trim();
    if (!normalizedPartNumber) return [];
    const cacheKey = normalizedPartNumber.toUpperCase();
    if (melhoriaBqriCache.has(cacheKey)) {
      return melhoriaBqriCache.get(cacheKey) || [];
    }

    const url = new URL(melhoriaBqrsUrl, window.location.origin);
    url.searchParams.set('part_number', normalizedPartNumber);
    const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
    const payload = await response.json();
    if (!response.ok || !payload.ok) {
      throw new Error(payload.error || 'Falha ao carregar BQRs de melhoria.');
    }

    const items = Array.isArray(payload.items) ? payload.items : [];
    melhoriaBqriCache.set(cacheKey, items);
    return items;
  }

  function shouldLoadMelhoriaOptions(selectedValue) {
    const key = normalizeBqriKey(selectedValue);
    if (!key) return false;
    if (key === 'MELHORIA') return true;
    return !BASE_BQRI_OPTION_KEYS.has(key);
  }

  async function hydrateMelhoriaBqriOptions(item, selectedValue) {
    if (!item || !activityEditBqri) return [];
    const currentSelected = String(selectedValue || activityEditBqri.value || '').trim();
    const partNumber = String(item.part_number || '').trim();
    if (!partNumber) {
      populateBqriOptions(currentSelected, []);
      hideMelhoriaCard();
      return [];
    }

    if (activityEditStatus) {
      activityEditStatus.textContent = 'Carregando BQRs de melhoria...';
    }

    try {
      const melhoriaItems = await fetchMelhoriaBqrs(partNumber);
      populateBqriOptions(currentSelected, melhoriaItems);
      renderMelhoriaCard(melhoriaItems, currentSelected);
      if (activityEditStatus) {
        if (normalizeBqriKey(currentSelected) === 'MELHORIA') {
          activityEditStatus.textContent = melhoriaItems.length
            ? 'Selecione o BQR de melhoria correspondente a este part number.'
            : 'Nenhum BQR de melhoria encontrado para este part number.';
        } else {
          activityEditStatus.textContent = '';
        }
      }
      return melhoriaItems;
    } catch (error) {
      populateBqriOptions(currentSelected, []);
      hideMelhoriaCard();
      if (activityEditStatus) activityEditStatus.textContent = '';
      toast('error', String(error?.message || 'Falha ao carregar BQRs de melhoria.'));
      return [];
    }
  }

  function closeActivityEdit() {
    editingActivityId = null;
    editingActivityItem = null;
    closeEditAssetModal();
    hideActivityEditModal();
    if (activityEditCard) activityEditCard.hidden = true;
    if (activityEditProblem) activityEditProblem.value = '';
    if (activityEditBqri) activityEditBqri.value = '';
    if (activityEditModelo) activityEditModelo.value = '';
    if (activityEditPredio) activityEditPredio.value = '';
    clearAssetControl('it', editAssetControls.it);
    clearAssetControl('video_rep', editAssetControls.video_rep);
    if (activityEditStatus) activityEditStatus.textContent = '';
    hideMelhoriaCard();
    if (refreshActivitiesBtn?.focus) {
      try {
        refreshActivitiesBtn.focus({ preventScroll: true });
      } catch (_error) {
        refreshActivitiesBtn.focus();
      }
    }
  }

  function openActivityEdit(item) {
    if (!activityEditCard || !activityEditProblem || !activityEditBqri) return;
    editingActivityId = item.id;
    editingActivityItem = item;
    activityEditProblem.value = item.problema || '';
    selectedMelhoriaBqr = !BASE_BQRI_OPTION_KEYS.has(normalizeBqriKey(item.bqri || '')) ? String(item.bqri || '').trim() : '';
    populateBqriOptions(item.bqri || '');
    populatePredioSelect(activityEditPredio, item.predio || '');
    if (activityEditModelo) activityEditModelo.value = item.modelo || '';
    if (activityEditTitle) activityEditTitle.textContent = item.display_id || '';
    if (activityEditSubtitle) {
      const subtitleParts = [item.marca || '', item.modelo || '', item.part_number || '', item.part_name || ''].filter(Boolean);
      activityEditSubtitle.textContent = subtitleParts.join(' • ');
    }
    activityEditCard.hidden = false;
    showActivityEditModal();
    if (activityEditProblem) activityEditProblem.focus();
    if (activityEditStatus) activityEditStatus.textContent = '';
    void hydrateEditAssetControls(item);
    if (shouldLoadMelhoriaOptions(item.bqri || '')) {
      void hydrateMelhoriaBqriOptions(item, item.bqri || '');
    } else {
      hideMelhoriaCard();
    }
  }

  function bindFilters() {
    if (searchCodesInput) searchCodesInput.addEventListener('input', () => renderTables(itemsCache));
    if (filterCodesTipo) filterCodesTipo.addEventListener('change', () => renderTables(itemsCache));
    if (filterCodesItem) filterCodesItem.addEventListener('change', () => renderTables(itemsCache));
    if (searchActivitiesInput) searchActivitiesInput.addEventListener('input', () => {
      activityListPageState.page = 1;
      renderTables(itemsCache);
    });
    if (filterActivitiesTipo) filterActivitiesTipo.addEventListener('change', () => {
      activityListPageState.page = 1;
      renderTables(itemsCache);
    });
    if (filterActivitiesMarca) filterActivitiesMarca.addEventListener('change', () => {
      activityListPageState.page = 1;
      renderTables(itemsCache);
    });
    if (filterActivitiesStatus) filterActivitiesStatus.addEventListener('change', () => {
      activityListPageState.page = 1;
      renderTables(itemsCache);
    });
    if (filterActivitiesPredio) filterActivitiesPredio.addEventListener('change', () => {
      activityListPageState.page = 1;
      renderTables(itemsCache);
    });
    if (filterActivitiesCode) filterActivitiesCode.addEventListener('change', () => {
      activityListPageState.page = 1;
      renderTables(itemsCache);
    });
    if (filterActivitiesAsset) filterActivitiesAsset.addEventListener('change', () => {
      activityListPageState.page = 1;
      renderTables(itemsCache);
    });
  }

  if (refreshCodesBtn) refreshCodesBtn.addEventListener('click', () => refreshLists(refreshCodesBtn));
  if (refreshActivitiesBtn) refreshActivitiesBtn.addEventListener('click', () => refreshLists(refreshActivitiesBtn));
  setupActivityEditModal();
  setupEditAssetPopups();
  bindAssetControl('it', createAssetControls.it, (value) => {
    selectedItAssetId = value;
  });
  bindAssetControl('video_rep', createAssetControls.video_rep, (value) => {
    selectedVideoRepAssetId = value;
  });
  bindAssetControl('it', editAssetControls.it, () => {});
  bindAssetControl('video_rep', editAssetControls.video_rep, () => {});
  if (activitiesPaginationEl) activitiesPaginationEl.addEventListener('click', (event) => {
    const button = event.target.closest('[data-activities-page]');
    if (!button) return;
    const direction = button.dataset.activitiesPage;
    const totalItems = getFilteredActivities().length;
    const totalPages = Math.max(1, Math.ceil(totalItems / activityListPageState.pageSize));
    if (direction === 'prev' && activityListPageState.page > 1) {
      activityListPageState.page -= 1;
      renderTables(itemsCache);
    }
    if (direction === 'next' && activityListPageState.page < totalPages) {
      activityListPageState.page += 1;
      renderTables(itemsCache);
    }
  });

  if (activityEditSave) activityEditSave.addEventListener('click', saveActivityEdit);
  if (activityEditCancel) activityEditCancel.addEventListener('click', closeActivityEdit);
  if (activityEditClose) activityEditClose.addEventListener('click', closeActivityEdit);
  if (activityEditBqri) activityEditBqri.addEventListener('change', () => {
    if (!editingActivityItem) return;
    const selectedValue = (activityEditBqri.value || '').trim();
    if (normalizeBqriKey(selectedValue) === 'MELHORIA') {
      selectedMelhoriaBqr = '';
      void hydrateMelhoriaBqriOptions(editingActivityItem, selectedValue);
      return;
    }
    selectedMelhoriaBqr = '';
    const partNumber = String(editingActivityItem.part_number || '').trim().toUpperCase();
    const cachedMelhoriaItems = partNumber && melhoriaBqriCache.has(partNumber) ? melhoriaBqriCache.get(partNumber) : [];
    populateBqriOptions(selectedValue, cachedMelhoriaItems || []);
    renderMelhoriaCard(cachedMelhoriaItems || [], selectedValue);
    if (activityEditStatus) activityEditStatus.textContent = '';
  });
  if (activityEditMelhoriaItems) activityEditMelhoriaItems.addEventListener('click', (event) => {
    const button = event.target.closest('[data-melhoria-bqr]');
    if (!button || !activityEditBqri || !editingActivityItem) return;
    const bqr = (button.dataset.melhoriaBqr || '').trim();
    if (!bqr) return;
    selectedMelhoriaBqr = bqr;
    const partNumber = String(editingActivityItem.part_number || '').trim().toUpperCase();
    const cachedMelhoriaItems = partNumber && melhoriaBqriCache.has(partNumber) ? melhoriaBqriCache.get(partNumber) : [];
    populateBqriOptions('MELHORIA', cachedMelhoriaItems || []);
    activityEditBqri.value = 'MELHORIA';
    renderMelhoriaCard(cachedMelhoriaItems || [], 'MELHORIA');
    if (activityEditStatus) activityEditStatus.textContent = `BQR de melhoria selecionado: ${bqr}`;
  });
  if (confirmOk) confirmOk.addEventListener('click', () => { if (confirmResolver) confirmResolver(true); hideConfirm(); });
  if (confirmCancel) confirmCancel.addEventListener('click', () => { if (confirmResolver) confirmResolver(false); hideConfirm(); });
  if (confirmBackdrop) confirmBackdrop.addEventListener('click', (ev) => { if (ev.target === confirmBackdrop) { if (confirmResolver) confirmResolver(false); hideConfirm(); } });
  if (confirmBackdrop) setConfirmVisible(false);
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && !confirmBackdrop?.hidden) {
      if (confirmResolver) confirmResolver(false);
      hideConfirm();
      return;
    }
    if (ev.key === 'Escape' && activityEditModal && !activityEditModal.hidden) {
      closeActivityEdit();
    }
  });

  if (tableBodyActivities) tableBodyActivities.addEventListener('click', async (e) => {
    const btn = e.target.closest('button[data-act-action]');
    if (!btn) return;
    const id = btn.dataset.activityId;
    const action = btn.dataset.actAction;
    const statusFilter = (filterActivitiesStatus?.value || 'ativos').toLowerCase();
    const source = statusFilter === 'arquivados' ? atividadesArchiveCache : statusFilter === '' ? [...(atividadesCache || []), ...(atividadesArchiveCache || [])] : atividadesCache;
    const item = (source || []).find((x) => String(x.id) === String(id));
    if (!item) return;

    if (action === 'delete') {
      const confirmed = await appConfirm(`Excluir atividade ${item.display_id || ''}?`);
      if (!confirmed) return;
      try {
        const res = await fetch(`/sqe/registros/cadastro/atividade/${id}`, { method: 'DELETE' });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          toast('error', data.error || 'Falha ao excluir atividade.');
        } else {
          toast('success', 'Atividade excluída.');
          fetchList();
        }
      } catch (err) {
        toast('error', 'Erro ao excluir atividade.');
      }
    }

    if (action === 'delete-archive') {
      if (!canDelete) {
        toast('warning', 'Apenas usuário autorizado pode excluir arquivados.');
        return;
      }
      const confirmed = await appConfirm(`Excluir atividade arquivada ${item.display_id || ''}?`);
      if (!confirmed) return;
      try {
        const res = await fetch(`/sqe/registros/cadastro/atividade-archive/${id}`, { method: 'DELETE', credentials: 'same-origin' });
        let data = {};
        try {
          data = await res.json();
        } catch (parseErr) {
          // ignore json parse error, will handle below
        }
        if (!res.ok || !data.ok) {
          toast('error', data.error || `Falha ao excluir arquivado (status ${res.status}).`);
        } else {
          toast('success', 'Atividade arquivada excluída.');
          atividadesArchiveCache = (atividadesArchiveCache || []).filter((x) => String(x.id) !== String(id));
          renderTables(itemsCache);
          fetchList();
        }
      } catch (err) {
        toast('error', 'Erro ao excluir arquivado.');
      }
    }

    if (action === 'archive') {
      if (!canArchive) {
        toast('warning', 'Apenas liderança/avançado/admin podem arquivar.');
        return;
      }
      const confirmed = await appConfirm(`Arquivar atividade ${item.display_id || ''}?`);
      if (!confirmed) return;
      try {
        const res = await fetch(`/sqe/registros/cadastro/atividade/${id}/archive`, { method: 'POST' });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          toast('error', data.error || 'Falha ao arquivar.');
        } else {
          toast('success', 'Atividade arquivada.');
          fetchList();
        }
      } catch (err) {
        toast('error', 'Erro ao arquivar.');
      }
    }

    if (action === 'edit') {
      openActivityEdit(item);
    }
  });

  async function saveActivityEdit() {
    if (!editingActivityId) return;
    const item = editingActivityItem || [...(atividadesCache || []), ...(atividadesArchiveCache || [])].find((x) => String(x.id) === String(editingActivityId));
    if (!item) {
      toast('error', 'Atividade não encontrada.');
      closeActivityEdit();
      return;
    }
    const problema = (activityEditProblem?.value || '').trim();
    let bqri = (activityEditBqri?.value || '').trim();
    const modelo = isAdmin ? (activityEditModelo?.value || '').trim() : (item.modelo || '');
    if (!problema) {
      toast('warning', 'Problema é obrigatório.');
      return;
    }
    if (normalizeBqriKey(bqri) === 'MELHORIA') {
      const melhoriaItems = await hydrateMelhoriaBqriOptions(item, bqri);
      if (selectedMelhoriaBqr) {
        bqri = selectedMelhoriaBqr;
      } else {
      toast('warning', melhoriaItems.length
        ? 'Selecione o BQR da melhoria antes de salvar.'
        : 'Nenhum BQR de melhoria encontrado para este part number.');
      return;
      }
    }
    if (activityEditStatus) activityEditStatus.textContent = 'Salvando...';
    if (activityEditSave) activityEditSave.disabled = true;
    try {
      const payload = {
        marca: item.marca || '',
        part_number: item.part_number || '',
        part_name: item.part_name || '',
        problema,
        modelo,
        code: item.code || '',
        bqri,
        predio: (activityEditPredio?.value || '').trim(),
        it_asset_id: normalizeAssetId(activityEditItSelect?.value || ''),
        video_rep_asset_id: normalizeAssetId(activityEditVideoSelect?.value || ''),
      };
      const res = await fetch(`/sqe/registros/cadastro/atividade/${editingActivityId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        toast('error', data.error || 'Falha ao editar.');
      } else {
        toast('success', 'Atividade atualizada.');
        closeActivityEdit();
        fetchList();
      }
    } catch (err) {
      toast('error', 'Erro ao editar atividade.');
    } finally {
      if (activityEditSave) activityEditSave.disabled = false;
      if (activityEditStatus) activityEditStatus.textContent = '';
    }
  }

  if (tableBodyCodes) tableBodyCodes.addEventListener('click', async (e) => {
    const btn = e.target.closest('button[data-action]');
    if (!btn) return;
    const code = btn.dataset.code;
    const action = btn.dataset.action;
    const item = itemsCache.find((x) => x.code === code);
    if (!item) return;

    if (action === 'edit') {
      showTab('codigo');
      if (form) {
        if (codeInput) codeInput.value = item.code || '';
        if (form.tipo) form.tipo.value = item.tipo || '';
        if (form['tt-tipo']) form['tt-tipo'].value = item.tipo || '';
        populateItemOptions(item.tipo, item.item);
        if (form.item) form.item.value = item.item || '';
        if (form['tt-item']) form['tt-item'].value = item.item || '';
        if (form.conteudo) form.conteudo.value = item.conteudo || '';
        if (form['tt-conteudo']) form['tt-conteudo'].value = item.conteudo || '';
        form.atividade.value = item.atividade || '';
        form.tempo.value = item.tempo || '';
        setStatus(`Editando ${item.code}`);
        setAlert('Modo edição: ajuste os campos e salve.', 'info');
      }
    }

    if (action === 'delete') {
      const confirmed = await appConfirm(`Excluir código ${code}?`);
      if (!confirmed) return;
      setSubmitting(true);
      try {
        const res = await fetch(`/sqe/registros/cadastro/takttime/${code}`, { method: 'DELETE' });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          toast('error', data.error || 'Falha ao excluir.');
        } else {
          toast('success', `Código ${code} excluído.`);
          fetchList();
        }
      } catch (err) {
        toast('error', 'Erro ao excluir.');
      } finally {
        setSubmitting(false);
      }
    }
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    setAlert('');
    setStatus('Salvando...');
    setSubmitting(true);

    const item = (form.item?.value || form['tt-item']?.value || '').trim();
    const tipo = (form.tipo?.value || form['tt-tipo']?.value || '').trim();
    const conteudo = (form.conteudo?.value || form['tt-conteudo']?.value || '').trim();
    const atividade = (form.atividade?.value || '').trim();
    const tempo = (form.tempo?.value || '').trim();
    const editingCode = codeInput?.value?.trim();

    if (!item) {
      setAlert('Selecione um item.', 'warning');
      setStatus('');
      setSubmitting(false);
      return;
    }
    if (!tipo) {
      setAlert('Selecione o tipo.', 'warning');
      setStatus('');
      setSubmitting(false);
      return;
    }
    if (!atividade) {
      setAlert('Informe a atividade.', 'warning');
      setStatus('');
      setSubmitting(false);
      return;
    }
    if (!/^\d{2}:\d{2}:\d{2}$/.test(tempo)) {
      setAlert('Tempo deve estar no formato hh:mm:ss.', 'warning');
      setStatus('');
      setSubmitting(false);
      return;
    }

    try {
      const url = editingCode
        ? `/sqe/registros/cadastro/takttime/${encodeURIComponent(editingCode)}`
        : '/sqe/registros/cadastro/takttime';
      const method = editingCode ? 'PUT' : 'POST';
      const res = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ tipo, item, conteudo, atividade, tempo }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        const msg = data.error || 'Falha ao salvar.';
        toast('error', msg);
        setStatus('');
        setSubmitting(false);
        return;
      }
      const created = data.item || {};
      const actionLabel = editingCode ? 'Atualizado' : 'Criado';
      const syncTotal = Number(data.sync?.total || 0);
      const syncText = editingCode ? ` ${syncTotal} lançamento(s) sincronizado(s).` : '';
      toast('success', `${actionLabel} para ${created.item || 'Item'}: código ${created.code || ''}.${syncText}`);
      setStatus(editingCode ? 'Atualizado' : 'Salvo');
      form.reset();
      // manter seleção padrão
      if (form.tipo) form.tipo.value = tipo;
      if (form['tt-tipo']) form['tt-tipo'].value = tipo;
      populateItemOptions(tipo, item);
      if (form.item) form.item.value = item;
      if (form['tt-item']) form['tt-item'].value = item;
      if (codeInput) codeInput.value = '';
      fetchList();
    } catch (err) {
      toast('error', 'Erro ao salvar.');
      setStatus('');
    } finally {
      setSubmitting(false);
    }
  });

  fetchList();

  // Admin-only XLSX import
  if ((uploadCard || uploadToggle) && !isAdmin) {
    if (uploadToggle) uploadToggle.remove();
    if (uploadCard) uploadCard.remove();
  }

  function setUploadVisibility(show) {
    if (!uploadCard || !uploadToggle) return;
    uploadCard.hidden = !show;
    const label = show ? 'Fechar ferramenta' : 'Abrir ferramenta';
    uploadToggle.setAttribute('aria-label', label);
    uploadToggle.setAttribute('title', label);
  }

  function refreshUploadButtonState() {
    if (!uploadSubmit) return;
    uploadSubmit.disabled = !(uploadFile?.files?.length);
  }

  async function handleUpload() {
    if (!uploadFile || !uploadSubmit) return;
    if (!uploadFile.files || !uploadFile.files.length) {
      setUploadStatus('Selecione um arquivo XLSX.');
      if (window.showToast) showToast('warning', 'Selecione um arquivo XLSX.');
      return;
    }
    const file = uploadFile.files[0];
    if (!file.name.toLowerCase().endsWith('.xlsx')) {
      setUploadStatus('Use um arquivo .xlsx.');
      if (window.showToast) showToast('warning', 'Use um arquivo .xlsx.');
      return;
    }

    const replace = !!(uploadReplace && uploadReplace.checked);
    const fd = new FormData();
    fd.append('file', file);
    if (replace) fd.append('replace', '1');

    setUploadSubmitting(true);
    setUploadStatus('Enviando...');
    try {
      const res = await fetch('/sqe/registros/cadastro/takttime/upload', {
        method: 'POST',
        body: fd,
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        const msg = data?.error || 'Falha ao importar.';
        setUploadStatus(msg);
        if (window.showToast) showToast('error', msg);
        return;
      }
      const count = data.count || 0;
      const mode = data.mode || (replace ? 'replace' : 'upsert');
      const msg = `Importação concluída (${count} linhas, modo ${mode}).`;
      setUploadStatus(msg);
      if (window.showToast) showToast('success', msg);
      uploadFile.value = '';
      refreshUploadButtonState();
      fetchList();
    } catch (err) {
      setUploadStatus('Erro ao importar XLSX.');
      if (window.showToast) showToast('error', 'Erro ao importar XLSX.');
    } finally {
      setUploadSubmitting(false);
    }
  }

  if (uploadFile) uploadFile.addEventListener('change', refreshUploadButtonState);
  if (uploadToggle) {
    setUploadVisibility(false);
    uploadToggle.addEventListener('click', () => {
      const next = uploadCard.hidden;
      setUploadVisibility(next);
      if (next && uploadFile) uploadFile.focus();
    });
  }
  refreshUploadButtonState();
  if (uploadSubmit) uploadSubmit.addEventListener('click', (ev) => { ev.preventDefault(); handleUpload(); });

  // Export (non-admin)
  function exportCsv() {
    if (!itemsCache || !itemsCache.length) {
      if (window.showToast) showToast('warning', 'Nada para exportar.');
      return;
    }
    const header = ['code', 'tipo', 'item', 'conteudo', 'atividade', 'atividade_eng', 'tempo'];
    const rows = itemsCache.map((item) => header.map((h) => (item[h] ?? '')).join(';'));
    const csv = [header.join(';'), ...rows].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'takttime.csv';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  if (exportBtn) exportBtn.addEventListener('click', exportCsv);
  if (exportAdminBtn) exportAdminBtn.addEventListener('click', exportCsv);

  // Inner list tabs (Lista de Códigos / Lista de Atividades)
  function showListTab(target) {
    currentListTab = target;
    listPanels.forEach((p) => {
      p.hidden = p.dataset.listPanel !== target;
    });
    syncNav();
    listTabs.forEach((btn) => {
      const active = btn.dataset.listTab === target;
      btn.classList.toggle('btn-primary', active);
      btn.classList.toggle('btn-outline', !active);
    });
  }

  listTabs.forEach((btn) => {
    btn.addEventListener('click', () => showListTab(btn.dataset.listTab));
  });
  showListTab('activities');
  bindFilters();

  // Atividade flow (tipo -> marca -> peça)
  const ACT_STEPS = ['type', 'brand', 'parts', 'problem', 'code'];

  function updateStepLabel() {
    const index = ACT_STEPS.indexOf(activityStep);
    document.querySelectorAll('[data-act-step-indicator]').forEach((node) => {
      node.classList.toggle('step-primary', ACT_STEPS.indexOf(node.dataset.actStepIndicator) <= index);
    });
    if (!actStepLabel) return;
    const map = { type: 'Passo 1 de 5', brand: 'Passo 2 de 5', parts: 'Passo 3 de 5', problem: 'Passo 4 de 5', code: 'Passo 5 de 5' };
    actStepLabel.textContent = map[activityStep] || 'Passo';
  }

  // Peça nacional selecionada (ex.: peça não cadastrada que está no Job Allotment Nacional) grava a marca Nacional.
  function effectiveActivityBrand() {
    return selectedPart?.isNacional ? 'nacional' : activityBrand;
  }

  function showStep(step) {
    activityStep = step;
    if (actStepType) actStepType.hidden = step !== 'type';
    if (actStepBrand) actStepBrand.hidden = step !== 'brand';
    if (actStepParts) actStepParts.hidden = step !== 'parts';
    if (actStepProblem) actStepProblem.hidden = step !== 'problem';
    if (actStepCode) actStepCode.hidden = step !== 'code';
    updateStepLabel();
    const summaryParts = [];
    if (activityType) summaryParts.push(activityType === 'retrabalho' ? 'Retrabalho' : 'Inspeção');
    if (activityBrand) summaryParts.push(effectiveActivityBrand().toUpperCase());
    if (selectedPart?.part_number) summaryParts.push(selectedPart.part_number);
    if (actSummary) {
      if (summaryParts.length) {
        actSummary.textContent = summaryParts.join(' · ');
        actSummary.classList.remove('hidden');
      } else {
        actSummary.textContent = '';
        actSummary.classList.add('hidden');
      }
    }
    if (actNextType) actNextType.disabled = !activityType;
    if (actNextBrand) actNextBrand.disabled = !activityBrand;
    if (step === 'parts') {
      pageState.page = 1;
    }
    if (step === 'code') {
      void hydrateCreateAssetControls();
    }
    const hasProblem = !!(problemText && problemText.trim());
    const hasPredio = !!selectedPredio;
    if (actNextProblem) actNextProblem.disabled = !(hasProblem && hasPredio);
    if (actSave) actSave.disabled = !(selectedCode && hasProblem && selectedPart && hasPredio);
  }

  function resetActivityFlow() {
    activityType = '';
    activityBrand = '';
    selectedPart = null;
    selectedCode = '';
    selectedItAssetId = '';
    selectedVideoRepAssetId = '';
    problemText = '';
    selectedPredio = '';
    if (actSearch) actSearch.value = '';
    if (actCodeSearch) actCodeSearch.value = '';
    if (actProblemInput) actProblemInput.value = '';
    if (actPredioSelect) actPredioSelect.value = '';
    if (actList) actList.innerHTML = '<div class="p-4 border rounded-lg bg-base-200 text-sm text-base-content/70">Selecione um tipo e marca para carregar peças.</div>';
    if (actStepType) {
      actStepType.querySelectorAll('button[data-act-type]').forEach((btn) => {
        btn.classList.remove('btn-primary');
        btn.classList.add('btn-outline');
      });
    }
    if (actStepBrand) {
      actStepBrand.querySelectorAll('button[data-act-brand]').forEach((btn) => {
        btn.classList.remove('btn-primary');
        btn.classList.add('btn-outline');
      });
    }
    if (actCodeList) actCodeList.innerHTML = '<div class="p-4 border rounded-lg bg-base-200 text-sm text-base-content/70">Escolha um código.</div>';
    clearAssetControl('it', createAssetControls.it);
    clearAssetControl('video_rep', createAssetControls.video_rep);
    if (actSave) actSave.disabled = true;
    showStep('type');
  }

  function renderParts() {
    if (!actList) return;
    const parts = masterCache[activityBrand || 'all'] || [];
    const query = (actSearch?.value || '').toLowerCase();
    const filtered = parts.filter((p) => {
      if (!query) return true;
      return (p.part_number || '').toLowerCase().includes(query) || (p.part_name || '').toLowerCase().includes(query);
    });
    if (!filtered.length) {
      actList.innerHTML = '<div class="p-4 border rounded-lg bg-base-200 text-sm text-base-content/70">Nenhuma peça encontrada.</div>';
      if (actPagination) actPagination.innerHTML = '';
      return;
    }
    const totalPages = Math.max(1, Math.ceil(filtered.length / pageState.pageSize));
    pageState.page = Math.min(Math.max(1, pageState.page), totalPages);
    const start = (pageState.page - 1) * pageState.pageSize;
    const slice = filtered.slice(start, start + pageState.pageSize);

    actList.innerHTML = slice
      .map((p) => {
        const modelLabel = deriveModelFromPart(p);
        const partNameSafe = (p.part_name || p.part_name_eng || p.titulo_op || p.grupo_envio || p.part_number || '').trim();
        const metaParts = [];
        if (modelLabel) metaParts.push(modelLabel);
        if (p.versao && modelLabel !== p.versao) metaParts.push(p.versao);
        if (p.estacao) metaParts.push(p.estacao);
        if (p.lado) metaParts.push(p.lado);
        const metaLine = metaParts.filter(Boolean).join(' • ');
        const pnAttr = encodeURIComponent(p.part_number || '');
        const pnNameAttr = encodeURIComponent(partNameSafe);
        const modeloAttr = encodeURIComponent(modelLabel || p.modelo || '');
        const isSelected = selectedPart?.part_number === (p.part_number || '');
        return `
        <button
          type="button"
          class="tt-choice ${isSelected ? 'btn-primary' : ''}"
          data-act-select="${escapeHtml(p.part_number || '')}"
          data-act-select-pn="${pnAttr}"
          data-act-select-name="${pnNameAttr}"
          data-act-select-modelo="${modeloAttr}"
          data-act-select-nacional="${isNacionalPart(p) ? '1' : '0'}"
          aria-pressed="${isSelected ? 'true' : 'false'}"
        >
          <span class="tt-choice-icon overflow-hidden">
            ${p.imagem_url ? `<img src="${escapeHtml(p.imagem_url)}" alt="" loading="lazy" onerror="this.replaceWith(Object.assign(document.createElement('span'),{className:'material-icons text-base-content/40',textContent:'image_not_supported'}))">` : '<span class="material-icons text-base-content/40">image_not_supported</span>'}
          </span>
          <span class="min-w-0 flex-1">
            <span class="block truncate font-mono text-sm font-bold">${escapeHtml(p.part_number || '')}${isNacionalPart(p) ? ' <span class="badge badge-success badge-xs align-middle font-sans">Nacional</span>' : ''}</span>
            <span class="block truncate text-sm">${escapeHtml(partNameSafe || '')}</span>
            <span class="block truncate text-xs text-base-content/55">${escapeHtml(metaLine || '')}</span>
          </span>
          <span class="material-icons ${isSelected ? 'text-primary' : 'text-base-content/30'}">${isSelected ? 'check_circle' : 'chevron_right'}</span>
        </button>
      `;
      })
      .join('');

    if (actPagination) {
      const prevDisabled = pageState.page <= 1;
      const nextDisabled = pageState.page >= totalPages;
      actPagination.innerHTML = `
        <span class="text-xs text-base-content/60">${filtered.length} peça(s)</span>
        <div class="join">
          <button class="btn btn-sm join-item" data-act-page="prev" ${prevDisabled ? 'disabled' : ''} aria-label="Página anterior"><span class="material-icons text-base">chevron_left</span></button>
          <span class="btn btn-sm join-item pointer-events-none">${pageState.page} / ${totalPages}</span>
          <button class="btn btn-sm join-item" data-act-page="next" ${nextDisabled ? 'disabled' : ''} aria-label="Próxima página"><span class="material-icons text-base">chevron_right</span></button>
        </div>
      `;
    }
  }

  async function loadMasterParts(brandKey) {
    const key = brandKey || 'all';
    if (masterCache[key]) {
      renderParts();
      return;
    }
    // If we already have the full list, build the brand-specific cache without refetching
    if (masterCache['all']) {
      if (brandKey) masterCache[key] = partsForBrand(masterCache['all'], brandKey);
      renderParts();
      return;
    }
    if (actList) actList.innerHTML = '<div class="p-4 border rounded-lg bg-base-200 text-sm text-base-content/70">Carregando peças...</div>';
    try {
      const url = '/sqe/registros/cadastro/job_master';
      const res = await fetch(url);
      const data = await res.json();
      const rawItems = Array.isArray(data.items) ? data.items : [];
      const items = rawItems.map((p) => ({ ...p, modelo: deriveModelFromPart(p) }));
      masterCache['all'] = items;
      if (brandKey) masterCache[key] = partsForBrand(items, brandKey);
      renderParts();
    } catch (err) {
      if (actList) actList.innerHTML = '<div class="p-4 border rounded-lg bg-base-200 text-sm text-error">Erro ao carregar peças.</div>';
    }
  }

  // Nacional: só peças do Job Allotment Nacional. Montadora: peças dela no JOB/Master, inclusive as nacionais
  // (ao selecionar uma nacional, a marca do registro vira Nacional).
  function partsForBrand(items, brandKey) {
    if (brandKey === 'nacional') return items.filter(isNacionalPart);
    const filtered = items.filter((p) => baseBrandFromPart(p) === brandKey);
    return filtered.length ? filtered : items;
  }

  // PN do Job Allotment Nacional (do JOB oficial ou das peças não cadastradas): a marca do registro vira Nacional.
  function isNacionalPart(p) {
    const brandKey = String(p?.brand_key || p?.brandKey || '').toLowerCase();
    const brandName = String(p?.brand_name || p?.brandName || '').toLowerCase();
    return Boolean(p?.is_nacional || p?.isNacional || brandKey === 'nacional' || brandName === 'nacional');
  }

  // Marca efetiva da peça (nacional prevalece sobre a montadora do JOB).
  function inferBrandFromPart(p) {
    return isNacionalPart(p) ? 'nacional' : baseBrandFromPart(p);
  }

  // Montadora de origem no JOB/Master (Chery, Changan, Hyundai), mesmo quando a peça é nacional.
  function baseBrandFromPart(p) {
    const explicitBrand = String(p?.marca || p?.brand_key || p?.brandKey || '').toLowerCase().trim();
    if (['nacional', 'hyundai', 'chery', 'changan'].includes(explicitBrand)) return explicitBrand;
    const versao = String(p?.versao || '').toUpperCase();
    const titulo = String(p?.titulo_op || '').toUpperCase();
    const name = String(p?.part_name || '').toUpperCase();
    const grupo = String(p?.grupo_envio || '').toUpperCase();
    const pn = String(p?.part_number || '').toUpperCase();
    const haystack = `${versao} ${titulo} ${name} ${grupo} ${pn}`;
    if (/HYUNDAI|TUCSON|HR|TL/.test(haystack)) return 'hyundai';
    if (/TIGGO|CHERY|T19|T1E|T18/.test(haystack)) return 'chery';
    if (/CHANGAN|S202|C928|C655|CS75|UNI|AVATR/.test(haystack)) return 'changan';
    return '';
  }

  function deriveModelFromPart(p) {
    if (!p) return '';
    const car = String(p.carro || '').trim().toUpperCase();
    const version = String(p.versao || '')
      .replace(/_/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
      .toUpperCase();
    if (version) return version;
    if (car) return car;
    const fields = [p.modelo, p.versao, p.aps, p.titulo_op, p.grupo_envio];
    const val = fields.find((v) => (v || '').toString().trim());
    return (val || '').toString().trim();
  }

  if (actStepType) {
    actStepType.addEventListener('click', (ev) => {
      const btn = ev.target.closest('button[data-act-type]');
      if (!btn) return;
      activityType = btn.dataset.actType;
      actStepType.querySelectorAll('button[data-act-type]').forEach((b) => {
        const active = b.dataset.actType === activityType;
        b.classList.toggle('btn-primary', active);
        b.classList.toggle('btn-outline', !active);
      });
      if (actNextType) actNextType.disabled = !activityType;
      if (activityType) showStep('brand');
    });
  }

  if (actNextType) {
    actNextType.addEventListener('click', () => {
      if (!activityType) return;
      showStep('brand');
    });
  }

  if (actStepBrand) {
    actStepBrand.addEventListener('click', (ev) => {
      const btn = ev.target.closest('button[data-act-brand]');
      if (!btn) return;
      activityBrand = btn.dataset.actBrand;
      actStepBrand.querySelectorAll('button[data-act-brand]').forEach((b) => {
        const active = b.dataset.actBrand === activityBrand;
        b.classList.toggle('btn-primary', active);
        b.classList.toggle('btn-outline', !active);
      });
      if (actNextBrand) actNextBrand.disabled = !activityBrand;
      if (activityBrand) {
        showStep('parts');
        loadMasterParts(activityBrand).then(renderParts);
      }
    });
  }

  if (actNextBrand) {
    actNextBrand.addEventListener('click', () => {
      if (!activityBrand) return;
      showStep('parts');
      loadMasterParts(activityBrand).then(renderParts);
    });
  }

  if (actBackBrand) {
    actBackBrand.addEventListener('click', () => showStep('type'));
  }

  if (actBackParts) {
    actBackParts.addEventListener('click', () => showStep(activityBrand ? 'brand' : 'type'));
  }

  function renderCodes() {
    if (!actCodeList) return;
    const query = (actCodeSearch?.value || '').toLowerCase();
    const filtered = (itemsCache || [])
      .filter((c) => c.tipo === activityType)
      .filter((c) => {
        if (!query) return true;
        return [c.code, c.item, c.atividade]
          .filter(Boolean)
          .some((v) => String(v).toLowerCase().includes(query));
      });
    if (!filtered.length) {
      actCodeList.innerHTML = '<div class="rounded-lg border border-dashed border-base-300 p-6 text-center text-sm text-base-content/60">Nenhum código encontrado para este tipo.</div>';
      if (actSave) actSave.disabled = true;
      return;
    }
    actCodeList.innerHTML = filtered
      .map((c) => {
        const isSelected = selectedCode === (c.code || '');
        return `
        <button type="button" class="tt-choice !items-start ${isSelected ? 'btn-primary' : ''}" data-act-code="${escapeHtml(c.code || '')}" aria-pressed="${isSelected ? 'true' : 'false'}">
          <span class="min-w-0 flex-1 space-y-1">
            <span class="flex flex-wrap items-center gap-2">
              <strong class="font-mono text-primary">${escapeHtml(c.code || '')}</strong>
              ${c.item ? `<span class="badge badge-ghost badge-sm">${escapeHtml(c.item)}</span>` : ''}
            </span>
            <span class="block text-sm">${escapeHtml(c.atividade || '')}</span>
            <span class="flex items-center gap-1 text-xs text-base-content/60"><span class="material-icons text-sm">timer</span><span class="font-mono">${escapeHtml(c.tempo || '-')}</span> por peça</span>
          </span>
          <span class="material-icons ${isSelected ? 'text-primary' : 'text-base-content/30'}">${isSelected ? 'check_circle' : 'radio_button_unchecked'}</span>
        </button>
      `;
      })
      .join('');
  }

  if (actCodeList) {
    actCodeList.addEventListener('click', (ev) => {
      const btn = ev.target.closest('button[data-act-code]');
      if (!btn) return;
      selectedCode = btn.dataset.actCode;
      renderCodes();
      const hasProblem = !!(problemText && problemText.trim());
      const hasPredio = !!selectedPredio;
      if (actSave) actSave.disabled = !(selectedCode && hasProblem && selectedPart && hasPredio);
    });
  }

  if (actCodeSearch) {
    actCodeSearch.addEventListener('input', () => {
      renderCodes();
    });
  }

  if (actBackCode) {
    actBackCode.addEventListener('click', () => showStep('problem'));
  }

  if (actSave) {
    actSave.addEventListener('click', () => {
      const hasProblem = !!(problemText && problemText.trim());
      const hasPredio = !!selectedPredio;
      if (!(selectedCode && hasProblem && selectedPart && selectedPart.part_number && hasPredio)) {
        if (window.showToast) showToast('warning', 'Preencha todas as etapas.');
        return;
      }
      const safePartNumber = selectedPart.part_number || '';
      const safePartName = (selectedPart.part_name || safePartNumber || '').trim();
      if (!safePartNumber || !safePartName) {
        if (window.showToast) showToast('warning', 'Peça selecionada sem part number ou nome.');
        return;
      }
      const payload = {
        tipo: activityType,
        marca: effectiveActivityBrand(),
        modelo: deriveModelFromPart(selectedPart),
        part_number: safePartNumber,
        part_name: safePartName,
        problema: problemText,
        code: selectedCode,
        predio: selectedPredio,
        it_asset_id: selectedItAssetId,
        video_rep_asset_id: selectedVideoRepAssetId,
      };
      actSave.disabled = true;
      fetch('/sqe/registros/cadastro/atividade', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
        .then((res) => res.json().then((data) => ({ res, data })))
        .then(({ res, data }) => {
          if (!res.ok || !data.ok) {
            const msg = data?.error || 'Falha ao salvar.';
            if (window.showToast) showToast('error', msg);
            actSave.disabled = false;
            return;
          }
          const msg = `Salvo com ID ${data.display_id || ''}.`;
          if (window.showToast) showToast('success', msg);
          resetActivityFlow();
          fetchList();
        })
        .catch(() => {
          if (window.showToast) showToast('error', 'Erro ao salvar.');
          actSave.disabled = false;
        });
    });
  }

  if (actProblemInput) {
    actProblemInput.addEventListener('input', () => {
      problemText = actProblemInput.value || '';
      const hasProblem = !!(problemText && problemText.trim());
      const hasPredio = !!selectedPredio;
      if (actNextProblem) actNextProblem.disabled = !(hasProblem && hasPredio);
      if (actSave) actSave.disabled = !(selectedCode && hasProblem && selectedPart && hasPredio);
    });
  }

  if (actNextProblem) {
    actNextProblem.addEventListener('click', () => {
      if (!(problemText && problemText.trim() && selectedPredio)) return;
      showStep('code');
      renderCodes();
    });
  }

  if (actPredioSelect) {
    actPredioSelect.addEventListener('change', () => {
      selectedPredio = (actPredioSelect.value || '').trim();
      const hasProblem = !!(problemText && problemText.trim());
      const hasPredio = !!selectedPredio;
      if (actNextProblem) actNextProblem.disabled = !(hasProblem && hasPredio);
      if (actSave) actSave.disabled = !(selectedCode && hasProblem && selectedPart && hasPredio);
    });
  }

  if (actBackProblem) {
    actBackProblem.addEventListener('click', () => showStep('parts'));
  }

  if (actSearch) {
    actSearch.addEventListener('input', () => {
      pageState.page = 1;
      renderParts();
    });
  }

  if (actPagination) {
    actPagination.addEventListener('click', (ev) => {
      const btn = ev.target.closest('[data-act-page]');
      if (!btn) return;
      const dir = btn.dataset.actPage;
      if (dir === 'prev' && pageState.page > 1) {
        pageState.page -= 1;
        renderParts();
      }
      if (dir === 'next') {
        pageState.page += 1;
        renderParts();
      }
    });
  }

  if (actList) {
    actList.addEventListener('click', (ev) => {
      const btn = ev.target.closest('button[data-act-select]');
      if (!btn) return;
      const pn = decodeURIComponent(btn.dataset.actSelectPn || btn.dataset.actSelect || '');
      const name = decodeURIComponent(btn.dataset.actSelectName || '') || pn;
      const modelo = decodeURIComponent(btn.dataset.actSelectModelo || '') || deriveModelFromPart({ part_number: pn, part_name: name });
      selectedPart = {
        part_number: pn,
        part_name: name,
        modelo,
        isNacional: btn.dataset.actSelectNacional === '1',
      };
      renderParts();
      showStep('problem');
      if (selectedPart.isNacional && activityBrand !== 'nacional' && window.showToast) {
        showToast('info', 'Peça do Job Allotment Nacional: o registro será salvo com a marca NACIONAL.');
      }
    });
  }

  resetActivityFlow();
  // Preload all parts quietly so first brand is faster
  loadMasterParts('all');
});
