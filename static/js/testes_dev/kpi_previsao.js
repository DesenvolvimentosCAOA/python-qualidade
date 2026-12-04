// Testes DEV › KPI de Previsão (v2): previsão por série com erro medido e ranking de peças.
(() => {
  const root = document.getElementById('kp-root');
  if (!root) return;

  const $ = (id) => document.getElementById(id);
  const state = { serie: 'sqe', visao: null, pns: {}, req: 0, pnReq: 0 };
  const PN_SERIE = { sqe: 'sqe', sqe_pecas: 'sqe', impacto: 'impacto', paradas: 'paradas' };
  const TREND = { alta: ['badge-error', 'Em alta'], queda: ['badge-success', 'Em queda'], estavel: ['badge-ghost', 'Estável'] };

  const esc = (v) => String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const fmt = (v, d = 0) => Number(v || 0).toLocaleString('pt-BR', { maximumFractionDigits: d, minimumFractionDigits: d });
  const toast = (kind, msg, ms) => { if (typeof window.showToast === 'function') window.showToast(kind, msg, ms); };

  async function getJson(url) {
    const response = await fetch(url, { headers: { Accept: 'application/json' } });
    if (!(response.headers.get('content-type') || '').includes('application/json')) {
      throw new Error(response.redirected ? 'Sessão expirada. Recarregue a página.' : `Resposta inesperada do servidor (${response.status}).`);
    }
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || `Falha na requisição (${response.status}).`);
    return payload;
  }

  function reliability(wape) {
    if (wape == null) return ['badge-ghost', 'sem validação'];
    if (wape <= 25) return ['badge-success', 'boa'];
    if (wape <= 40) return ['badge-warning', 'moderada'];
    return ['badge-error', 'baixa'];
  }

  /* ------------------------------------------------------------------ série */
  function kpi(label, value, small) {
    return `<div class="kp-kpi"><dt>${esc(label)}</dt><dd>${value}</dd>${small ? `<small>${small}</small>` : ''}</div>`;
  }

  function renderSerie() {
    const serie = (state.visao.series || []).find((s) => s.key === state.serie);
    if (!serie) return;
    $('kp-unit').textContent = `(${serie.unit})`;
    const aviso = $('kp-aviso');
    aviso.textContent = serie.aviso || '';
    aviso.classList.toggle('hidden', !serie.aviso);
    if (!serie.model) {
      $('kp-kpis').innerHTML = kpi('Previsão', '—', esc(serie.aviso));
      $('kp-chart').innerHTML = chartSvg(serie);
      $('kp-modelo').textContent = serie.aviso || '';
      $('kp-backtest').innerHTML = '';
      $('kp-comparacao').innerHTML = '';
      $('kp-segmento').textContent = '';
      return;
    }
    const now = serie.nowcast;
    const next = serie.forecast[0];
    const [badge, rel] = reliability(serie.model.wape);
    const delta = serie.delta_pct;
    $('kp-kpis').innerHTML = [
      kpi(`Mês atual (${now.label})`, fmt(now.projecao), `faixa ${fmt(now.low)}–${fmt(now.high)} · ${fmt(now.observado)} até o dia ${now.dias_decorridos}/${now.dias_mes}`),
      kpi(`Próximo mês (${next.label})`, fmt(next.value), `faixa ${fmt(next.low)}–${fmt(next.high)}`),
      kpi('Próximos 3 meses', fmt(serie.trimestre), serie.forecast.map((f) => `${f.label}: ${fmt(f.value)}`).join(' · ')),
      kpi('Média dos últimos 3 meses', fmt(serie.media_3m), delta == null ? '' : `próximo mês ${delta > 0 ? '+' : ''}${delta}% vs média`),
      kpi('Erro medido', serie.model.wape == null ? '—' : `${fmt(serie.model.wape, 1)}%`, `<span class="badge badge-sm ${badge}">confiabilidade ${rel}</span>`),
      kpi('Modelo escolhido', `<span class="text-base">${esc(serie.model.label)}</span>`, `testado em ${serie.model.pontos_backtest} mês(es)`),
    ].join('');
    $('kp-chart').innerHTML = chartSvg(serie);
    $('kp-segmento').textContent = serie.segmento
      ? `Modelo ajustado com ${serie.segmento.meses} meses contínuos de dados (${serie.segmento.de} a ${serie.segmento.ate}). Barras hachuradas: meses sem dados no sistema, não contam como zero.`
      : '';
    $('kp-modelo').innerHTML = serie.model.validado
      ? `Errou em média <strong>${fmt(serie.model.wape, 1)}%</strong> ao prever os últimos ${serie.model.pontos_backtest} meses como se ainda não tivessem acontecido.`
      : 'Histórico curto: previsão sem validação suficiente.';
    $('kp-backtest').innerHTML = serie.model.backtest.map((row) => {
      const err = row.actual ? Math.round((row.forecast - row.actual) / row.actual * 100) : null;
      return `<tr><td>${esc(row.label)}</td><td class="text-right tabular-nums">${fmt(row.actual)}</td><td class="text-right tabular-nums">${fmt(row.forecast)}</td>
        <td class="text-right tabular-nums ${err != null && Math.abs(err) > 40 ? 'text-error' : ''}">${err == null ? '—' : `${err > 0 ? '+' : ''}${err}%`}</td></tr>`;
    }).join('') || '<tr><td colspan="4" class="text-center text-base-content/55">Sem meses suficientes para testar.</td></tr>';
    $('kp-comparacao').innerHTML = serie.model.comparacao.map((m) => `<li class="flex items-center justify-between gap-2 ${m.key === serie.model.key ? 'font-bold text-primary' : ''}">
        <span>${m.key === serie.model.key ? '<i class="bi bi-check2" aria-hidden="true"></i> ' : ''}${esc(m.label)}</span><span class="tabular-nums">${fmt(m.wape, 1)}%</span></li>`).join('')
      || '<li class="text-base-content/55">Nenhum modelo pôde ser testado.</li>';
  }

  function chartSvg(serie) {
    const months = serie.history.slice(-18);
    const bars = months.map((m) => ({ label: m.label, value: m.value, kind: m.status === 'ok' ? 'real' : 'nodata' }));
    if (serie.nowcast) bars.push({ label: serie.nowcast.label, value: serie.nowcast.observado, proj: serie.nowcast.projecao, low: serie.nowcast.low, high: serie.nowcast.high, kind: 'now' });
    (serie.forecast || []).forEach((f) => bars.push({ label: f.label, value: f.value, low: f.low, high: f.high, kind: 'fc' }));
    const W = 900; const H = 280; const pad = { l: 44, r: 8, t: 18, b: 34 };
    const max = Math.max(1, ...bars.map((b) => Math.max(b.value || 0, b.proj || 0, b.high || 0)));
    const step = (W - pad.l - pad.r) / bars.length;
    const bw = Math.max(4, step * 0.68);
    const y = (v) => pad.t + (H - pad.t - pad.b) * (1 - v / max);
    const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(max * f));
    let out = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none"><defs><pattern id="kp-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <rect width="6" height="6" fill="transparent"/><line x1="0" y1="0" x2="0" y2="6" stroke="currentColor" stroke-opacity=".25" stroke-width="2"/></pattern></defs>`;
    ticks.forEach((t) => { out += `<line class="grid" x1="${pad.l}" x2="${W - pad.r}" y1="${y(t)}" y2="${y(t)}"/><text x="${pad.l - 6}" y="${y(t) + 3}" text-anchor="end">${fmt(t)}</text>`; });
    out += `<line class="axis" x1="${pad.l}" x2="${W - pad.r}" y1="${y(0)}" y2="${y(0)}"/>`;
    bars.forEach((b, i) => {
      const x = pad.l + i * step + (step - bw) / 2;
      const cx = x + bw / 2;
      const title = b.kind === 'nodata' ? `${b.label}: sem dados no sistema`
        : b.kind === 'now' ? `${b.label}: ${fmt(b.value)} até hoje; projeção ${fmt(b.proj)} (faixa ${fmt(b.low)}–${fmt(b.high)})`
          : b.kind === 'fc' ? `${b.label}: previsão ${fmt(b.value)} (faixa ${fmt(b.low)}–${fmt(b.high)})` : `${b.label}: ${fmt(b.value)}`;
      out += `<g><title>${esc(title)}</title>`;
      if (b.kind === 'nodata') {
        out += `<rect class="bar-nodata" x="${x}" y="${y(max * 0.12)}" width="${bw}" height="${y(0) - y(max * 0.12)}"/>`;
      } else {
        const h = y(0) - y(b.value || 0);
        out += `<rect class="bar-${b.kind === 'fc' ? 'fc' : 'real'}" x="${x}" y="${y(b.value || 0)}" width="${bw}" height="${Math.max(0, h)}"/>`;
        if (b.kind === 'now') out += `<rect class="bar-now-proj" x="${x}" y="${y(b.proj)}" width="${bw}" height="${Math.max(0, y(0) - y(b.proj))}"/>`;
        if (b.kind === 'fc' || b.kind === 'now') {
          out += `<line class="whisker" x1="${cx}" x2="${cx}" y1="${y(b.high)}" y2="${y(b.low)}"/>
            <line class="whisker" x1="${cx - bw * 0.25}" x2="${cx + bw * 0.25}" y1="${y(b.high)}" y2="${y(b.high)}"/>
            <line class="whisker" x1="${cx - bw * 0.25}" x2="${cx + bw * 0.25}" y1="${y(b.low)}" y2="${y(b.low)}"/>`;
        }
        if (b.kind !== 'real') out += `<text class="value" x="${cx}" y="${y(b.kind === 'now' ? b.proj : b.high) - 4}" text-anchor="middle">${fmt(b.kind === 'now' ? b.proj : b.value)}</text>`;
      }
      out += `<text x="${cx}" y="${H - pad.b + 14}" text-anchor="middle">${esc(b.label)}</text></g>`;
    });
    const firstFc = bars.findIndex((b) => b.kind === 'now');
    if (firstFc >= 0) {
      const xf = pad.l + firstFc * step;
      out += `<line x1="${xf}" x2="${xf}" y1="${pad.t - 10}" y2="${y(0)}" stroke="currentColor" stroke-opacity=".3" stroke-dasharray="4 3"/>
        <text x="${xf + 4}" y="${pad.t - 4}">hoje</text>`;
    }
    return `${out}</svg>`;
  }

  /* ------------------------------------------------------------------ peças */
  function spark(values) {
    const max = Math.max(1, ...values);
    const w = 6; const gap = 2; const h = 22;
    return `<svg class="kp-spark" width="${values.length * (w + gap)}" height="${h}" aria-hidden="true">${values.map((v, i) => {
      const bh = Math.max(v ? 2 : 0, Math.round((v / max) * h));
      return `<rect x="${i * (w + gap)}" y="${h - bh}" width="${w}" height="${bh}" rx="1"/>`;
    }).join('')}</svg>`;
  }

  function renderPns() {
    const data = state.pns[PN_SERIE[state.serie]];
    if (!data) return;
    $('kp-pn-mes').textContent = data.mes_previsto;
    const bt = data.backtest;
    if (!bt.top) {
      $('kp-pn-confianca').textContent = 'Sem histórico suficiente nesta série para medir o acerto do ranking.';
      $('kp-pn-body').innerHTML = '<tr><td colspan="10" class="py-8 text-center text-base-content/55">Sem peças com ocorrência nos últimos meses.</td></tr>';
      return;
    }
    const lift = bt.taxa_base_pct ? bt.precisao_pct / bt.taxa_base_pct : 0;
    const [badge, rel] = bt.precisao_pct >= 60 && lift >= 2.5 ? ['badge-success', 'confiável']
      : lift >= 1.5 ? ['badge-warning', 'moderado'] : ['badge-error', 'fraco — use só como referência'];
    $('kp-pn-confianca').innerHTML = `<span class="badge badge-sm ${badge}">Ranking ${rel}</span>
      Nos últimos ${bt.meses.length} meses, ${fmt(bt.acertos)} de ${fmt(bt.top)} peças do topo 20 realmente ocorreram (${fmt(bt.precisao_pct)}%),
      contra ${fmt(bt.taxa_base_pct)}% de uma peça qualquer. As quantidades previstas para o topo ficaram em ${fmt(bt.calibracao_pct)}% do realizado.
      <span class="text-base-content/45">(${bt.meses.map((m) => `${m.mes}: ${m.acertos}/${m.top}`).join(' · ')})</span>`;
    const q = $('kp-pn-filtro').value.trim().toUpperCase();
    const items = data.items.filter((it) => !q || `${it.part_number} ${it.part_name}`.toUpperCase().includes(q));
    const motor = root.dataset.motorUrl;
    $('kp-pn-body').innerHTML = items.length ? items.map((it, i) => {
      const [tb, tl] = TREND[it.tendencia];
      const prob = it.probabilidade >= 99 ? '≥99%' : `${it.probabilidade}%`;
      const link = it.ultimo_bqr ? `${motor}?aba=analisar&bqr=${encodeURIComponent(it.ultimo_bqr)}` : '';
      return `<tr>
        <td class="text-base-content/50 tabular-nums">${i + 1}</td>
        <td><span class="font-mono font-bold">${esc(it.part_number)}</span><span class="block max-w-[18rem] truncate text-xs text-base-content/60" title="${esc(it.part_name)}">${esc(it.part_name)}</span></td>
        <td class="text-right font-semibold tabular-nums">${fmt(it.esperado, 1)}</td>
        <td><div class="flex items-center gap-2"><span class="kp-prob"><span style="width:${Math.min(100, it.probabilidade)}%"></span></span><span class="tabular-nums text-xs">${prob}</span></div></td>
        <td title="${esc(it.serie_meses.join(' · '))}">${spark(it.serie_meses)}</td>
        <td class="text-right tabular-nums">${fmt(it.ultimos_3m)} × ${fmt(it.anteriores_3m)}</td>
        <td><span class="badge badge-sm ${tb} whitespace-nowrap">${tl}</span></td>
        <td class="text-right tabular-nums">${fmt(it.mes_atual)}</td>
        <td class="whitespace-nowrap text-xs">${esc(it.ultima)}</td>
        <td class="text-right">${link ? `<a class="btn btn-ghost btn-xs gap-1 whitespace-nowrap" href="${esc(link)}" title="Abrir no Motor de Detecção"><i class="bi bi-radar" aria-hidden="true"></i>Motor</a>` : ''}</td>
      </tr>`;
    }).join('') : `<tr><td colspan="10" class="py-8 text-center text-base-content/55">${data.items.length ? 'Nenhuma peça com esse filtro.' : 'Sem peças com ocorrência nos últimos meses.'}</td></tr>`;
  }

  async function loadPns(serie) {
    const key = PN_SERIE[serie];
    if (state.pns[key]) { renderPns(); return; }
    const req = ++state.pnReq;
    $('kp-pn-body').innerHTML = '<tr><td colspan="10" class="py-8 text-center text-base-content/55"><span class="loading loading-spinner loading-sm"></span> Calculando peças...</td></tr>';
    try {
      const u = new URL(root.dataset.pnsUrl, window.location.origin);
      u.searchParams.set('serie', key);
      const data = await getJson(u);
      state.pns[key] = data;
      if (req === state.pnReq) renderPns();
    } catch (error) {
      if (req === state.pnReq) $('kp-pn-body').innerHTML = `<tr><td colspan="10" class="py-8 text-center text-error">${esc(error.message)}</td></tr>`;
    }
  }

  /* ------------------------------------------------------------------ geral */
  function selectSerie(serie) {
    state.serie = serie;
    root.querySelectorAll('[data-serie]').forEach((tab) => {
      const on = tab.dataset.serie === serie;
      tab.setAttribute('aria-selected', on ? 'true' : 'false');
      tab.tabIndex = on ? 0 : -1;
    });
    const u = new URL(window.location.href);
    u.searchParams.set('serie', serie);
    window.history.replaceState(null, '', u);
    if (state.visao) renderSerie();
    loadPns(serie);
  }

  async function load() {
    const req = ++state.req;
    $('kp-state').classList.remove('hidden');
    $('kp-content').classList.add('hidden');
    state.pns = {};
    try {
      const data = await getJson(root.dataset.visaoUrl);
      if (req !== state.req) return;
      state.visao = data;
      $('kp-ref').textContent = `Referência ${data.referencia} · mês atual ${data.mes_atual}`;
      $('kp-state').classList.add('hidden');
      $('kp-content').classList.remove('hidden');
      selectSerie(state.serie);
    } catch (error) {
      if (req !== state.req) return;
      $('kp-state').innerHTML = `<p class="text-error"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i> ${esc(error.message)}</p>`;
      toast('error', error.message, 6000);
    }
  }

  root.querySelectorAll('[data-serie]').forEach((tab, index, all) => {
    tab.addEventListener('click', () => selectSerie(tab.dataset.serie));
    tab.addEventListener('keydown', (ev) => {
      if (ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;
      const next = all[(index + (ev.key === 'ArrowRight' ? 1 : all.length - 1)) % all.length];
      next.focus(); selectSerie(next.dataset.serie);
    });
  });
  $('kp-pn-filtro').addEventListener('input', renderPns);
  $('kp-refresh').addEventListener('click', load);

  const initial = new URL(window.location.href).searchParams.get('serie');
  if (initial && PN_SERIE[initial]) state.serie = initial;
  load();
})();
