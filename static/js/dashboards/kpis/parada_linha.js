document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('parada-kpi-root');
  if (!root) return;

  const state = {
    charts: {},
    optionsReady: false,
    payload: null,
    trendMode: 'monthly',
  };

  const els = {
    filterToggle: document.getElementById('parada-kpi-filter-toggle'),
    filterPanel: document.getElementById('parada-kpi-filter-panel'),
    filterCount: document.getElementById('parada-kpi-filter-count'),
    periodLabel: document.getElementById('parada-kpi-period-label'),
    dateStart: document.getElementById('parada-kpi-date-start'),
    dateEnd: document.getElementById('parada-kpi-date-end'),
    type: document.getElementById('parada-kpi-type'),
    shift: document.getElementById('parada-kpi-shift'),
    line: document.getElementById('parada-kpi-line'),
    station: document.getElementById('parada-kpi-station'),
    status: document.getElementById('parada-kpi-status'),
    improvementStatus: document.getElementById('parada-kpi-improvement-status'),
    category: document.getElementById('parada-kpi-category'),
    model: document.getElementById('parada-kpi-model'),
    bp: document.getElementById('parada-kpi-bp'),
    search: document.getElementById('parada-kpi-search'),
    apply: document.getElementById('parada-kpi-apply'),
    clear: document.getElementById('parada-kpi-clear'),
    refresh: document.getElementById('parada-kpi-refresh'),
    loading: document.getElementById('parada-kpi-loading'),
    error: document.getElementById('parada-kpi-error'),
    errorText: document.getElementById('parada-kpi-error-text'),
    tableBody: document.getElementById('parada-kpi-table-body'),
    tableCount: document.getElementById('parada-kpi-table-count'),
    trendCaption: document.getElementById('parada-kpi-trend-caption'),
    trendModeButtons: Array.from(document.querySelectorAll('[data-parada-trend-mode]')),
  };

  const palette = {
    blue: '#2563eb',
    cyan: '#0891b2',
    teal: '#0f9f8f',
    green: '#22c55e',
    amber: '#f59e0b',
    amberLight: '#fde68a',
    orange: '#f97316',
    red: '#ef4444',
    violet: '#8b5cf6',
    grayLight: '#d1d5db',
    grayDark: '#4b5563',
    slate: '#94a3b8',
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
    id: 'paradaCenterText',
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
    id: 'paradaValueLabels',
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
            if (!total || raw / total < 0.035) return;
            ctx.fillStyle = chartInk('on-fill');
            ctx.fillText(formatInteger(raw), position.x, position.y);
            return;
          }
          if (chart.options?.indexAxis === 'y') {
            const nearEdge = element.x > chart.chartArea.right - 42;
            ctx.textAlign = nearEdge ? 'right' : 'left';
            ctx.fillText(formatNumber(raw), element.x + (nearEdge ? -6 : 6), element.y);
            ctx.textAlign = 'center';
            return;
          }
          ctx.fillStyle = chartInk('text');
          ctx.fillText(formatNumber(raw), element.x, element.y - 9);
        });
      });
      ctx.restore();
    },
  };

  if (window.Chart) {
    Chart.register(centerTextPlugin, valueLabelsPlugin);
  }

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

  function formatNumber(value) {
    return new Intl.NumberFormat('pt-BR', {
      minimumFractionDigits: 0,
      maximumFractionDigits: 2,
    }).format(Number(value || 0));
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

  function formatTableDate(value) {
    return String(value || '-').replace(/\s+00:00:00$/, '');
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
    if (token === 'sem tratativa') return palette.red;
    if (token === 'enviado') return palette.amberLight;
    if (token === 'nao avaliado') return palette.orange;
    return palette.orange;
  }

  function groupColor(value) {
    const token = normalize(value);
    if (token === 'tratado') return palette.green;
    if (token === 'improcedente') return palette.grayDark;
    return palette.red;
  }

  function statusClass(value) {
    const token = normalize(value);
    if (token === 'concluido') return 'border-emerald-300 bg-emerald-100 text-emerald-800';
    if (token === 'validacao bp') return 'border-blue-300 bg-blue-100 text-blue-800';
    if (token === 'problema processo') return 'border-gray-300 bg-gray-100 text-gray-700';
    if (token === 'improcedente') return 'border-gray-500 bg-gray-700 text-white';
    if (token === 'sem tratativa') return 'border-red-300 bg-red-100 text-red-800';
    if (token === 'enviado') return 'border-yellow-200 bg-yellow-100 text-yellow-800';
    if (token === 'nao avaliado') return 'border-orange-300 bg-orange-100 text-orange-800';
    return 'border-orange-300 bg-orange-100 text-orange-800';
  }

  function shiftClass(value) {
    const token = normalize(value);
    if (token.startsWith('1')) return 'badge-success';
    if (token.startsWith('2')) return 'badge-info';
    if (token.startsWith('3')) return 'badge-error';
    return 'badge-ghost';
  }

  function shiftColor(value) {
    const token = normalize(value);
    if (token.startsWith('1')) return palette.green;
    if (token.startsWith('2')) return palette.blue;
    if (token.startsWith('3')) return palette.red;
    return palette.slate;
  }

  function statusRowClass(value) {
    const token = normalize(value);
    if (token === 'concluido') return 'border-l-4 border-l-emerald-500 bg-emerald-50/50';
    if (token === 'validacao bp') return 'border-l-4 border-l-blue-500 bg-blue-50/50';
    if (token === 'sem tratativa') return 'border-l-4 border-l-red-500 bg-red-50/50';
    if (token === 'enviado') return 'border-l-4 border-l-yellow-400 bg-yellow-50/50';
    if (token === 'improcedente') return 'border-l-4 border-l-gray-500 bg-gray-50';
    if (token === 'problema processo') return 'border-l-4 border-l-gray-300 bg-gray-50/70';
    return 'border-l-4 border-l-orange-400 bg-orange-50/50';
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
      els.type?.value,
      els.shift?.value,
      els.line?.value,
      els.station?.value,
      els.status?.value,
      els.improvementStatus?.value,
      els.category?.value,
      els.model?.value,
      els.bp?.value,
      els.search?.value.trim(),
    ];
    const active = values.filter(Boolean).length;
    if (els.filterCount) {
      els.filterCount.textContent = String(active);
      els.filterCount.classList.toggle('hidden', active === 0);
    }
    if (els.periodLabel) {
      const start = els.dateStart?.value ? formatDate(els.dateStart.value) : '';
      const end = els.dateEnd?.value ? formatDate(els.dateEnd.value) : '';
      els.periodLabel.textContent = start || end ? `${start || 'Início'} até ${end || 'Hoje'}` : 'Todo o período';
    }
  }

  function fillSelect(select, values, emptyLabel) {
    if (!select) return;
    const current = select.value;
    select.innerHTML = `<option value="">${emptyLabel}</option>`;
    (values || []).forEach((value) => {
      const option = document.createElement('option');
      option.value = value;
      option.textContent = value;
      select.appendChild(option);
    });
    select.value = [...select.options].some((option) => option.value === current) ? current : '';
  }

  function hydrateOptions(options) {
    if (!options || state.optionsReady) return;
    fillSelect(els.type, options.tipos, 'Todos');
    fillSelect(els.shift, options.turnos, 'Todos');
    fillSelect(els.line, options.linhas, 'Todas');
    fillSelect(els.station, options.estacoes, 'Todas');
    fillSelect(els.status, options.status, 'Todos');
    fillSelect(els.improvementStatus, options.status_melhoria, 'Todas');
    fillSelect(els.category, options.categorias, 'Todas');
    fillSelect(els.model, options.modelos, 'Todos');
    fillSelect(els.bp, options.bps, 'Todos');
    state.optionsReady = true;
  }

  function buildParams() {
    const params = new URLSearchParams();
    const mapping = [
      ['date_start', els.dateStart?.value],
      ['date_end', els.dateEnd?.value],
      ['tipo', els.type?.value],
      ['turno', els.shift?.value],
      ['linha', els.line?.value],
      ['estacao', els.station?.value],
      ['status', els.status?.value],
      ['status_melhoria', els.improvementStatus?.value],
      ['categoria', els.category?.value],
      ['modelo', els.model?.value],
      ['bp', els.bp?.value],
      ['q', els.search?.value.trim()],
    ];
    mapping.forEach(([key, value]) => {
      if (value) params.set(key, value);
    });
    return params;
  }

  function chartBaseOptions(extra = {}) {
    return {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: 'bottom',
          labels: {
            boxWidth: 10,
            usePointStyle: true,
            font: { size: 10 },
          },
        },
        tooltip: {
          callbacks: {},
        },
      },
      ...extra,
    };
  }

  function renderChart(key, config) {
    if (!window.Chart) return;
    const canvas = document.getElementById(key);
    if (!canvas) return;
    if (state.charts[key]) state.charts[key].destroy();
    const themedConfig = window.QAPPChartTheme ? window.QAPPChartTheme.apply(config) : config;
    state.charts[key] = new Chart(canvas, themedConfig);
  }

  function renderSummary(summary) {
    setText('parada-kpi-total', formatInteger(summary.total));
    setText('parada-kpi-hours', summary.hours || '000:00:00');
    setText('parada-kpi-hours-meta', `${formatNumber((summary.seconds || 0) / 3600)} horas acumuladas`);
    setText('parada-kpi-average-time', summary.average_time || '000:00:00');
    setText('parada-kpi-longest-time', summary.longest_time || '000:00:00');
    setText('parada-kpi-longest-meta', `${summary.longest_line || '-'} · ${summary.longest_description || '-'}`);
    setText('parada-kpi-evaluated', `${formatPercent(summary.evaluated_rate)}%`);
    setText('parada-kpi-evaluated-meta', `${formatInteger(summary.evaluated)} de ${formatInteger(summary.total)} itens`);
    setText('parada-kpi-treated', `${formatPercent(summary.treated_rate)}%`);
    setText('parada-kpi-treated-meta', `${formatInteger(summary.treated)} de ${formatInteger(summary.total)} itens`);
    setText('parada-kpi-lines', formatInteger(summary.lines));
    setText('parada-kpi-linked-bqr', formatInteger(summary.linked_bqr));
    setText('parada-kpi-pending', formatInteger(summary.pending));
    setText('parada-kpi-pending-rate', `${formatPercent(summary.pending_rate)}%`);
    setText('parada-kpi-critical-line', summary.critical_line || '-');
    setText('parada-kpi-critical-line-time', `${summary.critical_line_time || '000:00:00'} acumuladas`);
    setText('parada-kpi-top-problem', summary.top_problem || '-');
    setText('parada-kpi-top-problem-meta', `${formatInteger(summary.top_problem_total)} ocorrências`);

    const longestMeta = document.getElementById('parada-kpi-longest-meta');
    if (longestMeta) longestMeta.title = `${summary.longest_line || '-'} · ${summary.longest_description || '-'}`;
    const topProblem = document.getElementById('parada-kpi-top-problem');
    if (topProblem) topProblem.title = summary.top_problem || '-';
  }

  function renderStatusChart(data, total) {
    const values = data || [];
    renderChart('parada-kpi-chart-status', {
      type: 'doughnut',
      data: {
        labels: values.map((item) => item.label),
        datasets: [{
          data: values.map((item) => item.total),
          backgroundColor: values.map((item) => statusColor(item.label)),
          borderColor: '#ffffff',
          borderWidth: 2,
        }],
      },
      options: chartBaseOptions({
        cutout: '62%',
        plugins: {
          ...chartBaseOptions().plugins,
          paradaCenterText: { text: formatInteger(total), caption: 'paradas' },
          paradaValueLabels: { enabled: true },
        },
      }),
    });
  }

  function renderHoursBar(canvasId, values, colorMode = 'default') {
    renderChart(canvasId, {
      type: 'bar',
      data: {
        labels: values.map((item) => truncate(item.label, 28)),
        datasets: [{
          label: 'Horas',
          data: values.map((item) => item.hours_decimal),
          seconds: values.map((item) => item.seconds),
          backgroundColor: values.map((item) => (
            colorMode === 'shift' ? shiftColor(item.label) : palette.teal
          )),
          borderRadius: 5,
        }],
      },
      options: chartBaseOptions({
        indexAxis: 'y',
        scales: {
          x: { beginAtZero: true, grid: { color: '#e5e7eb' } },
          y: { grid: { display: false }, ticks: { font: { size: 10 } } },
        },
        plugins: {
          ...chartBaseOptions().plugins,
          legend: { display: false },
          paradaValueLabels: { enabled: true },
          tooltip: {
            callbacks: {
              label(context) {
                const seconds = context.dataset.seconds?.[context.dataIndex] || 0;
                return `Tempo: ${secondsToHms(seconds)}`;
              },
            },
          },
        },
      }),
    });
  }

  function renderTrend() {
    const trend = state.payload?.charts?.trend?.[state.trendMode] || [];
    const captions = {
      daily: 'Ocorrências, itens tratados e horas por dia.',
      monthly: 'Ocorrências, itens tratados e horas por mês.',
      yearly: 'Ocorrências, itens tratados e horas por ano.',
    };
    if (els.trendCaption) els.trendCaption.textContent = captions[state.trendMode] || captions.daily;
    els.trendModeButtons.forEach((button) => {
      button.classList.toggle('btn-active', button.dataset.paradaTrendMode === state.trendMode);
    });
    renderChart('parada-kpi-chart-trend', {
      data: {
        labels: trend.map((item) => item.label),
        datasets: [
          {
            type: 'bar',
            label: 'Ocorrências',
            data: trend.map((item) => item.total),
            backgroundColor: palette.cyan,
            borderRadius: 4,
            yAxisID: 'y',
          },
          {
            type: 'line',
            label: 'Tratados',
            data: trend.map((item) => item.tratados),
            borderColor: palette.green,
            backgroundColor: palette.green,
            tension: 0.3,
            yAxisID: 'y',
          },
          {
            type: 'line',
            label: 'Horas',
            data: trend.map((item) => item.hours_decimal),
            seconds: trend.map((item) => item.seconds),
            borderColor: palette.amber,
            backgroundColor: palette.amber,
            tension: 0.3,
            yAxisID: 'y1',
          },
        ],
      },
      options: chartBaseOptions({
        scales: {
          x: { grid: { display: false }, ticks: { maxRotation: 45, minRotation: 0, font: { size: 10 } } },
          y: { beginAtZero: true, position: 'left', grid: { color: '#e5e7eb' } },
          y1: { beginAtZero: true, position: 'right', grid: { drawOnChartArea: false } },
        },
        plugins: {
          ...chartBaseOptions().plugins,
          tooltip: {
            callbacks: {
              label(context) {
                if (context.dataset.label === 'Horas') {
                  const seconds = context.dataset.seconds?.[context.dataIndex] || 0;
                  return `Horas: ${secondsToHms(seconds)}`;
                }
                return `${context.dataset.label}: ${formatInteger(context.raw)}`;
              },
            },
          },
        },
      }),
    });
  }

  function renderPareto(values) {
    const groups = ['Tratado', 'Não tratado', 'Improcedente'];
    renderChart('parada-kpi-chart-pareto', {
      data: {
        labels: values.map((item) => truncate(item.label, 18)),
        datasets: [
          ...groups.map((group) => ({
            type: 'bar',
            label: group,
            data: values.map((item) => item.groups?.[group] || 0),
            backgroundColor: groupColor(group),
            borderRadius: 4,
            stack: 'status',
            yAxisID: 'y',
          })),
          {
            type: 'line',
            label: '% acumulado',
            data: values.map((item) => item.cumulative),
            borderColor: palette.red,
            backgroundColor: palette.red,
            tension: 0.25,
            yAxisID: 'y1',
          },
        ],
      },
      options: chartBaseOptions({
        scales: {
          x: { stacked: true, grid: { display: false }, ticks: { maxRotation: 45, minRotation: 25, font: { size: 10 } } },
          y: { stacked: true, beginAtZero: true, grid: { color: '#e5e7eb' } },
          y1: {
            beginAtZero: true,
            max: 100,
            position: 'right',
            grid: { drawOnChartArea: false },
            ticks: { callback: (value) => `${value}%` },
          },
        },
      }),
    });
  }

  function renderStatusByLine(payload) {
    const labels = payload?.labels || [];
    const datasets = (payload?.datasets || [])
      .filter((dataset) => (dataset.values || []).some((value) => Number(value || 0) > 0))
      .map((dataset) => ({
        label: dataset.label,
        data: dataset.values,
        backgroundColor: statusColor(dataset.label),
        borderRadius: 4,
      }));
    renderChart('parada-kpi-chart-status-line', {
      type: 'bar',
      data: { labels: labels.map((label) => truncate(label, 22)), datasets },
      options: chartBaseOptions({
        indexAxis: 'y',
        scales: {
          x: { stacked: true, beginAtZero: true, grid: { color: '#e5e7eb' } },
          y: { stacked: true, grid: { display: false }, ticks: { font: { size: 10 } } },
        },
      }),
    });
  }

  function secondsToHms(totalSeconds) {
    let seconds = Math.max(0, Number(totalSeconds || 0));
    const hours = Math.floor(seconds / 3600);
    seconds -= hours * 3600;
    const minutes = Math.floor(seconds / 60);
    seconds -= minutes * 60;
    return `${String(hours).padStart(3, '0')}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
  }

  function renderTable(rows, total) {
    const values = rows || [];
    if (els.tableCount) {
      els.tableCount.textContent = values.length < Number(total || 0)
        ? `${formatInteger(values.length)} de ${formatInteger(total)} registros`
        : `${formatInteger(values.length)} registros`;
    }
    if (!els.tableBody) return;
    if (!values.length) {
      els.tableBody.innerHTML = '<tr><td colspan="12" class="py-8 text-center text-base-content/55">Nenhum item encontrado.</td></tr>';
      return;
    }
    els.tableBody.innerHTML = values.map((row) => `
      <tr class="${statusRowClass(row.status_melhoria)}">
        <td class="sticky left-0 z-10 whitespace-nowrap bg-inherit font-semibold">${escapeHtml(formatTableDate(row.date))}</td>
        <td class="whitespace-nowrap font-mono text-xs">${escapeHtml(row.horario || '-')}</td>
        <td><span class="badge badge-sm ${shiftClass(row.turno)}">${escapeHtml(row.turno || '-')}</span></td>
        <td class="font-semibold">${escapeHtml(row.linha || '-')}</td>
        <td>${escapeHtml(row.estacao || '-')}</td>
        <td class="whitespace-nowrap font-mono text-xs">${escapeHtml(row.tempo || '000:00:00')}</td>
        <td class="min-w-72">
          <div class="font-semibold">${escapeHtml(row.descricao || '-')}</div>
          <div class="mt-0.5 text-xs text-base-content/55">${escapeHtml(row.categoria || '-')} · ${escapeHtml(row.status || '-')} · ${escapeHtml(row.responsavel || '-')}</div>
        </td>
        <td>${escapeHtml(row.modelo || '-')}</td>
        <td>
          <div class="font-mono text-xs">${escapeHtml(row.part_number || '-')}</div>
          <div class="max-w-52 truncate text-xs text-base-content/55" title="${escapeHtml(row.part_name || '')}">${escapeHtml(row.part_name || '-')}</div>
        </td>
        <td><span class="badge badge-sm border ${statusClass(row.status_melhoria)}">${escapeHtml(row.status_melhoria || 'Não Avaliado')}</span></td>
        <td class="font-semibold">${escapeHtml(row.bqr || '-')}</td>
        <td>${escapeHtml(row.bp || '-')}</td>
      </tr>
    `).join('');
  }

  function renderPayload(payload) {
    state.payload = payload;
    hydrateOptions(payload.options);
    renderSummary(payload.summary || {});
    renderStatusChart(payload.charts?.statuses || [], payload.summary?.total || 0);
    renderHoursBar('parada-kpi-chart-line-hours', payload.charts?.line_hours || []);
    renderHoursBar('parada-kpi-chart-station-hours', payload.charts?.station_hours || []);
    renderHoursBar('parada-kpi-chart-shift-hours', payload.charts?.shift_hours || [], 'shift');
    renderHoursBar('parada-kpi-chart-part-hours', payload.charts?.part_hours || []);
    renderTrend();
    renderPareto(payload.charts?.pareto || []);
    renderStatusByLine(payload.charts?.status_by_line || {});
    renderTable(payload.details || [], payload.summary?.total || 0);
  }

  async function loadData() {
    updateFilterMeta();
    setLoading(true);
    if (els.error) els.error.classList.add('hidden');
    try {
      const params = buildParams();
      const url = `${root.dataset.dataUrl}${params.toString() ? `?${params}` : ''}`;
      const response = await fetch(url, { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || payload.success === false) {
        throw new Error(payload.message || 'Falha ao carregar relatório.');
      }
      renderPayload(payload);
    } catch (error) {
      if (els.errorText) els.errorText.textContent = error.message || 'Não foi possível carregar o relatório.';
      if (els.error) els.error.classList.remove('hidden');
    } finally {
      setLoading(false);
    }
  }

  els.filterToggle?.addEventListener('click', () => {
    const hidden = els.filterPanel?.classList.toggle('hidden');
    els.filterToggle.setAttribute('aria-expanded', String(!hidden));
  });
  els.apply?.addEventListener('click', loadData);
  els.refresh?.addEventListener('click', loadData);
  els.clear?.addEventListener('click', () => {
    [
      els.dateStart,
      els.dateEnd,
      els.type,
      els.shift,
      els.line,
      els.station,
      els.status,
      els.improvementStatus,
      els.category,
      els.model,
      els.bp,
      els.search,
    ].forEach((element) => {
      if (element) element.value = '';
    });
    loadData();
  });
  els.search?.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') loadData();
  });
  els.trendModeButtons.forEach((button) => {
    button.addEventListener('click', () => {
      state.trendMode = button.dataset.paradaTrendMode || 'daily';
      renderTrend();
    });
  });
  document.addEventListener('qapp:themechange', () => {
    if (state.payload) renderPayload(state.payload);
  });

  loadData();
});
