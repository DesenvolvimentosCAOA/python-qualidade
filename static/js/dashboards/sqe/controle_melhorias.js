// Dashboards › SQE › Controle de Melhorias: linha do tempo por mês de abertura e status atual.
(() => {
  const root = document.getElementById('melhorias-root');
  const dataEl = document.getElementById('cm-data');
  if (!root || !dataEl) return;

  let payload = {};
  try { payload = JSON.parse(dataEl.textContent || '{}'); } catch (error) { payload = {}; }
  const allItems = Array.isArray(payload.items) ? payload.items : [];
  const today = parseIso(payload.today) || new Date();
  const currentMonthKey = monthKey(today);

  const STATUSES = [
    { key: 'pending', label: 'Para enviar', cssVar: '--cm-pending' },
    { key: 'sent', label: 'Enviado', cssVar: '--cm-sent' },
    { key: 'validation_bp', label: 'Validação BP', cssVar: '--cm-validation' },
    { key: 'completed', label: 'Concluído', cssVar: '--cm-completed' },
    { key: 'rejected', label: 'Improcedente', cssVar: '--cm-rejected' },
    { key: 'overdue', label: 'Atrasado', cssVar: '--cm-overdue' },
  ];
  const MONTHS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  const MONTHS_LONG = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];

  const els = {
    period: document.getElementById('cm-period'),
    periodLabel: document.getElementById('cm-period-label'),
    brands: document.getElementById('cm-brands'),
    notice: document.getElementById('cm-notice'),
    monthTitle: document.getElementById('cm-month-title'),
    monthSub: document.getElementById('cm-month-sub'),
    monthStatuses: document.getElementById('cm-month-statuses'),
    monthList: document.getElementById('cm-month-list'),
    monthEmpty: document.getElementById('cm-month-empty'),
    monthPrev: document.getElementById('cm-month-prev'),
    monthNext: document.getElementById('cm-month-next'),
    cohortBody: document.getElementById('cm-cohort-body'),
    queueBody: document.getElementById('cm-queue-body'),
    queueCount: document.getElementById('cm-queue-count'),
    queueEmpty: document.getElementById('cm-queue-empty'),
  };
  const charts = {};
  const params = new URLSearchParams(window.location.search);
  const brandsWithData = Array.from(new Set(allItems.map((item) => item.marca).filter(Boolean)));
  const brands = (payload.brands || []).filter((brand) => brandsWithData.includes(brand));
  const years = Array.from(new Set(allItems.map((item) => (item.opened || '').slice(0, 4)).filter(Boolean))).sort().reverse();
  const state = {
    period: params.get('periodo') || '12m',
    brand: params.get('marca') || 'geral',
    month: params.get('mes') || '',
  };
  if (!['12m', 'all', ...years].includes(state.period)) state.period = '12m';
  if (state.brand !== 'geral' && !brands.includes(state.brand)) state.brand = 'geral';

  // ---------- utilidades ----------
  function parseIso(value) {
    const match = String(value || '').match(/^(\d{4})-(\d{2})-(\d{2})$/);
    return match ? new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3])) : null;
  }
  function monthKey(date) {
    return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
  }
  function monthLabel(key, long = false) {
    const [year, month] = key.split('-').map(Number);
    return long ? `${MONTHS_LONG[month - 1]} de ${year}` : `${MONTHS[month - 1]}/${String(year).slice(2)}`;
  }
  function addMonths(key, delta) {
    const [year, month] = key.split('-').map(Number);
    return monthKey(new Date(year, month - 1 + delta, 1));
  }
  function formatDate(iso) {
    const date = parseIso(iso);
    return date ? `${String(date.getDate()).padStart(2, '0')}/${String(date.getMonth() + 1).padStart(2, '0')}/${date.getFullYear()}` : '';
  }
  function formatInt(value) {
    return Number(value || 0).toLocaleString('pt-BR');
  }
  function pct(part, total) {
    return total ? Math.round((part / total) * 1000) / 10 : 0;
  }
  function average(values) {
    const valid = values.filter((value) => Number.isFinite(value) && value >= 0);
    return valid.length ? Math.round((valid.reduce((sum, value) => sum + value, 0) / valid.length) * 10) / 10 : null;
  }
  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>'"]/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' }[char]));
  }
  function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = String(value ?? '');
  }
  function statusMeta(key) {
    return STATUSES.find((status) => status.key === key) || STATUSES[2];
  }

  // Cores do tema DaisyUI convertidas para rgb (o Chart.js não interpreta oklch).
  const colorCanvas = document.createElement('canvas');
  colorCanvas.width = colorCanvas.height = 1;
  const colorCtx = colorCanvas.getContext('2d', { willReadFrequently: true });
  function themeColor(cssVar, alpha = 1) {
    const probe = document.createElement('span');
    probe.style.color = `var(${cssVar})`;
    probe.style.display = 'none';
    root.appendChild(probe);
    const resolved = getComputedStyle(probe).color;
    probe.remove();
    colorCtx.clearRect(0, 0, 1, 1);
    colorCtx.fillStyle = '#000';
    colorCtx.fillStyle = resolved;
    colorCtx.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = colorCtx.getImageData(0, 0, 1, 1).data;
    return `rgba(${r}, ${g}, ${b}, ${Math.round((a / 255) * alpha * 100) / 100})`;
  }
  function chartColors() {
    return {
      text: themeColor('--cm-muted'),
      strong: getComputedStyle(root).color,
      grid: themeColor('--cm-line', .7),
      surface: themeColor('--cm-surface'),
      status: Object.fromEntries(STATUSES.map((status) => [status.key, themeColor(status.cssVar)])),
      email: themeColor('--cm-primary'),
      response: themeColor('--cm-completed'),
    };
  }

  // ---------- recorte de dados ----------
  function brandItems() {
    return state.brand === 'geral' ? allItems : allItems.filter((item) => item.marca === state.brand);
  }
  function periodMonths() {
    if (state.period === '12m') {
      return Array.from({ length: 12 }, (_, index) => addMonths(currentMonthKey, index - 11));
    }
    if (state.period === 'all') {
      const opened = allItems.map((item) => (item.opened || '').slice(0, 7)).filter(Boolean).sort();
      const first = opened[0] || currentMonthKey;
      const last = opened[opened.length - 1] > currentMonthKey ? opened[opened.length - 1] : currentMonthKey;
      const months = [];
      for (let key = first; key <= last; key = addMonths(key, 1)) months.push(key);
      return months;
    }
    const lastMonth = state.period === String(today.getFullYear()) ? today.getMonth() + 1 : 12;
    return Array.from({ length: lastMonth }, (_, index) => `${state.period}-${String(index + 1).padStart(2, '0')}`);
  }
  function periodItems(months) {
    const allowed = new Set(months);
    return brandItems().filter((item) => {
      if (!item.opened) return state.period === 'all';
      return allowed.has(item.opened.slice(0, 7));
    });
  }
  function countByStatus(items) {
    const counts = Object.fromEntries(STATUSES.map((status) => [status.key, 0]));
    items.forEach((item) => { counts[item.status] = (counts[item.status] || 0) + 1; });
    return counts;
  }

  // ---------- filtros ----------
  function renderFilters() {
    if (els.period) {
      els.period.innerHTML = [
        '<option value="12m">Últimos 12 meses</option>',
        ...years.map((year) => `<option value="${year}">${year}</option>`),
        '<option value="all">Todo o histórico</option>',
      ].join('');
      els.period.value = state.period;
    }
    if (els.brands) {
      const options = ['geral', ...brands];
      els.brands.innerHTML = options.map((brand) => `
        <button type="button" class="cm-segment-item${state.brand === brand ? ' is-active' : ''}" data-brand="${escapeHtml(brand)}" aria-pressed="${state.brand === brand}">${brand === 'geral' ? 'Geral' : escapeHtml(brand)}</button>`).join('');
    }
  }

  function syncUrl() {
    const next = new URLSearchParams(window.location.search);
    next.set('periodo', state.period);
    if (state.brand !== 'geral') next.set('marca', state.brand); else next.delete('marca');
    if (state.month) next.set('mes', state.month); else next.delete('mes');
    window.history.replaceState(window.history.state, '', `${window.location.pathname}?${next.toString()}`);
    // A troca de base mantém período, marca e mês.
    root.querySelectorAll('[data-fonte-link]').forEach((link) => {
      const linkParams = new URLSearchParams(next);
      linkParams.set('fonte', link.dataset.fonteLink);
      link.href = `${window.location.pathname}?${linkParams.toString()}`;
    });
  }

  // ---------- render ----------
  function render() {
    const months = periodMonths();
    const items = periodItems(months);
    const label = state.period === '12m' ? 'Últimos 12 meses' : state.period === 'all' ? 'Todo o histórico' : `Ano de ${state.period}`;
    if (els.periodLabel) els.periodLabel.textContent = `${label}${state.brand === 'geral' ? '' : ` · ${state.brand}`}`;
    const withoutDate = brandItems().filter((item) => !item.opened).length;
    if (els.notice) {
      els.notice.classList.toggle('hidden', !withoutDate || state.period === 'all');
      els.notice.innerHTML = `<i class="bi bi-info-circle" aria-hidden="true"></i>${formatInt(withoutDate)} BQR(s) sem data de abertura aparecem apenas em "Todo o histórico".`;
    }
    if (!state.month || !months.includes(state.month)) {
      const withData = months.filter((key) => items.some((item) => (item.opened || '').startsWith(key)));
      state.month = withData[withData.length - 1] || months[months.length - 1] || '';
    }
    const colors = chartColors();
    renderKpis(items);
    renderTimeline(months, items, colors);
    renderMonth(months);
    renderCohort(months, items);
    renderStatusChart(items, colors);
    renderBrandChart(items, colors);
    renderQueue(items);
    syncUrl();
  }

  function renderKpis(items) {
    const counts = countByStatus(items);
    const total = items.length;
    setText('cm-kpi-opened', formatInt(total));
    setText('cm-kpi-opened-sub', `${formatInt(items.reduce((sum, item) => sum + (item.qtde || 0), 0))} peças envolvidas`);
    setText('cm-kpi-completed', formatInt(counts.completed));
    setText('cm-kpi-completed-sub', `${pct(counts.completed, total).toLocaleString('pt-BR')}% dos abertos · ${formatInt(counts.rejected)} improcedentes`);
    setText('cm-kpi-progress', formatInt(counts.sent + counts.validation_bp));
    setText('cm-kpi-progress-sub', `${formatInt(counts.sent)} enviados · ${formatInt(counts.validation_bp)} em validação BP`);
    setText('cm-kpi-pending', formatInt(counts.pending));
    setText('cm-kpi-overdue', formatInt(counts.overdue));
    const response = average(items.map((item) => item.days_to_response));
    const toEmail = average(items.map((item) => item.days_to_email));
    setText('cm-kpi-response', response == null ? '—' : `${response.toLocaleString('pt-BR')} d`);
    setText('cm-kpi-response-sub', toEmail == null ? 'média entre e-mail e resposta' : `abertura → e-mail: ${toEmail.toLocaleString('pt-BR')} d`);
  }

  function replaceChart(key, canvasId, config) {
    if (typeof window.Chart !== 'function') return;
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    charts[key]?.destroy();
    const themed = window.QAPPChartTheme?.apply ? window.QAPPChartTheme.apply(config) : config;
    charts[key] = new window.Chart(canvas, themed);
  }

  function baseScales(colors, stacked) {
    return {
      x: { stacked, ticks: { color: colors.text }, grid: { display: false } },
      y: { stacked, beginAtZero: true, ticks: { color: colors.text, precision: 0 }, grid: { color: colors.grid } },
    };
  }

  function renderTimeline(months, items, colors) {
    const opened = Object.fromEntries(months.map((key) => [key, countByStatus([])]));
    items.forEach((item) => {
      const key = (item.opened || '').slice(0, 7);
      if (opened[key]) opened[key][item.status] += 1;
    });
    const emails = Object.fromEntries(months.map((key) => [key, 0]));
    const responses = Object.fromEntries(months.map((key) => [key, 0]));
    brandItems().forEach((item) => {
      const sent = (item.email || '').slice(0, 7);
      const answered = (item.response || '').slice(0, 7);
      if (sent in emails) emails[sent] += 1;
      if (answered in responses) responses[answered] += 1;
    });
    const selectedIndex = months.indexOf(state.month);
    replaceChart('timeline', 'cm-timeline-chart', {
      type: 'bar',
      data: {
        labels: months.map((key) => monthLabel(key)),
        datasets: [
          ...STATUSES.map((status) => ({
            type: 'bar',
            label: status.label,
            data: months.map((key) => opened[key][status.key]),
            backgroundColor: colors.status[status.key],
            borderRadius: 3,
            stack: 'abertos',
            order: 2,
            qappPreserveColors: true,
          })),
          { type: 'line', label: 'E-mails enviados', data: months.map((key) => emails[key]), borderColor: colors.email, backgroundColor: colors.email, borderWidth: 2, pointRadius: 3, tension: .3, order: 1, qappPreserveColors: true },
          { type: 'line', label: 'Respostas recebidas', data: months.map((key) => responses[key]), borderColor: colors.response, backgroundColor: colors.response, borderDash: [5, 4], borderWidth: 2, pointRadius: 3, tension: .3, order: 1, qappPreserveColors: true },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        scales: {
          ...baseScales(colors, true),
          x: {
            stacked: true,
            grid: { display: false },
            // Mês selecionado em destaque no eixo.
            ticks: {
              color: (context) => (context.index === selectedIndex ? colors.email : colors.text),
              font: (context) => ({ weight: context.index === selectedIndex ? '800' : '500' }),
            },
          },
        },
        plugins: {
          legend: { position: 'bottom', labels: { color: colors.text, usePointStyle: true, boxWidth: 8, boxHeight: 8, padding: 14 } },
          tooltip: {
            callbacks: {
              title: (entries) => monthLabel(months[entries[0].dataIndex], true),
              footer: (entries) => {
                const key = months[entries[0].dataIndex];
                const total = STATUSES.reduce((sum, status) => sum + opened[key][status.key], 0);
                return `Abertos no mês: ${total}`;
              },
            },
          },
        },
        onClick: (_event, elements) => {
          if (!elements.length) return;
          state.month = months[elements[0].index];
          render();
          document.getElementById('cm-month-title')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        },
        onHover: (event, elements) => { event.native.target.style.cursor = elements.length ? 'pointer' : 'default'; },
      },
    });
  }

  function journeyStep(title, iso, extra, done) {
    return `<li class="cm-step${done ? ' is-done' : ''}"><b>${escapeHtml(title)}</b><span>${iso ? escapeHtml(formatDate(iso)) : '—'}</span>${extra ? `<em>${escapeHtml(extra)}</em>` : ''}</li>`;
  }

  function renderMonth(months) {
    const key = state.month;
    const monthItems = key ? brandItems().filter((item) => (item.opened || '').startsWith(key)) : [];
    const index = months.indexOf(key);
    if (els.monthPrev) els.monthPrev.disabled = index <= 0;
    if (els.monthNext) els.monthNext.disabled = index < 0 || index >= months.length - 1;
    if (els.monthTitle) els.monthTitle.textContent = key ? `Abertos em ${monthLabel(key, true)}` : 'Abertos no mês';
    const counts = countByStatus(monthItems);
    const treated = counts.completed + counts.rejected;
    if (els.monthSub) {
      els.monthSub.textContent = monthItems.length
        ? `${formatInt(monthItems.length)} BQR(s) abertos · ${pct(treated, monthItems.length).toLocaleString('pt-BR')}% já tratados`
        : 'Selecione um mês na linha do tempo ou na tabela.';
    }
    if (els.monthStatuses) {
      els.monthStatuses.innerHTML = STATUSES.filter((status) => counts[status.key]).map((status) => `
        <span class="cm-status-chip tone-${status.key}"><span class="cm-dot" aria-hidden="true"></span>${escapeHtml(status.label)} <strong>${counts[status.key]}</strong></span>`).join('');
    }
    const order = { overdue: 0, pending: 1, sent: 2, validation_bp: 3, rejected: 4, completed: 5 };
    const sorted = monthItems.slice().sort((a, b) => (order[a.status] - order[b.status]) || a.opened.localeCompare(b.opened));
    if (els.monthList) {
      els.monthList.innerHTML = sorted.map((item) => {
        const toEmail = Number.isFinite(item.days_to_email) ? `+${item.days_to_email} d` : '';
        const toResponse = Number.isFinite(item.days_to_response) ? `+${item.days_to_response} d` : (Number.isFinite(item.days_waiting) ? `aguardando ${item.days_waiting} d` : '');
        const closed = item.status === 'completed' || item.status === 'rejected';
        return `
          <li class="cm-journey tone-${escapeHtml(item.status)}">
            <div class="cm-journey-id"><strong>${escapeHtml(item.bqr)}</strong><span title="${escapeHtml(item.part_name)}">${escapeHtml(item.marca)} · ${escapeHtml(item.part_name || item.part_number || '-')}</span></div>
            <ol class="cm-steps" aria-label="Linha do tempo de ${escapeHtml(item.bqr)}">
              ${journeyStep('Aberto', item.opened, '', true)}
              ${journeyStep('E-mail', item.email, toEmail, Boolean(item.email))}
              ${journeyStep('Resposta', item.response, toResponse, Boolean(item.response))}
              <li class="cm-step${closed ? ' is-done' : ''}"><b>Status</b><span class="cm-badge tone-${escapeHtml(item.status)}"><span class="cm-dot" aria-hidden="true"></span>${escapeHtml(item.status_label)}</span></li>
            </ol>
          </li>`;
      }).join('');
    }
    els.monthEmpty?.classList.toggle('hidden', monthItems.length > 0 || !key);
  }

  function renderCohort(months, items) {
    if (!els.cohortBody) return;
    const rows = months.slice().reverse().map((key) => {
      const monthItems = items.filter((item) => (item.opened || '').startsWith(key));
      const counts = countByStatus(monthItems);
      const total = monthItems.length;
      const toEmail = average(monthItems.map((item) => item.days_to_email));
      const toResponse = average(monthItems.map((item) => item.days_to_response));
      const cell = (value) => `<td class="text-right${value ? '' : ' is-zero'}">${formatInt(value)}</td>`;
      const dist = total ? STATUSES.filter((status) => counts[status.key]).map((status) => `<span class="tone-${status.key}" style="width:${(counts[status.key] / total) * 100}%" title="${escapeHtml(status.label)}: ${counts[status.key]}"></span>`).join('') : '';
      return `
        <tr data-month="${key}" tabindex="0" class="${key === state.month ? 'is-selected' : ''}" aria-selected="${key === state.month}">
          <td><strong>${monthLabel(key)}</strong></td>
          <td class="text-right"><strong>${formatInt(total)}</strong></td>
          <td><span class="cm-dist" aria-hidden="true">${dist}</span></td>
          ${STATUSES.map((status) => cell(counts[status.key])).join('')}
          <td class="text-right">${total ? `${pct(counts.completed + counts.rejected, total).toLocaleString('pt-BR')}%` : '<span class="is-zero">—</span>'}</td>
          <td class="text-right">${toEmail == null ? '<span class="is-zero">—</span>' : `${toEmail.toLocaleString('pt-BR')} d`}</td>
          <td class="text-right">${toResponse == null ? '<span class="is-zero">—</span>' : `${toResponse.toLocaleString('pt-BR')} d`}</td>
        </tr>`;
    });
    els.cohortBody.innerHTML = rows.join('');
  }

  function renderStatusChart(items, colors) {
    const counts = countByStatus(items);
    replaceChart('status', 'cm-status-chart', {
      type: 'doughnut',
      data: {
        labels: STATUSES.map((status) => status.label),
        datasets: [{ data: STATUSES.map((status) => counts[status.key]), backgroundColor: STATUSES.map((status) => colors.status[status.key]), borderColor: colors.surface, borderWidth: 2, qappPreserveColors: true }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: '62%',
        plugins: {
          legend: { position: 'right', labels: { color: colors.text, usePointStyle: true, boxWidth: 8, boxHeight: 8, padding: 12 } },
          tooltip: { callbacks: { label: (context) => ` ${context.label}: ${context.raw} (${pct(context.raw, items.length).toLocaleString('pt-BR')}%)` } },
        },
      },
    });
  }

  function renderBrandChart(items, colors) {
    const labels = state.brand === 'geral' ? brands : [state.brand];
    replaceChart('brand', 'cm-brand-chart', {
      type: 'bar',
      data: {
        labels,
        datasets: STATUSES.map((status) => ({
          label: status.label,
          data: labels.map((brand) => items.filter((item) => item.marca === brand && item.status === status.key).length),
          backgroundColor: colors.status[status.key],
          borderRadius: 3,
          qappPreserveColors: true,
        })),
      },
      options: {
        indexAxis: 'y',
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { stacked: true, beginAtZero: true, ticks: { color: colors.text, precision: 0 }, grid: { color: colors.grid } },
          y: { stacked: true, ticks: { color: colors.strong, font: { weight: '600' } }, grid: { display: false } },
        },
        plugins: { legend: { position: 'bottom', labels: { color: colors.text, usePointStyle: true, boxWidth: 8, boxHeight: 8 } }, tooltip: { mode: 'index', intersect: false } },
      },
    });
  }

  function renderQueue(items) {
    if (!els.queueBody) return;
    const queue = items
      .filter((item) => item.status === 'overdue' || item.status === 'pending')
      .sort((a, b) => (a.status === b.status ? (a.opened || '9').localeCompare(b.opened || '9') : a.status === 'overdue' ? -1 : 1));
    els.queueBody.innerHTML = queue.slice(0, 50).map((item) => {
      const waiting = Number.isFinite(item.days_waiting) ? `${item.days_waiting} d sem resposta` : (item.opened ? `${Math.max(0, Math.round((today - parseIso(item.opened)) / 86400000))} d desde a abertura` : '—');
      return `
        <tr>
          <td class="cm-code">${escapeHtml(item.bqr)}</td>
          <td>${escapeHtml(item.marca)}</td>
          <td title="${escapeHtml(item.part_name)}"><span class="cm-code">${escapeHtml(item.part_number || '-')}</span> · ${escapeHtml(item.part_name || '-')}</td>
          <td>${escapeHtml(formatDate(item.opened) || '—')}</td>
          <td><span class="cm-badge tone-${escapeHtml(item.status)}"><span class="cm-dot" aria-hidden="true"></span>${escapeHtml(item.status_label)}</span></td>
          <td>${escapeHtml(formatDate(item.email) || '—')}</td>
          <td class="text-right">${escapeHtml(waiting)}</td>
        </tr>`;
    }).join('');
    if (els.queueCount) els.queueCount.textContent = `${formatInt(queue.length)} ${queue.length === 1 ? 'item' : 'itens'}`;
    els.queueEmpty?.classList.toggle('hidden', queue.length > 0);
  }

  // ---------- eventos ----------
  els.period?.addEventListener('change', () => { state.period = els.period.value; state.month = ''; render(); });
  els.brands?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-brand]');
    if (!button) return;
    state.brand = button.dataset.brand;
    renderFilters();
    render();
  });
  const selectMonthRow = (row) => { if (row) { state.month = row.dataset.month; render(); } };
  els.cohortBody?.addEventListener('click', (event) => selectMonthRow(event.target.closest('tr[data-month]')));
  els.cohortBody?.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); selectMonthRow(event.target.closest('tr[data-month]')); }
  });
  const stepMonth = (delta) => {
    const months = periodMonths();
    const index = months.indexOf(state.month);
    if (index < 0) return;
    state.month = months[Math.min(months.length - 1, Math.max(0, index + delta))];
    render();
  };
  els.monthPrev?.addEventListener('click', () => stepMonth(-1));
  els.monthNext?.addEventListener('click', () => stepMonth(1));
  document.addEventListener('qapp:themechange', () => render());

  renderFilters();
  render();
})();
