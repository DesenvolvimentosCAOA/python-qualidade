(function () {
  'use strict';
  const root = document.getElementById('aud-analises');
  if (!root) return;
  const { esc, toast, api, kpi } = window.AUD;
  const G = window.AUDG;
  const el = { abas: root.querySelector('[data-abas]'), corpo: root.querySelector('[data-corpo]') };
  const filtros = Array.from(root.querySelectorAll('[data-f]'));
  const state = { aba: 'resultados', dados: null, dim: 'peca_nome', med: 'pts', proc: null };
  const corNota = (v) => (v == null ? '' : v >= 99.6 ? 'ok' : v >= 79.6 ? 'az' : v >= 49.6 ? 'am' : 'nok');
  const rotMes = (k) => ['Jan', 'Fev', 'Mar', 'Abr', 'Mai', 'Jun', 'Jul', 'Ago', 'Set', 'Out', 'Nov', 'Dez'][Number(k.slice(5, 7)) - 1] + '/' + k.slice(2, 4);
  const card = (titulo, corpo) => `<div class="card p-3"><h3 class="m-0 mb-2 font-bold text-sm">${titulo}</h3>${corpo}</div>`;
  const tag = (v, meta) => (v == null ? '<span class="opacity-60">sem dado</span>' : `<span class="badge badge-sm ${meta == null ? 'badge-ghost' : v >= meta ? 'badge-success' : 'badge-error'}">${G.pct(v)}</span>`);

  function resultados(d) {
    const r = d.resultados, mt = r.realizado_vs_meta;
    return `<div class="qk-grid">${[kpi('Veículos auditados', r.veiculos, 'primary', 'bi-car-front'), kpi('Nota média', r.nota_media == null ? '—' : G.num(r.nota_media, 0), '', 'bi-award'),
      kpi('Score médio por veículo', r.score_medio == null ? '—' : `${G.num(r.score_medio, 0)} pts`, '', 'bi-speedometer2'), kpi('Defeitos por veículo', r.defeitos_por_veiculo == null ? '—' : G.num(r.defeitos_por_veiculo, 1), '', 'bi-exclamation-triangle')].join('')}</div>
      ${card('Aprovação técnica por processo, contra a meta', G.barras(r.aprovacao_processo.map((p) => ({ rotulo: p.nome, valor: p.valor, cor: p.meta == null ? G.PALETA[0] : p.valor >= p.meta ? G.OK : G.NOK })), { pct: true, max: 1 }))}
      ${card('Quadro de resultados: nota média por modelo e mês', `<div class="overflow-x-auto"><table class="table table-sm"><thead><tr><th>Modelo</th>${d.tendencias.meses.map((k) => `<th>${rotMes(k)}</th>`).join('')}<th>Acum.</th></tr></thead><tbody>
        ${r.quadro.map((l) => `<tr><td><b>${esc(l.modelo)}</b></td>${l.meses.map((v) => `<td>${v == null ? '' : `<span class="aud-nota ${corNota(v)}">${v}</span>`}</td>`).join('')}<td><span class="aud-nota ${corNota(l.acumulado)}">${l.acumulado}</span></td></tr>`).join('') || '<tr><td colspan="9" class="opacity-60">Sem auditorias no período.</td></tr>'}</tbody></table></div>
        <p class="text-xs opacity-70 m-0">Nota = teto da fase do veículo (${Object.entries(r.metas_fase).map(([f, v]) => `${f} ${v}`).join(', ')}) ÷ score × 100, limitada a 100. Faixas: 100 · 80 a 99 · 50 a 79 · abaixo de 50.</p>`)}
      <div class="aud-duas">${card(`Auditorias realizadas × meta (${mt.ano}, acumulado)`, G.linha([{ nome: 'Realizado', valores: mt.realizado }, { nome: 'Meta', cor: G.META, valores: mt.meta }], mt.meses.map(rotMes), { min: 0 }))}
        ${card('Demérito médio por departamento, contra o teto', G.barras(r.demerito_departamento.map((x) => ({ rotulo: `${x.codigo} ${x.nome}`, valor: x.media, cor: x.media > x.teto ? G.NOK : G.OK, extra: ` / ${x.teto}` })), { max: Math.max(...r.demerito_departamento.map((x) => Math.max(x.media, x.teto)), 1) }))}</div>`;
  }

  function tendencias(d) {
    const t = d.tendencias, rot = t.meses.map(rotMes);
    return `<div class="aud-duas">${card('Nota média do veículo', G.linha([{ nome: 'Nota', valores: t.nota }], rot, { min: 0, max: 100, meta: 80 }))}
      ${card('Score médio (demérito) por veículo', G.linha([{ nome: 'Score', valores: t.score }], rot, { min: 0, meta: t.meta_score }))}
      ${card('Defeitos por veículo, por classe', G.linha([{ nome: 'Aparência', cor: '#b3261e', valores: t.defeitos_classe.aparencia }, { nome: 'Funcional', cor: '#c25e00', valores: t.defeitos_classe.funcional }, { nome: 'Sem classe', cor: '#5b6778', valores: t.defeitos_classe.sem_classe }], rot, { min: 0 }))}
      ${card('Veículos auditados por mês', G.linha([{ nome: 'Auditorias', valores: t.auditorias_mes }], rot, { min: 0 }))}</div>
      <h3 class="m-0 font-bold">Aprovação técnica por processo</h3>
      <div class="aud-duas">${t.processos.map((p) => card(esc(p.nome), G.linha([{ nome: p.nome, valores: p.valores }], rot, { pct: true, meta: p.meta }))).join('') || '<p class="aud-vazio">Sem medições no período.</p>'}</div>`;
  }

  function pareto(d) {
    const dims = { peca_nome: 'Peça', descricao: 'Tipo de defeito', departamento_codigo: 'Departamento', classe: 'Classe', modelo_codigo: 'Modelo' };
    const chave = state.med === 'pts' ? 'pts' : 'n';
    const g = d.pareto[state.dim].map((x) => ({ ...x, valor: x[chave] })).sort((a, b) => b.valor - a.valor);
    const total = g.reduce((a, x) => a + x.valor, 0) || 1;
    let ac = 0;
    return `<div class="flex flex-wrap gap-4"><div><div class="text-xs opacity-70 mb-1">Agrupar por</div><div class="aud-abas" style="padding:0;border:0">${Object.entries(dims).map(([k, n]) => `<button type="button" data-dim="${k}" aria-selected="${state.dim === k}">${n}</button>`).join('')}</div></div>
      <div><div class="text-xs opacity-70 mb-1">Medir por</div><div class="aud-abas" style="padding:0;border:0">${[['pts', 'Pontos de demérito'], ['n', 'Ocorrências']].map(([k, n]) => `<button type="button" data-med="${k}" aria-selected="${state.med === k}">${n}</button>`).join('')}</div></div></div>
      ${card(`Pareto de defeitos por ${dims[state.dim].toLowerCase()} (${state.med === 'pts' ? 'pontos de demérito' : 'ocorrências'})`, G.pareto(g.slice(0, 15)))}
      <div class="overflow-x-auto"><table class="table table-sm"><thead><tr><th>${dims[state.dim]}</th><th>Ocorrências</th><th>Pontos</th><th>% do total</th><th>% acumulado</th></tr></thead><tbody>
      ${g.map((x) => { ac += x.valor; return `<tr><td>${esc(x.rotulo)}</td><td>${x.n}</td><td>${x.pts}</td><td>${G.pct(x.valor / total)}</td><td>${G.pct(ac / total)}</td></tr>`; }).join('') || '<tr><td colspan="5" class="opacity-60">Sem defeitos no período.</td></tr>'}</tbody></table></div>`;
  }

  function pontos(d) {
    if (!d.pontos.length) return '<p class="aud-vazio">Sem medições no período.</p>';
    const p = d.pontos.find((x) => x.processo === state.proc) || d.pontos[0];
    state.proc = p.processo;
    return `<div class="aud-abas" style="padding:0;border:0">${d.pontos.map((x) => `<button type="button" data-proc="${esc(x.processo)}" aria-selected="${x.processo === p.processo}">${esc(x.nome)}</button>`).join('')}</div>
      <div class="aud-duas">${card('Resumo', `<div class="mb-2">Aprovação geral ${tag(p.aprovacao, p.meta)} ${p.meta != null ? `<span class="text-xs opacity-70">meta ${G.pct(p.meta)}</span>` : ''}</div>
        ${p.por_caracteristica.length > 1 ? G.barras(p.por_caracteristica.filter((c) => c.valor != null), { pct: true, max: 1 }) : ''}`)}
      ${card('Pontos mais críticos', `<div class="overflow-x-auto"><table class="table table-sm"><thead><tr><th>Ponto</th><th>Aprovação</th><th>Fora</th><th>Média</th></tr></thead><tbody>
        ${p.criticos.map((x) => `<tr><td>${esc(x.nome)}${x.lado ? ' ' + esc(x.lado) : ''}</td><td>${tag(x.taxa, p.meta)}</td><td>${x.nok} de ${x.n}</td><td>${G.num(x.media, 2)}</td></tr>`).join('')}</tbody></table></div>`)}</div>`;
  }

  const pecas = (d) => `<div class="aud-duas"><div><div class="aud-3d ust-panel" style="position:relative"><div class="aud-vistas">${['geral', 'frente', 'lh', 'rh', 'traseira', 'topo'].map((k, i) => `<button type="button" class="btn btn-xs" data-vista="${k}">${['Geral', 'Frente', 'Lado LH', 'Lado RH', 'Traseira', 'Topo'][i]}</button>`).join('')}</div>
      <div id="aud-carro3d-an"><p class="aud-vazio">Montando o carro…</p></div></div>
      <div class="legenda text-xs mt-1"><span style="color:#b3261e">●</span> Aparência <span style="color:#c25e00;margin-left:8px">●</span> Funcional</div></div>
      <div><div class="card p-3" data-info-pino><h3 class="m-0 font-bold text-sm">${d.defeitos_total} defeitos no período</h3><p class="text-xs opacity-70 m-0">${d.defeitos_carro.length} têm ponto marcado no carro. Toque num ponto para ver o defeito.</p></div>
      ${card('Peças com mais defeitos', G.barras(d.pecas.map((x) => ({ rotulo: x.rotulo, valor: x.n, extra: ` · ${x.pts} pts` })), { fmt: (v) => G.num(v, 0) }))}</div></div>`;

  async function carro3d(d) {
    const caixa = el.corpo.querySelector('#aud-carro3d-an');
    if (!caixa) return;
    try {
      const mod = await import(root.dataset.carro3d);
      caixa.innerHTML = '';
      const modelo = root.querySelector('[data-f="modelo"]').value;   // com filtro de modelo mostra a carroceria dele
      const carro = mod.criarCarro(caixa, {
        modelo, aoEscolherPeca: () => {}, aoMarcarPonto: () => {}, aoErrarPonto: () => {}, aoPassar: () => {},
        aoTocarPino: (p) => {
          const x = d.defeitos_carro.find((y) => y.id === p.id);
          if (x) el.corpo.querySelector('[data-info-pino]').innerHTML = `<h3 class="m-0 font-bold text-sm">${esc(x.peca_nome)}: ${esc(x.descricao)}</h3><p class="text-xs m-0">${esc(x.barcode)} · ${x.score} pts · ${esc(x.classe || '')}</p>${x.foto_caminho ? `<img class="mt-2 rounded max-h-48" src="${root.dataset.arquivoUrl}${x.foto_caminho}" alt="Foto do defeito">` : ''}`;
        },
        aoCarregar: (api) => api.definirPinos(d.defeitos_carro.map((x) => ({ id: x.id, n: '', x: x.ponto_x, y: x.ponto_y, z: x.ponto_z, peca: x.peca_codigo, cor: x.classe === 'FUNCIONAL' ? '#c25e00' : '#b3261e' }))),
      });
      carro.modoPeca();
      el.corpo.querySelectorAll('[data-vista]').forEach((b) => b.addEventListener('click', () => carro.vista(b.dataset.vista)));
    } catch (err) { console.error(err); caixa.innerHTML = '<p class="aud-vazio">Não foi possível carregar o carro 3D neste aparelho.</p>'; }
  }

  function plano(d) {
    const p = d.plano;
    return `<div class="qk-grid">${[kpi('Em aberto', p.abertas, p.abertas ? 'warning' : '', 'bi-inbox'), kpi('Tempo médio até concluir', p.tempo_medio_dias == null ? '—' : `${G.num(p.tempo_medio_dias, 0)} dias`, '', 'bi-hourglass-split'),
      kpi('Concluídas no prazo', p.no_prazo == null ? '—' : G.pct(p.no_prazo), 'success', 'bi-check2-circle'), kpi('Aging médio das abertas', p.aging_medio == null ? '—' : `${G.num(p.aging_medio, 0)} dias`, '', 'bi-calendar-x')].join('')}</div>
      <div class="aud-duas">${card('Ações por setor e estação', `<div class="overflow-x-auto"><table class="table table-sm"><thead><tr><th>Setor · Estação</th><th>Abertas</th><th>Atrasadas</th><th>Concluídas</th><th>% conclusão</th></tr></thead><tbody>
        ${p.por_local.map((g) => `<tr><td>${esc(g.local)}</td><td>${g.abertas}</td><td>${g.atrasadas}</td><td>${g.concluidas}</td><td>${G.pct(g.total ? g.concluidas / g.total : null, 0)}</td></tr>`).join('') || '<tr><td colspan="5" class="opacity-60">Sem ações.</td></tr>'}</tbody></table></div>`)}
        ${card('Aging das ações abertas', G.barras(p.aging.map((f) => ({ rotulo: f.rotulo, valor: f.valor, cor: f.critico ? G.NOK : f.atencao ? '#e0a100' : G.OK })), { fmt: (v) => G.num(v, 0) }))}</div>`;
  }

  const TELAS = { resultados, tendencias, pareto, pontos, pecas, plano };

  function desenhar() {
    el.abas.querySelectorAll('[data-aba]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.aba === state.aba)));
    el.corpo.innerHTML = TELAS[state.aba](state.dados);
    el.corpo.querySelectorAll('[data-dim]').forEach((b) => b.addEventListener('click', () => { state.dim = b.dataset.dim; desenhar(); }));
    el.corpo.querySelectorAll('[data-med]').forEach((b) => b.addEventListener('click', () => { state.med = b.dataset.med; desenhar(); }));
    el.corpo.querySelectorAll('[data-proc]').forEach((b) => b.addEventListener('click', () => { state.proc = b.dataset.proc; desenhar(); }));
    if (state.aba === 'pecas') carro3d(state.dados);
  }

  async function carregar() {
    const p = new URLSearchParams();
    filtros.forEach((f) => { if (f.value) p.set(f.dataset.f, f.value); });
    try {
      state.dados = await api(`${root.dataset.api}?${p}`);
      const marca = root.querySelector('[data-f="marca"]'), modelo = root.querySelector('[data-f="modelo"]');
      if (marca.options.length <= 1) marca.insertAdjacentHTML('beforeend', state.dados.filtros.marcas.map((m) => `<option>${esc(m)}</option>`).join(''));
      const atual = modelo.value;
      modelo.innerHTML = '<option value="">Todos</option>' + state.dados.filtros.modelos.filter((m) => !marca.value || m.marca === marca.value).map((m) => `<option value="${esc(m.codigo)}">${esc(m.codigo)} · ${esc(m.nome_comercial)}</option>`).join('');
      modelo.value = [...modelo.options].some((o) => o.value === atual) ? atual : '';
      desenhar();
    } catch (err) { toast('error', err.message); }
  }

  el.abas.addEventListener('click', (ev) => { const b = ev.target.closest('[data-aba]'); if (b && state.dados) { state.aba = b.dataset.aba; desenhar(); } });
  filtros.forEach((f) => f.addEventListener('change', () => { if (f.dataset.f === 'marca') root.querySelector('[data-f="modelo"]').value = ''; carregar(); }));
  carregar();
  window.AUD.iniciarIdioma(root);
}());
