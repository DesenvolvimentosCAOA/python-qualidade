// Testes DEV › Índice de Fornecedor - Internacional: ranking por montadora, composição e tendência.
// O servidor entrega os valores brutos de cada componente; a nota é recalculada aqui para permitir
// simular pesos/faixas (salvos só neste navegador). Com o padrão, o resultado é igual ao do servidor.
(() => {
  const root = document.getElementById('sf-idx-root');
  if (!root) return;

  const $ = (id) => document.getElementById(id);
  const STORE_KEY = 'qapp.testesDev.indiceFornecedor.config.v1';
  const state = { data: null, config: null, brand: '', req: 0 };
  const LINE = ['s0', 's1', 's2'];

  const esc = (v) => String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const fmt = (v, d = 0) => (v == null ? '—' : Number(v).toLocaleString('pt-BR', { maximumFractionDigits: d, minimumFractionDigits: d }));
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

  /* ------------------------------------------------------------------ configuração */
  function defaults() {
    const out = {};
    state.data.ordem.map((key) => [key, state.data.componentes[key]]).forEach(([key, meta]) => { out[key] = { peso: meta.peso, faixa: meta.faixa ? [...meta.faixa] : null }; });
    return out;
  }
  function loadConfig() {
    const base = defaults();
    try {
      const saved = JSON.parse(window.localStorage.getItem(STORE_KEY) || 'null');
      if (saved && typeof saved === 'object') {
        Object.keys(base).forEach((key) => {
          const item = saved[key];
          if (!item) return;
          if (Number.isFinite(item.peso) && item.peso >= 0) base[key].peso = item.peso;
          if (base[key].faixa && Array.isArray(item.faixa) && item.faixa.every(Number.isFinite) && item.faixa[0] < item.faixa[1]) base[key].faixa = item.faixa;
        });
      }
    } catch (_) { /* armazenamento indisponível: usa o padrão */ }
    return base;
  }
  function isCustom() {
    const base = defaults();
    return Object.keys(base).some((k) => base[k].peso !== state.config[k].peso || String(base[k].faixa) !== String(state.config[k].faixa));
  }
  function saveConfig() {
    try {
      if (isCustom()) window.localStorage.setItem(STORE_KEY, JSON.stringify(state.config));
      else window.localStorage.removeItem(STORE_KEY);
    } catch (_) { /* sem persistência: vale só nesta visita */ }
  }

  /* ------------------------------------------------------------------ cálculo (espelha supplier_quality.compute_index) */
  const round1 = (v) => Math.round(v * 10) / 10;
  function componentScore(key, value) {
    if (value == null) return null;
    const meta = state.data.componentes[key];
    if (meta.tipo === 'taxa') return round1(Math.max(0, Math.min(100, value)));
    const [good, bad] = state.config[key].faixa;
    if (value <= good) return 100;
    if (value >= bad) return 0;
    return round1(100 * (bad - value) / (bad - good));
  }
  function classify(score) {
    if (score == null) return '—';
    return state.data.classes.find((c) => score >= c.minimo).classe;
  }
  function computeIndex(values) {
    const keys = state.data.ordem;
    const total = keys.reduce((s, k) => s + (values && values[k] != null ? state.config[k].peso : 0), 0);
    let score = 0;
    const parts = keys.map((key) => {
      const sub = componentScore(key, values ? values[key] : null);
      const weight = state.config[key].peso;
      if (sub != null && total) score += sub * weight / total;
      return { key, valor: values ? values[key] : null, nota: sub, peso: weight, efetivo: sub != null && total ? weight / total * 100 : 0 };
    });
    const final = total ? round1(score) : null;
    return { indice: final, classe: classify(final), parts };
  }

  /* ------------------------------------------------------------------ render */
  const meterColor = (nota) => (nota == null ? '' : nota >= 80 ? 'bg-success' : nota >= 60 ? 'bg-warning' : 'bg-error');
  const unitFmt = (key, v) => {
    if (v == null) return '—';
    const unit = state.data.componentes[key].unidade;
    if (unit === '%') return `${fmt(v, 1)}%`;
    return fmt(v, key === 'ppm' ? 1 : 2);
  };
  const grade = (cls, size = '') => `<span class="sf-grade ${cls === '—' ? 'sf-grade-none' : `sf-grade-${cls}`} ${size}" aria-label="Classe ${esc(cls)}">${esc(cls)}</span>`;

  function delta(now, before) {
    if (now == null || before == null) return '<span class="text-base-content/45">—</span>';
    const d = round1(now - before);
    const icon = d > 0.5 ? 'bi-arrow-up-right text-success' : d < -0.5 ? 'bi-arrow-down-right text-error' : 'bi-dash text-base-content/50';
    return `<span class="tabular-nums">${fmt(before, 1)}</span> <span class="whitespace-nowrap text-xs"><i class="bi ${icon}" aria-hidden="true"></i>${d > 0 ? '+' : ''}${fmt(d, 1)}</span>`;
  }

  function enrich() {
    const custom = isCustom();
    return state.data.marcas.map((b, i) => {
      const now = computeIndex(b.valores);
      if (!custom) { // padrão: exatamente os números do servidor (evita diferença de arredondamento)
        now.indice = b.indice;
        now.classe = b.classe;
        now.parts.forEach((p) => { const s = b.componentes.find((c) => c.key === p.key); if (s) { p.nota = s.nota; p.efetivo = s.peso_efetivo; } });
      }
      const before = b.indice_anterior == null ? null : (custom ? computeIndex(b.valores_anteriores).indice : b.indice_anterior);
      return { ...b, color: i, calc: now, anterior: before,
        mensalCalc: b.mensal.map((m) => ({ ...m, indice: m.sem_dados ? null : (custom ? computeIndex(m.valores).indice : m.indice) })) };
    }).sort((a, b) => (a.calc.indice == null) - (b.calc.indice == null) || (b.calc.indice || 0) - (a.calc.indice || 0));
  }

  function renderRanking(rows) {
    const keys = state.data.ordem;
    $('sf-rank-body').innerHTML = rows.length ? rows.map((b) => `<tr class="cursor-pointer ${b.marca === state.brand ? 'bg-base-200/70' : ''}" data-marca="${esc(b.marca)}" tabindex="0" aria-label="Ver composição ${esc(b.label)}">
        <th class="sf-sticky whitespace-nowrap"><span class="sf-dot sf-c${b.color % 3}" aria-hidden="true"></span>${esc(b.label)}</th>
        <td class="text-center">${grade(b.calc.classe, 'h-9 w-9 text-lg')}</td>
        <td class="text-right text-lg font-extrabold tabular-nums">${fmt(b.calc.indice, 1)}</td>
        <td class="text-right">${delta(b.calc.indice, b.anterior)}</td>
        ${keys.map((k) => {
          const part = b.calc.parts.find((p) => p.key === k);
          return `<td title="${esc(b.detalhes[k])}"><div class="tabular-nums font-semibold">${unitFmt(k, part.valor)}</div>
            ${part.nota == null ? '<span class="text-xs text-base-content/45">fora do cálculo</span>'
              : `<div class="flex items-center gap-1"><span class="sf-meter"><span class="${meterColor(part.nota)}" style="width:${part.nota}%"></span></span><span class="text-xs tabular-nums text-base-content/60">${fmt(part.nota)}</span></div>`}</td>`;
        }).join('')}
        <td class="whitespace-nowrap text-xs text-base-content/65">${fmt(b.bqrs)} BQRs<br>${b.meses_com_dados}/${b.meses} meses c/ SQE · ${b.meses_com_producao} c/ produção</td>
      </tr>`).join('')
      : `<tr><td colspan="${5 + keys.length}" class="py-8 text-center text-base-content/55">Nenhuma montadora com BQRs no período.</td></tr>`;
  }

  function renderDetail(rows) {
    const b = rows.find((r) => r.marca === state.brand) || rows[0];
    $('sf-brand-tabs').innerHTML = rows.map((r) => `<button type="button" role="tab" class="btn btn-xs join-item ${r.marca === (b && b.marca) ? 'btn-primary' : 'btn-ghost'}"
      aria-selected="${r.marca === (b && b.marca)}" data-marca="${esc(r.marca)}">${esc(r.label)}</button>`).join('');
    if (!b) { $('sf-detail').innerHTML = '<p class="text-sm text-base-content/55">Sem dados.</p>'; return; }
    const missingProd = b.meses_com_producao < b.meses;
    $('sf-detail').innerHTML = `
      <div class="flex items-center gap-3">${grade(b.calc.classe)}
        <div><p class="text-2xl font-extrabold tabular-nums">${fmt(b.calc.indice, 1)}</p><p class="text-xs text-base-content/60">${esc(b.label)} · ${esc(state.data.periodo.de)} a ${esc(state.data.periodo.ate)}</p></div></div>
      <ul class="space-y-2">${b.calc.parts.map((p) => `<li class="rounded-lg border border-base-300 px-3 py-2 ${p.nota == null ? 'opacity-60' : ''}">
          <div class="flex items-center justify-between gap-2 text-sm"><span class="font-semibold">${esc(state.data.componentes[p.key].label)}</span>
            <span class="tabular-nums">${unitFmt(p.key, p.valor)}</span></div>
          <div class="mt-1 flex items-center justify-between gap-2 text-xs text-base-content/60">
            <span>${esc(b.detalhes[p.key])}</span>
            <span class="whitespace-nowrap">${p.nota == null ? 'fora do cálculo' : `nota ${fmt(p.nota)} · peso ${fmt(p.efetivo, 0)}%`}</span></div>
        </li>`).join('')}</ul>
      ${missingProd ? `<p class="rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-xs">Produção informada em ${b.meses_com_producao} de ${b.meses} meses: PPM e BQRs/mil usam só esses meses${b.meses_com_producao ? '' : ' e ficam fora do índice'}.
        <a class="link" href="${esc(root.dataset.ppmPage)}">Informar produção</a></p>` : ''}`;
  }

  function chartSvg(rows) {
    const months = (rows[0] || {}).mensalCalc || [];
    if (!months.length) return '<p class="py-10 text-center text-sm text-base-content/55">Sem dados.</p>';
    const W = 900, H = 270, L = 34, R = 10, T = 12, B = 30;
    const y = (v) => T + (H - T - B) * (1 - v / 100);
    const step = (W - L - R) / months.length;
    const x = (i) => L + step * i + step / 2;
    const bands = state.data.classes;
    let svg = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">`;
    let top = 100;
    bands.forEach((c) => { svg += `<rect class="band-${c.classe.toLowerCase()}" x="${L}" y="${y(top)}" width="${W - L - R}" height="${y(c.minimo) - y(top)}"/>`; top = c.minimo; });
    [0, 20, 40, 60, 80, 100].forEach((t) => { svg += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}"/><text x="${L - 5}" y="${y(t) + 3}" text-anchor="end">${t}</text>`; });
    months.forEach((m, i) => { svg += `<text x="${x(i)}" y="${H - B + 14}" text-anchor="middle">${esc(m.label)}</text>`; });
    rows.forEach((b) => {
      let path = '';
      let pen = false; // mês sem dados interrompe a linha
      b.mensalCalc.forEach((m, i) => {
        if (m.indice == null) { pen = false; return; }
        path += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(m.indice).toFixed(1)} `;
        pen = true;
      });
      svg += `<path class="line ${LINE[b.color % 3]}" style="fill:none" d="${path.trim()}"/>`;
      b.mensalCalc.forEach((m, i) => {
        if (m.indice == null) return;
        svg += `<circle class="${LINE[b.color % 3]}" cx="${x(i)}" cy="${y(m.indice)}" r="3.2"><title>${esc(b.label)} ${esc(m.label)}: ${fmt(m.indice, 1)} (${classify(m.indice)})</title></circle>`;
      });
    });
    return `${svg}</svg>`;
  }

  function render() {
    const rows = enrich();
    if (!rows.some((r) => r.marca === state.brand)) state.brand = rows.length ? rows[0].marca : '';
    const p = state.data.periodo;
    $('sf-periodo').innerHTML = `Período <strong>${esc(p.de)} a ${esc(p.ate)}</strong> (${p.meses} meses fechados) · comparado com ${esc(p.anterior.de)} a ${esc(p.anterior.ate)}`;
    $('sf-custom').classList.toggle('hidden', !isCustom());
    renderRanking(rows);
    renderDetail(rows);
    $('sf-legend').innerHTML = rows.map((b) => `<li><span class="sf-dot sf-c${b.color % 3}"></span>${esc(b.label)}</li>`).join('');
    $('sf-chart').innerHTML = chartSvg(rows);
  }

  /* ------------------------------------------------------------------ modal pesos */
  const dialog = $('sf-pesos');
  function openWeights() {
    $('sf-pesos-body').innerHTML = state.data.ordem.map((key) => [key, state.data.componentes[key]]).map(([key, meta]) => {
      const cfg = state.config[key];
      const unit = meta.unidade === '%' ? '%' : '';
      return `<tr><th class="text-sm font-semibold">${esc(meta.label)}<span class="block text-xs font-normal text-base-content/55">${meta.tipo === 'taxa' ? 'percentual: 100% = nota 100' : `em ${esc(meta.unidade)}; menor é melhor`}</span></th>
        <td class="text-right"><input type="number" min="0" max="100" step="1" class="input input-bordered input-sm sf-num-input" data-key="${key}" data-field="peso" value="${cfg.peso}" aria-label="Peso ${esc(meta.label)}"></td>
        ${meta.tipo === 'taxa' ? '<td colspan="2" class="text-center text-xs text-base-content/45">não se aplica</td>'
          : `<td class="text-right"><input type="number" min="0" step="any" class="input input-bordered input-sm sf-num-input" data-key="${key}" data-field="bom" value="${cfg.faixa[0]}" aria-label="Faixa boa ${esc(meta.label)}">${unit}</td>
             <td class="text-right"><input type="number" min="0" step="any" class="input input-bordered input-sm sf-num-input" data-key="${key}" data-field="ruim" value="${cfg.faixa[1]}" aria-label="Faixa ruim ${esc(meta.label)}">${unit}</td>`}
      </tr>`;
    }).join('');
    dialog.showModal();
  }
  function applyWeights() {
    const next = JSON.parse(JSON.stringify(state.config));
    const inputs = [...$('sf-pesos-body').querySelectorAll('input')];
    for (const input of inputs) {
      const value = Number(input.value);
      if (input.value.trim() === '' || !Number.isFinite(value) || value < 0) { toast('error', 'Use apenas números maiores ou iguais a zero.'); input.focus(); return; }
      const item = next[input.dataset.key];
      if (input.dataset.field === 'peso') item.peso = value;
      else item.faixa[input.dataset.field === 'bom' ? 0 : 1] = value;
    }
    const bad = Object.entries(next).find(([, item]) => item.faixa && item.faixa[0] >= item.faixa[1]);
    if (bad) { toast('error', `${state.data.componentes[bad[0]].label}: a faixa “bom” deve ser menor que a “ruim”.`); return; }
    if (!Object.values(next).some((item) => item.peso > 0)) { toast('error', 'Pelo menos um componente precisa ter peso maior que zero.'); return; }
    state.config = next;
    saveConfig();
    dialog.close();
    render();
    toast('success', isCustom() ? 'Simulação aplicada (somente neste navegador).' : 'Padrão aplicado.', 2500);
  }

  /* ------------------------------------------------------------------ carga */
  async function load() {
    const req = ++state.req;
    $('sf-refresh').disabled = true;
    try {
      const url = new URL(root.dataset.indiceUrl, window.location.origin);
      url.searchParams.set('meses', $('sf-meses').value);
      const payload = await getJson(url);
      if (req !== state.req) return;
      state.data = payload;
      state.config = loadConfig();
      render();
      $('sf-state').classList.add('hidden');
      $('sf-content').classList.remove('hidden');
    } catch (error) {
      if (state.data) { toast('error', error.message); return; }
      $('sf-state').innerHTML = `<i class="bi bi-exclamation-octagon text-2xl text-error" aria-hidden="true"></i><p class="mt-2">${esc(error.message)}</p>
        <button type="button" class="btn btn-sm btn-outline mt-3" id="sf-retry">Tentar novamente</button>`;
      $('sf-retry').addEventListener('click', () => {
        $('sf-state').innerHTML = '<span class="loading loading-spinner loading-md text-primary"></span><p class="mt-2">Calculando índice...</p>';
        load();
      });
    } finally {
      if (req === state.req) $('sf-refresh').disabled = false;
    }
  }

  const pickBrand = (marca) => { if (marca && marca !== state.brand) { state.brand = marca; render(); } };
  $('sf-rank-body').addEventListener('click', (e) => { const tr = e.target.closest('tr[data-marca]'); if (tr) pickBrand(tr.dataset.marca); });
  $('sf-rank-body').addEventListener('keydown', (e) => {
    const tr = e.target.closest('tr[data-marca]');
    if (tr && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); pickBrand(tr.dataset.marca); }
  });
  $('sf-brand-tabs').addEventListener('click', (e) => { const btn = e.target.closest('button[data-marca]'); if (btn) pickBrand(btn.dataset.marca); });
  $('sf-meses').addEventListener('change', load);
  $('sf-refresh').addEventListener('click', load);
  $('sf-pesos-open').addEventListener('click', () => state.data && openWeights());
  $('sf-pesos-apply').addEventListener('click', applyWeights);
  $('sf-pesos-reset').addEventListener('click', () => {
    state.config = defaults();
    saveConfig();
    dialog.close();
    render();
    toast('success', 'Pesos e faixas padrão restaurados.', 2500);
  });
  dialog.querySelectorAll('[data-close]').forEach((btn) => btn.addEventListener('click', () => dialog.close()));
  load();
})();
