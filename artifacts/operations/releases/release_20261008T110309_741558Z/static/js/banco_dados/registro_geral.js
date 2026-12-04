(function () {
  const root = document.getElementById('registro-geral-root');
  if (!root) return;
  const canManageTools = root.dataset.canManageTools === 'true';

  const els = {
    catalog: document.getElementById('rg-catalog'),
    feedback: document.getElementById('rg-feedback'),
    search: document.getElementById('rg-catalog-search'),
    reload: document.getElementById('rg-reload-catalog'),
    statsSystems: document.getElementById('rg-stats-systems'),
    statsTables: document.getElementById('rg-stats-tables'),
    statsRows: document.getElementById('rg-stats-rows'),
    tableModal: document.getElementById('rg-table-modal'),
    editModal: document.getElementById('rg-edit-modal'),
    activeSystemBadge: document.getElementById('rg-active-system-badge'),
    activeTableTitle: document.getElementById('rg-active-table-title'),
    activeTableMeta: document.getElementById('rg-active-table-meta'),
    rowSearch: document.getElementById('rg-row-search'),
    toolsDropdown: document.getElementById('rg-tools-dropdown'),
    toolsButton: document.getElementById('rg-tools-button'),
    exportTable: document.getElementById('rg-export-table'),
    importTableItem: document.getElementById('rg-import-table-item'),
    importTable: document.getElementById('rg-import-table'),
    importFile: document.getElementById('rg-import-file'),
    refreshTable: document.getElementById('rg-refresh-table'),
    clearTable: document.getElementById('rg-clear-table'),
    deleteSelected: document.getElementById('rg-delete-selected'),
    closeTable: document.getElementById('rg-close-table'),
    tableTotalBadge: document.getElementById('rg-table-total-badge'),
    tableSelectedBadge: document.getElementById('rg-table-selected-badge'),
    tableContainer: document.getElementById('rg-table-container'),
    prevPage: document.getElementById('rg-prev-page'),
    nextPage: document.getElementById('rg-next-page'),
    editForm: document.getElementById('rg-edit-form'),
    editMeta: document.getElementById('rg-edit-meta'),
    editFeedback: document.getElementById('rg-edit-feedback'),
    saveEdit: document.getElementById('rg-save-edit'),
  };

  const state = {
    systems: [],
    catalogQuery: '',
    activeSystem: null,
    activeSystemLabel: '',
    activeTable: null,
    rows: [],
    columns: [],
    total: 0,
    limit: 50,
    offset: 0,
    rowQuery: '',
    selectedRowIds: new Set(),
    editingRowId: null,
    editingRow: null,
  };

  function showToast(kind, message) {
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
    const tone = kind === 'error' ? 'alert-error' : kind === 'warning' ? 'alert-warning' : 'alert-info';
    els.feedback.className = `alert ${tone}`;
    els.feedback.textContent = message;
  }

  function setEditFeedback(kind, message) {
    if (!els.editFeedback) return;
    if (!message) {
      els.editFeedback.className = 'hidden alert mt-4';
      els.editFeedback.textContent = '';
      return;
    }
    const tone = kind === 'error' ? 'alert-error' : 'alert-info';
    els.editFeedback.className = `alert ${tone} mt-4`;
    els.editFeedback.textContent = message;
  }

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

  function buildUrl(template, system, table, rowId) {
    let url = template.replace('__SYSTEM__', encodeURIComponent(system)).replace('__TABLE__', encodeURIComponent(table));
    if (typeof rowId === 'number') {
      url = url.replace(/\/0$/, `/${rowId}`);
    }
    return url;
  }

  function syncTableActions() {
    if (els.toolsDropdown) {
      els.toolsDropdown.classList.toggle('hidden', !canManageTools);
    }
    if (els.importTableItem) {
      els.importTableItem.classList.toggle('hidden', !canManageTools);
    }
  }

  async function requestJson(url, options) {
    const response = await fetch(url, {
      headers: {
        'Content-Type': 'application/json',
        ...(options && options.headers ? options.headers : {}),
      },
      ...options,
    });
    let payload = null;
    try {
      payload = await response.json();
    } catch (error) {
      payload = null;
    }
    if (!response.ok || !payload || payload.ok === false) {
      const message = payload && payload.error ? payload.error : `Falha na operação (${response.status}).`;
      throw new Error(message);
    }
    return payload;
  }

  function filteredSystems() {
    const term = state.catalogQuery.trim().toLowerCase();
    if (!term) return state.systems;
    return state.systems
      .map((system) => {
        const tables = (system.tables || []).filter((table) => {
          const tableName = String(table.name || '').toLowerCase();
          return tableName.includes(term) || String(system.label || '').toLowerCase().includes(term) || String(system.system || '').toLowerCase().includes(term);
        });
        const systemMatch = String(system.label || '').toLowerCase().includes(term) || String(system.system || '').toLowerCase().includes(term);
        if (systemMatch) return system;
        if (!tables.length) return null;
        return { ...system, tables };
      })
      .filter(Boolean);
  }

  function renderCatalog() {
    const systems = filteredSystems();
    const totalSystems = state.systems.length;
    const totalTables = state.systems.reduce((sum, system) => sum + (system.tables || []).length, 0);
    const totalRows = state.systems.reduce(
      (sum, system) => sum + (system.tables || []).reduce((inner, table) => inner + Number(table.count || 0), 0),
      0,
    );

    if (els.statsSystems) els.statsSystems.textContent = formatNumber(totalSystems);
    if (els.statsTables) els.statsTables.textContent = formatNumber(totalTables);
    if (els.statsRows) els.statsRows.textContent = formatNumber(totalRows);

    if (!systems.length) {
      els.catalog.innerHTML = `
        <div class="rounded-2xl border border-dashed border-base-300 bg-base-100 p-10 text-center text-base-content/65">
          <div class="mx-auto grid h-14 w-14 place-items-center rounded-xl bg-base-200">
            <span class="material-icons text-4xl">search_off</span>
          </div>
          <p class="mt-3 font-semibold">Nenhuma tabela encontrada para o filtro atual.</p>
        </div>
      `;
      return;
    }

    els.catalog.innerHTML = systems
      .map((system) => {
        const tables = system.tables || [];
        return `
          <section class="rounded-2xl border border-base-300 bg-base-100 p-4 shadow-sm">
            <div class="space-y-4">
              <div class="flex flex-col gap-2 xl:flex-row xl:items-center xl:justify-between">
                <div>
                  <div class="flex flex-wrap items-center gap-2">
                    <span class="grid h-10 w-10 place-items-center rounded-xl bg-primary/10 text-primary">
                      <span class="material-icons text-xl">dns</span>
                    </span>
                    <h2 class="text-xl font-black m-0">${escapeHtml(system.label || system.system)}</h2>
                    <span class="badge badge-outline font-mono">${escapeHtml(system.system)}</span>
                  </div>
                  <p class="text-sm text-base-content/65 mt-1">${formatNumber(tables.length)} tabela(s) detectada(s) neste sistema.</p>
                </div>
              </div>
              <div class="grid grid-cols-1 md:grid-cols-2 2xl:grid-cols-3 gap-3">
                ${tables
                  .map(
                    (table) => `
                    <article class="rounded-xl border border-base-300 bg-base-200/40 p-4 transition hover:border-primary/40 hover:bg-base-200/70">
                      <div class="flex items-start justify-between gap-3">
                        <div class="min-w-0">
                          <p class="font-mono text-sm font-semibold break-all">${escapeHtml(table.name)}</p>
                          <p class="text-sm text-base-content/60 mt-1">${formatNumber(table.count || 0)} linha(s)</p>
                        </div>
                        <div class="flex flex-wrap items-center justify-end gap-2">
                          <button
                            type="button"
                            class="btn btn-sm btn-primary gap-1 rg-open-table"
                            data-system="${escapeHtml(system.system)}"
                            data-system-label="${escapeHtml(system.label || system.system)}"
                            data-table="${escapeHtml(table.name)}"
                          ><span class="material-icons text-base">open_in_new</span>Abrir</button>
                        </div>
                      </div>
                    </article>
                  `,
                  )
                  .join('')}
              </div>
            </div>
          </section>
        `;
      })
      .join('');
  }

  async function loadCatalog() {
    setFeedback('', '');
    els.catalog.innerHTML = `
        <div class="rounded-2xl border border-base-300 bg-base-100 p-10 text-center text-base-content/65 shadow-sm">
          <div class="mx-auto space-y-2">
            <span class="loading loading-spinner loading-md"></span>
            <p>Carregando catálogo de bancos...</p>
          </div>
        </div>
    `;
    try {
      const payload = await requestJson(root.dataset.catalogUrl);
      state.systems = payload.systems || [];
      renderCatalog();
    } catch (error) {
      setFeedback('error', error.message || 'Não foi possível carregar o catálogo.');
      els.catalog.innerHTML = `
        <div class="rounded-2xl border border-error/30 bg-error/10 p-10 text-center text-error">
          <div class="mx-auto space-y-2">
            <span class="material-icons text-4xl">error</span>
            <p>${escapeHtml(error.message || 'Não foi possível carregar o catálogo.')}</p>
          </div>
        </div>
      `;
    }
  }

  function updateTableBadges() {
    if (els.tableTotalBadge) {
      const start = state.total ? state.offset + 1 : 0;
      const end = Math.min(state.offset + state.limit, state.total);
      els.tableTotalBadge.textContent = `${formatNumber(state.total)} linha(s) • ${formatNumber(start)}-${formatNumber(end)}`;
    }
    const selected = state.selectedRowIds.size;
    if (els.tableSelectedBadge) {
      els.tableSelectedBadge.textContent = `${formatNumber(selected)} selecionada(s)`;
      els.tableSelectedBadge.classList.toggle('hidden', selected === 0);
    }
    if (els.deleteSelected) {
      els.deleteSelected.disabled = selected === 0;
    }
    if (els.prevPage) {
      els.prevPage.disabled = state.offset <= 0;
    }
    if (els.nextPage) {
      els.nextPage.disabled = state.offset + state.limit >= state.total;
    }
  }

  function renderRowsTable() {
    if (!state.activeTable) {
      els.tableContainer.innerHTML = '';
      return;
    }

    const columns = state.columns || [];
    const rows = state.rows || [];

    if (!rows.length) {
      const emptyCols = Math.max(columns.length + 3, 4);
      els.tableContainer.innerHTML = `
        <table class="table table-sm table-zebra w-full">
          <thead>
            <tr>
              <th class="w-12 text-center">
                <input id="rg-select-all" type="checkbox" class="checkbox checkbox-sm" ${rows.length ? '' : 'disabled'}>
              </th>
              <th class="w-24 text-xs uppercase tracking-wide text-base-content/50">ROWID</th>
              ${columns.map((column) => `<th>${escapeHtml(column)}</th>`).join('')}
              <th class="w-24 text-right text-xs uppercase tracking-wide text-base-content/50">Ações</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td colspan="${emptyCols}" class="py-10 text-center text-base-content/60">Nenhuma linha encontrada para esta tabela.</td>
            </tr>
          </tbody>
        </table>
      `;
      updateTableBadges();
      return;
    }

    els.tableContainer.innerHTML = `
      <table class="table table-sm table-zebra w-full">
        <thead>
          <tr>
            <th class="w-12 text-center">
              <input id="rg-select-all" type="checkbox" class="checkbox checkbox-sm">
            </th>
            <th class="w-24 text-xs uppercase tracking-wide text-base-content/50">ROWID</th>
            ${columns.map((column) => `<th>${escapeHtml(column)}</th>`).join('')}
            <th class="w-24 text-right text-xs uppercase tracking-wide text-base-content/50">Ações</th>
          </tr>
        </thead>
        <tbody>
          ${rows
            .map((row) => {
              const rowId = Number(row._row_id);
              const selected = state.selectedRowIds.has(rowId) ? 'checked' : '';
              return `
                <tr data-row-id="${rowId}">
                  <td class="text-center">
                    <input type="checkbox" class="checkbox checkbox-sm rg-row-select" data-row-id="${rowId}" ${selected}>
                  </td>
                  <td class="font-mono text-xs">${rowId}</td>
                  ${columns
                    .map((column) => {
                      const value = row[column];
                      const text = value === null || value === undefined ? '' : String(value);
                      return `<td class="max-w-[18rem] whitespace-pre-wrap break-words text-sm">${escapeHtml(text)}</td>`;
                    })
                    .join('')}
                  <td>
                    <div class="flex items-center justify-end gap-2">
                      <button type="button" class="btn btn-xs btn-outline gap-1 rg-edit-row" data-row-id="${rowId}">
                        <span class="material-icons text-sm">edit</span>
                        Editar
                      </button>
                    </div>
                  </td>
                </tr>
              `;
            })
            .join('')}
        </tbody>
      </table>
    `;

    const selectAll = document.getElementById('rg-select-all');
    if (selectAll) {
      const visibleRowIds = rows.map((row) => Number(row._row_id)).filter(Boolean);
      const allSelected = visibleRowIds.length > 0 && visibleRowIds.every((rowId) => state.selectedRowIds.has(rowId));
      selectAll.checked = allSelected;
      selectAll.addEventListener('change', () => {
        if (selectAll.checked) {
          visibleRowIds.forEach((rowId) => state.selectedRowIds.add(rowId));
        } else {
          visibleRowIds.forEach((rowId) => state.selectedRowIds.delete(rowId));
        }
        renderRowsTable();
      });
    }

    updateTableBadges();
  }

  async function loadTableRows() {
    if (!state.activeSystem || !state.activeTable) return;
    els.tableContainer.innerHTML = `
      <div class="h-full min-h-[18rem] grid place-items-center text-base-content/65">
        <div class="text-center space-y-2">
          <span class="loading loading-spinner loading-md"></span>
          <p>Carregando linhas da tabela...</p>
        </div>
      </div>
    `;
    updateTableBadges();

    try {
      const url = new URL(buildUrl(root.dataset.rowsUrlTemplate, state.activeSystem, state.activeTable), window.location.origin);
      url.searchParams.set('limit', String(state.limit));
      url.searchParams.set('offset', String(state.offset));
      if (state.rowQuery.trim()) {
        url.searchParams.set('q', state.rowQuery.trim());
      }
      const payload = await requestJson(url.toString(), { headers: {} });
      state.rows = payload.items || [];
      state.columns = payload.columns || [];
      state.total = Number(payload.total || 0);
      if (els.activeSystemBadge) els.activeSystemBadge.textContent = state.activeSystemLabel || state.activeSystem;
      if (els.activeTableTitle) els.activeTableTitle.textContent = state.activeTable;
      if (els.activeTableMeta) {
        els.activeTableMeta.textContent = `${formatNumber(state.total)} linha(s) encontradas • Página ${formatNumber(Math.floor(state.offset / state.limit) + 1)}`;
      }
      syncTableActions();
      renderRowsTable();
    } catch (error) {
      els.tableContainer.innerHTML = `
        <div class="h-full min-h-[18rem] grid place-items-center text-error">
          <div class="text-center space-y-2 px-6">
            <span class="material-icons text-4xl">error</span>
            <p>${escapeHtml(error.message || 'Não foi possível carregar a tabela.')}</p>
          </div>
        </div>
      `;
      showToast('error', error.message || 'Não foi possível carregar a tabela.');
    }
  }

  function openTable(system, systemLabel, table) {
    state.activeSystem = system;
    state.activeSystemLabel = systemLabel;
    state.activeTable = table;
    state.offset = 0;
    state.rowQuery = '';
    state.rows = [];
    state.columns = [];
    state.total = 0;
    state.selectedRowIds = new Set();
    if (els.rowSearch) els.rowSearch.value = '';
    syncTableActions();
    els.tableModal.showModal();
    loadTableRows();
  }

  function getRowById(rowId) {
    return (state.rows || []).find((row) => Number(row._row_id) === Number(rowId)) || null;
  }

  function renderEditForm() {
    if (!state.editingRow || !els.editForm) return;
    setEditFeedback('', '');
    els.editMeta.textContent = `${state.activeTable} • rowid ${state.editingRowId}`;
    els.editForm.innerHTML = state.columns
      .map((column) => {
        const value = state.editingRow[column];
        const text = value === null || value === undefined ? '' : String(value);
        const multiline = text.length > 120 || text.includes('\n');
        return `
          <label class="form-control ${multiline ? 'md:col-span-2' : ''}">
            <div class="label"><span class="label-text">${escapeHtml(column)}</span></div>
            ${
              multiline
                ? `<textarea class="textarea textarea-bordered rg-edit-input" rows="4" data-column="${escapeHtml(column)}">${escapeHtml(text)}</textarea>`
                : `<input class="input input-bordered rg-edit-input" data-column="${escapeHtml(column)}" value="${escapeHtml(text)}" />`
            }
          </label>
        `;
      })
      .join('');
  }

  function openEditModal(rowId) {
    const row = getRowById(rowId);
    if (!row) {
      showToast('error', 'Linha não encontrada na página atual.');
      return;
    }
    state.editingRowId = Number(rowId);
    state.editingRow = row;
    renderEditForm();
    els.editModal.showModal();
  }

  async function saveEdit() {
    if (!state.activeSystem || !state.activeTable || !state.editingRowId) return;
    const payload = {};
    els.editForm.querySelectorAll('.rg-edit-input').forEach((input) => {
      payload[input.dataset.column] = input.value;
    });
    try {
      setEditFeedback('', '');
      await requestJson(buildUrl(root.dataset.updateUrlTemplate, state.activeSystem, state.activeTable, state.editingRowId), {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
      showToast('success', 'Linha atualizada.');
      els.editModal.close();
      await loadTableRows();
      await loadCatalog();
    } catch (error) {
      setEditFeedback('error', error.message || 'Não foi possível salvar a edição.');
    }
  }

  async function deleteRow(rowId) {
    if (!state.activeSystem || !state.activeTable) return;
    const confirmed = window.confirm(`Excluir a linha ${rowId} da tabela ${state.activeTable}?`);
    if (!confirmed) return;
    try {
      await requestJson(buildUrl(root.dataset.deleteUrlTemplate, state.activeSystem, state.activeTable, Number(rowId)), {
        method: 'DELETE',
      });
      state.selectedRowIds.delete(Number(rowId));
      showToast('success', `Linha ${rowId} excluída.`);
      await loadTableRows();
      await loadCatalog();
    } catch (error) {
      showToast('error', error.message || 'Não foi possível excluir a linha.');
    }
  }

  async function deleteSelectedRows() {
    if (!state.activeSystem || !state.activeTable || !state.selectedRowIds.size) return;
    const rowIds = Array.from(state.selectedRowIds.values());
    const confirmed = window.confirm(`Excluir ${rowIds.length} linha(s) selecionada(s) de ${state.activeTable}?`);
    if (!confirmed) return;
    try {
      const payload = await requestJson(buildUrl(root.dataset.bulkDeleteUrlTemplate, state.activeSystem, state.activeTable), {
        method: 'POST',
        body: JSON.stringify({ row_ids: rowIds }),
      });
      state.selectedRowIds = new Set();
      showToast('success', `${payload.deleted || 0} linha(s) excluída(s).`);
      await loadTableRows();
      await loadCatalog();
    } catch (error) {
      showToast('error', error.message || 'Não foi possível excluir as linhas selecionadas.');
    }
  }

  async function clearTableFromCard(system, table) {
    if (!canManageTools || !root.dataset.clearUrlTemplate) return;
    const confirmed = window.confirm(
      `Limpar TODA a tabela ${table} do sistema ${system}? Esta ação remove todas as linhas e não pode ser desfeita.`,
    );
    if (!confirmed) return;
    try {
      const payload = await requestJson(buildUrl(root.dataset.clearUrlTemplate, system, table), {
        method: 'POST',
        body: JSON.stringify({}),
      });
      showToast('success', `Tabela ${table} limpa. ${payload.deleted || 0} linha(s) removida(s).`);
      await loadCatalog();
      if (state.activeSystem === system && state.activeTable === table) {
        state.selectedRowIds = new Set();
        state.offset = 0;
        await loadTableRows();
      }
    } catch (error) {
      showToast('error', error.message || 'Não foi possível limpar a tabela.');
    }
  }

  function exportActiveTable() {
    if (!state.activeSystem || !state.activeTable) return;
    window.location.href = buildUrl(root.dataset.exportUrlTemplate, state.activeSystem, state.activeTable);
  }

  async function importActiveTable(file) {
    if (!file || !canManageTools || !state.activeSystem || !state.activeTable) return;
    const formData = new FormData();
    formData.append('file', file);
    if (els.importTable) els.importTable.disabled = true;
    try {
      const response = await fetch(buildUrl(root.dataset.importUrlTemplate, state.activeSystem, state.activeTable), {
        method: 'POST',
        body: formData,
        credentials: 'same-origin',
      });
      let payload = null;
      try {
        payload = await response.json();
      } catch (error) {
        payload = null;
      }
      if (!response.ok || !payload || payload.ok === false) {
        const message = payload && payload.error ? payload.error : `Falha na importação (${response.status}).`;
        throw new Error(message);
      }
      const matched = Array.isArray(payload.matched_columns) && payload.matched_columns.length
        ? ` Colunas: ${payload.matched_columns.length}.`
        : '';
      showToast('success', `Importação concluída. Novas: ${payload.created || 0}. Ignoradas: ${payload.skipped || 0}.${matched}`);
      await loadTableRows();
      await loadCatalog();
    } finally {
      if (els.importTable) els.importTable.disabled = false;
    }
  }

  let catalogTimer = null;
  let rowTimer = null;

  els.search.addEventListener('input', () => {
    clearTimeout(catalogTimer);
    catalogTimer = window.setTimeout(() => {
      state.catalogQuery = els.search.value || '';
      renderCatalog();
    }, 140);
  });

  els.reload.addEventListener('click', () => {
    loadCatalog();
  });

  els.catalog.addEventListener('click', (event) => {
    const button = event.target.closest('.rg-open-table');
    if (!button) return;
    openTable(button.dataset.system, button.dataset.systemLabel, button.dataset.table);
  });

  els.closeTable.addEventListener('click', () => {
    els.tableModal.close();
  });

  els.refreshTable.addEventListener('click', () => {
    loadTableRows();
  });

  if (els.exportTable) {
    els.exportTable.addEventListener('click', () => {
      exportActiveTable();
    });
  }

  if (els.importTable) {
    els.importTable.addEventListener('click', () => {
      if (els.importFile) els.importFile.click();
    });
  }

  if (els.importFile) {
    els.importFile.addEventListener('change', () => {
      const file = els.importFile.files && els.importFile.files[0] ? els.importFile.files[0] : null;
      if (!file) return;
      importActiveTable(file)
        .catch((error) => {
          showToast('error', error.message || 'Não foi possível importar o arquivo.');
        })
        .finally(() => {
          els.importFile.value = '';
        });
    });
  }

  els.rowSearch.addEventListener('input', () => {
    clearTimeout(rowTimer);
    rowTimer = window.setTimeout(() => {
      state.rowQuery = els.rowSearch.value || '';
      state.offset = 0;
      loadTableRows();
    }, 180);
  });

  els.prevPage.addEventListener('click', () => {
    state.offset = Math.max(0, state.offset - state.limit);
    loadTableRows();
  });

  els.nextPage.addEventListener('click', () => {
    if (state.offset + state.limit >= state.total) return;
    state.offset += state.limit;
    loadTableRows();
  });

  if (els.deleteSelected) {
    els.deleteSelected.addEventListener('click', () => {
      deleteSelectedRows();
    });
  }

  els.tableContainer.addEventListener('change', (event) => {
    const input = event.target.closest('.rg-row-select');
    if (!input) return;
    const rowId = Number(input.dataset.rowId);
    if (!rowId) return;
    if (input.checked) {
      state.selectedRowIds.add(rowId);
    } else {
      state.selectedRowIds.delete(rowId);
    }
    updateTableBadges();
  });

  els.tableContainer.addEventListener('click', (event) => {
    const editButton = event.target.closest('.rg-edit-row');
    if (editButton) {
      openEditModal(Number(editButton.dataset.rowId));
    }
  });

  if (els.clearTable) {
    els.clearTable.addEventListener('click', () => {
      if (!state.activeSystem || !state.activeTable) return;
      clearTableFromCard(state.activeSystem, state.activeTable);
    });
  }

  els.saveEdit.addEventListener('click', () => {
    saveEdit();
  });

  loadCatalog();
})();
