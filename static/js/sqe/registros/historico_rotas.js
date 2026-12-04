// SQE › Registros › Histórico - Registro de Rotas (antes: aba "Registros de Rotas" do Cadastro - Rotas).
(() => {
  const root = document.getElementById('hr-root');
  if (!root) return;

  const byId = (id) => document.getElementById(id);
  const els = {
    filters: byId('hr-filters'), de: byId('hr-de'), ate: byId('hr-ate'), predio: byId('hr-predio'), status: byId('hr-status'),
    search: byId('hr-search'), clear: byId('hr-clear'), refresh: byId('hr-refresh'), body: byId('hr-body'), state: byId('hr-state'),
    count: byId('hr-count'), total: byId('hr-kpi-total'), running: byId('hr-kpi-running'), ok: byId('hr-kpi-ok'), ng: byId('hr-kpi-ng'),
    auto: byId('hr-kpi-auto'), hours: byId('hr-kpi-hours'), pieces: byId('hr-kpi-pieces'),
  };
  const state = { records: [], permissions: {}, request: 0 };
  const DEFAULT_DAYS = Number(root.dataset.defaultDays || 30);

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const normalize = (value) => String(value || '').trim().toLocaleUpperCase('pt-BR');
  const fmtInt = (value) => Number(value || 0).toLocaleString('pt-BR');
  // tempo_gasto é gravado em horas decimais (4 casas = 0,36 s): arredondar para o segundo recupera o valor exato.
  const toSeconds = (hours) => Math.round((Number(hours) || 0) * 3600);
  const fmtSeconds = (total) => {
    const seconds = Math.max(0, Math.round(total));
    const pad = (value, size) => String(value).padStart(size, '0');
    return `${pad(Math.floor(seconds / 3600), 3)}:${pad(Math.floor((seconds % 3600) / 60), 2)}:${pad(seconds % 60, 2)}`;
  };
  const fmtHours = (value) => (value === null || value === undefined || value === '' ? '-' : fmtSeconds(toSeconds(value)));
  const toast = (kind, message) => {
    if (typeof window.showToast === 'function') window.showToast(kind, message, kind === 'error' ? 6000 : 3500);
  };
  const iso = (value) => `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(value.getDate()).padStart(2, '0')}`;

  async function requestJson(url, options = {}) {
    const response = await fetch(url, { ...options, headers: { Accept: 'application/json', ...(options.headers || {}) } });
    const isJson = (response.headers.get('content-type') || '').includes('application/json');
    const data = isJson ? await response.json().catch(() => ({})) : {};
    if (!isJson) {
      throw new Error(response.status === 403
        ? 'Você não possui permissão para esta operação.'
        : 'Resposta inesperada do servidor. Recarregue a página e tente novamente.');
    }
    if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível concluir a operação.');
    return data;
  }

  async function confirmAction(message) {
    if (typeof window.confirmDialog === 'function') return window.confirmDialog(message);
    toast('error', 'Confirmação indisponível. Recarregue a página.');
    return false;
  }

  function situationBadge(value) {
    const tone = { OK: 'badge-success', NG: 'badge-error', 'Em andamento': 'badge-warning' }[value] || 'badge-ghost';
    const label = value === 'Não informado' ? 'Encerrada automaticamente' : value;
    return `<span class="badge badge-sm whitespace-nowrap ${tone}">${escapeHtml(label || '-')}</span>`;
  }

  function filtered() {
    const query = normalize(els.search.value);
    const status = els.status.value;
    const predio = els.predio.value;
    return state.records.filter((item) => (!status || item.situacao === status)
      && (!predio || item.predio === predio)
      && (!query || normalize([
        item.id_rota, item.colaborador, item.part_number, item.part_name, item.modelo, item.predio, item.observacao, item.turno,
      ].join(' ')).includes(query)));
  }

  function renderKpis(items) {
    const count = (situacao) => items.filter((item) => item.situacao === situacao).length;
    const closed = items.filter((item) => item.data_fim);
    const sum = (key) => closed.reduce((total, item) => total + (Number(item[key]) || 0), 0);
    els.total.textContent = fmtInt(items.length);
    els.running.textContent = fmtInt(count('Em andamento'));
    els.ok.textContent = fmtInt(count('OK'));
    els.ng.textContent = fmtInt(count('NG'));
    els.auto.textContent = fmtInt(count('Não informado'));
    els.hours.textContent = fmtSeconds(closed.reduce((total, item) => total + toSeconds(item.tempo_gasto), 0));
    els.pieces.textContent = `${fmtInt(sum('qtd_ok'))} / ${fmtInt(sum('qtd_ng'))}`;
  }

  function render() {
    const items = filtered();
    const canDelete = Boolean(state.permissions.can_delete);
    els.body.innerHTML = items.map((item) => `
      <tr class="hover">
        <td class="whitespace-nowrap"><strong class="font-mono text-primary">${escapeHtml(item.id_rota)}</strong><span class="block text-[10px] text-base-content/40">#${item.id}</span></td>
        <td>${situationBadge(item.situacao)}</td>
        <td class="min-w-[12rem]">${escapeHtml(item.colaborador || '-')}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.turno || '-')}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.predio || '-')}</td>
        <td class="whitespace-nowrap">${escapeHtml(item.modelo || '-')}</td>
        <td class="whitespace-nowrap"><span class="font-mono text-xs font-bold">${escapeHtml(item.part_number || '-')}</span><span class="block max-w-[14rem] truncate text-xs text-base-content/55" title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || '')}</span></td>
        <td class="whitespace-nowrap tabular-nums">${escapeHtml(item.data_inicio_display || '-')}</td>
        <td class="whitespace-nowrap tabular-nums">${escapeHtml(item.data_fim_display || '-')}</td>
        <td class="text-right font-mono">${fmtHours(item.tempo_gasto)}</td>
        <td class="text-right font-bold">${item.data_fim ? fmtInt(item.qtd_ok) : '-'}</td>
        <td class="text-right font-bold ${Number(item.qtd_ng) > 0 ? 'text-error' : ''}">${item.data_fim ? fmtInt(item.qtd_ng) : '-'}</td>
        <td class="hr-obs text-xs">${escapeHtml(item.observacao || '')}</td>
        <td class="text-right">${canDelete
          ? `<button type="button" class="btn btn-ghost btn-sm btn-square text-error" data-delete-record="${item.id}" title="Excluir registro" aria-label="Excluir registro ${item.id} da rota ${escapeHtml(item.id_rota)}"><span class="material-icons text-base">delete</span></button>`
          : '<span class="text-xs text-base-content/40">-</span>'}</td>
      </tr>`).join('');
    renderKpis(items);
    els.count.textContent = `${fmtInt(items.length)} de ${fmtInt(state.records.length)} registro(s) no período`;
    const empty = items.length === 0;
    els.state.classList.toggle('hidden', !empty);
    if (empty) els.state.textContent = state.records.length ? 'Nenhum registro corresponde aos filtros.' : 'Nenhum registro de rota no período.';
  }

  async function load() {
    const request = ++state.request;
    els.body.innerHTML = '';
    els.count.textContent = 'Carregando...';
    els.state.classList.remove('hidden');
    els.state.innerHTML = '<span class="loading loading-spinner loading-md text-primary"></span><p class="mt-2">Carregando registros...</p>';
    try {
      const params = new URLSearchParams({ de: els.de.value, ate: els.ate.value });
      const data = await requestJson(`${root.dataset.dataUrl}?${params}`);
      if (request !== state.request) return;
      state.records = data.items || [];
      state.permissions = data.permissions || {};
      els.de.value = data.de || els.de.value;
      els.ate.value = data.ate || els.ate.value;
      render();
    } catch (error) {
      if (request !== state.request) return;
      state.records = [];
      els.count.textContent = '—';
      els.state.textContent = error.message;
      toast('error', error.message);
    }
  }

  async function deleteRecord(recordId) {
    const item = state.records.find((record) => String(record.id) === String(recordId));
    if (!item) return;
    const message = `Excluir definitivamente o registro #${item.id} da rota ${item.id_rota} `
      + `(${item.colaborador || '-'}, início ${item.data_inicio_display || '-'})? Esta ação não pode ser desfeita.`;
    if (!(await confirmAction(message))) return;
    try {
      const url = root.dataset.deleteUrl.replace(/\/0$/, `/${encodeURIComponent(item.id)}`);
      const data = await requestJson(url, { method: 'DELETE' });
      toast('success', data.message);
      await load();
    } catch (error) {
      toast('error', error.message);
    }
  }

  function setDefaultPeriod() {
    // Últimos 30 dias (o servidor confirma as datas).
    const today = new Date();
    els.ate.value = iso(today);
    els.de.value = iso(new Date(today.getFullYear(), today.getMonth(), today.getDate() - DEFAULT_DAYS));
  }

  els.filters.addEventListener('submit', (event) => { event.preventDefault(); load(); });
  els.search.addEventListener('input', render);
  els.status.addEventListener('change', render);
  els.predio.addEventListener('change', render);
  els.refresh.addEventListener('click', load);
  els.clear.addEventListener('click', () => {
    els.search.value = '';
    els.status.value = '';
    els.predio.value = '';
    setDefaultPeriod();
    load();
  });
  els.body.addEventListener('click', (event) => {
    const button = event.target.closest('[data-delete-record]');
    if (button) deleteRecord(button.dataset.deleteRecord);
  });

  setDefaultPeriod();
  load();
})();
