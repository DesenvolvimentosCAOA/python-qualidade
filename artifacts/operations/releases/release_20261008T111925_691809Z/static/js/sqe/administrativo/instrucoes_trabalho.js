(function () {
  const root = document.getElementById('sqe-it-root');
  if (!root) return;

  const listUrl = root.dataset.listUrl || '/sqe/administrativo/instrucoes-trabalho/assets';
  const uploadUrl = root.dataset.uploadUrl || '/sqe/administrativo/instrucoes-trabalho/assets/upload';
  const activitiesUrl = root.dataset.activitiesUrl || '/sqe/administrativo/instrucoes-trabalho/activities';
  const titleUrlTemplate = root.dataset.titleUrlTemplate || '/sqe/administrativo/instrucoes-trabalho/assets/0/title';

  const searchInput = document.getElementById('it-search');
  const body = document.getElementById('it-assets-body');
  const uploadTitle = document.getElementById('it-upload-title');
  const uploadFile = document.getElementById('it-upload-file');
  const uploadSubmit = document.getElementById('it-upload-submit');
  const uploadStatus = document.getElementById('it-upload-status');
  const kindCopy = document.getElementById('it-kind-copy');
  const selectedFile = document.getElementById('it-selected-file');
  const librarySummary = document.getElementById('it-library-summary');
  const statTotal = document.getElementById('it-stat-total');
  const statIt = document.getElementById('it-stat-it');
  const statVideo = document.getElementById('it-stat-video');
  const storageTarget = document.getElementById('it-storage-target');
  const activitySearch = document.getElementById('it-activity-search');
  const activityList = document.getElementById('it-activity-list');
  const selectedActivitiesCount = document.getElementById('it-selected-activities-count');
  const activityLinksBody = document.getElementById('it-activity-links-body');
  const activitySummary = document.getElementById('it-activity-summary');
  const refreshActivities = document.getElementById('it-refresh-activities');

  const uploadKindButtons = Array.from(document.querySelectorAll('[data-it-kind]'));
  const libraryKindButtons = Array.from(document.querySelectorAll('[data-it-library-kind]'));
  const tabButtons = Array.from(document.querySelectorAll('[data-it-tab]'));
  const panels = Array.from(document.querySelectorAll('[data-it-panel]'));
  const activityFilterButtons = Array.from(document.querySelectorAll('[data-it-activity-filter]'));
  const uploadPanel = document.querySelector('[data-it-panel="upload"]');
  const uploadGrid = uploadPanel?.querySelector('.grid');
  const uploadSections = uploadGrid ? Array.from(uploadGrid.querySelectorAll(':scope > section.it-panel')) : [];
  const uploadFormPanel = uploadSections[0] || null;
  const activityPickerPanel = uploadSections[1] || null;
  let continueButton = null;
  let backToIdsButton = null;
  let selectedIdsPreview = null;

  const state = {
    uploadKind: 'it',
    libraryKind: 'it',
    activityFilter: '',
    activityQuery: '',
    libraryQuery: '',
    items: [],
    activities: [],
    activityById: new Map(),
    selectedActivityIds: new Set(),
    workflowStep: 'select',
    editingTitleId: null,
    titleSavingId: null,
    libraryTimer: null,
    activityTimer: null,
  };

  const KIND_META = {
    it: {
      label: 'IT',
      empty: 'Nenhuma IT cadastrada.',
      accept: '.xlsx,.xls,.xlsm,.ppt,.pptx',
      copy: 'Envie planilhas, apresentações ou modelos usados como instrução de trabalho.',
      icon: 'description',
      badge: 'badge-primary',
      subdir: 'IT',
    },
    video_rep: {
      label: 'Vídeo',
      empty: 'Nenhum vídeo cadastrado.',
      accept: '.mp4,.mov,.webm,.avi,.mkv,.m4v,.3gp',
      copy: 'Envie vídeos de reparo para reutilizar no lançamento das atividades.',
      icon: 'smart_display',
      badge: 'badge-secondary',
      subdir: 'VIDEO',
    },
  };

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function toast(type, message) {
    if (window.showToast) window.showToast(type, message);
  }

  function titleUrlFor(assetId) {
    return titleUrlTemplate.replace('/0/', `/${encodeURIComponent(assetId)}/`);
  }

  function formatCount(value) {
    const num = Number(value || 0);
    if (!Number.isFinite(num)) return '0';
    return new Intl.NumberFormat('pt-BR').format(num);
  }

  function formatBytes(bytes) {
    const value = Number(bytes || 0);
    if (!Number.isFinite(value) || value <= 0) return '';
    const units = ['B', 'KB', 'MB', 'GB'];
    let current = value;
    let index = 0;
    while (current >= 1024 && index < units.length - 1) {
      current /= 1024;
      index += 1;
    }
    const digits = current >= 10 || index === 0 ? 0 : 1;
    return `${current.toFixed(digits)} ${units[index]}`;
  }

  function fileIcon(name, kind) {
    const lower = String(name || '').toLowerCase();
    if (kind === 'video_rep' || /\.(mp4|mov|webm|avi|mkv|m4v|3gp)$/.test(lower)) return 'movie';
    if (/\.(ppt|pptx)$/.test(lower)) return 'slideshow';
    if (/\.(xls|xlsx|xlsm)$/.test(lower)) return 'table_chart';
    return 'description';
  }

  function setStatus(message, tone) {
    if (!uploadStatus) return;
    uploadStatus.textContent = message || '';
    uploadStatus.classList.toggle('text-success', tone === 'success');
    uploadStatus.classList.toggle('text-error', tone === 'error');
    uploadStatus.classList.toggle('text-warning', tone === 'warning');
  }

  function setLoadingRow(targetBody, colspan, message) {
    if (!targetBody) return;
    targetBody.innerHTML = `
      <tr>
        <td colspan="${colspan}">
          <div class="it-empty-state">
            <div>
              <span class="loading loading-spinner loading-md"></span>
              <p class="text-sm font-semibold mt-3">${escapeHtml(message || 'Carregando...')}</p>
            </div>
          </div>
        </td>
      </tr>
    `;
  }

  function renderEmpty(targetBody, colspan, icon, title, note) {
    if (!targetBody) return;
    targetBody.innerHTML = `
      <tr>
        <td colspan="${colspan}">
          <div class="it-empty-state">
            <div>
              <span class="material-icons text-4xl text-base-content/35">${escapeHtml(icon || 'inbox')}</span>
              <p class="text-base font-bold mt-3">${escapeHtml(title || 'Sem registros')}</p>
              ${note ? `<p class="text-sm text-base-content/52 mt-1">${escapeHtml(note)}</p>` : ''}
            </div>
          </div>
        </td>
      </tr>
    `;
  }

  function activityLabel(activity) {
    const display = activity.display_id || activity.id || '-';
    const part = activity.part_number || '';
    const name = activity.part_name || '';
    return [display, part, name].filter(Boolean).join(' · ');
  }

  function selectedActivities() {
    return Array.from(state.selectedActivityIds)
      .map((id) => state.activityById.get(Number(id)))
      .filter(Boolean);
  }

  function ensureWorkflowControls() {
    if (activityPickerPanel && !document.getElementById('it-id-selection-footer')) {
      const footer = document.createElement('div');
      footer.id = 'it-id-selection-footer';
      footer.className = 'flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mt-4 pt-4 border-t border-base-300/70';
      footer.innerHTML = `
        <p class="text-sm text-base-content/60">Selecione um ou mais IDs para vincular IT e vÃ­deo.</p>
        <button id="it-continue-link" type="button" class="btn btn-primary gap-2" disabled>
          Continuar
          <span class="material-icons text-base">arrow_forward</span>
        </button>
      `;
      activityPickerPanel.appendChild(footer);
      continueButton = document.getElementById('it-continue-link');
      continueButton?.addEventListener('click', () => {
        if (!state.selectedActivityIds.size) {
          toast('warning', 'Selecione ao menos um ID.');
          return;
        }
        setWorkflowStep('link');
      });
    }

    if (uploadFormPanel && !document.getElementById('it-link-selection-summary')) {
      const summary = document.createElement('div');
      summary.id = 'it-link-selection-summary';
      summary.className = 'it-file-meta p-3 mt-4';
      summary.innerHTML = `
        <div class="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
          <div class="min-w-0">
            <p class="it-kicker">IDs selecionados</p>
            <div id="it-selected-ids-preview" class="it-chip-list mt-2"></div>
          </div>
          <button id="it-back-to-ids" type="button" class="btn btn-outline btn-sm gap-2">
            <span class="material-icons text-base">arrow_back</span>
            Trocar IDs
          </button>
        </div>
      `;
      const insertBefore = uploadFormPanel.querySelector('.it-type-toggle') || uploadFormPanel.children[1] || null;
      uploadFormPanel.insertBefore(summary, insertBefore);
      selectedIdsPreview = document.getElementById('it-selected-ids-preview');
      backToIdsButton = document.getElementById('it-back-to-ids');
      backToIdsButton?.addEventListener('click', () => setWorkflowStep('select'));
    }
  }

  function renderSelectedIdsPreview() {
    if (!selectedIdsPreview) return;
    const items = selectedActivities();
    if (!items.length) {
      selectedIdsPreview.innerHTML = '<span class="badge badge-ghost">Nenhum ID selecionado</span>';
      return;
    }
    const chips = items.slice(0, 12).map((activity) => `
      <span class="badge badge-outline">${escapeHtml(activity.display_id || activity.id || '-')}</span>
    `).join('');
    const extra = items.length > 12 ? `<span class="badge badge-ghost">+${items.length - 12}</span>` : '';
    selectedIdsPreview.innerHTML = chips + extra;
  }

  function setWorkflowStep(step) {
    state.workflowStep = step === 'link' ? 'link' : 'select';
    if (uploadGrid) uploadGrid.style.gridTemplateColumns = '1fr';
    if (uploadFormPanel) uploadFormPanel.classList.toggle('hidden', state.workflowStep === 'select');
    if (activityPickerPanel) activityPickerPanel.classList.toggle('hidden', state.workflowStep === 'link');
    renderSelectedIdsPreview();
    updateUploadSelectionSummary();
  }

  function updateSelectedFileMeta() {
    if (!selectedFile) return;
    const file = uploadFile?.files?.[0];
    if (!file) {
      selectedFile.classList.add('hidden');
      selectedFile.innerHTML = '';
      return;
    }
    selectedFile.classList.remove('hidden');
    selectedFile.innerHTML = `
      <div class="flex items-start gap-3">
        <span class="material-icons text-primary mt-0.5">${escapeHtml(fileIcon(file.name, state.uploadKind))}</span>
        <div class="min-w-0">
          <p class="font-semibold break-words">${escapeHtml(file.name)}</p>
          <p class="text-xs text-base-content/55 mt-1">${escapeHtml(formatBytes(file.size))}</p>
        </div>
      </div>
    `;
  }

  function syncUploadKindUi() {
    const meta = KIND_META[state.uploadKind] || KIND_META.it;
    uploadKindButtons.forEach((button) => {
      const active = button.dataset.itKind === state.uploadKind;
      button.classList.toggle('btn-primary', active);
      button.classList.toggle('btn-outline', !active);
      button.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    if (uploadFile) uploadFile.accept = meta.accept;
    if (kindCopy) kindCopy.textContent = meta.copy;
    if (storageTarget) {
      const base = String(storageTarget.dataset.base || storageTarget.textContent || '').replace(/[\\/]+$/, '');
      if (!storageTarget.dataset.base) storageTarget.dataset.base = base;
      storageTarget.textContent = `${base}\\${meta.subdir}`;
    }
    updateSelectedFileMeta();
  }

  function syncLibraryKindUi() {
    libraryKindButtons.forEach((button) => {
      const active = button.dataset.itLibraryKind === state.libraryKind;
      button.classList.toggle('btn-primary', active);
      button.classList.toggle('btn-outline', !active);
      button.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    const meta = KIND_META[state.libraryKind] || KIND_META.it;
    if (searchInput) searchInput.placeholder = `Buscar ${meta.label}, arquivo ou usuário...`;
  }

  function syncActivityFilterUi() {
    activityFilterButtons.forEach((button) => {
      const active = (button.dataset.itActivityFilter || '') === state.activityFilter;
      button.classList.toggle('btn-primary', active);
      button.classList.toggle('btn-ghost', !active);
    });
  }

  function updateUploadSelectionSummary() {
    const total = state.selectedActivityIds.size;
    if (selectedActivitiesCount) {
      selectedActivitiesCount.textContent = total
        ? `${formatCount(total)} ${total === 1 ? 'ID selecionado' : 'IDs selecionados'}`
        : 'Nenhum ID selecionado.';
    }
    if (continueButton) {
      continueButton.disabled = total <= 0;
    }
    renderSelectedIdsPreview();
  }

  function updateLibrarySummary() {
    const meta = KIND_META[state.libraryKind] || KIND_META.it;
    const query = state.libraryQuery ? ` para "${state.libraryQuery}"` : '';
    if (librarySummary) {
      librarySummary.textContent = `${formatCount(state.items.length)} ${state.items.length === 1 ? 'arquivo encontrado' : 'arquivos encontrados'} em ${meta.label}${query}.`;
    }
  }

  async function fetchItems(kind, query) {
    const url = new URL(listUrl, window.location.origin);
    url.searchParams.set('kind', kind);
    if (query) url.searchParams.set('q', query);
    const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar arquivos.');
    return Array.isArray(payload.items) ? payload.items : [];
  }

  async function fetchActivities(query, tipo) {
    const url = new URL(activitiesUrl, window.location.origin);
    if (query) url.searchParams.set('q', query);
    if (tipo) url.searchParams.set('tipo', tipo);
    const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar IDs.');
    return Array.isArray(payload.items) ? payload.items : [];
  }

  async function loadStats() {
    try {
      const [itItems, videoItems] = await Promise.all([
        fetchItems('it', ''),
        fetchItems('video_rep', ''),
      ]);
      if (statIt) statIt.textContent = formatCount(itItems.length);
      if (statVideo) statVideo.textContent = formatCount(videoItems.length);
      if (statTotal) statTotal.textContent = formatCount(itItems.length + videoItems.length);
    } catch (_error) {
      if (statIt) statIt.textContent = '-';
      if (statVideo) statVideo.textContent = '-';
      if (statTotal) statTotal.textContent = '-';
    }
  }

  function renderAssetLinks(item) {
    const links = Array.isArray(item.linked_activities) ? item.linked_activities : [];
    if (!links.length) return '<span class="badge badge-ghost">Sem vínculo</span>';
    const visible = links.slice(0, 4).map((activity) => `
      <span class="badge badge-outline">${escapeHtml(activity.display_id || activity.id || '-')}</span>
    `).join('');
    const extra = links.length > 4 ? `<span class="badge badge-ghost">+${links.length - 4}</span>` : '';
    return `<div class="it-chip-list">${visible}${extra}</div>`;
  }

  function renderItems() {
    if (!body) return;
    const meta = KIND_META[state.libraryKind] || KIND_META.it;
    updateLibrarySummary();

    if (!state.items.length) {
      renderEmpty(body, 7, meta.icon, meta.empty, 'Envie um arquivo ou ajuste a busca para ver resultados.');
      return;
    }

    body.innerHTML = state.items.map((item) => {
      const title = item.title || item.original_name || '-';
      const createdAt = item.created_at || '-';
      const createdBy = item.created_by || '-';
      const originalName = item.original_name || '-';
      const downloadUrl = item.download_url || '#';
      const kind = item.kind || state.libraryKind;
      const itemMeta = KIND_META[kind] || meta;
      const assetId = Number(item.id || 0);
      const isEditing = state.editingTitleId === assetId;
      const titleCell = isEditing ? `
        <div class="grid gap-2 min-w-[18rem]">
          <input class="input input-bordered input-sm w-full" data-title-input="${escapeHtml(assetId)}" value="${escapeHtml(title)}" />
          <div class="flex flex-wrap gap-2">
            <button type="button" class="btn btn-xs btn-primary gap-1" data-save-title-id="${escapeHtml(assetId)}" ${state.titleSavingId === assetId ? 'disabled' : ''}>
              <span class="material-icons text-sm">save</span>
              Salvar
            </button>
            <button type="button" class="btn btn-xs btn-ghost" data-cancel-title-id="${escapeHtml(assetId)}">Cancelar</button>
          </div>
        </div>
      ` : `
        <div class="it-file-title">
          <span class="it-file-primary">${escapeHtml(title)}</span>
          <span class="it-file-secondary">ID ${escapeHtml(item.id || '-')}</span>
        </div>
      `;
      return `
        <tr>
          <td>${titleCell}</td>
          <td>
            <span class="badge ${escapeHtml(itemMeta.badge)} badge-outline gap-1">
              <span class="material-icons text-sm">${escapeHtml(itemMeta.icon)}</span>
              ${escapeHtml(item.kind_label || itemMeta.label)}
            </span>
          </td>
          <td>
            <div class="flex items-center gap-2 min-w-0">
              <span class="material-icons text-base-content/48">${escapeHtml(fileIcon(originalName, kind))}</span>
              <span class="font-medium break-words">${escapeHtml(originalName)}</span>
            </div>
          </td>
          <td>${renderAssetLinks(item)}</td>
          <td>${escapeHtml(createdAt)}</td>
          <td>${escapeHtml(createdBy)}</td>
          <td class="text-right">
            <div class="flex justify-end gap-2">
              <button type="button" class="btn btn-xs btn-ghost gap-1" data-edit-title-id="${escapeHtml(assetId)}" ${isEditing ? 'disabled' : ''}>
                <span class="material-icons text-sm">edit</span>
                Editar
              </button>
              <a class="btn btn-xs btn-outline gap-1" href="${escapeHtml(downloadUrl)}" target="_blank" rel="noopener">
                <span class="material-icons text-sm">open_in_new</span>
                Abrir
              </a>
            </div>
          </td>
        </tr>
      `;
    }).join('');
    bindLibraryActions();
  }

  function bindLibraryActions() {
    Array.from(document.querySelectorAll('[data-edit-title-id]')).forEach((button) => {
      button.addEventListener('click', () => {
        state.editingTitleId = Number(button.dataset.editTitleId || 0) || null;
        renderItems();
        const input = document.querySelector(`[data-title-input="${state.editingTitleId}"]`);
        input?.focus();
        input?.select?.();
      });
    });

    Array.from(document.querySelectorAll('[data-cancel-title-id]')).forEach((button) => {
      button.addEventListener('click', () => {
        state.editingTitleId = null;
        state.titleSavingId = null;
        renderItems();
      });
    });

    Array.from(document.querySelectorAll('[data-save-title-id]')).forEach((button) => {
      button.addEventListener('click', () => {
        saveAssetTitle(Number(button.dataset.saveTitleId || 0));
      });
    });

    Array.from(document.querySelectorAll('[data-title-input]')).forEach((input) => {
      input.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') {
          event.preventDefault();
          saveAssetTitle(Number(input.dataset.titleInput || 0));
        }
        if (event.key === 'Escape') {
          state.editingTitleId = null;
          state.titleSavingId = null;
          renderItems();
        }
      });
    });
  }

  async function saveAssetTitle(assetId) {
    if (!assetId) return;
    const input = document.querySelector(`[data-title-input="${assetId}"]`);
    const title = String(input?.value || '').trim();
    if (!title) {
      toast('warning', 'Informe um tÃ­tulo vÃ¡lido.');
      return;
    }

    state.titleSavingId = assetId;
    renderItems();
    try {
      const response = await fetch(titleUrlFor(assetId), {
        method: 'POST',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ title }),
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao editar tÃ­tulo.');
      const updated = payload.item || {};
      state.items = state.items.map((item) => Number(item.id || 0) === assetId ? { ...item, ...updated } : item);
      state.editingTitleId = null;
      state.titleSavingId = null;
      renderItems();
      toast('success', 'TÃ­tulo atualizado.');
      loadStats();
    } catch (error) {
      state.titleSavingId = null;
      renderItems();
      toast('error', error?.message || 'Falha ao editar tÃ­tulo.');
    }
  }

  async function loadItems() {
    setLoadingRow(body, 7, 'Carregando arquivos...');
    try {
      state.items = await fetchItems(state.libraryKind, state.libraryQuery);
      renderItems();
    } catch (error) {
      state.items = [];
      updateLibrarySummary();
      renderEmpty(body, 7, 'error_outline', error?.message || 'Falha ao carregar arquivos.');
      toast('error', error?.message || 'Falha ao carregar arquivos.');
    }
  }

  function renderActivityPicker() {
    if (!activityList) return;
    updateUploadSelectionSummary();
    if (!state.activities.length) {
      activityList.innerHTML = `
        <div class="it-empty-state">
          <div>
            <span class="material-icons text-4xl text-base-content/35">manage_search</span>
            <p class="text-base font-bold mt-3">Nenhum ID encontrado.</p>
          </div>
        </div>
      `;
      return;
    }

    activityList.innerHTML = state.activities.map((activity) => {
      const selected = state.selectedActivityIds.has(Number(activity.id));
      const assetBadges = [
        activity.it_asset_id ? '<span class="badge badge-sm badge-success badge-outline">IT</span>' : '',
        activity.video_rep_asset_id ? '<span class="badge badge-sm badge-secondary badge-outline">VÃ­deo</span>' : '',
      ].join('');
      return `
        <label class="it-activity-card ${selected ? 'is-selected' : ''}" data-activity-id="${escapeHtml(activity.id)}">
          <input type="checkbox" class="checkbox checkbox-primary mt-1" ${selected ? 'checked' : ''} />
          <span class="min-w-0">
            <span class="flex flex-wrap items-center gap-2">
              <strong>${escapeHtml(activity.display_id || activity.id || '-')}</strong>
              <span class="badge badge-sm ${activity.tipo === 'inspecao' ? 'badge-info' : 'badge-primary'} badge-outline">${escapeHtml(activity.tipo_label || '-')}</span>
              ${assetBadges}
            </span>
            <span class="block text-sm font-semibold mt-1 break-words">${escapeHtml(activity.part_number || '-')} · ${escapeHtml(activity.part_name || '-')}</span>
            <span class="block text-xs text-base-content/56 mt-1 break-words">${escapeHtml([activity.modelo, activity.problema].filter(Boolean).join(' · '))}</span>
          </span>
        </label>
      `;
    }).join('');

    Array.from(activityList.querySelectorAll('[data-activity-id]')).forEach((card) => {
      card.addEventListener('click', (event) => {
        event.preventDefault();
        const id = Number(card.dataset.activityId || 0);
        if (!id) return;
        if (state.selectedActivityIds.has(id)) {
          state.selectedActivityIds.delete(id);
        } else {
          state.selectedActivityIds.add(id);
        }
        renderActivityPicker();
      });
    });
  }

  function renderActivityLinks() {
    if (!activityLinksBody) return;
    const items = state.activities;
    if (activitySummary) {
      activitySummary.textContent = `${formatCount(items.length)} ${items.length === 1 ? 'ID ativo' : 'IDs ativos'} no Cadastro.`;
    }
    if (!items.length) {
      renderEmpty(activityLinksBody, 8, 'account_tree', 'Nenhum ID ativo encontrado.');
      return;
    }

    activityLinksBody.innerHTML = items.map((activity) => `
      <tr>
        <td class="font-bold">${escapeHtml(activity.display_id || activity.id || '-')}</td>
        <td><span class="badge badge-outline">${escapeHtml(activity.tipo_label || '-')}</span></td>
        <td>${escapeHtml(activity.modelo || '-')}</td>
        <td class="font-semibold">${escapeHtml(activity.part_number || '-')}</td>
        <td>${escapeHtml(activity.part_name || '-')}</td>
        <td>${escapeHtml(activity.problema || '-')}</td>
        <td>${activity.it_asset_id ? `<span class="badge badge-success badge-outline">#${escapeHtml(activity.it_asset_id)}</span>` : '<span class="badge badge-ghost">Sem IT</span>'}</td>
        <td>${activity.video_rep_asset_id ? `<span class="badge badge-success badge-outline">#${escapeHtml(activity.video_rep_asset_id)}</span>` : '<span class="badge badge-ghost">Sem vídeo</span>'}</td>
      </tr>
    `).join('');
  }

  async function loadActivities() {
    if (activityList) {
      activityList.innerHTML = `
        <div class="it-empty-state">
          <span class="loading loading-spinner loading-md"></span>
        </div>
      `;
    }
    setLoadingRow(activityLinksBody, 8, 'Carregando vínculos...');
    try {
      state.activities = await fetchActivities(state.activityQuery, state.activityFilter);
      state.activities.forEach((activity) => {
        state.activityById.set(Number(activity.id), activity);
      });
      renderActivityPicker();
      renderActivityLinks();
    } catch (error) {
      state.activities = [];
      renderActivityPicker();
      renderEmpty(activityLinksBody, 8, 'error_outline', error?.message || 'Falha ao carregar IDs.');
      toast('error', error?.message || 'Falha ao carregar IDs.');
    }
  }

  async function uploadAsset() {
    const file = uploadFile?.files?.[0];
    if (!file) {
      setStatus('Selecione um arquivo.', 'warning');
      toast('warning', 'Selecione um arquivo.');
      return;
    }
    if (!state.selectedActivityIds.size) {
      setStatus('Selecione ao menos um ID.', 'warning');
      toast('warning', 'Selecione ao menos um ID de Reparo ou Inspeção.');
      return;
    }

    const formData = new FormData();
    formData.append('kind', state.uploadKind);
    formData.append('file', file);
    formData.append('require_link', '1');
    state.selectedActivityIds.forEach((id) => formData.append('activity_ids', String(id)));
    if ((uploadTitle?.value || '').trim()) {
      formData.append('title', uploadTitle.value.trim());
    }

    if (uploadSubmit) {
      uploadSubmit.disabled = true;
      uploadSubmit.classList.add('loading');
    }
    setStatus('Enviando...', '');

    try {
      const response = await fetch(uploadUrl, { method: 'POST', body: formData });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao enviar arquivo.');
      if (uploadFile) uploadFile.value = '';
      if (uploadTitle) uploadTitle.value = '';
      updateSelectedFileMeta();
      renderSelectedIdsPreview();
      setStatus('Arquivo enviado e vinculado.', 'success');
      toast('success', 'Arquivo enviado e vinculado.');
      await Promise.all([loadItems(), loadStats(), loadActivities()]);
    } catch (error) {
      setStatus(error?.message || 'Falha ao enviar arquivo.', 'error');
      toast('error', error?.message || 'Falha ao enviar arquivo.');
    } finally {
      if (uploadSubmit) {
        uploadSubmit.disabled = false;
        uploadSubmit.classList.remove('loading');
      }
    }
  }

  function activateTab(name) {
    tabButtons.forEach((button) => {
      const active = button.dataset.itTab === name;
      button.classList.toggle('btn-primary', active);
      button.classList.toggle('btn-ghost', !active);
    });
    panels.forEach((panel) => {
      panel.classList.toggle('is-active', panel.dataset.itPanel === name);
    });
  }

  tabButtons.forEach((button) => {
    button.addEventListener('click', () => activateTab(button.dataset.itTab || 'upload'));
  });

  uploadKindButtons.forEach((button) => {
    button.addEventListener('click', () => {
      const nextKind = button.dataset.itKind || 'it';
      if (nextKind === state.uploadKind) return;
      state.uploadKind = nextKind;
      setStatus('', '');
      syncUploadKindUi();
      renderActivityPicker();
    });
  });

  libraryKindButtons.forEach((button) => {
    button.addEventListener('click', () => {
      const nextKind = button.dataset.itLibraryKind || 'it';
      if (nextKind === state.libraryKind) return;
      state.libraryKind = nextKind;
      state.libraryQuery = '';
      if (searchInput) searchInput.value = '';
      syncLibraryKindUi();
      loadItems();
    });
  });

  activityFilterButtons.forEach((button) => {
    button.addEventListener('click', () => {
      state.activityFilter = button.dataset.itActivityFilter || '';
      syncActivityFilterUi();
      loadActivities();
    });
  });

  if (searchInput) {
    searchInput.addEventListener('input', () => {
      window.clearTimeout(state.libraryTimer);
      state.libraryTimer = window.setTimeout(() => {
        state.libraryQuery = (searchInput.value || '').trim();
        loadItems();
      }, 220);
    });
  }

  if (activitySearch) {
    activitySearch.addEventListener('input', () => {
      window.clearTimeout(state.activityTimer);
      state.activityTimer = window.setTimeout(() => {
        state.activityQuery = (activitySearch.value || '').trim();
        loadActivities();
      }, 220);
    });
  }

  if (uploadFile) uploadFile.addEventListener('change', updateSelectedFileMeta);
  if (uploadSubmit) uploadSubmit.addEventListener('click', uploadAsset);
  if (refreshActivities) refreshActivities.addEventListener('click', loadActivities);

  ensureWorkflowControls();
  syncUploadKindUi();
  syncLibraryKindUi();
  syncActivityFilterUi();
  setWorkflowStep('select');
  updateUploadSelectionSummary();
  loadStats();
  loadItems();
  loadActivities();
})();
