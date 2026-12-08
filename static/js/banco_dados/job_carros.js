(() => {
  const root = document.getElementById('job-carros-root');
  if (!root) return;

  const refs = {
    body: document.getElementById('job-master-body'),
    loading: document.getElementById('job-loading'),
    empty: document.getElementById('job-empty'),
    feedback: document.getElementById('job-feedback'),
    search: document.getElementById('job-search'),
    clearSearch: document.getElementById('job-search-clear'),
    size: document.getElementById('job-page-size'),
    prev: document.getElementById('job-prev'),
    next: document.getElementById('job-next'),
    pageLabel: document.getElementById('job-page-label'),
    pageMeta: document.getElementById('job-page-meta'),
    total: document.getElementById('job-total'),
    visible: document.getElementById('job-visible'),
    filterState: document.getElementById('job-filter-state'),
    filterCaption: document.getElementById('job-filter-caption'),
    refresh: document.getElementById('job-refresh'),
    toolsModal: document.getElementById('job-tools-modal'),
    toolsOpen: document.getElementById('job-tools-open'),
    toolsClose: document.getElementById('job-tools-close'),
    exportButton: document.getElementById('job-export'),
    exportTable: document.getElementById('job-export-table'),
    importForm: document.getElementById('job-import-form'),
    rebuildForm: document.getElementById('job-rebuild-form'),
    clearForm: document.getElementById('job-clear-form'),
  };

  const state = {
    query: '',
    limit: Number(refs.size?.value || 50),
    offset: 0,
    total: 0,
    requestId: 0,
  };

  const columns = [
    ['seq', 'seq'],
    ['data_it', 'data_it'],
    ['predio', 'predio'],
    ['aps', 'aps'],
    ['titulo_op', 'titulo_op'],
    ['part_number', 'part_number'],
    ['part_name', 'part_name'],
    ['part_name_eng', 'part_name_eng'],
    ['versao', 'versao'],
    ['estacao', 'estacao'],
    ['lado', 'lado'],
    ['grupo_envio', 'grupo_envio'],
    ['range', 'range'],
    ['qtd_carro', 'qtd_carro'],
    ['imagem_url', 'imagem_url'],
    ['grau_peca', 'grau_peca'],
  ];

  const formatNumber = (value) => Number(value || 0).toLocaleString('pt-BR');

  const formatDate = (value) => {
    const text = String(value || '').trim();
    if (!text) return '';
    if (/^\d{5}(?:\.\d+)?$/.test(text)) {
      const excelSerial = Number(text);
      const date = new Date(Date.UTC(1899, 11, 30) + (excelSerial * 86400000));
      if (!Number.isNaN(date.getTime())) {
        const day = String(date.getUTCDate()).padStart(2, '0');
        const month = String(date.getUTCMonth() + 1).padStart(2, '0');
        return `${day}/${month}/${date.getUTCFullYear()}`;
      }
    }
    const iso = text.split('T')[0].split(' ')[0];
    const match = iso.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    return match ? `${match[3]}/${match[2]}/${match[1]}` : text;
  };

  const showFeedback = (message) => {
    refs.feedback.textContent = message;
    refs.feedback.classList.remove('hidden');
  };

  const clearFeedback = () => {
    refs.feedback.textContent = '';
    refs.feedback.classList.add('hidden');
  };

  const setLoading = (loading) => {
    refs.loading.classList.toggle('hidden', !loading);
    refs.refresh?.classList.toggle('loading', loading);
    if (refs.refresh) refs.refresh.disabled = loading;
  };

  const createCell = (key, rawValue) => {
    const cell = document.createElement('td');
    cell.dataset.col = key;
    const value = key === 'data_it' ? formatDate(rawValue) : (rawValue ?? '');

    if (key === 'imagem_url') {
      const imageUrl = String(value || '').trim();
      if (imageUrl && imageUrl !== '-' && /^(https?:\/\/|\/)/i.test(imageUrl)) {
        const link = document.createElement('a');
        link.className = 'job-image-link';
        link.href = imageUrl;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        link.innerHTML = '<span class="material-icons">open_in_new</span> Abrir';
        cell.appendChild(link);
      } else {
        cell.textContent = '-';
      }
      return cell;
    }

    const span = document.createElement('span');
    span.className = 'job-cell-clip';
    span.textContent = String(value);
    if (value !== '') span.title = String(value);
    cell.appendChild(span);
    return cell;
  };

  const editUrl = (rowId) => root.dataset.editUrlTemplate.replace('987654321', String(rowId));

  const createActions = (rowId) => {
    const cell = document.createElement('td');
    const wrap = document.createElement('div');
    wrap.className = 'job-row-actions';

    const edit = document.createElement('a');
    edit.className = 'btn btn-ghost btn-xs btn-square';
    edit.href = editUrl(rowId);
    edit.title = 'Editar registro';
    edit.setAttribute('aria-label', 'Editar registro');
    edit.innerHTML = '<span class="material-icons text-base">edit</span>';

    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'so-admin btn btn-ghost btn-xs btn-square text-error';
    remove.title = 'Excluir registro';
    remove.setAttribute('aria-label', 'Excluir registro');
    remove.innerHTML = '<span class="material-icons text-base">delete_outline</span>';
    remove.addEventListener('click', () => deleteRow(rowId));

    wrap.append(edit, remove);
    cell.appendChild(wrap);
    return cell;
  };

  const renderRows = (items) => {
    refs.body.innerHTML = '';
    const fragment = document.createDocumentFragment();
    items.forEach((row) => {
      const tr = document.createElement('tr');
      tr.appendChild(createActions(row._row_id));
      columns.forEach(([key]) => tr.appendChild(createCell(key, row[key])));
      fragment.appendChild(tr);
    });
    refs.body.appendChild(fragment);
    refs.visible.textContent = formatNumber(items.length);
    refs.empty.classList.toggle('hidden', items.length > 0);
  };

  const updatePagination = () => {
    const totalPages = Math.max(1, Math.ceil(state.total / state.limit));
    const currentPage = Math.min(totalPages, Math.floor(state.offset / state.limit) + 1);
    const start = state.total ? state.offset + 1 : 0;
    const end = Math.min(state.offset + state.limit, state.total);

    refs.total.textContent = formatNumber(state.total);
    refs.pageLabel.textContent = `Página ${currentPage} de ${totalPages}`;
    refs.pageMeta.textContent = state.total
      ? `Exibindo ${formatNumber(start)}–${formatNumber(end)} de ${formatNumber(state.total)} registros`
      : '0 registros';
    refs.prev.disabled = currentPage <= 1;
    refs.next.disabled = currentPage >= totalPages;
    refs.filterState.textContent = state.query ? 'Filtrada' : 'Geral';
    refs.filterCaption.textContent = state.query ? `Busca: “${state.query}”` : 'Sem filtro aplicado';
    refs.clearSearch.classList.toggle('hidden', !state.query);
  };

  const loadRows = async () => {
    const requestId = ++state.requestId;
    clearFeedback();
    setLoading(true);
    try {
      const url = new URL(root.dataset.rowsUrl, window.location.origin);
      url.searchParams.set('limit', String(state.limit));
      url.searchParams.set('offset', String(state.offset));
      if (state.query) url.searchParams.set('q', state.query);

      const response = await fetch(url, { headers: { Accept: 'application/json' } });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.error || 'Não foi possível carregar o Job Master.');
      if (requestId !== state.requestId) return;

      state.total = Number(payload.total || 0);
      if (state.offset >= state.total && state.offset > 0) {
        state.offset = Math.max(0, Math.floor(Math.max(0, state.total - 1) / state.limit) * state.limit);
        await loadRows();
        return;
      }
      renderRows(Array.isArray(payload.items) ? payload.items : []);
      updatePagination();
    } catch (error) {
      if (requestId !== state.requestId) return;
      refs.body.innerHTML = '';
      refs.visible.textContent = '0';
      refs.empty.classList.add('hidden');
      showFeedback(error.message || 'Falha ao carregar os registros.');
    } finally {
      if (requestId === state.requestId) setLoading(false);
    }
  };

  const postForm = (action, fields) => {
    const form = document.createElement('form');
    form.method = 'post';
    form.action = action;
    Object.entries(fields).forEach(([name, value]) => {
      const input = document.createElement('input');
      input.type = 'hidden';
      input.name = name;
      input.value = String(value);
      form.appendChild(input);
    });
    document.body.appendChild(form);
    form.submit();
  };

  const deleteRow = async (rowId) => {
    if (!(await window.confirmDialog('Excluir este registro da Master?'))) return;
    postForm(root.dataset.deleteUrl, { rowid: rowId });
  };

  const debounce = (callback, delay = 280) => {
    let timer;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => callback(...args), delay);
    };
  };

  refs.search?.addEventListener('input', debounce(() => {
    state.query = refs.search.value.trim();
    state.offset = 0;
    loadRows();
  }));
  refs.clearSearch?.addEventListener('click', () => {
    refs.search.value = '';
    state.query = '';
    state.offset = 0;
    refs.search.focus();
    loadRows();
  });
  refs.size?.addEventListener('change', () => {
    state.limit = Number(refs.size.value || 50);
    state.offset = 0;
    loadRows();
  });
  refs.prev?.addEventListener('click', () => {
    state.offset = Math.max(0, state.offset - state.limit);
    loadRows();
  });
  refs.next?.addEventListener('click', () => {
    if (state.offset + state.limit >= state.total) return;
    state.offset += state.limit;
    loadRows();
  });
  refs.refresh?.addEventListener('click', loadRows);

  refs.toolsOpen?.addEventListener('click', () => refs.toolsModal?.showModal());
  refs.toolsClose?.addEventListener('click', () => refs.toolsModal?.close());
  refs.exportButton?.addEventListener('click', () => {
    const table = refs.exportTable?.value;
    if (!table) return;
    window.location.href = root.dataset.exportUrlTemplate.replace('__TABLE__', encodeURIComponent(table));
  });

  const setSubmitting = (form, label) => {
    const button = form.querySelector('button[type="submit"]');
    if (!button) return;
    button.disabled = true;
    button.innerHTML = `<span class="loading loading-spinner loading-sm"></span>${label}`;
  };

  refs.importForm?.addEventListener('submit', () => setSubmitting(refs.importForm, 'Importando...'));
  // Confirma pela janela do sistema e só então envia (form.submit() não dispara este evento de novo).
  const confirmarEnvio = (form, mensagem, rotulo) => form?.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!(await window.confirmDialog(typeof mensagem === 'function' ? mensagem() : mensagem))) return;
    setSubmitting(form, rotulo);
    form.submit();
  });
  confirmarEnvio(refs.rebuildForm, 'Reconstruir a Master a partir de todas as tabelas de versão?', 'Reconstruindo...');
  confirmarEnvio(refs.clearForm, () => `Limpar todos os registros de ${refs.clearForm.elements.target_table_delete?.value || ''}? A estrutura da tabela será preservada.`, 'Limpando...');

  if (window.matchMedia('(max-width: 640px)').matches) {
    state.limit = 25;
    if (refs.size) refs.size.value = '25';
  }
  loadRows();
})();
