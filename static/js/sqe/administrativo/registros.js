(function(){
  const root = document.getElementById('sqe-registros-root');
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
    lastDetailTab: 'atual',
    editItem: null,
    editTab: 'atual',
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
  const pendGetUrl = root.dataset.pendGetUrl;
  const pendSaveUrl = root.dataset.pendSaveUrl;
  const username = root.dataset.username || '';

  const tabAtual = document.getElementById('tab-atual');
  const tabArquivo = document.getElementById('tab-arquivo');
  const tbody = document.getElementById('reg-tbody');
  const pageLabel = document.getElementById('reg-page-label');
  const pageInfo = document.getElementById('reg-page-info');
  const inputSort = document.getElementById('reg-sort');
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
  const viewSubtitle = document.getElementById('view-subtitle');
  const viewChips = document.getElementById('view-chips');
  const viewContent = document.getElementById('view-content');
  const btnViewClose = document.getElementById('btn-view-close');
  const btnViewCloseFooter = document.getElementById('btn-view-close-footer');
  const btnOpenPendencia = document.getElementById('btn-open-pendencia');
  const btnEditRecord = document.getElementById('btn-edit-record');
  const modalEditRecord = document.getElementById('modal-edit-record');
  const editBqrLabel = document.getElementById('edit-bqr-label');
  const editRecordForm = document.getElementById('edit-record-form');
  const btnSaveEditRecord = document.getElementById('btn-save-edit-record');

  const modalPendencia = document.getElementById('modal-pendencia');
  const pendBqr = document.getElementById('pend-bqr');
  const pendTitle = document.getElementById('pend-title');
  const pendGroups = document.getElementById('pend-groups');
  const pendHint = document.getElementById('pend-hint');
  const pendComent = document.getElementById('pend-coment');
  const btnSavePendencia = document.getElementById('btn-save-pendencia');
  const PEND_HINT_DEFAULT = pendHint ? pendHint.textContent : '';
  const COLSPAN = 8;

  // Mesmos tipos/itens aceitos por /sqe/reclamacoes/pendencias/save (ver app/routes/sqe/reclamacoes/pendencias.py).
  const PENDENCIA_GROUPS = [
    {
      type: 'FALTA_EVIDENCIA', label: 'Falta Evidência', icon: 'bi-camera', help: 'Evidências que precisam ser reenviadas.',
      items: [
        { value: 'pecaok', label: 'Peça OK' }, { value: 'pecang', label: 'Peça NG' }, { value: 'lote', label: 'Lote' },
        { value: 'etiquetas', label: 'Etiqueta' }, { value: 'evidencias', label: 'Evidências' },
      ],
    },
    {
      type: 'INFO_INCORRETA', label: 'Informações Incoerentes/Erradas', icon: 'bi-pencil-square', help: 'Campos que o emissor precisa corrigir.',
      items: [
        { value: 'part_number', label: 'Part Number' }, { value: 'qtde', label: 'Quantidade' }, { value: 'lote', label: 'Lote' }, { value: 'lote_case', label: 'Case' },
        { value: 'origem', label: 'Origem' }, { value: 'descricao_problema', label: 'Descrição' },
        { value: 'diferenca_okng', label: 'DIF OK NG' }, { value: 'teste_aba_resultado', label: 'Teste e Resultado ABA' },
      ],
    },
  ];

  const EDIT_FIELDS = [
    { key: 'data', label: 'Data', type: 'date', group: 'Identificação' },
    { key: 'colaborador', label: 'Colaborador', type: 'text', group: 'Identificação' },
    { key: 'marca', label: 'Marca', type: 'text', group: 'Peça' },
    { key: 'modelo', label: 'Modelo', type: 'text', group: 'Peça' },
    { key: 'part_number', label: 'Part Number', type: 'text', group: 'Peça' },
    { key: 'part_name', label: 'Part Name', type: 'text', group: 'Peça' },
    { key: 'qtde', label: 'Qtde', type: 'number', group: 'Peça' },
    { key: 'lote', label: 'Lote', type: 'text', group: 'Rastreio' },
    { key: 'lote_case', label: 'Case', type: 'text', group: 'Rastreio' },
    { key: 'origem', label: 'Origem', type: 'text', group: 'Rastreio' },
    { key: 'predio', label: 'Prédio', type: 'text', group: 'Rastreio' },
    { key: 'grupo_falha', label: 'Grupo de falha', type: 'text', group: 'Falha' },
    { key: 'modo_falha', label: 'Modo de falha', type: 'text', group: 'Falha' },
    { key: 'local_problema', label: 'Local do problema', type: 'text', group: 'Falha' },
    { key: 'descricao_problema', label: 'Descrição do problema', type: 'textarea', group: 'Falha' },
    { key: 'diferenca_okng', label: 'Diferença OK/NG', type: 'text', group: 'Falha' },
    { key: 'impacto', label: 'Impacto', type: 'textarea', group: 'Falha' },
    { key: 'teste_aba', label: 'Teste ABA', type: 'text', group: 'ABA' },
    { key: 'resultado_aba', label: 'Resultado ABA', type: 'textarea', group: 'ABA' },
    { key: 'contencao', label: 'Contenção', type: 'textarea', group: 'Ação' },
    { key: 'reparo', label: 'Reparo', type: 'textarea', group: 'Ação' },
  ];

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

  function rowSourceTable(item){
    const fallback = state.tab === 'arquivo' ? 'id_ckd_arquivo' : 'id_ckd';
    return String((item && item.source_table) || fallback).trim().toLowerCase();
  }

  function isSubparteSource(sourceTable){
    const source = String(sourceTable || '').trim().toLowerCase();
    return source === 'id_subpartes' || source === 'id_subpartes_arquivo';
  }

  function canSelectRow(item){
    return state.tab === 'atual' && state.selectionMode && rowSourceTable(item) === 'id_ckd';
  }

  function showToast(kind, message){
    if (window.showToast) {
      window.showToast(kind, message);
      return;
    }
    console.warn(String(message || ''));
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
    const text = String(value || '').trim();
    if (!text) return '';
    const iso = /^(\d{4})-(\d{2})-(\d{2})/.exec(text);
    if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}`;
    const br = /^(\d{2}\/\d{2}\/\d{4})/.exec(text);
    return br ? br[1] : text;
  }

  function toDateInputValue(value){
    const text = String(value || '').trim();
    if (!text) return '';
    const brMatch = /^(\d{2})\/(\d{2})\/(\d{4})/.exec(text);
    if (brMatch) return `${brMatch[3]}-${brMatch[2]}-${brMatch[1]}`;
    const isoMatch = /^(\d{4})-(\d{2})-(\d{2})/.exec(text);
    if (isoMatch) return `${isoMatch[1]}-${isoMatch[2]}-${isoMatch[3]}`;
    return '';
  }

  function typeBadge(tipo){
    const normalized = String(tipo || '').toUpperCase();
    let badgeClass = 'badge-ghost';
    if (normalized === 'REPOSIÇÃO') badgeClass = 'badge-warning';
    else if (normalized === 'MELHORIA') badgeClass = 'badge-info';
    else if (normalized === 'SUB-PARTES') badgeClass = 'badge-secondary';
    else if (normalized === 'CANCELADO') badgeClass = 'badge-error';
    return `<span class="badge badge-sm ${badgeClass} rq-type">${escapeHtml(normalized || '-')}</span>`;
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
    fillSelect(inputTipo, safeFilters.tipos || [], 'Todos os tipos', state.filters.tipo);
    fillSelect(inputMarca, safeFilters.marcas || [], 'Todas as marcas', state.filters.marca);
    fillSelect(inputColaborador, safeFilters.colaboradores || [], 'Todos', state.filters.colaborador);
    fillSelect(inputStatus, safeFilters.statuses || [], 'Todos os status', state.filters.status);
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

  // Filtros do painel recolhível (Colaborador, De, Até).
  function activeSecondaryFilterCount(){
    let count = 0;
    if (state.filters.colaborador) count += 1;
    if (state.filters.dateFrom) count += 1;
    if (state.filters.dateTo) count += 1;
    return count;
  }

  function hasAnyFilter(){
    const f = state.filters;
    return !!(f.q || f.tipo || f.marca || f.status || f.colaborador || f.dateFrom || f.dateTo);
  }

  function setFiltersExpanded(open){
    if (filtersPanel) filtersPanel.classList.toggle('hidden', !open);
    if (btnToggleFilters) btnToggleFilters.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  function updateFiltersToggle(){
    const count = activeSecondaryFilterCount();
    if (filtersButtonLabel) {
      filtersButtonLabel.textContent = count > 0 ? `Mais filtros (${count})` : 'Mais filtros';
    }
    if (btnToggleFilters) btnToggleFilters.classList.toggle('btn-active', count > 0);
    if (btnClearFilters) btnClearFilters.classList.toggle('hidden', !hasAnyFilter());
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
    document.querySelectorAll('#sqe-registros-root thead th[data-sort]').forEach((header) => {
      const key = header.dataset.sort || '';
      const active = key === state.sortBy;
      header.setAttribute('aria-sort', active ? (state.sortDir === 'asc' ? 'ascending' : 'descending') : 'none');
      const icon = header.querySelector('.material-icons');
      if (icon) icon.textContent = active ? (state.sortDir === 'asc' ? 'arrow_upward' : 'arrow_downward') : 'unfold_more';
    });
    if (inputSort && inputSort.value !== state.sortBy) inputSort.value = state.sortBy;
  }

  function selectedPageIds(){
    return state.items
      .filter((item) => canSelectRow(item))
      .map((item) => Number(item.id || 0))
      .filter((id) => id > 0);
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
      btnArchiveMode.classList.toggle('btn-active', modeOn);
      btnArchiveMode.setAttribute('aria-pressed', String(modeOn));
      const label = btnArchiveMode.querySelector('span');
      if (label) label.textContent = modeOn ? (count ? `Arquivar ${count}` : 'Selecionando…') : 'Arquivar';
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

  function iconButton(cls, id, source, iconName, label, extra){
    return `<button type="button" class="btn btn-ghost btn-xs ${cls}" data-id="${id}" data-tab="${escapeHtml(state.tab)}" data-source="${escapeHtml(source)}" aria-label="${escapeHtml(label)}" title="${escapeHtml(label)}"><i class="bi ${iconName}${extra ? ` ${extra}` : ''}" aria-hidden="true"></i></button>`;
  }

  function rowActionButtons(item){
    const id = Number(item.id || 0);
    const source = rowSourceTable(item);
    const label = item.bqr || `ID ${id}`;
    const viewBtn = iconButton('btn-view', id, source, 'bi-eye', `Ver detalhes de ${label}`);
    const editBtn = state.isAdmin ? iconButton('btn-edit', id, source, 'bi-pencil', `Editar ${label}`) : '';
    const deleteBtn = iconButton('btn-delete', id, source, 'bi-trash3', `Excluir ${label}`, 'text-error');
    if (isSubparteSource(source) || state.tab === 'arquivo') return viewBtn + editBtn + deleteBtn;
    const archiveBtn = iconButton('btn-archive', id, source, 'bi-box-arrow-in-down', `Arquivar ${label}`, 'text-info');
    return viewBtn + editBtn + archiveBtn + deleteBtn;
  }

  function emptyRow(iconName, message, isError){
    return `<tr><td colspan="${COLSPAN}" class="rq-empty${isError ? ' is-error' : ''}"><i class="bi ${iconName}" aria-hidden="true"></i>${message}${isError ? '<div class="mt-2"><button type="button" class="btn btn-xs btn-outline" data-action="retry"><i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Tentar novamente</button></div>' : ''}</td></tr>`;
  }

  function renderRows(){
    if (!tbody) return;
    const modeOn = state.tab === 'atual' && state.selectionMode;
    if (!state.items.length) {
      tbody.innerHTML = emptyRow('bi-inbox', hasAnyFilter() ? 'Nenhum registro encontrado com estes filtros.' : 'Nenhum registro encontrado.', false);
      renderSelectionUi();
      return;
    }

    tbody.innerHTML = state.items.map((item) => {
      const id = Number(item.id || 0);
      const canSelect = canSelectRow(item);
      const selected = canSelect && state.selectedIds.has(id);
      const idAno = item.id_ano || '';
      const source = rowSourceTable(item);
      const canceled = String(item.status_registro || '').trim().toUpperCase() === 'CANCELADO';
      const selectCell = modeOn
        ? `<td class="rq-col-select">${canSelect
          ? `<input type="checkbox" class="checkbox checkbox-sm reg-row-select" data-id="${id}" data-source="${escapeHtml(source)}" ${selected ? 'checked' : ''} aria-label="Selecionar ${escapeHtml(item.bqr || `ID ${id}`)}" />`
          : '<span class="rq-sub" title="Somente IDs CKD da tabela Atual">—</span>'}</td>`
        : '';
      return `
        <tr class="${selected ? 'is-selected' : ''}${canceled ? ' is-muted' : ''}">
          ${selectCell}
          <td class="rq-col-num"><span class="rq-mono">${escapeHtml(id)}</span>${idAno ? `<span class="rq-sub" title="ID/Ano">${escapeHtml(idAno)}${item.ano ? `/${escapeHtml(String(item.ano).slice(-2))}` : ''}</span>` : ''}</td>
          <td>
            <button type="button" class="rq-link btn-view" data-id="${id}" data-tab="${escapeHtml(state.tab)}" data-source="${escapeHtml(source)}" title="Ver detalhes"><span class="rq-mono">${escapeHtml(item.bqr || '—')}</span></button>
            <span class="rq-sub">${typeBadge(item.tipo_id)}${canceled ? ' <span class="badge badge-sm badge-error rq-type">CANCELADO</span>' : ''}</span>
          </td>
          <td><span class="whitespace-nowrap">${escapeHtml(fmtDateBR(item.data || '') || '—')}</span><span class="rq-sub rq-clamp" title="${escapeHtml(item.colaborador || '')}">${escapeHtml(item.colaborador || '')}</span></td>
          <td><span class="rq-clamp" title="${escapeHtml(item.modelo || '')}">${escapeHtml(item.modelo || '—')}</span><span class="rq-sub">${escapeHtml(item.marca || '')}</span></td>
          <td><span class="rq-mono">${escapeHtml(item.part_number || '—')}</span><span class="rq-sub rq-clamp" title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || '')}</span></td>
          <td class="rq-col-num">${escapeHtml(item.qtde == null ? '' : item.qtde)}</td>
          <td><div class="rq-icons">${rowActionButtons(item)}</div></td>
        </tr>`;
    }).join('');

    renderSelectionUi();
  }

  function updatePagination(){
    const start = state.total ? ((state.page - 1) * state.perPage) + 1 : 0;
    const end = state.total ? Math.min(state.total, state.page * state.perPage) : 0;
    const pages = Math.max(1, Math.ceil(state.total / state.perPage));
    if (pageLabel) pageLabel.textContent = state.total ? `Mostrando ${start}–${end} de ${state.total.toLocaleString('pt-BR')}` : 'Nenhum registro na seleção';
    if (pageInfo) pageInfo.textContent = `Página ${state.page} de ${pages}`;
    if (btnPrev) btnPrev.disabled = state.page <= 1;
    if (btnNext) btnNext.disabled = state.page * state.perPage >= state.total;
  }

  async function refresh(){
    syncFilterStateFromInputs();
    const token = ++state.token;
    const url = buildQueryUrl(currentApiBase());
    updateFiltersToggle();
    if (tbody) {
      tbody.setAttribute('aria-busy', 'true');
      if (!state.items.length) tbody.innerHTML = `<tr><td colspan="${COLSPAN}" class="rq-empty"><span class="loading loading-spinner loading-sm"></span></td></tr>`;
    }
    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const isJson = (response.headers.get('Content-Type') || '').includes('application/json');
      const payload = isJson ? await response.json().catch(() => ({ ok: false })) : { ok: false, error: 'Sessão expirada ou resposta inesperada. Recarregue a página.' };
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
      if (token !== state.token) return;
      state.items = [];
      state.total = 0;
      if (tbody) tbody.innerHTML = emptyRow('bi-exclamation-triangle', escapeHtml(error.message || 'Erro ao carregar registros.'), true);
      renderToolbar();
      updatePagination();
    } finally {
      if (token === state.token && tbody) tbody.setAttribute('aria-busy', 'false');
    }
  }

  function switchTab(nextTab){
    if (state.tab === nextTab) return;
    state.tab = nextTab;
    state.page = 1;
    state.selectionMode = false;
    state.selectedIds.clear();
    state.lastDetailItem = null;
    [[tabAtual, 'atual'], [tabArquivo, 'arquivo']].forEach(([tab, key]) => {
      if (!tab) return;
      tab.classList.toggle('tab-active', nextTab === key);
      tab.setAttribute('aria-selected', String(nextTab === key));
    });
    state.items = [];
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
        resolve(false);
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

  async function requestDelete(id, sourceHint){
    const source = String(sourceHint || '').trim().toLowerCase() || rowSourceTable(state.items.find((entry) => Number(entry.id || 0) === Number(id || 0)));

    const message = state.tab === 'arquivo'
      ? `Excluir definitivamente o ID ${id} do Arquivo?\nAs pendências e evidências associadas também serão removidas.`
      : `Excluir o ID ${id} do Atual?\nAs pendências e evidências associadas também serão removidas.`;
    const confirmed = await openConfirm(message);
    if (!confirmed) return;

    const path = state.tab === 'arquivo'
      ? `/sqe/administrativo/registros/arquivo/${id}/delete`
      : `/sqe/administrativo/registros/${id}/delete`;
    const url = new URL(path, window.location.origin);
    if (source) url.searchParams.set('source', source);
    try {
      const response = await fetch(url.toString(), { method: 'POST', headers: { Accept: 'application/json' } });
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

  async function requestArchive(id, sourceHint){
    const source = String(sourceHint || '').trim().toLowerCase() || rowSourceTable(state.items.find((entry) => Number(entry.id || 0) === Number(id || 0)));
    if (source !== 'id_ckd') {
      showToast('warning', 'Somente IDs da tabela Atual (CKD) podem ser arquivados por esta ação.');
      return;
    }

    const confirmed = await openConfirm(`Arquivar o ID ${id}?\nO registro será movido do Atual para o Arquivo.`);
    if (!confirmed) return;
    try {
      const response = await fetch(`/sqe/administrativo/registros/${id}/archive`, { method: 'POST', headers: { Accept: 'application/json' } });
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
        ? `A exclusão limpa todos os registros da aba ${label} e remove as evidências e pendências associadas.`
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
        `sqe_registros_${state.tab}.xlsx`,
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
    const confirmed = await openConfirm(`Deletar a tabela ${label}?\nTodos os registros da aba ${label}, além das pendências e evidências associadas, serão removidos.`);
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

  async function fetchDetail(id, tab, source){
    const path = tab === 'arquivo'
      ? `/sqe/administrativo/registros/arquivo/${id}/detail`
      : `/sqe/administrativo/registros/${id}/detail`;
    const url = new URL(path, window.location.origin);
    if (source) url.searchParams.set('source', source);
    const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
    const payload = await response.json().catch(() => ({ ok: false }));
    if (!response.ok || !payload.ok) {
      throw new Error(payload.error || 'Falha ao carregar detalhes do ID.');
    }
    return payload.item || {};
  }

  async function openDetail(id, tab, source){
    try {
      const item = await fetchDetail(id, tab, source);
      showDetailModal(item, tab);
    } catch (error) {
      showToast('error', error.message || 'Erro ao abrir detalhes.');
    }
  }

  async function openEditFromRecord(id, tab, source){
    if (!state.isAdmin) return;
    try {
      const item = await fetchDetail(id, tab, source);
      openEditModal(item, tab);
    } catch (error) {
      showToast('error', error.message || 'Erro ao abrir edicao.');
    }
  }

  const DETAIL_GROUPS = [
    { title: 'Identificação', icon: 'bi-person-badge', keys: ['bqr', 'id_ano', 'ano', 'data', 'colaborador', 'status_registro'] },
    { title: 'Peça', icon: 'bi-gear', keys: ['marca', 'modelo', 'part_number', 'part_name', 'qtde'] },
    { title: 'Rastreio', icon: 'bi-truck', keys: ['lote', 'lote_case', 'origem', 'predio'] },
    { title: 'ABA', icon: 'bi-clipboard2-pulse', keys: ['teste_aba', 'resultado_aba'] },
    { title: 'Falha', icon: 'bi-exclamation-octagon', keys: ['grupo_falha', 'modo_falha', 'local_problema', 'descricao_problema', 'diferenca_okng', 'impacto', 'contencao', 'reparo'], wide: true },
  ];
  const DETAIL_LABELS = {
    bqr: 'BQR', id_ano: 'ID/Ano', ano: 'Ano', data: 'Data', colaborador: 'Colaborador', status_registro: 'Status',
    marca: 'Marca', modelo: 'Modelo', part_number: 'Part Number', part_name: 'Part Name', qtde: 'Qtde',
    lote: 'Lote', lote_case: 'Case', origem: 'Origem', predio: 'Prédio',
    grupo_falha: 'Grupo de falha', modo_falha: 'Modo de falha', local_problema: 'Local do problema',
    descricao_problema: 'Descrição do problema', diferenca_okng: 'Diferença OK/NG', impacto: 'Impacto',
    contencao: 'Contenção', reparo: 'Reparo', teste_aba: 'Teste ABA', resultado_aba: 'Resultado ABA',
  };
  const LONG_KEYS = new Set(['descricao_problema', 'diferenca_okng', 'impacto', 'contencao', 'reparo', 'resultado_aba', 'part_name']);

  function kv(key, label, value){
    if (value == null || String(value).trim() === '') return '';
    return `<div class="${LONG_KEYS.has(key) || String(value).length > 60 ? 'is-long' : ''}"><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`;
  }

  function section(title, iconName, innerHtml, wide){
    if (!innerHtml || !innerHtml.trim()) return '';
    return `<section class="rd-section${wide ? ' is-wide' : ''}"><h4><i class="bi ${iconName}" aria-hidden="true"></i>${escapeHtml(title)}</h4><dl class="rd-kv">${innerHtml}</dl></section>`;
  }

  function titleFromItem(item){
    return String(item.bqr || '').trim() || `ID ${item.id || ''}`;
  }

  function showDetailModal(item, originTab){
    state.lastDetailItem = item || null;
    state.lastDetailTab = originTab || state.tab;
    const safeItem = item || {};
    if (viewTitle) viewTitle.textContent = titleFromItem(safeItem);
    if (viewSubtitle) {
      viewSubtitle.textContent = String(safeItem.titulo_concatenado || '').trim()
        || [safeItem.part_number, safeItem.part_name].filter(Boolean).join(' · ');
    }
    if (viewChips) {
      const status = String(safeItem.status_registro || '').toUpperCase();
      viewChips.innerHTML = [
        typeBadge(safeItem.tipo_id),
        status ? `<span class="badge badge-sm ${status === 'CANCELADO' ? 'badge-error' : 'badge-ghost'} rq-type">${escapeHtml(status)}</span>` : '',
        `<span class="badge badge-sm badge-outline rq-type">${escapeHtml(originTab === 'arquivo' ? 'Arquivo' : 'Atual')}</span>`,
        safeItem.data ? `<span class="rq-chip"><i class="bi bi-calendar3" aria-hidden="true"></i>${escapeHtml(fmtDateBR(safeItem.data))}</span>` : '',
      ].join('');
    }

    const consumed = new Set(['id', 'titulo_concatenado', 'tipo_id', 'source_table']);
    DETAIL_GROUPS.forEach((group) => group.keys.forEach((key) => consumed.add(key)));
    const sections = DETAIL_GROUPS.map((group) => section(
      group.title,
      group.icon,
      group.keys.map((key) => kv(key, DETAIL_LABELS[key] || key, key === 'data' ? fmtDateBR(safeItem[key]) : safeItem[key])).join(''),
      group.wide,
    ));
    const extras = Object.keys(safeItem).filter((key) => !consumed.has(key) && String(safeItem[key] == null ? '' : safeItem[key]).trim());
    if (extras.length) {
      sections.push(section('Demais informações', 'bi-info-circle', extras.map((key) => kv(key, key.replace(/_/g, ' '), safeItem[key])).join(''), true));
    }

    if (viewContent) viewContent.innerHTML = `<div class="rd-sections">${sections.join('')}</div>`;
    if (btnOpenPendencia) btnOpenPendencia.classList.toggle('hidden', originTab === 'arquivo');
    if (btnEditRecord) {
      btnEditRecord.classList.toggle('hidden', !state.isAdmin);
      btnEditRecord.disabled = !state.isAdmin || !item || !item.id;
    }
    if (modalView && modalView.showModal && !modalView.open) modalView.showModal();
    const scroller = document.getElementById('view-scroll');
    if (scroller) scroller.scrollTop = 0;
  }

  function editInputHtml(field, value){
    const id = `edit-field-${field.key}`;
    const commonAttrs = `id="${id}" name="${escapeHtml(field.key)}" data-edit-key="${escapeHtml(field.key)}"`;
    if (field.type === 'textarea') {
      return `
        <label class="is-long">${escapeHtml(field.label)}
          <textarea ${commonAttrs} class="textarea textarea-bordered textarea-sm" rows="3">${escapeHtml(value || '')}</textarea>
        </label>`;
    }
    const inputValue = field.type === 'date' ? toDateInputValue(value) : String(value == null ? '' : value);
    return `
      <label>${escapeHtml(field.label)}
        <input ${commonAttrs} type="${field.type === 'number' ? 'number' : field.type === 'date' ? 'date' : 'text'}" class="input input-bordered input-sm" value="${escapeHtml(inputValue)}" />
      </label>`;
  }

  function openEditModal(item, tab){
    if (!state.isAdmin || !modalEditRecord || !modalEditRecord.showModal || !editRecordForm) return;
    state.editItem = item || null;
    state.editTab = tab || state.tab;
    if (editBqrLabel) editBqrLabel.textContent = item?.bqr || '';
    const groups = [];
    EDIT_FIELDS.forEach((field) => {
      let group = groups.find((entry) => entry.name === field.group);
      if (!group) { group = { name: field.group, fields: [] }; groups.push(group); }
      group.fields.push(field);
    });
    editRecordForm.innerHTML = groups.map((group) => `
      <fieldset><legend>${escapeHtml(group.name)}</legend>
        ${group.fields.map((field) => editInputHtml(field, item ? item[field.key] : '')).join('')}
      </fieldset>`).join('');
    modalEditRecord.showModal();
  }

  function collectEditPayload(){
    const fields = {};
    if (!editRecordForm) return fields;
    editRecordForm.querySelectorAll('[data-edit-key]').forEach((input) => {
      const key = input.dataset.editKey || '';
      if (!key) return;
      fields[key] = input.value;
    });
    return fields;
  }

  async function saveEditRecord(){
    if (!state.isAdmin || !state.editItem) return;
    const id = Number(state.editItem.id || 0);
    if (!id) {
      showToast('warning', 'ID invalido para edicao.');
      return;
    }
    const tab = state.editTab || state.tab;
    const source = rowSourceTable(state.editItem);
    const path = tab === 'arquivo'
      ? `/sqe/administrativo/registros/arquivo/${id}/update`
      : `/sqe/administrativo/registros/${id}/update`;
    const url = new URL(path, window.location.origin);
    if (source) url.searchParams.set('source', source);

    if (btnSaveEditRecord) btnSaveEditRecord.disabled = true;
    try {
      const response = await fetch(url.toString(), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ fields: collectEditPayload() }),
      });
      const payload = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao salvar edicao.');
      }
      if (modalEditRecord) modalEditRecord.close();
      if (modalView && modalView.open) modalView.close();
      const total = payload.updated && Number(payload.updated.total || 0);
      showToast('success', `BQR ${payload.bqr || ''} atualizado${total ? ` em ${total} ocorrencia(s)` : ''}.`);
      refresh();
    } catch (error) {
      showToast('error', error.message || 'Erro ao salvar edicao.');
    } finally {
      if (btnSaveEditRecord) btnSaveEditRecord.disabled = false;
    }
  }

  function closeDetailModal(){
    if (modalView && modalView.open) modalView.close();
  }

  async function loadPendencia(bqr){
    if (!pendGetUrl || !bqr) return null;
    const url = new URL(pendGetUrl, window.location.origin);
    url.searchParams.set('bqr', bqr);
    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json().catch(() => ({ ok: false }));
      if (!response.ok || !payload.ok) return null;
      return payload.item || null;
    } catch (_) {
      return null;
    }
  }

  async function savePendencia(payload){
    const response = await fetch(pendSaveUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(payload),
    });
    const result = await response.json().catch(() => ({ ok: false }));
    if (!response.ok || !result.ok) {
      throw new Error(result.error || 'Falha ao salvar pendência.');
    }
  }

  function isSubparteTipo(tipo){
    return String(tipo || '').trim().toUpperCase().includes('SUB');
  }

  // Sub-partes: sem Etiqueta e "Evidências" vira "Foto Subparte" (mesma regra da tela de Pendências).
  function pendGroupsFor(item){
    if (!isSubparteTipo(item && item.tipo_id) && !isSubparteSource(rowSourceTable(item))) return PENDENCIA_GROUPS;
    return PENDENCIA_GROUPS.map((group) => group.type !== 'FALTA_EVIDENCIA' ? group : {
      ...group,
      items: group.items.filter((entry) => entry.value !== 'etiquetas')
        .map((entry) => entry.value === 'evidencias' ? { ...entry, label: 'Foto Subparte' } : entry),
    });
  }

  function renderPendGroups(groups){
    if (!pendGroups) return;
    pendGroups.innerHTML = groups.map((group) => `
      <section class="rq-group" data-group-type="${escapeHtml(group.type)}">
        <label class="rq-group-head">
          <input type="checkbox" class="checkbox checkbox-sm checkbox-warning js-pend-type" value="${escapeHtml(group.type)}" />
          <span class="min-w-0"><strong><i class="bi ${group.icon}" aria-hidden="true"></i> ${escapeHtml(group.label)}</strong><small>${escapeHtml(group.help)}</small></span>
          <span class="badge badge-sm badge-ghost rq-group-count js-pend-count">0</span>
        </label>
        <div class="rq-items" role="group" aria-label="${escapeHtml(group.label)}">
          ${group.items.map((entry) => `<label class="rq-item"><input type="checkbox" class="js-pend-item" value="${escapeHtml(entry.value)}" /><span><i class="bi bi-check-lg" aria-hidden="true"></i>${escapeHtml(entry.label)}</span></label>`).join('')}
        </div>
      </section>`).join('');
  }

  function collectPendEntries(){
    const entries = [];
    if (!pendGroups) return entries;
    pendGroups.querySelectorAll('[data-group-type]').forEach((section) => {
      const typeCheckbox = section.querySelector('.js-pend-type');
      if (!typeCheckbox || !typeCheckbox.checked) return;
      entries.push({
        tipo_pendencia: typeCheckbox.value,
        itens_pendencia: Array.from(section.querySelectorAll('.js-pend-item:checked')).map((input) => input.value),
      });
    });
    return entries;
  }

  function syncPendGroups(){
    if (!pendGroups) return;
    pendGroups.querySelectorAll('[data-group-type]').forEach((section) => {
      const typeCheckbox = section.querySelector('.js-pend-type');
      if (!typeCheckbox.checked) section.querySelectorAll('.js-pend-item').forEach((input) => { input.checked = false; });
      const count = typeCheckbox.checked ? section.querySelectorAll('.js-pend-item:checked').length : 0;
      section.classList.toggle('is-active', typeCheckbox.checked);
      const counter = section.querySelector('.js-pend-count');
      if (counter) {
        counter.textContent = `${count} selecionado(s)`;
        counter.classList.toggle('badge-warning', count > 0);
        counter.classList.toggle('badge-ghost', count === 0);
      }
    });
    const missing = collectPendEntries().some((entry) => !entry.itens_pendencia.length);
    if (pendHint) {
      pendHint.textContent = missing ? 'Selecione ao menos um item em cada tipo marcado.' : PEND_HINT_DEFAULT;
      pendHint.classList.toggle('is-warning', missing);
    }
  }

  function applyPendEntries(entries){
    (Array.isArray(entries) ? entries : []).forEach((entry) => {
      const section = pendGroups && pendGroups.querySelector(`[data-group-type="${CSS.escape(String(entry.tipo_pendencia || ''))}"]`);
      if (!section) return;
      section.querySelector('.js-pend-type').checked = true;
      const items = new Set((entry.itens_pendencia || []).map(String));
      section.querySelectorAll('.js-pend-item').forEach((input) => { input.checked = items.has(input.value); });
    });
    syncPendGroups();
  }

  function setPendStatus(value){
    const target = String(value || '').toUpperCase() === 'FECHADA' ? 'FECHADA' : 'ABERTA';
    document.querySelectorAll('input[name="pend-status"]').forEach((radio) => { radio.checked = radio.value === target; });
  }

  if (pendGroups) {
    pendGroups.addEventListener('change', (event) => {
      const item = event.target.closest('.js-pend-item');
      if (item && item.checked) {
        const typeCheckbox = item.closest('[data-group-type]').querySelector('.js-pend-type');
        if (typeCheckbox) typeCheckbox.checked = true;
      }
      syncPendGroups();
    });
  }

  if (btnOpenPendencia) {
    btnOpenPendencia.addEventListener('click', async () => {
      if (!state.lastDetailItem) return;
      const bqr = state.lastDetailItem.bqr || '';
      if (pendBqr) pendBqr.value = bqr;
      if (pendTitle) pendTitle.textContent = bqr || '—';
      renderPendGroups(pendGroupsFor(state.lastDetailItem));
      if (pendComent) pendComent.value = '';
      setPendStatus('ABERTA');
      btnOpenPendencia.disabled = true;
      const existing = await loadPendencia(bqr);
      btnOpenPendencia.disabled = false;
      if (existing) {
        applyPendEntries(existing.pendencias || []);
        if (pendComent) pendComent.value = existing.comentario || '';
        if (existing.status) setPendStatus(existing.status);
      } else {
        syncPendGroups();
      }
      if (modalPendencia && modalPendencia.showModal) modalPendencia.showModal();
    });
  }

  if (btnSavePendencia) {
    btnSavePendencia.addEventListener('click', async () => {
      const pendencias = collectPendEntries();
      if (!pendencias.length) {
        showToast('warning', 'Selecione ao menos um tipo de pendência.');
        return;
      }
      if (pendencias.some((entry) => !entry.itens_pendencia.length)) {
        showToast('warning', 'Selecione ao menos um item para cada tipo de pendência marcado.');
        return;
      }
      const checked = document.querySelector('input[name="pend-status"]:checked');
      const payload = {
        bqr: pendBqr ? pendBqr.value : '',
        pendencias,
        comentario: pendComent ? pendComent.value : '',
        colaborador: username,
        status: checked ? checked.value : 'ABERTA',
      };
      btnSavePendencia.disabled = true;
      try {
        await savePendencia(payload);
        showToast('success', `Pendência do ${payload.bqr} salva.`);
        if (modalPendencia && modalPendencia.close) modalPendencia.close();
      } catch (error) {
        showToast('error', error.message || 'Erro ao salvar pendência.');
      } finally {
        btnSavePendencia.disabled = false;
      }
    });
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

    if (inputSort) {
      inputSort.addEventListener('change', () => {
        state.sortBy = inputSort.value || 'id';
        state.sortDir = state.sortBy === 'id' ? 'desc' : 'asc';
        state.page = 1;
        updateSortIcons();
        refresh();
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
    if (btnEditRecord) {
      btnEditRecord.addEventListener('click', () => {
        if (!state.lastDetailItem) return;
        openEditModal(state.lastDetailItem, state.lastDetailTab || state.tab);
      });
    }
    if (btnSaveEditRecord) btnSaveEditRecord.addEventListener('click', saveEditRecord);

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
        const source = String(checkbox.dataset.source || '').trim().toLowerCase();
        if (source !== 'id_ckd') return;
        if (!id) return;
        if (checkbox.checked) state.selectedIds.add(id);
        else state.selectedIds.delete(id);
        const row = checkbox.closest('tr');
        if (row) row.classList.toggle('is-selected', checkbox.checked);
        renderToolbar();
      });

      tbody.addEventListener('click', (event) => {
        if (event.target.closest('[data-action="retry"]')) {
          refresh();
          return;
        }
        const viewBtn = event.target.closest('.btn-view');
        if (viewBtn) {
          openDetail(Number(viewBtn.dataset.id || 0), viewBtn.dataset.tab || state.tab, viewBtn.dataset.source || '');
          return;
        }
        const editBtn = event.target.closest('.btn-edit');
        if (editBtn) {
          openEditFromRecord(Number(editBtn.dataset.id || 0), editBtn.dataset.tab || state.tab, editBtn.dataset.source || '');
          return;
        }
        const archiveBtn = event.target.closest('.btn-archive');
        if (archiveBtn) {
          requestArchive(Number(archiveBtn.dataset.id || 0), archiveBtn.dataset.source || '');
          return;
        }
        const deleteBtn = event.target.closest('.btn-delete');
        if (deleteBtn) {
          requestDelete(Number(deleteBtn.dataset.id || 0), deleteBtn.dataset.source || '');
        }
      });
    }

    document.querySelectorAll('#sqe-registros-root thead th[data-sort]').forEach((header) => {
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
