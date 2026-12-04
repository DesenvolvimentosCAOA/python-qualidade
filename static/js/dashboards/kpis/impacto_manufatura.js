document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('impacto-kpi-root');
  if (!root) return;

  const state = {
    charts: {},
    optionsReady: false,
    payload: null,
    barrierSlide: 0,
    barrierSlides: ['Geral', 'Body', 'Paint', 'FA', 'FAI', 'PDI'],
    dailyMode: 'daily',
  };

  const els = {
    filterToggle: document.getElementById('impacto-kpi-filter-toggle'),
    filterPanel: document.getElementById('impacto-kpi-filter-panel'),
    filterCount: document.getElementById('impacto-kpi-filter-count'),
    periodLabel: document.getElementById('impacto-kpi-period-label'),
    dateStart: document.getElementById('impacto-kpi-date-start'),
    dateEnd: document.getElementById('impacto-kpi-date-end'),
    origin: document.getElementById('impacto-kpi-origin'),
    version: document.getElementById('impacto-kpi-version'),
    barrier: document.getElementById('impacto-kpi-barrier'),
    status: document.getElementById('impacto-kpi-status'),
    criticality: document.getElementById('impacto-kpi-criticality'),
    search: document.getElementById('impacto-kpi-search'),
    apply: document.getElementById('impacto-kpi-apply'),
    clear: document.getElementById('impacto-kpi-clear'),
    refresh: document.getElementById('impacto-kpi-refresh'),
    loading: document.getElementById('impacto-kpi-loading'),
    error: document.getElementById('impacto-kpi-error'),
    errorText: document.getElementById('impacto-kpi-error-text'),
    tableBody: document.getElementById('impacto-kpi-table-body'),
    tableCount: document.getElementById('impacto-kpi-table-count'),
    barrierPrev: document.getElementById('impacto-kpi-barrier-prev'),
    barrierNext: document.getElementById('impacto-kpi-barrier-next'),
    barrierSlide: document.getElementById('impacto-kpi-barrier-slide'),
    dailyCaption: document.getElementById('impacto-kpi-daily-caption'),
    dailyModeButtons: Array.from(document.querySelectorAll('[data-impacto-daily-mode]')),
  };

  const palette = {
    sky: '#0ea5e9',
    blue: '#2563eb',
    cyan: '#0891b2',
    teal: '#0f9f8f',
    green: '#22c55e',
    lime: '#84cc16',
    amber: '#f59e0b',
    amberLight: '#fde68a',
    orange: '#f97316',
    orangeLight: '#fdba74',
    red: '#ef4444',
    violet: '#8b5cf6',
    slate: '#94a3b8',
    grayLight: '#d1d5db',
    grayDark: '#4b5563',
    pale: '#cbd5e1',
  };

  function chartInk(role = 'text') {
    if (window.QAPPChartTheme?.isFallout()) {
      if (role === 'muted') return window.QAPPChartTheme.palette.muted;
      if (role === 'on-fill') return '#031006';
      return window.QAPPChartTheme.palette.text;
    }
    if (role === 'muted') return '#64748b';
    if (role === 'on-fill') return '#0f172a';
    return '#334155';
  }

  const centerTextPlugin = {
    id: 'impactoCenterText',
    afterDraw(chart, _args, options) {
      if (!options?.text || !chart.chartArea) return;
      const { ctx, chartArea } = chart;
      const x = (chartArea.left + chartArea.right) / 2;
      const y = (chartArea.top + chartArea.bottom) / 2;
      ctx.save();
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillStyle = chartInk('text');
      ctx.font = '700 22px Inter, sans-serif';
      ctx.fillText(options.text, x, y - 7);
      ctx.fillStyle = chartInk('muted');
      ctx.font = '500 10px Inter, sans-serif';
      ctx.fillText(options.caption || '', x, y + 13);
      ctx.restore();
    },
  };

  const valueLabelsPlugin = {
    id: 'impactoValueLabels',
    afterDatasetsDraw(chart, _args, options) {
      if (!options?.enabled) return;
      const { ctx } = chart;
      ctx.save();
      ctx.font = '700 10px Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      chart.data.datasets.forEach((dataset, datasetIndex) => {
        if (dataset.type === 'line' || dataset.hideValueLabels) return;
        const meta = chart.getDatasetMeta(datasetIndex);
        meta.data.forEach((element, index) => {
          const raw = Number(dataset.data[index] || 0);
          if (!raw) return;
          const position = element.tooltipPosition();
          if (chart.config.type === 'doughnut') {
            const total = dataset.data.reduce((sum, value) => sum + Number(value || 0), 0);
            if (!total || (raw / total) < 0.035) return;
            ctx.fillStyle = chartInk('on-fill');
            ctx.fillText(formatInteger(raw), position.x, position.y);
            return;
          }
          ctx.fillStyle = chartInk('text');
          ctx.fillText(formatInteger(raw), position.x, position.y - 10);
        });
      });
      ctx.restore();
    },
  };

  const stackTotalLabelsPlugin = {
    id: 'impactoStackTotalLabels',
    afterDatasetsDraw(chart, _args, options) {
      if (!options?.enabled) return;
      const { ctx } = chart;
      const labels = chart.data.labels || [];
      ctx.save();
      ctx.font = '700 10px Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillStyle = chartInk('text');
      labels.forEach((_label, index) => {
        let total = 0;
        let x = 0;
        let y = Number.POSITIVE_INFINITY;
        chart.data.datasets.forEach((dataset, datasetIndex) => {
          if (dataset.type === 'line') return;
          const raw = Number(dataset.data[index] || 0);
          if (!raw) return;
          total += raw;
          const element = chart.getDatasetMeta(datasetIndex)?.data?.[index];
          if (!element) return;
          const position = element.tooltipPosition();
          x = position.x || x;
          y = Math.min(y, position.y);
        });
        if (!total || !Number.isFinite(y)) return;
        ctx.fillText(formatInteger(total), x, y - 10);
      });
      ctx.restore();
    },
  };

  function normalize(value) {
    return String(value || '')
      .trim()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLocaleLowerCase('pt-BR');
  }

  function escapeHtml(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatInteger(value) {
    return new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 }).format(Number(value || 0));
  }

  function formatPercent(value) {
    return new Intl.NumberFormat('pt-BR', {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    }).format(Number(value || 0));
  }

  function formatDate(value) {
    if (!value) return '';
    const [year, month, day] = String(value).split('-');
    return year && month && day ? `${day}/${month}/${year}` : String(value);
  }

  function truncate(value, length = 24) {
    const text = String(value || '');
    return text.length > length ? `${text.slice(0, length - 1)}…` : text;
  }

  function statusColor(value) {
    const token = normalize(value);
    if (token === 'concluido') return palette.green;
    if (token === 'validacao bp') return palette.blue;
    if (token === 'problema processo') return palette.grayLight;
    if (token === 'improcedente') return palette.grayDark;
    if (token === 'monitoramento' || token === 'sem tratativa') return palette.orangeLight;
    if (token === 'enviado') return palette.amberLight;
    if (token === 'nao avaliado') return palette.orange;
    return palette.orange;
  }

  function statusClass(value) {
    const token = normalize(value);
    if (token === 'concluido') return 'border-emerald-300 bg-emerald-100 text-emerald-800';
    if (token === 'validacao bp') return 'border-blue-300 bg-blue-100 text-blue-800';
    if (token === 'problema processo') return 'border-gray-300 bg-gray-100 text-gray-700';
    if (token === 'improcedente') return 'border-gray-500 bg-gray-700 text-white';
    if (token === 'monitoramento' || token === 'sem tratativa') return 'border-orange-200 bg-orange-50 text-orange-800';
    if (token === 'enviado') return 'border-yellow-200 bg-yellow-100 text-yellow-800';
    if (token === 'nao avaliado') return 'border-orange-300 bg-orange-100 text-orange-800';
    return 'border-orange-300 bg-orange-100 text-orange-800';
  }

  function shiftClass(value) {
    const token = normalize(value);
    if (token.startsWith('1o')) return 'badge-success';
    if (token.startsWith('2o')) return 'badge-info';
    if (token.startsWith('3o')) return 'badge-error';
    return 'badge-ghost';
  }

  function setText(id, value) {
    const target = document.getElementById(id);
    if (target) target.textContent = String(value);
  }

  function setLoading(visible) {
    if (!els.loading) return;
    els.loading.style.display = visible ? 'grid' : 'none';
  }

  function updateFilterMeta() {
    const values = [
      els.dateStart?.value,
      els.dateEnd?.value,
      els.origin?.value,
      els.version?.value,
      els.barrier?.value,
      els.status?.value,
      els.criticality?.value,
      els.search?.value.trim(),
    ];
    const active = values.filter(Boolean).length;
    if (els.filterCount) {
      els.filterCount.textContent = String(active);
      els.filterCount.classList.toggle('hidden', active === 0);
    }
    if (els.periodLabel) {
      const start = els.dateStart?.value;
      const end = els.dateEnd?.value;
      if (start && end) els.periodLabel.textContent = `${formatDate(start)} a ${formatDate(end)}`;
      else if (start) els.periodLabel.textContent = `Desde ${formatDate(start)}`;
      else if (end) els.periodLabel.textContent = `Até ${formatDate(end)}`;
      else els.periodLabel.textContent = 'Todo o período';
    }
  }

  function toggleFilters() {
    if (!els.filterPanel || !els.filterToggle) return;
    const willOpen = els.filterPanel.classList.contains('hidden');
    els.filterPanel.classList.toggle('hidden', !willOpen);
    els.filterToggle.classList.toggle('btn-active', willOpen);
    els.filterToggle.setAttribute('aria-expanded', String(willOpen));
  }

  function buildUrl() {
    const url = new URL(root.dataset.dataUrl, window.location.origin);
    const params = {
      date_start: els.dateStart?.value,
      date_end: els.dateEnd?.value,
      origem: els.origin?.value,
      versao: els.version?.value,
      barreira: els.barrier?.value,
      status_melhoria: els.status?.value,
      criticidade: els.criticality?.value,
      q: els.search?.value.trim(),
    };
    Object.entries(params).forEach(([key, value]) => {
      if (value) url.searchParams.set(key, value);
    });
    return url.toString();
  }

  async function loadData() {
    setLoading(true);
    els.error?.classList.add('hidden');
    updateFilterMeta();
    try {
      const response = await fetch(buildUrl(), {
        headers: { Accept: 'application/json' },
        credentials: 'same-origin',
      });
      const payload = await response.json().catch(() => null);
      if (!response.ok || !payload?.ok) {
        throw new Error(payload?.error || `Falha ao carregar o relatório (${response.status}).`);
      }
      state.payload = payload;
      state.barrierSlide = 0;
      hydrateFilters(payload.filters || {});
      render(payload);
    } catch (error) {
      if (els.errorText) els.errorText.textContent = error.message || 'Não foi possível carregar o relatório.';
      els.error?.classList.remove('hidden');
    } finally {
      setLoading(false);
    }
  }

  function fillSelect(select, values, emptyLabel) {
    if (!select) return;
    const current = select.value;
    select.innerHTML = [
      `<option value="">${escapeHtml(emptyLabel)}</option>`,
      ...(values || []).map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`),
    ].join('');
    if ((values || []).includes(current)) select.value = current;
  }

  function hydrateFilters(filters) {
    fillSelect(els.origin, filters.origens, 'Todas');
    fillSelect(els.version, filters.versoes, 'Todas');
    fillSelect(els.barrier, filters.barreiras, 'Todas');
    fillSelect(els.status, filters.status_melhoria, 'Todos');
    fillSelect(els.criticality, filters.criticidades, 'Todas');
    if (els.dateStart && filters.min_date) els.dateStart.min = filters.min_date;
    if (els.dateStart && filters.max_date) els.dateStart.max = filters.max_date;
    if (els.dateEnd && filters.min_date) els.dateEnd.min = filters.min_date;
    if (els.dateEnd && filters.max_date) els.dateEnd.max = filters.max_date;
    state.optionsReady = true;
  }

  function render(payload) {
    renderSummary(payload.summary || {});
    renderStatusChart(payload.status_distribution || [], payload.summary || {});
    renderBarrierCarousel(payload);
    renderParetoChart(payload.problem_pareto || []);
    renderDailyChart(payload.daily || []);
    renderStackedChart('versions', 'impacto-kpi-chart-models', payload.version_status || {}, 18);
    renderCompactBar('origins', 'impacto-kpi-chart-origins', payload.origins || [], [
      palette.sky, palette.violet, palette.orange, palette.green, palette.slate,
    ]);
    renderCompactBar('criticalities', 'impacto-kpi-chart-criticalities', payload.criticalities || [], [
      palette.red, palette.orange, palette.amber, palette.green, palette.slate,
    ]);
    renderOperational(payload.operational || {}, payload.daily || []);
    renderTable(payload.details || [], payload.detail_total || 0);
  }

  function renderBarrierCarousel(payload = state.payload || {}) {
    const slides = Array.isArray(payload.barrier_status_slides) && payload.barrier_status_slides.length
      ? payload.barrier_status_slides
      : state.barrierSlides;
    state.barrierSlides = slides;
    if (state.barrierSlide >= slides.length) state.barrierSlide = 0;
    if (state.barrierSlide < 0) state.barrierSlide = slides.length - 1;
    const current = slides[state.barrierSlide] || 'Geral';
    if (els.barrierSlide) els.barrierSlide.textContent = current;
    const byOrigin = payload.barrier_status_by_origin || {};
    const chartPayload = byOrigin[current] || payload.barrier_status || {};
    renderStackedChart('barriers', 'impacto-kpi-chart-barriers', chartPayload, 22);
  }

  function moveBarrierSlide(direction) {
    const total = state.barrierSlides.length || 1;
    state.barrierSlide = (state.barrierSlide + direction + total) % total;
    renderBarrierCarousel();
  }

  function renderSummary(summary) {
    setText('impacto-kpi-total', formatInteger(summary.total));
    setText('impacto-kpi-evaluated', `${formatPercent(summary.evaluated_rate)}%`);
    setText('impacto-kpi-evaluated-meta', `${formatInteger(summary.evaluated)} itens`);
    setText('impacto-kpi-treated', `${formatPercent(summary.treated_rate)}%`);
    setText('impacto-kpi-treated-meta', `${formatInteger(summary.treated)} itens`);
    setText('impacto-kpi-completed', formatInteger(summary.completed));
    setText('impacto-kpi-completed-meta', `${formatPercent(summary.completion_rate)}% dos avaliados`);
    setText('impacto-kpi-without-treatment', formatInteger(summary.without_treatment));
    setText('impacto-kpi-linked-bqr', formatInteger(summary.linked_bqr));
  }

  function replaceChart(key, canvasId, config, plugins = []) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart !== 'function') return;
    state.charts[key]?.destroy();
    const chartConfig = { ...config, plugins };
    const themedConfig = window.QAPPChartTheme ? window.QAPPChartTheme.apply(chartConfig) : chartConfig;
    state.charts[key] = new Chart(canvas, themedConfig);
  }

  function baseLegend(position = 'bottom') {
    return {
      position,
      labels: {
        boxWidth: 10,
        boxHeight: 10,
        usePointStyle: true,
        pointStyle: 'rectRounded',
        padding: 12,
        font: { family: 'Inter', size: 10, weight: '600' },
      },
    };
  }

  function stackedTooltip(labels, axis = 'x') {
    return {
      mode: 'index',
      axis,
      intersect: true,
      filter: (context) => Number(context.raw || 0) > 0,
      callbacks: {
        title(contexts) {
          const index = contexts?.[0]?.dataIndex;
          return Number.isInteger(index) ? String(labels[index] || '') : '';
        },
        label(context) {
          return ` ${context.dataset.label}: ${formatInteger(context.raw)}`;
        },
        footer(contexts) {
          const total = (contexts || []).reduce((sum, context) => sum + Number(context.raw || 0), 0);
          return `Total: ${formatInteger(total)}`;
        },
      },
    };
  }

  function renderStatusChart(items, summary) {
    const labels = items.map((item) => item.label);
    const data = items.map((item) => item.total);
    replaceChart('status', 'impacto-kpi-chart-status', {
      type: 'doughnut',
      data: {
        labels,
        datasets: [{
          data,
          backgroundColor: labels.map(statusColor),
          borderColor: '#ffffff',
          borderWidth: 2,
          hoverOffset: 5,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '63%',
        layout: { padding: 5 },
        plugins: {
          legend: baseLegend('bottom'),
          tooltip: {
            callbacks: {
              label(context) {
                const total = context.dataset.data.reduce((sum, value) => sum + Number(value || 0), 0);
                const percent = total ? (Number(context.raw || 0) / total) * 100 : 0;
                return ` ${context.label}: ${formatInteger(context.raw)} (${formatPercent(percent)}%)`;
              },
            },
          },
          impactoCenterText: {
            text: formatInteger(summary.total),
            caption: 'ocorrências',
          },
          impactoValueLabels: { enabled: true },
        },
      },
    }, [centerTextPlugin, valueLabelsPlugin]);
  }

  function renderStackedChart(key, canvasId, payload, labelLength) {
    const labels = payload.labels || [];
    const datasets = (payload.datasets || [])
      .filter((dataset) => (dataset.values || []).some((value) => Number(value) > 0))
      .map((dataset) => ({
        label: dataset.label,
        data: dataset.values,
        backgroundColor: statusColor(dataset.label),
        borderWidth: 0,
        borderRadius: 2,
        barThickness: key === 'models' ? 13 : 15,
        hideValueLabels: true,
      }));
    replaceChart(key, canvasId, {
      type: 'bar',
      data: { labels: labels.map((label) => truncate(label, labelLength)), datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        indexAxis: 'y',
        interaction: { mode: 'index', axis: 'y', intersect: true },
        scales: {
          x: {
            stacked: true,
            beginAtZero: true,
            grid: { color: 'rgba(148, 163, 184, .18)' },
            ticks: { precision: 0, font: { size: 10 } },
          },
          y: {
            stacked: true,
            grid: { display: false },
            ticks: { font: { size: 9, weight: '600' } },
          },
        },
        plugins: {
          legend: baseLegend('bottom'),
          tooltip: stackedTooltip(labels, 'y'),
        },
      },
    });
  }

  function renderParetoChart(items) {
    const groups = [
      { label: 'Tratado', color: palette.green },
      { label: 'Monitoramento', color: palette.orangeLight },
      { label: 'Improcedente', color: palette.grayDark },
    ];
    replaceChart('pareto', 'impacto-kpi-chart-pareto', {
      type: 'bar',
      data: {
        labels: items.map((item) => truncate(item.label, 18)),
        datasets: [
          ...groups.map((group) => ({
            label: group.label,
            data: items.map((item) => Number(item.groups?.[group.label]?.total || 0)),
            backgroundColor: group.color,
            borderRadius: 3,
            yAxisID: 'y',
            maxBarThickness: 34,
            hideValueLabels: true,
          })),
          {
            type: 'line',
            label: '% acumulado',
            data: items.map((item) => item.cumulative),
            borderColor: palette.red,
            backgroundColor: palette.red,
            pointBackgroundColor: '#ffffff',
            pointBorderColor: palette.red,
            pointRadius: 3,
            borderWidth: 2,
            tension: 0.25,
            yAxisID: 'y1',
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: {
          x: {
            stacked: true,
            grid: { display: false },
            ticks: { maxRotation: 48, minRotation: 30, font: { size: 9 } },
          },
          y: {
            stacked: true,
            beginAtZero: true,
            grid: { color: 'rgba(148, 163, 184, .18)' },
            ticks: { precision: 0 },
          },
          y1: {
            beginAtZero: true,
            max: 100,
            position: 'right',
            grid: { drawOnChartArea: false },
            ticks: { callback: (value) => `${value}%` },
          },
        },
        plugins: {
          legend: baseLegend('bottom'),
          impactoValueLabels: { enabled: true },
          impactoStackTotalLabels: { enabled: true },
          tooltip: {
            filter(context) {
              return context.dataset.type === 'line' || Number(context.raw || 0) > 0;
            },
            callbacks: {
              title(contexts) {
                const index = contexts?.[0]?.dataIndex;
                return Number.isInteger(index) ? String(items[index]?.label || '') : '';
              },
              label(context) {
                if (context.dataset.type === 'line') {
                  return ` ${context.dataset.label}: ${formatPercent(context.raw)}%`;
                }
                const item = items[context.dataIndex] || {};
                const group = item.groups?.[context.dataset.label] || {};
                const lines = [` ${context.dataset.label}: ${formatInteger(context.raw)}`];
                (group.statuses || []).forEach((status) => {
                  lines.push(`   ${status.label}: ${formatInteger(status.total)}`);
                });
                return lines;
              },
            },
          },
        },
      },
    }, [valueLabelsPlugin, stackTotalLabelsPlugin]);
  }

  function aggregateDailyItems(items, mode) {
    if (mode === 'daily') return items;
    const buckets = new Map();
    items.forEach((item) => {
      const date = String(item.date || '');
      const key = mode === 'yearly' ? date.slice(0, 4) : date.slice(0, 7);
      if (!key) return;
      if (!buckets.has(key)) {
        buckets.set(key, { date: key, total: 0, evaluated: 0, treated: 0 });
      }
      const bucket = buckets.get(key);
      bucket.total += Number(item.total || 0);
      bucket.evaluated += Number(item.evaluated || 0);
      bucket.treated += Number(item.treated || 0);
    });
    return Array.from(buckets.values()).sort((a, b) => String(a.date).localeCompare(String(b.date)));
  }

  function formatDailyBucket(value, mode) {
    if (mode === 'yearly') return String(value || '');
    if (mode === 'monthly') return formatMonth(value);
    return formatDate(value);
  }

  function updateDailyModeButtons() {
    els.dailyModeButtons.forEach((button) => {
      button.classList.toggle('btn-active', button.dataset.impactoDailyMode === state.dailyMode);
    });
    const captions = {
      daily: 'Registros, avaliações e itens tratados por dia.',
      monthly: 'Registros, avaliações e itens tratados por mês.',
      yearly: 'Registros, avaliações e itens tratados por ano.',
    };
    if (els.dailyCaption) els.dailyCaption.textContent = captions[state.dailyMode] || captions.daily;
  }

  function renderDailyChart(items) {
    updateDailyModeButtons();
    const mode = state.dailyMode || 'daily';
    const series = aggregateDailyItems(items, mode);
    replaceChart('daily', 'impacto-kpi-chart-daily', {
      type: 'line',
      data: {
        labels: series.map((item) => formatDailyBucket(item.date, mode)),
        datasets: [
          {
            label: 'Ocorrências',
            data: series.map((item) => item.total),
            borderColor: palette.sky,
            backgroundColor: 'rgba(14, 165, 233, .12)',
            fill: true,
            borderWidth: 2,
            pointRadius: series.length > 45 ? 0 : 2,
            tension: 0.28,
          },
          {
            label: 'Avaliados',
            data: series.map((item) => item.evaluated),
            borderColor: palette.violet,
            backgroundColor: palette.violet,
            borderWidth: 2,
            pointRadius: series.length > 45 ? 0 : 2,
            tension: 0.28,
          },
          {
            label: 'Tratados',
            data: series.map((item) => item.treated),
            borderColor: palette.green,
            backgroundColor: palette.green,
            borderWidth: 2,
            pointRadius: series.length > 45 ? 0 : 2,
            tension: 0.28,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: {
          x: {
            grid: { display: false },
            ticks: { autoSkip: true, maxTicksLimit: mode === 'daily' ? 12 : 18, maxRotation: 0, font: { size: 9 } },
          },
          y: {
            beginAtZero: true,
            grid: { color: 'rgba(148, 163, 184, .18)' },
            ticks: { precision: 0 },
          },
        },
        plugins: { legend: baseLegend('bottom') },
      },
    });
  }

  function renderCompactBar(key, canvasId, items, colors) {
    replaceChart(key, canvasId, {
      type: 'bar',
      data: {
        labels: items.map((item) => truncate(item.label, 14)),
        datasets: [{
          data: items.map((item) => item.total),
          backgroundColor: items.map((_item, index) => colors[index % colors.length]),
          borderRadius: 3,
          maxBarThickness: 22,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        indexAxis: 'y',
        scales: {
          x: { display: false, beginAtZero: true },
          y: { grid: { display: false }, ticks: { font: { size: 9, weight: '600' } } },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (context) => ` ${formatInteger(context.raw)} ocorrências`,
            },
          },
        },
      },
    });
  }

  function formatMonth(value) {
    const [year, month] = String(value || '').split('-');
    if (!year || !month) return String(value || '');
    const date = new Date(Number(year), Number(month) - 1, 1);
    return new Intl.DateTimeFormat('pt-BR', { month: 'short', year: '2-digit' })
      .format(date)
      .replace('.', '');
  }

  function movingAverage(values, windowSize = 7) {
    return values.map((_value, index) => {
      const start = Math.max(0, index - windowSize + 1);
      const sample = values.slice(start, index + 1);
      return Number((sample.reduce((sum, value) => sum + Number(value || 0), 0) / sample.length).toFixed(2));
    });
  }

  function renderOperational(operational, daily) {
    renderLineStopsChart(operational.line_stops || {});
    renderDailyStatusChart(operational.daily_status || {});
    renderOccurrenceTrendChart(daily || []);
    renderR100Chart(operational.r100 || []);
  }

  function renderLineStopsChart(payload) {
    setText('impacto-kpi-line-stop-total', formatInteger(payload.total));
    const colors = [palette.green, palette.sky, palette.amber, palette.violet, palette.red, palette.slate];
    replaceChart('lineStops', 'impacto-kpi-chart-line-stops', {
      type: 'bar',
      data: {
        labels: (payload.labels || []).map(formatMonth),
        datasets: (payload.datasets || []).map((dataset, index) => ({
          label: dataset.label,
          data: dataset.values,
          backgroundColor: colors[index % colors.length],
          borderRadius: 2,
          maxBarThickness: 34,
          hideValueLabels: true,
        })),
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', axis: 'x', intersect: true },
        scales: {
          x: {
            stacked: true,
            grid: { display: false },
            ticks: { maxRotation: 45, minRotation: 0, font: { size: 9 } },
          },
          y: {
            stacked: true,
            beginAtZero: true,
            grid: { color: 'rgba(148, 163, 184, .18)' },
            ticks: { precision: 0 },
          },
        },
        plugins: {
          legend: baseLegend('bottom'),
          tooltip: stackedTooltip(payload.labels || [], 'x'),
        },
      },
    });
  }

  function renderDailyStatusChart(payload) {
    replaceChart('dailyStatus', 'impacto-kpi-chart-daily-status', {
      type: 'bar',
      data: {
        labels: (payload.labels || []).map((value) => formatDate(value).slice(0, 5)),
        datasets: (payload.datasets || [])
          .filter((dataset) => (dataset.values || []).some((value) => Number(value) > 0))
          .map((dataset) => ({
            label: dataset.label,
            data: dataset.values,
            backgroundColor: statusColor(dataset.label),
            borderRadius: 2,
            maxBarThickness: 28,
            hideValueLabels: true,
          })),
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', axis: 'x', intersect: true },
        scales: {
          x: {
            stacked: true,
            grid: { display: false },
            ticks: { font: { size: 9 } },
          },
          y: {
            stacked: true,
            beginAtZero: true,
            grid: { color: 'rgba(148, 163, 184, .18)' },
            ticks: { precision: 0 },
          },
        },
        plugins: {
          legend: baseLegend('bottom'),
          tooltip: stackedTooltip(
            (payload.labels || []).map((value) => formatDate(value)),
            'x',
          ),
        },
      },
    });
  }

  function renderOccurrenceTrendChart(items) {
    const totals = items.map((item) => Number(item.total || 0));
    replaceChart('occurrenceTrend', 'impacto-kpi-chart-occurrence-trend', {
      type: 'line',
      data: {
        labels: items.map((item) => formatDate(item.date)),
        datasets: [
          {
            label: 'Ocorrências',
            data: totals,
            borderColor: palette.sky,
            backgroundColor: palette.sky,
            borderWidth: 1.5,
            pointRadius: items.length > 40 ? 0 : 2,
            tension: 0.18,
          },
          {
            label: 'Média móvel',
            data: movingAverage(totals),
            borderColor: palette.red,
            backgroundColor: palette.red,
            borderDash: [5, 4],
            borderWidth: 1.5,
            pointRadius: 0,
            tension: 0.3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: {
          x: {
            grid: { display: false },
            ticks: { autoSkip: true, maxTicksLimit: 8, maxRotation: 0, font: { size: 8 } },
          },
          y: {
            beginAtZero: true,
            grid: { color: 'rgba(148, 163, 184, .15)' },
            ticks: { precision: 0, font: { size: 8 } },
          },
        },
        plugins: {
          legend: { display: false },
          tooltip: { mode: 'index', intersect: false },
        },
      },
    });
  }

  function renderR100Chart(items) {
    replaceChart('r100', 'impacto-kpi-chart-r100', {
      type: 'line',
      data: {
        labels: items.map((item) => formatMonth(item.month)),
        datasets: [{
          label: 'R/100',
          data: items.map((item) => item.rate),
          borderColor: palette.blue,
          backgroundColor: 'rgba(37, 99, 235, .12)',
          fill: true,
          borderWidth: 1.8,
          pointRadius: items.length > 24 ? 0 : 2.5,
          tension: 0.25,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: {
          x: {
            grid: { display: false },
            ticks: { autoSkip: true, maxTicksLimit: 8, maxRotation: 0, font: { size: 8 } },
          },
          y: {
            beginAtZero: true,
            grid: { color: 'rgba(148, 163, 184, .15)' },
            ticks: { font: { size: 8 } },
          },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label(context) {
                const item = items[context.dataIndex] || {};
                return [
                  ` R/100: ${formatPercent(context.raw)}`,
                  ` Ocorrências: ${formatInteger(item.occurrences)}`,
                  ` Veículos: ${formatInteger(item.vehicles)}`,
                ];
              },
            },
          },
        },
      },
    });
  }

  function renderTable(items, total) {
    if (els.tableCount) {
      els.tableCount.textContent = `${formatInteger(total)} registro(s) · ${formatInteger(items.length)} exibido(s)`;
    }
    if (!els.tableBody) return;
    if (!items.length) {
      els.tableBody.innerHTML = `
        <tr>
          <td colspan="10" class="py-12 text-center text-sm text-base-content/55">
            Nenhuma ocorrência encontrada para os filtros aplicados.
          </td>
        </tr>
      `;
      return;
    }
    els.tableBody.innerHTML = items.map((item) => `
      <tr class="border-b border-base-300/70">
        <td class="whitespace-nowrap font-mono text-xs">${escapeHtml(item.date)}</td>
        <td><span class="badge badge-outline badge-sm">${escapeHtml(item.origin)}</span></td>
        <td><span class="badge badge-sm ${shiftClass(item.shift)} whitespace-nowrap">${escapeHtml(item.shift)}</span></td>
        <td class="min-w-28 text-xs font-semibold">${escapeHtml(item.version)}</td>
        <td class="text-xs">${escapeHtml(item.barrier)}</td>
        <td class="min-w-64">
          <span class="block text-xs font-semibold">${escapeHtml(item.part)}</span>
          <span class="mt-0.5 block text-xs text-base-content/60">${escapeHtml(item.problem)}</span>
        </td>
        <td class="text-xs font-bold">${escapeHtml(item.criticality)}</td>
        <td>
          <span class="inline-flex whitespace-nowrap rounded-md border px-2 py-1 text-[0.68rem] font-bold ${statusClass(item.status)}">
            ${escapeHtml(item.status)}
          </span>
        </td>
        <td class="whitespace-nowrap font-mono text-xs">${escapeHtml(item.bqr)}</td>
        <td class="text-xs">${escapeHtml(item.bp)}</td>
      </tr>
    `).join('');
  }

  function clearFilters() {
    [
      els.dateStart, els.dateEnd, els.origin, els.version, els.barrier,
      els.status, els.criticality, els.search,
    ].forEach((control) => {
      if (control) control.value = '';
    });
    updateFilterMeta();
    loadData();
  }

  els.filterToggle?.addEventListener('click', toggleFilters);
  els.barrierPrev?.addEventListener('click', () => moveBarrierSlide(-1));
  els.barrierNext?.addEventListener('click', () => moveBarrierSlide(1));
  els.dailyModeButtons.forEach((button) => {
    button.addEventListener('click', () => {
      const mode = button.dataset.impactoDailyMode || 'daily';
      if (state.dailyMode === mode) return;
      state.dailyMode = mode;
      renderDailyChart(state.payload?.daily || []);
    });
  });
  els.apply?.addEventListener('click', loadData);
  els.clear?.addEventListener('click', clearFilters);
  els.refresh?.addEventListener('click', loadData);
  els.search?.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      loadData();
    }
  });
  [
    els.dateStart, els.dateEnd, els.origin, els.version, els.barrier,
    els.status, els.criticality, els.search,
  ].forEach((control) => {
    control?.addEventListener('change', updateFilterMeta);
    control?.addEventListener('input', updateFilterMeta);
  });
  document.addEventListener('qapp:themechange', () => {
    if (state.payload) render(state.payload);
  });

  loadData();
});
