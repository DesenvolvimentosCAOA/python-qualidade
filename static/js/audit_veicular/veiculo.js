(function () {
  'use strict';
  const root = document.getElementById('aud-veiculo');
  if (!root) return;
  const { esc, toast, fmtDate, api, kpi, paraWebp } = window.AUD;
  const q = (s) => root.querySelector(s);
  const el = {
    titulo: q('[data-titulo]'), kpis: q('[data-kpis]'), resumo: q('[data-resumo]'), defeitos: q('[data-defeitos]'),
    novo: q('[data-novo]'), fechar: q('[data-fechar-aud]'), reabrir: q('[data-reabrir]'),
    dialog: q('[data-dialog]'), form: q('[data-form]'), salvar: q('[data-salvar]'),
  };
  const state = { aud: null, defeitos: [], cad: null, carro: null, ponto: null };
  const COR_CLASSE = { 'APARÊNCIA': '#b3261e', FUNCIONAL: '#c25e00' };
  const comId = (url, id) => url.replace('/0/', `/${id}/`);
  const arquivoUrl = (c) => root.dataset.arquivoUrl + c;

  function render() {
    const a = state.aud;
    el.titulo.textContent = `${a.barcode} · ${a.nome_comercial}`;
    const aberta = a.status === 'ABERTA';
    el.novo.hidden = !aberta; el.fechar.hidden = !aberta; el.reabrir.hidden = aberta;
    const nota = a.nota;
    el.kpis.innerHTML = [
      kpi('Pontos de demérito', `${a.score} / ${a.meta_score}`, a.score > a.meta_score ? 'error' : 'primary', 'bi-speedometer2'),
      kpi('Nota', nota, nota >= 100 ? 'success' : (nota >= 80 ? 'warning' : 'error'), 'bi-award'),
      kpi('Defeitos', a.qtd_defeitos, '', 'bi-exclamation-triangle'),
      kpi('Situação', aberta ? 'Aberta' : 'Fechada', aberta ? 'warning' : 'success', aberta ? 'bi-unlock' : 'bi-lock'),
    ].join('');
    el.resumo.innerHTML = `<span><b>${esc(a.numero)}</b></span><span>${esc(a.nome_comercial)} (${esc(a.modelo_codigo)}) · cor ${esc(a.cor_codigo || '-')}</span>
      <span>Fase ${esc(a.fase)}</span><span>VIN ${esc(a.vin || 'não informado')}</span><span>Auditoria de ${fmtDate(a.data_auditoria)}</span>
      ${aberta && a.fecha_em ? `<span>Fecha sozinha em ${fmtDate(a.fecha_em)} às 16h</span>` : ''}${a.reaberta ? '<span>Reaberta (não cria ações novas)</span>' : ''}`;
    const limiar = (state.cad && state.cad.limiar_acao) || 30;
    el.defeitos.innerHTML = state.defeitos.map((d) => `<article class="aud-defeito">
      <a href="${arquivoUrl(d.foto_caminho || '')}" target="_blank" rel="noopener">${d.foto_caminho ? `<img src="${arquivoUrl(d.foto_caminho)}" alt="Foto do defeito ${d.id}" loading="lazy">` : ''}</a>
      <div><div class="font-semibold">${esc(d.peca_nome)}: <span data-livre>${esc(d.descricao)}</span></div>
        <div class="text-xs opacity-70">${esc(d.classe || '')} · ${esc(d.departamento_codigo)} · ${d.turno ? esc(d.turno) + ' turno · ' : ''}${fmtDate(d.criado_em)}${d.responsavel_nome ? ' · setor: ' + esc(d.responsavel_nome) : ''}${d.qualidade_nome ? ' · Qualidade: ' + esc(d.qualidade_nome) : ''}${d.nota ? ' · <span data-livre>' + esc(d.nota) + '</span>' : ''}</div>
        ${d.acao ? `<div class="text-xs mt-1"><a href="${root.dataset.acoesUrl}">Ação #${d.acao.id}</a> · ${esc(d.acao.status)} · ${esc([d.acao.setor, d.acao.estacao].filter(Boolean).join(' · '))}${d.acao.atrasada ? ' · <span class="text-error">atrasada</span>' : ''}</div>` : ''}</div>
      <div class="text-right"><span class="aud-score ${d.score >= limiar ? 'text-error' : ''}">${d.score} pts</span>
        ${aberta ? `<div><button type="button" class="btn btn-ghost btn-xs" data-editar="${d.id}" title="Editar defeito" aria-label="Editar defeito ${d.id}"><i class="bi bi-pencil"></i></button><button type="button" class="btn btn-ghost btn-xs" data-desativar="${d.id}" aria-label="Remover defeito ${d.id}"><i class="bi bi-trash3"></i></button></div>` : ''}</div>
    </article>`).join('') || '<p class="aud-vazio">Nenhum defeito lançado.</p>';
  }

  async function load() {
    try {
      const [d, cad] = await Promise.all([api(root.dataset.api), state.cad || api(root.dataset.cadastrosUrl)]);
      state.aud = d.auditoria; state.defeitos = d.defeitos; state.cad = cad; state.rascunhos = d.rascunhos || [];
      render(); renderRascunhos(); prepararVoz();
      if (!state.carro && !state.carroTentado) iniciar3d(); else pinos();
    } catch (err) { toast('error', err.message); }
  }

  // ---------------------------------------------------------------- carro 3D
  const nomePeca = (c) => ((state.cad.pecas.find((p) => p.codigo === c) || {}).nome) || c;
  const htmlBalao = (d, i) => `<div class="cab"><span class="num" style="background:${COR_CLASSE[d.classe] || '#5b6778'}">${i + 1}</span><span>${esc(nomePeca(d.peca_codigo || d.peca))} · ${d.score} pts</span></div>
    ${d.foto_caminho ? `<img src="${arquivoUrl(d.foto_caminho)}" alt="Foto do defeito ${i + 1}">` : '<div class="semfoto">Sem foto</div>'}`;
  // Detalhe do defeito (toque no pino do carro ou no defeito da lista): foto, peça, tipo, pontuação, turno, responsáveis e ação
  function detalheDefeito(i) {
    const d = state.defeitos[i];
    const tipo = (state.cad.tipos.find((t) => t.id === d.tipo_id) || {}).nome;
    const linhas = [['Peça', nomePeca(d.peca_codigo || d.peca)], ['Classe', d.classe], ['Tipo', tipo], ['Pontuação', `${d.score} pts`],
      ['Departamento', d.departamento_codigo], ['Turno', d.turno], ['Responsável do setor', d.responsavel_nome], ['Responsável da Qualidade', d.qualidade_nome],
      ['Lançado em', fmtDate(d.criado_em)], ['Posição', d.posicao]].filter(([, v]) => v);
    q('[data-detalhe-corpo]').innerHTML = `<h3 class="m-0 mb-2 text-lg font-bold"><span class="aud-num" style="background:${COR_CLASSE[d.classe] || '#5b6778'}">${i + 1}</span> <span data-livre>${esc(d.descricao)}</span></h3>
      ${d.foto_caminho ? `<a href="${arquivoUrl(d.foto_caminho)}" target="_blank" rel="noopener"><img class="aud-detalhe-foto" src="${arquivoUrl(d.foto_caminho)}" alt="Foto do defeito ${i + 1}"></a>` : '<p class="aud-vazio">Sem foto.</p>'}
      <dl class="aud-detalhe-lista">${linhas.map(([r, v]) => `<dt>${esc(r)}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
      ${d.nota ? `<p class="text-sm"><b>Observação:</b> <span data-livre>${esc(d.nota)}</span></p>` : ''}
      ${d.acao ? `<p class="text-sm"><a class="link link-primary" href="${root.dataset.acoesUrl}">Ação #${d.acao.id}</a> · ${esc(d.acao.status)} · ${esc([d.acao.setor, d.acao.estacao].filter(Boolean).join(' · '))}${d.acao.responsavel ? ' · ' + esc(d.acao.responsavel) : ''}</p>` : ''}`;
    q('[data-detalhe]').showModal();
  }
  q('[data-detalhe-fechar]').addEventListener('click', () => q('[data-detalhe]').close());

  function pinos() {
    if (!state.carro) return;
    state.carro.definirPinos(state.defeitos.map((d, i) => ({ id: d.id, n: i + 1, x: d.ponto_x, y: d.ponto_y, z: d.ponto_z, peca: d.peca_codigo, cor: COR_CLASSE[d.classe] || '#5b6778' })));
  }
  function passo(texto, comCancelar) {
    const no = q('[data-passo]');
    no.hidden = !texto;
    no.innerHTML = texto ? `<span>${texto}</span>${comCancelar ? '<button type="button" class="btn btn-xs" data-cancelar-3d>Cancelar</button>' : ''}` : '';
  }
  function fimMarcacao(manterRascunho) { if (!manterRascunho) state.rascunho = null; state.remarcar = null; state.ponto = null; if (state.carro) { state.carro.marcarNovo(null); state.carro.modoPeca(); } passo(''); }
  async function iniciar3d() {
    state.carroTentado = true;
    try {
      const mod = await import(root.dataset.carro3d);
      const caixa = q('#aud-carro3d');
      caixa.innerHTML = '';
      const dica = q('[data-dica]');
      state.carro = mod.criarCarro(caixa, {
        cor: state.aud.cor_codigo, modelo: state.aud.modelo_codigo,
        aoEscolherPeca: (codigo) => {
          if (state.aud.status !== 'ABERTA' || !state.cad.pecas.some((p) => p.codigo === codigo)) return;
          state.peca = codigo; state.carro.modoPonto(codigo);
          passo(`Peça ${esc(nomePeca(codigo))}: toque no carro onde está o defeito.`, true);
        },
        aoMarcarPonto: (pt) => { state.ponto = pt; state.carro.marcarNovo(pt); abrirForm({ peca: state.peca, ponto: pt }, state.remarcar || undefined); },
        aoErrarPonto: () => toast('warning', 'Toque dentro da peça destacada, ou cancele para escolher outra.'),
        aoTocarPino: (p) => { const i = p ? state.defeitos.findIndex((d) => d.id === p.id) : -1; if (i >= 0) detalheDefeito(i); },
        aoPassarPino: (p) => {
          const i = p ? state.defeitos.findIndex((d) => d.id === p.id) : -1;
          if (i < 0 || state.defeitos[i].ponto_x == null) { state.carro.balao('hover', null); return; }
          state.carro.balao('hover', state.defeitos[i].id, htmlBalao(state.defeitos[i], i), COR_CLASSE[state.defeitos[i].classe]);
        },
        aoPassar: (nome) => { dica.hidden = !nome; dica.textContent = nome ? (state.cad.pecas.find((p) => p.codigo === nome) || {}).nome || nome : ''; },
        aoCarregar: (api) => { ligarPortas(api); pinos(); },
        aoMudarPortas: (e) => mostrarPortas(e),
      });
    } catch (err) {
      console.error(err);
      q('#aud-carro3d').innerHTML = '<p class="aud-vazio">Não foi possível carregar o carro 3D neste aparelho. Use a lista de peças no formulário.</p>';
    }
  }
  function ligarPortas(api) {
    const e = api.estadoPortas();
    q('[data-portas]').hidden = !e.temPortas; q('[data-tampa]').hidden = !e.temTampa; q('[data-capo]').hidden = !e.temCapo;
    q('[data-portas]').onclick = () => api.abrirPortas(); q('[data-tampa]').onclick = () => api.abrirTampa(); q('[data-capo]').onclick = () => api.abrirCapo();
  }
  function mostrarPortas(e) {
    q('[data-portas]').textContent = e.portas ? 'Fechar portas' : 'Abrir portas';
    q('[data-tampa]').textContent = e.tampa ? 'Fechar porta-malas' : 'Abrir porta-malas';
    q('[data-capo]').textContent = e.capo ? 'Fechar capô' : 'Abrir capô';
  }
  root.querySelectorAll('[data-vista]').forEach((b) => b.addEventListener('click', () => state.carro && state.carro.vista(b.dataset.vista)));
  q('[data-passo]').addEventListener('click', (ev) => { if (ev.target.closest('[data-cancelar-3d]')) fimMarcacao(); });

  // Responsáveis dependem do departamento e do turno escolhidos no lançamento: o do setor é obrigatório (se o grupo tem usuários), o da Qualidade não.
  const opcao = (m) => `<option value="${esc(m.matricula)}">${esc(m.nome)}${m.cargo ? ' · ' + esc(m.cargo) : ''}${m.turno ? ' · ' + esc(m.turno) : ''}</option>`;
  async function carregarResponsaveis(salvo) {
    const dep = el.form.elements.departamento_codigo.value, turno = el.form.elements.turno.value;
    const setor = q('[data-resp-setor]'), qual = q('[data-resp-qualidade]'), dica = q('[data-resp-dica]');
    setor.disabled = qual.disabled = true;
    setor.required = false;
    setor.innerHTML = qual.innerHTML = '';
    if (!dep || !turno) { dica.textContent = '(escolha o departamento e o turno)'; return; }
    try {
      const r = await api(`${root.dataset.responsaveisUrl}?departamento=${encodeURIComponent(dep)}&turno=${encodeURIComponent(turno)}`);
      setor.innerHTML = (r.setor.length ? '<option value="">Selecione…</option>' : '<option value="">Nenhum usuário no setor/estação deste departamento</option>') + r.setor.map(opcao).join('');
      qual.innerHTML = '<option value="">— sem responsável da Qualidade —</option>' + r.qualidade.map(opcao).join('');
      setor.disabled = !r.setor.length; qual.disabled = false;
      setor.required = r.setor.length > 0;
      dica.textContent = r.setor.length ? '' : '(opcional: ninguém cadastrado)';
      if (r.sugerido) setor.value = r.sugerido.matricula;
      if (salvo) {                          // edição: volta quem estava gravado, se ainda estiver na lista
        const marcar = (sel, v) => { if (v && Array.from(sel.options).some((o) => o.value === String(v))) sel.value = v; };
        marcar(setor, salvo.responsavel_matricula); marcar(qual, salvo.qualidade_matricula);
      }
    } catch (err) { toast('error', err.message); }
  }
  q('[data-deps]').addEventListener('change', () => carregarResponsaveis());
  q('[data-turno]').addEventListener('change', () => { state.turno = q('[data-turno]').value; carregarResponsaveis(); });   // o auditor lança vários defeitos no mesmo turno

  function abrirForm(pre, editando) {
    const cad = state.cad;
    el.form.reset();
    ['x', 'y', 'z'].forEach((k) => { el.form.elements[`ponto_${k}`].value = ''; });   // campo oculto não é limpo pelo reset
    state.editando = editando ? editando.id : null;
    state.pontoOrig = editando ? { peca: editando.peca_codigo, x: editando.ponto_x, y: editando.ponto_y, z: editando.ponto_z } : null;
    q('[data-ponto-dica]').hidden = true;
    q('[data-form-titulo]').textContent = editando ? 'Editar defeito' : 'Novo defeito';
    el.salvar.textContent = editando ? 'Salvar alterações' : 'Salvar defeito';
    q('[data-foto]').required = !editando;
    q('[data-foto-dica]').textContent = editando ? '(sem arquivo, mantém a atual)' : '';
    q('[data-dica-form]').textContent = `Todo defeito exige foto. Defeitos de ${cad.limiar_acao} pontos ou mais viram ação no plano quando a auditoria é fechada.`;
    const seguro = pre && pre.peca && pre.ponto;
    q('[data-pecas]').innerHTML = '<option value="">Selecione…</option>' + cad.pecas.map((p) => `<option value="${esc(p.codigo)}">${esc(p.zona + '.' + p.seq + ' · ' + p.nome)}</option>`).join('');
    q('[data-tipos]').innerHTML = '<option value="">Selecione…</option>' + ['APARÊNCIA', 'FUNCIONAL'].map((c) =>
      `<optgroup label="${c}">${cad.tipos.filter((t) => t.classe === c).map((t) => `<option value="${t.id}">${esc(t.nome)}</option>`).join('')}</optgroup>`).join('');
    q('[data-deps]').innerHTML = '<option value="">Selecione…</option>' + cad.departamentos.map((d) => `<option value="${esc(d.codigo)}">${esc(d.codigo + ' · ' + d.nome)}</option>`).join('');
    q('[data-escala]').innerHTML = cad.escala_score.map((s, i) => `<label><input type="radio" name="score" value="${s}" ${i === 0 ? 'required' : ''}>${s}</label>`).join('');
    if (seguro) {
      q('[data-pecas]').value = pre.peca;
      ['x', 'y', 'z'].forEach((k) => { el.form.elements[`ponto_${k}`].value = pre.ponto[k]; });
    }
    q('[data-trocar-peca]').hidden = !(seguro || (editando && state.carro && state.aud.status === 'ABERTA'));
    q('[data-trocar-peca]').textContent = editando ? 'trocar peça / marcar ponto no carro' : 'trocar peça no carro';
    if (state.turno) el.form.elements.turno.value = state.turno;
    if (editando) {
      const f = el.form.elements, tipo = cad.tipos.find((t) => t.id === editando.tipo_id);
      // peça ou tipo desativado no cadastro não aparece na lista: o campo fica em "Selecione…"
      [['peca_codigo', seguro ? pre.peca : editando.peca_codigo], ['tipo_id', editando.tipo_id], ['departamento_codigo', editando.departamento_codigo], ['turno', editando.turno]]
        .forEach(([n, v]) => { if (Array.from(f[n].options).some((o) => o.value === String(v))) f[n].value = v; });
      const nota = el.form.querySelector(`input[name="score"][value="${editando.score}"]`);
      if (nota) nota.checked = true;
      f.descricao.value = tipo && tipo.nome === editando.descricao ? '' : editando.descricao;
      f.nota.value = editando.nota || '';
    }
    carregarResponsaveis(editando);
    const rc = !editando && state.rascunho && state.rascunhos.find((r) => r.id === state.rascunho);
    el.form.elements.rascunho_id.value = rc ? rc.id : '';
    if (rc) { if (rc.tipo_id) q('[data-tipos]').value = rc.tipo_id; el.form.elements.descricao.value = rc.texto; if (!seguro && rc.peca_codigo) q('[data-pecas]').value = rc.peca_codigo; }
    el.dialog.showModal();
  }

  // "Novo defeito": com o carro 3D, escolhe a peça e marca o ponto no carro; sem ele, abre o formulário direto
  el.novo.addEventListener('click', () => {
    if (state.carro) { state.carro.modoPeca(); passo('Toque na peça do carro onde está o defeito (ou use o formulário abaixo).', true); q('[data-passo]').insertAdjacentHTML('beforeend', '<button type="button" class="btn btn-xs btn-outline" data-sem-3d>Sem marcar no carro</button>'); }
    else abrirForm();
  });
  // peça escolhida na lista: o ponto vai para a peça nova (centro dela no carro), sem precisar tocar no carro; voltar à peça original devolve o ponto original
  q('[data-pecas]').addEventListener('change', () => {
    const f = el.form.elements, peca = f.peca_codigo.value, dica = q('[data-ponto-dica]');
    const orig = state.pontoOrig;
    const pt = orig && peca === orig.peca ? (orig.x == null ? null : { x: orig.x, y: orig.y, z: orig.z }) : (peca && state.carro && state.carro.pontoPadrao ? state.carro.pontoPadrao(peca) : null);
    ['x', 'y', 'z'].forEach((k) => { f[`ponto_${k}`].value = pt ? pt[k] : ''; });
    dica.hidden = !(pt && !(orig && peca === orig.peca));
  });
  q('[data-passo]').addEventListener('click', (ev) => { if (ev.target.closest('[data-sem-3d]')) { passo(''); abrirForm(); } });
  q('[data-trocar-peca]').addEventListener('click', () => {
    const d = state.editando ? state.defeitos.find((x) => x.id === state.editando) : null;     // edição: o formulário reabre com o ponto novo
    state.trocando = true; el.dialog.close(); fimMarcacao(true); state.remarcar = d || null;
    passo('Toque na peça do carro onde está o defeito.', true);
  });
  el.dialog.addEventListener('close', () => { if (!state.trocando) state.remarcar = null; state.trocando = false; if (state.carro) { state.carro.marcarNovo(null); state.carro.modoPeca(); } state.peca = null; state.editando = null; passo(''); });
  q('[data-cancelar]').addEventListener('click', () => { state.rascunho = null; });
  q('[data-cancelar]').addEventListener('click', () => el.dialog.close());
  el.form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    el.salvar.disabled = true;
    try {
      const dados = new FormData(el.form);
      const editando = state.editando, foto = dados.get('foto');
      const antes = editando ? state.defeitos.find((x) => x.id === editando) : null;
      const semPonto = antes && dados.get('peca_codigo') !== antes.peca_codigo && !dados.get('ponto_x');      // trocou a peça: o ponto antigo some
      if (foto && foto.size) dados.set('foto', await paraWebp(foto)); else dados.delete('foto');
      await api(editando ? comId(root.dataset.editarUrl, editando) : comId(root.dataset.defeitoUrl, state.aud.id), { method: 'POST', body: dados });
      toast('success', editando ? 'Defeito atualizado.' : 'Defeito lançado.');
      el.dialog.close();
      state.rascunho = null; state.remarcar = null;
      if (state.carro) state.carro.modoPeca();
      await load();
      if (semPonto && state.carro) {      // pede o ponto novo da peça nova
        state.remarcar = state.defeitos.find((x) => x.id === editando) || null; state.peca = dados.get('peca_codigo'); state.carro.modoPonto(state.peca);
        passo(`Peça ${esc(nomePeca(state.peca))}: toque no carro para marcar o novo ponto.`, true);
      }
    } catch (err) { toast('error', err.message); } finally { el.salvar.disabled = false; }
  });

  el.defeitos.addEventListener('click', async (ev) => {
    const e = ev.target.closest('[data-editar]');
    if (e) { state.rascunho = null; abrirForm(null, state.defeitos.find((d) => String(d.id) === e.dataset.editar)); return; }
    const b = ev.target.closest('[data-desativar]');
    if (!b) {
      const card = ev.target.closest('.aud-defeito');
      if (card && !ev.target.closest('a, button')) detalheDefeito(Array.from(el.defeitos.children).indexOf(card));
      return;
    }
    const ok = typeof window.confirmDialog === 'function' ? await window.confirmDialog('Remover este defeito da auditoria?') : false;
    if (!ok) return;
    try { await api(comId(root.dataset.desativarUrl, b.dataset.desativar), { method: 'POST', body: '{}' }); toast('success', 'Defeito removido.'); load(); }
    catch (err) { toast('error', err.message); }
  });

  el.fechar.addEventListener('click', async () => {
    const ok = typeof window.confirmDialog === 'function'
      ? await window.confirmDialog('Fechar a auditoria? Os defeitos de pontuação alta viram ações no Plano de Ação.') : false;
    if (!ok) return;
    try {
      const r = await api(comId(root.dataset.fecharUrl, state.aud.id), { method: 'POST', body: '{}' });
      toast('success', r.acoes_criadas ? `Auditoria fechada. ${r.acoes_criadas} ação(ões) aberta(s).` : 'Auditoria fechada.');
      load();
    } catch (err) { toast('error', err.message); }
  });
  el.reabrir.addEventListener('click', async () => {
    try { await api(comId(root.dataset.reabrirUrl, state.aud.id), { method: 'POST', body: '{}' }); toast('success', 'Auditoria reaberta.'); load(); }
    catch (err) { toast('error', err.message); }
  });

  // ---------------------------------------------------------------- defeitos falados (voz)
  const VOZ = window.VOZ;
  async function prepararVoz() {
    const caixa = q('[data-voz]');
    if (state.vozOk === undefined) {
      try { const s = await api(root.dataset.vozStatus); state.vozOk = s.disponivel; state.vozMotivo = s.motivo || ''; }
      catch (err) { state.vozOk = false; state.vozMotivo = `Não consegui consultar a voz: ${err.message}`; }
    }
    caixa.hidden = !(state.aud && state.aud.status === 'ABERTA');          // sempre aparece; sem voz, fica desabilitado e explica o motivo
    const semMic = !navigator.mediaDevices?.getUserMedia;
    q('[data-gravar]').disabled = !state.vozOk || semMic;
    if (!state.vozOk) estadoVoz(state.vozMotivo || 'A voz não está disponível neste computador.');
    else if (semMic) estadoVoz(window.isSecureContext ? 'Este navegador não permite usar o microfone.' : 'O microfone só funciona pelo endereço https.');
  }
  const rotuloGravar = (t) => { q('[data-gravar-rotulo]').textContent = t; };
  const estadoVoz = (t) => { q('[data-voz-estado]').textContent = t; };
  async function aoGravar() {
    const botao = q('[data-gravar]');
    if (state.gravacao) {                                   // parar e transcrever
      const g = state.gravacao; state.gravacao = null; botao.disabled = true; rotuloGravar('Transcrevendo…'); estadoVoz('Transcrevendo neste computador…');
      try {
        const texto = await VOZ.transcrever(await g.parar(), 'pt', root.dataset.vozUrl);
        const itens = VOZ.interpretar(texto, { peca: state.cad.pecas, tipo: state.cad.tipos });
        if (!itens.length) { toast('warning', 'Não entendi nenhum defeito. Fale mais perto do microfone e tente de novo.'); }
        else { await api(comId(root.dataset.rascunhosUrl, state.aud.id), { method: 'POST', body: JSON.stringify({ itens }) }); toast('success', `${itens.length} defeito(s) falado(s) para completar.`); await load(); }
      } catch (err) { toast('error', err.message); }
      botao.disabled = false; rotuloGravar('Gravar defeitos falados'); estadoVoz('Fale a peça e o defeito; diga "próximo defeito" entre um e outro. O áudio é transcrito neste computador e não é guardado.');
      return;
    }
    try {
      state.gravacao = await VOZ.gravar({ aoTempo: (s) => estadoVoz(`Gravando… ${Math.floor(s)} s (toque em Parar quando terminar)`), aoLimite: () => aoGravar() });
      rotuloGravar('Parar e transcrever');
    } catch (err) { toast('error', err.message || 'Não foi possível gravar.'); }
  }
  q('[data-gravar]').addEventListener('click', aoGravar);

  function renderRascunhos() {
    const lista = state.rascunhos.filter((r) => r.status === 'PENDENTE'), expirados = state.rascunhos.filter((r) => r.status === 'EXPIRADO');
    const aberta = state.aud.status === 'ABERTA';
    const tipo = (id) => ((state.cad.tipos.find((t) => t.id === id) || {}).nome) || '';
    q('[data-rascunhos]').innerHTML = (lista.length ? `<div class="aud-rasc-t">Para completar (${lista.length})</div>` + lista.map((r) => state.editandoRascunho === r.id
      ? `<div class="aud-rasc"><textarea class="textarea textarea-bordered w-full" maxlength="600" data-rasc-texto>${esc(r.texto)}</textarea>
          <div class="flex gap-2 mt-1"><button class="btn btn-xs btn-primary" data-rasc-salvar="${r.id}">Salvar texto</button><button class="btn btn-xs" data-rasc-cancelar>Cancelar</button></div></div>`
      : `<div class="aud-rasc"><div class="font-semibold" data-livre>${esc(r.texto)}</div>
          <div class="text-xs opacity-70">${r.peca_codigo ? 'Peça: ' + esc(nomePeca(r.peca_codigo)) : 'Peça não reconhecida'} · ${r.tipo_id ? 'Tipo: ' + esc(tipo(r.tipo_id)) : 'Tipo não reconhecido'}</div>
          <div class="flex flex-wrap gap-2 mt-1"><button class="btn btn-xs btn-primary" data-rasc-completar="${r.id}">Completar no carro</button><button class="btn btn-xs btn-outline" data-rasc-editar="${r.id}">Editar texto</button><button class="btn btn-xs btn-outline" data-rasc-descartar="${r.id}">Descartar</button></div></div>`).join('') : '')
      + (expirados.length ? `<div class="aud-rasc-t opacity-70">Não completados (${expirados.length}): a auditoria foi fechada antes de completar.</div>` + expirados.map((r) => `<div class="aud-rasc opacity-60">${esc(r.texto)}</div>`).join('') : '');
    if (!aberta) q('[data-rascunhos]').querySelectorAll('button').forEach((b) => { b.disabled = true; });
  }
  q('[data-rascunhos]').addEventListener('click', async (ev) => {
    const b = ev.target.closest('button');
    if (!b) return;
    const id = Number(b.dataset.rascCompletar || b.dataset.rascEditar || b.dataset.rascDescartar || b.dataset.rascSalvar || 0);
    try {
      if (b.dataset.rascCompletar) {
        const r = state.rascunhos.find((x) => x.id === id);
        state.rascunho = id; state.peca = null;
        if (state.carro && r.peca_codigo) { state.peca = r.peca_codigo; state.carro.modoPonto(r.peca_codigo); passo(`Peça ${esc(nomePeca(r.peca_codigo))}: toque no carro onde está o defeito.`, true); }
        else if (state.carro) { state.carro.modoPeca(); passo('Toque na peça do carro onde está o defeito.', true); }
        else abrirForm();
      } else if (b.dataset.rascEditar) { state.editandoRascunho = id; renderRascunhos(); }
      else if (b.hasAttribute('data-rasc-cancelar')) { state.editandoRascunho = null; renderRascunhos(); }
      else if (b.dataset.rascSalvar) { await api(comId(root.dataset.rascunhoTextoUrl, id).replace('/0/', `/${id}/`), { method: 'POST', body: JSON.stringify({ texto: q('[data-rasc-texto]').value }) }); state.editandoRascunho = null; await load(); }
      else if (b.dataset.rascDescartar) { await api(root.dataset.rascunhoDescartarUrl.replace('/0/', `/${id}/`), { method: 'POST', body: '{}' }); if (state.rascunho === id) fimMarcacao(); await load(); }
    } catch (err) { toast('error', err.message); }
  });
  load();
  window.AUD.iniciarIdioma(root);
}());
