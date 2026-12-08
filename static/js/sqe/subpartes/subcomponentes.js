// Sub-Partes › Subcomponentes: catálogo em tabela (padrão) ou galeria, com foto, saldo e ferramentas de admin.
document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('subcomponentes-root');
  if (!root) return;

  const urls = {
    list: root.dataset.listUrl || '',
    export: root.dataset.exportUrl || '',
    import: root.dataset.importUrl || '',
    clear: root.dataset.clearUrl || '',
    photo: root.dataset.photoUrl || '',
    estoque: root.dataset.estoqueUrl || '',
    excluir: root.dataset.deleteUrl || '',
    editar: root.dataset.editUrl || '',
  };
  const $ = (id) => document.getElementById(id);
  const VIEW_KEY = 'qapp.subcomponentes.view';
  const canManage = root.dataset.canManage === '1';
  const params = new URLSearchParams(window.location.search);

  const els = {
    search: $('sub-search'), marca: $('sub-filter-marca'), modelo: $('sub-filter-modelo'),
    clearFilters: $('sub-clear-filters'), pageSize: $('sub-page-size'), status: $('sub-table-status'),
    tableView: $('sub-table-view'), tbody: $('sub-tbody'), gridView: $('sub-grid-view'), grid: $('sub-card-grid'),
    stateBox: $('sub-state'), pageLabel: $('sub-page-label'),
    first: $('sub-first'), prev: $('sub-prev'), next: $('sub-next'), last: $('sub-last'),
    detailModal: $('sub-detail-modal'), detailTitle: $('sub-detail-title'), detailSubNumber: $('sub-detail-subnumber'),
    detailPhoto: $('sub-detail-photo'), detailPn: $('sub-detail-part-number'), detailPartName: $('sub-detail-part-name'),
    detailModelo: $('sub-detail-modelo'), detailMarca: $('sub-detail-marca'), detailEstoque: $('sub-detail-estoque'),
    detailEstoqueLink: $('sub-detail-estoque-link'), detailPhotoBtn: $('sub-detail-photo-btn'),
    photoModal: $('sub-photo-modal'), photoContext: $('sub-photo-context'), photoFile: $('sub-photo-file'),
    photoDrop: $('sub-photo-drop'), photoName: $('sub-photo-name'), photoCancel: $('sub-photo-cancel'),
    photoSubmit: $('sub-photo-submit'),
    exportBtn: $('sub-export-btn'), importOpen: $('sub-import-open'), importModal: $('sub-import-modal'),
    importFile: $('sub-import-file'), importBtn: $('sub-import-btn'), clearBtn: $('sub-clear-btn'),
  };

  const state = {
    q: params.get('q') || '', marca: params.get('marca') || '', modelo: params.get('modelo') || '',
    page: 1, pages: 1, total: 0, limit: Number(els.pageSize.value) || 25,
    view: readView(), items: [], photoItem: null, photoVersion: '', loading: 0,
  };

  // ---------- utilidades ----------
  const toast = (kind, message) => { if (typeof window.showToast === 'function') window.showToast(kind, message); };
  const fmt = (value) => new Intl.NumberFormat('pt-BR').format(Number(value || 0));
  const dash = (value) => String(value ?? '').trim() || '—';

  function readView() {
    try { return localStorage.getItem(VIEW_KEY) === 'grid' ? 'grid' : 'table'; } catch (_error) { return 'table'; }
  }

  function h(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    Object.entries(attrs).forEach(([key, value]) => {
      if (value === undefined || value === null || value === false) return;
      if (key === 'class') node.className = value;
      else if (key === 'text') node.textContent = value;
      else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? '' : value);
    });
    (Array.isArray(children) ? children : [children]).filter(Boolean).forEach((child) => {
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    });
    return node;
  }

  function photoUrl(item) {
    const url = String(item?.foto_url || '').trim();
    if (!url || !state.photoVersion) return url;
    return `${url}${url.includes('?') ? '&' : '?'}v=${encodeURIComponent(state.photoVersion)}`;
  }

  // Fallback em bloco de texto, sem ícone sobreposto e sem logo de marca no lugar da foto.
  function photo(item, className) {
    const fallback = h('span', { class: `${className} sp-thumb-fallback`, text: 'Sem foto' });
    const src = photoUrl(item);
    if (!src) return fallback;
    const img = h('img', { src, alt: dash(item?.sub_name), class: className, loading: 'lazy' });
    img.addEventListener('error', () => img.replaceWith(fallback), { once: true });
    return img;
  }

  async function fetchJson(url, options = {}) {
    const response = await fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json' }, ...options });
    if (!(response.headers.get('content-type') || '').includes('application/json')) {
      throw new Error(response.redirected || response.status === 401
        ? 'Sessão expirada. Recarregue a página e entre novamente.'
        : `Resposta inesperada do servidor (${response.status}).`);
    }
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || `Falha na requisição (${response.status}).`);
    return data;
  }

  function estoqueLink(item) {
    const url = new URL(urls.estoque, window.location.origin);
    url.searchParams.set('q', item.sub_number || '');
    if (item.marca) url.searchParams.set('marca', item.marca);
    return url.toString();
  }

  function syncUrl() {
    const url = new URL(window.location.href);
    [['q', state.q], ['marca', state.marca], ['modelo', state.modelo]].forEach(([key, value]) => {
      if (value) url.searchParams.set(key, value); else url.searchParams.delete(key);
    });
    window.history.replaceState(null, '', url.toString());
  }

  // ---------- filtros ----------
  function fillSelect(select, values, current, emptyLabel) {
    const options = [new Option(emptyLabel, '')];
    const all = [...values];
    if (current && !all.some((value) => value.toLowerCase() === current.toLowerCase())) all.push(current);
    all.forEach((value) => options.push(new Option(value, value)));
    select.replaceChildren(...options);
    const match = all.find((value) => value.toLowerCase() === current.toLowerCase());
    select.value = match || '';
  }

  function updateFilterUi() {
    els.clearFilters.disabled = !(state.q || state.marca || state.modelo);
  }

  // ---------- renderização ----------
  function stockCell(item) {
    const qty = Number(item.qtd_estoque || 0);
    if (qty === 0) return h('span', { class: 'text-base-content/40', text: '0' });
    return h('a', { href: estoqueLink(item), class: 'link link-hover sp-qty text-primary', title: 'Ver no estoque', onclick: (event) => event.stopPropagation(), text: fmt(qty) });
  }

  function actions(item) {
    return h('div', { class: 'flex justify-end gap-1' }, [
      h('button', { type: 'button', class: 'btn btn-ghost btn-xs btn-square', title: 'Ver detalhes', 'aria-label': `Ver detalhes de ${dash(item.sub_number)}`,
        onclick: (event) => { event.stopPropagation(); openDetail(item); } }, h('i', { class: 'bi bi-eye', 'aria-hidden': 'true' })),
      h('button', { type: 'button', class: 'btn btn-ghost btn-xs btn-square', title: 'Atualizar foto', 'aria-label': `Atualizar foto de ${dash(item.sub_number)}`,
        onclick: (event) => { event.stopPropagation(); openPhoto(item); } }, h('i', { class: 'bi bi-camera', 'aria-hidden': 'true' })),
      canManage ? h('button', { type: 'button', class: 'btn btn-ghost btn-xs btn-square', title: 'Editar nome', 'aria-label': `Editar nome de ${dash(item.sub_number)}`,
        onclick: (event) => { event.stopPropagation(); openEdit(item); } }, h('i', { class: 'bi bi-pencil', 'aria-hidden': 'true' })) : null,
      canManage ? h('button', { type: 'button', class: 'so-admin btn btn-ghost btn-xs btn-square text-error', title: 'Excluir do cadastro (somente com estoque 0)', 'aria-label': `Excluir ${dash(item.sub_number)} do cadastro`,
        onclick: (event) => { event.stopPropagation(); openDelete(item); } }, h('i', { class: 'bi bi-trash3', 'aria-hidden': 'true' })) : null,
    ]);
  }

  // ---------- exclusão (administrador; o backend também confere e bloqueia com saldo ou pedido aberto) ----------
  const edit = { modal: $('sub-edit-modal'), form: $('sub-edit-form'), name: $('sub-edit-name'),
    context: $('sub-edit-context'), error: $('sub-edit-error'), submit: $('sub-edit-submit'),
    cancel: $('sub-edit-cancel'), item: null, saving: false };

  function openEdit(item) {
    if (!edit.modal || edit.saving) return;
    edit.item = item;
    edit.name.value = item.sub_name || '';
    edit.context.textContent = `${dash(item.sub_number)} · ${dash(item.marca)}`;
    edit.error.hidden = true;
    if (els.detailModal.open) els.detailModal.close();
    edit.modal.showModal();
    edit.name.focus();
  }

  edit.form?.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (edit.saving || !edit.item) return;
    const name = edit.name.value.trim();
    if (!name) {
      edit.error.textContent = 'Informe o nome do subcomponente.';
      edit.error.hidden = false;
      edit.name.focus();
      return;
    }
    edit.saving = true;
    edit.submit.disabled = edit.cancel.disabled = true;
    edit.error.hidden = true;
    try {
      const data = await fetchJson(urls.editar.replace(/\/0\/editar$/, `/${edit.item.row_id}/editar`), {
        method: 'POST', headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ sub_number: edit.item.sub_number, sub_name: name }),
      });
      edit.item.sub_name = data.sub_name;
      edit.modal.close();
      toast('success', data.message);
      await load();
    } catch (error) {
      edit.error.textContent = error.message || 'Não foi possível salvar o nome.';
      edit.error.hidden = false;
    } finally {
      edit.saving = false;
      edit.submit.disabled = edit.cancel.disabled = false;
    }
  });
  edit.cancel?.addEventListener('click', () => edit.modal.close());
  edit.modal?.addEventListener('cancel', (event) => { if (edit.saving) event.preventDefault(); });
  $('sub-detail-edit-btn')?.addEventListener('click', () => { if (state.photoItem) openEdit(state.photoItem); });

  const del = {
    modal: $('sub-delete-modal'), form: $('sub-delete-form'), context: $('sub-delete-context'), blocked: $('sub-delete-blocked'),
    blockedText: $('sub-delete-blocked-text'), motivo: $('sub-delete-motivo'), submit: $('sub-delete-submit'), cancel: $('sub-delete-cancel'),
    item: null, saving: false,
  };

  function openDelete(item) {
    if (!del.modal || del.saving) return;
    del.item = item;
    del.context.textContent = `${dash(item.sub_number)} · ${dash(item.sub_name)} · ${dash(item.part_number)} · ${dash(item.marca)}`;
    const saldo = Number(item.qtd_estoque || 0);
    del.blocked.classList.toggle('hidden', !saldo);
    del.blockedText.textContent = saldo ? `Saldo em estoque: ${fmt(saldo)} un. O estoque deve ser 0 para excluir.` : '';
    del.submit.disabled = Boolean(saldo);
    del.motivo.value = '';
    if (els.detailModal.open) els.detailModal.close();
    del.modal.showModal();
  }

  async function submitDelete(event) {
    event.preventDefault();
    if (!del.item || del.saving || Number(del.item.qtd_estoque || 0) !== 0) return;
    del.saving = true;
    del.submit.disabled = true;
    try {
      const data = await fetchJson(urls.excluir.replace(/\/0\/excluir$/, `/${del.item.row_id}/excluir`), {
        method: 'POST',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ sub_number: del.item.sub_number, motivo: del.motivo.value.trim() }),
      });
      toast('success', data.message || 'Sub-parte excluída.');
      del.modal.close();
      load();
    } catch (error) {
      toast('error', error.message || 'Não foi possível excluir.');
    } finally {
      del.saving = false;
      del.submit.disabled = Number(del.item.qtd_estoque || 0) !== 0;
    }
  }

  del.form?.addEventListener('submit', submitDelete);
  del.cancel?.addEventListener('click', () => del.modal.close());

  function rowFor(item) {
    const open = () => openDetail(item);
    return h('tr', {
      class: 'sp-row', tabindex: '0',
      onclick: open,
      onkeydown: (event) => { if (event.target === event.currentTarget && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); open(); } },
    }, [
      h('td', {}, photo(item, 'sp-thumb')),
      h('td', { class: 'sp-mono whitespace-nowrap font-bold text-primary', text: dash(item.sub_number) }),
      h('td', { class: 'min-w-[12rem]' }, h('span', { class: 'sp-clamp-2 font-semibold', title: item.sub_name || '', text: dash(item.sub_name) })),
      h('td', { class: 'min-w-[14rem]' }, [
        h('span', { class: 'sp-mono block text-xs font-bold', text: dash(item.part_number) }),
        h('span', { class: 'sp-clamp-2 text-xs text-base-content/65', title: item.part_name || '', text: dash(item.part_name) }),
      ]),
      h('td', { class: 'whitespace-nowrap', text: dash(item.modelo) }),
      h('td', {}, h('span', { class: 'badge badge-outline badge-sm whitespace-nowrap', text: dash(item.marca) })),
      h('td', { class: 'text-right' }, stockCell(item)),
      h('td', {}, actions(item)),
    ]);
  }

  function cardFor(item) {
    const open = () => openDetail(item);
    return h('article', {
      class: 'sp-panel overflow-hidden transition hover:border-primary focus-visible:border-primary focus-visible:outline-none',
      tabindex: '0', role: 'button', 'aria-label': `Ver detalhes de ${dash(item.sub_number)}`,
      onclick: open,
      onkeydown: (event) => { if (event.target === event.currentTarget && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); open(); } },
    }, [
      photo(item, 'sp-photo'),
      h('div', { class: 'space-y-2 border-t border-base-300 p-3' }, [
        h('div', { class: 'flex items-start justify-between gap-2' }, [
          h('span', { class: 'sp-mono truncate text-sm font-bold text-primary', text: dash(item.sub_number) }),
          h('span', { class: 'badge badge-outline badge-sm shrink-0', text: dash(item.marca) }),
        ]),
        h('h3', { class: 'sp-clamp-2 min-h-[2.5rem] font-semibold leading-tight', title: item.sub_name || '', text: dash(item.sub_name) }),
        h('p', { class: 'truncate text-xs text-base-content/60', title: `${item.part_number} · ${item.part_name}`, text: `${dash(item.part_number)} · ${dash(item.modelo)}` }),
        h('div', { class: 'flex items-center justify-between gap-2 border-t border-base-300 pt-2 text-xs' }, [
          h('span', { class: 'text-base-content/60' }, ['Estoque: ', stockCell(item)]),
          actions(item),
        ]),
      ]),
    ]);
  }

  function setView(view) {
    state.view = view === 'grid' ? 'grid' : 'table';
    try { localStorage.setItem(VIEW_KEY, state.view); } catch (_error) { /* preferência opcional */ }
    document.querySelectorAll('[data-view]').forEach((button) => {
      const active = button.dataset.view === state.view;
      button.setAttribute('aria-pressed', String(active));
      button.classList.toggle('btn-active', active);
    });
    render();
  }

  function showState(kind, message, retry) {
    els.stateBox.classList.remove('hidden');
    els.stateBox.className = `p-10 text-center text-sm ${kind === 'error' ? 'text-error' : 'text-base-content/60'}`;
    const children = [];
    if (kind === 'loading') children.push(h('span', { class: 'loading loading-spinner loading-sm mr-2 align-middle' }));
    children.push(message);
    if (retry) children.push(h('div', { class: 'mt-3' }, h('button', { type: 'button', class: 'btn btn-sm btn-outline', text: 'Tentar novamente', onclick: retry })));
    if (kind === 'empty' && (state.q || state.marca || state.modelo)) {
      children.push(h('div', { class: 'mt-3' }, h('button', { type: 'button', class: 'btn btn-sm btn-outline', text: 'Limpar filtros', onclick: clearFilters })));
    }
    els.stateBox.replaceChildren(...children);
    els.tableView.classList.add('hidden');
    els.gridView.classList.add('hidden');
  }

  function render() {
    const hasItems = state.items.length > 0;
    if (!hasItems) return;
    els.stateBox.classList.add('hidden');
    els.tableView.classList.toggle('hidden', state.view !== 'table');
    els.gridView.classList.toggle('hidden', state.view !== 'grid');
    if (state.view === 'table') els.tbody.replaceChildren(...state.items.map(rowFor));
    else els.grid.replaceChildren(...state.items.map(cardFor));
  }

  function updatePagination() {
    els.pageLabel.textContent = state.total ? `Página ${state.page} de ${state.pages}` : '—';
    els.first.disabled = els.prev.disabled = state.page <= 1;
    els.next.disabled = els.last.disabled = state.page >= state.pages;
  }

  // ---------- dados ----------
  async function load() {
    const ticket = ++state.loading;
    const url = new URL(urls.list, window.location.origin);
    url.searchParams.set('limit', String(state.limit));
    url.searchParams.set('offset', String((state.page - 1) * state.limit));
    if (state.q) url.searchParams.set('q', state.q);
    if (state.marca) url.searchParams.set('marca', state.marca);
    if (state.modelo) { url.searchParams.set('modelo', state.modelo); url.searchParams.set('modelo_exato', '1'); }

    if (!state.items.length) showState('loading', 'Carregando subcomponentes...');
    els.status.textContent = 'Carregando...';
    try {
      const data = await fetchJson(url.toString());
      if (ticket !== state.loading) return;  // resposta antiga de um filtro já trocado
      state.total = Number(data.total || 0);
      state.pages = Math.max(Math.ceil(state.total / state.limit), 1);
      if (state.page > state.pages) { state.page = state.pages; load(); return; }
      state.items = Array.isArray(data.items) ? data.items : [];
      fillSelect(els.marca, data.facets?.marcas || [], state.marca, 'Todas as marcas');
      fillSelect(els.modelo, data.facets?.modelos || [], state.modelo, 'Todos os modelos');
      const start = state.total ? (state.page - 1) * state.limit + 1 : 0;
      const end = state.total ? start + state.items.length - 1 : 0;
      els.status.textContent = state.total
        ? `${fmt(state.total)} subcomponente${state.total === 1 ? '' : 's'} · exibindo ${fmt(start)}–${fmt(end)}`
        : 'Nenhum subcomponente encontrado';
      if (!state.items.length) showState('empty', state.q || state.marca || state.modelo ? 'Nenhum subcomponente corresponde aos filtros.' : 'O catálogo ainda não tem subcomponentes.');
      else render();
    } catch (error) {
      if (ticket !== state.loading) return;
      state.items = [];
      state.total = 0;
      state.pages = 1;
      els.status.textContent = 'Erro ao carregar';
      showState('error', error.message || 'Erro ao carregar dados.', load);
    }
    updatePagination();
    updateFilterUi();
  }

  function applyFilters() {
    state.q = els.search.value.trim();
    state.marca = els.marca.value;
    state.modelo = els.modelo.value;
    state.page = 1;
    syncUrl();
    load();
  }

  function clearFilters() {
    els.search.value = '';
    state.marca = '';
    state.modelo = '';
    els.marca.value = '';
    els.modelo.value = '';
    applyFilters();
  }

  // ---------- detalhe e foto ----------
  function showModal(modal) {
    if (typeof modal?.showModal === 'function') modal.showModal(); else modal?.setAttribute('open', 'open');
  }

  function openDetail(item) {
    state.photoItem = item;
    els.detailTitle.textContent = dash(item.sub_name);
    els.detailSubNumber.textContent = dash(item.sub_number);
    els.detailPhoto.replaceChildren(photo(item, 'sp-photo'));
    els.detailPn.textContent = dash(item.part_number);
    els.detailPartName.textContent = dash(item.part_name);
    els.detailModelo.textContent = dash(item.modelo);
    els.detailMarca.textContent = dash(item.marca);
    els.detailEstoque.textContent = `${fmt(item.qtd_estoque)} un.`;
    els.detailEstoqueLink.href = estoqueLink(item);
    els.detailEstoqueLink.classList.toggle('hidden', !(Number(item.qtd_estoque) > 0));
    showModal(els.detailModal);
  }

  function resetPhotoPreview() {
    const current = $('sub-photo-preview');
    if (current?.tagName === 'IMG') URL.revokeObjectURL(current.src);
    current?.replaceWith(h('span', { id: 'sub-photo-preview', class: 'sp-thumb sp-thumb-fallback sp-dropzone-preview', text: 'Sem foto' }));
    els.photoName.textContent = 'Selecione ou arraste uma imagem';
    els.photoSubmit.disabled = true;
  }

  function openPhoto(item) {
    state.photoItem = item;
    els.photoFile.value = '';
    resetPhotoPreview();
    els.photoContext.textContent = `${dash(item.sub_name)} · ${dash(item.sub_number)} · ${dash(item.marca)}`;
    if (els.detailModal.open) els.detailModal.close();
    showModal(els.photoModal);
  }

  function previewPhoto(file) {
    if (!file) return resetPhotoPreview();
    if (!String(file.type || '').startsWith('image/')) {
      toast('warning', 'Selecione um arquivo de imagem.');
      els.photoFile.value = '';
      return resetPhotoPreview();
    }
    resetPhotoPreview();
    $('sub-photo-preview').replaceWith(h('img', { id: 'sub-photo-preview', class: 'sp-dropzone-preview', alt: 'Pré-visualização', src: URL.createObjectURL(file) }));
    els.photoName.textContent = file.name;
    els.photoSubmit.disabled = false;
  }

  async function uploadPhoto() {
    const file = els.photoFile.files?.[0];
    if (!state.photoItem || !file) return;
    const formData = new FormData();
    formData.set('marca', String(state.photoItem.marca || ''));
    formData.set('sub_number', String(state.photoItem.sub_number || ''));
    formData.set('foto', file, file.name);
    els.photoSubmit.disabled = true;
    els.photoSubmit.innerHTML = '<span class="loading loading-spinner loading-sm"></span>Enviando...';
    try {
      const data = await fetchJson(urls.photo, { method: 'POST', body: formData });
      toast('success', data.message || 'Foto atualizada.');
      state.photoVersion = String(Date.now());
      els.photoModal.close();
      load();
    } catch (error) {
      toast('error', error.message || 'Erro ao atualizar a foto.');
      els.photoSubmit.disabled = false;
    } finally {
      els.photoSubmit.innerHTML = '<i class="bi bi-upload" aria-hidden="true"></i>Enviar foto';
    }
  }

  // ---------- ferramentas (admin; o backend também exige administrador) ----------
  async function importFile() {
    const file = els.importFile?.files?.[0];
    if (!file) { toast('warning', 'Selecione um arquivo XLSX.'); return; }
    const formData = new FormData();
    formData.set('file', file, file.name);
    els.importBtn.disabled = true;
    try {
      const data = await fetchJson(urls.import, { method: 'POST', body: formData });
      toast('success', data.message || 'Importação concluída.');
      els.importModal.close();
      els.importFile.value = '';
      state.page = 1;
      load();
    } catch (error) {
      toast('error', error.message || 'Erro ao importar o arquivo.');
    } finally {
      els.importBtn.disabled = false;
    }
  }

  async function clearCatalog() {
    if (typeof window.confirmDialog !== 'function') return;
    const confirmed = await window.confirmDialog(
      'Remover TODOS os subcomponentes do catálogo, independentemente dos filtros? Esta ação não pode ser desfeita. Exporte o XLSX antes, se precisar de cópia.',
    );
    if (!confirmed) return;
    try {
      const data = await fetchJson(urls.clear, { method: 'POST' });
      toast('success', data.message || 'Catálogo limpo.');
      state.page = 1;
      state.items = [];
      load();
    } catch (error) {
      toast('error', error.message || 'Erro ao limpar o catálogo.');
    }
  }

  // ---------- eventos ----------
  let timer = null;
  els.search.addEventListener('input', () => { window.clearTimeout(timer); timer = window.setTimeout(applyFilters, 300); });
  els.marca.addEventListener('change', () => { els.modelo.value = ''; applyFilters(); });
  els.modelo.addEventListener('change', applyFilters);
  els.clearFilters.addEventListener('click', clearFilters);
  els.pageSize.addEventListener('change', () => { state.limit = Number(els.pageSize.value) || 25; state.page = 1; load(); });
  els.first.addEventListener('click', () => { state.page = 1; load(); });
  els.prev.addEventListener('click', () => { state.page = Math.max(1, state.page - 1); load(); });
  els.next.addEventListener('click', () => { state.page = Math.min(state.pages, state.page + 1); load(); });
  els.last.addEventListener('click', () => { state.page = state.pages; load(); });
  document.querySelectorAll('[data-view]').forEach((button) => button.addEventListener('click', () => setView(button.dataset.view)));

  els.detailPhotoBtn.addEventListener('click', () => { if (state.photoItem) openPhoto(state.photoItem); });
  $('sub-detail-delete-btn')?.addEventListener('click', () => { if (state.photoItem) openDelete(state.photoItem); });
  els.photoFile.addEventListener('change', () => previewPhoto(els.photoFile.files?.[0]));
  els.photoCancel.addEventListener('click', () => els.photoModal.close());
  els.photoSubmit.addEventListener('click', uploadPhoto);
  ['dragenter', 'dragover'].forEach((name) => els.photoDrop.addEventListener(name, (event) => { event.preventDefault(); els.photoDrop.classList.add('is-dragover'); }));
  ['dragleave', 'drop'].forEach((name) => els.photoDrop.addEventListener(name, () => els.photoDrop.classList.remove('is-dragover')));
  els.photoDrop.addEventListener('drop', (event) => {
    event.preventDefault();
    const file = event.dataTransfer?.files?.[0];
    if (!file) return;
    const transfer = new DataTransfer();
    transfer.items.add(file);
    els.photoFile.files = transfer.files;
    previewPhoto(file);
  });

  els.exportBtn?.addEventListener('click', () => { window.location.href = urls.export; });
  els.importOpen?.addEventListener('click', () => { document.activeElement?.blur(); showModal(els.importModal); });
  els.importBtn?.addEventListener('click', importFile);
  els.clearBtn?.addEventListener('click', () => { document.activeElement?.blur(); clearCatalog(); });

  els.search.value = state.q;
  setView(state.view);
  load();
});
