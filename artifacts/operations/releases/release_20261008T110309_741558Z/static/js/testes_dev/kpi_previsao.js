document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('forecast-kpi');
  if (!root) return;

  const apiUrl = root.dataset.apiUrl || '';
  const loading = document.getElementById('forecast-loading');
  const errorState = document.getElementById('forecast-error');
  const errorMessage = document.getElementById('forecast-error-message');
  const dashboard = document.getElementById('forecast-dashboard');
  const refreshButton = document.getElementById('forecast-refresh');
  const horizonButtons = Array.from(document.querySelectorAll('[data-horizon]'));
  const sourceList = document.getElementById('forecast-source-list');
  const riskDistribution = document.getElementById('forecast-risk-distribution');
  const riskList = document.getElementById('forecast-risk-list');
  const riskSummary = document.getElementById('forecast-risk-summary');
  const riskSearch = document.getElementById('forecast-risk-search');
  const riskFilter = document.getElementById('forecast-risk-filter');
  const canvas = document.getElementById('forecast-timeline-chart');
  const chartTooltip = document.getElementById('forecast-chart-tooltip');

  const state = {
    data: null,
    horizon: 1,
    riskFilter: 'all',
    query: '',
    loading: false,
    chartPoints: [],
  };

  const sourceIcons = {
    replacement: 'bi-box-seam',
    improvement: 'bi-lightbulb',
    sqe: 'bi-clipboard2-pulse',
    impact: 'bi-buildings',
    stops: 'bi-stopwatch',
  };

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatNumber(value, digits = 0) {
    const number = Number(value);
    return Number.isFinite(number)
      ? number.toLocaleString('pt-BR', {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      })
      : '0';
  }

  function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = value;
  }

  function sourceByKey(key) {
    return (state.data?.sources || []).find((source) => source.key === key) || {};
  }

  function sourceValue(source) {
    return state.horizon === 3 ? Number(source.quarter || 0) : Number(source.next_month || 0);
  }

  function falloutChartPalette() {
    return window.QAPPChartTheme?.isFallout() ? window.QAPPChartTheme.palette : null;
  }

  function themedColor(label, index, fallback) {
    if (!falloutChartPalette()) return fallback;
    return window.QAPPChartTheme.semanticColor(label, index);
  }

  function comparisonDelta(value, source) {
    const baseline = Number(source.previous_month || 0) * state.horizon;
    return Math.round((value - baseline) / Math.max(baseline, 1) * 100);
  }

  function deltaLabel(value) {
    const number = Number(value) || 0;
    if (number > 999) return '>999%';
    if (number < -999) return '<-999%';
    return `${number > 0 ? '+' : ''}${formatNumber(number)}%`;
  }

  function setLoading(isLoading) {
    state.loading = isLoading;
    if (loading) loading.hidden = !isLoading;
    if (dashboard && isLoading) dashboard.hidden = true;
    if (errorState && isLoading) errorState.hidden = true;
    if (refreshButton) {
      refreshButton.disabled = isLoading;
      refreshButton.classList.toggle('is-loading', isLoading);
    }
  }

  function renderSummary() {
    const data = state.data;
    if (!data) return;
    const summary = data.summary || {};
    const replacement = sourceByKey('replacement');
    const improvement = sourceByKey('improvement');
    const impact = sourceByKey('impact');
    const stops = sourceByKey('stops');
    const total = state.horizon === 3 ? summary.forecast_quarter : summary.forecast_next;
    const baseline = Number(summary.previous_complete || 0) * state.horizon;
    const totalDelta = Math.round((Number(total || 0) - baseline) / Math.max(baseline, 1) * 100);
    const replacementQuantity = state.horizon === 3
      ? summary.replacement_quantity_quarter
      : summary.replacement_quantity_next;
    const stopHours = state.horizon === 3 ? summary.stop_hours_quarter : summary.stop_hours_next;

    setText('forecast-total', formatNumber(total));
    setText('forecast-period-label', state.horizon === 3 ? 'Próximos 3 meses' : data.next_month_label);
    setText(
      'forecast-replacement-quantity',
      formatNumber(replacementQuantity),
    );
    setText('forecast-replacement-bqrs', `${formatNumber(sourceValue(replacement))} BQRs`);
    setText('forecast-improvements', formatNumber(sourceValue(improvement)));
    setText('forecast-impacts', formatNumber(sourceValue(impact)));
    setText('forecast-stops', formatNumber(sourceValue(stops)));
    setText('forecast-stop-hours', `${formatNumber(stopHours, 1)} h previstas`);
    setText('forecast-high-risk', formatNumber(summary.high_risk_parts));
    setText('forecast-confidence', `${formatNumber(summary.confidence)}%`);
    setText('forecast-history', `${formatNumber(data.quality?.history_months)} meses analisados`);
    setText('forecast-quality', `${formatNumber(summary.quality_pct)}%`);
    setText('forecast-monitored-parts', `${formatNumber(summary.monitored_parts)} PNs monitorados`);

    const delta = document.getElementById('forecast-total-delta');
    if (delta) {
      delta.textContent = deltaLabel(totalDelta);
      delta.classList.toggle('is-up', totalDelta > 0);
      delta.classList.toggle('is-down', totalDelta < 0);
      delta.title = 'Comparação com o último mês completo no mesmo horizonte';
    }
  }

  function renderSources() {
    if (!sourceList || !state.data) return;
    const sources = state.data.sources || [];
    const maximum = Math.max(1, ...sources.map(sourceValue));
    sourceList.innerHTML = sources.map((source, index) => {
      const value = sourceValue(source);
      const delta = comparisonDelta(value, source);
      const width = Math.max(2, value / maximum * 100);
      const sourceColor = themedColor(source.label, index, source.color);
      return `
        <div class="forecast-source">
          <div>
            <div class="forecast-source__identity">
              <i style="background:${escapeHtml(sourceColor)}"></i>
              <strong title="${escapeHtml(source.description)}">${escapeHtml(source.label)}</strong>
            </div>
            <b>${formatNumber(value)}</b>
          </div>
          <span class="forecast-source__bar">
            <i style="width:${width}%;background:${escapeHtml(sourceColor)}"></i>
          </span>
          <div class="forecast-source__meta">
            <span>Base: ${formatNumber(Number(source.previous_month || 0) * state.horizon)}</span>
            <b class="${delta > 0 ? 'is-up' : delta < 0 ? 'is-down' : ''}">
              ${deltaLabel(delta)}
            </b>
          </div>
        </div>
      `;
    }).join('');
  }

  function riskClass(level) {
    if (level === 'Crítico') return 'is-critical';
    if (level === 'Alto') return 'is-high';
    if (level === 'Moderado') return 'is-moderate';
    return 'is-low';
  }

  function renderRiskDistribution() {
    if (!riskDistribution || !state.data) return;
    const colors = {
      Crítico: '#d84b57',
      Alto: '#e29214',
      Moderado: '#2780d9',
      Baixo: '#0b9870',
    };
    if (falloutChartPalette()) {
      Object.keys(colors).forEach((level, index) => {
        colors[level] = themedColor(level, index, colors[level]);
      });
    }
    const distribution = state.data.risk?.distribution || {};
    riskDistribution.innerHTML = Object.entries(colors).map(([level, color]) => `
      <div>
        <span><i style="background:${color}"></i>${level}</span>
        <strong>${formatNumber(distribution[level])}</strong>
      </div>
    `).join('');
  }

  function renderRisks() {
    if (!riskList || !state.data) return;
    const normalizedQuery = state.query.trim().toLocaleUpperCase('pt-BR');
    const allItems = state.data.risk?.items || [];
    const matchingItems = allItems.filter((item) => {
      const matchesRisk = state.riskFilter === 'all' || item.risk_level === state.riskFilter;
      const haystack = `${item.part_number} ${item.part_name} ${item.brand}`.toLocaleUpperCase('pt-BR');
      return matchesRisk && (!normalizedQuery || haystack.includes(normalizedQuery));
    });
    const items = matchingItems.slice(0, 24);
    if (riskSummary) {
      riskSummary.textContent = `Exibindo ${formatNumber(items.length)} de ${formatNumber(matchingItems.length)} PNs na classificação atual.`;
    }
    if (!items.length) {
      riskList.innerHTML = '<div class="forecast-risk-empty">Nenhum Part Number encontrado para estes filtros.</div>';
      return;
    }
    riskList.innerHTML = items.map((item) => {
      const forecast = state.horizon === 3 ? item.forecast_quarter : item.forecast_next;
      const trend = Number(item.trend_pct || 0);
      return `
        <div class="forecast-risk-row">
          <div class="forecast-risk-row__part">
            <strong title="${escapeHtml(item.part_number)}">${escapeHtml(item.part_number)}</strong>
            <span title="${escapeHtml(item.part_name || '')}">
              ${escapeHtml(item.part_name || 'Part Name não informado')}
            </span>
          </div>
          <span data-label="Risco">
            <b class="forecast-risk-badge ${riskClass(item.risk_level)}">
              ${formatNumber(item.risk_score)} · ${escapeHtml(item.risk_level)}
            </b>
          </span>
          <div class="forecast-risk-probability" data-label="Probabilidade">
            <i><b style="width:${Math.max(0, Math.min(100, item.probability))}%"></b></i>
            <strong>${formatNumber(item.probability)}%</strong>
          </div>
          <span data-label="Previsão">
            <strong>${formatNumber(forecast)}</strong> ocorrência(s)
          </span>
          <span
            data-label="Tendência"
            class="forecast-trend ${trend > 0 ? 'is-up' : trend < 0 ? 'is-down' : ''}"
          >
            ${deltaLabel(trend)}
          </span>
          <span data-label="Principal sinal">${escapeHtml(item.primary_source || '-')}</span>
          <span data-label="Última ocorrência">${escapeHtml(item.last_occurrence || '-')}</span>
        </div>
      `;
    }).join('');
  }

  function drawTimelineChart() {
    if (!canvas || !state.data) return;
    const timeline = state.data.timeline || {};
    const labels = timeline.labels || [];
    const actual = timeline.actual || [];
    const forecast = timeline.forecast || [];
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height || !labels.length) return;
    const ratio = Math.max(1, window.devicePixelRatio || 1);
    canvas.width = Math.round(rect.width * ratio);
    canvas.height = Math.round(rect.height * ratio);
    const context = canvas.getContext('2d');
    context.setTransform(ratio, 0, 0, ratio, 0, 0);

    const width = rect.width;
    const height = rect.height;
    const padding = { left: 52, right: 18, top: 22, bottom: 40 };
    const chartWidth = width - padding.left - padding.right;
    const chartHeight = height - padding.top - padding.bottom;
    const isChartValue = (value) => value != null && Number.isFinite(Number(value));
    const values = [...actual, ...forecast].filter(isChartValue);
    const rawMaximum = Math.max(10, ...values.map(Number));
    const step = rawMaximum > 1000 ? 250 : rawMaximum > 500 ? 100 : rawMaximum > 200 ? 50 : 20;
    const maximum = Math.ceil(rawMaximum / step) * step;
    const xFor = (index) => padding.left + (chartWidth * index / Math.max(1, labels.length - 1));
    const yFor = (value) => padding.top + chartHeight - (Number(value || 0) / maximum * chartHeight);
    const falloutPalette = falloutChartPalette();
    const chartColors = falloutPalette ? {
      forecastArea: 'rgba(117, 240, 138, .055)',
      grid: falloutPalette.grid,
      text: falloutPalette.muted,
      point: falloutPalette.panel,
      actual: falloutPalette.series[0],
      forecast: falloutPalette.series[2],
    } : {
      forecastArea: '#f6f3ff', grid: '#e3e7ec', text: '#7d8999', point: '#fff',
      actual: '#2780d9', forecast: '#6246d8',
    };

    context.clearRect(0, 0, width, height);
    const forecastStart = xFor(Math.max(0, labels.length - 4)) - (chartWidth / Math.max(1, labels.length - 1) / 2);
    context.fillStyle = chartColors.forecastArea;
    context.fillRect(forecastStart, padding.top, width - padding.right - forecastStart, chartHeight);

    context.font = '11px sans-serif';
    context.textBaseline = 'middle';
    for (let index = 0; index <= 4; index += 1) {
      const value = maximum / 4 * index;
      const y = yFor(value);
      context.strokeStyle = chartColors.grid;
      context.lineWidth = 1;
      context.beginPath();
      context.moveTo(padding.left, y);
      context.lineTo(width - padding.right, y);
      context.stroke();
      context.fillStyle = chartColors.text;
      context.textAlign = 'right';
      context.fillText(formatNumber(value), padding.left - 7, y);
    }

    labels.forEach((label, index) => {
      context.fillStyle = chartColors.text;
      context.textAlign = 'center';
      context.textBaseline = 'top';
      context.fillText(label, xFor(index), height - padding.bottom + 10);
    });

    function drawSeries(series, color, dashed) {
      context.strokeStyle = color;
      context.lineWidth = 2.2;
      context.setLineDash(dashed ? [6, 5] : []);
      context.beginPath();
      let started = false;
      series.forEach((value, index) => {
        if (!isChartValue(value)) return;
        const x = xFor(index);
        const y = yFor(value);
        if (!started) {
          context.moveTo(x, y);
          started = true;
        } else {
          context.lineTo(x, y);
        }
      });
      context.stroke();
      context.setLineDash([]);
      series.forEach((value, index) => {
        if (!isChartValue(value)) return;
        const x = xFor(index);
        const y = yFor(value);
        context.fillStyle = chartColors.point;
        context.strokeStyle = color;
        context.lineWidth = 2;
        context.beginPath();
        context.arc(x, y, 3.4, 0, Math.PI * 2);
        context.fill();
        context.stroke();
      });
    }

    drawSeries(actual, chartColors.actual, false);
    drawSeries(forecast, chartColors.forecast, true);
    state.chartPoints = labels.map((label, index) => ({
      x: xFor(index),
      label,
      actual: isChartValue(actual[index]) ? Number(actual[index]) : null,
      forecast: isChartValue(forecast[index]) ? Number(forecast[index]) : null,
    }));
  }

  function renderMethod() {
    if (!state.data) return;
    const aggregate = state.data.weibull?.aggregate || {};
    setText('forecast-method-title', state.data.methodology?.title || 'Modelo estatístico');
    setText('forecast-method-description', state.data.methodology?.description || '');
    setText('forecast-weibull-beta', formatNumber(aggregate.beta, 2));
    setText('forecast-weibull-eta', formatNumber(aggregate.eta, 2));
    setText('forecast-weibull-fit', `${formatNumber(aggregate.fit_pct)}%`);
    setText('forecast-weibull-trend', aggregate.trend || '-');
  }

  function renderDashboard(data) {
    state.data = data;
    setText('forecast-reference', data.reference_date || '-');
    setText('forecast-generated-at', `${data.generated_at || '-'} · ${formatNumber(data.elapsed_ms)} ms`);
    renderSummary();
    renderSources();
    renderRiskDistribution();
    renderRisks();
    renderMethod();
    if (dashboard) dashboard.hidden = false;
    requestAnimationFrame(drawTimelineChart);
  }

  async function loadForecast() {
    if (!apiUrl || state.loading) return;
    setLoading(true);
    try {
      const response = await fetch(apiUrl, {
        credentials: 'same-origin',
        headers: { Accept: 'application/json' },
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok || !data.ok) throw new Error(data.error || 'Falha ao calcular a previsão.');
      renderDashboard(data);
    } catch (error) {
      if (errorMessage) errorMessage.textContent = error.message || 'Falha ao calcular a previsão.';
      if (errorState) errorState.hidden = false;
    } finally {
      setLoading(false);
      if (state.data && dashboard) dashboard.hidden = false;
    }
  }

  horizonButtons.forEach((button) => {
    button.addEventListener('click', () => {
      state.horizon = Number(button.dataset.horizon) === 3 ? 3 : 1;
      horizonButtons.forEach((item) => item.classList.toggle('is-active', item === button));
      renderSummary();
      renderSources();
      renderRisks();
    });
  });
  riskSearch?.addEventListener('input', () => {
    state.query = riskSearch.value || '';
    renderRisks();
  });
  riskFilter?.addEventListener('change', () => {
    state.riskFilter = riskFilter.value || 'all';
    renderRisks();
  });
  refreshButton?.addEventListener('click', loadForecast);
  document.addEventListener('qapp:themechange', () => {
    if (!state.data) return;
    renderSources();
    renderRiskDistribution();
    requestAnimationFrame(drawTimelineChart);
  });

  canvas?.addEventListener('mousemove', (event) => {
    if (!chartTooltip || !state.chartPoints.length) return;
    const bounds = canvas.getBoundingClientRect();
    const mouseX = event.clientX - bounds.left;
    const point = state.chartPoints.reduce(
      (nearest, candidate) => (
        Math.abs(candidate.x - mouseX) < Math.abs(nearest.x - mouseX) ? candidate : nearest
      ),
      state.chartPoints[0],
    );
    if (Math.abs(point.x - mouseX) > 35) {
      chartTooltip.hidden = true;
      return;
    }
    chartTooltip.innerHTML = `
      <strong>${escapeHtml(point.label)}</strong><br>
      ${point.actual != null ? `Observado: ${formatNumber(point.actual)}<br>` : ''}
      ${point.forecast != null ? `Previsto: ${formatNumber(point.forecast)}` : ''}
    `;
    chartTooltip.hidden = false;
    const left = Math.min(bounds.width - 150, Math.max(8, point.x - 60));
    chartTooltip.style.left = `${left}px`;
    chartTooltip.style.top = '18px';
  });
  canvas?.addEventListener('mouseleave', () => {
    if (chartTooltip) chartTooltip.hidden = true;
  });

  if ('ResizeObserver' in window && canvas) {
    const observer = new ResizeObserver(() => drawTimelineChart());
    observer.observe(canvas);
  } else {
    window.addEventListener('resize', drawTimelineChart);
  }

  loadForecast();
});
