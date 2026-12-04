(function () {
  const root = document.getElementById('sqe-galpao-saidas-root');
  if (!root) return;

  const stockUrl = root.dataset.stockUrl;
  const registerUrl = root.dataset.registerUrl;
  const dataUrl = root.dataset.dataUrl;
  const returnUrlTemplate = root.dataset.returnUrlTemplate;
  const canReturn = root.dataset.canReturn === 'true';
  const viewColumnCount = canReturn ? 10 : 9;
  const initialMode = root.dataset.initialMode === 'ver' || root.dataset.initialMode === 'registrar'
    ? root.dataset.initialMode
    : 'launcher';

  const modeButtons = Array.from(document.querySelectorAll('[data-mode]'));
  const launcherScreen = document.getElementById('saida-launcher-screen');
  const workspaceScreen = document.getElementById('saida-workspace-screen');
  const workspaceTitle = document.getElementById('saida-workspace-title');
  const backBtn = document.getElementById('saida-back-btn');
  const registerPanel = document.getElementById('saida-panel-registrar');
  const viewPanel = document.getElementById('saida-panel-ver');

  const registerSearchInput = document.getElementById('saida-register-search');
  const registerPageSizeSelect = document.getElementById('saida-register-page-size');
  const registerPageLabel = document.getElementById('saida-register-page-label');
  const registerBody = document.getElementById('saida-register-body');
  const registerCheckAll = document.getElementById('saida-register-check-all');
  const registerSelectedLabel = document.getElementById('saida-register-selected-label');
  const registerPreview = document.getElementById('saida-register-selection-preview');
  const registerFeedback = document.getElementById('saida-register-feedback');
  const registerFirstBtn = document.getElementById('saida-register-first');
  const registerPrevBtn = document.getElementById('saida-register-prev');
  const registerNextBtn = document.getElementById('saida-register-next');
  const registerLastBtn = document.getElementById('saida-register-last');
  const registerForm = document.getElementById('saida-register-form');
  const registerTipoSelect = document.getElementById('saida-register-tipo');
  const registerObsInput = document.getElementById('saida-register-obs');
  const registerSubmitBtn = document.getElementById('saida-register-submit');

  const viewSearchInput = document.getElementById('saida-view-search');
  const viewPageSizeSelect = document.getElementById('saida-view-page-size');
  const viewPageLabel = document.getElementById('saida-view-page-label');
  const viewTotalLabel = document.getElementById('saida-view-total-label');
  const viewFeedback = document.getElementById('saida-view-feedback');
  const viewBody = document.getElementById('saida-view-body');
  const viewFirstBtn = document.getElementById('saida-view-first');
  const viewPrevBtn = document.getElementById('saida-view-prev');
  const viewNextBtn = document.getElementById('saida-view-next');
  const viewLastBtn = document.getElementById('saida-view-last');

  let activeMode = initialMode;
  let registerPage = 1;
  let registerPerPage = parseInt(registerPageSizeSelect?.value || '20', 10);
  let registerPages = 1;
  let registerItems = [];
  let registerSearchTimer = null;
  const selectedIds = new Set();

  let viewPage = 1;
  let viewPerPage = parseInt(viewPageSizeSelect?.value || '20', 10);
  let viewPages = 1;
  let viewTotal = 0;
  let viewSearchTimer = null;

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

  function setMode(mode) {
    activeMode = mode === 'ver' || mode === 'registrar' ? mode : 'launcher';
    modeButtons.forEach((button) => {
      button.classList.toggle('is-active', button.dataset.mode === activeMode);
    });
    launcherScreen?.classList.toggle('hidden', activeMode !== 'launcher');
    workspaceScreen?.classList.toggle('hidden', activeMode === 'launcher');
    if (workspaceTitle) {
      workspaceTitle.textContent = activeMode === 'ver' ? 'Ver Saídas' : 'Registrar Saída';
    }
    registerPanel?.classList.toggle('hidden', activeMode !== 'registrar');
    viewPanel?.classList.toggle('hidden', activeMode !== 'ver');
  }

  function setFeedback(element, message, type) {
    if (!element) return;
    if (!message) {
      element.className = 'saida-feedback hidden alert mt-4';
      element.textContent = '';
      return;
    }
    const alertType = type === 'error' ? 'alert-error' : type === 'success' ? 'alert-success' : 'alert-info';
    element.className = `saida-feedback alert ${alertType} mt-4`;
    element.textContent = message;
  }

  function updateRegisterSelectionUI() {
    const sortedIds = Array.from(selectedIds).sort((a, b) => a - b);
    if (registerSelectedLabel) {
      registerSelectedLabel.textContent = `${formatNumber(sortedIds.length)} ID(s) selecionado(s)`;
    }
    if (registerPreview) {
      registerPreview.textContent = sortedIds.length ? sortedIds.join(', ') : 'Nenhum ID selecionado.';
    }
    if (registerCheckAll) {
      const visibleIds = registerItems.map((item) => Number(item.id));
      registerCheckAll.checked = visibleIds.length > 0 && visibleIds.every((id) => selectedIds.has(id));
    }
  }

  function renderRegisterRows(items) {
    registerItems = items;
    if (!registerBody) return;
    if (!items.length) {
      registerBody.innerHTML = '<tr><td colspan="7" class="text-center py-10 text-base-content/55">Nenhum ID disponível no estoque.</td></tr>';
      updateRegisterSelectionUI();
      return;
    }
    registerBody.innerHTML = items.map((item) => {
      const id = Number(item.id || 0);
      const checked = selectedIds.has(id) ? 'checked' : '';
      return `
        <tr class="hover">
          <td class="text-center"><input class="checkbox checkbox-sm saida-row-check" type="checkbox" data-id="${id}" ${checked} /></td>
          <td class="font-mono font-semibold"><span class="saida-cell-clip">${safeText(item.id)}</span></td>
          <td title="${safeText(item.bqr || '')}"><span class="saida-cell-clip">${safeText(emptyText(item.bqr))}</span></td>
          <td class="font-mono text-xs" title="${safeText(item.part_number || '')}"><span class="saida-cell-clip">${safeText(emptyText(item.part_number))}</span></td>
          <td title="${safeText(item.part_name || '')}"><span class="saida-cell-clip">${safeText(emptyText(item.part_name))}</span></td>
          <td><span class="saida-cell-clip">${safeText(emptyText(item.qtde))}</span></td>
          <td title="${safeText(item.endereco || '')}"><span class="saida-cell-clip">${safeText(emptyText(item.endereco))}</span></td>
        </tr>
      `;
    }).join('');
    updateRegisterSelectionUI();
  }

  function updateRegisterPagination() {
    if (registerPageLabel) registerPageLabel.textContent = `${registerPage} / ${registerPages}`;
    if (registerFirstBtn) registerFirstBtn.disabled = registerPage <= 1;
    if (registerPrevBtn) registerPrevBtn.disabled = registerPage <= 1;
    if (registerNextBtn) registerNextBtn.disabled = registerPage >= registerPages;
    if (registerLastBtn) registerLastBtn.disabled = registerPage >= registerPages;
  }

  async function loadStock() {
    const q = (registerSearchInput?.value || '').trim();
    const url = new URL(stockUrl, window.location.origin);
    url.searchParams.set('page', String(registerPage));
    url.searchParams.set('per_page', String(registerPerPage));
    if (q) url.searchParams.set('q', q);

    registerBody.innerHTML = '<tr><td colspan="7" class="text-center py-10 text-base-content/55">Carregando IDs do estoque...</td></tr>';
    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar IDs do estoque.');
      }
      registerPages = Number(payload.pages || 1);
      renderRegisterRows(payload.items || []);
      updateRegisterPagination();
    } catch (error) {
      registerBody.innerHTML = '<tr><td colspan="7" class="text-center py-10 text-error">Falha ao carregar IDs do estoque.</td></tr>';
      setFeedback(registerFeedback, error.message || 'Falha ao carregar IDs do estoque.', 'error');
    }
  }

  async function submitSaidas(event) {
    event.preventDefault();
    const ids = Array.from(selectedIds).sort((a, b) => a - b);
    if (!ids.length) {
      setFeedback(registerFeedback, 'Selecione ao menos um ID.', 'error');
      return;
    }
    if (!String(registerTipoSelect?.value || '').trim()) {
      setFeedback(registerFeedback, 'Selecione o tipo de saída.', 'error');
      return;
    }

    registerSubmitBtn.disabled = true;
    setFeedback(registerFeedback, '', 'info');
    try {
      const response = await fetch(registerUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({
          ids,
          tipo_saida: registerTipoSelect.value,
          obs: registerObsInput?.value || '',
        }),
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao registrar saída.');
      }
      selectedIds.clear();
      registerForm?.reset();
      setFeedback(registerFeedback, payload.message || 'Saída registrada com sucesso.', 'success');
      registerPage = 1;
      await Promise.all([loadStock(), loadSaidas()]);
    } catch (error) {
      setFeedback(registerFeedback, error.message || 'Falha ao registrar saída.', 'error');
    } finally {
      registerSubmitBtn.disabled = false;
    }
  }

  function updateViewPagination() {
    if (viewPageLabel) viewPageLabel.textContent = `${viewPage} / ${viewPages}`;
    if (viewTotalLabel) viewTotalLabel.textContent = `${formatNumber(viewTotal)} registro(s)`;
    if (viewFirstBtn) viewFirstBtn.disabled = viewPage <= 1;
    if (viewPrevBtn) viewPrevBtn.disabled = viewPage <= 1;
    if (viewNextBtn) viewNextBtn.disabled = viewPage >= viewPages;
    if (viewLastBtn) viewLastBtn.disabled = viewPage >= viewPages;
  }

  function renderViewRows(items) {
    if (!viewBody) return;
    if (!items.length) {
      viewBody.innerHTML = `<tr><td colspan="${viewColumnCount}" class="text-center py-10 text-base-content/55">Nenhuma saída registrada.</td></tr>`;
      return;
    }
    viewBody.innerHTML = items.map((item) => {
      const id = Number(item.id || 0);
      const actionCell = canReturn ? `
        <td class="saida-actions-column text-right">
          <button
            type="button"
            class="btn btn-sm btn-outline btn-primary whitespace-nowrap"
            data-return-saida="${id}"
            title="Retornar este item ao estoque"
          >
            <i class="bi bi-arrow-counterclockwise" aria-hidden="true"></i>
            Retornar
          </button>
        </td>
      ` : '';
      return `
        <tr class="hover">
          <td class="font-mono font-semibold"><span class="saida-cell-clip">${safeText(item.id)}</span></td>
          <td title="${safeText(item.bqr || '')}"><span class="saida-cell-clip">${safeText(emptyText(item.bqr))}</span></td>
          <td class="font-mono text-xs" title="${safeText(item.part_number || '')}"><span class="saida-cell-clip">${safeText(emptyText(item.part_number))}</span></td>
          <td title="${safeText(item.part_name || '')}"><span class="saida-cell-clip">${safeText(emptyText(item.part_name))}</span></td>
          <td><span class="saida-cell-clip">${safeText(emptyText(item.qtde))}</span></td>
          <td title="${safeText(item.tipo_saida || '')}"><span class="saida-cell-clip">${safeText(emptyText(item.tipo_saida))}</span></td>
          <td title="${safeText(item.obs || '')}"><span class="saida-cell-clip">${safeText(emptyText(item.obs))}</span></td>
          <td title="${safeText(item.data_saida || '')}"><span class="saida-cell-clip">${safeText(emptyText(item.data_saida))}</span></td>
          <td title="${safeText(item.endereco || '')}"><span class="saida-cell-clip">${safeText(emptyText(item.endereco))}</span></td>
          ${actionCell}
        </tr>
      `;
    }).join('');
  }

  async function loadSaidas() {
    const q = (viewSearchInput?.value || '').trim();
    const url = new URL(dataUrl, window.location.origin);
    url.searchParams.set('page', String(viewPage));
    url.searchParams.set('per_page', String(viewPerPage));
    if (q) url.searchParams.set('q', q);

    viewBody.innerHTML = `<tr><td colspan="${viewColumnCount}" class="text-center py-10 text-base-content/55">Carregando saídas...</td></tr>`;
    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar saídas.');
      }
      viewTotal = Number(payload.total || 0);
      viewPages = Number(payload.pages || 1);
      renderViewRows(payload.items || []);
      updateViewPagination();
    } catch (error) {
      viewBody.innerHTML = `<tr><td colspan="${viewColumnCount}" class="text-center py-10 text-error">Falha ao carregar saídas.</td></tr>`;
      setFeedback(viewFeedback, error.message || 'Falha ao carregar saídas.', 'error');
    }
  }

  async function returnSaidaToStock(id, button) {
    if (!canReturn || !id || !returnUrlTemplate) return;
    const confirmed = window.confirm(`Retornar o ID ${id} ao estoque?`);
    if (!confirmed) return;

    button.disabled = true;
    const originalHtml = button.innerHTML;
    button.innerHTML = '<span class="loading loading-spinner loading-xs"></span> Retornando';
    setFeedback(viewFeedback, '', 'info');
    try {
      const url = returnUrlTemplate.replace(/\/0\/retornar$/, `/${id}/retornar`);
      const response = await fetch(url, {
        method: 'POST',
        headers: { Accept: 'application/json' },
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao retornar o item ao estoque.');
      }
      const remaining = Math.max(viewTotal - 1, 0);
      viewPage = Math.min(viewPage, Math.max(Math.ceil(remaining / viewPerPage), 1));
      setFeedback(viewFeedback, payload.message || 'Item retornado ao estoque.', 'success');
      await Promise.all([loadStock(), loadSaidas()]);
    } catch (error) {
      setFeedback(viewFeedback, error.message || 'Falha ao retornar o item ao estoque.', 'error');
      button.disabled = false;
      button.innerHTML = originalHtml;
    }
  }

  registerBody?.addEventListener('change', (event) => {
    const checkbox = event.target.closest('.saida-row-check');
    if (!checkbox) return;
    const id = Number(checkbox.dataset.id || 0);
    if (!id) return;
    if (checkbox.checked) selectedIds.add(id);
    else selectedIds.delete(id);
    updateRegisterSelectionUI();
  });

  viewBody?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-return-saida]');
    if (!button) return;
    const id = Number(button.dataset.returnSaida || 0);
    returnSaidaToStock(id, button);
  });

  registerCheckAll?.addEventListener('change', () => {
    registerItems.forEach((item) => {
      const id = Number(item.id || 0);
      if (!id) return;
      if (registerCheckAll.checked) selectedIds.add(id);
      else selectedIds.delete(id);
    });
    renderRegisterRows(registerItems);
  });

  registerSearchInput?.addEventListener('input', () => {
    clearTimeout(registerSearchTimer);
    registerSearchTimer = window.setTimeout(() => {
      registerPage = 1;
      loadStock();
    }, 220);
  });

  registerPageSizeSelect?.addEventListener('change', () => {
    registerPerPage = parseInt(registerPageSizeSelect.value || '20', 10);
    registerPage = 1;
    loadStock();
  });

  registerFirstBtn?.addEventListener('click', () => {
    if (registerPage <= 1) return;
    registerPage = 1;
    loadStock();
  });
  registerPrevBtn?.addEventListener('click', () => {
    if (registerPage <= 1) return;
    registerPage -= 1;
    loadStock();
  });
  registerNextBtn?.addEventListener('click', () => {
    if (registerPage >= registerPages) return;
    registerPage += 1;
    loadStock();
  });
  registerLastBtn?.addEventListener('click', () => {
    if (registerPage >= registerPages) return;
    registerPage = registerPages;
    loadStock();
  });

  viewSearchInput?.addEventListener('input', () => {
    clearTimeout(viewSearchTimer);
    viewSearchTimer = window.setTimeout(() => {
      viewPage = 1;
      loadSaidas();
    }, 220);
  });

  viewPageSizeSelect?.addEventListener('change', () => {
    viewPerPage = parseInt(viewPageSizeSelect.value || '20', 10);
    viewPage = 1;
    loadSaidas();
  });

  viewFirstBtn?.addEventListener('click', () => {
    if (viewPage <= 1) return;
    viewPage = 1;
    loadSaidas();
  });
  viewPrevBtn?.addEventListener('click', () => {
    if (viewPage <= 1) return;
    viewPage -= 1;
    loadSaidas();
  });
  viewNextBtn?.addEventListener('click', () => {
    if (viewPage >= viewPages) return;
    viewPage += 1;
    loadSaidas();
  });
  viewLastBtn?.addEventListener('click', () => {
    if (viewPage >= viewPages) return;
    viewPage = viewPages;
    loadSaidas();
  });

  registerForm?.addEventListener('submit', submitSaidas);

  modeButtons.forEach((button) => {
    button.addEventListener('click', () => {
      setMode(button.dataset.mode || 'registrar');
    });
  });

  backBtn?.addEventListener('click', () => {
    setMode('launcher');
  });

  setMode(activeMode);
  loadStock();
  loadSaidas();
})();
