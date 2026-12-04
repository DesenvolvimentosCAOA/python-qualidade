document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('subcomponentes-root');
  if (!root) return;

  const urls = {
    list: root.dataset.listUrl || '',
    export: root.dataset.exportUrl || '',
    import: root.dataset.importUrl || '',
    clear: root.dataset.clearUrl || '',
    photo: root.dataset.photoUrl || '',
  };

  const els = {
    search: document.getElementById('sub-search'),
    filterMarca: document.getElementById('sub-filter-marca'),
    filterModelo: document.getElementById('sub-filter-modelo'),
    refresh: document.getElementById('sub-refresh'),
    clearFilters: document.getElementById('sub-clear-filters'),
    pageSize: document.getElementById('sub-page-size'),
    pageLabel: document.getElementById('sub-page-label'),
    statTotal: document.getElementById('sub-stat-total'),
    statPage: document.getElementById('sub-stat-page'),
    first: document.getElementById('sub-first'),
    prev: document.getElementById('sub-prev'),
    next: document.getElementById('sub-next'),
    last: document.getElementById('sub-last'),
    cardGrid: document.getElementById('sub-card-grid'),
    cardTemplate: document.getElementById('sub-card-template'),
    empty: document.getElementById('sub-empty'),
    status: document.getElementById('sub-table-status'),
    detailModal: document.getElementById('sub-detail-modal'),
    detailPhoto: document.getElementById('sub-detail-photo'),
    detailTitle: document.getElementById('sub-detail-title'),
    detailSubNumber: document.getElementById('sub-detail-subnumber'),
    detailPartNumber: document.getElementById('sub-detail-part-number'),
    detailPartName: document.getElementById('sub-detail-part-name'),
    detailModelo: document.getElementById('sub-detail-modelo'),
    detailMarca: document.getElementById('sub-detail-marca'),
    toolsToggle: document.getElementById('sub-tools-toggle'),
    toolsCard: document.getElementById('sub-tools-card'),
    toolsMsg: document.getElementById('sub-tools-msg'),
    exportBtn: document.getElementById('sub-export-btn'),
    importFile: document.getElementById('sub-import-file'),
    importBtn: document.getElementById('sub-import-btn'),
    clearBtn: document.getElementById('sub-clear-btn'),
    photoModal: document.getElementById('sub-photo-modal'),
    photoContext: document.getElementById('sub-photo-context'),
    photoFile: document.getElementById('sub-photo-file'),
    photoMsg: document.getElementById('sub-photo-msg'),
    photoCancel: document.getElementById('sub-photo-cancel'),
    photoSubmit: document.getElementById('sub-photo-submit'),
  };

  const state = {
    q: '',
    marca: '',
    modelo: '',
    page: 1,
    pages: 1,
    total: 0,
    limit: Number.parseInt(String(els.pageSize?.value || '12'), 10) || 12,
    photoItem: null,
    photoVersion: '',
  };

  function showToast(type, message) {
    if (window.showToast) {
      window.showToast(type, message);
      return;
    }
    alert(message);
  }

  function showToolsMsg(message, ok) {
    if (!els.toolsMsg) return;
    els.toolsMsg.className = `alert mt-3 ${ok ? 'alert-success' : 'alert-error'}`;
    els.toolsMsg.textContent = message;
    els.toolsMsg.classList.remove('hidden');
  }

  function clearToolsMsg() {
    if (!els.toolsMsg) return;
    els.toolsMsg.classList.add('hidden');
    els.toolsMsg.textContent = '';
  }

  function showPhotoMsg(message, ok) {
    if (!els.photoMsg) return;
    els.photoMsg.className = `alert mt-3 ${ok ? 'alert-success' : 'alert-error'}`;
    els.photoMsg.textContent = message;
    els.photoMsg.classList.remove('hidden');
  }

  function clearPhotoMsg() {
    if (!els.photoMsg) return;
    els.photoMsg.classList.add('hidden');
    els.photoMsg.textContent = '';
  }

  function updatePaginationUi() {
    if (els.pageLabel) els.pageLabel.textContent = `${state.page} / ${state.pages}`;
    if (els.first) els.first.disabled = state.page <= 1;
    if (els.prev) els.prev.disabled = state.page <= 1;
    if (els.next) els.next.disabled = state.page >= state.pages;
    if (els.last) els.last.disabled = state.page >= state.pages;
  }

  function cardPhoto(item) {
    const url = String(item?.foto_url || '').trim();
    if (!url) return '/static/img/brands/chery.png';
    if (!state.photoVersion) return url;
    return `${url}${url.includes('?') ? '&' : '?'}v=${encodeURIComponent(state.photoVersion)}`;
  }

  function textOrDash(value) {
    const text = String(value ?? '').trim();
    return text || '-';
  }

  function formatNumber(value) {
    return new Intl.NumberFormat('pt-BR').format(Number(value || 0));
  }

  function openDetail(item) {
    if (!els.detailModal) return;
    if (els.detailPhoto) {
      els.detailPhoto.src = cardPhoto(item);
      els.detailPhoto.alt = String(item?.sub_name || 'Sub componente');
      els.detailPhoto.onerror = () => {
        if (!els.detailPhoto) return;
        els.detailPhoto.onerror = null;
        els.detailPhoto.src = '/static/img/brands/chery.png';
      };
    }
    if (els.detailTitle) els.detailTitle.textContent = textOrDash(item?.sub_name);
    if (els.detailSubNumber) els.detailSubNumber.textContent = `Sub Number: ${textOrDash(item?.sub_number)}`;
    if (els.detailPartNumber) els.detailPartNumber.textContent = textOrDash(item?.part_number);
    if (els.detailPartName) els.detailPartName.textContent = textOrDash(item?.part_name);
    if (els.detailModelo) els.detailModelo.textContent = textOrDash(item?.modelo);
    if (els.detailMarca) els.detailMarca.textContent = textOrDash(item?.marca);

    if (typeof els.detailModal.showModal === 'function') {
      els.detailModal.showModal();
    } else {
      els.detailModal.setAttribute('open', 'open');
    }
  }

  function openPhotoUpload(item) {
    state.photoItem = item || null;
    clearPhotoMsg();
    if (els.photoFile) els.photoFile.value = '';
    if (els.photoContext) {
      els.photoContext.textContent = `${textOrDash(item?.sub_name)} · ${textOrDash(item?.sub_number)} · ${textOrDash(item?.marca)}`;
    }
    if (typeof els.photoModal?.showModal === 'function') {
      els.photoModal.showModal();
    } else {
      els.photoModal?.setAttribute('open', 'open');
    }
  }

  function renderCards(items) {
    if (!els.cardGrid || !els.cardTemplate) return;
    els.cardGrid.innerHTML = '';
    const hasItems = Array.isArray(items) && items.length > 0;
    els.empty?.classList.toggle('hidden', hasItems);

    items.forEach((item) => {
      const clone = els.cardTemplate.content.cloneNode(true);
      const card = clone.querySelector('article');
      const img = clone.querySelector('.sub-card-photo');
      const title = clone.querySelector('.sub-card-title');
      const model = clone.querySelector('.sub-card-model');
      const marca = clone.querySelector('.sub-card-marca');
      const subNumber = clone.querySelector('.sub-card-sub-number');
      const partNumber = clone.querySelector('.sub-card-part-number');
      const photoBtn = clone.querySelector('.sub-card-photo-btn');

      if (img) {
        img.src = cardPhoto(item);
        img.alt = String(item.sub_name || 'Sub componente');
        img.onerror = () => {
          img.onerror = null;
          img.src = '/static/img/brands/chery.png';
        };
      }
      if (title) title.textContent = textOrDash(item.sub_name);
      if (model) model.textContent = `Modelo: ${item.modelo || '-'}`;
      if (marca) marca.textContent = textOrDash(item.marca);
      if (subNumber) subNumber.textContent = textOrDash(item.sub_number);
      if (partNumber) partNumber.textContent = textOrDash(item.part_number);

      if (card) {
        card.classList.add('cursor-pointer', 'hover:-translate-y-0.5', 'hover:border-primary/45', 'hover:shadow-md', 'transition-all');
        card.setAttribute('role', 'button');
        card.tabIndex = 0;
        card.addEventListener('click', () => openDetail(item));
        card.addEventListener('keydown', (event) => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            openDetail(item);
          }
        });
      }

      photoBtn?.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        openPhotoUpload(item);
      });

      els.cardGrid.appendChild(clone);
    });
  }

  async function uploadPhoto() {
    if (!urls.photo || !state.photoItem) return;
    const file = els.photoFile?.files?.[0];
    if (!file) {
      showPhotoMsg('Selecione uma imagem para upload.', false);
      return;
    }

    const formData = new FormData();
    formData.set('marca', String(state.photoItem.marca || ''));
    formData.set('sub_number', String(state.photoItem.sub_number || ''));
    formData.set('foto', file, file.name);

    if (els.photoSubmit) els.photoSubmit.disabled = true;
    try {
      const res = await fetch(urls.photo, {
        method: 'POST',
        body: formData,
        credentials: 'same-origin',
      });
      const data = await res.json().catch(() => ({ ok: false }));
      if (!res.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${res.status}`);
      }
      showPhotoMsg(data.message || 'Foto atualizada com sucesso.', true);
      showToast('success', data.message || 'Foto atualizada com sucesso.');
      state.photoVersion = String(Date.now());
      if (els.photoModal?.close) els.photoModal.close();
      await loadTable();
    } catch (error) {
      showPhotoMsg(error.message || 'Erro ao atualizar foto.', false);
      showToast('error', error.message || 'Erro ao atualizar foto.');
    } finally {
      if (els.photoSubmit) els.photoSubmit.disabled = false;
    }
  }

  async function loadTable() {
    if (!urls.list || !els.cardGrid) return;
    const url = new URL(urls.list, window.location.origin);
    url.searchParams.set('limit', String(state.limit));
    url.searchParams.set('offset', String((state.page - 1) * state.limit));
    if (state.q) url.searchParams.set('q', state.q);
    if (state.marca) url.searchParams.set('marca', state.marca);
    if (state.modelo) url.searchParams.set('modelo', state.modelo);

    els.cardGrid.innerHTML = '<div class="col-span-full rounded-lg border border-base-300 bg-base-100 py-10 text-center text-base-content/70"><span class="loading loading-spinner"></span><p class="mt-2">Carregando subcomponentes...</p></div>';
    if (els.status) els.status.textContent = '';

    try {
      const res = await fetch(url.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const data = await res.json().catch(() => ({ ok: false }));
      if (!res.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${res.status}`);
      }

      state.total = Number(data.total || 0);
      state.pages = Math.max(Math.ceil(state.total / Math.max(state.limit, 1)), 1);
      if (state.page > state.pages) {
        state.page = state.pages;
        return loadTable();
      }

      const items = Array.isArray(data.items) ? data.items : [];
      renderCards(items);
      if (els.statTotal) els.statTotal.textContent = formatNumber(state.total);
      if (els.statPage) els.statPage.textContent = formatNumber(items.length);
      if (els.status) {
        const start = state.total > 0 ? ((state.page - 1) * state.limit) + 1 : 0;
        const end = start > 0 ? start + items.length - 1 : 0;
        els.status.textContent = `${formatNumber(items.length)} exibido(s). Página ${state.page}/${state.pages} (${formatNumber(start)}-${formatNumber(end)} de ${formatNumber(state.total)}).`;
      }
      updatePaginationUi();
    } catch (error) {
      els.cardGrid.innerHTML = '<div class="col-span-full rounded-lg border border-error/30 bg-error/10 py-8 text-center text-error">Erro ao carregar dados.</div>';
      if (els.status) els.status.textContent = String(error.message || '');
      els.empty?.classList.add('hidden');
      state.total = 0;
      state.pages = 1;
      if (els.statTotal) els.statTotal.textContent = '0';
      if (els.statPage) els.statPage.textContent = '0';
      updatePaginationUi();
    }
  }

  async function importFile() {
    if (!urls.import || !els.importFile?.files?.length) {
      showToolsMsg('Selecione um arquivo XLSX para importar.', false);
      return;
    }

    const file = els.importFile.files[0];
    const formData = new FormData();
    formData.set('file', file, file.name);

    if (els.importBtn) els.importBtn.disabled = true;
    try {
      const res = await fetch(urls.import, {
        method: 'POST',
        body: formData,
        credentials: 'same-origin',
      });
      const data = await res.json().catch(() => ({ ok: false }));
      if (!res.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${res.status}`);
      }
      showToolsMsg(data.message || 'Importação concluída.', true);
      showToast('success', data.message || 'Importação concluída.');
      await loadTable();
    } catch (error) {
      showToolsMsg(error.message || 'Erro ao importar arquivo.', false);
      showToast('error', error.message || 'Erro ao importar arquivo.');
    } finally {
      if (els.importBtn) els.importBtn.disabled = false;
    }
  }

  async function clearTable() {
    if (!urls.clear) return;
    if (!window.confirm('Tem certeza que deseja limpar a tabela de subcomponentes?')) return;

    if (els.clearBtn) els.clearBtn.disabled = true;
    try {
      const res = await fetch(urls.clear, {
        method: 'POST',
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
      });
      const data = await res.json().catch(() => ({ ok: false }));
      if (!res.ok || !data.ok) {
        throw new Error(data.error || `Erro HTTP ${res.status}`);
      }
      showToolsMsg(data.message || 'Tabela limpa.', true);
      showToast('success', data.message || 'Tabela limpa.');
      state.page = 1;
      await loadTable();
    } catch (error) {
      showToolsMsg(error.message || 'Erro ao limpar tabela.', false);
      showToast('error', error.message || 'Erro ao limpar tabela.');
    } finally {
      if (els.clearBtn) els.clearBtn.disabled = false;
    }
  }

  function applyFiltersAndReload() {
    state.page = 1;
    state.q = String(els.search?.value || '').trim();
    state.marca = String(els.filterMarca?.value || '').trim();
    state.modelo = String(els.filterModelo?.value || '').trim();
    loadTable();
  }

  els.toolsToggle?.addEventListener('click', () => {
    clearToolsMsg();
    els.toolsCard?.classList.toggle('hidden');
  });

  els.exportBtn?.addEventListener('click', () => {
    if (!urls.export) return;
    window.location.href = urls.export;
  });

  els.importBtn?.addEventListener('click', importFile);
  els.clearBtn?.addEventListener('click', clearTable);
  els.photoSubmit?.addEventListener('click', uploadPhoto);
  els.photoCancel?.addEventListener('click', () => {
    state.photoItem = null;
    if (els.photoModal?.close) els.photoModal.close();
  });

  els.refresh?.addEventListener('click', applyFiltersAndReload);
  els.clearFilters?.addEventListener('click', () => {
    if (els.search) els.search.value = '';
    if (els.filterMarca) els.filterMarca.value = '';
    if (els.filterModelo) els.filterModelo.value = '';
    applyFiltersAndReload();
  });

  if (els.search || els.filterModelo) {
    let timer = null;
    const delayedApply = () => {
      clearTimeout(timer);
      timer = setTimeout(applyFiltersAndReload, 250);
    };
    els.search?.addEventListener('input', delayedApply);
    els.filterModelo?.addEventListener('input', delayedApply);
  }
  els.filterMarca?.addEventListener('change', applyFiltersAndReload);

  els.pageSize?.addEventListener('change', () => {
    state.limit = Number.parseInt(String(els.pageSize?.value || '12'), 10) || 12;
    state.page = 1;
    loadTable();
  });

  els.first?.addEventListener('click', () => {
    if (state.page <= 1) return;
    state.page = 1;
    loadTable();
  });
  els.prev?.addEventListener('click', () => {
    if (state.page <= 1) return;
    state.page -= 1;
    loadTable();
  });
  els.next?.addEventListener('click', () => {
    if (state.page >= state.pages) return;
    state.page += 1;
    loadTable();
  });
  els.last?.addEventListener('click', () => {
    if (state.page >= state.pages) return;
    state.page = state.pages;
    loadTable();
  });

  loadTable();
});
