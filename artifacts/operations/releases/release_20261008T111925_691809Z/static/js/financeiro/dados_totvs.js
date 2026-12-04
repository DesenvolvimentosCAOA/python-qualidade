(() => {
  const root = document.getElementById('dados-totvs-root');
  if (!root) return;

  const canImport = root.dataset.canImport === 'true';
  const state = {
    table: 'sb1',
    tableName: 'bd_pecas_sb1',
    label: 'SB1 · Cadastro de Produtos',
    columns: [],
    numericColumns: new Set(),
    page: 1,
    limit: 50,
    total: 0,
    loading: false,
    searchTimer: null,
  };
  const els = {
    currentTable: document.getElementById('totvs-current-table'),
    tableName: document.getElementById('totvs-table-name'),
    total: document.getElementById('totvs-total'),
    feedback: document.getElementById('totvs-feedback'),
    search: document.getElementById('totvs-search'),
    limit: document.getElementById('totvs-limit'),
    container: document.getElementById('totvs-table-container'),
    meta: document.getElementById('totvs-page-meta'),
    pageNumber: document.getElementById('totvs-page-number'),
    first: document.getElementById('totvs-first'),
    prev: document.getElementById('totvs-prev'),
    next: document.getElementById('totvs-next'),
    last: document.getElementById('totvs-last'),
    refresh: document.getElementById('totvs-refresh'),
    export: document.getElementById('totvs-export'),
    importOpen: document.getElementById('totvs-import-open'),
    importModal: document.getElementById('totvs-import-modal'),
    importTable: document.getElementById('totvs-import-table'),
    importClose: document.getElementById('totvs-import-close'),
    importCancel: document.getElementById('totvs-import-cancel'),
    importFile: document.getElementById('totvs-import-file'),
    importFileName: document.getElementById('totvs-import-file-name'),
    importSubmit: document.getElementById('totvs-import-submit'),
    importStatus: document.getElementById('totvs-import-status'),
  };

  const urlFor = (template) => template.replace('__TABLE__', state.table);
  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  function feedback(message = '', type = 'info') {
    els.feedback.className = message ? `alert alert-${type}` : 'hidden alert';
    els.feedback.innerHTML = message
      ? `<span class="material-icons">${type === 'error' ? 'error' : type === 'success' ? 'check_circle' : 'info'}</span><span>${escapeHtml(message)}</span>`
      : '';
  }

  function importFeedback(message = '', type = 'info') {
    if (!els.importStatus) return;
    els.importStatus.className = message ? `alert alert-${type}` : 'hidden alert';
    els.importStatus.textContent = message;
  }

  function formatCell(column, value) {
    if (value === null || value === undefined || value === '') return '<span class="text-base-content/35">-</span>';
    if (state.numericColumns.has(column)) {
      const number = Number(value);
      return Number.isFinite(number)
        ? `<span class="font-mono tabular-nums">${number.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 4 })}</span>`
        : escapeHtml(value);
    }
    return escapeHtml(value);
  }

  function renderTable(items) {
    if (!state.columns.length) {
      els.container.innerHTML = '<div class="grid h-72 place-items-center text-base-content/55">Tabela sem colunas cadastradas.</div>';
      return;
    }
    const head = state.columns.map((column) => `<th class="whitespace-nowrap">${escapeHtml(column.replaceAll('_', ' '))}</th>`).join('');
    const body = items.length
      ? items.map((item) => `<tr>${state.columns.map((column) => `<td class="max-w-80 whitespace-nowrap">${formatCell(column, item[column])}</td>`).join('')}</tr>`).join('')
      : `<tr><td colspan="${state.columns.length}" class="h-52 text-center text-base-content/55">Nenhum registro encontrado.</td></tr>`;
    els.container.innerHTML = `<table class="table table-pin-rows table-zebra w-full"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
  }

  function renderPagination() {
    const pages = Math.max(1, Math.ceil(state.total / state.limit));
    state.page = Math.min(state.page, pages);
    const start = state.total ? ((state.page - 1) * state.limit) + 1 : 0;
    const end = Math.min(state.page * state.limit, state.total);
    els.pageNumber.textContent = `${state.page} / ${pages}`;
    els.meta.textContent = state.total
      ? `Exibindo ${start.toLocaleString('pt-BR')}-${end.toLocaleString('pt-BR')} de ${state.total.toLocaleString('pt-BR')}`
      : '0 registros';
    els.first.disabled = state.page <= 1;
    els.prev.disabled = state.page <= 1;
    els.next.disabled = state.page >= pages;
    els.last.disabled = state.page >= pages;
  }

  async function load() {
    if (state.loading) return;
    state.loading = true;
    feedback();
    els.refresh.innerHTML = '<span class="loading loading-spinner loading-sm"></span>';
    els.refresh.disabled = true;
    els.container.innerHTML = '<div class="grid h-72 place-items-center"><span class="loading loading-spinner loading-lg text-primary"></span></div>';
    const params = new URLSearchParams({
      q: els.search.value.trim(),
      limit: String(state.limit),
      offset: String((state.page - 1) * state.limit),
    });
    try {
      const response = await fetch(`${urlFor(root.dataset.rowsUrl)}?${params}`, { headers: { Accept: 'application/json' } });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível carregar os dados TOTVS.');
      state.tableName = data.table;
      state.label = data.label;
      state.columns = data.columns || [];
      state.numericColumns = new Set(data.numeric_columns || []);
      state.total = Number(data.total || 0);
      els.currentTable.textContent = state.label;
      els.tableName.textContent = state.tableName;
      els.total.textContent = state.total.toLocaleString('pt-BR');
      renderTable(data.items || []);
      renderPagination();
    } catch (error) {
      feedback(error.message, 'error');
      els.container.innerHTML = '<div class="grid h-72 place-items-center text-error">Falha ao carregar a tabela.</div>';
    } finally {
      state.loading = false;
      els.refresh.disabled = false;
      els.refresh.innerHTML = '<span class="material-icons">refresh</span>';
    }
  }

  function selectTable(table) {
    if (table === state.table) return;
    state.table = table;
    state.page = 1;
    els.search.value = '';
    document.querySelectorAll('[data-totvs-tab]').forEach((tab) => {
      const active = tab.dataset.totvsTab === table;
      tab.classList.toggle('tab-active', active);
      tab.setAttribute('aria-selected', String(active));
    });
    load();
  }

  function openImport() {
    els.importFile.value = '';
    els.importFileName.textContent = 'Selecionar planilha';
    els.importSubmit.disabled = true;
    els.importTable.textContent = state.table.toUpperCase();
    importFeedback();
    els.importModal.showModal();
  }

  function closeImport() {
    if (els.importModal?.open) els.importModal.close();
  }

  async function submitImport() {
    const file = els.importFile.files?.[0];
    if (!file) return;
    const formData = new FormData();
    formData.append('file', file);
    const original = els.importSubmit.innerHTML;
    els.importSubmit.disabled = true;
    els.importSubmit.innerHTML = '<span class="loading loading-spinner loading-sm"></span> Importando';
    importFeedback();
    try {
      const response = await fetch(urlFor(root.dataset.importUrl), {
        method: 'POST',
        headers: { Accept: 'application/json' },
        body: formData,
      });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Falha ao importar a planilha.');
      closeImport();
      state.page = 1;
      await load();
      feedback(data.message, 'success');
    } catch (error) {
      importFeedback(error.message, 'error');
    } finally {
      els.importSubmit.innerHTML = original;
      els.importSubmit.disabled = false;
    }
  }

  document.querySelectorAll('[data-totvs-tab]').forEach((tab) => tab.addEventListener('click', () => selectTable(tab.dataset.totvsTab)));
  els.refresh.addEventListener('click', load);
  els.export.addEventListener('click', () => { window.location.href = urlFor(root.dataset.exportUrl); });
  els.limit.addEventListener('change', () => {
    state.limit = Number(els.limit.value || 50);
    state.page = 1;
    load();
  });
  els.search.addEventListener('input', () => {
    clearTimeout(state.searchTimer);
    state.searchTimer = setTimeout(() => { state.page = 1; load(); }, 300);
  });
  els.first.addEventListener('click', () => { state.page = 1; load(); });
  els.prev.addEventListener('click', () => { state.page = Math.max(1, state.page - 1); load(); });
  els.next.addEventListener('click', () => { state.page += 1; load(); });
  els.last.addEventListener('click', () => { state.page = Math.max(1, Math.ceil(state.total / state.limit)); load(); });

  if (canImport) {
    els.importOpen.addEventListener('click', openImport);
    els.importClose.addEventListener('click', closeImport);
    els.importCancel.addEventListener('click', closeImport);
    els.importFile.addEventListener('change', () => {
      const file = els.importFile.files?.[0];
      els.importFileName.textContent = file?.name || 'Selecionar planilha';
      els.importSubmit.disabled = !file;
      importFeedback();
    });
    els.importSubmit.addEventListener('click', submitImport);
  }

  load();
})();
