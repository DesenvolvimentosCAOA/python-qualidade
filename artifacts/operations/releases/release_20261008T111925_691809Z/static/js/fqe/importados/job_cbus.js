(() => {
  const root = document.getElementById('fqe-job-control');
  if (!root) return;

  const tables = JSON.parse(document.getElementById('fqe-job-tables')?.textContent || '[]');
  const tableMap = Object.fromEntries(tables.map((table) => [table.name, table]));
  const masterTable = tables.find((table) => table.is_master)?.name || 'job_fqe_master';
  const state = {
    table: masterTable,
    page: 1,
    pages: 1,
    total: 0,
    perPage: 25,
    query: '',
    loading: false,
  };

  const elements = {
    cards: [...document.querySelectorAll('[data-job-table]')],
    counts: [...document.querySelectorAll('[data-job-count]')],
    currentLabel: document.getElementById('fqe-job-current-label'),
    currentKind: document.getElementById('fqe-job-current-kind'),
    currentName: document.getElementById('fqe-job-current-name'),
    search: document.getElementById('fqe-job-search'),
    size: document.getElementById('fqe-job-size'),
    body: document.getElementById('fqe-job-table-body'),
    empty: document.getElementById('fqe-job-empty'),
    meta: document.getElementById('fqe-job-meta'),
    page: document.getElementById('fqe-job-page'),
    prev: document.getElementById('fqe-job-prev'),
    next: document.getElementById('fqe-job-next'),
    feedback: document.getElementById('fqe-job-feedback'),
    importButton: document.getElementById('fqe-job-import'),
    exportButton: document.getElementById('fqe-job-export'),
    clearButton: document.getElementById('fqe-job-clear-table'),
    rebuildButton: document.getElementById('fqe-job-rebuild'),
    modal: document.getElementById('fqe-job-import-modal'),
    importTitle: document.getElementById('fqe-job-import-title'),
    importForm: document.getElementById('fqe-job-import-form'),
    file: document.getElementById('fqe-job-file'),
    uploadButton: document.getElementById('fqe-job-upload'),
  };

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  const buildUrl = (template, tableName, rowId = null) => {
    let url = template.replace('__TABLE__', encodeURIComponent(tableName));
    if (rowId !== null) url = url.replace(/\/0$/, `/${encodeURIComponent(rowId)}`);
    return url;
  };

  const setButtonBusy = (button, busy, label = '') => {
    if (!button) return;
    if (!button.dataset.originalHtml) button.dataset.originalHtml = button.innerHTML;
    button.disabled = busy;
    button.innerHTML = busy
      ? `<span class="loading loading-spinner loading-xs"></span>${escapeHtml(label)}`
      : button.dataset.originalHtml;
  };

  const showFeedback = (message, type = 'info') => {
    elements.feedback.className = `alert alert-${type} mb-4`;
    elements.feedback.innerHTML = `<span>${escapeHtml(message)}</span>`;
    elements.feedback.classList.remove('hidden');
  };

  const clearFeedback = () => elements.feedback.classList.add('hidden');

  const currentTable = () => tableMap[state.table] || { label: state.table, is_master: false };

  const renderSelectedTable = () => {
    const selected = currentTable();
    elements.currentLabel.textContent = selected.label;
    elements.currentName.textContent = state.table;
    elements.currentKind.textContent = selected.is_master ? 'Master consolidada' : 'Job de modelo';
    elements.currentKind.className = `badge ${selected.is_master ? 'badge-primary' : 'badge-outline'}`;
    elements.importButton.disabled = selected.is_master;
    elements.clearButton.disabled = selected.is_master;

    elements.cards.forEach((card) => {
      const active = card.dataset.jobTable === state.table;
      card.classList.toggle('border-primary', active);
      card.classList.toggle('bg-primary/5', active);
      card.classList.toggle('ring-1', active);
      card.classList.toggle('ring-primary/20', active);
    });
  };

  const renderCounts = (counts = {}) => {
    elements.counts.forEach((element) => {
      element.textContent = Number(counts[element.dataset.jobCount] || 0).toLocaleString('pt-BR');
    });
  };

  const renderRows = (items = []) => {
    elements.body.innerHTML = '';
    elements.empty.classList.toggle('hidden', items.length > 0);
    if (!items.length) return;

    const fragment = document.createDocumentFragment();
    items.forEach((item) => {
      const row = document.createElement('tr');
      row.className = 'hover';
      const action = currentTable().is_master
        ? '<span class="material-icons text-base text-base-content/25" title="A master é atualizada pelos jobs">lock</span>'
        : `<button type="button" class="btn btn-xs btn-square btn-ghost text-error" data-delete-row="${Number(item._row_id)}" title="Excluir item">
             <span class="material-icons text-base">delete</span>
           </button>`;
      row.innerHTML = `
        <td class="text-center">${action}</td>
        <td class="whitespace-nowrap font-mono font-bold text-primary">${escapeHtml(item.part_number || '-')}</td>
        <td class="min-w-56 font-semibold">${escapeHtml(item.part_name || '-')}</td>
        <td class="min-w-56 text-base-content/70">${escapeHtml(item.part_name_eng || '-')}</td>
        <td class="text-center font-semibold">${Number(item.qtd_carro || 0).toLocaleString('pt-BR')}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.carro || '-')}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.versao || '-')}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.marca || '-')}</td>
      `;
      fragment.appendChild(row);
    });
    elements.body.appendChild(fragment);
  };

  const renderPagination = (payload) => {
    state.page = Number(payload.page || 1);
    state.pages = Number(payload.pages || 1);
    const total = Number(payload.total || 0);
    state.total = total;
    const start = total ? ((state.page - 1) * state.perPage) + 1 : 0;
    const end = Math.min(state.page * state.perPage, total);
    elements.meta.textContent = total
      ? `${start.toLocaleString('pt-BR')}–${end.toLocaleString('pt-BR')} de ${total.toLocaleString('pt-BR')} itens`
      : '0 itens';
    elements.page.textContent = `${state.page} / ${state.pages}`;
    elements.prev.disabled = state.page <= 1 || state.loading;
    elements.next.disabled = state.page >= state.pages || state.loading;
  };

  const loadTable = async () => {
    state.loading = true;
    clearFeedback();
    renderSelectedTable();
    elements.body.innerHTML = `
      <tr><td colspan="8" class="py-12 text-center">
        <span class="loading loading-spinner loading-md text-primary"></span>
      </td></tr>
    `;

    const params = new URLSearchParams({
      page: String(state.page),
      per_page: String(state.perPage),
      q: state.query,
    });
    const url = `${buildUrl(root.dataset.dataUrl, state.table)}?${params}`;
    try {
      const response = await fetch(url, { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar o job.');
      renderRows(payload.items);
      renderCounts(payload.counts);
      renderPagination(payload);
    } catch (error) {
      elements.body.innerHTML = '';
      elements.empty.classList.remove('hidden');
      showFeedback(error.message || 'Não foi possível carregar os dados.', 'error');
    } finally {
      state.loading = false;
      elements.prev.disabled = state.page <= 1;
      elements.next.disabled = state.page >= state.pages;
    }
  };

  const requestJson = async (url, options = {}) => {
    const response = await fetch(url, {
      headers: { Accept: 'application/json', ...(options.headers || {}) },
      ...options,
    });
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'A operação não pôde ser concluída.');
    return payload;
  };

  let searchTimer = null;
  elements.search.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      state.query = elements.search.value.trim();
      state.page = 1;
      loadTable();
    }, 350);
  });

  elements.size.addEventListener('change', () => {
    state.perPage = Number(elements.size.value || 25);
    state.page = 1;
    loadTable();
  });

  elements.cards.forEach((card) => {
    card.addEventListener('click', () => {
      if (!tableMap[card.dataset.jobTable]) return;
      state.table = card.dataset.jobTable;
      state.page = 1;
      state.query = '';
      elements.search.value = '';
      loadTable();
    });
  });

  elements.prev.addEventListener('click', () => {
    if (state.page <= 1 || state.loading) return;
    state.page -= 1;
    loadTable();
  });

  elements.next.addEventListener('click', () => {
    if (state.page >= state.pages || state.loading) return;
    state.page += 1;
    loadTable();
  });

  elements.exportButton.addEventListener('click', () => {
    window.location.href = buildUrl(root.dataset.exportUrl, state.table);
  });

  elements.importButton.addEventListener('click', () => {
    if (currentTable().is_master) return;
    elements.importTitle.textContent = currentTable().label;
    elements.importForm.reset();
    elements.modal.showModal();
  });

  document.querySelector('[data-close-import]')?.addEventListener('click', () => elements.modal.close());

  elements.importForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!elements.file.files.length) {
      elements.file.reportValidity();
      return;
    }
    const formData = new FormData(elements.importForm);
    setButtonBusy(elements.uploadButton, true, 'Importando');
    try {
      const payload = await requestJson(buildUrl(root.dataset.importUrl, state.table), {
        method: 'POST',
        body: formData,
      });
      elements.modal.close();
      showFeedback(
        `${payload.inserted} incluído(s), ${payload.updated} atualizado(s) e ${payload.skipped} ignorado(s). Master com ${payload.master_total} item(ns).`,
        'success',
      );
      renderCounts(payload.counts);
      state.page = 1;
      await loadTable();
    } catch (error) {
      window.alert(error.message || 'Não foi possível importar a planilha.');
    } finally {
      setButtonBusy(elements.uploadButton, false);
    }
  });

  elements.clearButton.addEventListener('click', async () => {
    if (currentTable().is_master) return;
    if (!window.confirm(`Excluir todos os itens de ${currentTable().label}?`)) return;
    setButtonBusy(elements.clearButton, true, 'Limpando');
    try {
      const payload = await requestJson(buildUrl(root.dataset.clearUrl, state.table), { method: 'DELETE' });
      showFeedback(`${payload.deleted} item(ns) excluído(s). A master foi atualizada.`, 'success');
      renderCounts(payload.counts);
      state.page = 1;
      await loadTable();
    } catch (error) {
      showFeedback(error.message, 'error');
    } finally {
      setButtonBusy(elements.clearButton, false);
      renderSelectedTable();
    }
  });

  elements.rebuildButton.addEventListener('click', async () => {
    setButtonBusy(elements.rebuildButton, true, 'Atualizando');
    try {
      const payload = await requestJson(root.dataset.rebuildUrl, { method: 'POST' });
      showFeedback(`Master reconstruída com ${payload.master_total} item(ns).`, 'success');
      renderCounts(payload.counts);
      await loadTable();
    } catch (error) {
      showFeedback(error.message, 'error');
    } finally {
      setButtonBusy(elements.rebuildButton, false);
    }
  });

  elements.body.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-delete-row]');
    if (!button || currentTable().is_master) return;
    if (!window.confirm('Excluir este item do job?')) return;
    button.disabled = true;
    try {
      const url = buildUrl(root.dataset.deleteUrl, state.table, button.dataset.deleteRow);
      const payload = await requestJson(url, { method: 'DELETE' });
      renderCounts(payload.counts);
      showFeedback('Item excluído e master atualizada.', 'success');
      await loadTable();
    } catch (error) {
      showFeedback(error.message, 'error');
      button.disabled = false;
    }
  });

  renderSelectedTable();
  loadTable();
})();
