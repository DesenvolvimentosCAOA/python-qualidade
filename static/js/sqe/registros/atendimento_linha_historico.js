// Histórico - Atendimento a Linha: filtros, resumo por resultado/prédio e tabela paginada no cliente.
(() => {
  const root = document.getElementById('al-root');
  if (!root) return;

  const byId = (id) => document.getElementById(id);
  const els = {
    form: byId('al-filters'), de: byId('al-de'), ate: byId('al-ate'), predio: byId('al-predio'),
    resultado: byId('al-resultado'), q: byId('al-q'), clear: byId('al-clear'), refresh: byId('al-refresh'),
    total: byId('al-kpi-total'), tempo: byId('al-kpi-tempo'), media: byId('al-kpi-media'),
    resultados: byId('al-resultados'), predios: byId('al-predios'),
    range: byId('al-range'), page: byId('al-page'), prev: byId('al-prev'), next: byId('al-next'), body: byId('al-body'),
  };
  const PER_PAGE = 50;
  const DEFAULT_DAYS = Number(root.dataset.defaultDays || 30);
  const RESULT_STYLE = {
    'Problema Fornecedor': { badge: 'badge-error', bar: 'oklch(var(--er))' },
    'Problema Processo': { badge: 'badge-warning', bar: 'oklch(var(--wa))' },
    Improcedente: { badge: 'badge-info', bar: 'oklch(var(--in))' },
    'Alarme Falso': { badge: 'badge-neutral', bar: 'oklch(var(--n))' },
  };
  const state = { items: [], page: 1, request: 0, timer: null };

  const esc = (value) => String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const fmt = (value, digits = 0) => Number(value || 0).toLocaleString('pt-BR', { maximumFractionDigits: digits });
  const pct = (part, total) => (total ? Math.round((part / total) * 100) : 0);

  function duration(minutes) {
    const total = Math.round(Number(minutes) || 0);
    if (total < 60) return `${fmt(total)} min`;
    const hours = Math.floor(total / 60);
    const rest = total % 60;
    return rest ? `${fmt(hours)} h ${rest} min` : `${fmt(hours)} h`;
  }

  function isoDay(date) {
    const pad = (n) => String(n).padStart(2, '0');
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  }

  function setDefaultPeriod() {
    const end = new Date();
    const start = new Date(end);
    start.setDate(end.getDate() - (DEFAULT_DAYS - 1));
    els.de.value = isoDay(start);
    els.ate.value = isoDay(end);
  }

  function messageRow(html, tone) {
    return `<tr><td colspan="7" class="py-10 text-center ${tone || 'text-base-content/55'}">${html}</td></tr>`;
  }

  function renderSummary(payload) {
    const total = Number(payload.total || 0);
    const tempo = Number(payload.tempo_total_min || 0);
    els.total.textContent = fmt(total);
    els.tempo.textContent = duration(tempo);
    els.tempo.title = `${fmt(tempo, 1)} min`;
    els.media.textContent = total ? `${fmt(tempo / total, 1)} min` : '—';

    const active = els.resultado.value;
    els.resultados.innerHTML = (payload.por_resultado || []).map((row) => {
      const style = RESULT_STYLE[row.resultado] || { bar: 'oklch(var(--bc) / .4)' };
      const share = pct(row.quantidade, total);
      return `
        <button type="button" class="al-result" data-filter-resultado="${esc(row.resultado)}" aria-pressed="${row.resultado === active}"
          title="Filtrar por ${esc(row.resultado)}">
          <span class="flex items-baseline justify-between gap-2 text-sm">
            <span class="truncate font-semibold">${esc(row.resultado)}</span>
            <span class="whitespace-nowrap font-bold tabular-nums">${fmt(row.quantidade)} <span class="text-xs font-normal text-base-content/55">${share}%</span></span>
          </span>
          <span class="al-bar mt-1 block"><span style="width:${share}%;background:${style.bar}"></span></span>
          <span class="mt-1 block text-xs text-base-content/55">${duration(row.tempo_min)}</span>
        </button>`;
    }).join('');

    const buildings = payload.por_predio || [];
    const max = Math.max(1, ...buildings.map((row) => row.quantidade));
    els.predios.innerHTML = buildings.length
      ? buildings.map((row) => `
          <div class="grid grid-cols-[6.5rem_minmax(0,1fr)_auto] items-center gap-2 text-sm">
            <span class="truncate font-semibold" title="${esc(row.predio)}">${esc(row.predio)}</span>
            <span class="al-bar"><span style="width:${(row.quantidade / max) * 100}%;background:oklch(var(--p))"></span></span>
            <span class="whitespace-nowrap text-xs tabular-nums"><strong>${fmt(row.quantidade)}</strong> · ${duration(row.tempo_min)}</span>
          </div>`).join('')
      : '<p class="py-4 text-center text-sm text-base-content/55">Sem atendimentos no período.</p>';
  }

  function renderTable() {
    const pages = Math.max(1, Math.ceil(state.items.length / PER_PAGE));
    state.page = Math.min(Math.max(1, state.page), pages);
    const start = (state.page - 1) * PER_PAGE;
    const rows = state.items.slice(start, start + PER_PAGE);
    els.page.textContent = `${state.page} / ${pages}`;
    els.prev.disabled = state.page <= 1;
    els.next.disabled = state.page >= pages;
    if (!rows.length) {
      const filtered = els.predio.value || els.resultado.value || els.q.value.trim();
      els.body.innerHTML = messageRow(filtered ? 'Nenhum atendimento corresponde aos filtros.' : 'Nenhum atendimento registrado no período.');
      return;
    }
    els.body.innerHTML = rows.map((item) => {
      const badge = (RESULT_STYLE[item.resultado_inspecao] || {}).badge || 'badge-ghost';
      return `
        <tr class="hover">
          <td class="whitespace-nowrap tabular-nums">${esc(item.data_display)}</td>
          <td class="al-wrap">${esc(item.colaborador || '—')}</td>
          <td class="whitespace-nowrap">${esc(item.predio)}</td>
          <td class="al-wrap">${esc(item.nome_solicitante)}</td>
          <td class="al-wrap font-medium">${esc(item.peca_inspecionada)}</td>
          <td><span class="badge badge-sm ${badge} whitespace-nowrap">${esc(item.resultado_inspecao)}</span></td>
          <td class="text-right font-semibold tabular-nums">${fmt(item.tempo_gasto_min, 1)}</td>
        </tr>`;
    }).join('');
  }

  async function load() {
    const url = new URL(root.dataset.dataUrl, window.location.origin);
    [['de', els.de.value], ['ate', els.ate.value], ['predio', els.predio.value],
      ['resultado', els.resultado.value], ['q', els.q.value.trim()]]
      .forEach(([key, value]) => { if (value) url.searchParams.set(key, value); });
    const request = ++state.request;
    els.range.textContent = 'Carregando...';
    els.body.innerHTML = messageRow('<span class="loading loading-spinner loading-sm"></span> Carregando atendimentos...');
    try {
      const response = await fetch(url, { headers: { Accept: 'application/json' } });
      if (!(response.headers.get('content-type') || '').includes('application/json')) {
        throw new Error(response.redirected ? 'Sessão expirada. Recarregue a página.' : `Resposta inesperada do servidor (${response.status}).`);
      }
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar o histórico.');
      if (request !== state.request) return;
      if (payload.periodo) { els.de.value = payload.periodo.de; els.ate.value = payload.periodo.ate; }
      state.items = payload.items || [];
      state.page = 1;
      renderSummary(payload);
      renderTable();
      const total = Number(payload.total || 0);
      els.range.textContent = payload.truncated
        ? `${fmt(total)} atendimento(s); exibindo os ${fmt(state.items.length)} mais recentes. Reduza o período para ver todos.`
        : `${fmt(total)} atendimento(s) no período`;
    } catch (error) {
      if (request !== state.request) return;
      state.items = [];
      els.range.textContent = '—';
      els.body.innerHTML = messageRow(`<span class="material-icons align-middle text-base">error</span> ${esc(error.message)}`, 'text-error');
      if (typeof window.showToast === 'function') window.showToast('error', error.message, 6000);
    }
  }

  const reload = () => { window.clearTimeout(state.timer); load(); };
  [els.de, els.ate, els.predio, els.resultado].forEach((field) => field.addEventListener('change', reload));
  els.q.addEventListener('input', () => { window.clearTimeout(state.timer); state.timer = window.setTimeout(load, 300); });
  els.form.addEventListener('submit', (event) => { event.preventDefault(); reload(); });
  els.refresh.addEventListener('click', reload);
  els.clear.addEventListener('click', () => {
    els.predio.value = '';
    els.resultado.value = '';
    els.q.value = '';
    setDefaultPeriod();
    reload();
  });
  els.resultados.addEventListener('click', (event) => {
    const button = event.target.closest('[data-filter-resultado]');
    if (!button) return;
    const value = button.dataset.filterResultado;
    els.resultado.value = els.resultado.value === value ? '' : value;
    reload();
  });
  els.prev.addEventListener('click', () => { state.page -= 1; renderTable(); });
  els.next.addEventListener('click', () => { state.page += 1; renderTable(); });

  setDefaultPeriod();
  load();
})();
