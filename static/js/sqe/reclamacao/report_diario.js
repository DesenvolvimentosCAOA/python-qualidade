document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('sqe-report-diario-root');
  if (!root) return;

  const $ = (id) => document.getElementById(id);
  const listUrl = root.dataset.listUrl || '';
  const exportUrl = root.dataset.exportUrl || '';
  const tbody = $('report-tbody');
  const summary = $('report-summary');
  const windowStartLabel = $('report-window-start');
  const windowEndLabel = $('report-window-end');
  const generatedAtLabel = $('report-generated-at');
  const rangeSelect = $('report-date-range');
  const rangeBar = $('report-range-bar');
  const datesRow = $('report-dates');
  const startDateInput = $('report-start-date');
  const endDateInput = $('report-end-date');
  const perPageSelect = $('report-per-page');
  const pagePrevButton = $('report-page-prev');
  const pageNextButton = $('report-page-next');
  const pageInfo = $('report-page-info');
  const refreshButton = $('report-refresh');
  const exportButton = $('report-export');

  const TABLE_COLSPAN = 7;
  const TIPO_TONES = { 'REPOSIÇÃO': 'badge-warning', 'SUB-PARTES': 'badge-secondary' };

  let currentPage = 1;
  let totalPages = 1;
  let request = null;

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function num(value) {
    return Number(value || 0).toLocaleString('pt-BR');
  }

  function stateRow(icon, message, isError) {
    if (!tbody) return;
    tbody.innerHTML = `<tr><td colspan="${TABLE_COLSPAN}" class="rq-empty${isError ? ' is-error' : ''}">${icon}${escapeHtml(message)}${isError ? '<div class="mt-2"><button type="button" class="btn btn-xs btn-outline" data-action="retry"><i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Tentar novamente</button></div>' : ''}</td></tr>`;
  }

  function renderRows(items) {
    if (!tbody) return;
    if (!Array.isArray(items) || items.length === 0) {
      stateRow('<i class="bi bi-inbox" aria-hidden="true"></i>', 'Nenhum ID emitido no período selecionado.');
      return;
    }
    tbody.innerHTML = items.map((item) => {
      const cancelled = String(item?.status_registro || '').toUpperCase() === 'CANCELADO' || Boolean(item?.is_cancelado);
      const tipo = String(item.tipo_id || '').toUpperCase();
      const tipoBadge = tipo ? `<span class="badge badge-sm ${TIPO_TONES[tipo] || 'badge-ghost'} rq-type">${escapeHtml(tipo)}</span>` : '';
      const status = cancelled
        ? `<span class="badge badge-sm badge-error gap-1"><i class="bi bi-x-circle" aria-hidden="true"></i>Cancelado</span>${item.cancelado_em ? `<span class="rq-sub">${escapeHtml(item.cancelado_em)}${item.cancelado_por ? ` · ${escapeHtml(item.cancelado_por)}` : ''}</span>` : ''}`
        : '<span class="badge badge-sm badge-success gap-1"><i class="bi bi-check-circle" aria-hidden="true"></i>Ativo</span>';
      return `
        <tr class="${cancelled ? 'is-muted' : ''}">
          <td><span class="rq-mono">${escapeHtml(item.bqr || '—')}</span><span class="rq-sub">${tipoBadge}</span></td>
          <td class="whitespace-nowrap">${escapeHtml(item.emitted_at || '—')}</td>
          <td>${status}</td>
          <td><span class="rq-clamp" title="${escapeHtml(item.modelo)}">${escapeHtml(item.modelo || '—')}</span><span class="rq-sub">${escapeHtml(item.marca || '')}</span></td>
          <td><span class="rq-mono">${escapeHtml(item.part_number || '—')}</span><span class="rq-sub rq-clamp" title="${escapeHtml(item.part_name)}">${escapeHtml(item.part_name || '')}</span></td>
          <td class="rq-col-num">${escapeHtml(item.qtde)}</td>
          <td><span class="rq-clamp" title="${escapeHtml(item.colaborador)}">${escapeHtml(item.colaborador || '—')}</span></td>
        </tr>
      `;
    }).join('');
  }

  function renderSummary(payload) {
    const total = Number(payload?.total || 0);
    const rangeLabel = String(payload?.range_label || 'período selecionado');
    if (summary) {
      summary.textContent = total > 0
        ? `Mostrando ${payload.start || 0}–${payload.end || 0} de ${num(total)} · ${rangeLabel}`
        : `Nenhum resultado · ${rangeLabel}`;
    }
    const kpis = payload?.summary || {};
    root.querySelectorAll('[data-kpi]').forEach((node) => {
      const value = kpis[node.dataset.kpi];
      node.textContent = value == null ? '–' : num(value);
    });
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

  function syncRangeUi() {
    const value = rangeSelect?.value || '24h';
    rangeBar?.querySelectorAll('[data-range]').forEach((button) => button.setAttribute('aria-pressed', String(button.dataset.range === value)));
    datesRow?.classList.toggle('hidden', value !== 'between');
  }

  function notifyError(message) {
    const text = String(message || 'Falha ao processar o report diário.');
    if (typeof window.showToast === 'function') window.showToast('error', text);
  }

  function buildQueryParams({ includePagination = true } = {}) {
    const params = new URLSearchParams();
    const rangeValue = String(rangeSelect?.value || '24h');
    params.set('date_range', rangeValue);
    if (rangeValue === 'between') {
      const startDate = String(startDateInput?.value || '').trim();
      const endDate = String(endDateInput?.value || '').trim();
      if (!startDate || !endDate) {
        throw new Error('Informe a data inicial e a final.');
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

  async function loadRows(options = {}) {
    if (options.resetPage) currentPage = 1;
    if (Number.isFinite(Number(options.page))) currentPage = Math.max(1, Number(options.page));

    let params;
    try {
      params = buildQueryParams({ includePagination: true });
    } catch (error) {
      stateRow('<i class="bi bi-calendar-range" aria-hidden="true"></i>', error.message);
      return;
    }
    request?.abort();
    const controller = new AbortController();
    request = controller;
    tbody?.setAttribute('aria-busy', 'true');
    try {
      if (!tbody?.querySelector('tr td.rq-col-num')) stateRow('<span class="loading loading-spinner loading-sm"></span>', '');
      const url = new URL(listUrl, window.location.origin);
      url.search = params.toString();
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, signal: controller.signal });
      if (!(response.headers.get('Content-Type') || '').includes('application/json')) {
        throw new Error('Sessão expirada ou resposta inesperada. Recarregue a página.');
      }
      const payload = await response.json();
      if (request !== controller) return;
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar o report diário.');
      renderRows(payload.items || []);
      renderSummary(payload);
      renderPagination(payload);
    } catch (error) {
      if (controller.signal.aborted) return;
      const message = error.message || 'Falha ao carregar o report diário.';
      stateRow('<i class="bi bi-exclamation-triangle" aria-hidden="true"></i>', message, true);
      notifyError(message);
    } finally {
      if (request === controller) tbody?.setAttribute('aria-busy', 'false');
    }
  }

  rangeBar?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-range]');
    if (!button || !rangeSelect || rangeSelect.value === button.dataset.range) return;
    rangeSelect.value = button.dataset.range;
    syncRangeUi();
    if (rangeSelect.value === 'between' && !(startDateInput?.value && endDateInput?.value)) {
      startDateInput?.focus();
      stateRow('<i class="bi bi-calendar-range" aria-hidden="true"></i>', 'Informe a data inicial e a final.');
      return;
    }
    loadRows({ resetPage: true });
  });
  [startDateInput, endDateInput].forEach((input) => input?.addEventListener('change', () => {
    if ((rangeSelect?.value || '') === 'between') loadRows({ resetPage: true });
  }));
  refreshButton?.addEventListener('click', () => loadRows({ page: currentPage }));
  perPageSelect?.addEventListener('change', () => loadRows({ resetPage: true }));
  pagePrevButton?.addEventListener('click', () => { if (currentPage > 1) loadRows({ page: currentPage - 1 }); });
  pageNextButton?.addEventListener('click', () => { if (currentPage < totalPages) loadRows({ page: currentPage + 1 }); });
  tbody?.addEventListener('click', (event) => { if (event.target.closest('[data-action="retry"]')) loadRows({ page: currentPage }); });

  exportButton?.addEventListener('click', () => {
    try {
      const url = new URL(exportUrl, window.location.origin);
      url.search = buildQueryParams({ includePagination: false }).toString();
      window.location.assign(url.toString());
    } catch (error) {
      notifyError(error.message || 'Falha ao montar a exportação.');
    }
  });

  syncRangeUi();
  loadRows({ page: currentPage });
});
