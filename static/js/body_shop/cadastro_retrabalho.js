(function(){
  const root = document.getElementById('body-cadastro-retrabalho');
  if (!root) return;

  const urls = {
    list: root.dataset.listUrl,
    save: root.dataset.saveUrl,
    master: root.dataset.masterUrl,
    deleteTemplate: root.dataset.deleteUrlTemplate,
  };

  const state = {
    records: [],
    parts: [],
    editingId: '',
    tab: 'ver',
  };

  const tabs = Array.from(root.querySelectorAll('[data-cadastro-tab]'));
  const panels = Array.from(root.querySelectorAll('[data-cadastro-panel]'));
  const form = root.querySelector('[data-form]');
  const table = root.querySelector('[data-record-table]');
  const count = root.querySelector('[data-record-count]');
  const formTitle = root.querySelector('[data-form-title]');
  const filterBrand = root.querySelector('[data-filter-brand]');
  const filterSearch = root.querySelector('[data-filter-search]');
  const partsModal = root.querySelector('[data-parts-modal]');
  const partsSearch = root.querySelector('[data-parts-search]');
  const partsList = root.querySelector('[data-parts-list]');

  function escapeHtml(value){
    return String(value || '').replace(/[&<>"']/g, char => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[char]));
  }

  function debounce(fn, delay){
    let timer = null;
    return function(...args){
      window.clearTimeout(timer);
      timer = window.setTimeout(() => fn.apply(this, args), delay);
    };
  }

  function field(name){
    return form.querySelector(`[data-field="${name}"]`);
  }

  function getPayload(){
    const payload = {};
    form.querySelectorAll('[data-field]').forEach(input => {
      payload[input.dataset.field] = input.value.trim();
    });
    return payload;
  }

  function setPayload(item){
    form.querySelectorAll('[data-field]').forEach(input => {
      input.value = item[input.dataset.field] || '';
    });
    state.editingId = item.id ? String(item.id) : '';
    formTitle.textContent = state.editingId ? `Editando ${item.display_id || item.id}` : 'Novo cadastro';
  }

  function resetForm(){
    form.reset();
    field('id').value = '';
    field('predio').value = 'Body Shop';
    state.editingId = '';
    formTitle.textContent = 'Novo cadastro';
  }

  function deleteUrl(id){
    return urls.deleteTemplate.replace('/0/delete', `/${id}/delete`);
  }

  function showTab(name){
    state.tab = name || 'ver';
    panels.forEach(panel => {
      panel.classList.toggle('hidden', panel.dataset.cadastroPanel !== state.tab);
    });
    tabs.forEach(tab => {
      const active = tab.dataset.cadastroTab === state.tab;
      tab.setAttribute('aria-selected', active ? 'true' : 'false');
      tab.classList.toggle('border-primary', active);
      tab.classList.toggle('bg-primary/10', active);
      tab.classList.toggle('border-base-300', !active);
      tab.classList.toggle('bg-base-200/60', !active);
    });
  }

  function renderTable(){
    count.textContent = `${state.records.length} ${state.records.length === 1 ? 'registro' : 'registros'}`;
    if (!state.records.length) {
      table.innerHTML = '<tr><td colspan="6" class="py-8 text-center text-base-content/60">Nenhum cadastro encontrado.</td></tr>';
      return;
    }
    table.innerHTML = state.records.map(item => `
      <tr>
        <td>
          <span class="font-mono text-xs font-semibold">${escapeHtml(item.display_id || item.id)}</span>
        </td>
        <td>${escapeHtml(item.marca_label || item.marca)}</td>
        <td>
          <div class="font-mono text-sm font-semibold">${escapeHtml(item.part_number)}</div>
          <div class="max-w-xs truncate text-xs text-base-content/55">${escapeHtml(item.part_name || item.modelo || '')}</div>
        </td>
        <td>
          <div class="font-semibold">${escapeHtml(item.atividade)}</div>
          <div class="max-w-xs truncate text-xs text-base-content/55">${escapeHtml(item.problema || '')}</div>
        </td>
        <td>${item.code ? `<span class="badge badge-outline">${escapeHtml(item.code)}</span>` : '<span class="text-base-content/35">-</span>'}</td>
        <td>
          <div class="flex justify-end gap-2">
            <button type="button" class="btn btn-ghost btn-xs" data-edit="${item.id}" title="Editar">
              <span class="material-icons text-base">edit</span>
            </button>
            <button type="button" class="btn btn-ghost btn-xs text-error" data-delete="${item.id}" title="Excluir">
              <span class="material-icons text-base">delete</span>
            </button>
          </div>
        </td>
      </tr>
    `).join('');
  }

  async function loadRecords(){
    const params = new URLSearchParams();
    if (filterBrand.value) params.set('marca', filterBrand.value);
    if (filterSearch.value.trim()) params.set('q', filterSearch.value.trim());
    table.innerHTML = '<tr><td colspan="6" class="py-8 text-center text-base-content/60">Carregando cadastros...</td></tr>';
    const response = await fetch(`${urls.list}?${params.toString()}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Falha ao carregar cadastros.');
    state.records = data.items || [];
    renderTable();
  }

  async function saveRecord(event){
    event.preventDefault();
    const payload = getPayload();
    const response = await fetch(urls.save, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.message || 'Falha ao salvar cadastro.');
    window.showToast && window.showToast('success', 'Cadastro salvo.');
    resetForm();
    showTab('ver');
    await loadRecords();
  }

  async function removeRecord(id){
    if (!(await window.confirmDialog('Deseja excluir este cadastro de retrabalho?'))) return;
    const response = await fetch(deleteUrl(id), { method: 'POST' });
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.message || 'Falha ao excluir cadastro.');
    window.showToast && window.showToast('success', 'Cadastro excluído.');
    await loadRecords();
  }

  function editRecord(id){
    const item = state.records.find(record => String(record.id) === String(id));
    if (!item) return;
    setPayload(item);
    showTab('formulario');
    form.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function renderParts(){
    if (!state.parts.length) {
      partsList.innerHTML = '<div class="p-5 text-sm text-base-content/60">Nenhuma peça encontrada para a busca atual.</div>';
      return;
    }
    partsList.innerHTML = state.parts.map(part => `
      <button type="button" class="block w-full p-4 text-left transition hover:bg-base-200/70" data-select-part="${escapeHtml(part.part_number)}">
        <span class="flex flex-wrap items-start justify-between gap-3">
          <span class="min-w-0">
            <span class="block font-mono text-sm font-semibold text-primary">${escapeHtml(part.part_number)}</span>
            <span class="mt-1 block font-semibold">${escapeHtml(part.part_name || part.part_name_eng || 'Sem descrição')}</span>
            <span class="mt-1 block text-xs text-base-content/55">${escapeHtml(part.modelo || '')} ${part.estacao ? '• ' + escapeHtml(part.estacao) : ''}</span>
          </span>
          <span class="badge badge-outline">${escapeHtml(part.predio || 'Body Shop')}</span>
        </span>
      </button>
    `).join('');
  }

  async function loadParts(){
    const marca = field('marca').value;
    if (!marca) {
      window.showToast && window.showToast('warning', 'Selecione uma marca antes de buscar peças.');
      return;
    }
    if (typeof partsModal.showModal === 'function') partsModal.showModal();
    partsList.innerHTML = '<div class="p-5 text-sm text-base-content/60">Buscando peças...</div>';
    const params = new URLSearchParams({ marca, limit: '120' });
    if (partsSearch.value.trim()) params.set('q', partsSearch.value.trim());
    const response = await fetch(`${urls.master}?${params.toString()}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Falha ao buscar peças.');
    state.parts = data.items || [];
    renderParts();
  }

  function selectPart(partNumber){
    const item = state.parts.find(part => part.part_number === partNumber);
    if (!item) return;
    field('part_number').value = item.part_number || '';
    field('part_name').value = item.part_name || item.part_name_eng || '';
    field('modelo').value = item.modelo || '';
    if (item.predio) field('predio').value = item.predio;
    partsModal.close();
  }

  form.addEventListener('submit', event => {
    saveRecord(event).catch(error => window.showToast && window.showToast('error', error.message));
  });

  root.querySelectorAll('[data-reset-form]').forEach(button => {
    button.addEventListener('click', resetForm);
  });

  tabs.forEach(tab => {
    tab.addEventListener('click', () => showTab(tab.dataset.cadastroTab));
  });

  root.querySelector('[data-refresh-list]').addEventListener('click', () => {
    loadRecords().catch(error => window.showToast && window.showToast('error', error.message));
  });

  filterBrand.addEventListener('change', () => {
    loadRecords().catch(error => window.showToast && window.showToast('error', error.message));
  });

  filterSearch.addEventListener('input', debounce(() => {
    loadRecords().catch(error => window.showToast && window.showToast('error', error.message));
  }, 280));

  table.addEventListener('click', event => {
    const editButton = event.target.closest('[data-edit]');
    const deleteButton = event.target.closest('[data-delete]');
    if (editButton) editRecord(editButton.dataset.edit);
    if (deleteButton) {
      removeRecord(deleteButton.dataset.delete).catch(error => window.showToast && window.showToast('error', error.message));
    }
  });

  root.querySelector('[data-load-parts]').addEventListener('click', () => {
    loadParts().catch(error => window.showToast && window.showToast('error', error.message));
  });

  root.querySelector('[data-close-parts]').addEventListener('click', () => partsModal.close());
  partsSearch.addEventListener('input', debounce(() => {
    loadParts().catch(error => window.showToast && window.showToast('error', error.message));
  }, 280));
  partsList.addEventListener('click', event => {
    const button = event.target.closest('[data-select-part]');
    if (button) selectPart(button.dataset.selectPart);
  });

  loadRecords().catch(error => window.showToast && window.showToast('error', error.message));
  showTab('ver');
})();
