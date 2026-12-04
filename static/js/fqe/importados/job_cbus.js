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
    filters: { carro: [], versao: [], marca: [] },
    defaults: { carro: '', versao: '', marca: '' },
  };

  const byId = (id) => document.getElementById(id);
  const elements = {
    cards: [...document.querySelectorAll('[data-job-table]')],
    counts: [...document.querySelectorAll('[data-job-count]')],
    currentLabel: byId('fqe-job-current-label'),
    currentKind: byId('fqe-job-current-kind'),
    currentName: byId('fqe-job-current-name'),
    masterHint: byId('fqe-job-master-hint'),
    search: byId('fqe-job-search'),
    size: byId('fqe-job-size'),
    body: byId('fqe-job-table-body'),
    empty: byId('fqe-job-empty'),
    emptyHint: byId('fqe-job-empty-hint'),
    meta: byId('fqe-job-meta'),
    page: byId('fqe-job-page'),
    prev: byId('fqe-job-prev'),
    next: byId('fqe-job-next'),
    feedback: byId('fqe-job-feedback'),
    addButton: byId('fqe-job-add'),
    importButton: byId('fqe-job-import'),
    exportButton: byId('fqe-job-export'),
    clearButton: byId('fqe-job-clear-table'),
    rebuildButton: byId('fqe-job-rebuild'),
    modal: byId('fqe-job-import-modal'),
    importTitle: byId('fqe-job-import-title'),
    importForm: byId('fqe-job-import-form'),
    file: byId('fqe-job-file'),
    uploadButton: byId('fqe-job-upload'),
    partModal: byId('fqe-job-part-modal'),
    partTitle: byId('fqe-job-part-title'),
    partForm: byId('fqe-job-part-form'),
    partSave: byId('fqe-job-part-save'),
  };

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const fmt = (value) => Number(value || 0).toLocaleString('pt-BR');

  const toast = (kind, message) => {
    if (typeof window.showToast === 'function') window.showToast(kind, message, kind === 'error' ? 6000 : 3500);
  };
  const confirmAction = async (message) => {
    if (typeof window.confirmDialog === 'function') return window.confirmDialog(message);
    toast('error', 'Confirmação indisponível. Recarregue a página.');
    return false;
  };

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
    elements.feedback.className = `alert alert-${type} m-4`;
    elements.feedback.innerHTML = `<span>${escapeHtml(message)}</span>`;
  };
  const clearFeedback = () => { elements.feedback.className = 'hidden alert m-4'; };

  const currentTable = () => tableMap[state.table] || { label: state.table, is_master: false };

  const renderSelectedTable = () => {
    const selected = currentTable();
    const isMaster = Boolean(selected.is_master);
    elements.currentLabel.textContent = selected.label;
    elements.currentName.textContent = state.table;
    elements.currentKind.textContent = isMaster ? 'Master consolidada' : 'JOB de modelo';
    elements.currentKind.className = `badge ${isMaster ? 'badge-primary' : 'badge-outline'}`;
    elements.masterHint.classList.toggle('hidden', !isMaster);
    [elements.addButton, elements.importButton, elements.clearButton].forEach((button) => {
      button.disabled = isMaster;
      button.title = isMaster ? 'Selecione um JOB de modelo' : '';
    });
    elements.emptyHint.textContent = isMaster
      ? 'Cadastre ou importe peças nos JOBs de modelo.'
      : 'Cadastre uma peça, importe uma planilha ou ajuste a pesquisa.';
    elements.cards.forEach((card) => {
      card.setAttribute('aria-current', card.dataset.jobTable === state.table ? 'true' : 'false');
    });
  };

  const renderCounts = (counts = {}) => {
    elements.counts.forEach((element) => { element.textContent = fmt(counts[element.dataset.jobCount]); });
  };

  const renderRows = (items = []) => {
    elements.empty.classList.toggle('hidden', items.length > 0);
    const isMaster = currentTable().is_master;
    elements.body.innerHTML = items.map((item) => `
      <tr class="hover">
        <td class="whitespace-nowrap font-mono text-xs font-bold text-primary">${escapeHtml(item.part_number || '-')}</td>
        <td class="min-w-56 font-semibold">${escapeHtml(item.part_name || '-')}</td>
        <td class="min-w-56 text-base-content/65">${escapeHtml(item.part_name_eng || '-')}</td>
        <td class="text-right font-semibold">${fmt(item.qtd_carro)}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.carro || '-')}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.versao || '-')}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.marca || '-')}</td>
        <td class="text-right">${isMaster
          ? '<span class="material-icons text-base text-base-content/25" title="A Master é atualizada pelos JOBs">lock</span>'
          : `<button type="button" class="btn btn-xs btn-square btn-ghost text-error" data-delete-row="${Number(item._row_id)}" data-part="${escapeHtml(item.part_number || '')}" title="Excluir peça" aria-label="Excluir peça ${escapeHtml(item.part_number || '')}"><span class="material-icons text-base">delete</span></button>`}</td>
      </tr>`).join('');
  };

  const renderPagination = (payload) => {
    state.page = Number(payload.page || 1);
    state.pages = Number(payload.pages || 1);
    const total = Number(payload.total || 0);
    state.total = total;
    const start = total ? ((state.page - 1) * state.perPage) + 1 : 0;
    const end = Math.min(state.page * state.perPage, total);
    elements.meta.textContent = total ? `${fmt(start)}–${fmt(end)} de ${fmt(total)} itens` : '0 itens';
    elements.page.textContent = `${state.page} / ${state.pages}`;
  };

  // Valor mais frequente de cada coluna na página carregada: sugestão para o cadastro manual.
  const mostCommon = (items, column) => {
    const counts = new Map();
    items.forEach((item) => {
      const value = String(item[column] || '').trim();
      if (value) counts.set(value, (counts.get(value) || 0) + 1);
    });
    return [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] || '';
  };

  const loadTable = async () => {
    state.loading = true;
    clearFeedback();
    renderSelectedTable();
    elements.empty.classList.add('hidden');
    elements.body.innerHTML = '<tr><td colspan="8" class="py-12 text-center"><span class="loading loading-spinner loading-md text-primary"></span></td></tr>';
    const params = new URLSearchParams({ page: String(state.page), per_page: String(state.perPage), q: state.query });
    try {
      const response = await fetch(`${buildUrl(root.dataset.dataUrl, state.table)}?${params}`, { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar o job.');
      state.filters = { carro: payload.filters?.carro || [], versao: payload.filters?.versao || [], marca: payload.filters?.marca || [] };
      if (!state.query) {
        state.defaults = Object.fromEntries(['carro', 'versao', 'marca'].map((column) => [column, mostCommon(payload.items || [], column)]));
      }
      renderRows(payload.items || []);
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
    const response = await fetch(url, { ...options, headers: { Accept: 'application/json', ...(options.headers || {}) } });
    const isJson = (response.headers.get('content-type') || '').includes('application/json');
    const payload = isJson ? await response.json().catch(() => ({})) : {};
    if (!isJson) {
      throw new Error(response.status === 403 ? 'Você não possui permissão para esta operação.' : 'Resposta inesperada do servidor. Recarregue a página.');
    }
    if (!response.ok || !payload.ok) throw new Error(payload.error || 'A operação não pôde ser concluída.');
    return payload;
  };

  // ----- Cadastro manual de peça -----

  const fillDatalist = (id, values) => {
    const list = byId(id);
    if (list) list.innerHTML = values.map((value) => `<option value="${escapeHtml(value)}"></option>`).join('');
  };

  const openPartModal = () => {
    if (currentTable().is_master) return;
    elements.partTitle.textContent = currentTable().label;
    elements.partForm.reset();
    ['carro', 'versao', 'marca'].forEach((column) => {
      elements.partForm.elements[column].value = state.defaults[column] || '';
      fillDatalist(`fqe-job-${column}-options`, state.filters[column] || []);
    });
    elements.partModal.showModal();
    window.setTimeout(() => elements.partForm.elements.part_number.focus(), 0);
  };

  const savePart = async (event) => {
    event.preventDefault();
    const form = elements.partForm;
    const data = Object.fromEntries(['part_number', 'part_name', 'part_name_eng', 'qtd_carro', 'carro', 'versao', 'marca']
      .map((name) => [name, String(form.elements[name].value || '').trim()]));
    data.part_number = data.part_number.toUpperCase();
    if (!data.part_number) { toast('warning', 'Informe o Part Number.'); form.elements.part_number.focus(); return; }
    if (!data.part_name) { toast('warning', 'Informe o Part Name.'); form.elements.part_name.focus(); return; }
    if (!/^\d+$/.test(data.qtd_carro) || Number(data.qtd_carro) < 1) {
      toast('warning', 'A quantidade por carro deve ser um número inteiro maior que zero.');
      form.elements.qtd_carro.focus();
      return;
    }
    setButtonBusy(elements.partSave, true, 'Salvando');
    try {
      const payload = await requestJson(buildUrl(root.dataset.addPartUrl, state.table), {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
      });
      elements.partModal.close();
      toast('success', payload.message || 'Peça cadastrada.');
      renderCounts(payload.counts);
      state.query = data.part_number;
      elements.search.value = data.part_number;
      state.page = 1;
      await loadTable();
    } catch (error) {
      toast('error', error.message);
    } finally {
      setButtonBusy(elements.partSave, false);
    }
  };

  // ----- Eventos -----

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

  elements.addButton.addEventListener('click', openPartModal);
  elements.partForm.addEventListener('submit', savePart);
  document.querySelectorAll('[data-close-part]').forEach((button) => button.addEventListener('click', () => elements.partModal.close()));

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
    if (formData.get('mode') === 'replace'
      && !(await confirmAction(`Substituir todas as peças de ${currentTable().label} pelo conteúdo da planilha? Peças cadastradas manualmente neste JOB também serão removidas.`))) {
      return;
    }
    setButtonBusy(elements.uploadButton, true, 'Importando');
    try {
      const payload = await requestJson(buildUrl(root.dataset.importUrl, state.table), { method: 'POST', body: formData });
      elements.modal.close();
      renderCounts(payload.counts);
      state.page = 1;
      await loadTable();
      showFeedback(
        `${payload.inserted} incluído(s), ${payload.updated} atualizado(s) e ${payload.skipped} ignorado(s). Master com ${payload.master_total} item(ns).`,
        'success',
      );
    } catch (error) {
      toast('error', error.message || 'Não foi possível importar a planilha.');
    } finally {
      setButtonBusy(elements.uploadButton, false);
    }
  });

  elements.clearButton.addEventListener('click', async () => {
    if (currentTable().is_master) return;
    if (!(await confirmAction(`Excluir todas as peças de ${currentTable().label}? Esta ação não pode ser desfeita.`))) return;
    setButtonBusy(elements.clearButton, true, 'Limpando');
    try {
      const payload = await requestJson(buildUrl(root.dataset.clearUrl, state.table), { method: 'DELETE' });
      toast('success', `${payload.deleted} item(ns) excluído(s). A Master foi atualizada.`);
      renderCounts(payload.counts);
      state.page = 1;
      await loadTable();
    } catch (error) {
      toast('error', error.message);
    } finally {
      setButtonBusy(elements.clearButton, false);
      renderSelectedTable();
    }
  });

  elements.rebuildButton.addEventListener('click', async () => {
    setButtonBusy(elements.rebuildButton, true, 'Reconsolidando');
    try {
      const payload = await requestJson(root.dataset.rebuildUrl, { method: 'POST' });
      toast('success', `Master reconsolidada com ${payload.master_total} item(ns).`);
      renderCounts(payload.counts);
      await loadTable();
    } catch (error) {
      toast('error', error.message);
    } finally {
      setButtonBusy(elements.rebuildButton, false);
    }
  });

  elements.body.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-delete-row]');
    if (!button || currentTable().is_master) return;
    if (!(await confirmAction(`Excluir a peça ${button.dataset.part || ''} de ${currentTable().label}?`))) return;
    button.disabled = true;
    try {
      const payload = await requestJson(buildUrl(root.dataset.deleteUrl, state.table, button.dataset.deleteRow), { method: 'DELETE' });
      renderCounts(payload.counts);
      toast('success', 'Peça excluída e Master atualizada.');
      await loadTable();
    } catch (error) {
      toast('error', error.message);
      button.disabled = false;
    }
  });

  renderSelectedTable();
  loadTable();
})();
