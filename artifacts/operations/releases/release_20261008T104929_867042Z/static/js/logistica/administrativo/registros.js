(function(){
  const root = document.getElementById('log-registros-root');
  if (!root) return;

  const state = {
    tab: 'atual',
    isAdmin: root.dataset.isAdmin === 'true',
    page: 1,
    perPage: 20,
    total: 0,
    sortBy: 'id',
    sortDir: 'desc',
    token: 0,
    filters: {
      q: '',
      tipo: '',
      marca: '',
      colaborador: '',
      status: '',
      dateFrom: '',
      dateTo: '',
    },
    items: [],
    selectedIds: new Set(),
    selectionMode: false,
    lastDetailItem: null,
  };

  const apiAtual = root.dataset.apiUrl;
  const apiAtualExport = root.dataset.apiExportUrl;
  const apiAtualImport = root.dataset.apiImportUrl;
  const apiAtualClear = root.dataset.apiClearUrl;
  const apiArquivo = root.dataset.apiArquivoUrl;
  const apiArquivoExport = root.dataset.apiArquivoExport;
  const apiArquivoImport = root.dataset.apiArquivoImport;
  const apiArquivoClear = root.dataset.apiArquivoClearUrl;
  const apiBulkArchive = root.dataset.apiBulkArchiveUrl;

  const tabAtual = document.getElementById('tab-atual');
  const tabArquivo = document.getElementById('tab-arquivo');
  const tbody = document.getElementById('reg-tbody');
  const pageLabel = document.getElementById('reg-page-label');
  const totalBadge = document.getElementById('reg-total-badge');
  const selectedBadge = document.getElementById('reg-selected-badge');
  const tabBadge = document.getElementById('reg-tab-badge');
  const selectAll = document.getElementById('reg-select-all');
  const selectColHead = document.getElementById('reg-select-col-head');

  const inputSearch = document.getElementById('reg-busca');
  const filtersPanel = document.getElementById('reg-filters-panel');
  const btnToggleFilters = document.getElementById('btn-toggle-filters');
  const filtersButtonLabel = document.getElementById('reg-filters-button-label');
  const inputTipo = document.getElementById('reg-tipo');
  const inputMarca = document.getElementById('reg-marca');
  const inputColaborador = document.getElementById('reg-colaborador');
  const inputStatus = document.getElementById('reg-status');
  const inputDateFrom = document.getElementById('reg-date-from');
  const inputDateTo = document.getElementById('reg-date-to');
  const inputPageSize = document.getElementById('reg-page-size');

  const btnPrev = document.getElementById('reg-prev');
  const btnNext = document.getElementById('reg-next');
  const btnClearFilters = document.getElementById('btn-clear-filters');
  const btnArchiveMode = document.getElementById('btn-archive-mode');
  const btnAdminTools = document.getElementById('btn-admin-tools');
  const btnArchiveSelectionInline = document.getElementById('btn-archive-selection-inline');
  const btnClearSelection = document.getElementById('btn-clear-selection');
  const selectionBar = document.getElementById('reg-selection-bar');

  const modalImport = document.getElementById('modal-import');
  const importTitle = document.getElementById('import-modal-title');
  const importCopy = document.getElementById('import-modal-copy');
  const importFile = document.getElementById('file-import');
  const btnImportSubmit = document.getElementById('btn-import-submit');
  const importProgressWrap = document.getElementById('import-progress-wrap');
  const importProgressBar = document.getElementById('import-progress-bar');
  const importProgressLabel = document.getElementById('import-progress-label');

  const modalAdminTools = document.getElementById('modal-admin-tools');
  const adminToolsTabName = document.getElementById('admin-tools-tab-name');
  const adminToolsCopy = document.getElementById('admin-tools-copy');
  const btnAdminToolsImport = document.getElementById('btn-admin-tools-import');
  const btnAdminToolsExport = document.getElementById('btn-admin-tools-export');
  const btnAdminToolsClear = document.getElementById('btn-admin-tools-clear');
  const toolsProgressWrap = document.getElementById('tools-progress-wrap');
  const toolsProgressBar = document.getElementById('tools-progress-bar');
  const toolsProgressLabel = document.getElementById('tools-progress-label');

  const modalConfirm = document.getElementById('modal-confirm');
  const confirmMessage = document.getElementById('confirm-message');
  const btnConfirmYes = document.getElementById('btn-confirm-yes');

  const modalView = document.getElementById('modal-view');
  const modalViewBox = document.getElementById('modal-view-box');
  const viewTitle = document.getElementById('view-title');
  const viewContent = document.getElementById('view-content');
  const btnViewClose = document.getElementById('btn-view-close');
  const btnViewCloseFooter = document.getElementById('btn-view-close-footer');

  function escapeHtml(value){
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function currentApiBase(){
    return state.tab === 'arquivo' ? apiArquivo : apiAtual;
  }

  function currentExportUrl(){
    return state.tab === 'arquivo' ? apiArquivoExport : apiAtualExport;
  }

  function currentImportUrl(){
    return state.tab === 'arquivo' ? apiArquivoImport : apiAtualImport;
  }

  function currentClearUrl(){
    return state.tab === 'arquivo' ? apiArquivoClear : apiAtualClear;
  }

  function currentTabLabel(){
    return state.tab === 'arquivo' ? 'Arquivo' : 'Atual';
  }

  function pageItemCount(){
    return state.items.length;
  }

  function showToast(kind, message){
    if (window.showToast) {
      window.showToast(kind, message);
      return;
    }
    window.alert(message);
  }

  function updateProgress(wrap, bar, label, percent, text){
    const safePercent = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
    if (wrap) wrap.classList.remove('hidden');
    if (bar) bar.value = safePercent;
    if (label) label.textContent = text ? `${text} ${Math.round(safePercent)}%` : `${Math.round(safePercent)}%`;
  }

  function hideProgress(wrap, bar, label){
    if (wrap) wrap.classList.add('hidden');
    if (bar) bar.value = 0;
    if (label) label.textContent = '0%';
  }

  function parseFilenameFromHeader(disposition){
    if (!disposition) return '';
    const match = /filename\*?=([^;]+)/i.exec(disposition);
    if (!match) return '';
    let value = match[1].trim().replace(/^UTF-8''/i, '').replace(/^"|"$/g, '');
    try { value = decodeURIComponent(value); } catch (_) {}
    return value;
  }

  async function downloadWithProgress(url, options, wrap, bar, label, fallbackName){
    updateProgress(wrap, bar, label, 5, 'Preparando');
    const response = await fetch(url, { credentials: 'same-origin', ...options });
    if (!response.ok) {
      let message = `Falha ao baixar arquivo (HTTP ${response.status}).`;
      try {
        const payload = await response.json();
        message = payload.error || message;
      } catch (_) {}
      throw new Error(message);
    }
    const totalBytes = Number(response.headers.get('Content-Length') || 0);
    let blob = null;
    if (response.body && typeof response.body.getReader === 'function') {
      const reader = response.body.getReader();
      const chunks = [];
      let loaded = 0;
      let chunkCount = 0;
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        chunks.push(value);
        loaded += value.byteLength;
        chunkCount += 1;
        const percent = totalBytes > 0 ? (10 + ((loaded / totalBytes) * 85)) : Math.min(95, 10 + (chunkCount * 7));
        updateProgress(wrap, bar, label, percent, 'Baixando');
      }
      blob = new Blob(chunks, { type: response.headers.get('Content-Type') || 'application/octet-stream' });
    } else {
      updateProgress(wrap, bar, label, 80, 'Preparando arquivo');
      blob = await response.blob();
    }
    updateProgress(wrap, bar, label, 100, 'Concluído');
    const link = document.createElement('a');
    const blobUrl = window.URL.createObjectURL(blob);
    link.href = blobUrl;
    link.download = parseFilenameFromHeader(response.headers.get('Content-Disposition')) || fallbackName;
    document.body.appendChild(link);
    link.click();
    window.setTimeout(() => {
      window.URL.revokeObjectURL(blobUrl);
      link.remove();
      hideProgress(wrap, bar, label);
    }, 800);
    return response;
  }

  function uploadImportWithProgress(formData){
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', currentImportUrl(), true);
      xhr.setRequestHeader('Accept', 'application/json');
      updateProgress(importProgressWrap, importProgressBar, importProgressLabel, 3, 'Preparando');
      xhr.upload.addEventListener('progress', (event) => {
        if (!event.lengthComputable) {
          updateProgress(importProgressWrap, importProgressBar, importProgressLabel, 45, 'Enviando planilha');
          return;
        }
        updateProgress(importProgressWrap, importProgressBar, importProgressLabel, (event.loaded / event.total) * 90, 'Enviando planilha');
      });
      xhr.upload.addEventListener('load', () => {
        updateProgress(importProgressWrap, importProgressBar, importProgressLabel, 92, 'Processando importação');
      });
      xhr.onerror = () => {
        hideProgress(importProgressWrap, importProgressBar, importProgressLabel);
        reject(new Error('Erro ao importar registros.'));
      };
      xhr.onload = () => {
        let payload = { ok: false };
        try {
          payload = JSON.parse(xhr.responseText || '{}');
        } catch (_) {}
        if (xhr.status < 200 || xhr.status >= 300 || !payload.ok) {
          hideProgress(importProgressWrap, importProgressBar, importProgressLabel);
          reject(new Error(payload.error || 'Falha ao importar registros.'));
          return;
        }
        updateProgress(importProgressWrap, importProgressBar, importProgressLabel, 100, 'Importação concluída');
        window.setTimeout(() => hideProgress(importProgressWrap, importProgressBar, importProgressLabel), 800);
        resolve(payload);
      };
      xhr.send(formData);
    });
  }

  function fmtDateBR(value){
    if (!value) return '';
    const text = String(value).trim();
    if (/^\d{2}\/\d{2}\/\d{4}/.test(text)) return text;
    const parsed = new Date(text);
    if (Number.isNaN(parsed.getTime())) return text;
    const day = String(parsed.getDate()).padStart(2, '0');
    const month = String(parsed.getMonth() + 1).padStart(2, '0');
    const year = parsed.getFullYear();
    return `${day}/${month}/${year}`;
  }

  function typeBadge(tipo){
    const normalized = String(tipo || '').toUpperCase();
    let badgeClass = 'badge-ghost';
    if (normalized === 'LOG C') badgeClass = 'badge-warning';
    else if (normalized === 'LOG I') badgeClass = 'badge-info';
    else if (normalized === 'CANCELADO') badgeClass = 'badge-error';
    return `<span class="badge registros-badge ${badgeClass}">${escapeHtml(normalized || '-')}</span>`;
  }

  function fillSelect(selectEl, values, placeholder, currentValue){
    if (!selectEl) return;
    const unique = [];
    (values || []).forEach((value) => {
      const text = String(value == null ? '' : value).trim();
      if (text && !unique.includes(text)) unique.push(text);
    });
    const current = String(currentValue || '').trim();
    if (current && !unique.includes(current)) unique.unshift(current);
    selectEl.innerHTML = [`<option value="">${escapeHtml(placeholder)}</option>`]
      .concat(unique.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`))
      .join('');
    selectEl.value = current;
  }

  function updateFilterSelects(filters){
    const safeFilters = filters || {};
    fillSelect(inputTipo, safeFilters.tipos || [], 'Todos', state.filters.tipo);
    fillSelect(inputMarca, safeFilters.marcas || [], 'Todas', state.filters.marca);
    fillSelect(inputColaborador, safeFilters.colaboradores || [], 'Todos', state.filters.colaborador);
    fillSelect(inputStatus, safeFilters.statuses || [], 'Todos', state.filters.status);
  }

  function syncFilterStateFromInputs(){
    state.filters.q = inputSearch ? inputSearch.value.trim() : '';
    state.filters.tipo = inputTipo ? inputTipo.value : '';
    state.filters.marca = inputMarca ? inputMarca.value : '';
    state.filters.colaborador = inputColaborador ? inputColaborador.value : '';
    state.filters.status = inputStatus ? inputStatus.value : '';
    state.filters.dateFrom = inputDateFrom ? inputDateFrom.value : '';
    state.filters.dateTo = inputDateTo ? inputDateTo.value : '';
    state.perPage = parseInt((inputPageSize && inputPageSize.value) || '20', 10);
  }

  function resetFilters(){
    if (inputSearch) inputSearch.value = '';
    if (inputTipo) inputTipo.value = '';
    if (inputMarca) inputMarca.value = '';
    if (inputColaborador) inputColaborador.value = '';
    if (inputStatus) inputStatus.value = '';
    if (inputDateFrom) inputDateFrom.value = '';
    if (inputDateTo) inputDateTo.value = '';
    if (inputPageSize) inputPageSize.value = '20';
    syncFilterStateFromInputs();
  }

  function activeSecondaryFilterCount(){
    let count = 0;
    if (state.filters.tipo) count += 1;
    if (state.filters.marca) count += 1;
    if (state.filters.colaborador) count += 1;
    if (state.filters.status) count += 1;
    if (state.filters.dateFrom) count += 1;
    if (state.filters.dateTo) count += 1;
    return count;
  }

  function setFiltersExpanded(open){
    if (filtersPanel) filtersPanel.classList.toggle('hidden', !open);
    if (btnToggleFilters) btnToggleFilters.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  function updateFiltersToggle(){
    const count = activeSecondaryFilterCount();
    if (filtersButtonLabel) {
      filtersButtonLabel.textContent = count > 0 ? `Filtros (${count})` : 'Filtros';
    }
    if (btnToggleFilters) {
      btnToggleFilters.classList.toggle('btn-primary', count > 0);
      btnToggleFilters.classList.toggle('btn-outline', count === 0);
    }
  }

  function buildQueryUrl(baseUrl){
    const url = new URL(baseUrl, window.location.origin);
    url.searchParams.set('page', String(state.page));
    url.searchParams.set('per_page', String(state.perPage));
    url.searchParams.set('sort_by', state.sortBy);
    url.searchParams.set('sort_dir', state.sortDir);
    if (state.filters.q) url.searchParams.set('q', state.filters.q);
    if (state.filters.tipo) url.searchParams.set('tipo', state.filters.tipo);
    if (state.filters.marca) url.searchParams.set('marca', state.filters.marca);
    if (state.filters.colaborador) url.searchParams.set('colaborador', state.filters.colaborador);
    if (state.filters.status) url.searchParams.set('status', state.filters.status);
    if (state.filters.dateFrom) url.searchParams.set('date_from', state.filters.dateFrom);
    if (state.filters.dateTo) url.searchParams.set('date_to', state.filters.dateTo);
    return url;
  }

  function updateSortIcons(){
    document.querySelectorAll('thead th[data-sort]').forEach((header) => {
      const key = header.dataset.sort || '';
      const icon = header.querySelector('.material-icons');
      if (!icon) return;
      if (key === state.sortBy) {
        icon.textContent = state.sortDir === 'asc' ? 'arrow_upward' : 'arrow_downward';
        icon.classList.remove('opacity-60');
      } else {
        icon.textContent = 'unfold_more';
        icon.classList.add('opacity-60');
      }
    });
  }

  function selectedPageIds(){
    return state.items.map((item) => Number(item.id || 0)).filter((id) => id > 0);
  }

  function renderSelectionUi(){
    const count = state.selectedIds.size;
    const isAtual = state.tab === 'atual';
    const modeOn = isAtual && state.selectionMode;
    if (selectedBadge) {
      selectedBadge.textContent = `${count} selecionado(s)`;
      selectedBadge.classList.toggle('hidden', !modeOn || count === 0);
    }
    if (selectionBar) selectionBar.classList.toggle('hidden', !modeOn);
    if (btnArchiveMode) {
      btnArchiveMode.classList.toggle('hidden', !isAtual);
      btnArchiveMode.textContent = modeOn && count ? `Arquivar ${count}` : 'Arquivar';
    }
    if (selectColHead) selectColHead.classList.toggle('hidden', !modeOn);
    if (selectAll) {
      const pageIds = selectedPageIds();
      const checkedCount = pageIds.filter((id) => state.selectedIds.has(id)).length;
      selectAll.disabled = !modeOn || pageIds.length === 0;
      selectAll.checked = modeOn && pageIds.length > 0 && checkedCount === pageIds.length;
      selectAll.indeterminate = modeOn && checkedCount > 0 && checkedCount < pageIds.length;
    }
  }

  function renderToolbar(){
    if (tabBadge) {
      tabBadge.textContent = currentTabLabel();
      tabBadge.classList.toggle('badge-secondary', state.tab === 'arquivo');
      tabBadge.classList.toggle('badge-primary', state.tab !== 'arquivo');
    }
    if (totalBadge) totalBadge.textContent = `${state.total} resultado(s)`;
    updateFiltersToggle();
    renderSelectionUi();
    updateAdminToolsCopy();
  }

  function rowActionButtons(item){
    const id = Number(item.id || 0);
    const viewBtn = `
      <button class="btn btn-ghost btn-xs text-primary btn-view" data-id="${id}" data-tab="${escapeHtml(state.tab)}" title="Ver detalhes">
        <span class="material-icons text-base">visibility</span>
      </button>`;
    const deleteBtn = `
      <button class="btn btn-ghost btn-xs btn-delete" data-id="${id}" title="Excluir">
        <span class="material-icons text-base text-error">delete</span>
      </button>`;
    if (state.tab === 'arquivo') return viewBtn + deleteBtn;
    const archiveBtn = `
      <button class="btn btn-ghost btn-xs text-info btn-archive" data-id="${id}" title="Arquivar ID">
        <span class="material-icons text-base">archive</span>
      </button>`;
    return viewBtn + archiveBtn + deleteBtn;
  }

  function renderRows(){
    if (!tbody) return;
    if (!state.items.length) {
      tbody.innerHTML = '<tr><td colspan="15" class="py-8 text-center text-base-content/60">Nenhum registro encontrado.</td></tr>';
      renderSelectionUi();
      return;
    }

    tbody.innerHTML = state.items.map((item) => {
      const id = Number(item.id || 0);
      const selected = state.selectedIds.has(id);
      const idAno = item.id_ano || '-';
      const canSelect = state.tab === 'atual' && state.selectionMode;
      return `
        <tr class="${selected ? 'reg-row-selected' : ''}">
          <td class="text-center ${canSelect ? '' : 'hidden'}">
            ${canSelect
              ? `<input type="checkbox" class="checkbox checkbox-sm reg-row-select" data-id="${id}" ${selected ? 'checked' : ''} aria-label="Selecionar ID ${id}" />`
              : '<span class="text-base-content/35">-</span>'}
          </td>
          <td>
            <button class="btn btn-ghost btn-xs text-primary btn-view" data-id="${id}" data-tab="${escapeHtml(state.tab)}" title="Ver detalhes">
              <span class="material-icons text-base">visibility</span>
            </button>
          </td>
          <td class="text-right font-mono">${escapeHtml(id)}</td>
          <td class="text-right font-mono">${escapeHtml(idAno)}</td>
          <td class="font-mono"><span class="compact-mono-text">${escapeHtml(item.bqr || '')}</span></td>
          <td>${typeBadge(item.tipo_id)}</td>
          <td>${escapeHtml(fmtDateBR(item.data || ''))}</td>
          <td class="hidden xl:table-cell">${escapeHtml(item.colaborador || '')}</td>
          <td class="hidden lg:table-cell">${escapeHtml(item.marca || '')}</td>
          <td class="max-w-[220px] truncate" title="${escapeHtml(item.modelo || '')}">${escapeHtml(item.modelo || '')}</td>
          <td class="font-mono max-w-[180px] truncate" title="${escapeHtml(item.part_number || '')}">${escapeHtml(item.part_number || '')}</td>
          <td class="max-w-[280px] truncate" title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || '')}</td>
          <td class="max-w-[180px] truncate" title="${escapeHtml(item.grupo_falha || '')}">${escapeHtml(item.grupo_falha || '')}</td>
          <td class="text-right">${escapeHtml(item.qtde || '')}</td>
          <td>
            <div class="flex flex-wrap gap-1 justify-end">
              ${rowActionButtons(item)}
            </div>
          </td>
        </tr>`;
    }).join('');

    renderSelectionUi();
  }

  function updatePagination(){
    const start = state.total ? ((state.page - 1) * state.perPage) + 1 : 0;
    const end = state.total ? Math.min(state.total, state.page * state.perPage) : 0;
    if (pageLabel) pageLabel.textContent = `Mostrando ${start}-${end} de ${state.total}`;
    if (btnPrev) btnPrev.disabled = state.page <= 1;
    if (btnNext) btnNext.disabled = state.page * state.perPage >= state.total;
  }

  async function refresh(){
    syncFilterStateFromInputs();
    const token = ++state.token;
    const url = buildQueryUrl(currentApiBase());
    if (tbody) {
      tbody.innerHTML = '<tr><td colspan="15" class="py-6 text-center"><span class="loading loading-spinner loading-sm"></span></td></tr>';
    }
    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json().catch(() => ({ ok: false }));
      if (token !== state.token) return;
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar registros.');
      }
      state.items = payload.items || [];
      state.total = Number(payload.total || 0);
      updateFilterSelects(payload.filters || {});
      renderRows();
      renderToolbar();
      updatePagination();
    } catch (error) {
      state.items = [];
      state.total = 0;
      if (tbody) {
        tbody.innerHTML = `<tr><td colspan="15" class="py-6 text-center text-error">${escapeHtml(error.message || 'Erro ao carregar registros.')}</td></tr>`;
      }
      renderToolbar();
      updatePagination();
    }
  }

  function switchTab(nextTab){
    if (state.tab === nextTab) return;
    state.tab = nextTab;
    state.page = 1;
    state.selectionMode = false;
    state.selectedIds.clear();
    state.lastDetailItem = null;
    if (tabAtual) tabAtual.classList.toggle('tab-active', nextTab === 'atual');
    if (tabArquivo) tabArquivo.classList.toggle('tab-active', nextTab === 'arquivo');
    updateImportCopy();
    refresh();
  }

  function clearSelection(){
    state.selectedIds.clear();
    state.selectionMode = false;
    renderRows();
    renderToolbar();
  }

  function openArchiveMode(){
    if (state.tab !== 'atual') return;
    if (!state.selectionMode) {
      state.selectionMode = true;
      state.selectedIds.clear();
      renderRows();
      renderToolbar();
      return;
    }
    if (!state.selectedIds.size) {
      showToast('warning', 'Selecione pelo menos um ID para arquivar.');
      return;
    }
    archiveSelection();
  }

  async function openConfirm(message){
    return new Promise((resolve) => {
      if (!modalConfirm || !modalConfirm.showModal) {
        resolve(window.confirm(message));
        return;
      }
      let resolved = false;
      if (confirmMessage) confirmMessage.textContent = message;
      const cleanup = () => {
        if (btnConfirmYes) btnConfirmYes.removeEventListener('click', onYes);
        modalConfirm.removeEventListener('close', onClose);
      };
      const onYes = () => {
        resolved = true;
        cleanup();
        modalConfirm.close();
        resolve(true);
      };
      const onClose = () => {
        if (resolved) return;
        cleanup();
        resolve(false);
      };
      if (btnConfirmYes) btnConfirmYes.addEventListener('click', onYes, { once: true });
      modalConfirm.addEventListener('close', onClose, { once: true });
      modalConfirm.showModal();
    });
  }

  async function requestDelete(id){
    const message = state.tab === 'arquivo'
      ? `Excluir definitivamente o ID ${id} do Arquivo?`
      : `Excluir o ID ${id} do Atual?`;
    const confirmed = await openConfirm(message);
    if (!confirmed) return;

    const path = state.tab === 'arquivo'
      ? `/logistica/administrativo/registros/arquivo/${id}/delete`
      : `/logistica/administrativo/registros/${id}/delete`;
    try {
      const response = await fetch(path, { method: 'POST', headers: { Accept: 'application/json' } });
      const payload = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao excluir registro.');
      }
      state.selectedIds.delete(id);
      if (!pageItemCount() && state.page > 1) state.page -= 1;
      showToast('success', 'Registro removido com sucesso.');
      refresh();
    } catch (error) {
      showToast('error', error.message || 'Erro ao excluir registro.');
    }
  }

  async function requestArchive(id){
    const confirmed = await openConfirm(`Arquivar o ID ${id}?\nO registro será movido do Atual para o Arquivo.`);
    if (!confirmed) return;
    try {
      const response = await fetch(`/logistica/administrativo/registros/${id}/archive`, { method: 'POST', headers: { Accept: 'application/json' } });
      const payload = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao arquivar registro.');
      }
      state.selectedIds.delete(id);
      showToast('success', 'ID arquivado com sucesso.');
      refresh();
    } catch (error) {
      showToast('error', error.message || 'Erro ao arquivar registro.');
    }
  }

  async function archiveSelection(){
    const ids = Array.from(state.selectedIds.values());
    if (!ids.length) return;
    const confirmed = await openConfirm(`Arquivar ${ids.length} ID(s) selecionado(s)?\nOs registros serão movidos do Atual para o Arquivo.`);
    if (!confirmed) return;
    try {
      const response = await fetch(apiBulkArchive, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ ids }),
      });
      const payload = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao arquivar os IDs selecionados.');
      }
      (payload.archived || []).forEach((item) => state.selectedIds.delete(Number(item.removed_id || 0)));
      const missing = (payload.missing || []).length;
      const msg = missing
        ? `${payload.archived_count || 0} ID(s) arquivado(s); ${missing} não puderam ser processados.`
        : `${payload.archived_count || 0} ID(s) arquivado(s) com sucesso.`;
      showToast(missing ? 'warning' : 'success', msg);
      refresh();
    } catch (error) {
      showToast('error', error.message || 'Erro ao arquivar seleção.');
    }
  }

  function updateImportCopy(){
    if (!importTitle || !importCopy) return;
    const label = currentTabLabel();
    importTitle.textContent = `Importar registros para ${label}`;
    importCopy.textContent = `A importação é incremental na aba ${label}: BQR novo é inserido e BQR já existente é ignorado. IDs fora do padrão são adaptados automaticamente para o formato atual de BQR.`;
  }

  function updateAdminToolsCopy(){
    const label = currentTabLabel();
    if (adminToolsTabName) adminToolsTabName.textContent = label;
    if (adminToolsCopy) {
      adminToolsCopy.textContent = state.isAdmin
        ? `A exclusão limpa todos os registros da aba ${label} desta tela.`
        : `Importe ou exporte os registros da aba ${label} por esta central de ferramentas.`;
    }
  }

  function openAdminTools(){
    if (!modalAdminTools || !modalAdminTools.showModal) return;
    updateAdminToolsCopy();
    hideProgress(toolsProgressWrap, toolsProgressBar, toolsProgressLabel);
    modalAdminTools.showModal();
  }

  function openImportModal(){
    updateImportCopy();
    if (importFile) importFile.value = '';
    hideProgress(importProgressWrap, importProgressBar, importProgressLabel);
    if (modalImport && modalImport.showModal) modalImport.showModal();
  }

  async function submitImport(){
    if (!importFile || !importFile.files || !importFile.files[0]) {
      showToast('warning', 'Selecione uma planilha XLSX para importar.');
      return;
    }
    const formData = new FormData();
    formData.append('file', importFile.files[0]);
    if (btnImportSubmit) btnImportSubmit.disabled = true;
    try {
      const payload = await uploadImportWithProgress(formData);
      if (modalImport && modalImport.close) modalImport.close();
      const parts = [];
      parts.push(`${payload.inserted || 0} inserido(s)`);
      if (payload.ignored) parts.push(`${payload.ignored} ignorado(s)`);
      if (payload.adapted) parts.push(`${payload.adapted} adaptado(s)`);
      if (payload.skipped) parts.push(`${payload.skipped} inválido(s)`);
      showToast('success', `Importação concluída: ${parts.join(', ')}.`);
      refresh();
    } catch (error) {
      showToast('error', error.message || 'Erro ao importar registros.');
    } finally {
      if (btnImportSubmit) btnImportSubmit.disabled = false;
    }
  }

  async function exportCurrentView(){
    const url = buildQueryUrl(currentExportUrl());
    if (btnAdminToolsExport) btnAdminToolsExport.disabled = true;
    try {
      await downloadWithProgress(
        url.toString(),
        { headers: { Accept: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' } },
        toolsProgressWrap,
        toolsProgressBar,
        toolsProgressLabel,
        `logistica_registros_${state.tab}.xlsx`,
      );
      showToast('success', `Exportação da aba ${currentTabLabel()} concluída.`);
      if (modalAdminTools && modalAdminTools.close) modalAdminTools.close();
    } catch (error) {
      hideProgress(toolsProgressWrap, toolsProgressBar, toolsProgressLabel);
      showToast('error', error.message || 'Erro ao exportar registros.');
    } finally {
      if (btnAdminToolsExport) btnAdminToolsExport.disabled = false;
    }
  }

  async function clearCurrentTable(){
    if (!state.isAdmin) {
      showToast('error', 'Apenas Administrador pode usar esta ferramenta.');
      return;
    }
    const label = currentTabLabel();
    if (modalAdminTools && modalAdminTools.close) modalAdminTools.close();
    const confirmed = await openConfirm(`Deletar a tabela ${label}?\nTodos os registros da aba ${label} serão removidos.`);
    if (!confirmed) return;

    try {
      const response = await fetch(currentClearUrl(), {
        method: 'POST',
        headers: { Accept: 'application/json' },
      });
      const payload = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao deletar a tabela.');
      }
      state.page = 1;
      state.selectionMode = false;
      state.selectedIds.clear();
      showToast('success', `Tabela ${label} limpa com sucesso. ${payload.deleted_count || 0} registro(s) removido(s).`);
      refresh();
    } catch (error) {
      showToast('error', error.message || 'Erro ao deletar a tabela.');
    }
  }

  async function openDetail(id, tab){
    const path = tab === 'arquivo'
      ? `/logistica/administrativo/registros/arquivo/${id}/detail`
      : `/logistica/administrativo/registros/${id}/detail`;
    try {
      const response = await fetch(path, { headers: { Accept: 'application/json' } });
      const payload = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar detalhes do ID.');
      }
      showDetailModal(payload.item || {});
    } catch (error) {
      showToast('error', error.message || 'Erro ao abrir detalhes.');
    }
  }

  function icon(name){
    return `<span class="material-icons kv-icon">${escapeHtml(name || 'info')}</span>`;
  }

  function kv(label, value, iconName){
    if (value == null || String(value).trim() === '') return '';
    return `<div class="kv-item"><div class="kv-key">${icon(iconName)}<span>${escapeHtml(label)}</span></div><div class="kv-value">${escapeHtml(value)}</div></div>`;
  }

  function section(title, iconName, innerHtml){
    if (!innerHtml || !innerHtml.trim()) return '';
    return `<div class="section-card"><div class="section-title">${icon(iconName)}<span>${escapeHtml(title)}</span></div><div class="grid grid-cols-1 md:grid-cols-2 gap-3">${innerHtml}</div></div>`;
  }

  function titleFromItem(item){
    const explicit = String(item.titulo_concatenado || item.Titulo_concatenado || '').trim();
    if (explicit) return explicit;
    return [item.bqr, item.part_number, item.part_name].filter(Boolean).join(' · ') || `ID ${item.id || ''}`;
  }

  function showDetailModal(item){
    state.lastDetailItem = item || null;
    if (viewTitle) viewTitle.textContent = titleFromItem(item);

    const knownGroups = {
      bqr: ['bqr', 'id_ano', 'ano', 'data', 'colaborador', 'status_registro'],
      peca: ['marca', 'modelo', 'part_number', 'part_name', 'qtde'],
      rastreio: ['lote', 'lote_case', 'origem', 'predio'],
      falha: ['grupo_falha', 'modo_falha', 'local_problema', 'descricao_problema'],
    };
    const labels = {
      bqr: 'BQR',
      id_ano: 'ID/Ano',
      ano: 'Ano',
      data: 'Data',
      colaborador: 'Colaborador',
      status_registro: 'Status',
      marca: 'Marca',
      modelo: 'Modelo',
      part_number: 'Part Number',
      part_name: 'Part Name',
      qtde: 'Qtde',
      lote: 'Lote',
      lote_case: 'Case',
      origem: 'Origem',
      grupo_falha: 'Grupo de Falha',
      predio: 'Prédio',
      modo_falha: 'Tipo de problema',
      local_problema: 'Local do problema',
      descricao_problema: 'Descrição do problema',
    };
    const icons = {
      bqr: 'badge',
      id_ano: 'tag',
      ano: 'calendar_today',
      data: 'event',
      colaborador: 'person',
      status_registro: 'monitor_heart',
      marca: 'branding_watermark',
      modelo: 'directions_car',
      part_number: 'qr_code_2',
      part_name: 'label',
      qtde: 'format_list_numbered',
      lote: 'inventory_2',
      lote_case: 'inventory',
      origem: 'travel_explore',
      grupo_falha: 'rule',
      predio: 'business',
      modo_falha: 'report_problem',
      local_problema: 'place',
      descricao_problema: 'description',
    };

    function buildSection(keys){
      return keys.map((key) => kv(labels[key] || key, key === 'data' ? fmtDateBR(item[key]) : item[key], icons[key] || 'info')).join('');
    }

    const consumed = new Set(['id', 'titulo_concatenado', 'Titulo_concatenado']);
    Object.keys(knownGroups).forEach((group) => knownGroups[group].forEach((key) => consumed.add(key)));

    const sections = [
      section('Identificação', 'badge', buildSection(knownGroups.bqr)),
      section('Peça', 'precision_manufacturing', buildSection(knownGroups.peca)),
      section('Rastreio', 'local_shipping', buildSection(knownGroups.rastreio)),
      section('Falha', 'report_problem', buildSection(knownGroups.falha)),
    ];

    const extras = Object.keys(item || {}).filter((key) => !consumed.has(key) && String(item[key] || '').trim());
    if (extras.length) {
      sections.push(section('Demais informações', 'info', extras.map((key) => kv(key.replace(/_/g, ' '), item[key], 'info')).join('')));
    }

    if (viewContent) viewContent.innerHTML = `<div class="flex flex-col gap-4">${sections.join('')}</div>`;
    if (modalView && modalView.showModal) {
      if (modalViewBox) modalViewBox.classList.add('is-enter');
      modalView.showModal();
      requestAnimationFrame(() => {
        if (modalViewBox) modalViewBox.classList.remove('is-enter');
      });
    }
  }

  function closeDetailModal(){
    if (!modalView) return;
    if (modalViewBox) {
      modalViewBox.classList.add('is-leave');
      const onEnd = (event) => {
        if (event.target !== modalViewBox) return;
        modalViewBox.classList.remove('is-leave');
        modalView.close();
        modalViewBox.removeEventListener('transitionend', onEnd);
      };
      modalViewBox.addEventListener('transitionend', onEnd);
      return;
    }
    modalView.close();
  }

  function attachEvents(){
    if (tabAtual) tabAtual.addEventListener('click', (event) => { event.preventDefault(); switchTab('atual'); });
    if (tabArquivo) tabArquivo.addEventListener('click', (event) => { event.preventDefault(); switchTab('arquivo'); });

    let searchTimer = null;
    if (inputSearch) {
      inputSearch.addEventListener('input', () => {
        state.page = 1;
        clearTimeout(searchTimer);
        searchTimer = window.setTimeout(refresh, 260);
      });
    }

    if (btnToggleFilters) {
      btnToggleFilters.addEventListener('click', () => {
        const isExpanded = btnToggleFilters.getAttribute('aria-expanded') === 'true';
        setFiltersExpanded(!isExpanded);
      });
    }

    [inputTipo, inputMarca, inputColaborador, inputStatus, inputDateFrom, inputDateTo, inputPageSize].forEach((element) => {
      if (!element) return;
      element.addEventListener('change', () => {
        state.page = 1;
        refresh();
      });
    });

    if (btnPrev) btnPrev.addEventListener('click', () => { if (state.page > 1) { state.page -= 1; refresh(); } });
    if (btnNext) btnNext.addEventListener('click', () => { if (state.page * state.perPage < state.total) { state.page += 1; refresh(); } });
    if (btnClearFilters) btnClearFilters.addEventListener('click', () => {
      state.page = 1;
      resetFilters();
      updateFiltersToggle();
      refresh();
    });
    if (btnImportSubmit) btnImportSubmit.addEventListener('click', submitImport);
    if (btnArchiveMode) btnArchiveMode.addEventListener('click', openArchiveMode);
    if (btnAdminTools) btnAdminTools.addEventListener('click', openAdminTools);
    if (btnAdminToolsImport) btnAdminToolsImport.addEventListener('click', () => {
      if (modalAdminTools && modalAdminTools.close) modalAdminTools.close();
      openImportModal();
    });
    if (btnAdminToolsExport) btnAdminToolsExport.addEventListener('click', () => {
      if (modalAdminTools && modalAdminTools.close) modalAdminTools.close();
      exportCurrentView();
    });
    if (btnAdminToolsClear) btnAdminToolsClear.addEventListener('click', clearCurrentTable);
    if (btnArchiveSelectionInline) btnArchiveSelectionInline.addEventListener('click', archiveSelection);
    if (btnClearSelection) btnClearSelection.addEventListener('click', clearSelection);

    if (selectAll) {
      selectAll.addEventListener('change', () => {
        if (state.tab !== 'atual' || !state.selectionMode) return;
        const pageIds = selectedPageIds();
        if (selectAll.checked) {
          pageIds.forEach((id) => state.selectedIds.add(id));
        } else {
          pageIds.forEach((id) => state.selectedIds.delete(id));
        }
        renderRows();
        renderToolbar();
      });
    }

    if (tbody) {
      tbody.addEventListener('change', (event) => {
        const checkbox = event.target.closest('.reg-row-select');
        if (!checkbox) return;
        const id = Number(checkbox.dataset.id || 0);
        if (!id) return;
        if (checkbox.checked) state.selectedIds.add(id);
        else state.selectedIds.delete(id);
        renderToolbar();
      });

      tbody.addEventListener('click', (event) => {
        const viewBtn = event.target.closest('.btn-view');
        if (viewBtn) {
          openDetail(Number(viewBtn.dataset.id || 0), viewBtn.dataset.tab || state.tab);
          return;
        }
        const archiveBtn = event.target.closest('.btn-archive');
        if (archiveBtn) {
          requestArchive(Number(archiveBtn.dataset.id || 0));
          return;
        }
        const deleteBtn = event.target.closest('.btn-delete');
        if (deleteBtn) {
          requestDelete(Number(deleteBtn.dataset.id || 0));
        }
      });
    }

    document.querySelectorAll('thead th[data-sort]').forEach((header) => {
      header.addEventListener('click', () => {
        const key = header.dataset.sort || '';
        if (!key) return;
        if (state.sortBy === key) {
          state.sortDir = state.sortDir === 'asc' ? 'desc' : 'asc';
        } else {
          state.sortBy = key;
          state.sortDir = key === 'id' ? 'desc' : 'asc';
        }
        state.page = 1;
        updateSortIcons();
        refresh();
      });
    });

    if (btnViewClose) btnViewClose.addEventListener('click', closeDetailModal);
    if (btnViewCloseFooter) btnViewCloseFooter.addEventListener('click', closeDetailModal);
  }

  resetFilters();
  setFiltersExpanded(false);
  updateImportCopy();
  updateFiltersToggle();
  updateSortIcons();
  attachEvents();
  renderToolbar();
  refresh();
})();