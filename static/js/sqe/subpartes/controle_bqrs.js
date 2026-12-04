(function () {
  'use strict';

  const root = document.getElementById('subpart-bqr-root');
  if (!root) return;

  const dataUrl = root.dataset.dataUrl;
  const exportUrl = root.dataset.exportUrl;
  const detailUrlTemplate = root.dataset.detailUrl;
  const numberFormatter = new Intl.NumberFormat('pt-BR');
  const state = { page: 1, pages: 1, loading: false, optionsLoaded: false, records: new Map() };
  let searchTimer = null;

  const elements = {
    search: document.getElementById('bqr-search'),
    perPage: document.getElementById('bqr-per-page'),
    brand: document.getElementById('filter-brand'),
    model: document.getElementById('filter-model'),
    year: document.getElementById('filter-year'),
    status: document.getElementById('filter-status'),
    pending: document.getElementById('filter-pending'),
    dateFrom: document.getElementById('filter-date-from'),
    dateTo: document.getElementById('filter-date-to'),
    body: document.getElementById('bqr-table-body'),
    loading: document.getElementById('bqr-loading'),
    range: document.getElementById('bqr-range'),
    pageSummary: document.getElementById('bqr-page-summary'),
    pageLabel: document.getElementById('page-label'),
    filterPanel: document.getElementById('bqr-filter-panel'),
    filterCount: document.getElementById('bqr-filter-count'),
    clear: document.getElementById('bqr-clear')
  };

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  function paramsFromFilters(includePagination) {
    const params = new URLSearchParams();
    const fields = [
      ['q', elements.search.value.trim()],
      ['marca', elements.brand.value],
      ['modelo', elements.model.value],
      ['ano', elements.year.value],
      ['status', elements.status.value],
      ['pendencia', elements.pending.value],
      ['data_inicial', elements.dateFrom.value],
      ['data_final', elements.dateTo.value]
    ];
    fields.forEach(function (entry) { if (entry[1]) params.set(entry[0], entry[1]); });
    if (includePagination) {
      params.set('page', state.page);
      params.set('per_page', elements.perPage.value || '25');
    }
    return params;
  }

  function updateFilterState() {
    const count = Array.from(paramsFromFilters(false).keys()).length;
    elements.filterCount.textContent = String(count);
    elements.filterCount.classList.toggle('hidden', count === 0);
    elements.clear.disabled = count === 0;
  }

  function fillSelect(select, values, allLabel) {
    const current = select.value;
    select.innerHTML = '<option value="">' + escapeHtml(allLabel) + '</option>' + (values || []).map(function (value) {
      return '<option value="' + escapeHtml(value) + '">' + escapeHtml(value) + '</option>';
    }).join('');
    select.value = current;
  }

  function statusBadge(status) {
    const normalized = String(status || 'ATIVO').toUpperCase();
    const cancelled = normalized === 'CANCELADO';
    return '<span class="bqr-status ' + (cancelled ? 'bqr-status-cancelled' : 'bqr-status-active') + '">' +
      escapeHtml(cancelled ? 'Cancelado' : 'Ativo') + '</span>';
  }

  function pendingBadge(status) {
    const open = String(status || '').toUpperCase() === 'ABERTA';
    return '<span class="bqr-status ' + (open ? 'bqr-status-pending' : 'bqr-status-clear') + '">' +
      escapeHtml(open ? 'Em aberto' : 'Sem pendência') + '</span>';
  }

  function renderRows(items) {
    state.records = new Map(items.map(function (item) { return [Number(item.id), item]; }));
    if (!items.length) {
      elements.body.innerHTML = '<tr><td colspan="10" class="py-14 text-center text-base-content/55">' +
        '<i class="bi bi-inbox mb-2 block text-3xl"></i><strong class="block text-sm">Nenhum BQR encontrado</strong></td></tr>';
      return;
    }
    elements.body.innerHTML = items.map(function (item) {
      return '<tr data-record-id="' + Number(item.id) + '" tabindex="0">' +
        '<td><div class="min-w-32"><strong class="block text-sm">' + escapeHtml(item.bqr) + '</strong><span class="text-xs text-base-content/50">' + escapeHtml(item.data || '-') + '</span></div></td>' +
        '<td>' + statusBadge(item.status) + '</td>' +
        '<td><strong class="block text-xs">' + escapeHtml(item.marca || '-') + '</strong><span class="text-xs text-base-content/55">' + escapeHtml(item.modelo || '-') + '</span></td>' +
        '<td><div class="min-w-48"><strong class="block font-mono text-xs">' + escapeHtml(item.part_number || '-') + '</strong><span class="mt-1 block text-xs">' + escapeHtml(item.part_name || '-') + '</span></div></td>' +
        '<td><div class="min-w-48"><strong class="block font-mono text-xs">' + escapeHtml(item.sub_number || '-') + '</strong><span class="mt-1 block text-xs">' + escapeHtml(item.sub_name || '-') + '</span></div></td>' +
        '<td class="text-center"><span class="badge badge-neutral font-bold">' + numberFormatter.format(Number(item.quantidade || 0)) + '</span></td>' +
        '<td class="font-mono text-xs">' + escapeHtml(item.lote || '-') + '</td>' +
        '<td><p class="bqr-problem text-xs leading-5" title="' + escapeHtml(item.motivo || '') + '">' + escapeHtml(item.motivo || '-') + '</p></td>' +
        '<td>' + pendingBadge(item.pendencia_status) + '</td>' +
        '<td class="sticky right-0 bg-base-100 text-center"><button type="button" class="btn btn-ghost btn-sm btn-square js-open-detail" title="Visualizar BQR" data-record-id="' + Number(item.id) + '"><i class="bi bi-eye"></i></button></td>' +
        '</tr>';
    }).join('');
  }

  function setKpis(summary) {
    document.getElementById('kpi-total').textContent = numberFormatter.format(summary.total || 0);
    document.getElementById('kpi-quantity').textContent = numberFormatter.format(summary.quantidade || 0);
    document.getElementById('kpi-active').textContent = numberFormatter.format(summary.ativos || 0);
    document.getElementById('kpi-pending').textContent = numberFormatter.format(summary.pendentes || 0);
    document.getElementById('kpi-cancelled').textContent = numberFormatter.format(summary.cancelados || 0);
  }

  function updatePagination(pagination) {
    state.page = pagination.page || 1;
    state.pages = pagination.pages || 1;
    elements.range.textContent = pagination.total ?
      numberFormatter.format(pagination.total) + ' BQR(s) no resultado' : 'Nenhum registro no resultado';
    elements.pageSummary.textContent = pagination.total ?
      'Exibindo ' + numberFormatter.format(pagination.start) + '-' + numberFormatter.format(pagination.end) + ' de ' + numberFormatter.format(pagination.total) : '';
    elements.pageLabel.textContent = state.page + ' / ' + state.pages;
    document.getElementById('page-first').disabled = state.page <= 1;
    document.getElementById('page-prev').disabled = state.page <= 1;
    document.getElementById('page-next').disabled = state.page >= state.pages;
    document.getElementById('page-last').disabled = state.page >= state.pages;
  }

  async function loadData(resetPage) {
    if (state.loading) return;
    if (resetPage) state.page = 1;
    state.loading = true;
    elements.loading.classList.remove('hidden');
    elements.body.setAttribute('aria-busy', 'true');
    try {
      const response = await fetch(dataUrl + '?' + paramsFromFilters(true).toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar os BQRs.');
      if (!state.optionsLoaded) {
        fillSelect(elements.brand, payload.filters.brands, 'Todas');
        fillSelect(elements.model, payload.filters.models, 'Todos');
        fillSelect(elements.year, payload.filters.years, 'Todos');
        state.optionsLoaded = true;
      }
      renderRows(payload.items || []);
      setKpis(payload.summary || {});
      updatePagination(payload.pagination || {});
      updateFilterState();
    } catch (error) {
      elements.body.innerHTML = '<tr><td colspan="10" class="py-12 text-center text-error"><i class="bi bi-exclamation-circle mr-2"></i>' + escapeHtml(error.message) + '</td></tr>';
      elements.range.textContent = 'Falha no carregamento';
    } finally {
      state.loading = false;
      elements.loading.classList.add('hidden');
      elements.body.removeAttribute('aria-busy');
    }
  }

  function detailUrl(recordId) {
    return detailUrlTemplate.replace(/\/0\/detail(?:\?|$)/, '/' + Number(recordId) + '/detail');
  }

  async function readJsonResponse(response, fallbackMessage) {
    const contentType = String(response.headers.get('content-type') || '').toLowerCase();
    if (!contentType.includes('application/json')) {
      if (response.status === 401 || response.status === 403) {
        throw new Error('Seu acesso ao detalhe expirou ou não está autorizado. Atualize a página e tente novamente.');
      }
      throw new Error(fallbackMessage);
    }
    return response.json();
  }

  function detailField(label, value) {
    return '<div><p class="text-xs font-bold uppercase text-base-content/45">' + escapeHtml(label) + '</p><p class="mt-1 break-words text-sm font-semibold">' + escapeHtml(value || '-') + '</p></div>';
  }

  function renderEvidence(evidence) {
    const target = document.getElementById('detail-evidence');
    const groups = (evidence && evidence.groups) || [];
    document.getElementById('detail-evidence-count').textContent = String((evidence && evidence.total) || 0);
    const populated = groups.filter(function (group) { return (group.items || []).length; });
    if (!populated.length) {
      target.innerHTML = '<div class="py-12 text-center text-base-content/50"><i class="bi bi-image mb-2 block text-3xl"></i><strong class="text-sm">Nenhuma evidência vinculada</strong></div>';
      return;
    }
    target.innerHTML = populated.map(function (group) {
      return '<section class="mb-6 last:mb-0"><div class="mb-3 flex items-center justify-between"><h4 class="font-extrabold">' + escapeHtml(group.label) + '</h4><span class="badge badge-outline badge-sm">' + group.count + '</span></div>' +
        '<div class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">' + (group.items || []).map(function (item) {
          const preview = item.kind === 'image' ?
            '<img class="bqr-evidence-thumb" src="' + escapeHtml(item.url) + '" alt="' + escapeHtml(item.name) + '" loading="lazy">' :
            '<div class="bqr-evidence-thumb grid place-items-center"><i class="bi ' + (item.kind === 'video' ? 'bi-play-circle' : 'bi-file-earmark') + ' text-3xl"></i></div>';
          return '<a class="block rounded-md border border-base-300 p-2 transition hover:border-primary" href="' + escapeHtml(item.url) + '" target="_blank" rel="noopener">' + preview +
            '<strong class="mt-2 block truncate text-xs">' + escapeHtml(item.name) + '</strong><span class="text-[11px] text-base-content/45">' + escapeHtml(item.size) + '</span></a>';
        }).join('') + '</div></section>';
    }).join('');
  }

  function renderPending(pending) {
    const target = document.getElementById('detail-pending');
    if (!pending) {
      target.innerHTML = '<div class="py-12 text-center text-base-content/50"><i class="bi bi-check-circle mb-2 block text-3xl text-success"></i><strong class="text-sm">Sem pendência registrada</strong></div>';
      return;
    }
    const labels = pending.itens_pendencia_labels || [];
    target.innerHTML = '<div class="mb-5 flex flex-wrap items-center gap-2">' + pendingBadge(pending.status) +
      '<span class="badge badge-outline">' + escapeHtml(pending.tipo_pendencia_label || pending.tipo_pendencia || 'Pendência') + '</span></div>' +
      '<div class="grid gap-4 sm:grid-cols-2">' +
      detailField('Abertura', pending.data_abertura) + detailField('Fechamento', pending.data_fechamento) +
      detailField('Itens', labels.join(', ') || pending.item_pendencia_label || pending.item_pendencia) + detailField('Comentário', pending.comentario) + '</div>';
  }

  function selectDetailTab(tabName) {
    document.querySelectorAll('.bqr-detail-tab').forEach(function (button) {
      button.setAttribute('aria-selected', String(button.dataset.detailTab === tabName));
    });
    document.querySelectorAll('[data-detail-panel]').forEach(function (panel) {
      panel.classList.toggle('hidden', panel.dataset.detailPanel !== tabName);
    });
  }

  async function openDetail(recordId) {
    const modal = document.getElementById('bqr-detail-modal');
    const loading = document.getElementById('detail-loading');
    const content = document.getElementById('detail-content');
    selectDetailTab('dados');
    document.getElementById('detail-title').textContent = 'Carregando...';
    document.getElementById('detail-status').innerHTML = '';
    document.getElementById('detail-subtitle').textContent = '';
    document.getElementById('detail-evidence-count').textContent = '0';
    loading.classList.remove('hidden');
    content.classList.add('hidden');
    modal.showModal();
    try {
      const response = await fetch(detailUrl(recordId), { headers: { Accept: 'application/json' } });
      const payload = await readJsonResponse(response, 'Não foi possível carregar os dados deste BQR.');
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Não foi possível abrir o BQR.');
      const record = payload.record || {};
      const listRecord = state.records.get(Number(recordId)) || {};
      document.getElementById('detail-title').textContent = record.bqr || 'BQR de Subparte';
      document.getElementById('detail-status').innerHTML = statusBadge(listRecord.status || 'ATIVO');
      document.getElementById('detail-subtitle').textContent = (record.part_number || '-') + ' · ' + (record.part_name || '-');
      document.getElementById('detail-fields').innerHTML = [
        detailField('Marca', record.marca), detailField('Modelo', record.modelo), detailField('Data', record.data),
        detailField('Part Number', record.part_number), detailField('Part Name', record.part_name), detailField('Quantidade', record.qtde),
        detailField('Sub Number', listRecord.sub_number), detailField('Sub Name', listRecord.sub_name), detailField('Lote', record.lote),
        detailField('Colaborador', record.colaborador), detailField('Criado por', record.created_by),
        detailField('Cancelado em', listRecord.cancelado_em), detailField('Cancelado por', listRecord.cancelado_por)
      ].join('');
      document.getElementById('detail-problem').textContent = record.descricao_problema || '-';
      document.getElementById('detail-open-claims').href = document.getElementById('detail-open-claims').href.split('?')[0] + '?q=' + encodeURIComponent(record.bqr || '');
      renderEvidence(payload.evidence);
      renderPending(payload.pendencia);
      loading.classList.add('hidden');
      content.classList.remove('hidden');
    } catch (error) {
      loading.innerHTML = '<div class="px-5 text-center text-error"><i class="bi bi-exclamation-circle mb-2 block text-3xl"></i>' + escapeHtml(error.message) + '</div>';
    }
  }

  document.getElementById('bqr-filter-toggle').addEventListener('click', function () {
    const willOpen = elements.filterPanel.classList.contains('hidden');
    elements.filterPanel.classList.toggle('hidden', !willOpen);
    this.setAttribute('aria-expanded', String(willOpen));
  });
  document.getElementById('bqr-refresh').addEventListener('click', function () { loadData(false); });
  document.getElementById('bqr-export').addEventListener('click', function () {
    window.location.href = exportUrl + '?' + paramsFromFilters(false).toString();
  });
  elements.clear.addEventListener('click', function () {
    elements.search.value = '';
    [elements.brand, elements.model, elements.year, elements.status, elements.pending, elements.dateFrom, elements.dateTo].forEach(function (field) { field.value = ''; });
    loadData(true);
  });
  elements.search.addEventListener('input', function () {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function () { loadData(true); }, 320);
  });
  [elements.brand, elements.model, elements.year, elements.status, elements.pending, elements.dateFrom, elements.dateTo, elements.perPage].forEach(function (field) {
    field.addEventListener('change', function () { loadData(true); });
  });

  document.getElementById('page-first').addEventListener('click', function () { state.page = 1; loadData(false); });
  document.getElementById('page-prev').addEventListener('click', function () { if (state.page > 1) { state.page -= 1; loadData(false); } });
  document.getElementById('page-next').addEventListener('click', function () { if (state.page < state.pages) { state.page += 1; loadData(false); } });
  document.getElementById('page-last').addEventListener('click', function () { state.page = state.pages; loadData(false); });

  elements.body.addEventListener('click', function (event) {
    const button = event.target.closest('.js-open-detail');
    const row = event.target.closest('tr[data-record-id]');
    const recordId = button ? button.dataset.recordId : (row && row.dataset.recordId);
    if (recordId) openDetail(recordId);
  });
  elements.body.addEventListener('keydown', function (event) {
    const row = event.target.closest('tr[data-record-id]');
    if (row && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); openDetail(row.dataset.recordId); }
  });
  document.querySelectorAll('.bqr-detail-tab').forEach(function (button) {
    button.addEventListener('click', function () { selectDetailTab(button.dataset.detailTab); });
  });

  loadData(true);
})();
