(function () {
  'use strict';
  const root = document.getElementById('aud-cadastros');
  if (!root) return;
  const { esc, toast, fmtDateTime, api } = window.AUD;
  const el = { abas: root.querySelector('[data-abas]'), corpo: root.querySelector('[data-corpo]') };
  const state = { aba: 'metas', processo: 'GAP', ordenando: null, editando: new Set() };
  const FASES = ['PP1', 'PP2', 'PP3', 'SOP'];
  const val = (no, f) => (no.querySelector(`[data-f="${f}"]`) || {}).value ?? '';

  async function gravar(dados, msg = 'Salvo.') {
    try { await api(root.dataset.gravar, { method: 'POST', body: JSON.stringify(dados) }); toast('success', msg); await mostrar(); }
    catch (err) { toast('error', err.message); }
  }

  // ---------------------------------------------------------------- metas e parâmetros
  function metas(d) {
    const pc = (f) => (f * 100).toFixed(2).replace(/\.?0+$/, '');
    return `<div class="card p-3"><h3 class="m-0 font-bold">Meta de auditorias por ano</h3>
      ${d.metas_anuais.map((m) => `<div class="flex flex-wrap items-end gap-2 my-2" data-meta="${m.ano}"><b class="w-14">${m.ano}</b>
        <label class="text-xs">Volume<input class="input input-bordered input-sm w-28 block" type="number" data-f="volume" value="${m.volume_producao}"></label>
        <label class="text-xs">Taxa (%)<input class="input input-bordered input-sm w-24 block" data-f="taxa" value="${pc(m.taxa_auditoria)}"></label>
        <span class="text-sm opacity-70">= ${Math.round(m.volume_producao * m.taxa_auditoria)} auditorias</span><button class="btn btn-sm btn-outline" data-salvar-meta="${m.ano}">Salvar</button></div>`).join('')}
      <form class="flex flex-wrap items-end gap-2 mt-3" data-nova-meta><label class="text-xs">Novo ano<input class="input input-bordered input-sm w-24 block" name="ano" type="number" required></label>
        <label class="text-xs">Volume<input class="input input-bordered input-sm w-28 block" name="volume" type="number" required></label><button class="btn btn-sm btn-primary">Adicionar</button></form></div>
      <div class="card p-3"><h3 class="m-0 font-bold">Teto de pontos de demérito por veículo, por fase ${d.tetos_provisorios ? '<span class="badge badge-warning badge-sm">a confirmar</span>' : ''}</h3>
        <div class="flex flex-wrap items-end gap-2 my-2">${FASES.map((f) => `<label class="text-xs">${f}<input class="input input-bordered input-sm w-24 block" type="number" min="1" data-teto="${f}" value="${d.tetos_fase[f] ?? ''}"></label>`).join('')}
        <button class="btn btn-sm btn-outline" data-salvar-tetos>Salvar tetos</button></div></div>
      <div class="card p-3"><h3 class="m-0 font-bold">Parâmetros e metas dos processos</h3><p class="text-xs opacity-70">Metas em fração (0,85 = 85%).</p>
        ${d.parametros.map((p) => `<div class="flex flex-wrap items-end gap-2 my-1" data-par="${esc(p.chave)}"><span class="text-sm flex-1 min-w-48">${esc(p.descricao || p.chave)} ${p.provisorio ? '<span class="badge badge-warning badge-xs">a confirmar</span>' : ''}</span>
          <input class="input input-bordered input-sm w-48" data-f="valor" value="${esc(p.valor_num ?? p.valor_txt ?? '')}"><button class="btn btn-sm btn-outline" data-salvar-par="${esc(p.chave)}">Salvar</button></div>`).join('')}</div>`;
  }
  function ligarMetas() {
    el.corpo.querySelectorAll('[data-salvar-meta]').forEach((b) => b.addEventListener('click', () => { const no = b.closest('[data-meta]'); gravar({ acao: 'meta_anual', ano: b.dataset.salvarMeta, volume: val(no, 'volume'), taxa: val(no, 'taxa') }); }));
    el.corpo.querySelector('[data-nova-meta]').addEventListener('submit', (ev) => { ev.preventDefault(); gravar({ acao: 'meta_anual', ...Object.fromEntries(new FormData(ev.target)) }); });
    el.corpo.querySelector('[data-salvar-tetos]').addEventListener('click', () => gravar({ acao: 'tetos_fase', tetos: Object.fromEntries(FASES.map((f) => [f, el.corpo.querySelector(`[data-teto="${f}"]`).value])) }));
    el.corpo.querySelectorAll('[data-salvar-par]').forEach((b) => b.addEventListener('click', () => gravar({ acao: 'parametro', chave: b.dataset.salvarPar, valor: val(b.closest('[data-par]'), 'valor') })));
  }

  // ---------------------------------------------------------------- departamentos
  const opcoesSetor = (d, atual) => [...new Set([...(d.setores || []), atual].filter(Boolean))].map((s) => `<option ${s === atual ? 'selected' : ''}>${esc(s)}</option>`).join('');
  const novoDepartamento = (d) => `<details class="mb-3"><summary class="btn btn-sm btn-primary gap-2"><i class="bi bi-plus-lg" aria-hidden="true"></i> Novo departamento</summary>
    <form class="grid gap-2 sm:grid-cols-4 mt-3 p-3 border border-base-300 rounded-box" data-novo-dep autocomplete="off">
      <label class="form-control"><span class="label-text text-xs">Código</span><input class="input input-bordered input-sm" name="codigo" required maxlength="10" placeholder="Ex.: D12"></label>
      <label class="form-control sm:col-span-3"><span class="label-text text-xs">Nome</span><input class="input input-bordered input-sm" name="nome" required maxlength="60"></label>
      ${['teto_pp1', 'teto_pp2', 'teto_pp3', 'teto_sop'].map((c) => `<label class="form-control"><span class="label-text text-xs">${c === 'teto_sop' ? 'Teto SOP' : 'Teto ' + c.slice(5).toUpperCase()}</span><input class="input input-bordered input-sm" type="number" min="0" name="${c}" required value="20"></label>`).join('')}
      <label class="form-control"><span class="label-text text-xs">Tipo</span><select class="select select-bordered select-sm" name="tipo"><option>interno</option><option>externo</option></select></label>
      <label class="form-control"><span class="label-text text-xs">Setor</span><select class="select select-bordered select-sm" name="setor"><option value=""></option>${opcoesSetor(d)}</select></label>
      <label class="form-control"><span class="label-text text-xs">Estação</span><select class="select select-bordered select-sm" name="estacao"><option value=""></option>${(d.estacoes || []).map((s) => `<option>${esc(s)}</option>`).join('')}</select></label>
      <div class="sm:col-span-4 flex justify-end"><button class="btn btn-sm btn-primary" type="submit">Criar departamento</button></div>
    </form></details>`;
  function departamentos(d) {
    return `<div class="flex items-center gap-3 mb-2"><button type="button" class="btn btn-sm btn-primary gap-2" data-salvar-todos disabled><i class="bi bi-save" aria-hidden="true"></i> <span data-salvar-todos-rotulo>Salvar todas alterações</span></button></div>
      ${d.pode_nome ? novoDepartamento(d) : ''}<p class="text-xs opacity-70 m-0">Teto de score por departamento em cada fase. Teto do veículo: ${FASES.map((f) => `${f} ${d.tetos_fase[f]}`).join(' · ')}. Tipo externo = projeto ou fornecedor. Setor e estação ligam o departamento aos usuários do QAPP: eles viram os responsáveis possíveis das ações e recebem o aviso no sino.</p>
      <div class="overflow-x-auto"><table class="table table-sm"><thead><tr><th>Código</th><th>Nome</th>${['PP1', 'PP2', 'PP3', 'SOP'].map((f) => `<th>${f}</th>`).join('')}<th>Tipo</th><th>Setor</th><th>Estação</th><th></th></tr></thead><tbody>
      ${d.departamentos.map((x) => `<tr data-dep="${esc(x.codigo)}"><td><b>${esc(x.codigo)}</b>${x.provisorio ? ' <span class="badge badge-warning badge-xs">a confirmar</span>' : ''}</td><td>${d.pode_nome ? `<input class="input input-bordered input-xs w-40" data-f="nome" maxlength="60" value="${esc(x.nome)}">` : esc(x.nome)}</td>
        ${['teto_pp1', 'teto_pp2', 'teto_pp3'].map((c) => `<td><input class="input input-bordered input-xs w-16" type="number" min="0" data-f="${c}" value="${x[c] ?? x.teto_score}"></td>`).join('')}
        <td><input class="input input-bordered input-xs w-16" type="number" min="0" data-f="teto_sop" value="${x.teto_score}"></td>
        <td><select class="select select-bordered select-xs" data-f="tipo"><option ${x.tipo === 'interno' ? 'selected' : ''}>interno</option><option ${x.tipo === 'externo' ? 'selected' : ''}>externo</option></select></td>
        <td><select class="select select-bordered select-xs w-36" data-f="setor"><option value=""></option>${opcoesSetor(d, x.setor)}</select></td>
        <td><select class="select select-bordered select-xs w-24" data-f="estacao"><option value=""></option>${(d.estacoes || []).map((s) => `<option ${s === x.estacao ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select></td><td><button class="btn btn-xs btn-outline" data-salvar-dep="${esc(x.codigo)}">Salvar</button></td></tr>`).join('')}</tbody></table></div>`;
  }
  function ligarDepartamentos() {
    const novo = el.corpo.querySelector('[data-novo-dep]');
    if (novo) novo.addEventListener('submit', (ev) => { ev.preventDefault(); gravar({ acao: 'departamento_criar', ...Object.fromEntries(new FormData(novo).entries()) }, 'Departamento criado.'); });
    const dadosLinha = (no) => {
      const nomeCampo = no.querySelector('[data-f="nome"]');
      return { codigo: no.dataset.dep, ...(nomeCampo ? { nome: nomeCampo.value } : {}), teto_pp1: val(no, 'teto_pp1'), teto_pp2: val(no, 'teto_pp2'), teto_pp3: val(no, 'teto_pp3'), teto_sop: val(no, 'teto_sop'),
        tipo: val(no, 'tipo'), setor: val(no, 'setor'), estacao: val(no, 'estacao') };
    };
    const todos = el.corpo.querySelector('[data-salvar-todos]');
    const sujas = () => Array.from(el.corpo.querySelectorAll('tr[data-dep].aud-sujo'));
    const atualizarTodos = () => {
      const n = sujas().length;
      todos.disabled = !n;
      el.corpo.querySelector('[data-salvar-todos-rotulo]').textContent = n ? `Salvar todas alterações (${n})` : 'Salvar todas alterações';
    };
    el.corpo.querySelectorAll('tr[data-dep]').forEach((tr) => {
      const original = JSON.stringify(dadosLinha(tr));
      const marcar = () => { tr.classList.toggle('aud-sujo', JSON.stringify(dadosLinha(tr)) !== original); atualizarTodos(); };
      tr.addEventListener('input', marcar);
      tr.addEventListener('change', marcar);
    });
    todos.addEventListener('click', () => {
      const itens = sujas().map(dadosLinha);
      if (itens.length) gravar({ acao: 'departamentos_lote', itens }, `${itens.length} departamento(s) salvo(s).`);
    });
    el.corpo.querySelectorAll('[data-salvar-dep]').forEach((b) => b.addEventListener('click', () => gravar({ acao: 'departamento', ...dadosLinha(b.closest('[data-dep]')) })));
  }

  // ---------------------------------------------------------------- tipos de defeito
  function tipos(d) {
    return `<p class="text-xs opacity-70 m-0">Catálogo usado no lançamento de defeitos. Desativar tira o tipo da lista sem apagar o histórico.</p>` + ['APARÊNCIA', 'FUNCIONAL'].map((cl) => `<div><h3 class="font-bold m-0">${cl}</h3>
      ${d.tipos.filter((t) => t.classe === cl).map((t) => `<div class="flex items-center justify-between py-1 border-b border-base-300"><span class="${t.ativo ? '' : 'opacity-50'}">${esc(t.nome)}${t.ativo ? '' : ' (inativo)'}</span>
        <button class="btn btn-xs btn-outline" data-tipo-ativar="${t.id}" data-ativo="${t.ativo ? '' : '1'}">${t.ativo ? 'Desativar' : 'Ativar'}</button></div>`).join('')}
      <form class="flex gap-2 mt-2" data-novo-tipo="${cl}"><input class="input input-bordered input-sm flex-1" name="nome" required maxlength="80" placeholder="Novo tipo de ${cl.toLowerCase()}"><button class="btn btn-sm btn-primary">Adicionar</button></form></div>`).join('');
  }
  function ligarTipos() {
    el.corpo.querySelectorAll('[data-tipo-ativar]').forEach((b) => b.addEventListener('click', () => gravar({ acao: 'tipo_ativar', id: b.dataset.tipoAtivar, ativo: !!b.dataset.ativo })));
    el.corpo.querySelectorAll('[data-novo-tipo]').forEach((f) => f.addEventListener('submit', (ev) => { ev.preventDefault(); gravar({ acao: 'tipo_criar', classe: f.dataset.novoTipo, nome: new FormData(f).get('nome') }); }));
  }

  // ---------------------------------------------------------------- peças
  function pecas(d) {
    const opZona = (sel) => d.zonas.map(([n, nome]) => `<option value="${n}" ${n === sel ? 'selected' : ''}>${n} · ${esc(nome)}</option>`).join('');
    const opParte = (sel) => d.partes.map((p) => `<option ${p === sel ? 'selected' : ''}>${p}</option>`).join('');
    const linha = (p, primeiro, ultimo) => state.editando.has(p.codigo)
      ? `<tr data-peca="${esc(p.codigo)}"><td>${p.zona}.${p.seq}</td><td><input class="input input-bordered input-xs w-56" data-f="nome" value="${esc(p.nome)}"></td>
          <td><select class="select select-bordered select-xs" data-f="zona">${opZona(p.zona)}</select></td><td><select class="select select-bordered select-xs" data-f="regiao">${opParte(p.regiao)}</select></td>
          <td><button class="btn btn-xs btn-primary" data-peca-salvar="${esc(p.codigo)}">Salvar</button> <button class="btn btn-xs" data-peca-cancelar="${esc(p.codigo)}">Cancelar</button></td></tr>`
      : `<tr class="${p.ativo ? '' : 'opacity-50'}"><td>${p.zona}.${p.seq}</td><td>${esc(p.nome)}${p.ativo ? '' : ' (inativa)'}</td><td>${p.zona} · ${esc((d.zonas.find(([n]) => n === p.zona) || [0, '-'])[1])}</td><td>${esc(p.regiao)}</td>
          <td>${state.ordenando === p.zona ? `<button class="btn btn-xs" data-peca-mover="${esc(p.codigo)}" data-passo="-1" ${primeiro ? 'disabled' : ''} aria-label="Subir">▲</button> <button class="btn btn-xs" data-peca-mover="${esc(p.codigo)}" data-passo="1" ${ultimo ? 'disabled' : ''} aria-label="Descer">▼</button>`
          : `<button class="btn btn-xs btn-outline" data-peca-editar="${esc(p.codigo)}">Editar</button> <button class="btn btn-xs btn-outline" data-peca-ativar="${esc(p.codigo)}" data-ativo="${p.ativo ? '' : '1'}">${p.ativo ? 'Desativar' : 'Ativar'}</button>`}</td></tr>`;
    const blocos = d.zonas.map(([n, nome]) => { const l = d.pecas.filter((p) => p.zona === n);
      return `<tr class="bg-base-200"><th colspan="4">${n} · ${esc(nome)}</th><td>${l.length > 1 ? `<button class="btn btn-xs" data-ordenar="${n}">${state.ordenando === n ? 'Concluir ordem' : 'Reordenar'}</button>` : ''}</td></tr>`
        + (l.map((p, i) => linha(p, i === 0, i === l.length - 1)).join('') || '<tr><td colspan="5" class="opacity-60">Nenhuma peça.</td></tr>'); }).join('');
    return `<p class="text-xs opacity-70 m-0">O número da peça é a região mais a sequência (Bateria = 1.1) e define a ordem automática dos defeitos da auditoria.</p>
      <form class="flex flex-wrap items-end gap-2" data-nova-peca><label class="text-xs">Nome<input class="input input-bordered input-sm block" name="nome" required maxlength="80"></label>
        <label class="text-xs">Região<select class="select select-bordered select-sm block" name="zona">${opZona(5)}</select></label>
        <label class="text-xs">Parte do carro<select class="select select-bordered select-sm block" name="regiao">${opParte('INTERIOR')}</select></label><button class="btn btn-sm btn-primary">Adicionar</button></form>
      <div class="overflow-x-auto"><table class="table table-sm"><thead><tr><th>Nº</th><th>Nome</th><th>Região</th><th>Parte do carro</th><th></th></tr></thead><tbody>${blocos}</tbody></table></div>`;
  }
  function ligarPecas(d) {
    const parteDaZona = (z) => (z === 1 ? 'COFRE DO MOTOR' : z === 9 ? 'PORTA-MALAS' : [5, 7, 13, 15].includes(z) ? 'INTERIOR' : 'EXTERIOR');
    const casar = (no) => { const z = no.querySelector('[name=zona],[data-f=zona]'), r = no.querySelector('[name=regiao],[data-f=regiao]'); if (z && r) z.addEventListener('change', () => { r.value = parteDaZona(Number(z.value)); }); };
    el.corpo.querySelectorAll('[data-nova-peca],[data-peca]').forEach(casar);
    el.corpo.querySelector('[data-nova-peca]').addEventListener('submit', (ev) => { ev.preventDefault(); gravar({ acao: 'peca_criar', ...Object.fromEntries(new FormData(ev.target)) }); });
    const redesenhar = () => { el.corpo.innerHTML = pecas(d); ligarPecas(d); };
    el.corpo.querySelectorAll('[data-ordenar]').forEach((b) => b.addEventListener('click', () => { state.ordenando = state.ordenando === Number(b.dataset.ordenar) ? null : Number(b.dataset.ordenar); redesenhar(); }));
    el.corpo.querySelectorAll('[data-peca-editar]').forEach((b) => b.addEventListener('click', () => { state.editando.add(b.dataset.pecaEditar); redesenhar(); }));
    el.corpo.querySelectorAll('[data-peca-cancelar]').forEach((b) => b.addEventListener('click', () => { state.editando.delete(b.dataset.pecaCancelar); redesenhar(); }));
    el.corpo.querySelectorAll('[data-peca-salvar]').forEach((b) => b.addEventListener('click', () => { const no = b.closest('[data-peca]'); state.editando.delete(b.dataset.pecaSalvar); gravar({ acao: 'peca_salvar', codigo: b.dataset.pecaSalvar, nome: val(no, 'nome'), zona: val(no, 'zona'), regiao: val(no, 'regiao') }); }));
    el.corpo.querySelectorAll('[data-peca-ativar]').forEach((b) => b.addEventListener('click', () => gravar({ acao: 'peca_ativar', codigo: b.dataset.pecaAtivar, ativo: !!b.dataset.ativo })));
    el.corpo.querySelectorAll('[data-peca-mover]').forEach((b) => b.addEventListener('click', () => gravar({ acao: 'peca_mover', codigo: b.dataset.pecaMover, passo: Number(b.dataset.passo) }, 'Ordem alterada.')));
  }

  // ---------------------------------------------------------------- pontos e limites
  function pontos(d) {
    const nomeCar = (id) => (d.caracteristicas.find((c) => c.id === id) || {}).nome || id;
    const rotulo = (e) => [d.caracteristicas.length > 1 || !e.item ? nomeCar(e.caracteristica_id) : '', e.lado && `lado ${e.lado}`, e.orientacao && `orient. ${e.orientacao}`, e.cor_codigo && `cor ${e.cor_codigo}`, e.modelo_codigo && `modelo ${e.modelo_codigo}`].filter(Boolean).join(' · ');
    const campos = (e) => `<label class="text-xs">mín <input class="input input-bordered input-xs w-20" data-f="minimo" value="${e ? e.minimo ?? '' : ''}"></label>
      <label class="text-xs">máx <input class="input input-bordered input-xs w-20" data-f="maximo" value="${e ? e.maximo ?? '' : ''}"></label>
      <label class="text-xs">nominal <input class="input input-bordered input-xs w-20" data-f="nominal" value="${e ? e.nominal ?? '' : ''}"></label>`;
    const linhaLim = (e) => `<div class="flex flex-wrap items-end gap-2 my-1" data-esp="${e.id}"><span class="text-xs opacity-70 min-w-32">${esc(rotulo(e))}</span>${campos(e)}${e.provisorio ? '<span class="badge badge-warning badge-xs">exemplo</span>' : ''}<button class="btn btn-xs btn-outline" data-limite-salvar="${e.id}">Salvar limite</button></div>`;
    const codigos = new Set(d.pontos.map((p) => p.codigo));
    const gerais = d.limites.filter((e) => !e.item || !codigos.has(e.item));
    const opcoes = (lista, vazio) => `<option value="">${vazio}</option>` + lista.map((x) => `<option>${esc(x)}</option>`).join('');
    const lados = (d.processos.find((p) => p.codigo === d.processo) || {}).lados || [];
    return `<div class="aud-abas" style="padding:0;border:0">${d.processos.map((p) => `<button type="button" data-proc="${esc(p.codigo)}" aria-selected="${p.codigo === d.processo}">${esc(p.nome)}</button>`).join('')}</div>
      <div class="card p-3"><h3 class="m-0 font-bold">${d.tem_pontos ? 'Novo ponto' : 'Novo limite'}</h3>
      <form class="grid gap-2 sm:grid-cols-3 items-end" data-novo-ponto>
        ${d.tem_pontos ? `<p class="text-xs opacity-70 sm:col-span-3 m-0">Código: <b>${esc(d.proximo_codigo)}</b> (gerado; dá para editar na tabela)</p><label class="text-xs">Nome<input class="input input-bordered input-sm w-full" name="nome" required maxlength="80"></label>
          <label class="text-xs">Peça / grupo<input class="input input-bordered input-sm w-full" name="grupo"></label><span></span>` : ''}
        <label class="text-xs">Característica<select class="select select-bordered select-sm w-full" name="caracteristica_id">${d.caracteristicas.map((c) => `<option value="${c.id}">${esc(c.nome)}</option>`).join('')}</select></label>
        <label class="text-xs">Modelo<select class="select select-bordered select-sm w-full" name="modelo_codigo">${opcoes(d.modelos, 'Todos')}</select></label>
        <label class="text-xs">Cor<select class="select select-bordered select-sm w-full" name="cor_codigo">${opcoes(d.cores, 'Todas')}</select></label>
        ${lados.length ? `<label class="text-xs">Lado<select class="select select-bordered select-sm w-full" name="lado">${opcoes(lados, 'Ambos')}</select></label>` : ''}
        <label class="text-xs">Orientação<select class="select select-bordered select-sm w-full" name="orientacao"><option value="">Sem orientação</option><option value="V">Vertical</option><option value="H">Horizontal</option></select></label>
        <label class="text-xs">Mínimo<input class="input input-bordered input-sm w-full" name="minimo" inputmode="decimal"></label><label class="text-xs">Máximo<input class="input input-bordered input-sm w-full" name="maximo" inputmode="decimal"></label>
        <label class="text-xs">Nominal<input class="input input-bordered input-sm w-full" name="nominal" inputmode="decimal"></label>
        <div><button class="btn btn-sm btn-primary">${d.tem_pontos ? 'Adicionar ponto' : 'Adicionar limite'}</button></div></form></div>
      <p class="text-xs opacity-70 m-0">Alterar um limite cria uma nova versão a partir de hoje; medições já feitas mantêm o limite da época.</p>
      ${d.pontos.map((p) => `<div class="card p-2" data-ponto="${p.id}"><div class="flex flex-wrap items-center gap-2"><input class="input input-bordered input-xs w-24" data-f="codigo" value="${esc(p.codigo)}" aria-label="Código">
        <input class="input input-bordered input-xs flex-1 min-w-40" data-f="nome" value="${esc(p.nome)}" aria-label="Nome"><span class="text-xs opacity-60">${esc([p.grupo, p.orientacao && 'orientação ' + p.orientacao].filter(Boolean).join(' · '))}${p.provisorio ? ' · exemplo' : ''}${p.ativo ? '' : ' · inativo'}</span>
        <button class="btn btn-xs btn-outline" data-ponto-salvar="${p.id}">Salvar</button> <button class="btn btn-xs btn-outline" data-ponto-ativar="${p.id}" data-ativo="${p.ativo ? '' : '1'}">${p.ativo ? 'Desativar' : 'Reativar'}</button></div>
        ${d.limites.filter((e) => e.item === p.codigo).map(linhaLim).join('')}</div>`).join('')}
      ${gerais.length ? `<h3 class="m-0 font-bold">${d.tem_pontos ? 'Limites gerais (valem para os pontos sem limite próprio)' : 'Limites'}</h3>${gerais.map((e) => `<div class="card p-2">${linhaLim(e)}</div>`).join('')}` : ''}`;
  }
  function ligarPontos(d) {
    el.corpo.querySelectorAll('[data-proc]').forEach((b) => b.addEventListener('click', () => { state.processo = b.dataset.proc; mostrar(); }));
    el.corpo.querySelector('[data-novo-ponto]').addEventListener('submit', (ev) => {
      ev.preventDefault();
      const f = Object.fromEntries(new FormData(ev.target));
      gravar(d.tem_pontos ? { acao: 'ponto_criar', processo: d.processo, ...f } : { acao: 'limite_criar', ...f });
    });
    el.corpo.querySelectorAll('[data-ponto-salvar]').forEach((b) => b.addEventListener('click', () => { const no = b.closest('[data-ponto]'); gravar({ acao: 'ponto_salvar', id: b.dataset.pontoSalvar, codigo: val(no, 'codigo'), nome: val(no, 'nome') }); }));
    el.corpo.querySelectorAll('[data-ponto-ativar]').forEach((b) => b.addEventListener('click', () => { const no = b.closest('[data-ponto]'); gravar({ acao: 'ponto_salvar', id: b.dataset.pontoAtivar, codigo: val(no, 'codigo'), nome: val(no, 'nome'), ativo: !!b.dataset.ativo }); }));
    el.corpo.querySelectorAll('[data-limite-salvar]').forEach((b) => b.addEventListener('click', () => { const no = b.closest('[data-esp]'); gravar({ acao: 'limite_salvar', id: b.dataset.limiteSalvar, minimo: val(no, 'minimo'), maximo: val(no, 'maximo'), nominal: val(no, 'nominal') }, 'Limite salvo (nova versão a partir de hoje).'); }));
  }

  // ---------------------------------------------------------------- histórico
  const historico = (d) => `<div class="overflow-x-auto"><table class="table table-xs"><thead><tr><th>Quando</th><th>Quem</th><th>Tabela</th><th>Registro</th><th>Operação</th><th>Campo</th><th>Antes</th><th>Depois</th></tr></thead><tbody>
    ${d.historico.map((h) => `<tr><td>${fmtDateTime(h.quando)}</td><td>${esc(h.usuario_nome || h.usuario || 'sistema')}</td><td>${esc(h.tabela)}</td><td>${esc(h.registro_id)}</td><td>${esc(h.operacao)}</td><td>${esc(h.campo || '')}</td><td>${esc(h.antes ?? '')}</td><td>${esc(h.depois ?? '')}</td></tr>`).join('')
      || '<tr><td colspan="8" class="opacity-60">Nenhuma alteração registrada.</td></tr>'}</tbody></table></div>`;

  const TELAS = { metas: [metas, ligarMetas], departamentos: [departamentos, ligarDepartamentos], tipos: [tipos, ligarTipos], pecas: [pecas, ligarPecas], pontos: [pontos, ligarPontos], historico: [historico, () => {}] };

  async function mostrar() {
    el.abas.querySelectorAll('[data-aba]').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.aba === state.aba)));
    try {
      const d = await api(`${root.dataset.api}?aba=${state.aba}&processo=${encodeURIComponent(state.processo)}`);
      const [desenhar, ligar] = TELAS[state.aba];
      el.corpo.innerHTML = desenhar(d);
      ligar(d);
    } catch (err) { toast('error', err.message); }
  }
  el.abas.addEventListener('click', (ev) => { const b = ev.target.closest('[data-aba]'); if (b) { state.aba = b.dataset.aba; mostrar(); } });
  mostrar();

  // "Atualizar traduções": traduz de uma vez os textos digitados que ainda não têm tradução (o servidor trabalha em blocos de até 20 s)
  const botaoTrad = root.querySelector('[data-atualizar-traducoes]'), rotuloTrad = root.querySelector('[data-atualizar-rotulo]');
  async function statusTraducao() {
    try {
      const s = await api(root.dataset.traducaoStatus);
      botaoTrad.hidden = !s.disponivel;
      rotuloTrad.textContent = s.pendentes ? `Atualizar traduções (${s.pendentes})` : 'Atualizar traduções';
    } catch (_e) { botaoTrad.hidden = true; }
  }
  botaoTrad.addEventListener('click', async () => {
    botaoTrad.disabled = true;
    try {
      let r;
      do { rotuloTrad.textContent = 'Traduzindo…'; r = await api(root.dataset.traducaoAtualizar, { method: 'POST', body: '{}' }); if (r.restam) rotuloTrad.textContent = `Traduzindo… faltam ${r.restam}`; } while (r.restam);
      toast('success', 'Traduções atualizadas.');
    } catch (err) { toast('error', err.message); }
    botaoTrad.disabled = false; statusTraducao();
  });
  statusTraducao();
  window.AUD.iniciarIdioma(root);
}());
