(() => {
  const root = document.getElementById('controle-sistema-root');
  if (!root) return;

  const els = {
    body: document.getElementById('control-system-body'),
    total: document.getElementById('control-total'),
    original: document.getElementById('control-original'),
    restricted: document.getElementById('control-restricted'),
    feedback: document.getElementById('control-feedback'),
    search: document.getElementById('control-search'),
    system: document.getElementById('control-system-filter'),
    mode: document.getElementById('control-mode-filter'),
    refresh: document.getElementById('control-refresh'),
    clear: document.getElementById('control-clear-filters'),
    meta: document.getElementById('control-table-meta'),
    confirmModal: document.getElementById('control-confirm-modal'),
    confirmMessage: document.getElementById('control-confirm-message'),
    confirmCancel: document.getElementById('control-confirm-cancel'),
    confirmAccept: document.getElementById('control-confirm-accept'),
  };

  const state = { items: [], modes: [], loading: false };
  const modeClasses = {
    original: 'badge-success badge-outline',
    maintenance: 'badge-warning',
    broken: 'badge-error',
    forbidden: 'badge-neutral',
  };

  function escapeHtml(value) {
    return String(value ?? '')
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#039;');
  }

  function setFeedback(message = '', type = 'info') {
    els.feedback.className = message ? `alert alert-${type}` : 'hidden alert';
    els.feedback.innerHTML = message
      ? `<span class="material-icons">${type === 'error' ? 'error' : type === 'success' ? 'check_circle' : 'info'}</span><span>${escapeHtml(message)}</span>`
      : '';
  }

  function modeLabel(mode) {
    return state.modes.find((item) => item.value === mode)?.label || mode;
  }

  function askConfirmation(message) {
    return new Promise((resolve) => {
      let settled = false;
      const finish = (accepted) => {
        if (settled) return;
        settled = true;
        els.confirmAccept.removeEventListener('click', accept);
        els.confirmCancel.removeEventListener('click', cancel);
        els.confirmModal.removeEventListener('close', cancel);
        if (els.confirmModal.open) els.confirmModal.close();
        resolve(accepted);
      };
      const accept = () => finish(true);
      const cancel = () => finish(false);
      els.confirmMessage.textContent = message;
      els.confirmAccept.addEventListener('click', accept);
      els.confirmCancel.addEventListener('click', cancel);
      els.confirmModal.addEventListener('close', cancel);
      els.confirmModal.showModal();
    });
  }

  function selectedItems() {
    const query = els.search.value.trim().toLocaleLowerCase('pt-BR');
    const system = els.system.value;
    const mode = els.mode.value;
    return state.items.filter((item) => {
      const haystack = `${item.system} ${item.menu} ${item.page} ${item.endpoint}`.toLocaleLowerCase('pt-BR');
      return (!query || haystack.includes(query)) && (!system || item.system_key === system) && (!mode || item.mode === mode);
    });
  }

  function renderSummary() {
    const original = state.items.filter((item) => item.mode === 'original').length;
    els.total.textContent = state.items.length.toLocaleString('pt-BR');
    els.original.textContent = original.toLocaleString('pt-BR');
    els.restricted.textContent = (state.items.length - original).toLocaleString('pt-BR');
  }

  function renderFilters() {
    const currentSystem = els.system.value;
    const currentMode = els.mode.value;
    const systems = [...new Map(state.items.map((item) => [item.system_key, item.system])).entries()]
      .sort((a, b) => a[1].localeCompare(b[1], 'pt-BR'));
    els.system.innerHTML = '<option value="">Todos os sistemas</option>' + systems
      .map(([value, label]) => `<option value="${escapeHtml(value)}">${escapeHtml(label)}</option>`).join('');
    els.mode.innerHTML = '<option value="">Todos os modos</option>' + state.modes
      .map((item) => `<option value="${escapeHtml(item.value)}">${escapeHtml(item.label)}</option>`).join('');
    els.system.value = currentSystem;
    els.mode.value = currentMode;
  }

  function renderRows() {
    const items = selectedItems();
    els.meta.textContent = `${items.length.toLocaleString('pt-BR')} de ${state.items.length.toLocaleString('pt-BR')} páginas exibidas`;
    if (!items.length) {
      els.body.innerHTML = '<tr><td colspan="6" class="h-48 text-center text-base-content/55">Nenhuma página encontrada com os filtros atuais.</td></tr>';
      return;
    }

    els.body.innerHTML = items.map((item) => {
      const options = state.modes.map((mode) =>
        `<option value="${escapeHtml(mode.value)}" ${mode.value === item.mode ? 'selected' : ''}>${escapeHtml(mode.label)}</option>`
      ).join('');
      const updated = item.updated_at
        ? `<div class="font-semibold">${escapeHtml(item.updated_at)}</div><div class="text-xs text-base-content/50">por ${escapeHtml(item.updated_by || '-')}</div>`
        : '<span class="text-base-content/40">Sem alterações</span>';
      const lock = item.protected
        ? '<span class="badge badge-sm badge-outline gap-1"><span class="material-icons text-xs">lock</span>Protegida</span>'
        : '';
      return `
        <tr data-endpoint="${escapeHtml(item.endpoint)}">
          <td>
            <div class="flex items-start gap-3">
              <span class="mt-1 h-8 w-1 shrink-0 rounded-full ${item.mode === 'original' ? 'bg-success' : 'bg-warning'}"></span>
              <div>
                <div class="flex flex-wrap items-center gap-2 font-bold">${escapeHtml(item.page)} ${lock}</div>
                <div class="mt-1 text-xs text-base-content/55">${escapeHtml(item.system)} · ${escapeHtml(item.menu)}</div>
              </div>
            </div>
          </td>
          <td><code class="rounded bg-base-200 px-2 py-1 text-xs">${escapeHtml(item.endpoint)}</code></td>
          <td>
            <select class="select select-bordered select-sm w-full" data-page-mode ${item.protected ? 'disabled' : ''}>${options}</select>
            <span class="badge badge-sm mt-2 ${modeClasses[item.mode] || 'badge-outline'}">${escapeHtml(item.mode_label)}</span>
          </td>
          <td>
            <input class="input input-bordered input-sm w-full" data-page-message maxlength="500" value="${escapeHtml(item.message)}" placeholder="Mensagem opcional no aviso" ${item.protected ? 'disabled' : ''}>
          </td>
          <td class="text-sm">${updated}</td>
          <td class="text-right">
            <button type="button" class="btn btn-primary btn-sm" data-save-page ${item.protected ? 'disabled' : ''}>
              <span class="material-icons text-base">save</span>
              Salvar
            </button>
          </td>
        </tr>`;
    }).join('');
  }

  function render() {
    renderSummary();
    renderFilters();
    renderRows();
  }

  async function load() {
    if (state.loading) return;
    state.loading = true;
    els.refresh.classList.add('btn-disabled');
    els.refresh.innerHTML = '<span class="loading loading-spinner loading-sm"></span> Atualizando';
    setFeedback();
    try {
      const response = await fetch(root.dataset.listUrl, { headers: { Accept: 'application/json' } });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível carregar o controle.');
      state.items = data.items || [];
      state.modes = data.modes || [];
      render();
    } catch (error) {
      setFeedback(error.message, 'error');
      els.body.innerHTML = '<tr><td colspan="6" class="h-48 text-center text-error">Falha ao carregar as páginas.</td></tr>';
    } finally {
      state.loading = false;
      els.refresh.classList.remove('btn-disabled');
      els.refresh.innerHTML = '<span class="material-icons text-lg">refresh</span> Atualizar';
    }
  }

  async function saveRow(row, button) {
    const endpoint = row.dataset.endpoint;
    const item = state.items.find((candidate) => candidate.endpoint === endpoint);
    if (!item) return;
    const mode = row.querySelector('[data-page-mode]').value;
    const message = row.querySelector('[data-page-message]').value.trim();
    if (mode === item.mode && message === item.message) {
      setFeedback('Nenhuma alteração foi feita nesta página.', 'info');
      return;
    }
    const prompt = `Alterar "${item.page}" de "${modeLabel(item.mode)}" para "${modeLabel(mode)}"?`;
    if (!(await askConfirmation(prompt))) return;

    const originalHtml = button.innerHTML;
    button.disabled = true;
    button.innerHTML = '<span class="loading loading-spinner loading-xs"></span> Salvando';
    setFeedback();
    try {
      const response = await fetch(root.dataset.updateUrl, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ endpoint, mode, message }),
      });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível atualizar a página.');
      const index = state.items.findIndex((candidate) => candidate.endpoint === endpoint);
      state.items[index] = data.item;
      renderSummary();
      renderRows();
      setFeedback(data.message || 'Exibição atualizada.', 'success');
    } catch (error) {
      button.disabled = false;
      button.innerHTML = originalHtml;
      setFeedback(error.message, 'error');
    }
  }

  [els.search, els.system, els.mode].forEach((element) => {
    element.addEventListener(element === els.search ? 'input' : 'change', renderRows);
  });
  els.refresh.addEventListener('click', load);
  els.clear.addEventListener('click', () => {
    els.search.value = '';
    els.system.value = '';
    els.mode.value = '';
    renderRows();
  });
  els.body.addEventListener('click', (event) => {
    const button = event.target.closest('[data-save-page]');
    if (button) saveRow(button.closest('tr'), button);
  });

  load();
})();
