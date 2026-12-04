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
  let lastLoadFailed = false;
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
    if (!tipo) return '';
    const cls = tipo.includes('LOG') ? 'badge-info' : tipo.includes('REPOS') ? 'badge-warning' : 'badge-ghost';
    return `<span class="badge ${cls} badge-sm rq-type">${safeText(tipo)}</span>`;
  }

  function isValidObs(value) {
    return OBS_OPTIONS.includes(String(value || '').trim());
  }

  function setFeedback(message, type) {
    if (!feedback) return;
    if (!message) {
      feedback.className = 'hidden alert cl-feedback';
      feedback.textContent = '';
      return;
    }
    const alertType = type === 'error' ? 'alert-error' : type === 'success' ? 'alert-success' : 'alert-info';
    feedback.className = `alert ${alertType} cl-feedback`;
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
      workspaceTitle.textContent = workspaceView === 'action' ? 'Multi-Coleta · 2. Confirmar' : 'Multi-Coleta · 1. Selecionar IDs';
      return;
    }
    workspaceTitle.textContent = workspaceView === 'action' ? 'Coleta Única · 2. Confirmar' : 'Coleta Única · 1. Escolher ID';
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
    if (checkAll) checkAll.checked = false;
    renderRows(currentItems);
    renderSingleSelection();
    updateMultiSelectionUI();
    if (activeMode === 'entradas') loadEntradas();
  }

  function renderEntradas(items) {
    if (!entradasBody) return;
    if (!items.length) {
      entradasBody.innerHTML = '<tr><td colspan="9" class="rq-empty"><i class="bi bi-inbox" aria-hidden="true"></i>Nenhuma entrada encontrada para os filtros selecionados.</td></tr>';
      return;
    }
    entradasBody.innerHTML = items.map((item) => {
      const exited = item.situacao === 'saida';
      return `<tr class="${exited ? 'is-muted' : ''}">
        <td class="rq-col-num rq-mono">${safeText(item.id)}</td>
        <td class="whitespace-nowrap">${safeText(emptyText(item.data_entrada))}</td>
        <td><span class="rq-mono">${safeText(emptyText(item.bqr))}</span></td>
        <td><span class="rq-mono">${safeText(emptyText(item.part_number))}</span><span class="rq-sub rq-clamp" title="${safeText(item.part_name || '')}">${safeText(item.part_name || '')}</span></td>
        <td class="rq-col-num">${safeText(emptyText(item.qtde))}</td>
        <td>${tipoBadge(item.tipo) || '—'}</td>
        <td>${safeText(emptyText(item.endereco))}</td>
        <td><span class="badge badge-sm gap-1 ${exited ? 'badge-ghost' : 'badge-success'}"><i class="bi ${exited ? 'bi-box-arrow-right' : 'bi-box-seam'}" aria-hidden="true"></i>${exited ? 'Com saída' : 'Em estoque'}</span>${exited && item.tipo_saida ? `<span class="rq-sub">${safeText(item.tipo_saida)}</span>` : ''}</td>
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
    if (!entradasBody.querySelector('td.rq-mono')) entradasBody.innerHTML = '<tr><td colspan="9" class="rq-empty"><span class="loading loading-spinner loading-sm"></span></td></tr>';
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
      entradasBody.innerHTML = '<tr><td colspan="9" class="rq-empty is-error"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i>Não foi possível carregar as entradas.</td></tr>';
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
      singleSelectionPanel.innerHTML = '<span class="rq-sub">Nenhum item selecionado.</span>';
      if (singleSelectionKeyInput) singleSelectionKeyInput.value = '';
      return;
    }
    if (singleSelectionKeyInput) singleSelectionKeyInput.value = selectedSingleItem.selection_key || '';
    const fact = (label, value, mono) => `<dt>${label}</dt><dd class="${mono ? 'rq-mono' : ''}">${safeText(emptyText(value))}</dd>`;
    singleSelectionPanel.innerHTML = `<dl>
      ${fact('BQR', selectedSingleItem.bqr, true)}
      ${fact('Tipo', selectedSingleItem.tipo_id)}
      ${fact('Origem', selectedSingleItem.source_system)}
      ${fact('PN', selectedSingleItem.part_number, true)}
      ${fact('Peça', selectedSingleItem.part_name)}
      ${fact('Qtde', selectedSingleItem.qtde)}
    </dl>`;
  }

  function updateMultiSelectionUI() {
    const selectedItems = Array.from(selectedItemsMap.values());
    if (multiSelectedLabel) {
      multiSelectedLabel.textContent = `${formatNumber(selectedKeys.size)} item(ns) selecionado(s)`;
    }
    if (multiPreview) {
      multiPreview.innerHTML = selectedItems.length
        ? selectedItems.map((item) => `<span class="rq-tag" title="${safeText(`${item.source_system} · ${item.part_number || 'Sem PN'}`)}"><b>${safeText(item.bqr || '—')}</b>${safeText(item.tipo_id || '')}</span>`).join('')
        : '<span class="rq-sub">Nenhum item selecionado.</span>';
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
    if (!items.length) {
      tbody.innerHTML = lastLoadFailed
        ? '<tr><td colspan="5" class="rq-empty is-error"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i>Falha ao carregar IDs.</td></tr>'
        : '<tr><td colspan="5" class="rq-empty"><i class="bi bi-inbox" aria-hidden="true"></i>Nenhum item disponível para coleta.</td></tr>';
      updateMultiSelectionUI();
      return;
    }
    tbody.innerHTML = items.map((item) => {
      const key = safeText(item.selection_key);
      const label = safeText(item.bqr || item.part_number || 'item');
      const isMulti = activeMode === 'multi';
      const checked = selectedKeys.has(item.selection_key);
      const picked = selectedSingleItem && selectedSingleItem.selection_key === item.selection_key;
      const selectionCell = isMulti
        ? `<input class="checkbox checkbox-sm coleta-multi-check" type="checkbox" data-selection-key="${key}" ${checked ? 'checked' : ''} aria-label="Selecionar ${label}" />`
        : `<button type="button" class="btn btn-xs btn-primary flex-nowrap gap-1 whitespace-nowrap" aria-label="Coletar ${label}"><i class="bi bi-bag-plus" aria-hidden="true"></i>Coletar</button>`;
      return `
        <tr class="${isMulti ? (checked ? 'is-selected' : '') : `cl-clickable ${picked ? 'is-selected' : ''}`}" data-selection-key="${key}">
          <td class="rq-col-action">${selectionCell}</td>
          <td>${safeText(emptyText(item.source_system))}</td>
          <td><span class="rq-mono">${safeText(emptyText(item.bqr))}</span><span class="rq-sub">${tipoBadge(item.tipo_id)}</span></td>
          <td><span class="rq-mono">${safeText(emptyText(item.part_number))}</span><span class="rq-sub rq-clamp" title="${safeText(item.part_name || '')}">${safeText(item.part_name || '')}</span></td>
          <td class="rq-col-num">${safeText(emptyText(item.qtde))}</td>
        </tr>
      `;
    }).join('');
    updateMultiSelectionUI();
  }

  function renderRecentItems(items) {
    if (!recentList) return;
    if (!items.length) {
      recentList.innerHTML = '<p class="rq-sub">Nenhuma movimentação recente encontrada.</p>';
      return;
    }
    recentList.innerHTML = items.map((item) => `
      <article>
        <b class="rq-mono">${safeText(item.bqr || '—')}</b>
        <span class="text-right">${safeText(item.data_coleta || '—')}</span>
        <span class="rq-clamp" title="${safeText(item.part_name || '')}">${safeText(item.part_number || 'Sem PN')} · ${safeText(item.part_name || '')}</span>
        <span class="text-right">Qtde ${safeText(item.qtde || '—')}</span>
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
        recentList.innerHTML = '<p class="rq-sub text-error">Falha ao carregar movimentações recentes.</p>';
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

    tbody.setAttribute('aria-busy', 'true');
    if (!tbody.querySelector('td.rq-col-num')) tbody.innerHTML = '<tr><td colspan="5" class="rq-empty"><span class="loading loading-spinner loading-sm"></span></td></tr>';
    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar IDs.');
      }
      lastLoadFailed = false;
      total = Number(payload.total || 0);
      pages = Number(payload.pages || 1);
      renderRows(payload.items || []);
      updatePagination();
    } catch (error) {
      lastLoadFailed = true;
      currentItems = [];
      tbody.innerHTML = '<tr><td colspan="5" class="rq-empty is-error"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i>Falha ao carregar IDs.</td></tr>';
      setFeedback(error.message || 'Falha ao carregar IDs.', 'error');
    } finally {
      tbody.setAttribute('aria-busy', 'false');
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
    checkbox.closest('tr')?.classList.toggle('is-selected', checkbox.checked);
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
