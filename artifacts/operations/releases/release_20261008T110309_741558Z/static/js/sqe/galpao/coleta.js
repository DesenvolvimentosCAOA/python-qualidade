(function () {
  const root = document.getElementById('sqe-galpao-coleta-root');
  if (!root) return;

  const idsUrl = root.dataset.idsUrl;
  const entradasUrl = root.dataset.entradasUrl;
  const entradasExportUrl = root.dataset.entradasExportUrl;
  const collectUrl = root.dataset.collectUrl;
  const collectBulkUrl = root.dataset.collectBulkUrl;
  const stockDataUrl = root.dataset.stockDataUrl;
  const addIdUrl = root.dataset.addIdUrl;
  const importUrl = root.dataset.importUrl;
  const exportUrl = root.dataset.exportUrl;
  const isAdmin = root.dataset.isAdmin === 'true';
  const defaultDate = root.dataset.defaultDate || '';
  const initialMode = ['multi', 'unica', 'entradas'].includes(root.dataset.initialMode)
    ? root.dataset.initialMode
    : 'launcher';

  const modeButtons = Array.from(document.querySelectorAll('[data-mode]'));
  const launcherScreen = document.getElementById('coleta-launcher-screen');
  const workspaceScreen = document.getElementById('coleta-workspace-screen');
  const listScreen = document.getElementById('coleta-list-screen');
  const actionScreen = document.getElementById('coleta-action-screen');
  const entradasScreen = document.getElementById('coleta-entradas-screen');
  const workspaceTitle = document.getElementById('coleta-workspace-title');
  const backBtn = document.getElementById('coleta-back-btn');
  const actionBackBtn = document.getElementById('coleta-action-back-btn');
  const singlePanel = document.getElementById('coleta-panel-unica');
  const multiPanel = document.getElementById('coleta-panel-multi');
  const multiActions = document.getElementById('coleta-mode-actions-multi');
  const multiAdvanceBtn = document.getElementById('coleta-multi-advance');
  const selectionCol = document.getElementById('coleta-selection-col');

  const searchInput = document.getElementById('coleta-search');
  const sourceSelect = document.getElementById('coleta-source');
  const pageSizeSelect = document.getElementById('coleta-page-size');
  const totalLabel = document.getElementById('coleta-total');
  const pageLabel = document.getElementById('coleta-page-label');
  const tbody = document.getElementById('coleta-body');
  const firstBtn = document.getElementById('coleta-first');
  const prevBtn = document.getElementById('coleta-prev');
  const nextBtn = document.getElementById('coleta-next');
  const lastBtn = document.getElementById('coleta-last');
  const feedback = document.getElementById('coleta-feedback');
  const checkAll = document.getElementById('coleta-check-all');

  const singleForm = document.getElementById('coleta-single-form');
  const singleSelectionKeyInput = document.getElementById('coleta-single-selection-key');
  const singleSelectionPanel = document.getElementById('coleta-single-selection');
  const singleDateInput = document.getElementById('coleta-date');
  const singleObsInput = document.getElementById('coleta-obs');
  const singleSubmitBtn = document.getElementById('coleta-single-submit');

  const multiForm = document.getElementById('coleta-multi-form');
  const multiSelectedLabel = document.getElementById('coleta-multi-selected-label');
  const multiPreview = document.getElementById('coleta-multi-selection-preview');
  const multiDateInput = document.getElementById('coleta-multi-date');
  const multiObsInput = document.getElementById('coleta-multi-obs');
  const multiSubmitBtn = document.getElementById('coleta-multi-submit');

  const recentList = document.getElementById('coleta-recent-list');
  const entradasSearch = document.getElementById('coleta-entradas-search');
  const entradasSituacao = document.getElementById('coleta-entradas-situacao');
  const entradasPageSize = document.getElementById('coleta-entradas-page-size');
  const entradasTotal = document.getElementById('coleta-entradas-total');
  const entradasPageLabel = document.getElementById('coleta-entradas-page-label');
  const entradasPrev = document.getElementById('coleta-entradas-prev');
  const entradasNext = document.getElementById('coleta-entradas-next');
  const entradasBody = document.getElementById('coleta-entradas-body');
  const entradasFeedback = document.getElementById('coleta-entradas-feedback');
  const entradasExport = document.getElementById('coleta-entradas-export');

  const toolsBtn = document.getElementById('coleta-tools-btn');
  const toolsPopup = document.getElementById('coleta-tools-popup');
  const addIdToolBtn = document.getElementById('coleta-tool-add-id');
  const importToolBtn = document.getElementById('coleta-tool-import');
  const exportToolBtn = document.getElementById('coleta-tool-export');
  const importInput = document.getElementById('coleta-tool-import-input');
  const addIdModal = document.getElementById('coleta-add-id-modal');
  const addIdConfirmBtn = document.getElementById('coleta-add-id-confirm');
  const addIdCancelBtn = document.getElementById('coleta-add-id-cancel');

  let activeMode = initialMode;
  let page = 1;
  let perPage = parseInt(pageSizeSelect?.value || '20', 10);
  let pages = 1;
  let total = 0;
  let currentItems = [];
  let workspaceView = 'list';
  let selectedSingleItem = null;
  let searchTimer = null;
  let entradasTimer = null;
  let entradasPage = 1;
  let entradasPages = 1;
  let entradasRequest = 0;
  const selectedKeys = new Set();
  const selectedItemsMap = new Map();
  const OBS_OPTIONS = [
    'Saldo Transferido',
    'Sem Saldo',
    'Não Movimenta Saldo',
    'Saldo Incompleto',
  ];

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

  function tipoBadge(tipoId) {
    const tipo = String(tipoId || '').trim().toUpperCase();
    if (!tipo) return '<span class="badge badge-ghost badge-xs">—</span>';
    const cls = tipo.includes('LOG') ? 'badge-info' : tipo.includes('REPOS') ? 'badge-warning' : 'badge-ghost';
    return `<span class="badge ${cls} badge-xs">${safeText(tipo)}</span>`;
  }

  function isValidObs(value) {
    return OBS_OPTIONS.includes(String(value || '').trim());
  }

  function setFeedback(message, type) {
    if (!feedback) return;
    if (!message) {
      feedback.className = 'coleta-feedback hidden alert mt-4';
      feedback.textContent = '';
      return;
    }
    const alertType = type === 'error' ? 'alert-error' : type === 'success' ? 'alert-success' : 'alert-info';
    feedback.className = `coleta-feedback alert ${alertType} mt-4`;
    feedback.textContent = message;
  }

  function setToolsPopup(open) {
    if (!toolsBtn || !toolsPopup) return;
    toolsPopup.classList.toggle('hidden', !open);
    toolsBtn.setAttribute('aria-expanded', String(open));
  }

  function updateWorkspaceTitle() {
    if (!workspaceTitle) return;
    if (activeMode === 'entradas') {
      workspaceTitle.textContent = 'Entradas do Galpão';
      return;
    }
    if (activeMode === 'multi') {
      workspaceTitle.textContent = workspaceView === 'action' ? 'Multi-Coleta · Confirmar coleta' : 'Multi-Coleta · Seleção de IDs';
      return;
    }
    workspaceTitle.textContent = workspaceView === 'action' ? 'Coleta Única · Confirmar coleta' : 'Coleta Única · Seleção de ID';
  }

  function setWorkspaceView(view) {
    workspaceView = view === 'action' ? 'action' : 'list';
    listScreen?.classList.toggle('hidden', activeMode === 'entradas' || workspaceView !== 'list');
    actionScreen?.classList.toggle('hidden', activeMode === 'entradas' || workspaceView !== 'action');
    updateWorkspaceTitle();
  }

  function setMode(mode) {
    activeMode = ['multi', 'unica', 'entradas'].includes(mode) ? mode : 'launcher';
    modeButtons.forEach((button) => {
      const selected = button.dataset.mode === activeMode;
      button.classList.toggle('is-active', selected);
      if (button.getAttribute('role') === 'tab') {
        button.classList.toggle('tab-active', selected);
        button.setAttribute('aria-selected', String(selected));
      }
    });
    launcherScreen?.classList.toggle('hidden', activeMode !== 'launcher');
    workspaceScreen?.classList.toggle('hidden', activeMode === 'launcher');
    entradasScreen?.classList.toggle('hidden', activeMode !== 'entradas');
    setWorkspaceView('list');
    singlePanel?.classList.toggle('hidden', activeMode !== 'unica');
    multiPanel?.classList.toggle('hidden', activeMode !== 'multi');
    multiActions?.classList.toggle('hidden', activeMode !== 'multi');
    selectionCol?.classList.toggle('hidden', activeMode !== 'multi');
    if (checkAll) checkAll.checked = false;
    renderRows(currentItems);
    renderSingleSelection();
    updateMultiSelectionUI();
    if (activeMode === 'entradas') loadEntradas();
  }

  function renderEntradas(items) {
    if (!entradasBody) return;
    if (!items.length) {
      entradasBody.innerHTML = '<tr><td colspan="9" class="py-10 text-center text-base-content/55">Nenhuma entrada encontrada para os filtros selecionados.</td></tr>';
      return;
    }
    entradasBody.innerHTML = items.map((item) => {
      const exited = item.situacao === 'saida';
      return `<tr>
        <td class="font-mono text-xs">${safeText(item.id)}</td>
        <td class="whitespace-nowrap">${safeText(emptyText(item.data_entrada))}</td>
        <td class="font-medium">${safeText(emptyText(item.bqr))}</td>
        <td><div class="font-mono text-xs">${safeText(emptyText(item.part_number))}</div><div class="max-w-[300px] truncate text-xs text-base-content/60" title="${safeText(item.part_name || '')}">${safeText(emptyText(item.part_name))}</div></td>
        <td class="text-right tabular-nums">${safeText(emptyText(item.qtde))}</td>
        <td>${safeText(emptyText(item.tipo))}</td>
        <td>${safeText(emptyText(item.endereco))}</td>
        <td><span class="badge badge-sm ${exited ? 'badge-ghost' : 'badge-success'}">${exited ? 'Com saída' : 'Em estoque'}</span>${exited && item.tipo_saida ? `<div class="mt-1 text-xs text-base-content/60">${safeText(item.tipo_saida)}</div>` : ''}</td>
        <td class="whitespace-nowrap">${safeText(emptyText(item.data_saida))}</td>
      </tr>`;
    }).join('');
  }

  async function loadEntradas() {
    if (!entradasUrl || !entradasBody) return;
    const requestNumber = ++entradasRequest;
    const url = new URL(entradasUrl, window.location.origin);
    url.searchParams.set('page', String(entradasPage));
    url.searchParams.set('per_page', entradasPageSize?.value || '20');
    const q = (entradasSearch?.value || '').trim();
    if (q) url.searchParams.set('q', q);
    if (entradasSituacao?.value) url.searchParams.set('situacao', entradasSituacao.value);
    entradasBody.innerHTML = '<tr><td colspan="9" class="py-10 text-center text-base-content/55">Carregando entradas...</td></tr>';
    entradasFeedback?.classList.add('hidden');
    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (requestNumber !== entradasRequest) return;
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar as entradas.');
      entradasPage = Number(payload.page) || 1;
      entradasPages = Number(payload.pages) || 1;
      if (entradasTotal) entradasTotal.textContent = `${formatNumber(payload.total)} entrada(s)`;
      if (entradasPageLabel) entradasPageLabel.textContent = `${entradasPage} / ${entradasPages}`;
      if (entradasPrev) entradasPrev.disabled = entradasPage <= 1;
      if (entradasNext) entradasNext.disabled = entradasPage >= entradasPages;
      renderEntradas(payload.items || []);
    } catch (error) {
      if (requestNumber !== entradasRequest) return;
      entradasBody.innerHTML = '<tr><td colspan="9" class="py-10 text-center text-error">Não foi possível carregar as entradas.</td></tr>';
      if (entradasFeedback) {
        entradasFeedback.textContent = error.message || 'Falha ao carregar as entradas.';
        entradasFeedback.classList.remove('hidden');
      }
    }
  }

  function updatePagination() {
    if (totalLabel) totalLabel.textContent = `${formatNumber(total)} item(ns)`;
    if (pageLabel) pageLabel.textContent = `${page} / ${pages}`;
    if (firstBtn) firstBtn.disabled = page <= 1;
    if (prevBtn) prevBtn.disabled = page <= 1;
    if (nextBtn) nextBtn.disabled = page >= pages;
    if (lastBtn) lastBtn.disabled = page >= pages;
  }

  function renderSingleSelection() {
    if (!singleSelectionPanel) return;
    if (!selectedSingleItem) {
      singleSelectionPanel.innerHTML = '<div>Nenhum item selecionado.</div>';
      if (singleSelectionKeyInput) singleSelectionKeyInput.value = '';
      return;
    }
    if (singleSelectionKeyInput) singleSelectionKeyInput.value = selectedSingleItem.selection_key || '';
    singleSelectionPanel.innerHTML = `
      <div><span class="font-semibold">Origem:</span> ${safeText(emptyText(selectedSingleItem.source_system))}</div>
      <div><span class="font-semibold">BQR:</span> ${safeText(emptyText(selectedSingleItem.bqr))} <span class="text-base-content/60">(${safeText(emptyText(selectedSingleItem.tipo_id))})</span></div>
      <div><span class="font-semibold">PN:</span> ${safeText(emptyText(selectedSingleItem.part_number))}</div>
      <div><span class="font-semibold">Peça:</span> ${safeText(emptyText(selectedSingleItem.part_name))}</div>
      <div><span class="font-semibold">Qtde:</span> ${safeText(emptyText(selectedSingleItem.qtde))}</div>
    `;
  }

  function updateMultiSelectionUI() {
    const selectedItems = Array.from(selectedItemsMap.values());
    if (multiSelectedLabel) {
      multiSelectedLabel.textContent = `${formatNumber(selectedKeys.size)} item(ns) selecionado(s)`;
    }
    if (multiPreview) {
      const lines = selectedItems.map((item) => `${item.source_system} · BQR ${item.bqr || '—'} (${item.tipo_id || '—'}) · ${item.part_number || 'Sem PN'}`);
      multiPreview.textContent = lines.length ? lines.join(' | ') : 'Nenhum item selecionado.';
    }
    if (checkAll) {
      const visibleKeys = currentItems.map((item) => item.selection_key);
      checkAll.checked = activeMode === 'multi' && visibleKeys.length > 0 && visibleKeys.every((key) => selectedKeys.has(key));
    }
    if (multiAdvanceBtn) {
      multiAdvanceBtn.disabled = !(activeMode === 'multi' && selectedKeys.size > 0);
    }
  }

  function renderRows(items) {
    currentItems = items;
    items.forEach((item) => {
      if (selectedKeys.has(item.selection_key)) {
        selectedItemsMap.set(item.selection_key, item);
      }
    });
    if (!tbody) return;
    const colspan = activeMode === 'multi' ? 6 : 5;
    if (!items.length) {
      tbody.innerHTML = `<tr><td colspan="${colspan}" class="text-center py-10 text-base-content/55">Nenhum item disponível para coleta.</td></tr>`;
      updateMultiSelectionUI();
      return;
    }
    tbody.innerHTML = items.map((item) => {
      const checked = selectedKeys.has(item.selection_key) ? 'checked' : '';
      const selectedClass = selectedSingleItem && selectedSingleItem.selection_key === item.selection_key ? 'is-selected' : '';
      const selectionCell = activeMode === 'multi'
        ? `<td class="text-center"><input class="checkbox checkbox-sm coleta-multi-check" type="checkbox" data-selection-key="${safeText(item.selection_key)}" ${checked} /></td>`
        : '';
      return `
        <tr class="hover ${activeMode === 'unica' ? `coleta-row-selectable ${selectedClass}` : ''}" data-selection-key="${safeText(item.selection_key)}">
          ${selectionCell}
          <td>${safeText(emptyText(item.source_system))}</td>
          <td>
            <div class="flex items-center gap-2">
              <span>${safeText(emptyText(item.bqr))}</span>
              ${tipoBadge(item.tipo_id)}
            </div>
          </td>
          <td class="font-mono text-xs">${safeText(emptyText(item.part_number))}</td>
          <td class="max-w-[280px] truncate" title="${safeText(item.part_name || '')}">${safeText(emptyText(item.part_name))}</td>
          <td>${safeText(emptyText(item.qtde))}</td>
        </tr>
      `;
    }).join('');
    updateMultiSelectionUI();
  }

  function renderRecentItems(items) {
    if (!recentList) return;
    if (!items.length) {
      recentList.innerHTML = '<div class="rounded-2xl border border-base-300/50 bg-base-200/30 p-4 text-sm text-base-content/60">Nenhuma movimentação recente encontrada.</div>';
      return;
    }
    recentList.innerHTML = items.map((item) => `
      <article class="rounded-2xl border border-base-300/50 bg-base-200/30 p-4">
        <div class="flex items-start justify-between gap-3">
          <div>
            <p class="text-xs uppercase tracking-[0.18em] text-base-content/45">BQR ${safeText(item.bqr || '—')}</p>
            <h3 class="font-bold mt-1">${safeText(item.part_number || 'Sem PN')}</h3>
            <p class="text-sm text-base-content/65 mt-1">${safeText(item.part_name || 'Sem descrição')}</p>
          </div>
          <span class="badge ${String(item.coletado || '').toUpperCase() === 'SIM' ? 'badge-success' : 'badge-ghost'} badge-sm">${safeText(item.coletado || '—')}</span>
        </div>
        <div class="grid grid-cols-2 gap-2 mt-3 text-xs text-base-content/60">
          <div><span class="font-semibold">BQR:</span> ${safeText(item.bqr || '—')}</div>
          <div><span class="font-semibold">Qtde:</span> ${safeText(item.qtde || '—')}</div>
          <div class="col-span-2"><span class="font-semibold">Data:</span> ${safeText(item.data_coleta || '—')}</div>
        </div>
      </article>
    `).join('');
  }

  async function refreshRecentItems() {
    try {
      const url = new URL(stockDataUrl, window.location.origin);
      url.searchParams.set('page', '1');
      url.searchParams.set('per_page', '6');
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar movimentações recentes.');
      }
      renderRecentItems(payload.items || []);
    } catch (error) {
      if (recentList) {
        recentList.innerHTML = '<div class="rounded-2xl border border-base-300/50 bg-base-200/30 p-4 text-sm text-error">Falha ao carregar movimentações recentes.</div>';
      }
      setFeedback(error.message || 'Falha ao carregar movimentações recentes.', 'error');
    }
  }

  async function loadItems() {
    const q = (searchInput?.value || '').trim();
    const source = sourceSelect?.value || '';
    const url = new URL(idsUrl, window.location.origin);
    url.searchParams.set('page', String(page));
    url.searchParams.set('per_page', String(perPage));
    if (q) url.searchParams.set('q', q);
    if (source) url.searchParams.set('source', source);

    const colspan = activeMode === 'multi' ? 6 : 5;
    tbody.innerHTML = `<tr><td colspan="${colspan}" class="text-center py-10 text-base-content/55">Carregando itens...</td></tr>`;
    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar IDs.');
      }
      total = Number(payload.total || 0);
      pages = Number(payload.pages || 1);
      renderRows(payload.items || []);
      updatePagination();
    } catch (error) {
      tbody.innerHTML = `<tr><td colspan="${colspan}" class="text-center py-10 text-error">Falha ao carregar IDs.</td></tr>`;
      setFeedback(error.message || 'Falha ao carregar IDs.', 'error');
    }
  }

  async function submitSingle(event) {
    event.preventDefault();
    const selectionKey = singleSelectionKeyInput?.value || '';
    const selectedObs = String(singleObsInput?.value || '').trim();
    if (!selectionKey) {
      setFeedback('Selecione um ID para coletar.', 'error');
      return;
    }
    if (!isValidObs(selectedObs)) {
      setFeedback('Selecione uma observação válida.', 'error');
      return;
    }

    singleSubmitBtn.disabled = true;
    setFeedback('', 'info');
    try {
      const response = await fetch(collectUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({
          selection_key: selectionKey,
          obs_transferencia: selectedObs,
        }),
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao coletar ID.');
      }
      selectedSingleItem = null;
      if (singleSelectionKeyInput) singleSelectionKeyInput.value = '';
      if (singleDateInput) singleDateInput.value = defaultDate;
      if (singleObsInput) singleObsInput.value = '';
      renderSingleSelection();
      setWorkspaceView('list');
      setFeedback(payload.message || 'ID coletado com sucesso.', 'success');
      page = 1;
      await Promise.all([loadItems(), refreshRecentItems()]);
    } catch (error) {
      setFeedback(error.message || 'Falha ao coletar ID.', 'error');
    } finally {
      singleSubmitBtn.disabled = false;
    }
  }

  async function submitMulti(event) {
    event.preventDefault();
    const selectionKeys = Array.from(selectedKeys);
    const selectedObs = String(multiObsInput?.value || '').trim();
    if (!selectionKeys.length) {
      setFeedback('Selecione ao menos um ID para coleta.', 'error');
      return;
    }
    if (!isValidObs(selectedObs)) {
      setFeedback('Selecione uma observação válida.', 'error');
      return;
    }

    multiSubmitBtn.disabled = true;
    setFeedback('', 'info');
    try {
      const response = await fetch(collectBulkUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({
          selection_keys: selectionKeys,
          obs_transferencia: selectedObs,
        }),
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao coletar IDs.');
      }
      selectedKeys.clear();
      selectedItemsMap.clear();
      if (checkAll) checkAll.checked = false;
      if (multiDateInput) multiDateInput.value = defaultDate;
      if (multiObsInput) multiObsInput.value = '';
      updateMultiSelectionUI();
      setWorkspaceView('list');
      setFeedback(payload.message || 'IDs coletados com sucesso.', 'success');
      page = 1;
      await Promise.all([loadItems(), refreshRecentItems()]);
    } catch (error) {
      setFeedback(error.message || 'Falha ao coletar IDs.', 'error');
    } finally {
      multiSubmitBtn.disabled = false;
    }
  }

  async function addId() {
    try {
      const response = await fetch(addIdUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({}),
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao adicionar ID.');
      }
      if (addIdModal?.close) addIdModal.close();
      setToolsPopup(false);
      setFeedback(payload.message || 'ID adicionado com sucesso.', 'success');
      await refreshRecentItems();
    } catch (error) {
      setFeedback(error.message || 'Falha ao adicionar ID.', 'error');
    }
  }

  async function importWorkbook(file) {
    const formData = new FormData();
    formData.append('file', file);
    try {
      const response = await fetch(importUrl, {
        method: 'POST',
        body: formData,
        headers: { Accept: 'application/json' },
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha na importação.');
      }
      setToolsPopup(false);
      setFeedback(`${payload.message} Inseridos: ${formatNumber(payload.inserted)}. Atualizados: ${formatNumber(payload.updated)}.`, 'success');
      await refreshRecentItems();
    } catch (error) {
      setFeedback(error.message || 'Falha na importação.', 'error');
    } finally {
      if (importInput) importInput.value = '';
    }
  }

  tbody?.addEventListener('click', (event) => {
    if (activeMode !== 'unica') return;
    const row = event.target.closest('tr[data-selection-key]');
    if (!row) return;
    const key = row.dataset.selectionKey || '';
    selectedSingleItem = currentItems.find((item) => item.selection_key === key) || null;
    renderRows(currentItems);
    renderSingleSelection();
    if (selectedSingleItem) {
      setWorkspaceView('action');
    }
  });

  tbody?.addEventListener('change', (event) => {
    if (activeMode !== 'multi') return;
    const checkbox = event.target.closest('.coleta-multi-check');
    if (!checkbox) return;
    const key = checkbox.dataset.selectionKey || '';
    if (!key) return;
    if (checkbox.checked) {
      selectedKeys.add(key);
      const item = currentItems.find((currentItem) => currentItem.selection_key === key);
      if (item) selectedItemsMap.set(key, item);
    } else {
      selectedKeys.delete(key);
      selectedItemsMap.delete(key);
    }
    updateMultiSelectionUI();
  });

  checkAll?.addEventListener('change', () => {
    if (activeMode !== 'multi') return;
    currentItems.forEach((item) => {
      if (checkAll.checked) {
        selectedKeys.add(item.selection_key);
        selectedItemsMap.set(item.selection_key, item);
      } else {
        selectedKeys.delete(item.selection_key);
        selectedItemsMap.delete(item.selection_key);
      }
    });
    renderRows(currentItems);
  });

  multiAdvanceBtn?.addEventListener('click', () => {
    if (activeMode !== 'multi') return;
    if (!selectedKeys.size) {
      setFeedback('Selecione ao menos um ID para continuar.', 'error');
      return;
    }
    setFeedback('', 'info');
    setWorkspaceView('action');
  });

  actionBackBtn?.addEventListener('click', () => {
    setWorkspaceView('list');
  });

  searchInput?.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      page = 1;
      loadItems();
    }, 220);
  });

  entradasSearch?.addEventListener('input', () => {
    clearTimeout(entradasTimer);
    entradasTimer = window.setTimeout(() => { entradasPage = 1; loadEntradas(); }, 220);
  });
  entradasSituacao?.addEventListener('change', () => { entradasPage = 1; loadEntradas(); });
  entradasPageSize?.addEventListener('change', () => { entradasPage = 1; loadEntradas(); });
  entradasPrev?.addEventListener('click', () => { if (entradasPage > 1) { entradasPage -= 1; loadEntradas(); } });
  entradasNext?.addEventListener('click', () => { if (entradasPage < entradasPages) { entradasPage += 1; loadEntradas(); } });
  entradasExport?.addEventListener('click', () => {
    if (!entradasExportUrl) return;
    const url = new URL(entradasExportUrl, window.location.origin);
    const q = (entradasSearch?.value || '').trim();
    if (q) url.searchParams.set('q', q);
    if (entradasSituacao?.value) url.searchParams.set('situacao', entradasSituacao.value);
    window.location.href = url.toString();
  });

  sourceSelect?.addEventListener('change', () => {
    page = 1;
    loadItems();
  });

  pageSizeSelect?.addEventListener('change', () => {
    perPage = parseInt(pageSizeSelect.value || '20', 10);
    page = 1;
    loadItems();
  });

  firstBtn?.addEventListener('click', () => {
    if (page <= 1) return;
    page = 1;
    loadItems();
  });
  prevBtn?.addEventListener('click', () => {
    if (page <= 1) return;
    page -= 1;
    loadItems();
  });
  nextBtn?.addEventListener('click', () => {
    if (page >= pages) return;
    page += 1;
    loadItems();
  });
  lastBtn?.addEventListener('click', () => {
    if (page >= pages) return;
    page = pages;
    loadItems();
  });

  singleForm?.addEventListener('submit', submitSingle);
  multiForm?.addEventListener('submit', submitMulti);

  modeButtons.forEach((button) => {
    button.addEventListener('click', () => {
      setMode(button.dataset.mode || 'unica');
      setFeedback('', 'info');
    });
  });

  backBtn?.addEventListener('click', () => {
    setMode('launcher');
    setFeedback('', 'info');
  });

  if (isAdmin) {
    toolsBtn?.addEventListener('click', () => {
      const isOpen = !toolsPopup.classList.contains('hidden');
      setToolsPopup(!isOpen);
    });

    document.addEventListener('click', (event) => {
      if (!toolsPopup || !toolsBtn) return;
      if (toolsPopup.classList.contains('hidden')) return;
      const insidePopup = toolsPopup.contains(event.target);
      const insideButton = toolsBtn.contains(event.target);
      if (!insidePopup && !insideButton) {
        setToolsPopup(false);
      }
    });

    addIdToolBtn?.addEventListener('click', () => {
      setToolsPopup(false);
      if (addIdModal?.showModal) addIdModal.showModal();
    });

    exportToolBtn?.addEventListener('click', () => {
      setToolsPopup(false);
      window.location.href = exportUrl;
    });

    importToolBtn?.addEventListener('click', () => {
      importInput?.click();
    });

    importInput?.addEventListener('change', () => {
      const file = importInput.files && importInput.files[0];
      if (!file) return;
      importWorkbook(file);
    });

    addIdConfirmBtn?.addEventListener('click', addId);
    addIdCancelBtn?.addEventListener('click', () => {
      if (addIdModal?.close) addIdModal.close();
    });
  }

  if (singleDateInput) singleDateInput.value = defaultDate;
  if (multiDateInput) multiDateInput.value = defaultDate;
  renderSingleSelection();
  updateMultiSelectionUI();
  setMode(activeMode);
  Promise.all([loadItems(), refreshRecentItems()]);
})();
