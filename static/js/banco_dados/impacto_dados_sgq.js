document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('impacto-sgq-root');
  if (!root) return;

  const sourceKeys = ['body', 'fa', 'fai', 'paint', 'pdi'];
  const state = {
    schema: null,
    activeView: 'upload',
    activeSource: 'body',
    sources: Object.fromEntries(sourceKeys.map((key) => [key, {
      items: [], columns: [], total: 0, page: 1, pages: 1,
      perPage: 25, loaded: false, loadId: 0, query: '',
      sortBy: 'rowid', sortDir: 'desc',
      filters: { date_start: '', date_end: '', modelo: '', barreira: '', criticidade: '' },
    }])),
    master: {
      items: [], columns: [], editable: [], total: 0, page: 1, pages: 1,
      perPage: 25, query: '', filters: {}, loaded: false,
      sortBy: 'rowid', sortDir: 'desc',
      evaluationSummary: { total: 0, evaluated: 0, treated: 0 },
    },
    parts: {
      items: [], total: 0, page: 1, pages: 1, perPage: 24,
      version: '', query: '', loadId: 0,
    },
    bqrs: {
      items: [], total: 0, query: '', loadId: 0, manual: false, limit: 0,
    },
    bqrManual: false,
    activeUploadSource: '',
    editRow: null,
  };

  const els = {
    feedback: document.getElementById('impacto-feedback'),
    uploadTab: document.getElementById('impacto-tab-upload'),
    masterTab: document.getElementById('impacto-tab-master'),
    uploadPanel: document.getElementById('impacto-panel-upload'),
    masterPanel: document.getElementById('impacto-panel-master'),
    masterSearch: document.getElementById('impacto-master-search'),
    masterDate: document.getElementById('impacto-master-date'),
    masterFilterToggle: document.getElementById('impacto-master-filter-toggle'),
    masterFilterPanel: document.getElementById('impacto-master-filter-panel'),
    masterFilterCount: document.getElementById('impacto-master-filter-count'),
    masterFilterClear: document.getElementById('impacto-master-filter-clear'),
    masterRefresh: document.getElementById('impacto-master-refresh'),
    masterTable: document.getElementById('impacto-master-table'),
    masterPageMeta: document.getElementById('impacto-master-page-meta'),
    masterEvaluatedRing: document.getElementById('impacto-master-evaluated-ring'),
    masterEvaluatedPercent: document.getElementById('impacto-master-evaluated-percent'),
    masterEvaluatedMeta: document.getElementById('impacto-master-evaluated-meta'),
    masterGeneralRing: document.getElementById('impacto-master-general-ring'),
    masterGeneralPercent: document.getElementById('impacto-master-general-percent'),
    masterGeneralMeta: document.getElementById('impacto-master-general-meta'),
    masterTreatedMeta: document.getElementById('impacto-master-treated-meta'),
    masterPrev: document.getElementById('impacto-master-prev'),
    masterPages: document.getElementById('impacto-master-pages'),
    masterNext: document.getElementById('impacto-master-next'),
    masterFilters: Array.from(root.querySelectorAll('[data-master-filter]')),
    uploadModal: document.getElementById('impacto-upload-modal'),
    uploadTitle: document.getElementById('impacto-upload-title'),
    uploadSubtitle: document.getElementById('impacto-upload-subtitle'),
    uploadFile: document.getElementById('impacto-upload-file'),
    uploadFileName: document.getElementById('impacto-upload-file-name'),
    uploadSubmit: document.getElementById('impacto-upload-submit'),
    uploadProgress: document.getElementById('impacto-upload-progress'),
    uploadProgressLabel: document.getElementById('impacto-upload-progress-label'),
    uploadProgressValue: document.getElementById('impacto-upload-progress-value'),
    uploadProgressBar: document.getElementById('impacto-upload-progress-bar'),
    editModal: document.getElementById('impacto-master-edit-modal'),
    editTitle: document.getElementById('impacto-master-edit-title'),
    editForm: document.getElementById('impacto-master-edit-form'),
    editSave: document.getElementById('impacto-master-edit-save'),
    editPartValue: document.getElementById('impacto-master-part-value'),
    editPartNameValue: document.getElementById('impacto-master-part-name-value'),
    editPartVersionHint: document.getElementById('impacto-master-part-version-hint'),
    editPartOpen: document.getElementById('impacto-master-part-open'),
    editDisposition: document.getElementById('impacto-master-disposition'),
    editImprovementFields: document.getElementById('impacto-master-improvement-fields'),
    editOwnerFields: document.getElementById('impacto-master-owner-fields'),
    editResponsibleBuilding: document.getElementById('impacto-master-responsible-building'),
    editBqrValue: document.getElementById('impacto-master-bqr-value'),
    editBqrOpen: document.getElementById('impacto-master-bqr-open'),
    editBqrManual: document.getElementById('impacto-master-bqr-manual'),
    editBqrHint: document.getElementById('impacto-master-bqr-hint'),
    bqrsTitle: document.getElementById('impacto-bqr-selector-title'),
    partsModal: document.getElementById('impacto-part-selector-modal'),
    partsContext: document.getElementById('impacto-part-selector-context'),
    partsVersion: document.getElementById('impacto-part-version'),
    partsSearch: document.getElementById('impacto-part-search'),
    partsResults: document.getElementById('impacto-part-results'),
    partsPageMeta: document.getElementById('impacto-part-page-meta'),
    partsPrev: document.getElementById('impacto-part-prev'),
    partsNext: document.getElementById('impacto-part-next'),
    bqrsModal: document.getElementById('impacto-bqr-selector-modal'),
    bqrsContext: document.getElementById('impacto-bqr-selector-context'),
    bqrsSearch: document.getElementById('impacto-bqr-search'),
    bqrsResults: document.getElementById('impacto-bqr-results'),
    bqrsResultsMeta: document.getElementById('impacto-bqr-results-meta'),
  };

  function escapeHtml(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatNumber(value) {
    return new Intl.NumberFormat('pt-BR').format(Number(value || 0));
  }

  function normalizeToken(value) {
    return String(value ?? '')
      .trim()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLocaleLowerCase('pt-BR');
  }

  function improvementStatusTone(value) {
    const status = normalizeToken(value);
    const tones = {
      concluido: {
        row: 'impacto-master-row impacto-row-concluido bg-emerald-50/90 hover:bg-emerald-100/90',
        badge: 'border-emerald-300 bg-emerald-100 text-emerald-800',
      },
      improcedente: {
        row: 'impacto-master-row impacto-row-improcedente bg-orange-50/90 hover:bg-orange-100/90',
        badge: 'border-orange-300 bg-orange-100 text-orange-800',
      },
      'problema processo': {
        row: 'impacto-master-row impacto-row-processo bg-yellow-50/90 hover:bg-yellow-100/90',
        badge: 'border-yellow-300 bg-yellow-100 text-yellow-800',
      },
      'sem tratativa': {
        row: 'impacto-master-row impacto-row-sem-tratativa bg-gray-100/90 hover:bg-gray-200/90',
        badge: 'border-gray-300 bg-gray-200 text-gray-700',
      },
      'validacao bp': {
        row: 'impacto-master-row impacto-row-validacao bg-blue-50/90 hover:bg-blue-100/90',
        badge: 'border-blue-300 bg-blue-100 text-blue-800',
      },
      'liberacao c/ criterio': {
        row: 'impacto-master-row impacto-row-liberacao-qa bg-cyan-50/90 hover:bg-cyan-100/90',
        badge: 'border-cyan-300 bg-cyan-100 text-cyan-800',
      },
    };
    return tones[status] || {
      row: 'impacto-master-row impacto-row-nao-avaliado bg-white hover:bg-base-200/60',
      badge: 'border-base-300 bg-base-100 text-base-content/70',
    };
  }

  function masterColumnClass(column) {
    const classes = {
      Origem: 'min-w-24',
      Data: 'min-w-36 whitespace-nowrap',
      Turno: 'min-w-28 whitespace-nowrap',
      Inspetor: 'min-w-44',
      Barreira: 'min-w-24',
      Barcode: 'min-w-28 whitespace-nowrap',
      Modelo: 'min-w-36',
      'Peça': 'min-w-44',
      Problema: 'min-w-48',
      'Posição': 'min-w-24',
      'Estação': 'min-w-24',
      Criticidade: 'min-w-24',
      Status: 'min-w-28',
      'Versão': 'min-w-24',
      'Part Number': 'min-w-36 whitespace-nowrap',
      'Part Name': 'min-w-56',
      BQR: 'min-w-40',
      'Status Melhoria': 'min-w-40',
      BP: 'min-w-32',
    };
    return classes[column] || 'min-w-28';
  }

  function renderCellValue(column, value) {
    const text = String(value ?? '').trim();
    if (column === 'Status Melhoria' && text) {
      const tone = improvementStatusTone(text);
      return `<span class="inline-flex rounded-md border px-2 py-1 text-[0.7rem] font-bold leading-none ${tone.badge}">${escapeHtml(text)}</span>`;
    }
    if (column !== 'Turno' || !text) return escapeHtml(value ?? '');

    const tone = {
      '1o Turno': 'badge-success',
      '2o Turno': 'badge-info',
      '3o Turno': 'badge-error',
    }[text] || 'badge-ghost';

    return `<span class="badge badge-sm ${tone} whitespace-nowrap font-semibold">${escapeHtml(text)}</span>`;
  }

  function actionUrl(template, token, value) {
    return String(template || '').replace(token, encodeURIComponent(String(value || '')));
  }

  function notify(kind, message) {
    if (typeof window.showToast === 'function') {
      window.showToast(kind, message);
      return;
    }
    window.alert(message);
  }

  function setFeedback(kind, message) {
    if (!els.feedback) return;
    if (!message) {
      els.feedback.className = 'hidden alert';
      els.feedback.textContent = '';
      return;
    }
    const tone = kind === 'error' ? 'alert-error' : kind === 'success' ? 'alert-success' : 'alert-info';
    els.feedback.className = `alert ${tone}`;
    els.feedback.textContent = message;
  }

  async function requestJson(url, options = {}) {
    const headers = { Accept: 'application/json', ...(options.headers || {}) };
    if (!(options.body instanceof FormData) && options.body != null) {
      headers['Content-Type'] = 'application/json';
    }
    const response = await fetch(url, { credentials: 'same-origin', ...options, headers });
    const payload = await response.json().catch(() => null);
    if (!response.ok || !payload || payload.ok === false) {
      throw new Error(payload?.error || `Falha na operação (${response.status}).`);
    }
    return payload;
  }

  function updateCounts(counts) {
    Object.entries(counts || {}).forEach(([key, value]) => {
      const target = root.querySelector(`[data-impacto-count="${CSS.escape(key)}"]`);
      if (target) target.textContent = formatNumber(value);
    });
  }

  async function loadSchema() {
    const payload = await requestJson(root.dataset.schemaUrl);
    state.schema = payload;
    updateCounts(payload.counts);
  }

  function setView(view) {
    state.activeView = view === 'master' ? 'master' : 'upload';
    const masterActive = state.activeView === 'master';
    els.uploadTab?.classList.toggle('btn-active', !masterActive);
    els.masterTab?.classList.toggle('btn-active', masterActive);
    els.uploadTab?.setAttribute('aria-selected', masterActive ? 'false' : 'true');
    els.masterTab?.setAttribute('aria-selected', masterActive ? 'true' : 'false');
    els.uploadPanel?.classList.toggle('hidden', masterActive);
    els.masterPanel?.classList.toggle('hidden', !masterActive);
    if (masterActive) loadMasterRows();
  }

  function setSource(sourceKey, loadRows = true) {
    if (!sourceKeys.includes(sourceKey)) return;
    state.activeSource = sourceKey;
    root.querySelectorAll('[data-impacto-source]').forEach((button) => {
      const active = button.dataset.impactoSource === sourceKey;
      button.classList.toggle('tab-active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    root.querySelectorAll('[data-impacto-source-panel]').forEach((panel) => {
      panel.classList.toggle('hidden', panel.dataset.impactoSourcePanel !== sourceKey);
    });
    if (loadRows && !state.sources[sourceKey].loaded) loadSourceRows(sourceKey);
  }

  function loadingTable(message = 'Carregando dados...') {
    return `
      <div class="grid min-h-64 place-items-center text-sm text-base-content/60">
        <div class="text-center"><span class="loading loading-spinner loading-sm"></span><p class="mt-2">${escapeHtml(message)}</p></div>
      </div>
    `;
  }

  function renderDataTable(container, columns, items, options = {}) {
    if (!container) return;
    const showEdit = !!options.showEdit;
    const compact = !!options.compact;
    const stickyLead = !!options.stickyLead;
    const rowTone = typeof options.rowTone === 'function' ? options.rowTone : null;
    const columnClass = typeof options.columnClass === 'function' ? options.columnClass : null;
    const editableSet = new Set(options.editable || []);
    const sortTableKey = String(options.sortTableKey || '');
    const sortBy = String(options.sortBy || 'rowid');
    const sortDir = String(options.sortDir || 'desc');
    const isDateColumn = (column) => ['data', 'userdata'].includes(
      normalizeToken(column).replace(/[^a-z0-9]/g, ''),
    );
    const sortControl = (label, key) => {
      const active = sortBy === key;
      const icon = active ? (sortDir === 'asc' ? 'arrow_upward' : 'arrow_downward') : 'unfold_more';
      const direction = active ? (sortDir === 'asc' ? 'crescente' : 'decrescente') : 'não ordenado';
      return `
        <button
          type="button"
          class="group inline-flex w-full items-center gap-1.5 whitespace-nowrap text-left font-semibold transition hover:text-primary focus:outline-none focus-visible:text-primary"
          data-impacto-sort-table="${escapeHtml(sortTableKey)}"
          data-impacto-sort-key="${escapeHtml(key)}"
          title="Ordenar ${escapeHtml(label)} em ordem ${active && sortDir === 'asc' ? 'decrescente' : 'crescente'}"
          aria-label="${escapeHtml(label)}: ${direction}. Clique para alternar a ordenação."
        >
          <span>${escapeHtml(label)}</span>
          <span class="material-icons text-[1rem] ${active ? 'text-primary' : 'text-base-content/35 group-hover:text-primary'}" aria-hidden="true">${icon}</span>
        </button>
      `;
    };
    if (!items.length) {
      container.innerHTML = '<div class="grid min-h-64 place-items-center px-4 text-center text-sm text-base-content/60">Nenhum registro encontrado.</div>';
      return;
    }

    container.innerHTML = `
      <table class="table ${compact ? 'table-xs' : 'table-sm'} ${rowTone ? '' : 'table-zebra'} w-full">
        <thead class="sticky top-0 z-10 bg-base-200">
          <tr>
            ${showEdit ? `<th class="w-14 min-w-14 ${stickyLead ? 'sticky left-0 z-30 bg-base-200' : ''}">Ação</th>` : ''}
            <th class="w-24 min-w-24 whitespace-nowrap ${(compact || stickyLead) ? `sticky ${stickyLead ? 'left-14' : 'left-0'} z-20 bg-base-200` : ''}" aria-sort="${sortBy === 'rowid' ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}">${sortControl('ROWID', 'rowid')}</th>
            ${columns.map((column) => {
              const dateColumn = isDateColumn(column);
              const ariaSort = dateColumn ? ` aria-sort="${sortBy === 'data' ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none'}"` : '';
              return `<th class="whitespace-nowrap ${columnClass ? columnClass(column) : ''} ${editableSet.has(column) ? 'bg-primary/10 text-primary' : ''}"${ariaSort}>${dateColumn ? sortControl(column, 'data') : escapeHtml(column)}</th>`;
            }).join('')}
          </tr>
        </thead>
        <tbody>
          ${items.map((item) => `
            <tr class="border-b border-base-300/70 transition-colors ${rowTone ? rowTone(item) : ''}">
              ${showEdit ? `
                <td class="${stickyLead ? 'sticky left-0 z-[6] bg-inherit' : ''}">
                  <button type="button" class="btn btn-xs btn-outline btn-square" data-edit-master="${Number(item._row_id || 0)}" title="Editar campos complementares" aria-label="Editar campos complementares">
                    <span class="material-icons text-base">edit</span>
                  </button>
                </td>
              ` : ''}
              <td class="font-mono text-xs ${(compact || stickyLead) ? `sticky ${stickyLead ? 'left-14' : 'left-0'} z-[5] bg-inherit` : ''}">${Number(item._row_id || 0)}</td>
              ${columns.map((column) => `
                <td
                  class="${compact ? 'max-w-64 truncate whitespace-nowrap' : 'whitespace-normal break-words align-middle leading-5'} ${columnClass ? columnClass(column) : ''} ${editableSet.has(column) ? `${rowTone ? '' : 'bg-primary/5'} font-medium` : ''}"
                  ${compact ? `title="${escapeHtml(item[column] ?? '')}"` : ''}
                >
                  ${renderCellValue(column, item[column])}
                </td>
              `).join('')}
            </tr>
          `).join('')}
        </tbody>
      </table>
    `;
  }

  function paginationWindow(current, total, radius = 2) {
    const pages = [];
    const page = Math.max(1, Math.min(Number(current || 1), Number(total || 1)));
    const totalPages = Math.max(1, Number(total || 1));
    const add = (value) => {
      if (!pages.includes(value)) pages.push(value);
    };

    add(1);
    for (let i = page - radius; i <= page + radius; i += 1) {
      if (i > 1 && i < totalPages) add(i);
    }
    add(totalPages);
    pages.sort((a, b) => a - b);

    const result = [];
    pages.forEach((value, index) => {
      const previous = pages[index - 1];
      if (previous && value - previous > 1) result.push('ellipsis');
      result.push(value);
    });
    return result;
  }

  function renderPageButtons(container, current, total, dataAttr) {
    if (!container) return;
    const totalPages = Math.max(1, Number(total || 1));
    if (totalPages <= 1) {
      container.innerHTML = '';
      return;
    }
    const page = Math.max(1, Math.min(Number(current || 1), totalPages));
    container.innerHTML = paginationWindow(page, totalPages)
      .map((value) => {
        if (value === 'ellipsis') {
          return '<button type="button" class="btn btn-sm btn-outline join-item btn-disabled" tabindex="-1" aria-hidden="true">...</button>';
        }
        const active = Number(value) === page;
        return `
          <button
            type="button"
            class="btn btn-sm join-item ${active ? 'btn-primary' : 'btn-outline'}"
            ${dataAttr}="${Number(value)}"
            aria-current="${active ? 'page' : 'false'}"
          >${Number(value)}</button>
        `;
      })
      .join('');
  }

  function renderSource(sourceKey) {
    const sourceState = state.sources[sourceKey];
    const container = root.querySelector(`[data-source-preview="${CSS.escape(sourceKey)}"]`);
    const meta = root.querySelector(`[data-source-page-meta="${CSS.escape(sourceKey)}"]`);
    const prev = root.querySelector(`[data-source-prev="${CSS.escape(sourceKey)}"]`);
    const pages = root.querySelector(`[data-source-pages="${CSS.escape(sourceKey)}"]`);
    const next = root.querySelector(`[data-source-next="${CSS.escape(sourceKey)}"]`);
    renderDataTable(container, sourceState.columns, sourceState.items, {
      compact: true,
      sortTableKey: `source:${sourceKey}`,
      sortBy: sourceState.sortBy,
      sortDir: sourceState.sortDir,
    });
    if (meta) {
      meta.textContent = `${formatNumber(sourceState.total)} registros · Página ${sourceState.page} de ${sourceState.pages}`;
    }
    if (prev) prev.disabled = sourceState.page <= 1;
    renderPageButtons(pages, sourceState.page, sourceState.pages, 'data-source-page');
    if (next) next.disabled = sourceState.page >= sourceState.pages;
  }

  function populateSourceFilters(sourceKey, options) {
    const sourceState = state.sources[sourceKey];
    root.querySelectorAll(`[data-source-filter="${CSS.escape(sourceKey)}"]`).forEach((select) => {
      const filterKey = select.dataset.filterKey || '';
      const current = sourceState.filters[filterKey] || '';
      const values = Array.isArray(options?.[filterKey]) ? options[filterKey] : [];
      select.innerHTML = [
        '<option value="">Todos</option>',
        ...values.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`),
      ].join('');
      select.value = current;
    });
  }

  async function loadSourceRows(sourceKey) {
    const sourceState = state.sources[sourceKey];
    const container = root.querySelector(`[data-source-preview="${CSS.escape(sourceKey)}"]`);
    if (!container || !sourceState) return;
    const loadId = ++sourceState.loadId;
    container.innerHTML = loadingTable('Carregando registros...');
    try {
      const baseUrl = actionUrl(root.dataset.rowsUrlTemplate, '__TABLE__', sourceKey);
      const url = new URL(baseUrl, window.location.origin);
      url.searchParams.set('page', String(sourceState.page));
      url.searchParams.set('per_page', String(sourceState.perPage));
      url.searchParams.set('sort_by', sourceState.sortBy);
      url.searchParams.set('sort_dir', sourceState.sortDir);
      url.searchParams.set('include_filters', sourceState.loaded ? '0' : '1');
      if (sourceState.query) url.searchParams.set('q', sourceState.query);
      Object.entries(sourceState.filters).forEach(([key, value]) => {
        if (value) url.searchParams.set(key, value);
      });
      const payload = await requestJson(url.toString());
      if (loadId !== sourceState.loadId) return;
      sourceState.items = payload.items || [];
      sourceState.columns = payload.columns || [];
      sourceState.total = Number(payload.total || 0);
      sourceState.page = Number(payload.page || 1);
      sourceState.pages = Number(payload.pages || 1);
      sourceState.sortBy = payload.sort_by || sourceState.sortBy;
      sourceState.sortDir = payload.sort_dir || sourceState.sortDir;
      sourceState.loaded = true;
      if (payload.filters_included) populateSourceFilters(sourceKey, payload.filters || {});
      updateCounts(payload.counts);
      renderSource(sourceKey);
    } catch (error) {
      if (loadId !== sourceState.loadId) return;
      container.innerHTML = `<div class="grid min-h-[28rem] place-items-center px-4 text-center text-sm text-error">${escapeHtml(error.message)}</div>`;
    }
  }

  function setUploadProgress(sourceKey, percent, label) {
    els.uploadProgress?.classList.remove('hidden');
    if (els.uploadProgressBar) els.uploadProgressBar.value = percent;
    if (els.uploadProgressValue) els.uploadProgressValue.textContent = `${Math.round(percent)}%`;
    if (els.uploadProgressLabel && label) els.uploadProgressLabel.textContent = label;
  }

  function uploadFile(sourceKey, file) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      const url = actionUrl(root.dataset.uploadUrlTemplate, '__SOURCE__', sourceKey);
      const formData = new FormData();
      formData.append('file', file);
      xhr.open('POST', url);
      xhr.setRequestHeader('Accept', 'application/json');
      xhr.upload.addEventListener('progress', (event) => {
        if (!event.lengthComputable) return;
        setUploadProgress(sourceKey, Math.min(92, (event.loaded / event.total) * 92), 'Enviando planilha...');
      });
      xhr.addEventListener('load', () => {
        let payload = null;
        try { payload = JSON.parse(xhr.responseText || '{}'); } catch (_) {}
        if (xhr.status < 200 || xhr.status >= 300 || !payload?.ok) {
          reject(new Error(payload?.error || `Falha no upload (${xhr.status}).`));
          return;
        }
        resolve(payload);
      });
      xhr.addEventListener('error', () => reject(new Error('Falha de rede durante o upload.')));
      xhr.send(formData);
    });
  }

  async function importSource(sourceKey) {
    const input = els.uploadFile;
    const button = els.uploadSubmit;
    const file = els.uploadFile?.files?.[0];
    if (!file) return;
    if (els.uploadSubmit) els.uploadSubmit.disabled = true;
    setFeedback('', '');
    setUploadProgress(sourceKey, 4, 'Preparando importação...');
    try {
      const payload = await uploadFile(sourceKey, file);
      setUploadProgress(sourceKey, 100, 'Concluído');
      updateCounts(payload.counts);
      state.sources[sourceKey].page = 1;
      state.sources[sourceKey].loaded = false;
      state.master.loaded = false;
      await loadSourceRows(sourceKey);
      notify('success', `Importação concluída: ${payload.inserted || 0} novas, ${payload.updated || 0} atualizadas.`);
      if (input) input.value = '';
      const fileName = root.querySelector(`[data-file-name="${CSS.escape(sourceKey)}"]`);
      if (fileName) fileName.textContent = 'XLSX ou XLSM';
      setFeedback('success', `${payload.skipped || 0} linha(s) idêntica(s) foram ignoradas.`);
      closeUploadModal();
    } catch (error) {
      setUploadProgress(sourceKey, 0, 'Falha na importação');
      setFeedback('error', error.message || 'Não foi possível importar a planilha.');
      notify('error', error.message || 'Não foi possível importar a planilha.');
    } finally {
      if (els.uploadSubmit) els.uploadSubmit.disabled = !(els.uploadFile?.files?.length);
    }
  }

  function openUploadModal(sourceKey) {
    const source = state.schema?.sources?.[sourceKey];
    if (!source || !els.uploadModal) return;
    state.activeUploadSource = sourceKey;
    if (els.uploadTitle) els.uploadTitle.textContent = `Tabela · ${source.label}`;
    if (els.uploadSubtitle) els.uploadSubtitle.textContent = source.table || '';
    if (els.uploadFile) els.uploadFile.value = '';
    if (els.uploadFileName) els.uploadFileName.textContent = 'XLSX ou XLSM';
    if (els.uploadSubmit) els.uploadSubmit.disabled = true;
    els.uploadProgress?.classList.add('hidden');
    if (els.uploadProgressBar) els.uploadProgressBar.value = 0;
    if (typeof els.uploadModal.showModal === 'function') els.uploadModal.showModal();
  }

  function closeUploadModal() {
    if (els.uploadModal?.open) els.uploadModal.close();
    state.activeUploadSource = '';
    if (els.uploadFile) els.uploadFile.value = '';
    if (els.uploadSubmit) els.uploadSubmit.disabled = true;
  }

  function populateMasterFilters(options) {
    els.masterFilters.forEach((select) => {
      const key = select.dataset.masterFilter || '';
      const current = state.master.filters[key] || '';
      const values = Array.isArray(options?.[key]) ? options[key] : [];
      select.innerHTML = [
        '<option value="">Todos</option>',
        ...values.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`),
      ].join('');
      select.value = current;
    });
    updateMasterFilterButton();
  }

  function updateMasterFilterButton() {
    const activeCount = [
      state.master.filters.date || '',
      ...els.masterFilters.map((select) => state.master.filters[select.dataset.masterFilter || ''] || ''),
    ].filter(Boolean).length;
    const isOpen = !els.masterFilterPanel?.classList.contains('hidden');
    els.masterFilterToggle?.classList.toggle('btn-active', isOpen);
    if (els.masterFilterCount) {
      els.masterFilterCount.textContent = String(activeCount);
      els.masterFilterCount.classList.toggle('hidden', activeCount === 0);
    }
  }

  function toggleMasterFilters(forceOpen) {
    if (!els.masterFilterPanel || !els.masterFilterToggle) return;
    const isOpen = typeof forceOpen === 'boolean'
      ? forceOpen
      : els.masterFilterPanel.classList.contains('hidden');
    els.masterFilterPanel.classList.toggle('hidden', !isOpen);
    els.masterFilterToggle.setAttribute('aria-expanded', String(isOpen));
    updateMasterFilterButton();
  }

  function renderMaster() {
    renderDataTable(els.masterTable, state.master.columns, state.master.items, {
      showEdit: true,
      editable: state.master.editable,
      stickyLead: true,
      rowTone: (item) => improvementStatusTone(item['Status Melhoria']).row,
      columnClass: masterColumnClass,
      sortTableKey: 'master',
      sortBy: state.master.sortBy,
      sortDir: state.master.sortDir,
    });
    const pageTotal = state.master.items.length;
    const evaluated = state.master.items.filter((item) => String(item['Status Melhoria'] ?? '').trim()).length;
    const evaluatedPercent = pageTotal ? Math.round((evaluated / pageTotal) * 100) : 0;
    if (els.masterEvaluatedRing) {
      els.masterEvaluatedRing.style.setProperty('--value', String(evaluatedPercent));
      els.masterEvaluatedRing.setAttribute('aria-valuenow', String(evaluatedPercent));
    }
    if (els.masterEvaluatedPercent) els.masterEvaluatedPercent.textContent = `${evaluatedPercent}%`;
    if (els.masterEvaluatedMeta) {
      els.masterEvaluatedMeta.textContent = `${formatNumber(evaluated)} de ${formatNumber(pageTotal)} itens avaliados`;
    }
    const summary = state.master.evaluationSummary || {};
    const generalTotal = Number(summary.total || 0);
    const generalEvaluated = Number(summary.evaluated || 0);
    const generalTreated = Number(summary.treated || 0);
    const generalPercent = generalTotal ? Math.round((generalEvaluated / generalTotal) * 100) : 0;
    if (els.masterGeneralRing) {
      els.masterGeneralRing.style.setProperty('--value', String(generalPercent));
      els.masterGeneralRing.setAttribute('aria-valuenow', String(generalPercent));
    }
    if (els.masterGeneralPercent) els.masterGeneralPercent.textContent = `${generalPercent}%`;
    if (els.masterGeneralMeta) {
      els.masterGeneralMeta.textContent = `${formatNumber(generalEvaluated)} de ${formatNumber(generalTotal)} itens avaliados`;
    }
    if (els.masterTreatedMeta) {
      els.masterTreatedMeta.textContent = `${formatNumber(generalTreated)} item(ns) tratados`;
    }
    if (els.masterPageMeta) {
      els.masterPageMeta.textContent = `${formatNumber(state.master.total)} registros · Página ${state.master.page} de ${state.master.pages}`;
    }
    if (els.masterPrev) els.masterPrev.disabled = state.master.page <= 1;
    renderPageButtons(els.masterPages, state.master.page, state.master.pages, 'data-master-page');
    if (els.masterNext) els.masterNext.disabled = state.master.page >= state.master.pages;
  }

  async function loadMasterRows() {
    if (!els.masterTable) return;
    els.masterTable.innerHTML = loadingTable('Carregando Master...');
    try {
      const baseUrl = actionUrl(root.dataset.rowsUrlTemplate, '__TABLE__', 'master');
      const url = new URL(baseUrl, window.location.origin);
      url.searchParams.set('page', String(state.master.page));
      url.searchParams.set('per_page', String(state.master.perPage));
      url.searchParams.set('sort_by', state.master.sortBy);
      url.searchParams.set('sort_dir', state.master.sortDir);
      url.searchParams.set('include_filters', state.master.loaded ? '0' : '1');
      if (state.master.query) url.searchParams.set('q', state.master.query);
      Object.entries(state.master.filters).forEach(([key, value]) => {
        if (value) url.searchParams.set(key, value);
      });
      const payload = await requestJson(url.toString());
      state.master.items = payload.items || [];
      state.master.columns = payload.columns || [];
      state.master.editable = payload.editable || [];
      state.master.total = Number(payload.total || 0);
      state.master.page = Number(payload.page || 1);
      state.master.pages = Number(payload.pages || 1);
      state.master.sortBy = payload.sort_by || state.master.sortBy;
      state.master.sortDir = payload.sort_dir || state.master.sortDir;
      state.master.evaluationSummary = payload.evaluation_summary || { total: 0, evaluated: 0, treated: 0 };
      if (payload.filters_included) populateMasterFilters(payload.filters || {});
      state.master.loaded = true;
      updateCounts(payload.counts);
      renderMaster();
    } catch (error) {
      els.masterTable.innerHTML = `<div class="grid min-h-[28rem] place-items-center px-4 text-center text-sm text-error">${escapeHtml(error.message)}</div>`;
    }
  }

  function openEditModal(rowId) {
    const item = state.master.items.find((row) => Number(row._row_id || 0) === Number(rowId));
    if (!item || !els.editModal || !els.editForm) return;
    state.editRow = item;
    if (els.editTitle) {
      els.editTitle.textContent = [
        item.Origem || 'Master',
        item.Barcode || `linha ${rowId}`,
        item['Peça'] || '',
      ].filter(Boolean).join(' · ');
    }
    state.master.editable.forEach((column) => {
      const input = els.editForm.elements.namedItem(column);
      if (input) input.value = item[column] ?? '';
    });
    updatePartField(item['Part Number'] || '', item['Part Name'] || '', false);
    updateBqrFields(item.BQR || '', item['Status Melhoria'] || '', item.BP || '');
    const disposition = inferDisposition(item.BQR || '', item['Status Melhoria'] || '');
    if (els.editResponsibleBuilding) {
      els.editResponsibleBuilding.value = disposition === 'outro_responsavel' ? String(item.BP || '').trim() : '';
    }
    applyDisposition(disposition, true);
    if (els.editPartVersionHint) {
      els.editPartVersionHint.textContent = item['Versão']
        ? `Versão identificada pelo modelo: ${item['Versão']}`
        : 'O modelo não possui uma versão JOB identificada; use o filtro no catálogo.';
    }
    if (typeof els.editModal.showModal === 'function') els.editModal.showModal();
  }

  function closeEditModal() {
    if (els.editModal?.open) els.editModal.close();
    state.editRow = null;
  }

  function updatePartField(partNumber, partName = '', resetBqr = true) {
    const input = els.editForm?.elements.namedItem('Part Number');
    const nameInput = els.editForm?.elements.namedItem('Part Name');
    const previousPartNumber = String(input?.value || '').trim();
    const normalizedPartNumber = String(partNumber || '').trim();
    const normalizedPartName = String(partName || '').trim();
    if (input) input.value = normalizedPartNumber;
    if (nameInput) nameInput.value = normalizedPartName;
    if (els.editPartValue) {
      els.editPartValue.textContent = normalizedPartNumber || 'Nenhum selecionado';
      els.editPartValue.classList.toggle('text-base-content/60', !normalizedPartNumber);
      els.editPartValue.classList.toggle('font-semibold', !!normalizedPartNumber);
    }
    if (els.editPartNameValue) els.editPartNameValue.textContent = normalizedPartName;
    if (els.editBqrOpen) els.editBqrOpen.disabled = !normalizedPartNumber;
    if (
      resetBqr
      && previousPartNumber !== normalizedPartNumber
      && String(els.editDisposition?.value || '') === 'melhoria'
    ) {
      updateBqrFields('', '', '');
    }
  }

  function updateBqrFields(bqr, status, bp, manual = false) {
    // Seleção manual: o backend aceita qualquer BQR das listas de melhoria (manual_bqr no PATCH).
    state.bqrManual = Boolean(manual && String(bqr || '').trim());
    if (els.editBqrHint) {
      els.editBqrHint.textContent = state.bqrManual
        ? 'Melhoria selecionada manualmente (pode ser de outro Part Number).'
        : 'Somente melhorias do Part Number selecionado.';
      els.editBqrHint.classList.toggle('text-warning', state.bqrManual);
    }
    const bqrInput = els.editForm?.elements.namedItem('BQR');
    const statusInput = els.editForm?.elements.namedItem('Status Melhoria');
    const bpInput = els.editForm?.elements.namedItem('BP');
    const normalizedBqr = String(bqr || '').trim();
    if (bqrInput) bqrInput.value = normalizedBqr;
    if (statusInput) statusInput.value = String(status || '').trim();
    if (bpInput) bpInput.value = String(bp || '').trim();
    if (els.editBqrValue) {
      els.editBqrValue.textContent = normalizedBqr || 'Nenhum selecionado';
      els.editBqrValue.classList.toggle('text-base-content/60', !normalizedBqr);
      els.editBqrValue.classList.toggle('font-semibold', !!normalizedBqr);
    }
  }

  function inferDisposition(bqr, status) {
    const normalizedBqr = String(bqr || '').trim().toLocaleLowerCase('pt-BR');
    const normalizedStatus = String(status || '').trim().toLocaleLowerCase('pt-BR');
    if (normalizedBqr === 'improcedente' || normalizedStatus === 'improcedente') return 'improcedente';
    if (normalizedBqr === 'outro respons\u00e1vel' || normalizedStatus === 'problema processo') {
      return 'outro_responsavel';
    }
    if (normalizedBqr === 'falha pontual' || normalizedStatus === 'sem tratativa') return 'falha_pontual';
    if (normalizedBqr === 'liberação (qa)' || normalizedStatus === 'liberação c/ critério') {
      return 'liberacao_qa';
    }
    return normalizedBqr ? 'melhoria' : '';
  }

  // Os cartões de classificação refletem o <select> oculto, que segue sendo a fonte do valor.
  function syncDispositionOptions(value) {
    document.querySelectorAll('[data-disposition-option]').forEach((button) => {
      button.setAttribute('aria-pressed', button.dataset.dispositionOption === value ? 'true' : 'false');
    });
  }

  function applyDisposition(disposition, preserveValues = false) {
    const value = String(disposition || '');
    if (els.editDisposition) els.editDisposition.value = value;
    syncDispositionOptions(value);
    els.editImprovementFields?.classList.toggle('hidden', value !== 'melhoria');
    els.editOwnerFields?.classList.toggle('hidden', value !== 'outro_responsavel');

    if (preserveValues) return;
    if (els.editResponsibleBuilding && value !== 'outro_responsavel') {
      els.editResponsibleBuilding.value = '';
    }
    if (value === 'improcedente') {
      updateBqrFields('Improcedente', 'Improcedente', '');
      return;
    }
    if (value === 'outro_responsavel') {
      updateBqrFields('Outro Respons\u00e1vel', 'Problema Processo', els.editResponsibleBuilding?.value || '');
      return;
    }
    if (value === 'falha_pontual') {
      updateBqrFields('Falha Pontual', 'Sem Tratativa', '');
      return;
    }
    if (value === 'liberacao_qa') {
      updateBqrFields('Liberação (QA)', 'Liberação c/ Critério', '');
      return;
    }
    updateBqrFields('', '', '');
  }

  function closePartSelector() {
    if (els.partsModal?.open) els.partsModal.close();
  }

  function renderJobParts() {
    if (!els.partsResults) return;
    if (!state.parts.items.length) {
      els.partsResults.innerHTML = `
        <div class="col-span-full grid min-h-80 place-items-center rounded-lg border border-dashed border-base-300 px-5 text-center text-sm text-base-content/60">
          Nenhum Part Number encontrado nos JOBs para os filtros informados.
        </div>
      `;
    } else {
      els.partsResults.innerHTML = state.parts.items.map((item, index) => {
        const versions = Array.isArray(item.job_versions) ? item.job_versions.join(' · ') : '';
        const image = item.image_url ? `
          <img
            src="${escapeHtml(item.image_url)}"
            alt="Foto da peça ${escapeHtml(item.part_number)}"
            class="h-full w-full object-contain"
            loading="lazy"
            data-job-part-image
          >
          <span class="hidden h-full w-full items-center justify-center text-base-content/25" data-job-part-image-fallback>
            <span class="material-icons text-5xl">image_not_supported</span>
          </span>
        ` : `
          <span class="flex h-full w-full items-center justify-center text-base-content/25">
            <span class="material-icons text-5xl">image_not_supported</span>
          </span>
        `;
        return `
          <button
            type="button"
            class="group overflow-hidden rounded-xl border border-base-300 bg-base-100 text-left transition hover:-translate-y-0.5 hover:border-primary hover:shadow-md focus:outline-none focus:ring-2 focus:ring-primary"
            data-select-job-part="${index}"
          >
            <span class="relative flex h-40 items-center justify-center overflow-hidden bg-base-200/60">
              ${image}
              <span class="badge badge-primary absolute right-3 top-3">${escapeHtml(item.version)}</span>
            </span>
            <span class="block space-y-2 p-4">
              <span class="block font-mono text-sm font-black text-primary">${escapeHtml(item.part_number)}</span>
              <span class="block min-h-10 font-semibold leading-5">${escapeHtml(item.part_name || item.part_name_eng || 'Sem Part Name')}</span>
              <span class="block truncate text-xs text-base-content/55" title="${escapeHtml(versions)}">${escapeHtml(versions || `JOB ${item.version}`)}</span>
            </span>
          </button>
        `;
      }).join('');
      els.partsResults.querySelectorAll('[data-job-part-image]').forEach((image) => {
        image.addEventListener('error', () => {
          image.classList.add('hidden');
          const fallback = image.nextElementSibling;
          fallback?.classList.remove('hidden');
          fallback?.classList.add('flex');
        }, { once: true });
      });
    }
    if (els.partsPageMeta) {
      els.partsPageMeta.textContent = `${formatNumber(state.parts.total)} part numbers · Página ${state.parts.page} de ${state.parts.pages}`;
    }
    if (els.partsPrev) els.partsPrev.disabled = state.parts.page <= 1;
    if (els.partsNext) els.partsNext.disabled = state.parts.page >= state.parts.pages;
  }

  async function loadJobParts() {
    if (!els.partsResults || !root.dataset.jobPartsUrl) return;
    const loadId = ++state.parts.loadId;
    els.partsResults.innerHTML = `
      <div class="col-span-full grid min-h-80 place-items-center text-sm text-base-content/60">
        <span class="loading loading-spinner loading-md"></span>
      </div>
    `;
    try {
      const url = new URL(root.dataset.jobPartsUrl, window.location.origin);
      url.searchParams.set('page', String(state.parts.page));
      url.searchParams.set('per_page', String(state.parts.perPage));
      if (state.parts.version) url.searchParams.set('version', state.parts.version);
      if (state.parts.query) url.searchParams.set('q', state.parts.query);
      const payload = await requestJson(url.toString());
      if (loadId !== state.parts.loadId) return;
      state.parts.items = payload.items || [];
      state.parts.total = Number(payload.total || 0);
      state.parts.page = Number(payload.page || 1);
      state.parts.pages = Number(payload.pages || 1);
      renderJobParts();
    } catch (error) {
      if (loadId !== state.parts.loadId) return;
      els.partsResults.innerHTML = `
        <div class="col-span-full grid min-h-80 place-items-center px-5 text-center text-sm text-error">
          ${escapeHtml(error.message || 'Não foi possível consultar os JOBs.')}
        </div>
      `;
    }
  }

  function openPartSelector() {
    if (!state.editRow || !els.partsModal) return;
    state.parts.version = String(state.editRow['Versão'] || '').trim();
    state.parts.query = '';
    state.parts.page = 1;
    if (els.partsVersion) els.partsVersion.value = state.parts.version;
    if (els.partsSearch) els.partsSearch.value = '';
    if (els.partsContext) {
      const model = String(state.editRow.Modelo || '').trim() || 'Modelo não informado';
      els.partsContext.textContent = state.parts.version
        ? `${model} · catálogo ${state.parts.version} selecionado automaticamente`
        : `${model} · selecione uma versão para filtrar o catálogo`;
    }
    if (typeof els.partsModal.showModal === 'function') els.partsModal.showModal();
    loadJobParts();
  }

  function selectJobPart(index) {
    const item = state.parts.items[Number(index)];
    if (!item) return;
    updatePartField(
      item.part_number || '',
      item.part_name || item.part_name_eng || '',
      true,
    );
    closePartSelector();
  }

  function closeBqrSelector() {
    if (els.bqrsModal?.open) els.bqrsModal.close();
  }

  function renderImprovementBqrs() {
    if (!els.bqrsResults) return;
    if (!state.bqrs.items.length) {
      els.bqrsResults.innerHTML = `
        <div class="col-span-full grid min-h-72 place-items-center rounded-lg border border-dashed border-base-300 px-5 text-center text-sm text-base-content/60">
          ${state.bqrs.manual ? 'Nenhuma melhoria encontrada nas listas.' : 'Nenhum BQR de melhoria encontrado para este Part Number.'}
        </div>
      `;
    } else {
      els.bqrsResults.innerHTML = state.bqrs.items.map((item, index) => `
        <button
          type="button"
          class="rounded-xl border border-base-300 bg-base-100 p-4 text-left transition hover:-translate-y-0.5 hover:border-primary hover:shadow-md focus:outline-none focus:ring-2 focus:ring-primary"
          data-select-improvement-bqr="${index}"
        >
          <span class="flex items-start justify-between gap-3">
            <span class="font-mono text-sm font-black text-primary">${escapeHtml(item.bqr)}</span>
            ${item.status_melhoria ? `<span class="badge badge-outline">${escapeHtml(item.status_melhoria)}</span>` : ''}
          </span>
          <span class="mt-3 block">
            <span class="block text-xs font-semibold uppercase tracking-[0.12em] text-base-content/45">${state.bqrs.manual ? 'Part Number · Part Name' : 'Part Name'}</span>
            <span class="mt-1 block font-semibold">${state.bqrs.manual ? `<span class="font-mono">${escapeHtml(item.part_number || '-')}</span> · ` : ''}${escapeHtml(item.part_name || 'Sem Part Name')}</span>
          </span>
          <span class="mt-3 block">
            <span class="block text-xs font-semibold uppercase tracking-[0.12em] text-base-content/45">Descrição do Problema</span>
            <span class="mt-1 line-clamp-3 block text-sm text-base-content/70">${escapeHtml(item.descricao_problema || 'Sem descrição')}</span>
          </span>
        </button>
      `).join('');
    }
    if (els.bqrsResultsMeta) {
      const limited = state.bqrs.manual && state.bqrs.limit && state.bqrs.total >= state.bqrs.limit;
      els.bqrsResultsMeta.textContent = `${formatNumber(state.bqrs.total)} BQR${state.bqrs.total === 1 ? '' : 's'}`
        + (limited ? ` (primeiros ${formatNumber(state.bqrs.limit)}; refine a pesquisa)` : '');
    }
  }

  async function loadImprovementBqrs() {
    if (!els.bqrsResults || !root.dataset.improvementBqrsUrl) return;
    const partNumber = String(els.editForm?.elements.namedItem('Part Number')?.value || '').trim();
    if (!partNumber && !state.bqrs.manual) return;
    const loadId = ++state.bqrs.loadId;
    els.bqrsResults.innerHTML = `
      <div class="col-span-full grid min-h-72 place-items-center">
        <span class="loading loading-spinner loading-md"></span>
      </div>
    `;
    try {
      const url = new URL(root.dataset.improvementBqrsUrl, window.location.origin);
      if (state.bqrs.manual) url.searchParams.set('scope', 'all');
      else url.searchParams.set('part_number', partNumber);
      if (state.bqrs.query) url.searchParams.set('q', state.bqrs.query);
      const payload = await requestJson(url.toString());
      if (loadId !== state.bqrs.loadId) return;
      state.bqrs.items = payload.items || [];
      state.bqrs.total = Number(payload.total || 0);
      state.bqrs.limit = Number(payload.limit || 0);
      renderImprovementBqrs();
    } catch (error) {
      if (loadId !== state.bqrs.loadId) return;
      els.bqrsResults.innerHTML = `
        <div class="col-span-full grid min-h-72 place-items-center px-5 text-center text-sm text-error">
          ${escapeHtml(error.message || 'Não foi possível consultar os BQRs.')}
        </div>
      `;
    }
  }

  function openBqrSelector(manual = false) {
    const partNumber = String(els.editForm?.elements.namedItem('Part Number')?.value || '').trim();
    if (!partNumber && !manual) {
      notify('warning', 'Selecione um Part Number antes do BQR.');
      return;
    }
    state.bqrs.manual = manual === true;
    state.bqrs.query = '';
    state.bqrs.items = [];
    state.bqrs.total = 0;
    if (els.bqrsSearch) {
      els.bqrsSearch.value = '';
      els.bqrsSearch.placeholder = state.bqrs.manual
        ? 'BQR, Part Number, Part Name, BP ou status...'
        : 'BQR, Part Name ou descrição do problema...';
    }
    if (els.bqrsTitle) els.bqrsTitle.textContent = state.bqrs.manual ? 'Selecionar Melhoria manualmente' : 'Selecionar BQR';
    if (els.bqrsContext) {
      const partName = String(els.editForm?.elements.namedItem('Part Name')?.value || '').trim();
      els.bqrsContext.textContent = state.bqrs.manual
        ? 'Todas as melhorias das listas mestras (ativa e arquivo), sem filtro de Part Number.'
        : [partNumber, partName].filter(Boolean).join(' · ');
    }
    if (typeof els.bqrsModal?.showModal === 'function') els.bqrsModal.showModal();
    loadImprovementBqrs();
  }

  function selectImprovementBqr(index) {
    const item = state.bqrs.items[Number(index)];
    if (!item) return;
    updateBqrFields(item.bqr || '', item.status_melhoria || '', item.bp || '', state.bqrs.manual);
    // Registro sem Part Number: usa o da melhoria escolhida manualmente.
    const currentPart = String(els.editForm?.elements.namedItem('Part Number')?.value || '').trim();
    if (state.bqrs.manual && !currentPart && item.part_number) {
      updatePartField(item.part_number, item.part_name || '', false);
    }
    closeBqrSelector();
  }

  async function saveMasterEdit() {
    if (!state.editRow || !els.editForm) return;
    const rowId = Number(state.editRow._row_id || 0);
    const payload = {};
    state.master.editable.forEach((column) => {
      const input = els.editForm.elements.namedItem(column);
      payload[column] = input?.value || '';
    });
    const disposition = String(els.editDisposition?.value || '');
    const responsibleBuilding = String(els.editResponsibleBuilding?.value || '');
    if (!disposition) {
      notify('warning', 'Selecione uma classifica\u00e7\u00e3o.');
      document.querySelector('[data-disposition-option]')?.focus();
      return;
    }
    if (disposition === 'melhoria' && (!payload['Part Number'] || !payload.BQR)) {
      notify('warning', 'Selecione o Part Number e o BQR de melhoria.');
      return;
    }
    if (disposition === 'outro_responsavel' && !responsibleBuilding) {
      notify('warning', 'Selecione o pr\u00e9dio respons\u00e1vel.');
      els.editResponsibleBuilding?.focus();
      return;
    }
    payload.classification = disposition;
    payload.responsible_building = responsibleBuilding;
    payload.manual_bqr = disposition === 'melhoria' && state.bqrManual;
    if (els.editSave) els.editSave.disabled = true;
    try {
      const url = root.dataset.updateMasterUrlTemplate.replace(/\/0$/, `/${rowId}`);
      await requestJson(url, { method: 'PATCH', body: JSON.stringify(payload) });
      notify('success', 'Campos complementares atualizados.');
      closeEditModal();
      await loadMasterRows();
    } catch (error) {
      notify('error', error.message || 'Não foi possível atualizar a Master.');
    } finally {
      if (els.editSave) els.editSave.disabled = false;
    }
  }

  els.uploadTab?.addEventListener('click', () => setView('upload'));
  els.masterTab?.addEventListener('click', () => setView('master'));

  root.querySelectorAll('[data-impacto-source]').forEach((button) => {
    button.addEventListener('click', () => setSource(button.dataset.impactoSource || 'body'));
  });

  root.addEventListener('click', (event) => {
    const button = event.target.closest('[data-impacto-sort-table][data-impacto-sort-key]');
    if (!button) return;
    const tableKey = button.dataset.impactoSortTable || '';
    const sortKey = button.dataset.impactoSortKey || 'rowid';
    const applySort = (tableState, loader) => {
      tableState.sortDir = tableState.sortBy === sortKey && tableState.sortDir === 'asc' ? 'desc' : 'asc';
      tableState.sortBy = sortKey;
      tableState.page = 1;
      loader();
    };
    if (tableKey === 'master') {
      applySort(state.master, loadMasterRows);
      return;
    }
    if (!tableKey.startsWith('source:')) return;
    const sourceKey = tableKey.slice('source:'.length);
    if (!state.sources[sourceKey]) return;
    applySort(state.sources[sourceKey], () => loadSourceRows(sourceKey));
  });

  root.querySelectorAll('[data-open-upload]').forEach((button) => {
    button.addEventListener('click', () => openUploadModal(button.dataset.openUpload || 'body'));
  });

  els.uploadFile?.addEventListener('change', () => {
    const file = els.uploadFile.files?.[0];
    if (els.uploadFileName) els.uploadFileName.textContent = file?.name || 'XLSX ou XLSM';
    if (els.uploadSubmit) els.uploadSubmit.disabled = !file;
  });
  els.uploadSubmit?.addEventListener('click', () => {
    if (state.activeUploadSource) importSource(state.activeUploadSource);
  });
  document.getElementById('impacto-upload-close')?.addEventListener('click', closeUploadModal);
  document.getElementById('impacto-upload-cancel')?.addEventListener('click', closeUploadModal);

  root.querySelectorAll('[data-preview-source]').forEach((button) => {
    button.addEventListener('click', () => {
      const sourceKey = button.dataset.previewSource || 'body';
      state.sources[sourceKey].loaded = false;
      loadSourceRows(sourceKey);
    });
  });

  const sourceSearchTimers = {};
  root.querySelectorAll('[data-source-search]').forEach((input) => {
    input.addEventListener('input', () => {
      const sourceKey = input.dataset.sourceSearch || 'body';
      window.clearTimeout(sourceSearchTimers[sourceKey]);
      sourceSearchTimers[sourceKey] = window.setTimeout(() => {
        state.sources[sourceKey].query = input.value.trim();
        state.sources[sourceKey].page = 1;
        loadSourceRows(sourceKey);
      }, 250);
    });
  });
  root.querySelectorAll('[data-source-date-start], [data-source-date-end]').forEach((input) => {
    input.addEventListener('change', () => {
      const sourceKey = input.dataset.sourceDateStart || input.dataset.sourceDateEnd || 'body';
      const filterKey = input.hasAttribute('data-source-date-start') ? 'date_start' : 'date_end';
      state.sources[sourceKey].filters[filterKey] = input.value || '';
      state.sources[sourceKey].page = 1;
      loadSourceRows(sourceKey);
    });
  });
  root.querySelectorAll('[data-source-filter]').forEach((select) => {
    select.addEventListener('change', () => {
      const sourceKey = select.dataset.sourceFilter || 'body';
      state.sources[sourceKey].filters[select.dataset.filterKey || ''] = select.value || '';
      state.sources[sourceKey].page = 1;
      loadSourceRows(sourceKey);
    });
  });
  root.querySelectorAll('[data-source-clear]').forEach((button) => {
    button.addEventListener('click', () => {
      const sourceKey = button.dataset.sourceClear || 'body';
      const sourceState = state.sources[sourceKey];
      sourceState.query = '';
      Object.keys(sourceState.filters).forEach((key) => { sourceState.filters[key] = ''; });
      sourceState.page = 1;
      const panel = root.querySelector(`[data-impacto-source-panel="${CSS.escape(sourceKey)}"]`);
      panel?.querySelectorAll('[data-source-search], [data-source-date-start], [data-source-date-end], [data-source-filter]')
        .forEach((control) => { control.value = ''; });
      loadSourceRows(sourceKey);
    });
  });

  root.querySelectorAll('[data-source-per-page]').forEach((select) => {
    select.addEventListener('change', () => {
      const sourceKey = select.dataset.sourcePerPage || 'body';
      state.sources[sourceKey].perPage = Number(select.value || 25);
      state.sources[sourceKey].page = 1;
      loadSourceRows(sourceKey);
    });
  });
  root.querySelectorAll('[data-source-prev]').forEach((button) => {
    button.addEventListener('click', () => {
      const sourceKey = button.dataset.sourcePrev || 'body';
      if (state.sources[sourceKey].page <= 1) return;
      state.sources[sourceKey].page -= 1;
      loadSourceRows(sourceKey);
    });
  });
  root.querySelectorAll('[data-source-next]').forEach((button) => {
    button.addEventListener('click', () => {
      const sourceKey = button.dataset.sourceNext || 'body';
      if (state.sources[sourceKey].page >= state.sources[sourceKey].pages) return;
      state.sources[sourceKey].page += 1;
      loadSourceRows(sourceKey);
    });
  });
  root.querySelectorAll('[data-source-pages]').forEach((container) => {
    container.addEventListener('click', (event) => {
      const button = event.target.closest('[data-source-page]');
      if (!button) return;
      const sourceKey = container.dataset.sourcePages || 'body';
      const page = Number(button.dataset.sourcePage || 1);
      if (!Number.isFinite(page) || page < 1 || page === state.sources[sourceKey].page) return;
      state.sources[sourceKey].page = page;
      loadSourceRows(sourceKey);
    });
  });

  let searchTimer = null;
  els.masterSearch?.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      state.master.query = els.masterSearch.value.trim();
      state.master.page = 1;
      loadMasterRows();
    }, 250);
  });
  els.masterRefresh?.addEventListener('click', () => {
    state.master.loaded = false;
    loadMasterRows();
  });
  els.masterFilterToggle?.addEventListener('click', () => toggleMasterFilters());
  els.masterFilterClear?.addEventListener('click', () => {
    state.master.filters = {};
    if (els.masterDate) els.masterDate.value = '';
    els.masterFilters.forEach((select) => { select.value = ''; });
    state.master.page = 1;
    updateMasterFilterButton();
    loadMasterRows();
  });
  els.masterDate?.addEventListener('change', () => {
    state.master.filters.date = els.masterDate.value || '';
    state.master.page = 1;
    updateMasterFilterButton();
    loadMasterRows();
  });
  els.masterFilters.forEach((select) => {
    select.addEventListener('change', () => {
      state.master.filters[select.dataset.masterFilter || ''] = select.value || '';
      state.master.page = 1;
      updateMasterFilterButton();
      loadMasterRows();
    });
  });
  els.masterPrev?.addEventListener('click', () => {
    if (state.master.page <= 1) return;
    state.master.page -= 1;
    loadMasterRows();
  });
  els.masterNext?.addEventListener('click', () => {
    if (state.master.page >= state.master.pages) return;
    state.master.page += 1;
    loadMasterRows();
  });
  els.masterPages?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-master-page]');
    if (!button) return;
    const page = Number(button.dataset.masterPage || 1);
    if (!Number.isFinite(page) || page < 1 || page === state.master.page) return;
    state.master.page = page;
    loadMasterRows();
  });
  els.masterTable?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-edit-master]');
    if (button) openEditModal(Number(button.dataset.editMaster || 0));
  });

  document.getElementById('impacto-master-edit-close')?.addEventListener('click', closeEditModal);
  document.getElementById('impacto-master-edit-cancel')?.addEventListener('click', closeEditModal);
  els.editSave?.addEventListener('click', saveMasterEdit);
  els.editPartOpen?.addEventListener('click', openPartSelector);
  els.editDisposition?.addEventListener('change', () => {
    applyDisposition(els.editDisposition.value, false);
  });
  document.querySelectorAll('[data-disposition-option]').forEach((button) => {
    button.addEventListener('click', () => {
      const value = button.dataset.dispositionOption || '';
      if (els.editDisposition?.value === value) return;
      applyDisposition(value, false);
      if (value === 'outro_responsavel') els.editResponsibleBuilding?.focus();
    });
  });
  els.editResponsibleBuilding?.addEventListener('change', () => {
    if (els.editDisposition?.value !== 'outro_responsavel') return;
    updateBqrFields('Outro Respons\u00e1vel', 'Problema Processo', els.editResponsibleBuilding.value || '');
  });
  document.getElementById('impacto-part-selector-close')?.addEventListener('click', closePartSelector);
  document.getElementById('impacto-part-clear')?.addEventListener('click', () => {
    updatePartField('', '', true);
    closePartSelector();
  });
  els.partsVersion?.addEventListener('change', () => {
    state.parts.version = els.partsVersion.value || '';
    state.parts.page = 1;
    loadJobParts();
  });
  let partSearchTimer = null;
  els.partsSearch?.addEventListener('input', () => {
    window.clearTimeout(partSearchTimer);
    partSearchTimer = window.setTimeout(() => {
      state.parts.query = els.partsSearch.value.trim();
      state.parts.page = 1;
      loadJobParts();
    }, 250);
  });
  els.partsPrev?.addEventListener('click', () => {
    if (state.parts.page <= 1) return;
    state.parts.page -= 1;
    loadJobParts();
  });
  els.partsNext?.addEventListener('click', () => {
    if (state.parts.page >= state.parts.pages) return;
    state.parts.page += 1;
    loadJobParts();
  });
  els.partsResults?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-select-job-part]');
    if (button) selectJobPart(button.dataset.selectJobPart);
  });
  els.editBqrOpen?.addEventListener('click', () => openBqrSelector(false));
  els.editBqrManual?.addEventListener('click', () => openBqrSelector(true));
  document.getElementById('impacto-bqr-selector-close')?.addEventListener('click', closeBqrSelector);
  document.getElementById('impacto-bqr-clear')?.addEventListener('click', () => {
    updateBqrFields('', '', '');
    closeBqrSelector();
  });
  let bqrSearchTimer = null;
  els.bqrsSearch?.addEventListener('input', () => {
    window.clearTimeout(bqrSearchTimer);
    bqrSearchTimer = window.setTimeout(() => {
      state.bqrs.query = els.bqrsSearch.value.trim();
      loadImprovementBqrs();
    }, 250);
  });
  els.bqrsResults?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-select-improvement-bqr]');
    if (button) selectImprovementBqr(button.dataset.selectImprovementBqr);
  });

  loadSchema()
    .then(() => setSource('body', true))
    .catch((error) => setFeedback('error', error.message || 'Não foi possível iniciar Dados SGQ.'));
});
