(() => {
  const root = document.getElementById('scrap-cost-root');
  if (!root) return;

  const canEdit = root.dataset.canEdit === 'true';
  const state = {
    tab: 'debit',
    brand: 'CHERY',
    items: [],
    summary: {},
    settings: {},
    dms: [],
    loading: false,
    searchTimer: null,
  };
  const els = {
    search: document.getElementById('scrap-search'),
    startDate: document.getElementById('scrap-start-date'),
    endDate: document.getElementById('scrap-end-date'),
    refresh: document.getElementById('scrap-refresh'),
    export: document.getElementById('scrap-export'),
    feedback: document.getElementById('scrap-feedback'),
    loading: document.getElementById('scrap-loading'),
    content: document.getElementById('scrap-content'),
    warning: document.getElementById('scrap-data-warning'),
    debitView: document.getElementById('scrap-debit-view'),
    costView: document.getElementById('scrap-cost-view'),
    debitBrand: document.getElementById('scrap-debit-brand'),
    debitContext: document.getElementById('scrap-debit-context'),
    debitRateHead: document.getElementById('scrap-debit-rate-head'),
    debitBody: document.getElementById('scrap-debit-body'),
    tableBody: document.getElementById('scrap-table-body'),
    tableCount: document.getElementById('scrap-table-count'),
    empty: document.getElementById('scrap-empty'),
    statBqrc: document.getElementById('scrap-stat-bqrc'),
    statRecords: document.getElementById('scrap-stat-records'),
    statQty: document.getElementById('scrap-stat-qty'),
    statBase: document.getElementById('scrap-stat-base'),
    statTaxes: document.getElementById('scrap-stat-taxes'),
    statUsd: document.getElementById('scrap-stat-usd'),
    rateIcms: document.getElementById('scrap-rate-icms'),
    rateCofins: document.getElementById('scrap-rate-cofins'),
    ratePis: document.getElementById('scrap-rate-pis'),
    quoteDate: document.getElementById('scrap-quote-date'),
    dollarRate: document.getElementById('scrap-dollar-rate'),
    saveSettings: document.getElementById('scrap-save-settings'),
    importOpen: document.getElementById('scrap-import-open'),
    importModal: document.getElementById('scrap-import-modal'),
    importClose: document.getElementById('scrap-import-close'),
    importCancel: document.getElementById('scrap-import-cancel'),
    importFile: document.getElementById('scrap-import-file'),
    importName: document.getElementById('scrap-import-name'),
    importSubmit: document.getElementById('scrap-import-submit'),
    importStatus: document.getElementById('scrap-import-status'),
  };

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
  const number = (value) => Number(value || 0);
  const brl = (value) => number(value).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  const usd = (value) => `USD ${number(value).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  const decimal = (value, digits = 2) => number(value).toLocaleString('pt-BR', { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const percent = (value) => `${decimal(value, 4).replace(/0+$/, '').replace(/,$/, '')}%`;

  function showFeedback(message = '', type = 'info') {
    els.feedback.className = message ? `alert alert-${type}` : 'hidden alert';
    els.feedback.innerHTML = message
      ? `<span class="material-icons">${type === 'error' ? 'error' : type === 'success' ? 'check_circle' : 'info'}</span><span>${escapeHtml(message)}</span>`
      : '';
  }

  function showImportFeedback(message = '', type = 'info') {
    if (!els.importStatus) return;
    els.importStatus.className = message ? `alert alert-${type}` : 'hidden alert';
    els.importStatus.textContent = message;
  }

  function queryParams() {
    return new URLSearchParams({
      brand: state.brand,
      q: els.search.value.trim(),
      start_date: els.startDate.value,
      end_date: els.endDate.value,
    });
  }

  function renderStats() {
    const summary = state.summary;
    els.statBqrc.textContent = number(summary.bqrc).toLocaleString('pt-BR');
    els.statRecords.textContent = `${number(summary.automatic_bqrc).toLocaleString('pt-BR')} automático(s) · ${number(summary.manual_bqrc).toLocaleString('pt-BR')} manual(is)`;
    els.statQty.textContent = number(summary.quantity).toLocaleString('pt-BR');
    els.statBase.textContent = brl(summary.base_brl);
    els.statTaxes.textContent = brl(summary.taxes_brl);
    els.statUsd.textContent = number(state.settings.usd_brl_rate) > 0
      ? `${usd(summary.taxes_usd)} · taxa ${decimal(state.settings.usd_brl_rate, 4)}`
      : 'Sem cotação';

    const warnings = [];
    if (number(summary.missing_sb9)) warnings.push(`${summary.missing_sb9} linha(s) sem preço na SB9`);
    if (number(summary.missing_sb1)) warnings.push(`${summary.missing_sb1} linha(s) sem IPI na SB1`);
    if (number(summary.unresolved)) warnings.push(`${summary.unresolved} BQRC não localizado na Lista Mestra atual`);
    if (number(summary.automatic_without_dms)) warnings.push(`${summary.automatic_without_dms} descarte(s) do Galpão ignorado(s) por falta de DMS`);
    els.warning.classList.toggle('hidden', !warnings.length);
    els.warning.innerHTML = warnings.length
      ? `<span class="material-icons">warning</span><span>${escapeHtml(warnings.join(' · '))}</span>`
      : '';
  }

  function renderSettings() {
    if (!canEdit) return;
    els.rateIcms.value = number(state.settings.aliquota_icms) || '';
    els.rateCofins.value = number(state.settings.aliquota_cofins) || '';
    els.ratePis.value = number(state.settings.aliquota_pis) || '';
    els.quoteDate.value = state.settings.quote_date || '';
    els.dollarRate.value = number(state.settings.usd_brl_rate) || '';
  }

  function renderDebitNote() {
    const summary = state.summary;
    const rate = number(state.settings.usd_brl_rate);
    const quoteDate = state.settings.quote_date_display || '';
    const brandName = state.brand === 'CHANGAN' ? 'Changan' : 'Chery';
    els.debitBrand.textContent = brandName;
    els.debitContext.textContent = rate > 0 ? `1 USD = ${brl(rate)} · ${quoteDate}` : 'Cadastre a cotação';
    els.debitRateHead.innerHTML = rate > 0
      ? `Conversion rate ${escapeHtml(quoteDate)}<span class="block text-[0.65rem] font-normal">According Brazilian Central Bank</span>`
      : 'Conversion rate';

    const rows = [
      ['IPI', summary.ipi_usd, summary.ipi_brl],
      ['ICMS', summary.icms_usd, summary.icms_brl],
      ['PIS', summary.pis_usd, summary.pis_brl],
      ['COFINS', summary.cofins_usd, summary.cofins_brl],
    ];
    const dmsContent = state.dms.length
      ? state.dms.map((item) => `<span class="mr-3 inline-block font-mono">${escapeHtml(item)}</span>`).join('')
      : '<span class="text-gray-500">No DMS linked to the selected period.</span>';
    els.debitBody.innerHTML = `
      <tr class="intro">
        <td>These were the taxes that CAOA ${brandName} lost due to the scraps of KD parts quality problems that were necessary to recharge the Brazilian government because the parts were deviated from the primary aim that is to produce vehicles.<br>Therefore CAOA ${brandName} can not recover the taxes paid during the nacionalization process.</td>
        <td class="scrap-debit-value font-bold">${usd(summary.taxes_usd)}</td>
        <td class="scrap-debit-value"><span class="float-left">R$</span>${decimal(summary.taxes_brl)}</td>
      </tr>
      ${rows.map(([label, valueUsd, valueBrl]) => `<tr><td>${label}</td><td class="scrap-debit-value">${usd(valueUsd)}</td><td class="scrap-debit-value"><span class="float-left">R$</span>${decimal(valueBrl)}</td></tr>`).join('')}
      <tr><td>Below are the DMS numbers of the parts ordered:</td><td></td><td></td></tr>
      <tr><td class="scrap-debit-dms">${dmsContent}</td><td></td><td></td></tr>
      <tr class="amount"><td class="text-right">AMOUNT</td><td class="scrap-debit-value">${usd(summary.taxes_usd)}</td><td class="scrap-debit-value"><span class="float-left">R$</span>${decimal(summary.taxes_brl)}</td></tr>`;
  }

  function valueCell(value) {
    return `<span class="font-mono tabular-nums">${brl(value)}</span>`;
  }

  function rateCell(value) {
    return `<span class="font-mono tabular-nums">${percent(value)}</span>`;
  }

  function renderCostTable() {
    els.tableCount.textContent = `${state.items.length.toLocaleString('pt-BR')} registro(s)`;
    els.empty.classList.toggle('hidden', state.items.length > 0);
    els.empty.classList.toggle('grid', state.items.length === 0);
    if (!state.items.length) {
      els.tableBody.innerHTML = '';
      return;
    }
    els.tableBody.innerHTML = state.items.map((item) => `
      <tr class="${item.missing_sb9 || item.missing_sb1 ? 'bg-warning/10' : ''}">
        <td>${escapeHtml(item.filial)}</td><td>${escapeHtml(item.data)}</td>
        <td><span class="badge badge-sm ${item.source === 'automatico' ? 'badge-info' : 'badge-outline'}">${item.source === 'automatico' ? 'Autom\u00e1tico' : 'Manual'}</span></td>
        <td class="font-mono font-semibold">${escapeHtml(item.part_number)}</td>
        <td class="max-w-72 overflow-hidden text-ellipsis" title="${escapeHtml(item.part_name)}">${escapeHtml(item.part_name)}</td><td>${escapeHtml(item.modelo || '-')}</td>
        <td class="text-right font-mono">${number(item.quantidade).toLocaleString('pt-BR')}</td><td class="font-mono font-semibold">${escapeHtml(item.bqrc)}</td><td class="font-mono">${escapeHtml(item.dms || '-')}</td>
        <td>${valueCell(item.preco_unitario)}</td><td>${valueCell(item.valor_total)}</td><td>${escapeHtml(item.centro_custo)}</td>
        <td>${rateCell(item.aliq_ipi)}</td><td>${valueCell(item.ipi)}</td><td>${rateCell(item.aliq_icms)}</td><td>${valueCell(item.icms)}</td>
        <td>${rateCell(item.aliq_cofins)}</td><td>${rateCell(item.aliq_pis)}</td><td>${valueCell(item.pis)}</td><td>${valueCell(item.cofins)}</td><td class="font-bold text-error">${valueCell(item.custo_taxas)}</td>
        ${canEdit ? `<td class="sticky right-0 bg-base-100 text-center">${item.delete_allowed
          ? `<button type="button" class="btn btn-ghost btn-sm btn-square text-error" data-scrap-delete="${item.id}" data-scrap-bqrc="${escapeHtml(item.bqrc)}" title="Remover BQRC manual" aria-label="Remover BQRC manual"><span class="material-icons text-base">delete</span></button>`
          : '<span class="badge badge-ghost badge-sm gap-1 whitespace-nowrap"><span class="material-icons text-xs">sync</span>Galpão</span>'}</td>` : ''}
      </tr>`).join('');
  }

  function render() {
    renderStats();
    renderSettings();
    renderDebitNote();
    renderCostTable();
  }

  async function load() {
    if (state.loading) return;
    state.loading = true;
    showFeedback();
    els.loading.classList.remove('hidden');
    els.loading.classList.add('grid');
    els.content.classList.add('hidden');
    els.refresh.disabled = true;
    els.refresh.innerHTML = '<span class="loading loading-spinner loading-xs"></span>';
    try {
      const response = await fetch(`${root.dataset.dataUrl}?${queryParams()}`, { headers: { Accept: 'application/json' } });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível calcular os custos de Scrap.');
      state.items = data.items || [];
      state.summary = data.summary || {};
      state.settings = data.settings || {};
      state.dms = data.dms_numbers || [];
      render();
      els.loading.classList.add('hidden');
      els.loading.classList.remove('grid');
      els.content.classList.remove('hidden');
    } catch (error) {
      showFeedback(error.message, 'error');
    } finally {
      state.loading = false;
      els.refresh.disabled = false;
      els.refresh.innerHTML = '<span class="material-icons text-base">refresh</span>';
    }
  }

  function selectTab(tab) {
    state.tab = tab;
    document.querySelectorAll('[data-scrap-tab]').forEach((button) => {
      const active = button.dataset.scrapTab === tab;
      button.classList.toggle('tab-active', active);
      button.setAttribute('aria-selected', String(active));
    });
    els.debitView.classList.toggle('hidden', tab !== 'debit');
    els.costView.classList.toggle('hidden', tab !== 'cost');
  }

  function selectBrand(brand) {
    if (state.brand === brand) return;
    state.brand = brand;
    document.querySelectorAll('[data-scrap-brand]').forEach((button) => {
      const active = button.dataset.scrapBrand === brand;
      button.classList.toggle('btn-primary', active);
      button.classList.toggle('btn-ghost', !active);
      button.setAttribute('aria-selected', String(active));
    });
    load();
  }

  async function saveSettings() {
    const original = els.saveSettings.innerHTML;
    els.saveSettings.disabled = true;
    els.saveSettings.innerHTML = '<span class="loading loading-spinner loading-xs"></span>Salvando';
    try {
      const response = await fetch(root.dataset.settingsUrl, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          brand: state.brand,
          aliquota_icms: els.rateIcms.value,
          aliquota_cofins: els.rateCofins.value,
          aliquota_pis: els.ratePis.value,
          quote_date: els.quoteDate.value,
          usd_brl_rate: els.dollarRate.value,
        }),
      });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível salvar os parâmetros.');
      await load();
      showFeedback(data.message, 'success');
    } catch (error) {
      showFeedback(error.message, 'error');
    } finally {
      els.saveSettings.disabled = false;
      els.saveSettings.innerHTML = original;
    }
  }

  function openImport() {
    els.importFile.value = '';
    els.importName.textContent = 'Selecionar planilha';
    els.importSubmit.disabled = true;
    showImportFeedback();
    els.importModal.showModal();
  }

  function closeImport() {
    if (els.importModal?.open) els.importModal.close();
  }

  async function submitImport() {
    const file = els.importFile.files?.[0];
    if (!file) return;
    const formData = new FormData();
    formData.append('file', file);
    const original = els.importSubmit.innerHTML;
    els.importSubmit.disabled = true;
    els.importSubmit.innerHTML = '<span class="loading loading-spinner loading-xs"></span>Importando';
    try {
      const response = await fetch(root.dataset.importUrl, { method: 'POST', headers: { Accept: 'application/json' }, body: formData });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Falha ao importar a tabela.');
      closeImport();
      await load();
      const missing = number(data.missing) ? ` ${data.missing} BQRC não localizado(s) foram ignorados.` : '';
      showFeedback(`${data.message}${missing}`, number(data.missing) ? 'warning' : 'success');
    } catch (error) {
      showImportFeedback(error.message, 'error');
    } finally {
      els.importSubmit.disabled = false;
      els.importSubmit.innerHTML = original;
    }
  }

  async function deleteItem(button) {
    const confirmed = window.confirmDialog
      ? await window.confirmDialog(`Remover ${button.dataset.scrapBqrc} dos custos de Scrap?`)
      : window.confirm(`Remover ${button.dataset.scrapBqrc}?`);
    if (!confirmed) return;
    button.disabled = true;
    button.innerHTML = '<span class="loading loading-spinner loading-xs"></span>';
    try {
      const url = root.dataset.deleteUrl.replace(/0$/, button.dataset.scrapDelete);
      const response = await fetch(url, { method: 'DELETE', headers: { Accept: 'application/json' } });
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível remover o BQRC.');
      await load();
      showFeedback(data.message, 'success');
    } catch (error) {
      showFeedback(error.message, 'error');
      button.disabled = false;
      button.innerHTML = '<span class="material-icons text-base">delete</span>';
    }
  }

  document.querySelectorAll('[data-scrap-tab]').forEach((button) => button.addEventListener('click', () => selectTab(button.dataset.scrapTab)));
  document.querySelectorAll('[data-scrap-brand]').forEach((button) => button.addEventListener('click', () => selectBrand(button.dataset.scrapBrand)));
  els.refresh.addEventListener('click', load);
  els.search.addEventListener('input', () => {
    clearTimeout(state.searchTimer);
    state.searchTimer = setTimeout(load, 300);
  });
  [els.startDate, els.endDate].forEach((input) => input.addEventListener('change', load));
  els.export.addEventListener('click', () => { window.location.href = `${root.dataset.exportUrl}?${queryParams()}`; });
  els.tableBody.addEventListener('click', (event) => {
    const button = event.target.closest('[data-scrap-delete]');
    if (button) deleteItem(button);
  });

  if (canEdit) {
    els.saveSettings.addEventListener('click', saveSettings);
    els.importOpen.addEventListener('click', openImport);
    els.importClose.addEventListener('click', closeImport);
    els.importCancel.addEventListener('click', closeImport);
    els.importFile.addEventListener('change', () => {
      const file = els.importFile.files?.[0];
      els.importName.textContent = file?.name || 'Selecionar planilha';
      els.importSubmit.disabled = !file;
      showImportFeedback();
    });
    els.importSubmit.addEventListener('click', submitImport);
  }

  load();
})();
