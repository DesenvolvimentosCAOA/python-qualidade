(function () {
  'use strict';
  const root = document.getElementById('aud-testes');
  if (!root) return;
  const { esc, toast, fmtDateTime, api } = window.AUD;
  const PROCESSOS = JSON.parse(document.getElementById('aud-processos').textContent);
  const el = { abas: root.querySelector('[data-abas]'), corpo: root.querySelector('[data-corpo]'), titulo: root.querySelector('[data-titulo]') };
  const state = { aba: PROCESSOS[0].codigo, resumo: null, estrutura: null, historico: null, fechada: false };
  const pct = (v) => (v == null ? 'sem dado' : `${(v * 100).toFixed(1).replace('.', ',')}%`);
  const faixa = (l) => (!l ? 'sem limite' : [l.minimo != null ? `mín ${l.minimo}` : '', l.maximo != null ? `máx ${l.maximo}` : ''].filter(Boolean).join(' · ') + (l.provisorio ? ' (exemplo)' : ''));
  const veredito = (l, v) => (v == null || !l ? '' : ((l.minimo != null && v < l.minimo) || (l.maximo != null && v > l.maximo) ? 'nok' : 'ok'));
  const get = (url, extra = '') => api(url + extra);

  function abas() {
    const n = state.resumo ? state.resumo.sessoes : {};
    el.abas.innerHTML = PROCESSOS.map((p) => `<button type="button" role="tab" data-aba="${esc(p.codigo)}" aria-selected="${state.aba === p.codigo}">${esc(p.nome)}<span class="aud-n">${n[p.codigo] || 0}</span></button>`).join('')
      + `<button type="button" role="tab" data-aba="NAKED" aria-selected="${state.aba === 'NAKED'}">Naked test<span class="aud-n">${state.resumo ? state.resumo.naked : 0}</span></button>`;
  }

  // ---------------------------------------------------------------- medições
  async function mostrarProcesso() {
    const q = `?processo=${encodeURIComponent(state.aba)}`;
    const [est, his] = await Promise.all([get(root.dataset.estruturaUrl, q), get(root.dataset.historicoUrl, q)]);
    state.estrutura = est; state.historico = his;
    const sessoes = his.sessoes;
    const podeNovo = !his.fechada || !sessoes.length;
    const provisorio = est.campos.some((c) => c.limite && c.limite.provisorio);
    el.corpo.innerHTML = `<div><b>${esc(est.nome)}</b> <span class="opacity-70 text-sm">— ${esc(est.desc)}${est.meta != null ? ` · meta ${pct(est.meta)}` : ''}</span></div>
      ${provisorio ? '<div class="alert alert-warning text-sm">Parte dos limites é exemplo provisório. Substitua pela especificação oficial.</div>' : ''}
      ${podeNovo ? formulario(est) : '<div class="alert alert-info text-sm">Auditoria fechada: somente consulta.</div>'}
      <h3 class="m-0 text-base font-bold">Histórico (${sessoes.length})</h3>${sessoes.map(htmlSessao).join('') || '<p class="aud-vazio">Nenhum lançamento neste teste.</p>'}`;
    if (podeNovo) ligarFormulario(est);
  }

  function formulario(est) {
    const porItem = new Map();
    est.campos.forEach((c, i) => { const k = c.item ?? ''; if (!porItem.has(k)) porItem.set(k, []); porItem.get(k).push({ ...c, i }); });
    const nomeCar = (id) => (est.caracteristicas.find((x) => x.id === id) || {}).nome;
    const cartoes = [...porItem.entries()].map(([cod, campos]) => {
      const ponto = est.pontos.find((p) => (p.codigo ?? '') === cod) || {};
      return `<div class="aud-med-ponto" data-ponto="${esc(cod)}"><b>${esc(cod ? `${cod}` : est.nome)}</b> <span class="text-xs opacity-70">${esc(cod && ponto.nome !== cod ? ponto.nome : '')}${ponto.orientacao ? ' · ' + ponto.orientacao : ''}</span>
        <div class="aud-med-campos">${campos.map((c) => `<label title="${esc(faixa(c.limite))}"><span>${esc(nomeCar(c.caracteristica_id) || '')}${c.lado ? ' ' + esc(c.lado) : ''}</span>
          <input class="input input-bordered input-xs" type="number" step="any" inputmode="decimal" data-i="${c.i}" placeholder="${esc(faixa(c.limite))}"></label>`).join('')}</div></div>`;
    }).join('');
    return `<form data-form autocomplete="off"><div class="flex flex-wrap items-center gap-3 mb-2"><b data-prog>0 de ${est.campos.length}</b> <span class="text-sm" data-aprov></span>
      <label class="label cursor-pointer gap-2"><input type="checkbox" class="checkbox checkbox-sm" data-remedicao><span class="label-text">Remedição</span></label></div>
      <div class="aud-med-grade">${cartoes}</div>
      <div class="mt-3"><button type="submit" class="btn btn-primary btn-sm" data-salvar>Salvar lançamento</button>
      <span class="text-xs opacity-70 ml-2">Os valores fora do limite ficam marcados e o resultado é gravado com o limite vigente.</span></div></form>`;
  }

  function ligarFormulario(est) {
    const form = el.corpo.querySelector('[data-form]');
    const inputs = [...form.querySelectorAll('input[data-i]')];
    const atualizar = () => {
      let preenchidos = 0, ok = 0, nok = 0;
      inputs.forEach((inp) => {
        const campo = est.campos[Number(inp.dataset.i)], v = inp.value === '' ? null : Number(inp.value), r = veredito(campo.limite, v);
        inp.classList.toggle('ok', r === 'ok'); inp.classList.toggle('nok', r === 'nok');
        if (v != null) { preenchidos += 1; if (r === 'ok') ok += 1; if (r === 'nok') nok += 1; }
      });
      form.querySelectorAll('[data-ponto]').forEach((c) => {
        const rs = [...c.querySelectorAll('input.nok, input.ok')];
        c.classList.toggle('nok', rs.some((i) => i.classList.contains('nok'))); c.classList.toggle('ok', rs.length > 0 && !c.classList.contains('nok'));
      });
      form.querySelector('[data-prog]').textContent = `${preenchidos} de ${est.campos.length}`;
      form.querySelector('[data-aprov]').textContent = ok + nok ? `Dentro do limite: ${pct(ok / (ok + nok))}` : '';
    };
    form.addEventListener('input', atualizar);
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      const valores = inputs.filter((i) => i.value !== '').map((i) => { const c = est.campos[Number(i.dataset.i)]; return { caracteristica_id: c.caracteristica_id, item: c.item, lado: c.lado, valor: Number(i.value) }; });
      if (!valores.length) { toast('warning', 'Preencha ao menos um valor.'); return; }
      const botao = form.querySelector('[data-salvar]'); botao.disabled = true;
      try {
        await api(root.dataset.gravarUrl, { method: 'POST', body: JSON.stringify({ processo: state.aba, valores, remedicao: form.querySelector('[data-remedicao]').checked }) });
        toast('success', 'Lançamento salvo.');
        state.resumo = await get(root.dataset.resumoUrl); abas(); await mostrarProcesso();
      } catch (err) { toast('error', err.message); botao.disabled = false; }
    });
  }

  function htmlSessao(s) {
    const nok = s.medicoes.filter((m) => m.resultado === 'NOK').length;
    return `<details class="aud-sessao"><summary><b>${fmtDateTime(s.data_medicao)}</b>${s.remedicao ? ' · remedição' : ''} · ${s.medicoes.length} valores · aprovação ${pct(s.aprovacao)}${nok ? ` · <span class="text-error">${nok} fora do limite</span>` : ''}</summary>
      <table class="table table-xs"><thead><tr><th>Ponto</th><th>Lado</th><th>Característica</th><th>Valor</th><th>Limite</th><th>Resultado</th></tr></thead><tbody>
      ${s.medicoes.map((m) => `<tr><td>${esc(m.item || '—')}</td><td>${esc(m.lado || '')}</td><td>${esc(m.caracteristica)}</td><td>${m.valor}${m.unidade ? ' ' + esc(m.unidade) : ''}</td>
        <td>${m.minimo != null ? m.minimo : '—'} … ${m.maximo != null ? m.maximo : '—'}</td><td><span class="badge badge-sm ${m.resultado === 'OK' ? 'badge-success' : m.resultado === 'NOK' ? 'badge-error' : 'badge-ghost'}">${esc(m.resultado)}</span></td></tr>`).join('')}</tbody></table></details>`;
  }

  // ---------------------------------------------------------------- naked test
  async function mostrarNaked() {
    const d = await get(root.dataset.nakedUrl);
    el.corpo.innerHTML = `<div><b>Naked test</b> <span class="opacity-70 text-sm">— problemas encontrados e criticidade</span></div>
      ${!d.fechada || !d.items.length ? `<form class="grid gap-2 sm:grid-cols-[1fr_200px_auto] items-end" data-naked>
        <label class="form-control"><span class="label-text text-xs">Problema</span><input class="input input-bordered input-sm" name="problema" maxlength="600" required></label>
        <label class="form-control"><span class="label-text text-xs">Criticidade</span><select class="select select-bordered select-sm" name="criticidade" required>${d.criticidades.map((c) => `<option>${esc(c)}</option>`).join('')}</select></label>
        <button class="btn btn-primary btn-sm" type="submit">Registrar</button></form>` : '<div class="alert alert-info text-sm">Auditoria fechada: somente consulta.</div>'}
      <div class="grid gap-2">${d.items.map((n) => `<div class="aud-sessao flex justify-between gap-3"><span><span data-livre>${esc(n.problema)}</span><div class="text-xs opacity-60">${window.AUD.fmtDate(n.data)}</div></span>
        <span class="badge ${n.criticidade === 'NO ISSUES' ? 'badge-success' : n.criticidade === 'ALTA' ? 'badge-error' : 'badge-warning'}">${esc(n.criticidade)}</span></div>`).join('') || '<p class="aud-vazio">Sem registro.</p>'}</div>`;
    const form = el.corpo.querySelector('[data-naked]');
    if (form) form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      try {
        await api(root.dataset.nakedUrl, { method: 'POST', body: JSON.stringify(Object.fromEntries(new FormData(form).entries())) });
        toast('success', 'Registro salvo.');
        state.resumo = await get(root.dataset.resumoUrl); abas(); await mostrarNaked();
      } catch (err) { toast('error', err.message); }
    });
  }

  async function mostrar() {
    abas();
    el.corpo.innerHTML = '<p class="aud-vazio">Carregando…</p>';
    try { await (state.aba === 'NAKED' ? mostrarNaked() : mostrarProcesso()); } catch (err) { el.corpo.innerHTML = ''; toast('error', err.message); }
  }

  el.abas.addEventListener('click', (ev) => { const b = ev.target.closest('[data-aba]'); if (b) { state.aba = b.dataset.aba; mostrar(); } });
  Promise.all([get(root.dataset.veiculoApi), get(root.dataset.resumoUrl)]).then(([v, r]) => {
    el.titulo.textContent = `Testes técnicos · ${v.auditoria.barcode} · ${v.auditoria.modelo_codigo} · cor ${v.auditoria.cor_codigo || '-'}`;
    state.resumo = r; mostrar();
  }).catch((err) => toast('error', err.message));
  window.AUD.iniciarIdioma(root);
}());
