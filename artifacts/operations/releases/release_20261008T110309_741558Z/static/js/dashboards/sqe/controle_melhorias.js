(() => {
  const root = document.getElementById('melhorias-root');
  if (!root) return;

  const sections = Array.isArray(window.MELHORIA_DATA?.sections) ? window.MELHORIA_DATA.sections : [];
  const serverOverall = window.MELHORIA_DATA?.overall || {};
  const charts = {};
  const state = { scope: 'geral', slide: 0 };

  const statusSeries = [
    { key: 'pending', label: 'Para Enviar', color: '#f59e0b' },
    { key: 'sent', label: 'Enviado', color: '#2563eb' },
    { key: 'validation_bp', label: 'Valida\u00e7\u00e3o BP', color: '#7c3aed' },
    { key: 'completed', label: 'Conclu\u00eddo', color: '#16a34a' },
    { key: 'rejected', label: 'Improcedente', color: '#64748b' },
    { key: 'overdue', label: 'Atrasado', color: '#dc2626' },
  ];

  const carouselTitles = ['Resumo executivo', 'Desempenho por marca', 'Fila de atua\u00e7\u00e3o'];
  const scopeButtons = Array.from(root.querySelectorAll('[data-melhoria-scope]'));
  const slideButtons = Array.from(root.querySelectorAll('[data-carousel-index]'));
  const slides = Array.from(root.querySelectorAll('[data-melhoria-slide]'));
  const track = document.getElementById('melhorias-carousel-track');
  const viewport = document.getElementById('melhorias-carousel-viewport');

  const centerTextPlugin = {
    id: 'melhoriaCenterText',
    afterDraw(chart, _args, options) {
      if (!options?.display || !chart.chartArea) return;
      const { ctx, chartArea } = chart;
      const x = (chartArea.left + chartArea.right) / 2;
      const y = (chartArea.top + chartArea.bottom) / 2;
      ctx.save();
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillStyle = chartTextColor();
      ctx.font = '800 28px sans-serif';
      ctx.fillText(formatInteger(options.value), x, y - 8);
      ctx.fillStyle = chartMutedColor();
      ctx.font = '500 11px sans-serif';
      ctx.fillText('BQRs monitorados', x, y + 18);
      ctx.restore();
    },
  };

  const valueLabelsPlugin = {
    id: 'melhoriaValueLabels',
    afterDatasetsDraw(chart) {
      if (chart.config.type !== 'doughnut') return;
      const dataset = chart.data.datasets?.[0];
      const values = (dataset?.data || []).map(Number);
      const total = values.reduce((sum, value) => sum + value, 0);
      if (!total) return;

      const meta = chart.getDatasetMeta(0);
      const ctx = chart.ctx;
      ctx.save();
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.font = '700 11px sans-serif';
      meta.data.forEach((arc, index) => {
        const value = values[index] || 0;
        if (!value || value / total < 0.045) return;
        const point = arc.tooltipPosition();
        ctx.fillStyle = '#ffffff';
        ctx.fillText(formatInteger(value), point.x, point.y);
      });
      ctx.restore();
    },
  };

  scopeButtons.forEach((button) => button.addEventListener('click', () => applyScope(button.dataset.melhoriaScope)));
  slideButtons.forEach((button) => button.addEventListener('click', () => setSlide(Number(button.dataset.carouselIndex || 0))));
  document.getElementById('melhorias-carousel-prev')?.addEventListener('click', () => setSlide(state.slide - 1));
  document.getElementById('melhorias-carousel-next')?.addEventListener('click', () => setSlide(state.slide + 1));
  window.addEventListener('resize', () => window.requestAnimationFrame(syncCarouselHeight));
  document.addEventListener('qapp:themechange', () => applyScope(state.scope));

  function normalizeBrand(value) {
    return String(value || '').trim().toLowerCase();
  }

  function activeSections() {
    if (state.scope === 'chery' || state.scope === 'changan') {
      return sections.filter((section) => normalizeBrand(section.brand) === state.scope);
    }
    return sections.slice();
  }

  function percentage(numerator, denominator) {
    return denominator > 0 ? Number(((numerator / denominator) * 100).toFixed(1)) : 0;
  }

  function summarize(items) {
    const summary = {
      total_items: 0,
      total_qty: 0,
      total_pending: 0,
      total_sent: 0,
      total_validation_bp: 0,
      total_in_progress: 0,
      total_completed: 0,
      total_rejected: 0,
      total_overdue: 0,
      total_with_email: 0,
      total_with_response: 0,
    };

    items.forEach((section) => {
      const current = section.summary || {};
      summary.total_items += Number(current.total_items || 0);
      summary.total_qty += Number(current.total_qty || 0);
      summary.total_pending += Number(current.pending || 0);
      summary.total_sent += Number(current.sent || 0);
      summary.total_validation_bp += Number(current.validation_bp || 0);
      summary.total_in_progress += Number(current.in_progress || 0);
      summary.total_completed += Number(current.completed || 0);
      summary.total_rejected += Number(current.rejected || 0);
      summary.total_overdue += Number(current.overdue || 0);
      summary.total_with_email += Number(current.with_email || 0);
      summary.total_with_response += Number(current.with_response || 0);
    });

    summary.total_treated = summary.total_completed + summary.total_rejected;
    summary.treatment_rate = percentage(summary.total_treated, summary.total_items);
    summary.completion_rate = percentage(summary.total_completed, summary.total_items);
    summary.response_rate = percentage(summary.total_with_response, summary.total_with_email);
    summary.attention_total = summary.total_pending + summary.total_overdue;
    return summary;
  }

  function currentSummary(items) {
    if (state.scope === 'geral' && Object.keys(serverOverall).length) return serverOverall;
    return summarize(items);
  }

  function applyScope(scope) {
    state.scope = scope === 'chery' || scope === 'changan' ? scope : 'geral';
    const items = activeSections();
    const summary = currentSummary(items);

    scopeButtons.forEach((button) => {
      const active = button.dataset.melhoriaScope === state.scope;
      button.classList.toggle('btn-primary', active);
      button.classList.toggle('btn-ghost', !active);
      button.setAttribute('aria-pressed', active ? 'true' : 'false');
    });

    setText('melhorias-active-scope', state.scope === 'geral' ? 'Geral' : capitalize(state.scope));
    updateKpis(summary);
    updateHealth(summary);
    renderStatusChart(summary);
    renderComparisonChart(items);
    renderBrandScorecards(items);
    renderPriorityTable(items);
    window.requestAnimationFrame(syncCarouselHeight);
  }

  function updateKpis(summary) {
    setText('melhorias-card-total-items', formatInteger(summary.total_items));
    setText('melhorias-card-total-qty', formatInteger(summary.total_qty));
    setText('melhorias-card-treated', formatInteger(summary.total_treated));
    setText('melhorias-card-treatment-rate', formatPercent(summary.treatment_rate));
    setText('melhorias-card-total-completed', formatInteger(summary.total_completed));
    setText('melhorias-card-completion-rate', formatPercent(summary.completion_rate));
    setText('melhorias-card-total-in-progress', formatInteger(summary.total_in_progress));
    setText('melhorias-card-total-pending', formatInteger(summary.total_pending));
    setText('melhorias-card-total-overdue', formatInteger(summary.total_overdue));
  }

  function updateHealth(summary) {
    updateProgress('melhorias-health-treated', 'melhorias-health-treated-bar', summary.treatment_rate);
    updateProgress('melhorias-health-completed', 'melhorias-health-completed-bar', summary.completion_rate);
    updateProgress('melhorias-health-response', 'melhorias-health-response-bar', summary.response_rate);
    setText('melhorias-attention-total', formatInteger(summary.attention_total));
    setText(
      'melhorias-attention-text',
      `${formatInteger(summary.total_overdue)} atrasados e ${formatInteger(summary.total_pending)} aguardando envio`,
    );
  }

  function updateProgress(textId, barId, value) {
    const safeValue = Math.max(0, Math.min(100, Number(value || 0)));
    setText(textId, formatPercent(safeValue));
    const bar = document.getElementById(barId);
    if (bar) bar.style.width = `${safeValue}%`;
  }

  function renderStatusChart(summary) {
    const values = statusSeries.map((series) => Number(summary[`total_${series.key}`] ?? summary[series.key] ?? 0));
    replaceChart('status', 'melhorias-status-chart', {
      type: 'doughnut',
      plugins: [centerTextPlugin, valueLabelsPlugin],
      data: {
        labels: statusSeries.map((series) => series.label),
        datasets: [{ data: values, backgroundColor: statusSeries.map((series) => series.color), borderWidth: 2, borderColor: chartSurfaceColor() }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '62%',
        layout: { padding: 10 },
        plugins: {
          melhoriaCenterText: { display: true, value: summary.total_items },
          legend: { position: 'right', labels: { color: chartTextColor(), boxWidth: 10, boxHeight: 10, padding: 14, usePointStyle: true } },
          tooltip: { callbacks: { label: tooltipWithPercent } },
        },
      },
    });
  }

  function renderComparisonChart(items) {
    replaceChart('comparison', 'brandComparisonChart', {
      type: 'bar',
      data: {
        labels: items.map((section) => section.brand),
        datasets: statusSeries.map((series) => ({
          label: series.label,
          data: items.map((section) => Number(section.summary?.[series.key] || 0)),
          backgroundColor: series.color,
          borderRadius: 3,
          borderSkipped: false,
        })),
      },
      options: {
        indexAxis: 'y',
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { stacked: true, beginAtZero: true, ticks: { color: chartMutedColor(), precision: 0 }, grid: { color: chartGridColor() } },
          y: { stacked: true, ticks: { color: chartTextColor(), font: { weight: '600' } }, grid: { display: false } },
        },
        plugins: {
          legend: { position: 'bottom', labels: { color: chartTextColor(), boxWidth: 10, boxHeight: 10, usePointStyle: true } },
          tooltip: { mode: 'index', intersect: false },
        },
      },
    });
  }

  function renderBrandScorecards(items) {
    const container = document.getElementById('melhorias-brand-scorecards');
    if (!container) return;
    container.innerHTML = items.map((section) => {
      const summary = section.summary || {};
      const treated = Number(summary.treated ?? (Number(summary.completed || 0) + Number(summary.rejected || 0)));
      const treatmentRate = Number(summary.treatment_rate ?? percentage(treated, Number(summary.total_items || 0)));
      return `
        <article class="melhoria-panel p-5">
          <div class="flex items-start justify-between gap-3">
            <div><p class="text-xs uppercase tracking-[0.14em] text-base-content/55">Marca</p><h3 class="mt-1 text-xl font-black">${escapeHtml(section.brand)}</h3></div>
            <span class="badge ${Number(summary.overdue || 0) ? 'badge-error' : 'badge-success'} badge-outline">${formatInteger(summary.overdue)} atrasados</span>
          </div>
          <div class="mt-5 grid grid-cols-3 gap-3 text-center">
            <div><strong class="block text-xl">${formatInteger(summary.total_items)}</strong><span class="text-[11px] text-base-content/55">BQRs</span></div>
            <div><strong class="block text-xl text-success">${formatInteger(treated)}</strong><span class="text-[11px] text-base-content/55">Tratados</span></div>
            <div><strong class="block text-xl text-warning">${formatInteger(summary.attention_total ?? (Number(summary.pending || 0) + Number(summary.overdue || 0)))}</strong><span class="text-[11px] text-base-content/55">Aten\u00e7\u00e3o</span></div>
          </div>
          <div class="mt-5">
            <div class="mb-2 flex justify-between text-xs"><span>Taxa de tratamento</span><strong>${formatPercent(treatmentRate)}</strong></div>
            <div class="melhoria-progress-track"><div class="melhoria-progress-fill bg-success" style="width:${Math.min(100, treatmentRate)}%"></div></div>
          </div>
        </article>`;
    }).join('');
  }

  function renderPriorityTable(items) {
    const body = document.getElementById('melhorias-priority-body');
    const empty = document.getElementById('melhorias-priority-empty');
    if (!body) return;

    const rows = items.flatMap((section) => {
      const records = section.priority_items || section.latest_items || [];
      return records.map((item) => ({ ...item, brand: section.brand }));
    }).sort((a, b) => priorityWeight(a) - priorityWeight(b)).slice(0, 20);

    setText('melhorias-priority-count', `${rows.length} ${rows.length === 1 ? 'item' : 'itens'}`);
    empty?.classList.toggle('hidden', rows.length > 0);
    body.innerHTML = rows.map((item) => {
      const priority = priorityMeta(item);
      const label = item.status_label || 'Para Enviar';
      return `
        <tr data-priority="${priority.level}">
          <td><span class="badge ${priority.badge} badge-sm gap-1"><span class="melhoria-status-dot" style="background:${priority.color}"></span>${priority.label}</span></td>
          <td class="font-mono text-xs font-semibold">${escapeHtml(item.bqr || '-')}</td>
          <td>${escapeHtml(item.brand || '-')}</td>
          <td><div class="max-w-[300px]"><p class="truncate font-medium" title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || '-')}</p><p class="font-mono text-[11px] text-base-content/55">${escapeHtml(item.part_number || '-')}</p></div></td>
          <td class="text-right font-semibold">${formatInteger(item.qtde)}</td>
          <td><span class="badge ${statusBadge(label)} badge-sm">${escapeHtml(label)}</span></td>
          <td>${escapeHtml(item.data_email_label || '-')}</td>
          <td>${escapeHtml(item.resposta_email_label || '-')}</td>
        </tr>`;
    }).join('');
  }

  function priorityWeight(item) {
    const label = normalizeStatus(item.status_label);
    if (item.is_overdue || label.includes('atrasad')) return 0;
    if (label.includes('para enviar')) return 1;
    if (label.includes('enviado') || label.includes('validacao')) return 2;
    if (label.includes('conclu')) return 4;
    return 3;
  }

  function priorityMeta(item) {
    const weight = priorityWeight(item);
    if (weight === 0) return { level: 'high', label: 'Cr\u00edtica', badge: 'badge-error', color: '#dc2626' };
    if (weight === 1) return { level: 'medium', label: 'Alta', badge: 'badge-warning', color: '#d97706' };
    return { level: 'normal', label: 'Normal', badge: 'badge-ghost', color: '#64748b' };
  }

  function statusBadge(label) {
    const token = normalizeStatus(label);
    if (token.includes('atrasad')) return 'badge-error';
    if (token.includes('conclu')) return 'badge-success';
    if (token.includes('improcedente')) return 'badge-neutral';
    if (token.includes('enviado') || token.includes('validacao')) return 'badge-info';
    return 'badge-warning';
  }

  function normalizeStatus(value) {
    return String(value || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  }

  function setSlide(index) {
    if (!slides.length || !track) return;
    state.slide = ((Number(index) % slides.length) + slides.length) % slides.length;
    track.style.transform = `translateX(-${state.slide * 100}%)`;
    slideButtons.forEach((button) => {
      const active = Number(button.dataset.carouselIndex || 0) === state.slide;
      button.classList.toggle('btn-primary', active);
      button.classList.toggle('btn-ghost', !active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    setText('melhorias-carousel-title', carouselTitles[state.slide]);
    window.requestAnimationFrame(() => {
      syncCarouselHeight();
      Object.values(charts).forEach((chart) => chart?.resize?.());
    });
  }

  function syncCarouselHeight() {
    if (!viewport) return;
    const active = slides[state.slide];
    if (active) viewport.style.height = `${Math.max(1, active.scrollHeight)}px`;
  }

  function replaceChart(key, canvasId, config) {
    if (typeof window.Chart !== 'function') return;
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    charts[key]?.destroy();
    charts[key] = new Chart(canvas, config);
  }

  function tooltipWithPercent(context) {
    const values = context.dataset.data.map(Number);
    const total = values.reduce((sum, value) => sum + value, 0);
    const value = Number(context.raw || 0);
    return ` ${context.label}: ${formatInteger(value)} (${formatPercent(percentage(value, total))})`;
  }

  function chartTextColor() {
    return getComputedStyle(document.body).color || '#172033';
  }

  function chartMutedColor() {
    const theme = document.documentElement.dataset.theme || 'light';
    const colors = {
      dark: '#a1a1aa',
      synthwave: '#d8b4fe',
      cyberpunk: '#aeb3bd',
      fallout: '#70dd87',
      steinsgate: '#a59e94',
    };
    return colors[theme] || '#64748b';
  }

  function chartGridColor() {
    const theme = document.documentElement.dataset.theme || 'light';
    const colors = {
      dark: 'rgba(148,163,184,.18)',
      synthwave: 'rgba(196,181,253,.18)',
      cyberpunk: 'rgba(0,240,255,.12)',
      fallout: 'rgba(117,240,138,.16)',
      steinsgate: 'rgba(213,138,54,.14)',
    };
    return colors[theme] || 'rgba(100,116,139,.14)';
  }

  function chartSurfaceColor() {
    const theme = document.documentElement.dataset.theme || 'light';
    const colors = {
      dark: '#1d232a',
      synthwave: '#241b3d',
      cyberpunk: '#131721',
      fallout: '#071109',
      steinsgate: '#171b1d',
    };
    return colors[theme] || '#ffffff';
  }

  function formatInteger(value) {
    const numeric = Number(value || 0);
    return Number.isFinite(numeric) ? Math.round(numeric).toLocaleString('pt-BR') : '0';
  }

  function formatPercent(value) {
    return `${Number(value || 0).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
  }

  function capitalize(value) {
    const text = String(value || '');
    return text ? text.charAt(0).toUpperCase() + text.slice(1) : '';
  }

  function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = String(value ?? '');
  }

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>'"]/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[char]));
  }

  applyScope('geral');
  setSlide(0);
})();
