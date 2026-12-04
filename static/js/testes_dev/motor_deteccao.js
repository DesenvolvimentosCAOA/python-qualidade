// Testes DEV › Motor de Detecção (v2): alertas automáticos e análise de reincidência.
(() => {
  const root = document.getElementById('md-root');
  if (!root) return;

  const $ = (id) => document.getElementById(id);
  const url = (name) => root.dataset[name];
  const state = {
    tab: 'alertas', janela: 30, sinais: new Set(['reincidencia', 'pico', 'acao_ineficaz', 'lote']),
    grupos: [], expanded: new Set(), alertReq: 0, searchReq: 0, searchTimer: null, suggest: [], active: -1,
    analysis: null,
  };
  const LEVEL = { alta: 'Alto', media: 'Médio', baixa: 'Baixo' };
  const SINAL = { reincidencia: 'Reincidência', pico: 'Aumento anormal', acao_ineficaz: 'Ação não segurou', lote: 'Lote repetido' };
  const KIND_BADGE = { reincidencia: 'badge-error', mesmo_pn_outra_falha: 'badge-warning', falha_semelhante: 'badge-info', relacionado: 'badge-ghost' };
  const EFIC_BADGE = { eficaz: 'badge-success', ineficaz: 'badge-error', improcedente: 'badge-ghost', em_andamento: 'badge-warning', sem_data: 'badge-ghost' };

  const esc = (v) => String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const fmt = (v) => Number(v || 0).toLocaleString('pt-BR');
  const dash = (v) => (String(v == null ? '' : v).trim() ? esc(v) : '<span class="text-base-content/30">—</span>');
  const toast = (kind, msg, ms) => { if (typeof window.showToast === 'function') window.showToast(kind, msg, ms); };

  async function getJson(target, options) {
    const response = await fetch(target, { headers: { Accept: 'application/json', ...(options?.headers || {}) }, ...options });
    if (!(response.headers.get('content-type') || '').includes('application/json')) {
      if (response.status === 403) throw new Error('Você não tem permissão para esta ação.');
      throw new Error(response.redirected ? 'Sessão expirada. Recarregue a página.' : `Resposta inesperada do servidor (${response.status}).`);
    }
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || `Falha na requisição (${response.status}).`);
    return payload;
  }

  /* ------------------------------------------------------------------ abas */
  function setTab(tab, push = true) {
    state.tab = ['alertas', 'analisar', 'como'].includes(tab) ? tab : 'alertas';
    root.querySelectorAll('[role="tab"]').forEach((el) => {
      const on = el.dataset.tab === state.tab;
      el.setAttribute('aria-selected', on ? 'true' : 'false');
      el.tabIndex = on ? 0 : -1;
    });
    ['alertas', 'analisar', 'como'].forEach((name) => $(`md-pane-${name}`).classList.toggle('hidden', name !== state.tab));
    if (push) {
      const u = new URL(window.location.href);
      u.searchParams.set('aba', state.tab);
      if (state.tab !== 'analisar') u.searchParams.delete('bqr');
      window.history.replaceState(null, '', u);
    }
  }
  root.querySelectorAll('[role="tab"]').forEach((tab, index, all) => {
    tab.addEventListener('click', () => setTab(tab.dataset.tab));
    tab.addEventListener('keydown', (ev) => {
      if (ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;
      const next = all[(index + (ev.key === 'ArrowRight' ? 1 : all.length - 1)) % all.length];
      next.focus(); setTab(next.dataset.tab);
    });
  });

  /* ------------------------------------------------------------------ base */
  async function loadResumo() {
    try {
      const data = await getJson(url('resumoUrl'));
      $('md-base').textContent = `${fmt(data.total)} ocorrências · ${data.periodo.de} a ${data.periodo.ate}`;
      $('md-base').title = Object.entries(data.por_fonte || {}).map(([k, v]) => `${k}: ${fmt(v)}`).join(' · ');
      const select = $('md-modos');
      select.replaceChildren(new Option('—', ''), ...(data.modos_falha || []).map((m) => new Option(m, m)));
    } catch (error) {
      $('md-base').textContent = 'Base indisponível';
      toast('error', error.message, 6000);
    }
  }

  /* ------------------------------------------------------------------ alertas */
  function levelCell(group) {
    return `<div class="flex items-center gap-2"><strong class="md-level-${group.nivel} text-xs uppercase">${LEVEL[group.nivel]}</strong>
      <span class="font-mono text-xs text-base-content/60">${group.severidade}</span></div>
      <span class="md-bar mt-1 block w-20"><span class="md-fill-${group.nivel}" style="width:${group.severidade}%"></span></span>`;
  }

  function visibleGroups() {
    const q = $('md-filtro-pn').value.trim().toUpperCase();
    return state.grupos
      .map((g) => ({ ...g, sinaisVisiveis: g.sinais.filter((s) => state.sinais.has(s.tipo)) }))
      .filter((g) => g.sinaisVisiveis.length && (!q || `${g.part_number} ${g.part_name}`.toUpperCase().includes(q)));
  }

  function renderAlerts() {
    const groups = visibleGroups();
    const body = $('md-alertas-body');
    if (!groups.length) {
      body.innerHTML = `<tr><td colspan="7" class="py-10 text-center text-base-content/55">${state.grupos.length ? 'Nenhum alerta com os filtros escolhidos.' : 'Nenhum alerta na janela. Nada fora do normal foi detectado.'}</td></tr>`;
      return;
    }
    body.innerHTML = groups.map((g) => {
      const id = esc(g.part_number);
      const open = state.expanded.has(g.part_number);
      const chips = g.sinaisVisiveis.map((s) => `<span class="badge badge-sm md-sinal-${s.tipo} whitespace-nowrap" title="${esc(s.detalhe)}">${SINAL[s.tipo]}</span>`).join(' ');
      const latest = g.bqrs[0] || {};
      const detail = open ? `<tr class="md-detail"><td colspan="7">
          <ul class="mb-2 space-y-1 text-sm">${g.sinaisVisiveis.map((s) => `<li><span class="badge badge-sm md-sinal-${s.tipo}">${SINAL[s.tipo]}</span> ${esc(s.detalhe)}
            ${s.melhoria ? `<span class="text-base-content/60">— causa raiz: ${dash(s.melhoria.causa_raiz)}; ação: ${dash(s.melhoria.acoes_definitivas || s.melhoria.acoes_contencao)}</span>` : ''}</li>`).join('')}</ul>
          <div class="overflow-x-auto"><table class="table table-xs"><thead><tr><th>BQR</th><th>Fonte</th><th>Data</th><th>Modo de falha</th><th>Lote</th><th>Descrição</th><th></th></tr></thead><tbody>
          ${g.bqrs.map((b) => `<tr><td class="font-mono font-bold">${dash(b.bqr)}</td><td>${esc(b.source)}</td><td class="whitespace-nowrap">${esc(b.data)}</td><td>${dash(b.modo_falha)}</td><td class="font-mono">${dash(b.lote)}</td><td class="md-text">${dash(b.descricao)}</td>
            <td class="text-right"><button type="button" class="btn btn-ghost btn-xs" data-analisar-key="${esc(b.key)}" title="Analisar esta ocorrência"><i class="bi bi-search" aria-hidden="true"></i></button></td></tr>`).join('')}
          </tbody></table></div></td></tr>` : '';
      return `<tr class="md-row" data-pn="${id}" aria-expanded="${open}" tabindex="0">
          <td>${levelCell(g)}</td>
          <td><span class="font-mono font-bold">${id}</span><span class="block text-xs text-base-content/60">${dash(g.part_name)}</span></td>
          <td><div class="flex flex-wrap gap-1">${chips}</div></td>
          <td class="text-right font-semibold tabular-nums">${fmt(g.ocorrencias)}</td>
          <td class="text-right tabular-nums">${fmt(g.qtde)}</td>
          <td class="whitespace-nowrap">${esc(g.ultima)}</td>
          <td class="text-right"><button type="button" class="btn btn-primary btn-xs flex-nowrap gap-1 whitespace-nowrap" data-analisar-key="${esc(latest.key || '')}"><i class="bi bi-cpu" aria-hidden="true"></i>Analisar</button></td>
        </tr>${detail}`;
    }).join('');
  }

  async function loadAlerts() {
    const req = ++state.alertReq;
    $('md-alertas-info').textContent = 'Varrendo ocorrências...';
    $('md-alertas-body').innerHTML = '<tr><td colspan="7" class="py-10 text-center text-base-content/55"><span class="loading loading-spinner loading-sm"></span> Varrendo ocorrências...</td></tr>';
    const u = new URL(url('alertasUrl'), window.location.origin);
    u.searchParams.set('janela', state.janela);
    if ($('md-fonte').value) u.searchParams.set('fonte', $('md-fonte').value);
    try {
      const data = await getJson(u);
      if (req !== state.alertReq) return;
      state.grupos = data.grupos || [];
      $('md-k-ocorr').textContent = fmt(data.ocorrencias_na_janela);
      $('md-k-pns').textContent = fmt(state.grupos.length);
      ['alta', 'media', 'baixa'].forEach((lvl) => { $(`md-k-${lvl}`).textContent = fmt((data.niveis || {})[lvl] || 0); });
      const high = (data.niveis || {}).alta || 0;
      $('md-tab-count').textContent = fmt(high);
      $('md-tab-count').classList.toggle('hidden', !high);
      $('md-alertas-info').textContent = `Janela de ${data.janela.de} a ${data.janela.ate} · comparada aos ${data.janela.base_dias} dias anteriores`;
      renderAlerts();
    } catch (error) {
      if (req !== state.alertReq) return;
      $('md-alertas-info').textContent = '—';
      $('md-alertas-body').innerHTML = `<tr><td colspan="7" class="py-10 text-center text-error"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i> ${esc(error.message)}</td></tr>`;
    }
  }

  root.querySelectorAll('[data-janela]').forEach((btn) => btn.addEventListener('click', () => {
    state.janela = Number(btn.dataset.janela);
    root.querySelectorAll('[data-janela]').forEach((b) => { const on = b === btn; b.classList.toggle('btn-active', on); b.setAttribute('aria-pressed', on); });
    loadAlerts();
  }));
  $('md-fonte').addEventListener('change', loadAlerts);
  $('md-filtro-pn').addEventListener('input', renderAlerts);
  $('md-sinais').addEventListener('click', (ev) => {
    const chip = ev.target.closest('[data-sinal]');
    if (!chip) return;
    const on = chip.getAttribute('aria-pressed') !== 'true';
    chip.setAttribute('aria-pressed', on);
    if (on) state.sinais.add(chip.dataset.sinal); else state.sinais.delete(chip.dataset.sinal);
    renderAlerts();
  });
  $('md-alertas-body').addEventListener('click', (ev) => {
    const analyse = ev.target.closest('[data-analisar-key]');
    if (analyse) { ev.stopPropagation(); if (analyse.dataset.analisarKey) runAnalysis({ key: analyse.dataset.analisarKey }); return; }
    const row = ev.target.closest('.md-row');
    if (!row) return;
    const pn = row.dataset.pn;
    if (state.expanded.has(pn)) state.expanded.delete(pn); else state.expanded.add(pn);
    renderAlerts();
  });
  $('md-alertas-body').addEventListener('keydown', (ev) => {
    if ((ev.key === 'Enter' || ev.key === ' ') && ev.target.classList.contains('md-row')) { ev.preventDefault(); ev.target.click(); }
  });

  /* ------------------------------------------------------------------ busca */
  function closeSuggest() {
    $('md-busca-lista').classList.add('hidden');
    $('md-busca').setAttribute('aria-expanded', 'false');
    state.active = -1;
  }

  function renderSuggest() {
    const list = $('md-busca-lista');
    if (!state.suggest.length) {
      list.innerHTML = '<li class="text-base-content/55" aria-disabled="true">Nenhuma ocorrência encontrada.</li>';
    } else {
      list.innerHTML = state.suggest.map((item, i) => `<li role="option" id="md-opt-${i}" data-index="${i}" aria-selected="${i === state.active}">
        <span class="font-mono font-bold">${dash(item.bqr)}</span> <span class="badge badge-xs badge-ghost">${esc(item.source)}</span> <span class="text-base-content/60">${esc(item.data)}</span>
        <span class="block text-xs text-base-content/70">${esc(item.part_number)} · ${esc(item.part_name)} · ${esc(item.modo_falha)}</span></li>`).join('');
    }
    list.classList.remove('hidden');
    $('md-busca').setAttribute('aria-expanded', 'true');
    $('md-busca').setAttribute('aria-activedescendant', state.active >= 0 ? `md-opt-${state.active}` : '');
  }

  $('md-busca').addEventListener('input', () => {
    clearTimeout(state.searchTimer);
    const q = $('md-busca').value.trim();
    if (q.length < 3) { closeSuggest(); return; }
    state.searchTimer = setTimeout(async () => {
      const req = ++state.searchReq;
      try {
        const u = new URL(url('buscarUrl'), window.location.origin);
        u.searchParams.set('q', q);
        const data = await getJson(u);
        if (req !== state.searchReq) return;
        state.suggest = data.items || [];
        state.active = -1;
        renderSuggest();
      } catch (error) { toast('error', error.message, 5000); }
    }, 250);
  });
  $('md-busca').addEventListener('keydown', (ev) => {
    if ($('md-busca-lista').classList.contains('hidden')) return;
    if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
      ev.preventDefault();
      const n = state.suggest.length;
      if (!n) return;
      state.active = (state.active + (ev.key === 'ArrowDown' ? 1 : n - 1)) % n;
      renderSuggest();
    } else if (ev.key === 'Enter' && state.active >= 0) {
      ev.preventDefault();
      pick(state.suggest[state.active]);
    } else if (ev.key === 'Escape') closeSuggest();
  });
  $('md-busca-lista').addEventListener('mousedown', (ev) => {
    const li = ev.target.closest('[data-index]');
    if (li) { ev.preventDefault(); pick(state.suggest[Number(li.dataset.index)]); }
  });
  $('md-busca').addEventListener('blur', () => setTimeout(closeSuggest, 150));

  function pick(item) {
    if (!item) return;
    $('md-busca').value = item.bqr || item.part_number;
    closeSuggest();
    runAnalysis({ key: item.key });
  }

  $('md-manual-form').addEventListener('submit', (ev) => {
    ev.preventDefault();
    const data = Object.fromEntries(new FormData(ev.target).entries());
    if (!data.part_number.trim() && !data.descricao.trim() && !data.modo_falha) {
      toast('warning', 'Informe ao menos Part Number, modo de falha ou descrição.', 4000);
      return;
    }
    runAnalysis(data);
  });

  /* ------------------------------------------------------------------ análise */
  async function runAnalysis(params) {
    setTab('analisar');
    const box = $('md-resultado');
    box.innerHTML = '<div class="md-panel p-10 text-center text-sm text-base-content/55"><span class="loading loading-spinner loading-md text-primary"></span><p class="mt-2">Comparando com o histórico...</p></div>';
    const u = new URL(url('analisarUrl'), window.location.origin);
    Object.entries(params).forEach(([k, v]) => { if (String(v || '').trim()) u.searchParams.set(k, String(v).trim()); });
    try {
      const data = await getJson(u);
      state.analysis = { params, data };
      if (data.query.bqr) {
        const page = new URL(window.location.href);
        page.searchParams.set('aba', 'analisar');
        page.searchParams.set('bqr', data.query.bqr);
        window.history.replaceState(null, '', page);
      }
      renderAnalysis(data);
      window.scrollTo({ top: box.getBoundingClientRect().top + window.scrollY - 120, behavior: 'smooth' });
    } catch (error) {
      box.innerHTML = `<div class="md-panel p-8 text-center text-sm text-error"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i> ${esc(error.message)}</div>`;
    }
  }

  function metric(label, value, hint) {
    return `<div class="md-kpi"><dt>${esc(label)}</dt><dd>${value}</dd>${hint ? `<span class="text-xs text-base-content/55">${esc(hint)}</span>` : ''}</div>`;
  }

  function renderAnalysis(data) {
    const q = data.query;
    const s = data.summary;
    const fontes = Object.entries(s.fontes || {}).map(([k, v]) => `${k}: ${v}`).join(' · ');
    const qTitle = q.bqr ? `<span class="font-mono">${esc(q.bqr)}</span>` : 'Ocorrência descrita manualmente';
    const actions = data.actions.length ? `
      <article class="md-panel overflow-hidden">
        <h3 class="border-b border-base-300 px-3 py-2 text-sm font-bold">Ações anteriores e eficácia</h3>
        <div class="overflow-x-auto"><table class="table table-sm md-table"><thead><tr><th>Melhoria</th><th>Status</th><th>Data</th><th>Causa raiz</th><th>Ação</th><th>Resultado</th></tr></thead><tbody>
        ${data.actions.map((a) => `<tr><td class="font-mono font-bold">${esc(a.bqr)}</td><td>${dash(a.status)}</td><td class="whitespace-nowrap">${dash(a.data)}</td>
          <td class="md-text">${dash(a.causa_raiz)}</td><td class="md-text">${dash(a.acoes_definitivas || a.acoes_contencao)}</td>
          <td><span class="badge badge-sm ${EFIC_BADGE[a.eficacia]} whitespace-nowrap">${esc(a.eficacia_label)}</span>${a.ocorrencias_depois ? `<span class="block text-xs text-base-content/60">${fmt(a.ocorrencias_depois)} ocorrência(s) depois</span>` : ''}</td></tr>`).join('')}
        </tbody></table></div>
      </article>` : '';
    const rows = data.matches.length ? data.matches.map((m) => `
      <tr data-match="${esc(m.key)}">
        <td><div class="flex items-center gap-2"><strong class="font-mono tabular-nums">${m.score}</strong><span class="md-bar block w-16"><span class="md-fill-${m.score >= 70 ? 'alta' : m.score >= 45 ? 'media' : 'baixa'}" style="width:${m.score}%"></span></span></div></td>
        <td><span class="badge badge-sm ${KIND_BADGE[m.kind]} whitespace-nowrap">${esc(m.kind_label)}</span>${m.feedback ? `<span class="block text-[10px] text-base-content/55">${m.feedback === 'reincidencia' ? 'confirmado por você' : 'descartado por você'}</span>` : ''}</td>
        <td><span class="font-mono font-bold">${dash(m.bqr)}</span><span class="block text-xs text-base-content/55">${esc(m.source)} · ${esc(m.data)}</span></td>
        <td><span class="font-mono text-xs">${dash(m.part_number)}</span><span class="block max-w-[14rem] truncate text-xs text-base-content/60" title="${esc(m.part_name)}">${esc(m.part_name)}</span></td>
        <td>${dash(m.modo_falha)}</td>
        <td class="md-text text-xs">${dash(m.descricao)}${m.melhoria ? `<span class="mt-1 block text-[11px] text-base-content/60"><i class="bi bi-tools" aria-hidden="true"></i> ${esc(m.melhoria.status)}: ${dash(m.melhoria.acoes_definitivas || m.melhoria.causa_raiz)}</span>` : ''}</td>
        <td><div class="flex max-w-[16rem] flex-wrap gap-1">${m.factors.map((f) => `<span class="md-factor">${esc(f.label)} <b>+${f.points}</b></span>`).join('')}</div></td>
        <td class="text-right whitespace-nowrap">${m.bqr ? `
          <button type="button" class="btn btn-ghost btn-xs btn-square text-success" data-fb="reincidencia" title="É reincidência" aria-label="Marcar ${esc(m.bqr)} como reincidência"><i class="bi bi-check-lg" aria-hidden="true"></i></button>
          <button type="button" class="btn btn-ghost btn-xs btn-square text-error" data-fb="nao_reincidencia" title="Não é reincidência" aria-label="Marcar ${esc(m.bqr)} como não reincidência"><i class="bi bi-x-lg" aria-hidden="true"></i></button>` : ''}</td>
      </tr>`).join('') : '<tr><td colspan="8" class="py-8 text-center text-base-content/55">Nenhuma ocorrência parecida no histórico.</td></tr>';

    $('md-resultado').innerHTML = `
      <article class="md-panel md-verdict md-verdict-${data.verdict.level} p-4">
        <div class="flex flex-col gap-2 lg:flex-row lg:items-start lg:justify-between">
          <div class="min-w-0">
            <p class="text-xs font-bold uppercase tracking-[0.12em] md-level-${data.verdict.level}">${esc(LEVEL[data.verdict.level])} · ${esc(data.verdict.label)}</p>
            <h2 class="mt-1 text-lg font-bold">${qTitle}</h2>
            <p class="text-sm text-base-content/70">${dash(q.part_number)} · ${dash(q.part_name)} · ${dash(q.modo_falha)}${q.data ? ` · ${esc(q.data)}` : ''}</p>
            ${q.descricao ? `<p class="mt-1 text-sm text-base-content/60">“${esc(q.descricao)}”</p>` : ''}
          </div>
          ${q.bqr ? '' : '<span class="badge badge-ghost">Sem BQR</span>'}
        </div>
      </article>
      <dl class="md-panel grid grid-cols-2 divide-base-300 sm:grid-cols-3 lg:grid-cols-6 lg:divide-x">
        ${metric('Reincidências', fmt(s.reincidencias), fontes)}
        ${metric('Mesmo PN no histórico', fmt(s.mesmo_pn_total))}
        ${metric('Última anterior', s.ultima_antes ? esc(s.ultima_antes) : '—', s.dias_desde_ultima != null ? `${fmt(s.dias_desde_ultima)} dia(s) antes` : '')}
        ${metric('Primeira', s.primeira ? esc(s.primeira) : '—')}
        ${metric('Qtde acumulada', fmt(s.qtde_total), 'peças nas reincidências')}
        ${metric('Lotes distintos', fmt(s.lotes))}
      </dl>
      ${actions}
      <article class="md-panel overflow-hidden">
        <div class="flex flex-wrap items-center justify-between gap-2 border-b border-base-300 px-3 py-2">
          <h3 class="text-sm font-bold">Ocorrências semelhantes <span class="badge badge-sm badge-ghost">${fmt(data.matches.length)}</span></h3>
          <p class="text-xs text-base-content/55">${fmt(s.candidatos_avaliados)} candidatas acima da nota mínima · marque ✓/✗ para ensinar o motor</p>
        </div>
        <div class="md-table-wrap"><table class="table table-sm md-table">
          <thead><tr><th>Nota</th><th>Tipo</th><th>BQR</th><th>Part Number</th><th>Modo de falha</th><th>Descrição</th><th>Por que</th><th class="text-right">Feedback</th></tr></thead>
          <tbody id="md-matches">${rows}</tbody>
        </table></div>
      </article>`;
  }

  $('md-resultado').addEventListener('click', async (ev) => {
    const btn = ev.target.closest('[data-fb]');
    if (!btn || !state.analysis) return;
    const row = btn.closest('[data-match]');
    const match = state.analysis.data.matches.find((m) => m.key === row.dataset.match);
    btn.disabled = true;
    try {
      const res = await getJson(url('feedbackUrl'), {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ signature: state.analysis.data.signature, query_bqr: state.analysis.data.query.bqr, match_key: match.key, score: match.score, verdict: btn.dataset.fb }),
      });
      toast('success', res.message, 2500);
      runAnalysis(state.analysis.params);
    } catch (error) {
      toast('error', error.message, 6000);
      btn.disabled = false;
    }
  });

  $('md-refresh').addEventListener('click', () => { loadResumo(); loadAlerts(); if (state.analysis) runAnalysis(state.analysis.params); });

  /* ------------------------------------------------------------------ início */
  const params = new URL(window.location.href).searchParams;
  setTab(params.get('aba') || 'alertas', false);
  loadResumo();
  loadAlerts();
  if (params.get('bqr')) runAnalysis({ bqr: params.get('bqr') });
})();
