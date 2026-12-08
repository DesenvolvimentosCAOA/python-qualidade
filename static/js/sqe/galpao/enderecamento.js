(function () {
  const root = document.getElementById('sqe-galpao-enderecamento-root');
  if (!root) return;

  const pendentesUrl = root.dataset.pendentesUrl;
  const reenderecaveisUrl = root.dataset.reenderecaveisUrl;
  const saveUrl = root.dataset.saveUrl;
  const saveBulkUrl = root.dataset.saveBulkUrl;
  const reSaveUrl = root.dataset.reSaveUrl;
  const reSaveBulkUrl = root.dataset.reSaveBulkUrl;
  const initialMode = ['unico', 'multiplo', 'reunico', 'remultiplo'].includes(root.dataset.initialMode)
    ? root.dataset.initialMode
    : 'launcher';

  const modeButtons = Array.from(document.querySelectorAll('[data-mode]'));
  const launcherScreen = document.getElementById('enderec-launcher-screen');
  const workspaceScreen = document.getElementById('enderec-workspace-screen');
  const workspaceTitle = document.getElementById('enderec-workspace-title');
  const backBtn = document.getElementById('enderec-back-btn');

  const searchInput = document.getElementById('enderec-search');
  const pageSizeSelect = document.getElementById('enderec-page-size');
  const totalLabel = document.getElementById('enderec-total');
  const pageLabel = document.getElementById('enderec-page-label');
  const tbody = document.getElementById('enderec-body');
  const feedback = document.getElementById('enderec-feedback');

  const firstBtn = document.getElementById('enderec-first');
  const prevBtn = document.getElementById('enderec-prev');
  const nextBtn = document.getElementById('enderec-next');
  const lastBtn = document.getElementById('enderec-last');

  const selectionCol = document.getElementById('enderec-selection-col');
  const multiploActions = document.getElementById('enderec-mode-actions-multiplo');
  const checkAll = document.getElementById('enderec-check-all');
  const openBulkBtn = document.getElementById('enderec-open-bulk');

  const modal = document.getElementById('enderec-modal');
  const modalTitle = document.getElementById('enderec-modal-title');
  const modalCopy = document.getElementById('enderec-modal-copy');
  const modalInput = document.getElementById('enderec-input');
  const modalCancelBtn = document.getElementById('enderec-modal-cancel');
  const modalSaveBtn = document.getElementById('enderec-modal-save');

  let mode = initialMode;
  let page = 1;
  let perPage = parseInt(pageSizeSelect?.value || '20', 10);
  let pages = 1;
  let total = 0;
  let currentItems = [];
  let loading = false;
  let searchTimer = null;
  let modalTargetIds = [];
  let modalSubmitMode = 'single';

  const selectedIds = new Set();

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

  function fmt(value) {
    try {
      return new Intl.NumberFormat('pt-BR').format(Number(value) || 0);
    } catch (_error) {
      return String(value || 0);
    }
  }

  function showToast(message, type) {
    if (window.showToast && typeof window.showToast === 'function') {
      window.showToast(type || 'success', message);
    }
  }

  function setFeedback(message, type) {
    if (!feedback) return;
    if (!message) {
      feedback.className = 'hidden alert cl-feedback';
      feedback.textContent = '';
      return;
    }
    const cls = type === 'error' ? 'alert-error' : type === 'success' ? 'alert-success' : 'alert-info';
    feedback.className = `alert ${cls} cl-feedback`;
    feedback.textContent = message;
  }

  function isReaddressMode(value) {
    return value === 'reunico' || value === 'remultiplo';
  }

  function isBulkMode(value) {
    return value === 'multiplo' || value === 'remultiplo';
  }

  function isSingleMode(value) {
    return value === 'unico' || value === 'reunico';
  }

  function activeListUrl() {
    return isReaddressMode(mode) ? reenderecaveisUrl : pendentesUrl;
  }

  function activeSaveUrl(submitMode) {
    const isBulk = submitMode === 'bulk';
    if (isReaddressMode(mode)) {
      return isBulk ? reSaveBulkUrl : reSaveUrl;
    }
    return isBulk ? saveBulkUrl : saveUrl;
  }

  function modeVerbCapitalized() {
    return isReaddressMode(mode) ? 'Reendereçar' : 'Endereçar';
  }

  function modeVerbLower() {
    return isReaddressMode(mode) ? 'reendereçar' : 'endereçar';
  }

  function modeItemLabel() {
    return isReaddressMode(mode) ? 'reendereçável(is)' : 'pendente(s)';
  }

  function noItemsMessage() {
    return isReaddressMode(mode)
      ? 'Nenhum BQR coletado/endereçado disponível para reendereçamento.'
      : 'Nenhum BQR pendente para endereçamento.';
  }

  function updateWorkspaceTitle() {
    if (!workspaceTitle) return;
    if (mode === 'multiplo') workspaceTitle.textContent = 'Endereçamento Múltiplo';
    else if (mode === 'unico') workspaceTitle.textContent = 'Endereçamento Único';
    else if (mode === 'reunico') workspaceTitle.textContent = 'Reendereçar Único';
    else if (mode === 'remultiplo') workspaceTitle.textContent = 'Reendereçar Múltiplo';
    else workspaceTitle.textContent = 'Endereçamento';
  }

  function setMode(nextMode) {
    mode = ['unico', 'multiplo', 'reunico', 'remultiplo'].includes(nextMode) ? nextMode : 'launcher';

    modeButtons.forEach((button) => {
      const selected = button.dataset.mode === mode;
      button.classList.toggle('is-active', selected);
      if (button.getAttribute('role') === 'tab') {
        button.classList.toggle('tab-active', selected);
        button.setAttribute('aria-selected', String(selected));
      }
    });

    launcherScreen?.classList.toggle('hidden', mode !== 'launcher');
    workspaceScreen?.classList.toggle('hidden', mode === 'launcher');
    const isMultiplo = isBulkMode(mode);
    selectionCol?.classList.toggle('hidden', !isMultiplo);
    multiploActions?.classList.toggle('hidden', !isMultiplo);
    if (searchInput) {
      searchInput.placeholder = isReaddressMode(mode)
        ? 'BQR, PN, nome, endereço ou observação'
        : 'BQR, PN, nome, tipo ou observação';
    }
    if (!isMultiplo) {
      selectedIds.clear();
      if (checkAll) checkAll.checked = false;
    }
    updateWorkspaceTitle();
    updateBulkButton();
    renderRows(currentItems);

    if (mode !== 'launcher') {
      page = 1;
      loadItems();
    }
  }

  function updatePagination() {
    if (totalLabel) totalLabel.textContent = `${fmt(total)} item(ns) ${modeItemLabel()}`;
    if (pageLabel) pageLabel.textContent = `${page} / ${pages}`;
    if (firstBtn) firstBtn.disabled = page <= 1 || loading;
    if (prevBtn) prevBtn.disabled = page <= 1 || loading;
    if (nextBtn) nextBtn.disabled = page >= pages || loading;
    if (lastBtn) lastBtn.disabled = page >= pages || loading;
  }

  function updateBulkButton() {
    const count = selectedIds.size;
    if (openBulkBtn) {
      const baseText = `${modeVerbCapitalized()} selecionados`;
      openBulkBtn.disabled = !isBulkMode(mode) || count < 1;
      openBulkBtn.textContent = count > 0 ? `${baseText} (${count})` : baseText;
    }
    if (checkAll) {
      const visibleIds = currentItems.map((item) => Number(item.id)).filter((id) => id > 0);
      checkAll.checked = visibleIds.length > 0 && visibleIds.every((id) => selectedIds.has(id));
    }
  }

  function renderRows(items) {
    currentItems = items;
    if (!tbody) return;

    const isMultiplo = isBulkMode(mode);
    const colspan = isMultiplo ? 8 : 7;

    if (!items.length) {
      tbody.innerHTML = `<tr><td colspan="${colspan}" class="rq-empty">${noItemsMessage()}</td></tr>`;
      updateBulkButton();
      return;
    }

    tbody.innerHTML = items.map((item) => {
      const rid = Number(item.id || 0);
      const checked = selectedIds.has(rid) ? 'checked' : '';
      const selectionCell = isMultiplo
        ? `<td class="rq-col-action"><input class="checkbox checkbox-sm enderec-check" type="checkbox" data-id="${rid}" aria-label="Selecionar ${safeText(item.bqr)}" ${checked} /></td>`
        : '';

      return `
        <tr class="cl-clickable${isMultiplo && checked ? ' is-selected' : ''}" data-id="${rid}">
          ${selectionCell}
          <td class="rq-mono">${safeText(emptyText(item.bqr))}</td>
          <td><span class="rq-mono">${safeText(emptyText(item.part_number))}</span><span class="rq-sub">${safeText(emptyText(item.part_name))}</span></td>
          <td class="rq-col-num">${safeText(emptyText(item.qtde))}</td>
          <td>${safeText(emptyText(item.tipo))}</td>
          <td class="whitespace-nowrap">${safeText(emptyText(item.data_coleta))}<span class="rq-sub">${safeText(emptyText(item.coletado))}</span></td>
          <td>${safeText(emptyText(item.endereco))}</td>
          <td>${safeText(emptyText(item.obs_transferencia))}</td>
        </tr>
      `;
    }).join('');

    updateBulkButton();
  }

  async function fetchJson(url, options) {
    const response = await fetch(url, {
      credentials: 'same-origin',
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(options?.headers || {}),
      },
    });
    let payload = {};
    try {
      payload = await response.json();
    } catch (_error) {
      payload = {};
    }
    if (!response.ok || payload.ok === false) {
      throw new Error(payload.error || 'Falha ao processar requisicao.');
    }
    return payload;
  }

  async function loadItems() {
    const listUrl = activeListUrl();
    if (mode === 'launcher' || !listUrl) return;

    loading = true;
    updatePagination();
    setFeedback('', 'info');

    const params = new URLSearchParams({
      page: String(page),
      per_page: String(perPage),
      q: (searchInput?.value || '').trim(),
    });

    try {
      const payload = await fetchJson(`${listUrl}?${params.toString()}`, { method: 'GET' });
      total = Number(payload.total || 0);
      pages = Math.max(Number(payload.pages || 1), 1);
      if (page > pages) {
        page = pages;
        loading = false;
        return loadItems();
      }
      renderRows(Array.isArray(payload.items) ? payload.items : []);
      updatePagination();
    } catch (error) {
      renderRows([]);
      total = 0;
      pages = 1;
      updatePagination();
      setFeedback(error.message || `Falha ao carregar itens para ${modeVerbLower()}.`, 'error');
    } finally {
      loading = false;
      updatePagination();
    }
  }

  function openModal(ids, submitMode) {
    const uniqueIds = Array.from(new Set((ids || []).map((value) => Number(value)).filter((value) => value > 0)));
    if (!uniqueIds.length) {
      setFeedback('Selecione ao menos um item.', 'error');
      return;
    }
    modalTargetIds = uniqueIds;
    modalSubmitMode = submitMode === 'bulk' ? 'bulk' : 'single';

    if (modalTitle) {
      modalTitle.textContent = isReaddressMode(mode) ? 'Reendereçar' : 'Definir endereço';
    }

    if (modalCopy) {
      modalCopy.textContent = modalSubmitMode === 'bulk'
        ? `Informe o novo endereço para ${uniqueIds.length} item(ns) selecionado(s).`
        : `Informe o endereço para ${isReaddressMode(mode) ? 'reendereçar o' : 'o'} item selecionado.`;
    }
    if (modalInput) modalInput.value = '';
    if (modalSaveBtn) {
      modalSaveBtn.textContent = isReaddressMode(mode) ? 'Salvar reendereçamento' : 'Salvar endereço';
    }

    try {
      modal?.showModal();
    } catch (_error) {
      modal?.setAttribute('open', 'open');
    }
    modalInput?.focus();
  }

  function closeModal() {
    try {
      modal?.close();
    } catch (_error) {
      modal?.removeAttribute('open');
    }
    modalTargetIds = [];
    modalSubmitMode = 'single';
  }

  async function submitModal() {
    const endereco = String(modalInput?.value || '').trim();
    if (!endereco) {
      setFeedback('Informe um endereco para salvar.', 'error');
      showToast('Informe um endereco para salvar.', 'error');
      modalInput?.focus();
      return;
    }
    if (!modalTargetIds.length) {
      setFeedback(`Nenhum item selecionado para ${modeVerbLower()}.`, 'error');
      closeModal();
      return;
    }

    const saveEndpoint = activeSaveUrl(modalSubmitMode);
    if (!saveEndpoint) {
      setFeedback('Rota de salvamento não configurada para este modo.', 'error');
      return;
    }

    modalSaveBtn && (modalSaveBtn.disabled = true);

    try {
      if (modalSubmitMode === 'bulk') {
        const payload = await fetchJson(saveEndpoint, {
          method: 'POST',
          body: JSON.stringify({ ids: modalTargetIds, endereco }),
        });
        const defaultMessage = isReaddressMode(mode)
          ? 'Reendereçamento múltiplo concluído.'
          : 'Endereçamento múltiplo concluído.';
        showToast(payload.message || defaultMessage, 'success');
        setFeedback(payload.message || defaultMessage, 'success');
      } else {
        const payload = await fetchJson(saveEndpoint, {
          method: 'POST',
          body: JSON.stringify({ id: modalTargetIds[0], endereco }),
        });
        const defaultMessage = isReaddressMode(mode)
          ? 'Reendereçamento salvo com sucesso.'
          : 'Endereço salvo com sucesso.';
        showToast(payload.message || defaultMessage, 'success');
        setFeedback(payload.message || defaultMessage, 'success');
      }

      modalTargetIds.forEach((rid) => selectedIds.delete(rid));
      closeModal();
      await loadItems();
    } catch (error) {
      setFeedback(error.message || 'Falha ao salvar endereco.', 'error');
      showToast(error.message || 'Falha ao salvar endereco.', 'error');
    } finally {
      modalSaveBtn && (modalSaveBtn.disabled = false);
      updateBulkButton();
    }
  }

  tbody?.addEventListener('click', (event) => {
    const row = event.target.closest('tr[data-id]');
    if (!row) return;
    const rid = Number(row.dataset.id || 0);
    if (!rid) return;

    if (isSingleMode(mode)) {
      openModal([rid], 'single');
      return;
    }

    const checkbox = event.target.closest('input.enderec-check');
    if (!checkbox && isBulkMode(mode)) {
      const targetCheckbox = row.querySelector('input.enderec-check');
      if (targetCheckbox) {
        targetCheckbox.checked = !targetCheckbox.checked;
        targetCheckbox.dispatchEvent(new Event('change', { bubbles: true }));
      }
    }
  });

  tbody?.addEventListener('change', (event) => {
    const input = event.target.closest('input.enderec-check');
    if (!input) return;
    const rid = Number(input.dataset.id || 0);
    if (!rid) return;

    if (input.checked) selectedIds.add(rid);
    else selectedIds.delete(rid);
    input.closest('tr')?.classList.toggle('is-selected', input.checked);
    updateBulkButton();
  });

  checkAll?.addEventListener('change', () => {
    const checked = !!checkAll.checked;
    currentItems.forEach((item) => {
      const rid = Number(item.id || 0);
      if (!rid) return;
      if (checked) selectedIds.add(rid);
      else selectedIds.delete(rid);
    });
    renderRows(currentItems);
  });

  openBulkBtn?.addEventListener('click', () => {
    if (!selectedIds.size) {
      setFeedback(`Selecione ao menos um item para ${modeVerbLower()} em lote.`, 'error');
      return;
    }
    openModal(Array.from(selectedIds), 'bulk');
  });

  modalSaveBtn?.addEventListener('click', () => {
    submitModal();
  });

  modalCancelBtn?.addEventListener('click', () => {
    closeModal();
  });

  searchInput?.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      page = 1;
      loadItems();
    }, 220);
  });

  pageSizeSelect?.addEventListener('change', () => {
    perPage = parseInt(pageSizeSelect.value || '20', 10);
    if (!Number.isFinite(perPage) || perPage < 1) perPage = 20;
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

  modeButtons.forEach((button) => {
    button.addEventListener('click', () => {
      setMode(button.dataset.mode);
    });
  });

  backBtn?.addEventListener('click', () => {
    setFeedback('', 'info');
    setMode('launcher');
  });

  setMode(mode);
})();
