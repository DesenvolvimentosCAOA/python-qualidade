document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('dms-fornecedores-root');
  if (!root) return;

  const isAdmin = root.dataset.isAdmin === 'true';
  const canImport = root.dataset.canImport === 'true';
  const supplier = root.dataset.supplier || 'chery';
  const uniqueColumn = root.dataset.uniqueColumn || 'requisition_no';
  const uniqueLabel = root.dataset.uniqueLabel || uniqueColumn;
  const els = {
    search: document.getElementById('dmsf-search'),
    refresh: document.getElementById('dmsf-refresh'),
    importBtn: document.getElementById('dmsf-import'),
    exportBtn: document.getElementById('dmsf-export'),
    clearAllBtn: document.getElementById('dmsf-clear-all'),
    deleteSelected: document.getElementById('dmsf-delete-selected'),
    total: document.getElementById('dmsf-total'),
    visible: document.getElementById('dmsf-visible'),
    selected: document.getElementById('dmsf-selected'),
    pageMeta: document.getElementById('dmsf-page-meta'),
    pageNumber: document.getElementById('dmsf-page-number'),
    feedback: document.getElementById('dmsf-feedback'),
    tableContainer: document.getElementById('dmsf-table-container'),
    limit: document.getElementById('dmsf-limit'),
    prev: document.getElementById('dmsf-prev'),
    next: document.getElementById('dmsf-next'),
    importModal: document.getElementById('dmsf-import-modal'),
    importClose: document.getElementById('dmsf-import-close'),
    importCancel: document.getElementById('dmsf-import-cancel'),
    importFile: document.getElementById('dmsf-import-file'),
    importFileName: document.getElementById('dmsf-import-file-name'),
    importFileMeta: document.getElementById('dmsf-import-file-meta'),
    importSubmit: document.getElementById('dmsf-import-submit'),
    importStatus: document.getElementById('dmsf-import-status'),
  };

  const state = {
    columns: [],
    items: [],
    total: 0,
    limit: 50,
    offset: 0,
    query: '',
    loadId: 0,
    importing: false,
    selectedRowIds: new Set(),
  };

  const priorityColumns = [
    'issue_no',
    'QR_No',
    'process_status',
    'vehicle_series',
    'kd_part_no',
    'part_english_name',
    'problem_description',
    'defect_quantity',
    'current_audit_node',
    'qr_create_time',
    'requisition_no',
    'Status',
    'process_result',
    'ModelCode',
    'shipping_part_number',
    'english_name_of_shipping_parts',
    'shipping_parts_name',
    'number_of_claims',
    'claim_type',
    'Distributor',
    'Country',
    'shipping_order_number',
    'vendor_code',
    'estimated_delivery_date',
    'delivery_date',
  ];

  function escapeHtml(value) { return window.QAPP.esc(value); }

  // Coluna real no padrão nome_coluna; a tela mostra o cabeçalho da planilha IDMS.
  function columnLabel(column) { return (state.labels || {})[column] || column; }

  function normalizeToken(value) {
    return String(value ?? '')
      .trim()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLocaleLowerCase('pt-BR');
  }

  function formatNumber(value) {
    return new Intl.NumberFormat('pt-BR').format(Number(value || 0));
  }

  function formatFileSize(bytes) {
    const size = Number(bytes || 0);
    if (size < 1024) return `${size} B`;
    if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
    return `${(size / (1024 * 1024)).toFixed(1)} MB`;
  }

  function showToast(kind, message) {
    window.showToast(kind, message);
  }

  function setFeedback(kind, message) {
    if (!els.feedback) return;
    if (!message) {
      els.feedback.className = 'hidden alert';
      els.feedback.textContent = '';
      return;
    }
    const tone = {
      error: 'alert-error',
      warning: 'alert-warning',
      success: 'alert-success',
    }[kind] || 'alert-info';
    els.feedback.className = `alert ${tone}`;
    els.feedback.textContent = message;
  }

  function setImportStatus(kind, message) {
    if (!els.importStatus) return;
    if (!message) {
      els.importStatus.className = 'hidden alert';
      els.importStatus.textContent = '';
      return;
    }
    const tone = kind === 'error' ? 'alert-error' : kind === 'success' ? 'alert-success' : 'alert-info';
    els.importStatus.className = `alert ${tone}`;
    els.importStatus.textContent = message;
  }

  async function requestJson(url, options = {}) {
    const headers = { Accept: 'application/json', ...(options.headers || {}) };
    if (options.body != null && !(options.body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
    }
    const response = await fetch(url, { credentials: 'same-origin', ...options, headers });
    const payload = await response.json().catch(() => null);
    if (!response.ok || !payload || payload.ok === false) {
      throw new Error(payload?.error || `Falha na operação (${response.status}).`);
    }
    return payload;
  }

  function displayColumns() {
    const available = (state.columns || []).filter((column) => column !== 'row_id');
    const preferred = priorityColumns.filter((column) => available.includes(column));
    return [...preferred, ...available.filter((column) => !preferred.includes(column))];
  }

  function columnClass(column) {
    if (column === 'requisition_no' || column === 'issue_no') return 'min-w-56';
    if (column === 'Status' || column === 'process_result' || column === 'process_status') return 'min-w-48';
    if (column === 'ModelCode' || column === 'Country') return 'min-w-28';
    if (column === 'shipping_part_number' || column === 'vendor_code') return 'min-w-44';
    if (/date|time/i.test(column)) return 'min-w-44';
    if (/description|comment|opinion|remark|content/i.test(column)) return 'min-w-72';
    if (/name/i.test(column)) return 'min-w-56';
    return 'min-w-40';
  }

  function statusBadge(value) {
    const text = String(value ?? '').trim();
    if (!text) return '<span class="text-base-content/30">—</span>';
    const token = normalizeToken(text);
    let tone = 'badge-ghost';
    if (/(agreed|complete|completed|delivered|approved|finish|success)/.test(token)) tone = 'badge-success';
    else if (/(reject|cancel|fail|denied)/.test(token)) tone = 'badge-error';
    else if (/(submit|pending|wait|audit|review|process)/.test(token)) tone = 'badge-warning';
    return `<span class="badge badge-sm ${tone} max-w-44 truncate font-semibold" title="${escapeHtml(text)}">${escapeHtml(text)}</span>`;
  }

  function renderCell(column, value) {
    const text = String(value ?? '').trim();
    if (column === 'Status' || column === 'process_result' || column === 'process_status') return statusBadge(text);
    if (!text) return '<span class="text-base-content/30">—</span>';
    const emphasis = column === 'requisition_no' || column === 'issue_no'
      ? 'font-mono font-bold text-primary'
      : /part number|code/i.test(column) ? 'font-mono text-xs font-semibold' : '';
    return `<span class="block max-w-80 truncate ${emphasis}" title="${escapeHtml(text)}">${escapeHtml(text)}</span>`;
  }

  function pageDetails() {
    const pages = Math.max(1, Math.ceil(state.total / state.limit));
    const page = Math.min(pages, Math.floor(state.offset / state.limit) + 1);
    const start = state.total ? state.offset + 1 : 0;
    const end = Math.min(state.offset + state.items.length, state.total);
    return { pages, page, start, end };
  }

  function updateStats() {
    const page = pageDetails();
    if (els.total) els.total.textContent = formatNumber(state.total);
    if (els.visible) els.visible.textContent = formatNumber(state.items.length);
    if (els.selected) els.selected.textContent = formatNumber(state.selectedRowIds.size);
    if (els.pageMeta) {
      els.pageMeta.textContent = `${formatNumber(state.total)} registros · Exibindo ${formatNumber(page.start)}–${formatNumber(page.end)}`;
    }
    if (els.pageNumber) els.pageNumber.textContent = `Página ${page.page} de ${page.pages}`;
    if (els.deleteSelected) els.deleteSelected.disabled = state.selectedRowIds.size === 0;
    if (els.prev) els.prev.disabled = state.offset <= 0;
    if (els.next) els.next.disabled = state.offset + state.limit >= state.total;
  }

  function tableHead(columns, hasRows) {
    const rowIdLeft = isAdmin ? 'left-12' : 'left-0';
    return `
      <thead class="sticky top-0 z-30 bg-base-200 text-base-content/65">
        <tr class="border-b border-base-300">
          ${isAdmin ? `<th class="sticky left-0 z-40 w-12 min-w-12 bg-base-200 text-center"><input id="dmsf-select-all" type="checkbox" class="checkbox checkbox-sm" ${hasRows ? '' : 'disabled'} aria-label="Selecionar página"></th>` : ''}
          <th class="sticky ${rowIdLeft} z-40 w-20 min-w-20 bg-base-200">ROWID</th>
          ${columns.map((column) => `<th class="${columnClass(column)} whitespace-nowrap text-xs font-bold uppercase tracking-wide" title="${escapeHtml(column)}">${escapeHtml(columnLabel(column))}</th>`).join('')}
          ${isAdmin ? '<th class="sticky right-0 z-40 w-16 min-w-16 bg-base-200 text-center">Ação</th>' : ''}
        </tr>
      </thead>
    `;
  }

  function renderTable() {
    if (!els.tableContainer) return;
    const columns = displayColumns();
    const items = state.items || [];
    if (!items.length) {
      els.tableContainer.innerHTML = `
        <table class="table table-sm w-full">
          ${tableHead(columns, false)}
          <tbody><tr><td colspan="${Math.max(columns.length + (isAdmin ? 3 : 1), 2)}">
            <div class="grid min-h-80 place-items-center px-6 text-center">
              <div><span class="material-icons text-4xl text-base-content/25">search_off</span><p class="mt-2 font-semibold">Nenhum registro encontrado</p><p class="mt-1 text-sm text-base-content/55">Revise a busca ou importe uma nova tabela.</p></div>
            </div>
          </td></tr></tbody>
        </table>`;
      updateStats();
      return;
    }

    const rowIdLeft = isAdmin ? 'left-12' : 'left-0';
    els.tableContainer.innerHTML = `
      <table class="table table-sm w-full">
        ${tableHead(columns, true)}
        <tbody>
          ${items.map((item, index) => {
            const rowId = Number(item._row_id || 0);
            const selected = state.selectedRowIds.has(rowId);
            const rowTone = selected ? 'bg-primary/10' : index % 2 ? 'bg-base-200/25' : 'bg-base-100';
            return `
              <tr class="${rowTone} border-b border-base-300/70 transition-colors hover:bg-primary/5">
                ${isAdmin ? `<td class="sticky left-0 z-10 bg-base-100 text-center"><input type="checkbox" class="dmsf-row-select checkbox checkbox-sm" data-row-id="${rowId}" ${selected ? 'checked' : ''} aria-label="Selecionar linha ${rowId}"></td>` : ''}
                <td class="sticky ${rowIdLeft} z-10 bg-base-100 font-mono text-xs font-semibold">${rowId}</td>
                ${columns.map((column) => `<td class="${columnClass(column)} align-middle text-sm">${renderCell(column, item[column])}</td>`).join('')}
                ${isAdmin ? `<td class="sticky right-0 z-10 border-l border-base-300 bg-base-100 text-center shadow-sm"><button type="button" class="dmsf-delete-row btn btn-ghost btn-xs btn-square text-error" data-row-id="${rowId}" title="Excluir linha" aria-label="Excluir linha ${rowId}"><span class="material-icons text-base">delete</span></button></td>` : ''}
              </tr>`;
          }).join('')}
        </tbody>
      </table>`;

    const selectAll = document.getElementById('dmsf-select-all');
    if (selectAll) {
      const visibleIds = items.map((item) => Number(item._row_id || 0)).filter(Boolean);
      selectAll.checked = visibleIds.length > 0 && visibleIds.every((rowId) => state.selectedRowIds.has(rowId));
      selectAll.indeterminate = visibleIds.some((rowId) => state.selectedRowIds.has(rowId)) && !selectAll.checked;
      selectAll.addEventListener('change', () => {
        visibleIds.forEach((rowId) => selectAll.checked ? state.selectedRowIds.add(rowId) : state.selectedRowIds.delete(rowId));
        renderTable();
      });
    }
    updateStats();
  }

  function loadingTable() {
    if (!els.tableContainer) return;
    els.tableContainer.innerHTML = `
      <div class="grid min-h-[30rem] place-items-center text-base-content/60">
        <div class="text-center"><span class="loading loading-spinner loading-md text-primary"></span><p class="mt-3 text-sm">Carregando registros...</p></div>
      </div>`;
  }

  async function loadRows() {
    const loadId = ++state.loadId;
    setFeedback('', '');
    loadingTable();
    try {
      const url = new URL(root.dataset.rowsUrl, window.location.origin);
      url.searchParams.set('limit', String(state.limit));
      url.searchParams.set('offset', String(state.offset));
      if (state.query) url.searchParams.set('q', state.query);
      const payload = await requestJson(url.toString());
      if (loadId !== state.loadId) return;
      state.columns = payload.columns || [];
      state.labels = payload.labels || {};
      state.items = payload.items || [];
      state.total = Number(payload.total || 0);
      if (!state.items.length && state.offset > 0 && state.total > 0) {
        state.offset = Math.max(0, (Math.ceil(state.total / state.limit) - 1) * state.limit);
        await loadRows();
        return;
      }
      renderTable();
    } catch (error) {
      if (loadId !== state.loadId) return;
      setFeedback('error', error.message || 'Não foi possível carregar a tabela.');
      if (els.tableContainer) {
        els.tableContainer.innerHTML = `<div class="grid min-h-[30rem] place-items-center px-6 text-center text-error"><div><span class="material-icons text-4xl">error_outline</span><p class="mt-2">${escapeHtml(error.message)}</p></div></div>`;
      }
    } finally {
      if (loadId === state.loadId) updateStats();
    }
  }

  async function deleteRow(rowId) {
    if (!isAdmin || !rowId || !(await window.confirmDialog(`Excluir definitivamente a linha ${rowId}?`))) return;
    try {
      await requestJson(root.dataset.deleteUrlTemplate.replace(/\/0$/, `/${rowId}`), { method: 'DELETE' });
      state.selectedRowIds.delete(rowId);
      showToast('success', `Linha ${rowId} excluída.`);
      await loadRows();
    } catch (error) {
      showToast('error', error.message || 'Não foi possível excluir a linha.');
    }
  }

  async function deleteSelectedRows() {
    if (!isAdmin) return;
    const rowIds = Array.from(state.selectedRowIds);
    if (!rowIds.length || !(await window.confirmDialog(`Excluir definitivamente ${rowIds.length} linha(s)?`))) return;
    try {
      const payload = await requestJson(root.dataset.bulkDeleteUrl, {
        method: 'POST',
        body: JSON.stringify({ row_ids: rowIds }),
      });
      state.selectedRowIds.clear();
      showToast('success', `${formatNumber(payload.deleted)} linha(s) excluída(s).`);
      await loadRows();
    } catch (error) {
      showToast('error', error.message || 'Não foi possível excluir as linhas selecionadas.');
    }
  }

  async function clearAllRows() {
    if (!isAdmin || !(await window.confirmDialog('Limpar todos os registros de DMS Fornecedores? Esta ação não pode ser desfeita.'))) return;
    try {
      const payload = await requestJson(root.dataset.clearUrl, {
        method: 'POST',
        body: JSON.stringify({ confirm: true }),
      });
      state.selectedRowIds.clear();
      state.offset = 0;
      showToast('success', `${formatNumber(payload.deleted)} linha(s) removida(s).`);
      await loadRows();
    } catch (error) {
      showToast('error', error.message || 'Não foi possível limpar a tabela.');
    }
  }

  function resetImportModal() {
    if (els.importFile) els.importFile.value = '';
    if (els.importFileName) els.importFileName.textContent = 'Selecionar planilha';
    if (els.importFileMeta) els.importFileMeta.textContent = `Arquivos XLSX ou XLSM · a coluna ${uniqueLabel} é obrigatória`;
    if (els.importSubmit) els.importSubmit.disabled = true;
    setImportStatus('', '');
  }

  function openImportModal() {
    if (!canImport || !els.importModal) return;
    resetImportModal();
    els.importModal.showModal();
  }

  function closeImportModal() {
    if (state.importing || !els.importModal) return;
    els.importModal.close();
    resetImportModal();
  }

  function setImportBusy(busy) {
    state.importing = busy;
    if (els.importFile) els.importFile.disabled = busy;
    if (els.importClose) els.importClose.disabled = busy;
    if (els.importCancel) els.importCancel.disabled = busy;
    if (els.importSubmit) {
      els.importSubmit.disabled = busy || !els.importFile?.files?.[0];
      els.importSubmit.innerHTML = busy
        ? '<span class="loading loading-spinner loading-sm"></span> Sincronizando...'
        : '<span class="material-icons text-lg">sync</span> Sincronizar dados';
    }
  }

  async function importRows() {
    const file = els.importFile?.files?.[0];
    if (!canImport || !file || state.importing) return;
    const formData = new FormData();
    formData.append('file', file);
    setImportBusy(true);
    setImportStatus('info', `Lendo a planilha da ${supplier === 'changan' ? 'Changan' : 'Chery'} e comparando por ${uniqueLabel}...`);
    try {
      const payload = await requestJson(root.dataset.importUrl, { method: 'POST', body: formData });
      const message = `Sincronização concluída: ${formatNumber(payload.created)} nova(s), ${formatNumber(payload.updated)} atualizada(s), ${formatNumber(payload.unchanged)} sem alteração e ${formatNumber(payload.skipped)} ignorada(s).`;
      setFeedback('success', message);
      showToast('success', message);
      state.offset = 0;
      state.selectedRowIds.clear();
      els.importModal?.close();
      resetImportModal();
      await loadRows();
      setFeedback('success', message);
    } catch (error) {
      setImportStatus('error', error.message || 'Não foi possível importar a planilha.');
    } finally {
      setImportBusy(false);
    }
  }

  let searchTimer = null;
  els.search?.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      state.query = els.search.value.trim();
      state.offset = 0;
      state.selectedRowIds.clear();
      loadRows();
    }, 250);
  });
  document.addEventListener('keydown', (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      els.search?.focus();
    }
  });
  els.refresh?.addEventListener('click', loadRows);
  els.limit?.addEventListener('change', () => {
    state.limit = Number(els.limit.value || 50);
    state.offset = 0;
    state.selectedRowIds.clear();
    loadRows();
  });
  els.prev?.addEventListener('click', () => {
    if (state.offset <= 0) return;
    state.offset = Math.max(0, state.offset - state.limit);
    loadRows();
  });
  els.next?.addEventListener('click', () => {
    if (state.offset + state.limit >= state.total) return;
    state.offset += state.limit;
    loadRows();
  });

  els.importBtn?.addEventListener('click', openImportModal);
  els.importClose?.addEventListener('click', closeImportModal);
  els.importCancel?.addEventListener('click', closeImportModal);
  els.importFile?.addEventListener('change', () => {
    const file = els.importFile.files?.[0];
    if (els.importFileName) els.importFileName.textContent = file?.name || 'Selecionar planilha';
    if (els.importFileMeta) {
      els.importFileMeta.textContent = file
        ? `${formatFileSize(file.size)} · pronto para sincronizar`
        : 'Arquivos XLSX ou XLSM · a coluna Requisition No. é obrigatória';
    }
    if (els.importSubmit) els.importSubmit.disabled = !file;
    setImportStatus('', '');
  });
  els.importSubmit?.addEventListener('click', importRows);

  els.exportBtn?.addEventListener('click', () => {
    if (isAdmin) window.location.href = root.dataset.exportUrl;
  });
  els.deleteSelected?.addEventListener('click', deleteSelectedRows);
  els.clearAllBtn?.addEventListener('click', clearAllRows);

  els.tableContainer?.addEventListener('change', (event) => {
    const input = event.target.closest('.dmsf-row-select');
    if (!isAdmin || !input) return;
    const rowId = Number(input.dataset.rowId || 0);
    if (!rowId) return;
    input.checked ? state.selectedRowIds.add(rowId) : state.selectedRowIds.delete(rowId);
    updateStats();
  });
  els.tableContainer?.addEventListener('click', (event) => {
    const button = event.target.closest('.dmsf-delete-row');
    if (button) deleteRow(Number(button.dataset.rowId || 0));
  });

  loadRows();
});
