(() => {
  const root = document.getElementById('line-stop-cost-root');
  if (!root) return;

  const state = { brand: 'CHERY', year: '', quoteDate: '', tab: 'debit', data: null, loading: false };
  const byId = (id) => document.getElementById(id);
  const els = {
    refresh: byId('line-stop-refresh'), year: byId('line-stop-year'), quoteSelect: byId('line-stop-quote-select'),
    quoteDate: byId('line-stop-quote-date'), dollarRate: byId('line-stop-dollar-rate'), saveDollar: byId('line-stop-save-dollar'),
    feedback: byId('line-stop-feedback'), loading: byId('line-stop-loading'), content: byId('line-stop-content'),
    statRecords: byId('line-stop-stat-records'), statTime: byId('line-stop-stat-time'), statPercent: byId('line-stop-stat-percent'),
    statBrl: byId('line-stop-stat-brl'), statUsd: byId('line-stop-stat-usd'), debitContext: byId('line-stop-debit-context'),
    debitRateHead: byId('line-stop-debit-rate-head'), debitBody: byId('line-stop-debit-body'),
    monthlyBody: byId('line-stop-monthly-body'), monthlyFoot: byId('line-stop-monthly-foot'),
    modelHead: byId('line-stop-model-head'), modelBody: byId('line-stop-model-body'), modelFoot: byId('line-stop-model-foot'),
    periodBody: byId('line-stop-period-body'),
  };

  const number = (value) => Number(value || 0);
  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const brl = (value) => number(value).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  const usd = (value) => `USD ${number(value).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  const integer = (value) => number(value).toLocaleString('pt-BR', { maximumFractionDigits: 0 });
  const decimal = (value, digits = 2) => number(value).toLocaleString('pt-BR', { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const percent = (value) => `${decimal(value, 4).replace(/0+$/, '').replace(/,$/, '')}%`;
  const inputValue = (value) => number(value) ? String(number(value)) : '';

  function feedback(message = '', type = 'info') {
    els.feedback.className = message ? `alert alert-${type}` : 'hidden alert';
    els.feedback.innerHTML = message
      ? `<span class="material-icons">${type === 'error' ? 'error' : type === 'success' ? 'check_circle' : 'info'}</span><span>${escapeHtml(message)}</span>`
      : '';
  }

  function setBusy(active) {
    state.loading = active;
    els.loading.classList.toggle('hidden', !active);
    els.content.classList.toggle('hidden', active || !state.data);
    els.refresh.disabled = active;
    els.refresh.innerHTML = active
      ? '<span class="loading loading-spinner loading-xs"></span>Atualizando'
      : '<span class="material-icons text-base">refresh</span>Atualizar';
  }

  function queryString() {
    const params = new URLSearchParams({ brand: state.brand });
    if (state.year) params.set('year', state.year);
    if (state.quoteDate) params.set('quote_date', state.quoteDate);
    return params.toString();
  }

  function renderSelectors() {
    const data = state.data;
    els.year.innerHTML = (data.years || []).map((year) => `<option value="${year}" ${Number(year) === Number(data.year) ? 'selected' : ''}>${year}</option>`).join('');
    state.year = String(data.year);
    const selected = data.selected_quote || null;
    els.quoteSelect.innerHTML = '<option value="">Sem cotação</option>' + (data.quotes || []).map((quote) => (
      `<option value="${escapeHtml(quote.date)}" ${selected && quote.date === selected.date ? 'selected' : ''}>${escapeHtml(quote.date.split('-').reverse().join('/'))} · R$ ${decimal(quote.rate, 4)}</option>`
    )).join('');
    if (selected) {
      state.quoteDate = selected.date;
      els.quoteDate.value = selected.date;
      els.dollarRate.value = selected.rate;
    } else {
      state.quoteDate = '';
      els.quoteDate.value = '';
      els.dollarRate.value = '';
    }
    document.querySelectorAll('[data-line-stop-brand]').forEach((button) => {
      const active = button.dataset.lineStopBrand === state.brand;
      button.classList.toggle('btn-primary', active);
      button.classList.toggle('btn-ghost', !active);
      button.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  }

  function renderStats() {
    const summary = state.data.summary || {};
    els.statRecords.textContent = integer(summary.records);
    els.statTime.textContent = summary.line_stop || '000:00:00';
    els.statPercent.textContent = percent(summary.stop_pct);
    els.statBrl.textContent = brl(summary.quality_cost_brl);
    els.statUsd.textContent = state.data.selected_quote ? usd(summary.quality_cost_usd) : 'Selecione uma cotação';
  }

  function renderDebit() {
    const data = state.data;
    const selected = data.selected_quote;
    const rateLabel = selected ? `R$ ${decimal(selected.rate, 4)}` : '-';
    els.debitContext.textContent = selected ? `Cotação ${selected.date.split('-').reverse().join('/')} · ${rateLabel}` : 'Sem cotação';
    els.debitRateHead.textContent = selected ? `Conversion rate by ${selected.date.split('-').reverse().join('/')}` : 'Conversion rate';
    els.debitBody.innerHTML = (data.months || []).map((row) => `
      <tr>
        <td>${escapeHtml(row.period)}</td>
        <td class="currency">${brl(row.ggf_cost_sqe)}</td>
        <td class="currency">${brl(row.mo_cost_sqe)}</td>
        <td class="currency font-bold">${selected ? usd(row.ttl_quality_stop_usd) : '-'}</td>
        <td class="currency">${rateLabel}</td>
      </tr>`).join('') + `
      <tr class="amount">
        <td>AMOUNT</td>
        <td class="currency">${brl(data.total.ggf_cost_sqe)}</td>
        <td class="currency">${brl(data.total.mo_cost_sqe)}</td>
        <td class="currency">${selected ? usd(data.total.ttl_quality_stop_usd) : '-'}</td>
        <td class="currency">${rateLabel}</td>
      </tr>`;
  }

  function renderMonthly() {
    const data = state.data;
    els.monthlyBody.innerHTML = (data.months || []).map((row) => `
      <tr data-month="${row.month}">
        <td><span class="font-bold">${row.month}</span><span class="block text-xs text-base-content/50">${escapeHtml(row.month_name)}</span></td>
        <td><input data-field="ggf_cost" class="input input-bordered input-xs line-stop-input" type="number" min="0" step="0.01" value="${inputValue(row.ggf_cost)}" placeholder="0,00"></td>
        <td><input data-field="mo_cost" class="input input-bordered input-xs line-stop-input" type="number" min="0" step="0.01" value="${inputValue(row.mo_cost)}" placeholder="0,00"></td>
        <td><input data-field="ttl_produced" class="input input-bordered input-xs line-stop-input" type="number" min="0" step="1" value="${inputValue(row.ttl_produced)}" placeholder="0"></td>
        <td><input data-field="ttl_work_hours" class="input input-bordered input-xs line-stop-input line-stop-input-time font-mono" type="text" value="${row.ttl_work_seconds ? escapeHtml(row.ttl_work_hours) : ''}" placeholder="000:00:00"></td>
        <td><input data-field="produce_meta" class="input input-bordered input-xs line-stop-input" type="number" min="0" step="1" value="${inputValue(row.produce_meta)}" placeholder="0"></td>
        <td><span class="badge badge-error badge-outline font-mono">${escapeHtml(row.sqe_line_stop)}</span><span class="block pt-1 text-[10px] text-base-content/50">${integer(row.bqri_count)} BQRI</span></td>
        <td class="font-bold">${percent(row.stop_pct)}</td>
        <td>${brl(row.ggf_cost_sqe)}</td>
        <td>${brl(row.mo_cost_sqe)}</td>
        <td class="font-black">${brl(row.ttl_quality_stop_cost)}</td>
        <td><button type="button" class="btn btn-primary btn-xs gap-1" data-save-month="${row.month}"><span class="material-icons text-sm">save</span>Salvar</button></td>
      </tr>`).join('');
    els.monthlyFoot.innerHTML = `<tr class="font-black"><td>TOTAL</td><td>${brl(data.total.ggf_cost)}</td><td>${brl(data.total.mo_cost)}</td><td>${integer(data.total.ttl_produced)}</td><td class="font-mono">${escapeHtml(data.total.ttl_work_hours)}</td><td>${integer(data.total.produce_meta)}</td><td class="font-mono">${escapeHtml(data.total.sqe_line_stop)}</td><td>${percent(data.total.stop_pct)}</td><td>${brl(data.total.ggf_cost_sqe)}</td><td>${brl(data.total.mo_cost_sqe)}</td><td>${brl(data.total.ttl_quality_stop_cost)}</td><td></td></tr>`;
  }

  function renderModels() {
    const data = state.data;
    const models = data.models || [];
    if (!models.length) {
      els.modelHead.innerHTML = '<tr><th>Paradas por modelo</th></tr>';
      els.modelBody.innerHTML = '<tr><td class="py-14 text-center text-base-content/50">Nenhuma parada com BQRI e modelo identificado neste período.</td></tr>';
      els.modelFoot.innerHTML = '';
      return;
    }
    const headings = models.map((model) => `<th>${escapeHtml(model)}</th>`).join('');
    els.modelHead.innerHTML = `<tr><th>DATE</th><th colspan="${models.length}">TIME STOP</th><th>TTL</th><th colspan="${models.length}">MODEL PERCENTAGE</th><th colspan="${models.length}">MODEL COST (USD)</th></tr><tr><th>Month</th>${headings}<th>TTL</th>${headings}${headings}</tr>`;
    els.modelBody.innerHTML = (data.model_rows || []).map((row) => {
      const times = models.map((model) => `<td class="time-value">${escapeHtml(row.models[model].duration)}</td>`).join('');
      const percentages = models.map((model) => `<td>${percent(row.models[model].percentage)}</td>`).join('');
      const costs = models.map((model) => `<td>${data.selected_quote ? usd(row.models[model].cost_usd) : '-'}</td>`).join('');
      return `<tr><td class="font-bold">${row.month}</td>${times}<td class="time-value">${escapeHtml(row.total_duration)}</td>${percentages}${costs}</tr>`;
    }).join('');
    const totals = Object.fromEntries(models.map((model) => [model, { seconds: 0, usd: 0 }]));
    (data.model_rows || []).forEach((row) => models.forEach((model) => {
      totals[model].seconds += number(row.models[model].seconds);
      totals[model].usd += number(row.models[model].cost_usd);
    }));
    const totalSeconds = number(data.total.sqe_line_stop_seconds);
    const duration = (seconds) => {
      const total = Math.max(0, Math.round(seconds)); const h = Math.floor(total / 3600); const m = Math.floor((total % 3600) / 60); const s = total % 60;
      return `${String(h).padStart(3, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    };
    els.modelFoot.innerHTML = `<tr class="font-black"><td>TOTAL</td>${models.map((model) => `<td class="font-mono">${duration(totals[model].seconds)}</td>`).join('')}<td class="font-mono">${escapeHtml(data.total.sqe_line_stop)}</td>${models.map((model) => `<td>${percent(totalSeconds ? totals[model].seconds / totalSeconds * 100 : 0)}</td>`).join('')}${models.map((model) => `<td>${data.selected_quote ? usd(totals[model].usd) : '-'}</td>`).join('')}</tr>`;
  }

  function renderPeriods() {
    const data = state.data;
    const groups = [
      { title: 'TRIMESTRES', rows: data.quarters || [] },
      { title: 'SEMESTRES', rows: data.semesters || [] },
      { title: 'TOTAL ANUAL', rows: [data.total] },
    ];
    els.periodBody.innerHTML = groups.map((group) => `<tr><td colspan="9" class="bg-base-200 text-xs font-black tracking-widest text-base-content/60">${group.title}</td></tr>` + group.rows.map((row) => `
      <tr><td class="font-bold">${escapeHtml(row.label)}</td><td>${integer(row.ttl_produced)}</td><td class="font-mono">${escapeHtml(row.ttl_work_hours)}</td><td class="font-mono text-error">${escapeHtml(row.sqe_line_stop)}</td><td>${percent(row.stop_pct)}</td><td>${brl(row.ggf_cost_sqe)}</td><td>${brl(row.mo_cost_sqe)}</td><td class="font-black">${brl(row.ttl_quality_stop_cost)}</td><td>${data.selected_quote ? usd(row.ttl_quality_stop_usd) : '-'}</td></tr>`).join('')).join('');
  }

  function render() {
    renderSelectors(); renderStats(); renderDebit(); renderMonthly(); renderModels(); renderPeriods(); selectTab(state.tab);
  }

  function selectTab(tab) {
    state.tab = tab;
    document.querySelectorAll('[data-line-stop-tab]').forEach((button) => button.classList.toggle('tab-active', button.dataset.lineStopTab === tab));
    document.querySelectorAll('.line-stop-tab-view').forEach((view) => view.classList.toggle('hidden', view.id !== `line-stop-view-${tab}`));
  }

  async function load() {
    if (state.loading) return;
    setBusy(true); feedback();
    try {
      const response = await fetch(`${root.dataset.dataUrl}?${queryString()}`, { headers: { Accept: 'application/json' } });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível calcular os custos de parada.');
      state.data = data; state.brand = data.brand; state.year = String(data.year);
      state.quoteDate = data.selected_quote ? data.selected_quote.date : '';
      render();
    } catch (error) {
      feedback(error.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  async function saveMonth(button) {
    const row = button.closest('tr[data-month]');
    if (!row) return;
    const payload = { brand: state.brand, year: Number(state.year), month: Number(row.dataset.month) };
    row.querySelectorAll('[data-field]').forEach((input) => { payload[input.dataset.field] = input.value; });
    const original = button.innerHTML; button.disabled = true; button.innerHTML = '<span class="loading loading-spinner loading-xs"></span>';
    try {
      const response = await fetch(root.dataset.saveMonthUrl, { method: 'PUT', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(payload) });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Falha ao salvar o mês.');
      await load(); feedback(data.message, 'success');
    } catch (error) {
      feedback(error.message, 'error'); button.disabled = false; button.innerHTML = original;
    }
  }

  async function saveQuote() {
    const quoteDate = els.quoteDate.value; const rate = els.dollarRate.value;
    if (!quoteDate || !rate) { feedback('Informe a data e o valor da cotação.', 'warning'); return; }
    const original = els.saveDollar.innerHTML; els.saveDollar.disabled = true; els.saveDollar.innerHTML = '<span class="loading loading-spinner loading-xs"></span>Salvando';
    try {
      const response = await fetch(root.dataset.dollarUrl, { method: 'PUT', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify({ quote_date: quoteDate, usd_brl_rate: rate }) });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Falha ao salvar a cotação.');
      state.quoteDate = quoteDate; await load(); feedback(data.message, 'success');
    } catch (error) {
      feedback(error.message, 'error');
    } finally {
      els.saveDollar.disabled = false; els.saveDollar.innerHTML = original;
    }
  }

  document.addEventListener('click', (event) => {
    const tab = event.target.closest('[data-line-stop-tab]'); if (tab) selectTab(tab.dataset.lineStopTab);
    const brand = event.target.closest('[data-line-stop-brand]');
    if (brand && brand.dataset.lineStopBrand !== state.brand) { state.brand = brand.dataset.lineStopBrand; load(); }
    const save = event.target.closest('[data-save-month]'); if (save) saveMonth(save);
  });
  els.year.addEventListener('change', () => { state.year = els.year.value; load(); });
  els.quoteSelect.addEventListener('change', () => { state.quoteDate = els.quoteSelect.value; load(); });
  els.refresh.addEventListener('click', load);
  els.saveDollar.addEventListener('click', saveQuote);
  load();
})();
