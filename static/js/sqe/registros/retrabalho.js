(() => {
  const state = {
    items: [],
    total: 0,
    page: 1,
    pages: 1,
    perPage: 20,
    token: 0,
    searchTimer: 0,
  };
  const tbodyEl = () => document.getElementById('retrabalho-tbody');
  const emptyEl = () => document.getElementById('retrabalho-empty');
  const errorEl = () => document.getElementById('retrabalho-error');
  const loadingEl = () => document.getElementById('retrabalho-loading');
  const isAdmin = () => (document.getElementById('retrabalho-table')?.dataset.admin === 'true');

  document.addEventListener('DOMContentLoaded', () => {
    const search = document.getElementById('retrabalho-search');
    const predio = document.getElementById('retrabalho-predio');
    const pageSize = document.getElementById('retrabalho-page-size');
    const sortSeq = document.getElementById('retrabalho-sort-seq');
    const sortData = document.getElementById('retrabalho-sort-data');
    const sortQtd = document.getElementById('retrabalho-sort-qtd');
    const exportBtn = document.getElementById('retrabalho-export');
    const clearBtn = document.getElementById('retrabalho-clear');
    const prevBtn = document.getElementById('retrabalho-prev');
    const nextBtn = document.getElementById('retrabalho-next');
    if (search) search.addEventListener('input', scheduleRefresh);
    if (predio) predio.addEventListener('change', () => refreshFromFirstPage());
    if (pageSize) pageSize.addEventListener('change', () => {
      state.perPage = parsePageSize(pageSize.value);
      refreshFromFirstPage();
    });
    setupSortButton(sortSeq, ['none', 'desc', 'asc']);
    setupSortButton(sortData, ['none', 'newest', 'oldest']);
    setupSortButton(sortQtd, ['none', 'desc']);
    if (sortData) {
      sortData.dataset.sort = 'newest';
      paintSortButton(sortData);
    }
    if (exportBtn) exportBtn.addEventListener('click', handleExport);
    if (clearBtn) clearBtn.addEventListener('click', clearFilters);
    if (prevBtn) prevBtn.addEventListener('click', () => {
      if (state.page <= 1) return;
      state.page -= 1;
      loadData();
    });
    if (nextBtn) nextBtn.addEventListener('click', () => {
      if (state.page >= state.pages) return;
      state.page += 1;
      loadData();
    });
    state.perPage = parsePageSize(pageSize?.value);
    loadData();
  });

  async function loadData() {
    const token = ++state.token;
    toggle(loadingEl(), true);
    toggle(errorEl(), false);
    renderBusyRow();
    try {
      const res = await fetch(buildDataUrl());
      const js = await res.json();
      if (token !== state.token) return;
      if (!res.ok || !js.ok) throw new Error(js.error || 'Falha ao carregar registros.');
      state.items = js.items || [];
      state.total = Number(js.total || 0);
      state.page = Number(js.page || 1);
      state.pages = Number(js.pages || 1);
      state.perPage = Number(js.per_page || state.perPage || 20);
      renderRows(state.items);
      updateSummary();
    } catch (err) {
      console.error(err);
      state.items = [];
      state.total = 0;
      state.pages = 1;
      updateSummary();
      if (errorEl()) {
        errorEl().classList.remove('hidden');
        errorEl().textContent = err.message;
      }
      renderRows([]);
    } finally {
      toggle(loadingEl(), false);
    }
  }

  function renderRows(items) {
    const tbody = tbodyEl();
    if (!tbody) return;
    tbody.innerHTML = '';
    const hasItems = (items || []).length > 0;
    toggle(emptyEl(), hasItems === false);
    if (!hasItems) return;

    items.forEach((r) => {
      const tr = document.createElement('tr');
      const cells = [
        r.seq || r.pk || '-',
        r.id || '-',
        r.data || '-',
        r.turno || '-',
        r.part_number || '-',
        r.part_name || '-',
        r.modelo || '-',
        r.qtd || '-',
        r.tempo || '-',
        r.prob || '-',
        r.code || '-',
        r.colaborador || '-',
        r.lote || '-',
        r.lote_case || '-',
        r.predio || '-',
      ];
      tr.innerHTML = cells.map((val, idx) => {
        const content = idx === 3 ? renderTurnoButton(val) : escapeHtml(val);
        return `<td class="whitespace-nowrap">${content}</td>`;
      }).join('');
      if (isAdmin()) {
        const td = document.createElement('td');
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'btn btn-error btn-xs';
        btn.textContent = 'Excluir';
        btn.addEventListener('click', () => handleDelete(r.pk || r.seq, tr));
        td.appendChild(btn);
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    });
  }

  function updateSummary() {
    const totalBadge = document.getElementById('retrabalho-total-badge');
    const pageBadge = document.getElementById('retrabalho-page-badge');
    const range = document.getElementById('retrabalho-range');
    const prevBtn = document.getElementById('retrabalho-prev');
    const nextBtn = document.getElementById('retrabalho-next');
    const start = state.total ? ((state.page - 1) * state.perPage) + 1 : 0;
    const end = state.total ? start + state.items.length - 1 : 0;
    if (totalBadge) totalBadge.textContent = `${state.total} resultados`;
    if (pageBadge) pageBadge.textContent = `Página ${state.page} / ${state.pages}`;
    if (range) range.textContent = `Mostrando ${start}-${end} de ${state.total}`;
    if (prevBtn) prevBtn.disabled = state.page <= 1;
    if (nextBtn) nextBtn.disabled = state.page >= state.pages;
  }

  function buildDataUrl() {
    const params = new URLSearchParams();
    const search = (document.getElementById('retrabalho-search')?.value || '').trim();
    const predio = (document.getElementById('retrabalho-predio')?.value || '').trim();
    if (search) params.set('q', search);
    if (predio) params.set('predio', predio);
    params.set('page', String(state.page));
    params.set('per_page', String(state.perPage));
    params.set('sort_seq', getSortValue('retrabalho-sort-seq'));
    params.set('sort_data', getSortValue('retrabalho-sort-data'));
    params.set('sort_qtd', getSortValue('retrabalho-sort-qtd'));
    return `/sqe/registros/retrabalho/data?${params.toString()}`;
  }

  function buildExportUrl() {
    const params = new URLSearchParams();
    const search = (document.getElementById('retrabalho-search')?.value || '').trim();
    const predio = (document.getElementById('retrabalho-predio')?.value || '').trim();
    if (search) params.set('q', search);
    if (predio) params.set('predio', predio);
    params.set('sort_seq', getSortValue('retrabalho-sort-seq'));
    params.set('sort_data', getSortValue('retrabalho-sort-data'));
    params.set('sort_qtd', getSortValue('retrabalho-sort-qtd'));
    return `/sqe/registros/retrabalho/export?${params.toString()}`;
  }

  function parsePageSize(value) {
    const parsed = parseInt(value || '20', 10);
    if (!Number.isFinite(parsed)) return 20;
    return Math.min(100, Math.max(10, parsed));
  }

  function scheduleRefresh() {
    window.clearTimeout(state.searchTimer);
    state.searchTimer = window.setTimeout(() => {
      refreshFromFirstPage();
    }, 180);
  }

  function refreshFromFirstPage() {
    state.page = 1;
    loadData();
  }

  function clearFilters() {
    const search = document.getElementById('retrabalho-search');
    const predio = document.getElementById('retrabalho-predio');
    const pageSize = document.getElementById('retrabalho-page-size');
    if (search) search.value = '';
    if (predio) predio.value = '';
    if (pageSize) pageSize.value = '20';
    state.perPage = 20;
    ['retrabalho-sort-seq', 'retrabalho-sort-data', 'retrabalho-sort-qtd'].forEach((id) => {
      const button = document.getElementById(id);
      if (!button) return;
      button.dataset.sort = 'none';
      paintSortButton(button);
    });
    const dataButton = document.getElementById('retrabalho-sort-data');
    if (dataButton) {
      dataButton.dataset.sort = 'newest';
      paintSortButton(dataButton);
    }
    refreshFromFirstPage();
  }

  function renderBusyRow() {
    const tbody = tbodyEl();
    if (!tbody) return;
    const colspan = isAdmin() ? 16 : 15;
    tbody.innerHTML = `<tr><td colspan="${colspan}" class="py-6 text-center"><span class="loading loading-spinner loading-sm"></span></td></tr>`;
  }

  function getSortValue(id) {
    const btn = document.getElementById(id);
    return (btn?.dataset.sort || 'none').trim();
  }

  function setupSortButton(button, states) {
    if (!button || !Array.isArray(states) || states.length === 0) return;
    button.dataset.sort = states[0];
    paintSortButton(button);
    button.addEventListener('click', () => {
      const current = button.dataset.sort || states[0];
      const index = states.indexOf(current);
      const next = states[(index + 1) % states.length];
      button.dataset.sort = next;
      paintSortButton(button);
      refreshFromFirstPage();
    });
  }

  function paintSortButton(button) {
    const state = button.dataset.sort || 'none';
    if (state === 'asc' || state === 'oldest') {
      button.textContent = '↑';
    } else if (state === 'desc' || state === 'newest') {
      button.textContent = '↓';
    } else {
      button.textContent = '—';
    }
  }

  async function handleExport() {
    try {
      const res = await fetch(buildExportUrl(), { method: 'GET' });
      if (!res.ok) throw new Error('Falha ao exportar XLSX.');
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'retrabalho.xlsx';
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      console.error(err);
      window.showToast('error', err.message || 'Erro ao exportar XLSX.');
    }
  }

  async function handleDelete(id) {
    if (!isAdmin() || !id) return;
    const confirmDelete = await window.confirmDialog('Deseja excluir este registro?');
    if (!confirmDelete) return;
    try {
      const res = await fetch(`/sqe/registros/retrabalho/${id}`, { method: 'DELETE' });
      const js = await res.json();
      if (!res.ok || !js.ok) throw new Error(js.error || 'Falha ao excluir.');
      loadData();
    } catch (err) {
      console.error(err);
      window.showToast('error', err.message);
    }
  }

  function toggle(el, show) {
    if (!el) return;
    el.classList.toggle('hidden', !show);
  }

  function renderTurnoButton(value) {
    const label = String(value || '').trim();
    if (!label || label === '-') return '-';
    return `<button type="button" class="btn btn-xs min-h-0 h-7 px-3 ${turnoButtonClass(label)} cursor-default" tabindex="-1">${escapeHtml(label)}</button>`;
  }

  function turnoButtonClass(value) {
    const label = String(value || '').toLowerCase();
    if (label.includes('1o')) return 'btn-success';
    if (label.includes('2o')) return 'btn-info';
    if (label.includes('3o')) return 'btn-error';
    return 'btn-ghost';
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }
})();
