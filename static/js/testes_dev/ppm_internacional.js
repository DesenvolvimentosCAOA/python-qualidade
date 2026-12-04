// Testes DEV › PPM - Internacional: PPM por montadora e por Part Number + ajuste do denominador.
(() => {
  const root = document.getElementById('sf-ppm-root');
  if (!root) return;

  const $ = (id) => document.getElementById(id);
  const canEdit = root.dataset.canEdit === '1';
  const state = { ppm: null, grid: null, req: 0 };
  const COLORS = ['s0', 's1', 's2'];

  const esc = (v) => String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const fmt = (v, d = 0) => (v == null ? '—' : Number(v).toLocaleString('pt-BR', { maximumFractionDigits: d, minimumFractionDigits: d }));
  const toast = (kind, msg, ms) => { if (typeof window.showToast === 'function') window.showToast(kind, msg, ms); };
  const ask = (msg) => (typeof window.confirmDialog === 'function' ? window.confirmDialog(msg) : Promise.resolve(false));
  const brDate = (iso) => {
    const m = String(iso || '').match(/^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?/);
    return m ? `${m[3]}/${m[2]}/${m[1]}${m[4] ? ` ${m[4]}:${m[5]}` : ''}` : '';
  };

  async function requestJson(url, options = {}) {
    const response = await fetch(url, { ...options, headers: { Accept: 'application/json', ...(options.headers || {}) } });
    if (!(response.headers.get('content-type') || '').includes('application/json')) {
      if (response.status === 403) throw new Error('Seu acesso não permite esta ação.');
      throw new Error(response.redirected ? 'Sessão expirada. Recarregue a página.' : `Resposta inesperada do servidor (${response.status}).`);
    }
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || `Falha na requisição (${response.status}).`);
    return payload;
  }
  const postJson = (url, body) => requestJson(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

  /* ------------------------------------------------------------------ montadoras */
  const kpi = (label, value, small) => `<div class="sf-kpi"><dt>${esc(label)}</dt><dd>${value}</dd>${small ? `<small>${small}</small>` : ''}</div>`;
  const PIECE_ORIGIN = { ajuste: 'ajuste manual', job_master: 'JOB Master', sem_dado: 'sem dado' };

  function brandCard(brand, i) {
    const p = brand.periodo;
    const pieces = brand.pecas_por_veiculo || {};
    const inPeriod = brand.meses.filter((m) => state.ppm.periodo.meses.includes(m.label));
    const noProd = inPeriod.filter((m) => !m.veiculos).map((m) => m.label);
    const noSqe = inPeriod.filter((m) => !m.dados_sqe).map((m) => m.label);
    const notes = [];
    if (noProd.length) notes.push(`sem produção informada: ${noProd.join(', ')}`);
    if (noSqe.length) notes.push(`sem dados do SQE: ${noSqe.join(', ')}`);
    if (!pieces.valor) notes.push('peças por veículo não disponível');
    return `<article class="sf-panel overflow-hidden">
      <div class="sf-brand-head flex flex-wrap items-center justify-between gap-2">
        <h2 class="text-base font-bold"><span class="sf-dot sf-c${i % 3}" aria-hidden="true"></span>${esc(brand.label)}</h2>
        <span class="badge ${p.meses_com_producao === p.meses ? 'badge-ghost' : 'badge-warning'} h-auto py-1 text-xs">${p.meses_com_producao} de ${p.meses} meses calculáveis</span>
      </div>
      <dl class="grid grid-cols-2 sm:grid-cols-3">
        ${kpi('PPM no período', p.ppm == null ? '—' : fmt(p.ppm, 1), p.ppm == null ? 'sem produção para calcular' : `${fmt(p.pecas_defeito_cobertas)} peças ÷ ${fmt(p.pecas_fornecidas)} fornecidas`)}
        ${kpi('Peças com defeito', fmt(p.pecas_defeito), `${fmt(p.bqrs)} BQRs no período`)}
        ${kpi('Veículos produzidos', p.veiculos ? fmt(p.veiculos) : '—', 'meses calculáveis')}
        ${kpi('Peças por veículo', pieces.valor ? fmt(pieces.valor, 1) : '—', esc(PIECE_ORIGIN[pieces.origem] || ''))}
        ${kpi('PPM último mês', (() => { const last = inPeriod[inPeriod.length - 1]; return last && last.ppm != null ? fmt(last.ppm, 1) : '—'; })(), esc(inPeriod.length ? inPeriod[inPeriod.length - 1].label : ''))}
        ${kpi('BQRs por mil veículos', p.veiculos ? fmt(brand.meses.filter((m) => state.ppm.periodo.meses.includes(m.label) && m.veiculos && m.dados_sqe).reduce((s, m) => s + m.bqrs, 0) / p.veiculos * 1000, 1) : '—', 'meses calculáveis')}
      </dl>
      ${notes.length ? `<p class="border-t border-base-300 bg-warning/10 px-3 py-2 text-xs"><i class="bi bi-exclamation-triangle mr-1" aria-hidden="true"></i>${esc(notes.join(' · '))}${canEdit && noProd.length ? ' — informe a produção no quadro abaixo.' : ''}</p>` : ''}
    </article>`;
  }

  /* ------------------------------------------------------------------ gráfico */
  function chartSvg(brands) {
    const months = (brands[0] || {}).meses || [];
    if (!months.length) return '<p class="py-10 text-center text-sm text-base-content/55">Sem dados.</p>';
    const W = 960, H = 270, L = 44, R = 8, T = 18, B = 34;
    const values = brands.flatMap((b) => b.meses.map((m) => m.ppm || 0));
    const max = Math.max(10, ...values) * 1.15;
    const step = (W - L - R) / months.length;
    const bw = Math.max(4, Math.min(26, (step - 8) / Math.max(1, brands.length)));
    const y = (v) => T + (H - T - B) * (1 - v / max);
    const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => max * f);
    let svg = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><defs><pattern id="sf-hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="2" height="5" fill="currentColor" opacity=".18"/></pattern></defs>`;
    ticks.forEach((t) => { svg += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}"/><text x="${L - 6}" y="${y(t) + 3}" text-anchor="end">${fmt(t)}</text>`; });
    svg += `<line class="axis" x1="${L}" x2="${W - R}" y1="${y(0)}" y2="${y(0)}"/>`;
    months.forEach((m, mi) => {
      const x0 = L + mi * step + (step - bw * brands.length) / 2;
      brands.forEach((b, bi) => {
        const month = b.meses[mi];
        const x = x0 + bi * bw;
        if (month.ppm == null) {
          const reason = !month.dados_sqe ? 'sem dados do SQE' : 'sem produção informada';
          svg += `<rect class="gap" x="${x + 1}" y="${y(max * 0.12)}" width="${bw - 2}" height="${y(0) - y(max * 0.12)}"><title>${esc(b.label)} ${esc(month.label)}: ${reason}</title></rect>`;
        } else {
          svg += `<rect class="${COLORS[bi % 3]}" x="${x + 1}" y="${y(month.ppm)}" width="${bw - 2}" height="${Math.max(1, y(0) - y(month.ppm))}"><title>${esc(b.label)} ${esc(month.label)}: PPM ${fmt(month.ppm, 1)} · ${fmt(month.pecas_defeito)} peças · ${fmt(month.veiculos)} veículos</title></rect>`;
          if (bw >= 14) svg += `<text class="value" x="${x + bw / 2}" y="${y(month.ppm) - 3}" text-anchor="middle">${fmt(month.ppm)}</text>`;
        }
      });
      svg += `<text x="${L + mi * step + step / 2}" y="${H - B + 14}" text-anchor="middle">${esc(m.label)}</text>`;
    });
    return `${svg}</svg>`;
  }

  /* ------------------------------------------------------------------ Part Numbers */
  function renderParts() {
    const data = state.ppm;
    const q = $('sf-pn-filtro').value.trim().toUpperCase();
    const brand = $('sf-pn-marca').value;
    const items = data.pns.filter((it) => (!brand || it.marca === brand) && (!q || `${it.part_number} ${it.part_name}`.toUpperCase().includes(q)));
    const labels = Object.fromEntries(data.marcas.map((b) => [b.marca, b.label]));
    $('sf-pn-resumo').textContent = `${fmt(data.total_pns)} PNs com defeito nos meses calculáveis${data.total_pns > data.pns.length ? ` (exibindo os ${data.pns.length} de maior PPM)` : ''}. PPM por PN usa a produção da montadora inteira.`;
    const motor = root.dataset.motorUrl;
    $('sf-pn-body').innerHTML = items.length ? items.map((it, i) => {
      const link = it.ultimo_bqr ? `${motor}?aba=analisar&bqr=${encodeURIComponent(it.ultimo_bqr)}` : '';
      return `<tr>
        <td class="tabular-nums text-base-content/50">${i + 1}</td>
        <td class="whitespace-nowrap">${esc(labels[it.marca] || it.marca)}</td>
        <td><span class="font-mono font-bold">${esc(it.part_number)}</span><span class="block max-w-[18rem] truncate text-xs text-base-content/60" title="${esc(it.part_name)}">${esc(it.part_name)}</span></td>
        <td class="max-w-[12rem] truncate text-xs" title="${esc(it.modelos.join(', '))}">${esc(it.modelos.join(', ')) || '—'}</td>
        <td class="text-right font-semibold tabular-nums">${fmt(it.pecas_defeito)}</td>
        <td class="text-right tabular-nums">${fmt(it.bqrs)}</td>
        <td class="text-right tabular-nums">${it.no_job ? fmt(it.qtd_por_veiculo, 1) : '<span class="badge badge-ghost badge-sm" title="PN não encontrado no JOB Master: considerado 1 por veículo">fora do JOB</span>'}</td>
        <td class="text-right tabular-nums">${fmt(it.pecas_fornecidas)}</td>
        <td class="text-right font-bold tabular-nums">${fmt(it.ppm, 1)}</td>
        <td class="whitespace-nowrap text-xs"><span class="font-mono">${esc(it.ultimo_bqr)}</span><span class="block text-base-content/55">${esc(it.ultima)}</span></td>
        <td class="text-right">${link ? `<a class="btn btn-ghost btn-xs gap-1 whitespace-nowrap" href="${esc(link)}" title="Abrir último BQR no Motor de Detecção"><i class="bi bi-radar" aria-hidden="true"></i>Motor</a>` : ''}</td>
      </tr>`;
    }).join('') : `<tr><td colspan="11" class="py-8 text-center text-base-content/55">${data.pns.length ? 'Nenhuma peça com esse filtro.' : 'Sem peças com defeito nos meses calculáveis (verifique a produção informada).'}</td></tr>`;
  }

  function renderPpm() {
    const data = state.ppm;
    const tipo = $('sf-tipo').selectedOptions[0].textContent;
    $('sf-periodo').innerHTML = `Período <strong>${esc(data.periodo.de)} a ${esc(data.periodo.ate)}</strong> · BQRs: ${esc(tipo.toLowerCase())} · mês corrente fora por estar incompleto.`;
    const avisos = [];
    const disc = data.descartados || {};
    if (disc.qtde_invalida) avisos.push(`${fmt(disc.qtde_invalida)} BQR(s) com quantidade inválida ou acima de ${fmt(data.qtde_max_valida)} entraram sem quantidade (provável erro de digitação).`);
    if (disc.sem_data) avisos.push(`${fmt(disc.sem_data)} BQR(s) sem data válida ficaram fora.`);
    $('sf-avisos').innerHTML = avisos.map((a) => `<p class="rounded-lg border border-base-300 bg-base-200/60 px-3 py-2 text-xs"><i class="bi bi-info-circle mr-1" aria-hidden="true"></i>${esc(a)}</p>`).join('');
    $('sf-brands').innerHTML = data.marcas.length ? data.marcas.map(brandCard).join('')
      : '<p class="sf-panel p-6 text-center text-sm text-base-content/55 lg:col-span-2">Nenhuma montadora com BQRs ou produção no período.</p>';
    $('sf-legend').innerHTML = data.marcas.map((b, i) => `<li><span class="sf-dot sf-c${i % 3}"></span>${esc(b.label)}</li>`).join('')
      + '<li><span class="sf-key sf-key-gap"></span>Sem produção ou sem dados do SQE (não é zero)</li>';
    $('sf-chart').innerHTML = chartSvg(data.marcas);
    renderParts();
  }

  /* ------------------------------------------------------------------ produção */
  function cellTitle(v) {
    if (v.origem === 'ajuste') return `Ajuste manual${v.atualizado_em ? ` em ${brDate(v.atualizado_em)}` : ''}${v.atualizado_por ? ` por ${v.atualizado_por}` : ''}`;
    if (v.origem === 'financeiro') return 'Financeiro › Parada de Linha';
    return 'Sem produção informada';
  }

  function renderGrid() {
    const g = state.grid;
    $('sf-prod-head').innerHTML = `<tr><th class="sf-sticky">Montadora</th><th class="text-right">Peças/veículo</th>${g.meses.map((m) => `<th class="text-right">${esc(m.label)}</th>`).join('')}</tr>`;
    const dis = canEdit ? '' : 'disabled';
    $('sf-prod-body').innerHTML = g.marcas.map((b) => {
      const pieces = b.pecas_por_veiculo || {};
      const piecesAdjusted = pieces.origem === 'ajuste';
      return `<tr>
        <th class="sf-sticky whitespace-nowrap">${esc(b.label)}</th>
        <td class="text-right"><input type="text" inputmode="decimal" class="input input-bordered input-xs sf-cell-input ${piecesAdjusted ? 'sf-adjusted' : ''}" ${dis}
          data-kind="pecas" data-marca="${esc(b.marca)}" data-original="${piecesAdjusted ? esc(pieces.valor) : ''}" value="${piecesAdjusted ? esc(fmt(pieces.valor, 1)) : ''}"
          placeholder="${b.pecas_job_master ? esc(fmt(b.pecas_job_master, 1)) : '—'}" aria-label="Peças por veículo ${esc(b.label)}"
          title="${piecesAdjusted ? esc(cellTitle(pieces)) : `JOB Master: ${b.pecas_job_master ? fmt(b.pecas_job_master, 1) : 'sem dado'}`}"></td>
        ${b.valores.map((v) => `<td class="text-right"><input type="text" inputmode="numeric" class="input input-bordered input-xs sf-cell-input ${v.origem === 'ajuste' ? 'sf-adjusted' : ''}" ${dis}
          data-kind="producao" data-marca="${esc(b.marca)}" data-mes="${esc(v.key)}" data-origem="${esc(v.origem)}" data-original="${v.veiculos == null ? '' : v.veiculos}"
          value="${v.veiculos == null ? '' : esc(fmt(v.veiculos))}" placeholder="—" aria-label="Veículos ${esc(b.label)} ${esc(v.key)}" title="${esc(cellTitle(v))}"></td>`).join('')}
      </tr>`;
    }).join('');
  }

  const parseIntBr = (text) => (text.trim() === '' ? null : Number(text.replace(/\./g, '').replace(/\s/g, '')));
  const parseDecBr = (text) => (text.trim() === '' ? null : Number(text.replace(/\./g, '').replace(',', '.')));

  async function saveCell(input) {
    const kind = input.dataset.kind;
    const original = input.dataset.original === '' ? null : Number(input.dataset.original);
    const value = kind === 'pecas' ? parseDecBr(input.value) : parseIntBr(input.value);
    if (value !== null && (!Number.isFinite(value) || value <= 0 || (kind === 'producao' && !Number.isInteger(value)))) {
      toast('error', kind === 'pecas' ? 'Peças por veículo deve ser um número maior que zero.' : 'Veículos deve ser um número inteiro maior que zero.');
      input.value = original == null ? '' : fmt(original, kind === 'pecas' ? 1 : 0);
      return;
    }
    if (value === original) return;
    const adjusted = input.classList.contains('sf-adjusted');
    if (value === null && !adjusted) { input.value = original == null ? '' : fmt(original); return; }
    if (value === null && !(await ask(kind === 'pecas'
      ? 'Remover o ajuste de peças por veículo? O cálculo volta a usar o JOB Master.'
      : 'Remover o ajuste deste mês? O cálculo volta a usar a produção do Financeiro, se houver.'))) {
      input.value = original == null ? '' : fmt(original, kind === 'pecas' ? 1 : 0);
      return;
    }
    input.classList.add('sf-saving');
    input.disabled = true;
    try {
      state.grid = kind === 'pecas'
        ? await postJson(root.dataset.salvarPecasUrl, { marca: input.dataset.marca, pecas_por_veiculo: value })
        : await postJson(root.dataset.salvarProducaoUrl, { marca: input.dataset.marca, mes: input.dataset.mes, veiculos: value });
      renderGrid();
      toast('success', value === null ? 'Ajuste removido.' : 'Ajuste salvo. PPM recalculado.', 2500);
      await loadPpm();
    } catch (error) {
      toast('error', error.message);
      input.classList.remove('sf-saving');
      input.disabled = false;
      input.value = original == null ? '' : fmt(original, kind === 'pecas' ? 1 : 0);
    }
  }

  /* ------------------------------------------------------------------ carga */
  async function loadPpm() {
    const req = ++state.req;
    const url = new URL(root.dataset.ppmUrl, window.location.origin);
    url.searchParams.set('meses', $('sf-meses').value);
    if ($('sf-tipo').value) url.searchParams.set('tipo', $('sf-tipo').value);
    const payload = await requestJson(url);
    if (req !== state.req) return;
    state.ppm = payload;
    renderPpm();
  }

  async function loadAll() {
    $('sf-refresh').disabled = true;
    try {
      const [grid] = await Promise.all([requestJson(root.dataset.producaoUrl), loadPpm()]);
      state.grid = grid;
      renderGrid();
      $('sf-state').classList.add('hidden');
      $('sf-content').classList.remove('hidden');
    } catch (error) {
      $('sf-state').innerHTML = `<i class="bi bi-exclamation-octagon text-2xl text-error" aria-hidden="true"></i><p class="mt-2">${esc(error.message)}</p>
        <button type="button" class="btn btn-sm btn-outline mt-3" id="sf-retry">Tentar novamente</button>`;
      $('sf-state').classList.remove('hidden');
      $('sf-retry').addEventListener('click', () => {
        $('sf-state').innerHTML = '<span class="loading loading-spinner loading-md text-primary"></span><p class="mt-2">Calculando PPM...</p>';
        loadAll();
      });
    } finally {
      $('sf-refresh').disabled = false;
    }
  }

  async function reloadPpm() {
    $('sf-brands').setAttribute('aria-busy', 'true');
    try { await loadPpm(); } catch (error) { toast('error', error.message); } finally { $('sf-brands').removeAttribute('aria-busy'); }
  }

  $('sf-meses').addEventListener('change', reloadPpm);
  $('sf-tipo').addEventListener('change', reloadPpm);
  $('sf-refresh').addEventListener('click', loadAll);
  $('sf-pn-filtro').addEventListener('input', () => state.ppm && renderParts());
  $('sf-pn-marca').addEventListener('change', () => state.ppm && renderParts());
  $('sf-prod-body').addEventListener('change', (event) => {
    const input = event.target.closest('input.sf-cell-input');
    if (input) saveCell(input);
  });
  $('sf-prod-body').addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && event.target.matches('input.sf-cell-input')) event.target.blur();
  });
  loadAll();
})();
