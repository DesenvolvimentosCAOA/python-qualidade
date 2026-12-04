(function () {
  const root = document.getElementById('sqe-galpao-estoque-root');
  if (!root) return;

  const dataUrl = root.dataset.dataUrl;
  const detailBaseUrl = root.dataset.detailUrlBase;
  const addIdUrl = root.dataset.addIdUrl;
  const exportUrl = root.dataset.exportUrl;
  const isAdmin = root.dataset.isAdmin === 'true';
  const biUrl = root.dataset.biUrl || '';
  const biToken = root.dataset.biToken || '';
  let labels = { aging: {}, approval: {} };
  try { labels = JSON.parse(document.getElementById('ge-labels')?.textContent || '{}'); } catch (_error) { /* rótulos padrão */ }

  const $ = (id) => document.getElementById(id);
  const searchInput = $('estoque-search');
  const marcaFilter = $('estoque-filter-marca');
  const origemFilter = $('estoque-filter-origem');
  const statusFilter = $('estoque-filter-status');
  const orderSelect = $('ge-order');
  const pageSizeSelect = $('estoque-page-size');
  const tableBody = $('estoque-table-body');
  const feedback = $('estoque-feedback');
  const chipsEl = $('ge-chips');
  const detailModal = $('estoque-detail-modal');
  const detailContent = $('estoque-detail-content');
  const detailBadge = $('estoque-detail-id-badge');
  const addIdModal = $('estoque-add-id-modal');

  const AGING_TONES = { '0-30': 'neutral', '31-60': 'success', '61-90': 'warning', '90+': 'error', sem: 'muted' };
  const APPROVAL_TONES = { aprovado: 'success', aguardando: 'warning', cancelado: 'error', naoaplica: 'muted' };
  const SELECT_FILTERS = [
    { key: 'origem', el: origemFilter, label: 'Origem' },
    { key: 'marca', el: marcaFilter, label: 'Marca' },
    { key: 'status_bqr', el: statusFilter, label: 'Status do BQR' },
  ];

  const state = {
    page: 1,
    perPage: 20,
    pages: 1,
    total: 0,
    aging: '',
    aprovacao: '',
    order: 'recentes',
  };
  let searchTimer = null;
  let requestToken = 0;

  // ---------- utilidades ----------
  function formatNumber(value) {
    try { return new Intl.NumberFormat('pt-BR').format(Number(value) || 0); } catch (_error) { return String(value || 0); }
  }
  function safeText(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function emptyText(value) {
    const text = String(value == null ? '' : value).trim();
    return text || '—';
  }
  function hasText(value) {
    return String(value == null ? '' : value).trim() !== '';
  }
  async function copyText(text) {
    if (navigator.clipboard?.writeText) { await navigator.clipboard.writeText(text); return; }
    const probe = document.createElement('textarea');
    probe.value = text;
    probe.setAttribute('readonly', 'true');
    probe.style.position = 'absolute';
    probe.style.left = '-9999px';
    document.body.appendChild(probe);
    probe.select();
    document.execCommand('copy');
    probe.remove();
  }
  function notify(kind, message) {
    if (window.showToast) { window.showToast(kind, message); return; }
    setFeedback(message, kind === 'error' ? 'error' : 'success');
  }
  function setFeedback(message, type) {
    if (!feedback) return;
    if (!message) { feedback.className = 'estoque-feedback hidden alert'; feedback.textContent = ''; return; }
    const alertType = type === 'error' ? 'alert-error' : type === 'success' ? 'alert-success' : 'alert-info';
    feedback.className = `estoque-feedback alert ${alertType}`;
    feedback.textContent = message;
  }

  // ---------- selos ----------
  function badge(tone, icon, label, title) {
    return `<span class="ge-badge tone-${tone}"${title ? ` title="${safeText(title)}"` : ''}><i class="bi ${icon}" aria-hidden="true"></i>${safeText(label)}</span>`;
  }
  function marcaBadge(item) {
    const label = String(item?.marca_label || '').trim();
    if (!label) return '';
    const key = String(item?.marca_key || '').toLowerCase();
    const tone = key === 'chery' ? 'error' : key === 'changan' ? 'info' : key === 'nacional' ? 'success' : 'muted';
    return badge(tone, 'bi-tag-fill', label, 'Marca');
  }
  function origemBadge(item) {
    const label = String(item?.origem_label || '').trim();
    return label ? badge('muted', 'bi-signpost-split-fill', label, 'Origem') : '';
  }
  function approvalBadge(item) {
    if (!item?.is_reposicao) return '';
    const tone = String(item?.approval_status_tone || '').toLowerCase();
    const label = String(item?.approval_status_label || '').trim() || 'Aguardando';
    if (tone === 'approved') return badge('success', 'bi-check-circle-fill', label, 'Status DMS');
    if (tone === 'cancelled') return badge('error', 'bi-x-circle-fill', label, 'Status DMS');
    return badge('warning', 'bi-clock-fill', label, 'Status DMS');
  }
  function statusBadge(item, customLabel) {
    const cancelled = Boolean(item?.is_cancelado) || String(item?.status_registro || '').toUpperCase() === 'CANCELADO';
    const label = customLabel || (cancelled ? 'Cancelado' : 'Ativo');
    return cancelled ? badge('error', 'bi-x-circle-fill', label) : badge('success', 'bi-check-circle-fill', label);
  }
  function bqrBadges(item) {
    const badges = [marcaBadge(item), origemBadge(item)];
    if (item?.is_reposicao) {
      badges.push(approvalBadge(item));
      if (item?.is_cancelado) badges.push(statusBadge(item, 'BQR cancelado'));
    } else {
      badges.push(statusBadge(item));
    }
    return badges.filter(Boolean).join('');
  }
  function modelBadge(item) {
    const model = String(item?.modelo_versao || '').trim();
    return model
      ? `<span class="ge-model" title="Modelo / versão"><i class="bi bi-car-front" aria-hidden="true"></i>${safeText(model)}</span>`
      : '<span class="ge-model is-empty"><i class="bi bi-car-front" aria-hidden="true"></i>Modelo não informado</span>';
  }
  function coletadoBadge(value) {
    const text = String(value || '').trim().toUpperCase();
    if (!text) return '<span class="ge-muted">—</span>';
    if (text === 'SIM') return badge('success', 'bi-check2', 'SIM');
    if (text === 'NAO') return badge('muted', 'bi-dash', 'NÃO');
    return badge('muted', 'bi-dot', text);
  }
  function agingBadge(item) {
    const days = item?.aging_dias;
    if (days == null) return '<span class="ge-muted">—</span>';
    return badge(AGING_TONES[item.aging_faixa] || 'neutral', 'bi-hourglass-split', `${formatNumber(days)} d`, labels.aging?.[item.aging_faixa] || 'Aging');
  }
  function rowTone(item) {
    const tone = String(item?.approval_status_tone || '').toLowerCase();
    if (item?.is_cancelado || tone === 'cancelled') return 'error';
    if (tone === 'approved') return 'success';
    return '';
  }

  // ---------- estado / URL ----------
  function currentParams(includePaging = true) {
    const params = new URLSearchParams();
    const q = (searchInput?.value || '').trim();
    if (q) params.set('q', q);
    SELECT_FILTERS.forEach(({ key, el }) => { if (el?.value) params.set(key, el.value); });
    if (state.aging) params.set('aging', state.aging);
    if (state.aprovacao) params.set('aprovacao', state.aprovacao);
    if (state.order !== 'recentes') params.set('ordem', state.order);
    if (includePaging) {
      params.set('page', String(state.page));
      params.set('per_page', String(state.perPage));
    }
    return params;
  }

  function restoreFromUrl() {
    const params = new URLSearchParams(window.location.search);
    if (searchInput && params.get('q')) searchInput.value = params.get('q');
    SELECT_FILTERS.forEach(({ key, el }) => {
      const value = params.get(key) || '';
      if (el && Array.from(el.options).some((option) => option.value === value)) el.value = value;
    });
    state.aging = labels.aging?.[params.get('aging')] ? params.get('aging') : '';
    state.aprovacao = labels.approval?.[params.get('aprovacao')] ? params.get('aprovacao') : '';
    const order = params.get('ordem') || 'recentes';
    if (orderSelect && Array.from(orderSelect.options).some((option) => option.value === order)) {
      orderSelect.value = order;
      state.order = order;
    }
    const perPage = Number(params.get('per_page') || 20);
    if ([10, 20, 50, 100].includes(perPage)) state.perPage = perPage;
    if (pageSizeSelect) pageSizeSelect.value = String(state.perPage);
    state.page = Math.max(1, Number(params.get('page') || 1) || 1);
  }

  function syncUrl() {
    const params = currentParams(false);
    if (state.page > 1) params.set('page', String(state.page));
    if (state.perPage !== 20) params.set('per_page', String(state.perPage));
    const query = params.toString();
    const next = `${window.location.pathname}${query ? `?${query}` : ''}`;
    if (next !== `${window.location.pathname}${window.location.search}`) window.history.replaceState(window.history.state, '', next);
  }

  // ---------- render ----------
  function renderSummary(summary, total) {
    const items = Number(summary?.total_rows || 0);
    $('estoque-total').textContent = formatNumber(items);
    $('estoque-pecas').textContent = formatNumber(summary?.piece_quantity || 0);
    $('estoque-transferencias').textContent = formatNumber(summary?.transfer_rows || 0);
    $('ge-kpi-collected').textContent = formatNumber(summary?.collected_rows || 0);
    $('ge-kpi-collected-sub').textContent = `${items ? Math.round((Number(summary?.collected_rows || 0) / items) * 100) : 0}% dos itens`;
    $('ge-kpi-addressed').textContent = formatNumber(summary?.addressed_rows || 0);
    $('ge-kpi-addressed-sub').textContent = `${formatNumber(items - Number(summary?.addressed_rows || 0))} sem endereço`;
    $('ge-kpi-cancelled').textContent = Number(summary?.cancelled_rows || 0)
      ? `${formatNumber(summary.cancelled_rows)} com BQR cancelado`
      : 'registros consolidados';
    const avg = summary?.aging_avg;
    $('ge-kpi-aging').textContent = avg == null ? '—' : `${Number(avg).toLocaleString('pt-BR')} d`;
    $('ge-kpi-aging-sub').textContent = summary?.aging_max == null ? 'dias desde a coleta' : `maior aging: ${formatNumber(summary.aging_max)} d`;
    $('ge-head-meta').textContent = `${formatNumber(total)} ${total === 1 ? 'item' : 'itens'} · ${formatNumber(summary?.piece_quantity || 0)} peças`;
    renderDistribution('ge-aging-bar', 'ge-aging-legend', summary?.aging_buckets || {}, labels.aging || {}, AGING_TONES, 'aging');
    renderDistribution('ge-approval-bar', 'ge-approval-legend', summary?.approval_buckets || {}, labels.approval || {}, APPROVAL_TONES, 'aprovacao');
  }

  function renderDistribution(barId, legendId, buckets, names, tones, filterKey) {
    const bar = $(barId);
    const legend = $(legendId);
    if (!bar || !legend) return;
    const entries = Object.keys(names).map((key) => ({ key, label: names[key], count: Number(buckets[key] || 0), tone: tones[key] || 'neutral' }));
    const total = entries.reduce((sum, entry) => sum + entry.count, 0);
    const selected = state[filterKey];
    bar.classList.toggle('has-selection', Boolean(selected));
    bar.innerHTML = total ? entries.filter((entry) => entry.count).map((entry) => `
      <button type="button" class="tone-${entry.tone}${selected === entry.key ? ' is-active' : ''}" style="width:${(entry.count / total) * 100}%" data-filter="${filterKey}" data-value="${entry.key}" title="${safeText(entry.label)}: ${formatNumber(entry.count)}" aria-label="Filtrar ${safeText(entry.label)} (${formatNumber(entry.count)})"></button>`).join('') : '';
    legend.innerHTML = entries.map((entry) => `
      <button type="button" class="tone-${entry.tone}${selected === entry.key ? ' is-active' : ''}" data-filter="${filterKey}" data-value="${entry.key}" aria-pressed="${selected === entry.key}">
        <span class="ge-dot" aria-hidden="true"></span>${safeText(entry.label)} <strong>${formatNumber(entry.count)}</strong>
      </button>`).join('');
  }

  function renderChips() {
    if (!chipsEl) return;
    const chips = [];
    const q = (searchInput?.value || '').trim();
    if (q) chips.push({ key: 'q', label: `Busca: ${q}` });
    SELECT_FILTERS.forEach(({ key, el, label }) => {
      if (el?.value) chips.push({ key, label: `${label}: ${el.options[el.selectedIndex]?.text || el.value}` });
    });
    if (state.aging) chips.push({ key: 'aging', label: `Aging: ${labels.aging?.[state.aging] || state.aging}` });
    if (state.aprovacao) chips.push({ key: 'aprovacao', label: `Validação: ${labels.approval?.[state.aprovacao] || state.aprovacao}` });
    chipsEl.classList.toggle('hidden', !chips.length);
    chipsEl.innerHTML = chips.map((chip) => `
      <button type="button" class="ge-chip" data-chip="${chip.key}" aria-label="Remover filtro ${safeText(chip.label)}" title="Remover filtro"><span>${safeText(chip.label)}</span><i class="bi bi-x" aria-hidden="true"></i></button>`).join('')
      + (chips.length ? '<button type="button" class="ge-chip-clear" data-chip="all">Limpar tudo</button>' : '');
  }

  function renderRows(items) {
    if (!tableBody) return;
    if (!items.length) {
      tableBody.innerHTML = `<tr><td colspan="10" class="ge-empty-cell"><i class="bi bi-inbox" aria-hidden="true"></i> Nenhum registro encontrado. Ajuste a busca ou os filtros.</td></tr>`;
      return;
    }
    tableBody.innerHTML = items.map((item) => {
      const tone = rowTone(item);
      return `
      <tr class="${tone ? `ge-row-tone tone-${tone}` : ''}">
        <td class="ge-col-action">
          <button class="btn btn-ghost btn-xs btn-square ge-view-btn estoque-view-btn" type="button" data-id="${safeText(item.id)}" title="Visualizar item" aria-label="Visualizar ${safeText(item.bqr || `item ${item.id}`)}"><i class="bi bi-eye" aria-hidden="true"></i></button>
        </td>
        <td class="ge-col-bqr">
          <div class="ge-stack"><span class="ge-code">${safeText(emptyText(item.bqr))}</span><div class="ge-badges">${bqrBadges(item)}</div></div>
        </td>
        <td><div class="ge-stack">${modelBadge(item)}<span class="ge-code">${safeText(emptyText(item.part_number))}</span></div></td>
        <td title="${safeText(item.part_name || '')}"><span class="ge-text">${safeText(emptyText(item.part_name))}</span></td>
        <td class="text-center"><span class="ge-qty">${safeText(formatNumber(item.qtde))}</span></td>
        <td title="${safeText(item.endereco || '')}">${hasText(item.endereco) ? `<span class="ge-text ge-code">${safeText(item.endereco)}</span>` : '<span class="ge-muted">Sem endereço</span>'}</td>
        <td>${coletadoBadge(item.coletado)}</td>
        <td><div class="ge-stack"><span>${safeText(emptyText(item.data_coleta))}</span>${agingBadge(item)}</div></td>
        <td title="${safeText(item.descricao_problema || '')}"><span class="ge-text">${safeText(item.is_reposicao ? emptyText(item.descricao_problema) : '—')}</span></td>
        <td title="${safeText(item.obs_transferencia || '')}"><span class="ge-text">${safeText(emptyText(item.obs_transferencia))}</span></td>
      </tr>`;
    }).join('');
  }

  function updatePagination() {
    $('estoque-page-label').textContent = `${state.page} / ${state.pages}`;
    $('estoque-first').disabled = state.page <= 1;
    $('estoque-prev').disabled = state.page <= 1;
    $('estoque-next').disabled = state.page >= state.pages;
    $('estoque-last').disabled = state.page >= state.pages;
    const from = state.total ? ((state.page - 1) * state.perPage) + 1 : 0;
    const to = state.total ? Math.min(state.page * state.perPage, state.total) : 0;
    $('estoque-result-label').textContent = `${formatNumber(state.total)} registro${state.total === 1 ? '' : 's'} encontrado${state.total === 1 ? '' : 's'}`;
    $('estoque-range-label').textContent = `Exibindo ${formatNumber(from)}-${formatNumber(to)} de ${formatNumber(state.total)}`;
  }

  async function loadData() {
    const token = ++requestToken;
    const url = new URL(dataUrl, window.location.origin);
    url.search = currentParams(true).toString();
    setFeedback('', 'info');
    renderChips();
    syncUrl();
    tableBody.innerHTML = '<tr><td colspan="10" class="ge-empty-cell"><span class="loading loading-spinner loading-sm text-primary"></span> Carregando estoque...</td></tr>';
    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const type = response.headers.get('content-type') || '';
      if (!type.includes('application/json')) throw new Error('Sessão expirada. Atualize a página e entre novamente.');
      const payload = await response.json();
      if (token !== requestToken) return;
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar estoque.');
      state.total = Number(payload.total || 0);
      state.pages = Number(payload.pages || 1);
      if (state.page > state.pages) { state.page = state.pages; loadData(); return; }
      renderSummary(payload.summary || {}, state.total);
      renderRows(payload.items || []);
      updatePagination();
    } catch (error) {
      if (token !== requestToken) return;
      tableBody.innerHTML = '<tr><td colspan="10" class="ge-empty-cell text-error">Falha ao carregar o estoque.</td></tr>';
      setFeedback(error.message || 'Falha ao carregar o estoque.', 'error');
    }
  }

  function reload(resetPage = true) {
    if (resetPage) state.page = 1;
    loadData();
  }

  // ---------- detalhe ----------
  function detailField(label, value) {
    return `<div><dt>${safeText(label)}</dt><dd class="${hasText(value) ? '' : 'is-empty'}">${safeText(hasText(value) ? value : 'Não informado')}</dd></div>`;
  }

  async function openDetail(id) {
    if (detailBadge) { detailBadge.classList.add('hidden'); detailBadge.textContent = ''; }
    detailContent.innerHTML = '<div class="grid min-h-64 place-items-center text-center"><div><span class="loading loading-spinner loading-lg text-primary"></span><p class="mt-3 text-sm text-base-content/55">Carregando dados do BQR...</p></div></div>';
    if (detailModal?.showModal && !detailModal.open) detailModal.showModal();
    try {
      const response = await fetch(`${detailBaseUrl}/${id}/detail`, { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar detalhe do item.');
      const item = payload.item || {};
      const tone = rowTone(item) || 'neutral';
      const problem = item.is_reposicao ? item.descricao_problema : '';
      const bqr = String(item.bqr || '').trim();
      $('ge-detail-title').textContent = bqr ? `BQR ${bqr}` : 'Visualização do BQR';
      detailContent.innerHTML = `
        <section class="ge-detail-summary tone-${tone}">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="ge-badges" style="max-width:none">${bqrBadges(item)}</div>
            <span class="ge-muted">Registro #${safeText(item.id)}${bqr ? ` <button type="button" class="ge-copy" data-copy="${safeText(bqr)}" title="Copiar BQR" aria-label="Copiar BQR"><i class="bi bi-copy" aria-hidden="true"></i></button>` : ''}</span>
          </div>
          <h4>${safeText(emptyText(item.part_name))}</h4>
          <div class="flex flex-wrap items-center gap-2">
            ${modelBadge(item)}
            <span class="ge-badge tone-muted"><i class="bi bi-upc-scan" aria-hidden="true"></i><span class="ge-code">${safeText(emptyText(item.part_number))}</span></span>
            ${item.tipo ? badge('muted', 'bi-box-seam', item.tipo, 'Tipo') : ''}
          </div>
          <dl class="ge-detail-metrics">
            <div><dt>Quantidade</dt><dd>${safeText(formatNumber(item.qtde))}<small>peça(s)</small></dd></div>
            <div><dt>Endereço</dt><dd>${safeText(emptyText(item.endereco))}<small>posição atual</small></dd></div>
            <div><dt>Aging</dt><dd>${agingBadge(item)}<small>${safeText(labels.aging?.[item.aging_faixa] || 'desde a coleta')}</small></dd></div>
            <div><dt>Coletado</dt><dd>${coletadoBadge(item.coletado)}<small>${safeText(emptyText(item.data_coleta))}</small></dd></div>
          </dl>
        </section>
        <div class="ge-detail-grid">
          <section class="ge-detail-card is-wide">
            <header><i class="bi bi-exclamation-octagon" aria-hidden="true"></i>Descrição do problema</header>
            <p class="${hasText(problem) ? '' : 'is-empty'}">${safeText(hasText(problem) ? problem : (item.is_reposicao ? 'Não informado' : 'Não aplicável para esta origem'))}</p>
          </section>
          <section class="ge-detail-card">
            <header><i class="bi bi-diagram-3" aria-hidden="true"></i>Registro</header>
            <dl>
              ${detailField('Origem', item.origem_label)}
              ${detailField('Status do registro', item.status_label || item.status_registro || 'Ativo')}
              ${detailField('Status de aprovação', item.is_reposicao ? (item.approval_status_label || 'Aguardando') : 'Não aplicável')}
              ${detailField('Marca', item.marca_label)}
            </dl>
          </section>
          <section class="ge-detail-card">
            <header><i class="bi bi-arrow-left-right" aria-hidden="true"></i>Movimentação</header>
            <dl>
              ${detailField('Observação de transferência', item.obs_transferencia)}
              ${detailField('Data de coleta', item.data_coleta)}
            </dl>
          </section>
        </div>`;
      if (detailBadge && bqr) {
        const badgeLabel = item.is_reposicao ? (item.approval_status_label || item.status_label || 'Aguardando') : (item.status_label || 'Ativo');
        detailBadge.textContent = `${badgeLabel}${item.is_cancelado && item.is_reposicao ? ' · BQR cancelado' : ''}`;
        detailBadge.classList.remove('hidden');
      }
    } catch (error) {
      detailContent.innerHTML = `<div class="alert alert-error"><i class="bi bi-exclamation-circle" aria-hidden="true"></i><span>${safeText(error.message || 'Falha ao carregar detalhe.')}</span></div>`;
    }
  }

  async function addId() {
    try {
      const response = await fetch(addIdUrl, { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify({}) });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao adicionar ID.');
      notify('success', payload.message || 'ID adicionado com sucesso.');
      addIdModal?.close?.();
      reload();
    } catch (error) {
      setFeedback(error.message || 'Falha ao adicionar ID.', 'error');
    }
  }

  // ---------- eventos ----------
  tableBody?.addEventListener('click', (event) => {
    const button = event.target.closest('.estoque-view-btn');
    const id = Number(button?.dataset.id || 0);
    if (id) openDetail(id);
  });
  detailContent?.addEventListener('click', async (event) => {
    const copy = event.target.closest('[data-copy]');
    if (!copy) return;
    try { await copyText(copy.dataset.copy || ''); notify('success', 'BQR copiado.'); } catch (_error) { notify('error', 'Não foi possível copiar.'); }
  });
  searchInput?.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => reload(), 250);
  });
  SELECT_FILTERS.forEach(({ el }) => el?.addEventListener('change', () => reload()));
  orderSelect?.addEventListener('change', () => { state.order = orderSelect.value; reload(); });
  pageSizeSelect?.addEventListener('change', () => { state.perPage = parseInt(pageSizeSelect.value || '20', 10); reload(); });
  root.addEventListener('click', (event) => {
    const target = event.target.closest('[data-filter]');
    if (!target) return;
    const key = target.dataset.filter;
    state[key] = state[key] === target.dataset.value ? '' : target.dataset.value;
    reload();
  });
  chipsEl?.addEventListener('click', (event) => {
    const chip = event.target.closest('[data-chip]');
    if (!chip) return;
    const key = chip.dataset.chip;
    if (key === 'q' || key === 'all') { if (searchInput) searchInput.value = ''; }
    SELECT_FILTERS.forEach((filter) => { if ((key === filter.key || key === 'all') && filter.el) filter.el.value = ''; });
    if (key === 'aging' || key === 'all') state.aging = '';
    if (key === 'aprovacao' || key === 'all') state.aprovacao = '';
    reload();
  });
  $('estoque-clear-filters')?.addEventListener('click', () => {
    if (searchInput) searchInput.value = '';
    SELECT_FILTERS.forEach(({ el }) => { if (el) el.value = ''; });
    state.aging = '';
    state.aprovacao = '';
    reload();
  });
  $('ge-refresh')?.addEventListener('click', () => loadData());
  $('estoque-first')?.addEventListener('click', () => { if (state.page > 1) { state.page = 1; loadData(); } });
  $('estoque-prev')?.addEventListener('click', () => { if (state.page > 1) { state.page -= 1; loadData(); } });
  $('estoque-next')?.addEventListener('click', () => { if (state.page < state.pages) { state.page += 1; loadData(); } });
  $('estoque-last')?.addEventListener('click', () => { if (state.page < state.pages) { state.page = state.pages; loadData(); } });
  $('estoque-export-filtered-btn')?.addEventListener('click', () => {
    // Exporta todos os registros filtrados (sem paginação), na ordem escolhida.
    const url = new URL(exportUrl, window.location.origin);
    url.search = currentParams(false).toString();
    window.location.href = url.toString();
  });
  $('estoque-export-all-btn')?.addEventListener('click', () => { window.location.href = exportUrl; });
  $('estoque-copy-bi-btn')?.addEventListener('click', async () => {
    if (!biUrl) { notify('error', 'Link do BI indisponível para esta tabela.'); return; }
    const url = new URL(biUrl, window.location.origin);
    if (biToken) url.searchParams.set('token', biToken);
    try { await copyText(url.toString()); notify('success', 'Link do BI copiado para a área de transferência.'); } catch (_error) { notify('error', 'Não foi possível copiar o link do BI.'); }
  });
  if (isAdmin) {
    $('estoque-add-id-confirm')?.addEventListener('click', addId);
    $('estoque-add-id-cancel')?.addEventListener('click', () => addIdModal?.close?.());
  }

  restoreFromUrl();
  loadData();
})();
