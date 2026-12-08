(function () {
  'use strict';
  const root = document.getElementById('aud-acoes');
  if (!root) return;
  const { esc, toast, fmtDate, fmtDateTime, api, kpi } = window.AUD;
  const q = (s) => root.querySelector(s);
  const el = { kpis: q('[data-kpis]'), linhas: q('[data-linhas]'), dialog: q('[data-dialog]'), form: q('[data-d-form]'),
    anexos: q('[data-d-anexos]'), historico: q('[data-d-historico]'), foto: q('[data-d-foto]') };
  const filtros = Array.from(root.querySelectorAll('[data-f]'));
  const state = { itens: [], atual: null };
  const url = (base, id) => base.replace('/0', `/${id}`);
  const arquivoUrl = (c) => root.dataset.arquivoUrl + c;
  const SITUACAO = { ABERTA: ['EM ABERTO', 'badge-warning'], 'EM ANDAMENTO': ['EM ANDAMENTO', 'badge-info'], 'CONCLUÍDA': ['CONCLUÍDO', 'badge-success'] };
  const situacao = (a) => (a.atrasada ? ['ATRASADO', 'badge-error'] : SITUACAO[a.status] || [a.status, '']);
  const selo = (a) => `<span class="badge ${situacao(a)[1]}">${esc(situacao(a)[0])}</span>`;

  function params() {
    const p = new URLSearchParams();
    filtros.forEach((f) => { const v = f.type === 'checkbox' ? (f.checked ? '1' : '') : f.value; if (v) p.set(f.dataset.f, v); });
    return p;
  }

  function render(d) {
    const r = d.resumo;
    el.kpis.innerHTML = [kpi('Em aberto', r.ABERTA, r.ABERTA ? 'warning' : '', 'bi-inbox'), kpi('Em andamento', r['EM ANDAMENTO'], 'primary', 'bi-gear'),
      kpi('Concluídas', r['CONCLUÍDA'], 'success', 'bi-check2-circle'), kpi('Atrasadas', r.atrasadas, r.atrasadas ? 'error' : '', 'bi-calendar-x')].join('');
    const setor = q('[data-f="setor"]');
    if (setor.options.length <= 1) setor.insertAdjacentHTML('beforeend', d.setores.map((s) => `<option>${esc(s)}</option>`).join(''));
    el.linhas.innerHTML = d.items.map((a) => `<tr data-abrir="${a.id}">
      <td>${a.id}</td><td><b>${esc(a.barcode)}</b><div class="ust-muted">${esc(a.numero)}</div></td>
      <td>${esc(a.peca_nome)}<div class="ust-muted">${esc(a.defeito_descricao)}</div></td><td>${a.score}</td>
      <td>${esc([a.setor, a.estacao].filter(Boolean).join(' · ') || '—')}</td><td>${esc(a.responsavel || '—')}</td><td>${esc(a.qualidade_nome || '—')}</td>
      <td>${fmtDate(a.prazo)}</td>
      <td>${selo(a)}</td>
      <td><span class="aud-prog"><span style="width:${a.progresso}%"></span></span> ${a.progresso}%</td></tr>`).join('')
      || '<tr><td colspan="10" class="text-center py-6 opacity-60">Nenhuma ação encontrada. As ações nascem ao fechar uma auditoria com defeitos de pontuação alta.</td></tr>';
    state.itens = d.items;
  }

  async function load() {
    try { render(await api(`${root.dataset.api}?${params()}`)); } catch (err) { toast('error', err.message); }
  }

  function mostrarRpn() {
    const v = ['s', 'o', 'd'].map((n) => el.form.elements[n].value);
    q('[data-d-rpn]').value = v.every((x) => x !== '') ? v.reduce((t, x) => t * Number(x), 1) : '';
  }
  ['s', 'o', 'd'].forEach((n) => el.form.elements[n].addEventListener('input', mostrarRpn));

  function abrirDetalhe(a) {
    state.atual = a;
    const concluida = a.status === 'CONCLUÍDA';
    q('[data-d-titulo]').textContent = `Ação #${a.id} · ${a.peca_nome}`;
    q('[data-d-meta]').innerHTML = `${esc(a.barcode)} · ${esc(a.numero)} · <span data-livre>${esc(a.defeito_descricao)}</span> · ${esc([a.setor, a.estacao].filter(Boolean).join(' · '))}${a.setor || a.estacao ? ' · ' : ''}${a.turno ? a.turno + ' turno · ' : ''}${a.score} pts · prazo ${fmtDate(a.prazo)} (fixo, 5 dias)`;
    el.foto.innerHTML = a.foto_caminho ? `<a href="${arquivoUrl(a.foto_caminho)}" target="_blank" rel="noopener"><img src="${arquivoUrl(a.foto_caminho)}" alt="Foto do defeito" class="max-h-48 rounded"></a>` : '';
    const sel = el.form.elements.responsavel_matricula;
    const lista = (a.responsaveis || []).slice();
    if (a.responsavel_matricula && !lista.some((m) => String(m.matricula) === String(a.responsavel_matricula))) lista.unshift({ matricula: a.responsavel_matricula, nome: `${a.responsavel || a.responsavel_matricula} (fora do setor/estação)` });
    sel.innerHTML = '<option value="">— sem responsável —</option>' + lista.map((m) => `<option value="${esc(m.matricula)}">${esc(m.nome)}${m.cargo ? ' · ' + esc(m.cargo) : ''}${m.turno ? ' · ' + esc(m.turno) : ''}</option>`).join('');
    const qsel = el.form.elements.qualidade_matricula;
    const lq = (a.qualidade || []).slice();
    if (a.qualidade_matricula && !lq.some((m) => String(m.matricula) === String(a.qualidade_matricula))) lq.unshift({ matricula: a.qualidade_matricula, nome: `${a.qualidade_nome || a.qualidade_matricula} (fora da lista)` });
    qsel.innerHTML = '<option value="">— sem responsável da Qualidade —</option>' + lq.map((m) => `<option value="${esc(m.matricula)}">${esc(m.nome)}${m.cargo ? ' · ' + esc(m.cargo) : ''}${m.turno ? ' · ' + esc(m.turno) : ''}</option>`).join('');
    ['responsavel_matricula', 'qualidade_matricula', 'contencao', 'descricao', 's', 'o', 'd'].forEach((n) => { el.form.elements[n].value = a[n] ?? ''; });
    mostrarRpn();
    q('[data-d-status]').innerHTML = selo(a);
    const podeDesignar = root.dataset.podeDesignar === '1';
    const atua = a.pode_atuar !== false;         // interagir na página ou ser do setor/estação da ação
    Array.from(el.form.elements).forEach((c) => { if (c.name) c.disabled = concluida || !atua || (!podeDesignar && c.hasAttribute('data-designar')); });
    q('[data-d-salvar]').disabled = concluida || !atua;
    q('[data-d-arquivo]').disabled = concluida || !atua;
    Array.from(q('[data-d-comentar]').elements).forEach((c) => { c.disabled = !atua; });
    q('[data-d-livres]').innerHTML = [['Contenção', a.contencao], ['Ação definitiva', a.descricao]].filter(([, v]) => v).map(([r, v]) => `<span data-livre hidden data-rotulo="${r}">${esc(v)}</span>`).join('');
    el.anexos.innerHTML = a.evidencia_arquivos.map((c) => `<li class="flex items-center gap-2"><a class="link" href="${arquivoUrl(c)}" target="_blank" rel="noopener">${esc(c.split('/').pop())}</a>
      ${concluida || !atua ? '' : `<button type="button" class="btn btn-ghost btn-xs" data-remover="${esc(c)}" aria-label="Remover arquivo">×</button>`}</li>`).join('') || '<li class="opacity-60 text-sm">Nenhum arquivo.</li>';
    el.historico.innerHTML = (a.eventos || []).map((e) => `<li><span class="opacity-60">${fmtDateTime(e.quando)}</span> · <b>${esc(e.tipo)}</b>
      ${e.de || e.para ? esc(`${e.de || ''} → ${e.para || ''}`) : ''} <span data-livre>${esc(e.comentario || '')}</span> <span class="opacity-60">(${esc(e.usuario_nome || 'sistema')})</span></li>`).join('');
    if (!el.dialog.open) el.dialog.showModal();
  }

  async function abrirPorId(id) {
    try { abrirDetalhe((await api(url(root.dataset.acaoUrl, id))).item); } catch (err) { toast('error', err.message); }
  }

  el.linhas.addEventListener('click', (ev) => { const tr = ev.target.closest('[data-abrir]'); if (tr) abrirPorId(tr.dataset.abrir); });
  q('[data-d-fechar]').addEventListener('click', () => el.dialog.close());

  el.form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const a = state.atual;
    const campos = {};
    Array.from(el.form.elements).forEach((c) => {
      if (!c.name) return;
      const novo = c.value === '' ? null : (['s', 'o', 'd'].includes(c.name) ? Number(c.value) : c.value);
      if (String(novo ?? '') !== String(a[c.name] ?? '')) campos[c.name] = novo;
    });
    if (!Object.keys(campos).length) { toast('info', 'Nada mudou.'); return; }
    try {
      const r = await api(url(root.dataset.atualizarUrl, a.id), { method: 'POST', body: JSON.stringify(campos) });
      toast('success', 'Ação atualizada.');
      abrirDetalhe((await api(url(root.dataset.acaoUrl, a.id))).item || r.item);
      load();
    } catch (err) { toast('error', err.message); }
  });

  q('[data-d-comentar]').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const campo = ev.target.elements.comentario;
    try {
      await api(url(root.dataset.comentarUrl, state.atual.id), { method: 'POST', body: JSON.stringify({ comentario: campo.value }) });
      campo.value = '';
      abrirDetalhe((await api(url(root.dataset.acaoUrl, state.atual.id))).item);
    } catch (err) { toast('error', err.message); }
  });

  q('[data-d-arquivo]').addEventListener('change', async (ev) => {
    const arq = ev.target.files[0];
    if (!arq) return;
    const dados = new FormData(); dados.set('arquivo', arq);
    try { abrirDetalhe((await api(url(root.dataset.anexarUrl, state.atual.id), { method: 'POST', body: dados })).item); toast('success', 'Arquivo anexado.'); }
    catch (err) { toast('error', err.message); }
    ev.target.value = '';
  });

  el.anexos.addEventListener('click', async (ev) => {
    const b = ev.target.closest('[data-remover]');
    if (!b) return;
    const ok = typeof window.confirmDialog === 'function' ? await window.confirmDialog('Remover este arquivo da ação?') : false;
    if (!ok) return;
    try { abrirDetalhe((await api(url(root.dataset.removerUrl, state.atual.id), { method: 'POST', body: JSON.stringify({ caminho: b.dataset.remover }) })).item); }
    catch (err) { toast('error', err.message); }
  });

  filtros.forEach((f) => f.addEventListener(f.type === 'text' ? 'input' : 'change', () => { clearTimeout(f._t); f._t = setTimeout(load, f.type === 'text' ? 250 : 0); }));
  q('[data-refresh]').addEventListener('click', load);
  load();
  window.AUD.iniciarIdioma(root);
}());
