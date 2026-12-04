(() => {
  const root = document.getElementById('relatorios-dashboard-root');
  if (!root) return;

  const dataUrl = root.dataset.dataUrl;
  const charts = {};
  let debounceTimer = null;
  let activeRequest = 0;
  let tableItems = [];
  let tablePage = 1;
  let latestChartsData = null;

  const el = {
    generatedAt: document.getElementById('relatorios-generated-at'),
    refresh: document.getElementById('relatorios-refresh'),
    clear: document.getElementById('relatorios-clear'),
    activeCount: document.getElementById('relatorios-active-count'),
    filterToggle: document.getElementById('relatorios-filter-toggle'),
    filterToggleLabel: document.getElementById('relatorios-filter-toggle-label'),
    filterPanel: document.getElementById('relatorios-filter-panel'),
    loading: document.getElementById('relatorios-loading'),
    error: document.getElementById('relatorios-error'),
    summaryList: document.getElementById('relatorios-summary-list'),
    tableBody: document.getElementById('relatorios-tbody'),
    tableCount: document.getElementById('relatorios-table-count'),
    pageSize: document.getElementById('relatorios-page-size'),
    pagePrev: document.getElementById('relatorios-page-prev'),
    pageNext: document.getElementById('relatorios-page-next'),
    pageLabel: document.getElementById('relatorios-page-label'),
    filters: {
      period: document.getElementById('filter-period'),
      tipo: document.getElementById('filter-tipo'),
      month: document.getElementById('filter-month'),
      referenceDate: document.getElementById('filter-reference-date'),
      marca: document.getElementById('filter-marca'),
      partNumber: document.getElementById('filter-part-number'),
      reportStatus: document.getElementById('filter-report-status'),
      approvalStatus: document.getElementById('filter-approval-status'),
      search: document.getElementById('filter-search'),
    },
    cards: {
      ids: document.getElementById('card-ids'),
      pecas: document.getElementById('card-pecas'),
      semana: document.getElementById('card-semana'),
      sent: document.getElementById('card-sent'),
      submit: document.getElementById('card-submit'),
      rate: document.getElementById('card-rate'),
      generated: document.getElementById('card-generated'),
      pending: document.getElementById('card-pending'),
      changan: document.getElementById('card-changan'),
      chery: document.getElementById('card-chery'),
    },
  };

  const chartPalette = {
    blue: '#1f8fff',
    navy: '#1d2f8f',
    green: '#22a853',
    red: '#d94b56',
    yellow: '#f0b429',
    orange: '#f97316',
    purple: '#7657d8',
    cyan: '#18a0a5',
    gray: '#8a94a6',
  };

  const chartDefaults = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        labels: {
          boxWidth: 10,
          boxHeight: 10,
          color: '#26364c',
          font: { size: 11, family: 'Inter, Segoe UI, Arial, sans-serif' },
        },
      },
      tooltip: {
        backgroundColor: '#101828',
        titleFont: { size: 12 },
        bodyFont: { size: 12 },
        padding: 10,
      },
    },
  };

  function init() {
    bindEvents();
    setFilterPanelExpanded(window.innerWidth >= 640);
    loadData();
  }

  function bindEvents() {
    document.addEventListener('qapp:themechange', () => {
      if (latestChartsData) renderCharts(latestChartsData);
    });
    root.querySelector('details')?.addEventListener('toggle', resizeCharts);
    el.refresh?.addEventListener('click', loadData);
    el.clear?.addEventListener('click', clearFilters);
    el.filterToggle?.addEventListener('click', () => {
      setFilterPanelExpanded(el.filterToggle?.getAttribute('aria-expanded') !== 'true');
    });
    el.pagePrev?.addEventListener('click', () => {
      tablePage = Math.max(1, tablePage - 1);
      renderTablePage();
    });
    el.pageNext?.addEventListener('click', () => {
      tablePage += 1;
      renderTablePage();
    });
    el.pageSize?.addEventListener('change', () => {
      tablePage = 1;
      renderTablePage();
    });
    ['period', 'tipo', 'month', 'referenceDate', 'marca', 'reportStatus', 'approvalStatus'].forEach((key) => {
      el.filters[key]?.addEventListener('change', loadData);
    });

    ['partNumber', 'search'].forEach((key) => {
      el.filters[key]?.addEventListener('input', () => {
        window.clearTimeout(debounceTimer);
        debounceTimer = window.setTimeout(loadData, 350);
      });
    });
  }

  async function loadData() {
    const requestNumber = ++activeRequest;
    setLoading(true);
    setError('');

    try {
      const params = buildParams();
      const response = await fetch(`${dataUrl}?${params.toString()}`, {
        headers: { Accept: 'application/json' },
      });

      if (!response.ok) {
        throw new Error(`Falha ao carregar dados (${response.status})`);
      }

      const payload = await response.json();
      if (requestNumber !== activeRequest) return;
      if (!payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar dados');
      }

      render(payload);
    } catch (error) {
      if (requestNumber === activeRequest) {
        setError(error.message || 'Falha ao carregar dashboard');
      }
    } finally {
      if (requestNumber === activeRequest) {
        setLoading(false);
      }
    }
  }

  function buildParams() {
    const params = new URLSearchParams();
    const values = {
      period: el.filters.period?.value,
      tipo: el.filters.tipo?.value,
      month: el.filters.month?.value,
      reference_date: el.filters.referenceDate?.value,
      marca: el.filters.marca?.value,
      part_number: el.filters.partNumber?.value,
      report_status: el.filters.reportStatus?.value,
      approval_status: el.filters.approvalStatus?.value,
      search: el.filters.search?.value,
    };

    Object.entries(values).forEach(([key, value]) => {
      const normalized = String(value || '').trim();
      if (normalized) params.set(key, normalized);
    });

    return params;
  }

  function render(payload) {
    populateFilters(payload.filters || {}, payload.active_filters || {});
    renderActiveFilterCount(payload.active_filters || {});
    renderGeneratedAt(payload.generated_at);
    renderCards(payload.summary || {});
    renderSummaryList(payload.summary || {});
    renderCharts(payload.charts || {});
    renderTable(payload.items || []);
  }

  function populateFilters(filters, active) {
    fillSelect(el.filters.tipo, filters.tipos, active.tipo, 'Todos os tipos');
    fillSelect(el.filters.month, filters.months, active.month, 'Todos os meses', formatMonthOption);
    fillSelect(el.filters.marca, filters.marcas, active.marca, 'Todas as marcas');
    fillSelect(el.filters.reportStatus, filters.report_statuses, active.report_status, 'Todos');
    fillSelect(el.filters.approvalStatus, filters.approval_statuses, active.approval_status, 'Todos');

    if (el.filters.period && active.period) el.filters.period.value = active.period;
    if (el.filters.referenceDate && document.activeElement !== el.filters.referenceDate) {
      el.filters.referenceDate.value = active.reference_date || '';
    }
    if (el.filters.partNumber && document.activeElement !== el.filters.partNumber) {
      el.filters.partNumber.value = active.part_number || '';
    }
    if (el.filters.search && document.activeElement !== el.filters.search) {
      el.filters.search.value = active.search || '';
    }
  }

  function renderActiveFilterCount(active) {
    if (!el.activeCount) return;
    const count = Object.entries(active || {}).filter(([key, value]) => {
      const normalized = String(value || '').trim();
      if (!normalized) return false;
      if (key === 'period' && normalized === 'all') return false;
      return true;
    }).length;
    el.activeCount.textContent = `${count} ${count === 1 ? 'filtro ativo' : 'filtros ativos'}`;
  }

  function fillSelect(select, options, activeValue, emptyLabel, labelFormatter = (value) => value) {
    if (!select) return;
    const current = activeValue || select.value || '';
    const normalizedOptions = Array.from(new Set((options || []).filter(Boolean)));
    const nextHtml = [
      `<option value="">${escapeHtml(emptyLabel)}</option>`,
      ...normalizedOptions.map((option) => {
        const selected = String(option) === String(current) ? ' selected' : '';
        return `<option value="${escapeHtml(option)}"${selected}>${escapeHtml(labelFormatter(option))}</option>`;
      }),
    ].join('');

    if (select.innerHTML !== nextHtml) {
      select.innerHTML = nextHtml;
    }
    select.value = normalizedOptions.includes(current) ? current : '';
  }

  function renderGeneratedAt(value) {
    if (!el.generatedAt) return;
    el.generatedAt.textContent = value ? `Atualizado em ${value}` : 'Atualização indisponível';
  }

  function renderCards(summary) {
    setText(el.cards.ids, formatNumber(summary.ids_emitidos));
    setText(el.cards.pecas, formatNumber(summary.pecas_solicitadas));
    setText(el.cards.semana, formatNumber(summary.pecas_semana));
    setText(el.cards.sent, formatNumber(summary.relatorios_enviados));
    setText(el.cards.submit, formatNumber(summary.relatorios_para_enviar));
    setText(el.cards.rate, `${formatNumber(summary.taxa_geracao)}%`);
    setText(el.cards.generated, formatNumber(summary.relatorios_gerados));
    setText(el.cards.pending, formatNumber(summary.pendencias_fornecedor));
    setText(el.cards.changan, formatNumber(summary.bqrs_changan));
    setText(el.cards.chery, formatNumber(summary.bqrs_chery));
  }

  function renderSummaryList(summary) {
    if (!el.summaryList) return;
    const rows = [
      ['Relatórios gerados', summary.relatorios_gerados],
      ['Relatórios pendentes', summary.relatorios_para_enviar],
      ['Peças na semana', summary.pecas_semana],
      ['Peças em lista mestra', summary.pecas_lista_mestra],
      ['Pendências fornecedor', summary.pendencias_fornecedor],
      ['Taxa de geração', `${formatNumber(summary.taxa_geracao)}%`],
    ];

    el.summaryList.innerHTML = rows.map(([label, value]) => `
      <div class="relatorios-summary-row">
        <span>${escapeHtml(label)}</span>
        <strong>${escapeHtml(formatNumber(value))}</strong>
      </div>
    `).join('');
  }

  function renderCharts(chartsData) {
    latestChartsData = chartsData;
    renderMasterBqrsChart(chartsData.master_bqrs_by_brand || []);
    renderMasterPartsChart(chartsData.master_parts_by_brand || []);
    renderReportStatusChart(chartsData.report_status || []);
    renderStatusDmsChart(chartsData.status_dms || []);
    renderFailuresChart(chartsData.failure_modes || []);
    renderWeeklyChart(chartsData.weekly_requested || []);
    renderSupplierApprovalRateChart(chartsData.supplier_approval_rate || []);
  }

  function renderMasterBqrsChart(rows) {
    createChart('emissions', 'chart-emissions', {
      type: 'bar',
      data: {
        labels: rows.map((item) => item.label),
        datasets: [{
          label: 'BQRs distintos',
          data: rows.map((item) => item.value || 0),
          backgroundColor: [chartPalette.navy, chartPalette.blue, chartPalette.gray],
          borderRadius: 6,
          maxBarThickness: 72,
        }],
      },
      options: axisOptions(),
    });
  }

  function renderMasterPartsChart(rows) {
    createChart('claimed', 'chart-claimed', {
      type: 'bar',
      data: {
        labels: rows.map((item) => item.label),
        datasets: [{
          label: 'Peças',
          data: rows.map((item) => item.value || 0),
          backgroundColor: [chartPalette.green, chartPalette.cyan, chartPalette.gray],
          borderRadius: 6,
          maxBarThickness: 72,
        }],
      },
      options: axisOptions(),
    });
  }

  function renderReportStatusChart(rows) {
    createChart('reportStatus', 'chart-report-status', {
      type: 'doughnut',
      data: doughnutData(rows, rows.map((item) => reportStatusColor(item.label))),
      options: doughnutOptions(),
    });
  }

  function renderStatusDmsChart(rows) {
    createChart('approval', 'chart-approval', {
      type: 'doughnut',
      data: doughnutData(rows, rows.map((item) => statusDmsColor(item.label))),
      options: doughnutOptions(),
    });
  }

  function renderFailuresChart(rows) {
    createChart('failures', 'chart-failures', {
      type: 'bar',
      data: {
        labels: rows.map((item) => item.label),
        datasets: [{
          label: 'Ocorrências',
          data: rows.map((item) => item.value || 0),
          backgroundColor: chartPalette.red,
          borderRadius: 4,
        }],
      },
      options: horizontalOptions(),
    });
  }

  function renderWeeklyChart(rows) {
    createChart('weekly', 'chart-weekly', {
      type: 'bar',
      data: {
        labels: rows.map((item) => item.label),
        datasets: [{
          label: 'Quantidade emitida',
          data: rows.map((item) => item.value || 0),
          backgroundColor: chartPalette.cyan,
          borderRadius: 4,
          maxBarThickness: 30,
        }],
      },
      options: horizontalOptions(),
    });
  }

  function renderSupplierApprovalRateChart(rows) {
    createChart('supplierApprovalRate', 'chart-supplier-approval-rate', {
      type: 'bar',
      data: {
        labels: rows.map((item) => item.label),
        datasets: [
          {
            label: 'BQRs enviados',
            data: rows.map((item) => item.sent || 0),
            backgroundColor: chartPalette.blue,
            borderRadius: 5,
            maxBarThickness: 34,
            yAxisID: 'y',
          },
          {
            label: 'Agreed',
            data: rows.map((item) => item.agreed || 0),
            backgroundColor: chartPalette.green,
            borderRadius: 5,
            maxBarThickness: 34,
            yAxisID: 'y',
          },
          {
            label: 'Taxa de aprovação (%)',
            data: rows.map((item) => item.rate || 0),
            type: 'line',
            borderColor: chartPalette.orange,
            backgroundColor: 'rgba(249, 115, 22, 0.12)',
            pointBackgroundColor: chartPalette.orange,
            pointRadius: 4,
            tension: 0.3,
            yAxisID: 'y1',
          },
        ],
      },
      options: supplierApprovalOptions(),
    });
  }

  function createChart(key, canvasId, config) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === 'undefined') return;
    if (charts[key]) charts[key].destroy();

    const hasData = config.data?.datasets?.some((dataset) => {
      return Array.isArray(dataset.data) && dataset.data.some((value) => Number(value) > 0);
    });

    canvas.parentElement.querySelector('.report-chart-empty')?.remove();
    canvas.style.visibility = hasData ? 'visible' : 'hidden';
    if (!hasData) {
      const message = document.createElement('div');
      message.className = 'report-chart-empty';
      message.textContent = 'Sem dados neste recorte';
      canvas.parentElement.appendChild(message);
    }
    const chartConfig = {
      ...config,
      data: config.data,
      options: {
        ...chartDefaults,
        ...(config.options || {}),
      },
    };
    const themedConfig = window.QAPPChartTheme ? window.QAPPChartTheme.apply(chartConfig) : chartConfig;
    charts[key] = new Chart(canvas, themedConfig);
  }

  function axisOptions() {
    return {
      scales: {
        x: {
          grid: { display: false },
          ticks: { color: '#5b667a', font: { size: 11 } },
        },
        y: {
          beginAtZero: true,
          grid: { color: 'rgba(16, 24, 40, 0.08)' },
          ticks: { color: '#5b667a', precision: 0, font: { size: 11 } },
        },
      },
    };
  }

  function horizontalOptions() {
    return {
      indexAxis: 'y',
      scales: {
        x: {
          beginAtZero: true,
          grid: { color: 'rgba(16, 24, 40, 0.08)' },
          ticks: { color: '#5b667a', precision: 0, font: { size: 11 } },
        },
        y: {
          grid: { display: false },
          ticks: { color: '#5b667a', font: { size: 11 } },
        },
      },
    };
  }

  function supplierApprovalOptions() {
    return {
      interaction: { mode: 'index', intersect: false },
      scales: {
        x: {
          grid: { display: false },
          ticks: { color: '#5b667a', font: { size: 11 } },
        },
        y: {
          beginAtZero: true,
          grid: { color: 'rgba(16, 24, 40, 0.08)' },
          ticks: { color: '#5b667a', precision: 0, font: { size: 11 } },
          title: { display: true, text: 'BQRs', color: '#5b667a' },
        },
        y1: {
          beginAtZero: true,
          position: 'right',
          min: 0,
          max: 100,
          grid: { drawOnChartArea: false },
          ticks: {
            color: '#5b667a',
            callback: (value) => `${value}%`,
            font: { size: 11 },
          },
          title: { display: true, text: 'Taxa', color: '#5b667a' },
        },
      },
      plugins: {
        ...chartDefaults.plugins,
        tooltip: {
          callbacks: {
            label: (ctx) => {
              const value = Number(ctx.parsed.y || 0);
              if (ctx.dataset.yAxisID === 'y1') return `${ctx.dataset.label}: ${formatNumber(value)}%`;
              return `${ctx.dataset.label}: ${formatNumber(value)}`;
            },
          },
        },
      },
    };
  }

  function doughnutOptions() {
    return {
      cutout: '62%',
      plugins: {
        ...chartDefaults.plugins,
        legend: {
          position: 'bottom',
          labels: {
            boxWidth: 10,
            boxHeight: 10,
            color: '#26364c',
            font: { size: 11, family: 'Inter, Segoe UI, Arial, sans-serif' },
          },
        },
      },
    };
  }

  function doughnutData(rows, colors) {
    return {
      labels: rows.map((item) => item.label),
      datasets: [{
        data: rows.map((item) => item.value || 0),
        backgroundColor: colors,
        borderColor: '#ffffff',
        borderWidth: 2,
      }],
    };
  }

  function renderTable(items) {
    if (!el.tableBody) return;
    tableItems = Array.isArray(items) ? items : [];
    tablePage = 1;
    renderTablePage();
  }

  function renderTablePage() {
    if (!el.tableBody) return;
    const pageSize = Number(el.pageSize?.value || 25) || 25;
    const totalItems = tableItems.length;
    const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
    tablePage = Math.min(Math.max(1, tablePage), totalPages);
    const start = (tablePage - 1) * pageSize;
    const pageItems = tableItems.slice(start, start + pageSize);

    el.tableCount && (el.tableCount.textContent = `${formatNumber(totalItems)} registros`);
    if (el.pageLabel) el.pageLabel.textContent = `Página ${tablePage} de ${totalPages}`;
    if (el.pageLabel) el.pageLabel.textContent = `P\u00e1gina ${tablePage} de ${totalPages}`;
    if (el.pagePrev) el.pagePrev.disabled = tablePage <= 1;
    if (el.pageNext) el.pageNext.disabled = tablePage >= totalPages;

    if (!pageItems.length) {
      el.tableBody.innerHTML = `
        <tr>
          <td colspan="10" class="relatorios-empty">Nenhum registro encontrado para os filtros atuais.</td>
        </tr>
      `;
      return;
    }

    el.tableBody.innerHTML = pageItems.map((item) => `
      <tr>
        <td>${escapeHtml(item.id_ano || item.id || '-')}</td>
        <td>${escapeHtml(item.bqr || '-')}</td>
        <td>${escapeHtml(item.marca || '-')}</td>
        <td>${escapeHtml(item.tipo || '-')}</td>
        <td>${escapeHtml(item.part_number || '-')}</td>
        <td>${escapeHtml(item.part_name || '-')}</td>
        <td class="text-right font-semibold">${escapeHtml(formatNumber(item.qtde || 0))}</td>
        <td>${escapeHtml(item.dms || '-')}</td>
        <td><span class="status-pill ${statusClass(item.report_status)}">${escapeHtml(item.report_status || '-')}</span></td>
        <td><span class="status-pill ${statusClass(item.status_dms || item.approval_status)}">${escapeHtml(item.status_dms || item.approval_status || '-')}</span></td>
      </tr>
    `).join('');
  }

  function setFilterPanelExpanded(expanded) {
    el.filterPanel?.classList.toggle('hidden', !expanded);
    el.filterToggle?.setAttribute('aria-expanded', expanded ? 'true' : 'false');
    if (el.filterToggleLabel) el.filterToggleLabel.textContent = expanded ? 'Recolher filtros' : 'Filtros';
  }

  function resizeCharts() {
    Object.values(charts).forEach((chart) => chart?.resize?.());
  }

  function clearFilters() {
    if (el.filters.period) el.filters.period.value = 'all';
    if (el.filters.tipo) el.filters.tipo.value = '';
    if (el.filters.month) el.filters.month.value = '';
    if (el.filters.referenceDate) el.filters.referenceDate.value = '';
    if (el.filters.marca) el.filters.marca.value = '';
    if (el.filters.partNumber) el.filters.partNumber.value = '';
    if (el.filters.reportStatus) el.filters.reportStatus.value = '';
    if (el.filters.approvalStatus) el.filters.approvalStatus.value = '';
    if (el.filters.search) el.filters.search.value = '';
    loadData();
  }

  function setLoading(isLoading) {
    root.classList.toggle('is-loading', isLoading);
    if (el.loading) {
      el.loading.hidden = !isLoading;
    }
  }

  function setError(message) {
    if (!el.error) return;
    el.error.hidden = !message;
    el.error.textContent = message;
  }

  function setText(node, value) {
    if (node) node.textContent = value ?? '0';
  }

  function statusClass(status) {
    const value = normalizedKey(status);
    if (value.includes('para enviar')) return 'is-orange';
    if (value.includes('enviado')) return 'is-blue';
    if (value.includes('não gerado') || value.includes('nao gerado')) return 'is-neutral';
    if (value.includes('cancel')) return 'is-gray';
    if (value.includes('done') || value.includes('gerado') || value.includes('agreed') || value.includes('aprov')) return 'is-good';
    if (value.includes('reject') || value.includes('rejeit') || value.includes('required') || value.includes('cancel')) return 'is-bad';
    if (value.includes('return') || value.includes('pend') || value.includes('waiting') || value.includes('submit') || value.includes('enviar')) return 'is-waiting';
    return 'is-neutral';
  }

  function reportStatusColor(status) {
    const value = normalizedKey(status);
    if (value.includes('enviado')) return chartPalette.blue;
    if (value.includes('não gerado') || value.includes('nao gerado')) return chartPalette.gray;
    if (value.includes('gerado')) return chartPalette.green;
    if (value.includes('para enviar')) return chartPalette.orange;
    return chartPalette.gray;
  }

  function statusDmsColor(status) {
    const value = String(status || '').toUpperCase();
    if (value.includes('AGREED')) return chartPalette.green;
    if (value.includes('REJECT')) return chartPalette.red;
    if (value.includes('RETURN')) return chartPalette.yellow;
    if (value.includes('ENVIADO')) return chartPalette.blue;
    if (value.includes('PARA ENVIAR')) return chartPalette.orange;
    if (value.includes('CANCEL')) return chartPalette.gray;
    return chartPalette.purple;
  }

  function normalizedKey(value) {
    return String(value || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase();
  }

  function formatNumber(value) {
    const number = Number(value || 0);
    if (!Number.isFinite(number)) return String(value || 0);
    return number.toLocaleString('pt-BR');
  }

  function formatMonthOption(value) {
    const parts = String(value || '').split('-');
    if (parts.length !== 2) return value;
    return `${parts[1]}/${parts[0]}`;
  }

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, (char) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[char]));
  }

  init();
})();
