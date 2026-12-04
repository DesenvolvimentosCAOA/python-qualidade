(() => {
  const root = document.getElementById('amostrais-kpis-root');
  if (!root) return;

  const state = {
    items: [],
    filtered: [],
    charts: {},
    slide: 0,
  };

  const els = {
    loading: document.getElementById('amostrais-kpis-loading'),
    error: document.getElementById('amostrais-kpis-error'),
    errorText: document.getElementById('amostrais-kpis-error-text'),
    refresh: document.getElementById('amostrais-kpis-refresh'),
    clear: document.getElementById('amostrais-filter-clear'),
    start: document.getElementById('amostrais-filter-start'),
    end: document.getElementById('amostrais-filter-end'),
    turno: document.getElementById('amostrais-filter-turno'),
    tipo: document.getElementById('amostrais-filter-tipo'),
    predio: document.getElementById('amostrais-filter-predio'),
    search: document.getElementById('amostrais-filter-search'),
    track: document.getElementById('amostrais-carousel-track'),
    viewport: document.getElementById('amostrais-carousel-viewport'),
    title: document.getElementById('amostrais-carousel-title'),
    tbody: document.getElementById('amostrais-kpis-tbody'),
    tableCount: document.getElementById('amostrais-table-count'),
  };

  const slideTitles = [
    'Resumo executivo',
    'Turnos e predios',
    'Part numbers e NG',
    'Lista operacional',
  ];

  document.addEventListener('DOMContentLoaded', () => {
    bindEvents();
    loadData();
  });
  document.addEventListener('qapp:themechange', () => renderCharts(state.filtered));

  function bindEvents() {
    [els.start, els.end, els.turno, els.tipo, els.predio].forEach((el) => {
      if (el) el.addEventListener('change', applyAndRender);
    });
    if (els.search) els.search.addEventListener('input', debounce(applyAndRender, 180));
    if (els.refresh) els.refresh.addEventListener('click', loadData);
    if (els.clear) els.clear.addEventListener('click', clearFilters);

    root.querySelectorAll('[data-amostrais-slide-button]').forEach((button) => {
      button.addEventListener('click', () => {
        const index = Number(button.dataset.amostraisSlideButton || 0);
        setSlide(index);
      });
    });

    window.addEventListener('resize', debounce(updateCarouselHeight, 100));
  }

  async function loadData() {
    toggle(els.loading, true);
    toggle(els.error, false);
    try {
      const res = await fetch(root.dataset.dataUrl || '/sqe/registros/amostrais/data', {
        headers: { Accept: 'application/json' },
      });
      const payload = await res.json();
      if (!res.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar dados.');
      state.items = normalizeItems(payload.items || []);
      hydratePredioFilter(state.items);
      applyAndRender();
    } catch (error) {
      console.error(error);
      if (els.errorText) els.errorText.textContent = error.message || 'Erro ao carregar dados.';
      toggle(els.error, true);
    } finally {
      toggle(els.loading, false);
    }
  }

  function normalizeItems(items) {
    return (items || []).map((item) => {
      const qtd = parseNumber(item.qtd);
      const qtdNg = parseNumber(item.qtd_ng);
      const typeLabel = getTipoLabel(item);
      return {
        ...item,
        qtd_num: qtd,
        qtd_ng_num: qtdNg,
        tipo_label: typeLabel,
        date_key: parseDateKey(item.data_br || item.data),
        turno_label: String(item.turno || '').trim(),
      };
    });
  }

  function hydratePredioFilter(items) {
    if (!els.predio) return;
    const current = els.predio.value;
    const options = uniqueSorted(items.map((item) => item.predio).filter(Boolean));
    els.predio.innerHTML = '<option value="">Todos</option>' + options
      .map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`)
      .join('');
    if (options.includes(current)) els.predio.value = current;
  }

  function applyAndRender() {
    state.filtered = filterItems(state.items);
    renderCards(state.filtered);
    renderCharts(state.filtered);
    renderTable(state.filtered);
    updateCarouselHeight();
  }

  function filterItems(items) {
    const start = (els.start?.value || '').trim();
    const end = (els.end?.value || '').trim();
    const turno = normalizeText(els.turno?.value || '');
    const tipo = normalizeText(els.tipo?.value || '');
    const predio = normalizeText(els.predio?.value || '');
    const search = normalizeText(els.search?.value || '');

    return (items || []).filter((item) => {
      if (start && (!item.date_key || item.date_key < start)) return false;
      if (end && (!item.date_key || item.date_key > end)) return false;
      if (turno && normalizeText(item.turno_label) !== turno) return false;
      if (tipo && normalizeText(item.tipo_label) !== tipo) return false;
      if (predio && normalizeText(item.predio) !== predio) return false;
      if (!search) return true;
      return [
        item.part_number,
        item.part_name,
        item.predio,
        item.lote,
        item.lote_case,
        item.problema,
        item.tipo_label,
        item.colaborador,
      ].some((value) => normalizeText(value).includes(search));
    });
  }

  function renderCards(items) {
    const totalRegistros = items.length;
    const totalPecas = sum(items, 'qtd_num');
    const totalNg = sum(items, 'qtd_ng_num');
    const retrabalho = items.filter((item) => item.tipo_label === 'Retrabalho').length;
    const inspecao = items.filter((item) => item.tipo_label === 'Inspecao').length;
    const okRate = totalPecas > 0 ? Math.max(0, ((totalPecas - totalNg) / totalPecas) * 100) : 0;

    setText('amostrais-card-registros', formatInteger(totalRegistros));
    setText('amostrais-card-pecas', formatInteger(totalPecas));
    setText('amostrais-card-ng', formatInteger(totalNg));
    setText('amostrais-card-ok-rate', `${formatPercent(okRate)}%`);
    setText('amostrais-card-retrabalho', formatInteger(retrabalho));
    setText('amostrais-card-inspecao', formatInteger(inspecao));
  }

  function renderCharts(items) {
    if (typeof Chart !== 'function') return;
    renderDailyChart(items);
    renderTypeChart(items);
    renderTurnoChart(items);
    renderPredioChart(items);
    renderPartsChart(items);
    renderNgChart(items);
  }

  function renderDailyChart(items) {
    const grouped = groupByDate(items);
    createChart('daily', 'amostrais-chart-daily', {
      type: 'bar',
      data: {
        labels: grouped.map((item) => formatDateLabel(item.key)),
        datasets: [
          {
            type: 'line',
            label: 'Registros',
            data: grouped.map((item) => item.registros),
            borderColor: '#2563eb',
            backgroundColor: 'rgba(37, 99, 235, 0.12)',
            borderWidth: 2,
            tension: 0.35,
            yAxisID: 'yRegistros',
          },
          {
            label: 'Pecas',
            data: grouped.map((item) => item.pecas),
            backgroundColor: 'rgba(124, 58, 237, 0.72)',
            borderColor: '#7c3aed',
            borderWidth: 1,
            yAxisID: 'yPecas',
          },
        ],
      },
      options: baseChartOptions({
        scales: {
          yRegistros: { beginAtZero: true, position: 'left', ticks: { precision: 0 } },
          yPecas: { beginAtZero: true, position: 'right', grid: { drawOnChartArea: false }, ticks: { precision: 0 } },
        },
      }),
    });
  }

  function renderTypeChart(items) {
    const rows = countBy(items, (item) => item.tipo_label || 'Sem tipo');
    createChart('type', 'amostrais-chart-type', {
      type: 'doughnut',
      data: {
        labels: rows.map((item) => item.label),
        datasets: [{
          data: rows.map((item) => item.value),
          backgroundColor: ['#0ea5e9', '#f59e0b', '#64748b'],
          borderWidth: 2,
        }],
      },
      options: doughnutOptions(),
    });
  }

  function renderTurnoChart(items) {
    const order = ['1o Turno', '2o Turno', '3o Turno'];
    const map = new Map(order.map((label) => [label, 0]));
    items.forEach((item) => {
      const label = item.turno_label || 'Sem turno';
      map.set(label, (map.get(label) || 0) + item.qtd_num);
    });
    const rows = Array.from(map.entries()).filter((entry) => entry[1] > 0);
    createChart('turno', 'amostrais-chart-turno', {
      type: 'doughnut',
      data: {
        labels: rows.map((item) => item[0]),
        datasets: [{
          data: rows.map((item) => item[1]),
          backgroundColor: rows.map((item) => turnoColor(item[0])),
          borderWidth: 2,
        }],
      },
      options: doughnutOptions(),
    });
  }

  function renderPredioChart(items) {
    const rows = topRows(countBy(items, (item) => item.predio || 'Sem predio'), 12);
    createChart('predio', 'amostrais-chart-predio', horizontalBarConfig(rows, 'Registros', '#14b8a6'));
  }

  function renderPartsChart(items) {
    const rows = topRows(groupByPart(items, 'qtd_num'), 15);
    createChart('parts', 'amostrais-chart-parts', horizontalBarConfig(rows, 'Pecas', '#7c3aed'));
  }

  function renderNgChart(items) {
    const rows = topRows(groupByPart(items, 'qtd_ng_num'), 15).filter((row) => row.value > 0);
    createChart('ng', 'amostrais-chart-ng', horizontalBarConfig(rows, 'NG', '#dc2626'));
  }

  function horizontalBarConfig(rows, label, color) {
    return {
      type: 'bar',
      data: {
        labels: rows.map((item) => item.label),
        datasets: [{
          label,
          data: rows.map((item) => item.value),
          backgroundColor: color,
          borderRadius: 6,
          maxBarThickness: 28,
        }],
      },
      options: baseChartOptions({
        indexAxis: 'y',
        scales: {
          x: { beginAtZero: true, ticks: { precision: 0 } },
          y: { ticks: { autoSkip: false } },
        },
      }),
    };
  }

  function renderTable(items) {
    if (!els.tbody) return;
    const rows = [...items].sort((a, b) => String(b.date_key || '').localeCompare(String(a.date_key || ''))).slice(0, 80);
    if (els.tableCount) els.tableCount.textContent = `${formatInteger(items.length)} registros`;
    if (!rows.length) {
      els.tbody.innerHTML = '<tr><td colspan="9" class="py-8 text-center text-base-content/55">Nenhum registro encontrado.</td></tr>';
      return;
    }
    els.tbody.innerHTML = rows.map((item) => `
      <tr>
        <td class="whitespace-nowrap">${escapeHtml(item.data_br || item.data || '-')}</td>
        <td class="whitespace-nowrap">${renderTurnoBadge(item.turno_label)}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.tipo_label || '-')}</td>
        <td class="font-mono text-xs whitespace-nowrap">${escapeHtml(item.part_number || '-')}</td>
        <td class="max-w-[280px] truncate" title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || '-')}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.predio || '-')}</td>
        <td class="text-right">${formatInteger(item.qtd_num)}</td>
        <td class="text-right font-semibold ${item.qtd_ng_num > 0 ? 'text-error' : ''}">${formatInteger(item.qtd_ng_num)}</td>
        <td class="max-w-[300px] truncate" title="${escapeHtml(item.problema || '')}">${escapeHtml(item.problema || '-')}</td>
      </tr>
    `).join('');
  }

  function setSlide(index) {
    const slides = Array.from(root.querySelectorAll('[data-amostrais-slide]'));
    const safeIndex = Math.max(0, Math.min(Number(index) || 0, slides.length - 1));
    state.slide = safeIndex;
    if (els.track) els.track.style.transform = `translateX(-${safeIndex * 100}%)`;
    if (els.title) els.title.textContent = slideTitles[safeIndex] || 'Dashboard';
    root.querySelectorAll('[data-amostrais-slide-button]').forEach((button) => {
      button.classList.toggle('btn-active', Number(button.dataset.amostraisSlideButton || 0) === safeIndex);
    });
    updateCarouselHeight();
    setTimeout(() => Object.values(state.charts).forEach((chart) => chart?.resize?.()), 80);
  }

  function updateCarouselHeight() {
    const slide = root.querySelector(`[data-amostrais-slide="${state.slide}"]`);
    if (!els.viewport || !slide) return;
    els.viewport.style.height = `${Math.max(1, slide.scrollHeight)}px`;
  }

  function createChart(key, canvasId, config) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart !== 'function') return;
    if (state.charts[key]) state.charts[key].destroy();
    const themedConfig = window.QAPPChartTheme ? window.QAPPChartTheme.apply(config) : config;
    state.charts[key] = new Chart(canvas, themedConfig);
  }

  function baseChartOptions(extra = {}) {
    return {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { position: 'bottom', labels: { boxWidth: 12, usePointStyle: true } },
        tooltip: { mode: 'index', intersect: false },
      },
      scales: {
        x: { grid: { color: 'rgba(148, 163, 184, 0.18)' } },
        y: { beginAtZero: true, grid: { color: 'rgba(148, 163, 184, 0.18)' } },
      },
      ...extra,
    };
  }

  function doughnutOptions() {
    return {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '60%',
      plugins: {
        legend: { position: 'bottom', labels: { boxWidth: 12, usePointStyle: true } },
        tooltip: {
          callbacks: {
            label(context) {
              const values = context.dataset.data || [];
              const total = values.reduce((acc, value) => acc + Number(value || 0), 0) || 1;
              const value = Number(context.raw || 0);
              return `${context.label}: ${formatInteger(value)} (${formatPercent((value / total) * 100)}%)`;
            },
          },
        },
      },
    };
  }

  function groupByDate(items) {
    const map = new Map();
    items.forEach((item) => {
      if (!item.date_key) return;
      const current = map.get(item.date_key) || { key: item.date_key, registros: 0, pecas: 0 };
      current.registros += 1;
      current.pecas += item.qtd_num;
      map.set(item.date_key, current);
    });
    return Array.from(map.values()).sort((a, b) => a.key.localeCompare(b.key));
  }

  function countBy(items, getLabel) {
    const map = new Map();
    items.forEach((item) => {
      const label = String(getLabel(item) || 'Sem dados').trim() || 'Sem dados';
      map.set(label, (map.get(label) || 0) + 1);
    });
    return Array.from(map.entries()).map(([label, value]) => ({ label, value }));
  }

  function groupByPart(items, field) {
    const map = new Map();
    items.forEach((item) => {
      const pn = String(item.part_number || 'Sem PN').trim() || 'Sem PN';
      const name = String(item.part_name || '').trim();
      const label = name ? `${pn} - ${name}` : pn;
      map.set(label, (map.get(label) || 0) + Number(item[field] || 0));
    });
    return Array.from(map.entries()).map(([label, value]) => ({ label, value }));
  }

  function topRows(rows, limit) {
    return [...rows].sort((a, b) => Number(b.value || 0) - Number(a.value || 0)).slice(0, limit);
  }

  function clearFilters() {
    [els.start, els.end, els.turno, els.tipo, els.predio, els.search].forEach((el) => {
      if (el) el.value = '';
    });
    applyAndRender();
  }

  function getTipoLabel(item) {
    const raw = normalizeText(item?.tipo || item?.trabalho || '');
    if (raw.includes('retrabalho')) return 'Retrabalho';
    return 'Inspecao';
  }

  function parseDateKey(value) {
    const raw = String(value || '').trim();
    if (!raw) return '';
    const br = raw.match(/^(\d{2})\/(\d{2})\/(\d{4})/);
    if (br) return `${br[3]}-${br[2]}-${br[1]}`;
    const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (iso) return `${iso[1]}-${iso[2]}-${iso[3]}`;
    return '';
  }

  function formatDateLabel(key) {
    const parts = String(key || '').split('-');
    if (parts.length !== 3) return key || '-';
    return `${parts[2]}/${parts[1]}`;
  }

  function renderTurnoBadge(value) {
    const label = String(value || '').trim();
    if (!label) return '-';
    const color = label.includes('1o') ? 'badge-success' : label.includes('2o') ? 'badge-info' : label.includes('3o') ? 'badge-error' : 'badge-ghost';
    return `<span class="badge ${color} badge-sm">${escapeHtml(label)}</span>`;
  }

  function turnoColor(value) {
    const label = String(value || '').toLowerCase();
    if (label.includes('1o')) return '#16a34a';
    if (label.includes('2o')) return '#0ea5e9';
    if (label.includes('3o')) return '#dc2626';
    return '#94a3b8';
  }

  function parseNumber(value) {
    const parsed = Number(String(value ?? '').replace(',', '.'));
    return Number.isFinite(parsed) ? parsed : 0;
  }

  function sum(items, field) {
    return (items || []).reduce((acc, item) => acc + Number(item[field] || 0), 0);
  }

  function uniqueSorted(values) {
    return Array.from(new Set((values || []).map((value) => String(value || '').trim()).filter(Boolean)))
      .sort((a, b) => a.localeCompare(b));
  }

  function normalizeText(value) {
    return String(value || '')
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .trim()
      .toLowerCase();
  }

  function formatInteger(value) {
    return Math.round(Number(value || 0)).toLocaleString('pt-BR');
  }

  function formatPercent(value) {
    return Number(value || 0).toLocaleString('pt-BR', {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    });
  }

  function setText(id, value) {
    const el = document.getElementById(id);
    if (el) el.textContent = value;
  }

  function toggle(el, show) {
    if (!el) return;
    el.classList.toggle('hidden', !show);
  }

  function escapeHtml(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  function debounce(fn, delay) {
    let timer = 0;
    return (...args) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => fn(...args), delay);
    };
  }
})();
