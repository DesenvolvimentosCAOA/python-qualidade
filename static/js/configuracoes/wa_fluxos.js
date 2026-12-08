// Configurações › WhatsApp › Fluxos de Resposta: formulário de etapas + fluxograma automático + execuções.
(() => {
  const root = document.getElementById('wa-fluxos');
  if (!root) return;
  const { esc, toast, api, dataHora, telefone, semAcento } = window.QAPPWa;
  const form = root.querySelector('[data-editor]');
  const campoId = form.elements.namedItem('id');
  const caixaEtapas = root.querySelector('[data-etapas]');
  const caixaFluxograma = root.querySelector('[data-fluxograma]');
  const TIPOS = { mensagem: 'Informativa', menu: 'Menu (opções)', pergunta: 'Pergunta (resposta livre)' };
  const STATUS = { em_andamento: ['Em andamento', 'badge-warning'], concluida: ['Concluída', 'badge-success'], expirada: ['Expirada', 'badge-ghost'], interrompida: ['Interrompida', 'badge-ghost'], encerrada: ['Encerrada', 'badge-ghost'] };
  let fluxos = [], eventos = [], contatos = [];
  let tipoGatilho = 'mensagem';
  let destaque = null;
  let ultimoTexto = null;
  let fixos = new Set();

  // ---------- leitura do formulário ----------
  function lerEtapas() {
    return [...caixaEtapas.querySelectorAll('[data-etapa]')].map((el) => {
      const val = (nome) => { const c = el.querySelector(`[name="${nome}"]`); return c ? c.value : ''; };
      return {
        id: val('etapa_id').trim(), tipo: val('tipo') || 'mensagem', mensagem: val('mensagem'), campo: val('campo').trim().toLowerCase(),
        proxima: val('proxima'),
        opcoes: [...el.querySelectorAll('[data-opcao]')].map((op) => ({
          tecla: op.querySelector('[name="tecla"]').value.trim(), rotulo: op.querySelector('[name="rotulo"]').value.trim(),
          proxima: op.querySelector('[name="op_proxima"]').value,
        })).filter((o) => o.tecla),
      };
    });
  }

  function lerFluxo() {
    return {
      id: campoId.value ? Number(campoId.value) : null, nome: form.nome.value, ativo: form.ativo.checked, tipo_gatilho: tipoGatilho,
      gatilhos: form.gatilhos.value, evento: form.evento.value, destino_envolvidos: form.destino_envolvidos.checked,
      destino_matriculas: [...fixos], expira_minutos: Number(form.expira_minutos.value || 0), etapas: lerEtapas(),
    };
  }

  // ---------- etapas ----------
  function selectDestino(nome, atual, ids, proprio) {
    const opcoes = ['<option value="">■ Encerrar</option>', ...ids.filter((id) => id !== proprio).map((id) => `<option value="${esc(id)}" ${id === atual ? 'selected' : ''}>→ ${esc(id)}</option>`)];
    return `<select class="select select-bordered select-xs" name="${nome}" aria-label="Próxima etapa">${opcoes.join('')}</select>`;
  }

  function etapaHtml(e, i, ids) {
    const tipoSel = Object.entries(TIPOS).map(([v, r]) => `<option value="${v}" ${v === e.tipo ? 'selected' : ''}>${r}</option>`).join('');
    let extra = '';
    if (e.tipo === 'menu') {
      extra = `<div class="flex flex-col gap-1">${(e.opcoes || []).map((o) => `<div class="wa-opcao" data-opcao>
          <input class="input input-bordered input-xs" name="tecla" value="${esc(o.tecla)}" maxlength="20" placeholder="Tecla" aria-label="Tecla da opção">
          <input class="input input-bordered input-xs" name="rotulo" value="${esc(o.rotulo)}" maxlength="200" placeholder="Texto da opção" aria-label="Texto da opção">
          ${selectDestino('op_proxima', o.proxima, ids, null)}
          <button type="button" class="btn btn-ghost btn-xs text-error" data-rem-opcao title="Remover opção" aria-label="Remover opção"><i class="bi bi-x-lg" aria-hidden="true"></i></button></div>`).join('')}</div>
        <div class="wa-etapa-campos">
          <button type="button" class="btn btn-ghost btn-xs justify-self-start" data-add-opcao><i class="bi bi-plus" aria-hidden="true"></i> Opção</button>
          <input class="input input-bordered input-xs" name="campo" value="${esc(e.campo)}" maxlength="40" placeholder="gravar escolha em (campo, opcional)" aria-label="Campo onde a escolha é gravada">
        </div>`;
    } else if (e.tipo === 'pergunta') {
      extra = `<div class="wa-etapa-campos">
          <label class="wa-campo"><span>Gravar resposta em (campo)</span><input class="input input-bordered input-xs" name="campo" value="${esc(e.campo)}" maxlength="40" placeholder="ex.: causa_raiz" required></label>
          <label class="wa-campo"><span>Depois da resposta</span>${selectDestino('proxima', e.proxima, ids, null)}</label></div>`;
    } else {
      extra = `<label class="wa-campo"><span>Depois de enviar</span>${selectDestino('proxima', e.proxima, ids, e.id)}</label>`;
    }
    return `<div class="wa-etapa" data-etapa data-id="${esc(e.id)}">
      <div class="wa-etapa-topo">
        <span class="badge badge-sm ${i === 0 ? 'badge-primary' : ''}">${i === 0 ? 'Início' : `Etapa ${i + 1}`}</span>
        <input class="input input-bordered input-xs w-32" name="etapa_id" value="${esc(e.id)}" maxlength="40" placeholder="identificador" aria-label="Identificador da etapa">
        <select class="select select-bordered select-xs" name="tipo" aria-label="Tipo da etapa">${tipoSel}</select>
        <span class="grow"></span>
        <button type="button" class="btn btn-ghost btn-xs text-error" data-rem-etapa title="Remover etapa" aria-label="Remover etapa"><i class="bi bi-trash3" aria-hidden="true"></i></button>
      </div>
      <textarea class="textarea textarea-bordered textarea-sm" name="mensagem" rows="3" maxlength="3000" placeholder="Mensagem enviada nesta etapa. Use {variaveis}." aria-label="Mensagem da etapa">${esc(e.mensagem)}</textarea>
      ${extra}
    </div>`;
  }

  function desenharEtapas(etapas) {
    const ids = etapas.map((e) => e.id).filter(Boolean);
    caixaEtapas.innerHTML = etapas.map((e, i) => etapaHtml(e, i, ids)).join('');
    atualizar();
  }

  function novaEtapaId(etapas) {
    let n = etapas.length + 1;
    while (etapas.some((e) => e.id === `etapa${n}`)) n += 1;
    return etapas.length ? `etapa${n}` : 'inicio';
  }

  // ---------- gatilho, variáveis, destinatários ----------
  function eventoAtual() { return eventos.find((e) => e.chave === form.evento.value); }

  function setGatilho(tipo) {
    tipoGatilho = tipo;
    root.querySelectorAll('[data-gatilho]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.gatilho === tipo)));
    root.querySelectorAll('[data-so]').forEach((el) => { el.hidden = el.dataset.so !== tipo; });
    atualizar();
  }

  function desenharVariaveis() {
    const vars = { nome: 'Nome do destinatário', matricula: 'Matrícula do destinatário' };
    if (tipoGatilho === 'evento' && eventoAtual()) Object.assign(vars, eventoAtual().variaveis);
    lerEtapas().forEach((e) => { if (e.campo) vars[e.campo] = `Resposta da etapa ${e.id}`; });
    root.querySelector('[data-variaveis]').innerHTML = Object.entries(vars).map(([k, d]) => `<button type="button" class="btn btn-xs btn-outline" data-var="${esc(k)}" title="${esc(d)}">{${esc(k)}}</button>`).join('');
    const ev = eventoAtual();
    root.querySelector('[data-evento-descricao]').textContent = ev ? ev.descricao : '';
  }

  function desenharFixos() {
    root.querySelector('[data-fixos]').innerHTML = contatos.length ? contatos.map((c) => `<label data-texto="${esc(semAcento(`${c.nome} ${c.matricula} ${c.setor}`))}">
      <input type="checkbox" class="checkbox checkbox-xs" value="${c.matricula}" ${fixos.has(c.matricula) ? 'checked' : ''}>
      <span class="grow">${esc(c.nome)} <span class="ust-muted">${esc(c.setor)}</span></span><span class="ust-muted">${esc(telefone(c.telefone))}</span></label>`).join('')
      : '<p class="ust-muted p-2 m-0">Nenhum usuário com número cadastrado.</p>';
    root.querySelector('[data-fixos-total]').textContent = String(fixos.size);
  }

  // ---------- fluxograma ----------
  function desenharFluxograma() {
    const f = lerFluxo();
    const ev = eventoAtual();
    const gatilho = f.tipo_gatilho === 'evento'
      ? { titulo: ev ? ev.nome : 'Evento do app', subtitulo: [f.destino_envolvidos ? 'envolvidos' : '', fixos.size ? `${fixos.size} fixo(s)` : ''].filter(Boolean).join(' + ') || 'sem destinatários' }
      : { titulo: 'Mensagem recebida', subtitulo: f.gatilhos || '(sem gatilho: só como fluxo padrão)' };
    window.QAPPWaFluxograma.desenhar(caixaFluxograma, { gatilho, etapas: f.etapas }, destaque, focarEtapa);
  }

  let temporizador = null;
  function atualizar() {
    desenharVariaveis();
    clearTimeout(temporizador);
    temporizador = setTimeout(desenharFluxograma, 120);
  }

  function focarEtapa(id) {
    const el = [...caixaEtapas.querySelectorAll('[data-etapa]')].find((e) => e.querySelector('[name="etapa_id"]').value.trim() === id);
    if (!el) return;
    caixaEtapas.querySelectorAll('.is-foco').forEach((x) => x.classList.remove('is-foco'));
    el.classList.add('is-foco');
    el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    el.querySelector('[name="mensagem"]').focus({ preventScroll: true });
  }

  // ---------- execuções ----------
  function mostrarDestaque(ex) {
    destaque = ex;
    const info = root.querySelector('[data-destaque-info]');
    const limpar = root.querySelector('[data-limpar-destaque]');
    const caixa = root.querySelector('[data-respostas]');
    info.hidden = limpar.hidden = caixa.hidden = !ex;
    if (ex) {
      info.textContent = `${ex.nome || telefone(ex.telefone)} · ${dataHora(ex.iniciado_em)}`;
      caixa.innerHTML = `<p class="text-xs m-0"><b>${esc(ex.referencia || 'Conversa')}</b> · ${esc((STATUS[ex.status] || [ex.status])[0])}</p>` + (ex.respostas.length
        ? `<table class="table table-xs"><thead><tr><th>Etapa</th><th>Campo</th><th>Resposta</th><th>Quando</th></tr></thead><tbody>${ex.respostas.map((r) => `<tr><td>${esc(r.etapa)}</td><td><code>${esc(r.campo)}</code></td><td class="wa-texto">${esc(r.valor)}</td><td class="whitespace-nowrap">${dataHora(r.em)}</td></tr>`).join('')}</tbody></table>`
        : '<p class="ust-muted m-0">Sem respostas.</p>');
    }
    desenharFluxograma();
  }

  let execucoes = [];
  async function carregarExecucoes() {
    const corpo = root.querySelector('[data-execucoes-lista]');
    if (!campoId.value) { corpo.innerHTML = '<tr><td colspan="5" class="ust-muted">Salve ou selecione um fluxo.</td></tr>'; return; }
    corpo.innerHTML = '<tr><td colspan="5" class="ust-muted">Carregando…</td></tr>';
    try {
      execucoes = (await api(`${root.dataset.execucoes}?fluxo_id=${encodeURIComponent(campoId.value)}`)).execucoes;
      corpo.innerHTML = execucoes.length ? execucoes.map((x) => {
        const [rot, cls] = STATUS[x.status] || [x.status, 'badge-ghost'];
        return `<tr class="hover cursor-pointer" data-execucao="${x.id}" tabindex="0" title="Ver no fluxograma">
          <td class="whitespace-nowrap">${dataHora(x.iniciado_em)}</td><td>${esc(x.nome || '')}<div class="ust-user-id">${esc(telefone(x.telefone))}</div></td>
          <td>${esc(x.referencia)}</td><td><span class="badge badge-xs ${cls}">${esc(rot)}</span></td><td>${x.respostas.length}</td></tr>`;
      }).join('') : '<tr><td colspan="5" class="ust-muted">Nenhuma execução deste fluxo ainda.</td></tr>';
    } catch (err) { corpo.innerHTML = `<tr><td colspan="5" class="text-error">${esc(err.message)}</td></tr>`; }
  }

  function aba(nome) {
    root.querySelectorAll('[data-aba]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.aba === nome)));
    root.querySelectorAll('[data-painel]').forEach((p) => { p.hidden = p.dataset.painel !== nome; });
    if (nome === 'execucoes') carregarExecucoes();
  }

  // ---------- lista e edição ----------
  function abrir(fluxo) {
    campoId.value = fluxo ? fluxo.id : '';
    form.nome.value = fluxo ? fluxo.nome : '';
    form.gatilhos.value = fluxo ? fluxo.gatilhos : '';
    form.ativo.checked = fluxo ? fluxo.ativo : true;
    form.evento.value = fluxo && fluxo.evento ? fluxo.evento : (eventos[0] ? eventos[0].chave : '');
    form.destino_envolvidos.checked = fluxo ? fluxo.destino_envolvidos : true;
    form.expira_minutos.value = fluxo ? fluxo.expira_minutos : 1440;
    fixos = new Set(fluxo ? fluxo.destino_matriculas : []);
    desenharFixos();
    root.querySelector('[data-editor-titulo]').textContent = fluxo ? `Editar: ${fluxo.nome}` : 'Novo fluxo';
    destaque = null;
    mostrarDestaque(null);
    setGatilho(fluxo ? fluxo.tipo_gatilho : 'mensagem');
    desenharEtapas(fluxo ? fluxo.etapas : [{ id: 'inicio', tipo: 'menu', mensagem: '', campo: '', proxima: '', opcoes: [{ tecla: '1', rotulo: '', proxima: '' }] }]);
    desenharLista();
    if (!root.querySelector('[data-painel="execucoes"]').hidden) carregarExecucoes();
  }

  function descreverGatilho(f) {
    if (f.tipo_gatilho === 'evento') {
      const ev = eventos.find((e) => e.chave === f.evento);
      return `<i class="bi bi-lightning-charge" aria-hidden="true"></i> ${esc(ev ? ev.nome : f.evento)}`;
    }
    return f.gatilhos ? `<i class="bi bi-chat-text" aria-hidden="true"></i> ${esc(f.gatilhos)}` : '<span class="ust-muted">só fluxo padrão</span>';
  }

  function desenharLista() {
    root.querySelector('[data-lista]').innerHTML = fluxos.length ? fluxos.map((f) => `<tr class="${String(f.id) === campoId.value ? 'is-selecionado' : ''}">
      <td><b>${esc(f.nome)}</b></td><td>${descreverGatilho(f)}</td><td>${f.etapas.length}</td>
      <td>${f.ativo ? '<span class="badge badge-xs badge-success">Sim</span>' : '<span class="badge badge-xs">Não</span>'}</td>
      <td class="whitespace-nowrap ust-muted">${dataHora(f.atualizado_em)}</td>
      <td class="whitespace-nowrap">
        <button type="button" class="btn btn-ghost btn-xs" data-editar="${f.id}" title="Editar" aria-label="Editar ${esc(f.nome)}"><i class="bi bi-pencil" aria-hidden="true"></i></button>
        <button type="button" class="btn btn-ghost btn-xs text-error" data-excluir="${f.id}" title="Excluir" aria-label="Excluir ${esc(f.nome)}"><i class="bi bi-trash3" aria-hidden="true"></i></button>
      </td></tr>`).join('') : '<tr><td colspan="6" class="ust-muted">Nenhum fluxo cadastrado.</td></tr>';
  }

  function receber(d) {
    fluxos = d.fluxos; eventos = d.eventos; contatos = d.contatos;
    const atual = form.evento.value;
    form.evento.innerHTML = eventos.length ? eventos.map((e) => `<option value="${esc(e.chave)}">${esc(e.nome)}</option>`).join('') : '<option value="">Nenhum evento disponível</option>';
    if (atual) form.evento.value = atual;
    desenharLista();
  }

  // ---------- eventos da tela ----------
  root.addEventListener('click', async (ev) => {
    const alvo = ev.target.closest('button, tr[data-execucao]');
    if (!alvo) return;
    if (alvo.dataset.execucao) { mostrarDestaque(execucoes.find((x) => String(x.id) === alvo.dataset.execucao)); aba('fluxograma'); return; }
    if (alvo.dataset.aba) return aba(alvo.dataset.aba);
    if (alvo.hasAttribute('data-limpar-destaque')) return mostrarDestaque(null);
    if (alvo.dataset.gatilho) return setGatilho(alvo.dataset.gatilho);
    if (alvo.dataset.var) {
      const alvoTexto = ultimoTexto && document.body.contains(ultimoTexto) ? ultimoTexto : caixaEtapas.querySelector('[name="mensagem"]');
      if (!alvoTexto) return;
      const ini = alvoTexto.selectionStart ?? alvoTexto.value.length, fim = alvoTexto.selectionEnd ?? ini;
      alvoTexto.setRangeText(`{${alvo.dataset.var}}`, ini, fim, 'end');
      alvoTexto.focus();
      atualizar();
      return;
    }
    if (alvo.hasAttribute('data-novo')) return abrir(null);
    if (alvo.dataset.editar) return abrir(fluxos.find((f) => String(f.id) === alvo.dataset.editar));
    if (alvo.dataset.excluir) {
      const fluxo = fluxos.find((f) => String(f.id) === alvo.dataset.excluir);
      const ok = typeof window.confirmDialog === 'function' ? await window.confirmDialog(`Excluir o fluxo "${fluxo.nome}"? Conversas em andamento serão encerradas; o histórico de execuções fica.`) : false;
      if (!ok) return;
      try { receber(await api(root.dataset.excluir, { id: fluxo.id })); toast('success', 'Fluxo excluído.'); if (String(campoId.value) === String(fluxo.id)) abrir(null); }
      catch (err) { toast('error', err.message); }
      return;
    }
    const etapas = lerEtapas();
    const el = alvo.closest('[data-etapa]');
    const idx = el ? [...caixaEtapas.children].indexOf(el) : -1;
    if (alvo.hasAttribute('data-add-etapa')) etapas.push({ id: novaEtapaId(etapas), tipo: 'mensagem', mensagem: '', campo: '', proxima: '', opcoes: [] });
    else if (alvo.hasAttribute('data-rem-etapa')) { if (etapas.length > 1) etapas.splice(idx, 1); }
    else if (alvo.hasAttribute('data-add-opcao')) etapas[idx].opcoes.push({ tecla: String(etapas[idx].opcoes.length + 1), rotulo: '', proxima: '' });
    else if (alvo.hasAttribute('data-rem-opcao')) {
      const op = alvo.closest('[data-opcao]');
      etapas[idx].opcoes.splice([...op.parentElement.children].indexOf(op), 1);
    } else return;
    desenharEtapas(etapas);
  });

  root.addEventListener('keydown', (ev) => {
    const tr = ev.target.closest('tr[data-execucao]');
    if (tr && (ev.key === 'Enter' || ev.key === ' ')) { ev.preventDefault(); tr.click(); }
  });
  caixaEtapas.addEventListener('focusin', (ev) => { if (ev.target.name === 'mensagem') ultimoTexto = ev.target; });
  form.addEventListener('input', atualizar);
  form.addEventListener('change', (ev) => {
    const nome = ev.target.name;
    if (nome === 'tipo') {
      const etapas = lerEtapas();
      const i = [...caixaEtapas.children].indexOf(ev.target.closest('[data-etapa]'));
      if (etapas[i].tipo === 'menu' && !etapas[i].opcoes.length) etapas[i].opcoes.push({ tecla: '1', rotulo: '', proxima: '' });
      desenharEtapas(etapas);
    } else if (nome === 'etapa_id') desenharEtapas(lerEtapas());
    else if (ev.target.closest('[data-fixos]')) {
      const m = Number(ev.target.value);
      if (ev.target.checked) fixos.add(m); else fixos.delete(m);
      root.querySelector('[data-fixos-total]').textContent = String(fixos.size);
      atualizar();
    } else atualizar();
  });
  root.querySelector('[data-fixos-busca]').addEventListener('input', (ev) => {
    const termo = semAcento(ev.target.value.trim());
    root.querySelectorAll('[data-fixos] label[data-texto]').forEach((l) => { l.hidden = !l.dataset.texto.includes(termo); });
  });

  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const botao = form.querySelector('button[type="submit"]');
    botao.disabled = true;
    try {
      const resp = await api(root.dataset.api, lerFluxo());
      receber(resp);
      abrir(fluxos.find((f) => f.id === resp.id));
      toast('success', 'Fluxo salvo.');
    } catch (err) { toast('error', err.message); }
    finally { botao.disabled = false; }
  });

  api(root.dataset.api).then((d) => { receber(d); abrir(null); }).catch((err) => toast('error', err.message));
})();
