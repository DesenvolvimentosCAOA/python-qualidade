document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('sqe-report-diario-root');
  if (!root) return;

  const listUrl = root.dataset.listUrl || '';
  const exportUrl = root.dataset.exportUrl || '';
  const tbody = document.getElementById('report-tbody');
  const summary = document.getElementById('report-summary');
  const windowStartLabel = document.getElementById('report-window-start');
  const windowEndLabel = document.getElementById('report-window-end');
  const generatedAtLabel = document.getElementById('report-generated-at');
  const rangeSelect = document.getElementById('report-date-range');
  const startDateInput = document.getElementById('report-start-date');
  const endDateInput = document.getElementById('report-end-date');
  const startDateWrap = document.getElementById('report-start-wrap');
  const endDateWrap = document.getElementById('report-end-wrap');
  const perPageSelect = document.getElementById('report-per-page');
  const pagePrevButton = document.getElementById('report-page-prev');
  const pageNextButton = document.getElementById('report-page-next');
  const pageInfo = document.getElementById('report-page-info');
  const refreshButton = document.getElementById('report-refresh');
  const exportButton = document.getElementById('report-export');

  const TABLE_COLSPAN = 10;

  let currentPage = 1;
  let totalPages = 1;

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function renderLoadingRow(message = 'Carregando report...') {
    if (!tbody) return;
    tbody.innerHTML = `
      <tr>
        <td colspan="${TABLE_COLSPAN}" class="py-10 text-center text-base-content/60">
          <span class="loading loading-spinner loading-sm"></span>
          <span class="ml-2">${escapeHtml(message)}</span>
        </td>
      </tr>
    `;
  }

  function renderEmptyRow(message) {
    if (!tbody) return;
    tbody.innerHTML = `<tr><td colspan="${TABLE_COLSPAN}" class="py-10 text-center text-base-content/60">${escapeHtml(message)}</td></tr>`;
  }

  function renderStatusBadge(item) {
    const isCancelled = String(item?.status_registro || '').toUpperCase() === 'CANCELADO' || Boolean(item?.is_cancelado);
    const badgeClass = isCancelled ? 'badge-error' : 'badge-success';
    const label = isCancelled ? 'Cancelado' : 'Ativo';
    return `<span class="badge ${badgeClass} badge-outline">${label}</span>`;
  }

  function renderRows(items) {
    if (!tbody) return;
    if (!Array.isArray(items) || items.length === 0) {
      renderEmptyRow('Nenhum ID emitido no período selecionado.');
      return;
    }

    tbody.innerHTML = items.map((item) => `
      <tr>
        <td class="font-mono compact-mono-text">${escapeHtml(item.bqr)}</td>
        <td>${escapeHtml(item.tipo_id)}</td>
        <td>${escapeHtml(item.emitted_at)}</td>
        <td>${renderStatusBadge(item)}</td>
        <td>${escapeHtml(item.marca)}</td>
        <td>${escapeHtml(item.modelo)}</td>
        <td>${escapeHtml(item.part_number)}</td>
        <td>${escapeHtml(item.part_name)}</td>
        <td>${escapeHtml(item.qtde)}</td>
        <td>${escapeHtml(item.colaborador)}</td>
      </tr>
    `).join('');
  }

  function renderSummary(payload) {
    const total = Number(payload?.total || 0);
    const start = Number(payload?.start || 0);
    const end = Number(payload?.end || 0);
    const rangeLabel = String(payload?.range_label || 'período selecionado');

    if (summary) {
      summary.textContent = total > 0
        ? `${total} resultado(s) | ${rangeLabel} | ${start}-${end}`
        : `0 resultado(s) | ${rangeLabel}`;
    }
    if (windowStartLabel) windowStartLabel.textContent = String(payload?.window_start || '');
    if (windowEndLabel) windowEndLabel.textContent = String(payload?.window_end || '');
    if (generatedAtLabel) generatedAtLabel.textContent = String(payload?.generated_at || '');
  }

  function renderPagination(payload) {
    currentPage = Number(payload?.page || 1);
    totalPages = Math.max(1, Number(payload?.pages || 1));

    if (pageInfo) pageInfo.textContent = `Página ${currentPage} de ${totalPages}`;
    if (pagePrevButton) pagePrevButton.disabled = currentPage <= 1;
    if (pageNextButton) pageNextButton.disabled = currentPage >= totalPages;
  }

  function toggleBetweenDateInputs() {
    const show = (rangeSelect?.value || '24h') === 'between';
    startDateWrap?.classList.toggle('hidden', !show);
    endDateWrap?.classList.toggle('hidden', !show);
  }

  function notifyError(message) {
    const text = String(message || 'Falha ao processar o report diário.');
    if (typeof window.showToast === 'function') {
      window.showToast('error', text);
    }
  }

  function buildQueryParams({ includePagination = true } = {}) {
    const params = new URLSearchParams();
    const rangeValue = String(rangeSelect?.value || '24h');
    params.set('date_range', rangeValue);

    if (rangeValue === 'between') {
      const startDate = String(startDateInput?.value || '').trim();
      const endDate = String(endDateInput?.value || '').trim();
      if (!startDate || !endDate) {
        throw new Error('Informe a data inicial e final para o filtro entre datas.');
      }
      params.set('start_date', startDate);
      params.set('end_date', endDate);
    }

    if (includePagination) {
      params.set('page', String(currentPage));
      params.set('per_page', String(perPageSelect?.value || '20'));
    }

    return params;
  }

  function buildExportTarget() {
    const url = new URL(exportUrl, window.location.origin);
    const params = buildQueryParams({ includePagination: false });
    url.search = params.toString();
    return url.toString();
  }

  async function loadRows(options = {}) {
    if (options.resetPage) currentPage = 1;
    if (Number.isFinite(Number(options.page))) {
      currentPage = Math.max(1, Number(options.page));
    }

    try {
      renderLoadingRow();
      const url = new URL(listUrl, window.location.origin);
      const params = buildQueryParams({ includePagination: true });
      url.search = params.toString();
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();

      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar report diário.');
      }

      renderRows(payload.items || []);
      renderSummary(payload);
      renderPagination(payload);
    } catch (error) {
      const message = error.message || 'Falha ao carregar report diário.';
      renderEmptyRow(message);
      notifyError(message);
    }
  }

  refreshButton?.addEventListener('click', () => {
    loadRows({ page: currentPage });
  });

  perPageSelect?.addEventListener('change', () => {
    loadRows({ resetPage: true });
  });

  rangeSelect?.addEventListener('change', () => {
    toggleBetweenDateInputs();
    loadRows({ resetPage: true });
  });

  startDateInput?.addEventListener('change', () => {
    if ((rangeSelect?.value || '') !== 'between') return;
    loadRows({ resetPage: true });
  });

  endDateInput?.addEventListener('change', () => {
    if ((rangeSelect?.value || '') !== 'between') return;
    loadRows({ resetPage: true });
  });

  pagePrevButton?.addEventListener('click', () => {
    if (currentPage <= 1) return;
    loadRows({ page: currentPage - 1 });
  });

  pageNextButton?.addEventListener('click', () => {
    if (currentPage >= totalPages) return;
    loadRows({ page: currentPage + 1 });
  });

  exportButton?.addEventListener('click', () => {
    try {
      const target = buildExportTarget();
      window.location.assign(target);
    } catch (error) {
      notifyError(error.message || 'Falha ao montar a exportação.');
    }
  });

  toggleBetweenDateInputs();
  loadRows({ page: currentPage });
});
