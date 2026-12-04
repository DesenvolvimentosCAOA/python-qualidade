// Nacionais › Fechamento IDF › Pré-fechamento IDF: cálculo do mês, ajustes, validação, comando e manifesto.
(() => {
  const root = document.getElementById('pf-root');
  if (!root) return;

  const byId = (id) => document.getElementById(id);
  const els = {
    period: byId('pf-period'), mes: byId('pf-mes'), ano: byId('pf-ano'), calc: byId('pf-calc'), exportLink: byId('pf-export'),
    strip: byId('pf-strip'), avisosBox: byId('pf-avisos-box'), avisosTitle: byId('pf-avisos-title'), avisos: byId('pf-avisos'),
    filters: byId('pf-filters'), q: byId('pf-q'), validacao: byId('pf-validacao'), rnc: byId('pf-rnc'), aq: byId('pf-aq'),
    clear: byId('pf-clear'), body: byId('pf-body'),
    modal: byId('pf-modal'), modalTitle: byId('pf-modal-title'), modalSub: byId('pf-modal-sub'), modalFile: byId('pf-modal-file'),
    modalBody: byId('pf-modal-body'), countRncs: byId('pf-count-rncs'), countPecas: byId('pf-count-pecas'),
    statusBadge: byId('pf-status-badge'), statusText: byId('pf-status-text'), statusAlert: byId('pf-status-alert'),
    validar: byId('pf-validar'), comando: byId('pf-comando'), manifesto: byId('pf-manifesto'), manifestoFile: byId('pf-manifesto-file'),
    reabrir: byId('pf-reabrir'), historico: byId('pf-historico'), historicoBody: byId('pf-historico-body'),
    form: byId('pf-form'), formBody: byId('pf-form-body'), formTitle: byId('pf-form-title'), formMessage: byId('pf-form-message'),
    formValueWrap: byId('pf-form-value-wrap'), formValueLabel: byId('pf-form-value-label'), formValue: byId('pf-form-value'),
    formTextLabel: byId('pf-form-text-label'), formText: byId('pf-form-text'), formHint: byId('pf-form-hint'),
    formError: byId('pf-form-error'), formCancel: byId('pf-form-cancel'), formOk: byId('pf-form-ok'),
  };
  const COLS = 18;
  const MIN_TEXT = 10;
  const state = { data: null, request: 0, timer: null, detail: null, tab: 'resumo', detailRequest: 0, chave: null, busy: false };
  const STATUS = {
    ABERTO: ['Aberto', 'badge-info'], VALIDADO: ['Validado', 'badge-success'], PUBLICADO: ['Publicado', 'badge-primary'],
  };
  const EVENTOS = { ajuste: 'Ajuste', ajuste_removido: 'Ajuste removido', validado: 'Validado', reaberto: 'Reaberto',
    comando_gerado: 'Comando gerado', manifesto_recusado: 'Manifesto recusado', publicado: 'Publicado' };

  const esc = (value) => String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const num = (value, max = 3) => (value == null || value === '') ? '<span class="pf-muted">—</span>'
    : Number(value).toLocaleString('pt-BR', { minimumFractionDigits: 0, maximumFractionDigits: max });
  const int = (value) => value ? Number(value).toLocaleString('pt-BR') : '<span class="pf-muted">0</span>';
  const pct = (value) => value == null ? '<span class="pf-muted">—</span>'
    : Number(value).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const fmtDate = (iso) => {
    const match = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/.exec(String(iso || ''));
    return match ? `${match[3]}/${match[2]}/${match[1]}${match[4] ? ` ${match[4]}:${match[5]}` : ''}` : '';
  };
  const messageRow = (html, tone, cols = COLS) => `<tr><td colspan="${cols}" class="py-10 text-center ${tone || 'pf-muted'}">${html}</td></tr>`;
  const badgeValidacao = (value) => value === 'PRONTO'
    ? '<span class="badge badge-sm badge-success whitespace-nowrap">Pronto</span>'
    : '<span class="badge badge-sm badge-warning whitespace-nowrap">Requer validação</span>';
  const toast = (kind, message, ms) => window.showToast && window.showToast(kind, message, ms);

  async function fetchJson(url, options) {
    const response = await fetch(url, Object.assign({ credentials: 'same-origin', headers: { Accept: 'application/json' } }, options || {}));
    const type = response.headers.get('content-type') || '';
    if (!type.includes('application/json')) {
      throw new Error(response.status === 403 ? 'Sem permissão para esta ação.' : `Resposta inesperada do servidor (${response.status}). Recarregue a página.`);
    }
    const payload = await response.json();
    if (!response.ok || payload.ok === false) {
      const error = new Error(payload.error || `Erro ${response.status}`);
      error.detalhes = payload.detalhes;
      throw error;
    }
    return payload;
  }
  const postJson = (url, body) => fetchJson(url, {
    method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(body),
  });
  const period = () => ({ ano: Number(els.ano.value), mes: Number(els.mes.value) });

  function params(withFilters = true) {
    const search = new URLSearchParams({ ano: els.ano.value, mes: els.mes.value });
    if (withFilters) {
      if (els.q.value.trim()) search.set('q', els.q.value.trim());
      ['validacao', 'rnc', 'aq'].forEach((key) => { if (els[key].value) search.set(key, els[key].value); });
    }
    return search;
  }

  // --------------------------------------------------------------------------------- formulário (modal)
  function formDialog({ title, message, valueLabel, valueInitial, textLabel, textRequired = true, hint, confirmLabel, tone }) {
    return new Promise((resolve) => {
      els.formTitle.textContent = title;
      els.formMessage.innerHTML = message || '';
      els.formValueWrap.classList.toggle('hidden', !valueLabel);
      els.formValueLabel.textContent = valueLabel || '';
      els.formValue.value = valueInitial == null ? '' : String(valueInitial).replace('.', ',');
      els.formTextLabel.textContent = textLabel || 'Justificativa';
      els.formText.value = '';
      els.formHint.textContent = hint || (textRequired ? `Obrigatório, mínimo ${MIN_TEXT} caracteres.` : 'Opcional.');
      els.formError.classList.add('hidden');
      els.formOk.textContent = confirmLabel || 'Confirmar';
      els.formOk.className = `btn btn-sm ${tone || 'btn-primary'}`;
      let done = false;
      const finish = (value) => {
        if (done) return;
        done = true;
        els.formBody.removeEventListener('submit', onSubmit);
        els.formCancel.removeEventListener('click', onCancel);
        els.form.removeEventListener('close', onCancel);
        if (els.form.open) els.form.close();
        resolve(value);
      };
      const onSubmit = (event) => {
        event.preventDefault();
        const text = els.formText.value.trim();
        if (valueLabel && !els.formValue.value.trim()) {
          els.formError.textContent = 'Informe o valor.';
          els.formError.classList.remove('hidden');
          els.formValue.focus();
          return;
        }
        if (textRequired && text.length < MIN_TEXT) {
          els.formError.textContent = `${els.formTextLabel.textContent}: mínimo ${MIN_TEXT} caracteres.`;
          els.formError.classList.remove('hidden');
          els.formText.focus();
          return;
        }
        finish({ valor: els.formValue.value.trim(), texto: text });
      };
      const onCancel = () => finish(null);
      els.formBody.addEventListener('submit', onSubmit);
      els.formCancel.addEventListener('click', onCancel);
      els.form.addEventListener('close', onCancel);
      els.form.showModal();
      (valueLabel ? els.formValue : els.formText).focus();
    });
  }

  // ------------------------------------------------------------------------------------- status do mês
  function renderStatus() {
    const f = state.data.fechamento;
    const [label, tone] = STATUS[f.status] || [f.status, 'badge-ghost'];
    els.statusBadge.className = `badge ${tone}`;
    els.statusBadge.textContent = label;
    const parts = [];
    if (f.status === 'ABERTO') {
      parts.push('Cálculo ao vivo das Bases IDF com os ajustes ativos.');
      if (f.ajustes_ativos) parts.push(`${f.ajustes_ativos} ajuste(s) ativo(s).`);
      const reopened = (f.versoes || []).find((v) => v.reaberto_em);
      if (reopened) parts.push(`Versão ${reopened.numero} reaberta em ${fmtDate(reopened.reaberto_em)} por ${reopened.reaberto_por}: ${String(reopened.motivo_reabertura || '').replace(/[.\s]+$/, '')}.`);
    } else {
      parts.push(`Versão ${f.versao} validada em ${fmtDate(f.validado_em)} por ${f.validado_por}.`);
      if (f.comando_gerado_em) parts.push(`Comando gerado em ${fmtDate(f.comando_gerado_em)}.`);
      if (f.status === 'PUBLICADO') parts.push(`Publicado em ${fmtDate(f.publicado_em)} por ${f.publicado_por}.`);
      parts.push('Valores congelados: novas importações não alteram esta versão.');
    }
    els.statusText.textContent = parts.join(' ');
    const canManage = !!f.pode_gerir;
    els.validar.classList.toggle('hidden', !(canManage && f.status === 'ABERTO'));
    els.comando.classList.toggle('hidden', !(canManage && f.status !== 'ABERTO'));
    els.comando.href = `${root.dataset.comandoUrl}?${params(false).toString()}`;
    els.manifesto.classList.toggle('hidden', !(canManage && f.status === 'VALIDADO'));
    els.reabrir.classList.toggle('hidden', !(canManage && f.status !== 'ABERTO'));
    const divergencias = f.divergencias || [];
    if (f.status !== 'ABERTO' && divergencias.length) {
      const nomes = Object.fromEntries(state.data.itens.map((i) => [i.chave, i.nome]));
      els.statusAlert.innerHTML = `<div role="note" class="alert alert-warning items-start text-sm"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i><div>
        <b>${divergencias.length} valor(es) da versão congelada diferem do cálculo atual das bases.</b> A versão validada não muda; reabra o mês se as bases novas devem entrar.
        <details class="mt-1"><summary class="cursor-pointer text-xs">Ver diferenças</summary><ul class="list-disc pl-5 text-xs mt-1">${divergencias.slice(0, 50).map((d) =>
          `<li>${esc(nomes[d.chave] || d.chave)} · ${esc(d.campo)}: congelado ${num(d.congelado)} → atual ${num(d.atual)}</li>`).join('')}</ul></details></div></div>`;
      els.statusAlert.classList.remove('hidden');
    } else if (!els.statusAlert.dataset.sticky) {
      els.statusAlert.classList.add('hidden');
      els.statusAlert.innerHTML = '';
    }
    const eventos = f.eventos || [];
    els.historico.classList.toggle('hidden', !eventos.length);
    els.historicoBody.innerHTML = eventos.map((e) => `<tr><td class="whitespace-nowrap">${esc(fmtDate(e.em))}</td>
      <td class="whitespace-nowrap">${esc(EVENTOS[e.tipo] || e.tipo)}</td><td>${esc(e.por)}</td>
      <td class="text-xs">${esc(describeEvent(e))}</td></tr>`).join('');
  }

  function describeEvent(e) {
    const d = e.detalhe || {};
    const nome = d.chave || '';
    if (e.tipo === 'ajuste' && d.campo === 'aceite') return `${nome} · aceite de pendências — ${d.justificativa}`;
    if (e.tipo === 'ajuste') return `${nome} · ${d.campo}: ${d.calculado ?? '—'} → ${d.valor} — ${d.justificativa}`;
    if (e.tipo === 'ajuste_removido') return `${nome} · ${d.campo}`;
    if (e.tipo === 'validado') return `Versão ${d.versao} · ${d.fornecedores} fornecedores · ${d.ajustes} ajuste(s)${d.observacao ? ` — ${d.observacao}` : ''}`;
    if (e.tipo === 'reaberto') return `Versão ${d.versao} — ${d.motivo}`;
    if (e.tipo === 'comando_gerado') return `Versão ${d.versao} · ${d.celulas} células`;
    if (e.tipo === 'manifesto_recusado') return `Versão ${d.versao} · ${d.problemas} problema(s)`;
    if (e.tipo === 'publicado') return `Versão ${d.versao} · ${d.celulas} células conferidas`;
    return '';
  }

  function stickyAlert(html) {
    els.statusAlert.innerHTML = html;
    els.statusAlert.dataset.sticky = '1';
    els.statusAlert.classList.remove('hidden');
  }
  function clearSticky() { delete els.statusAlert.dataset.sticky; }

  // ------------------------------------------------------------------------------------- tabela
  function updateExport() {
    els.exportLink.href = `${root.dataset.exportUrl}?${params().toString()}`;
    const total = state.data ? state.data.itens.length : 0;
    els.exportLink.classList.toggle('btn-disabled', !total);
    els.exportLink.setAttribute('aria-disabled', total ? 'false' : 'true');
    els.exportLink.querySelector('span').textContent = total ? `Exportar XLSX (${total})` : 'Exportar XLSX';
  }

  function renderStrip() {
    const d = state.data;
    const r = d.resumo;
    const v = d.veiculos;
    const parts = [
      `<span>Referência: <b>${esc(d.mes_nome)}/${esc(d.ano)}</b></span>`,
      `<span>Fornecedores: <b>${r.fornecedores}</b></span>`,
      `<span>Prontos: <b class="text-success">${r.prontos}</b></span>`,
      `<span>Requer validação: <b class="text-warning">${r.validar}</b></span>`,
      `<span>Com ajuste: <b>${r.ajustados || 0}</b></span>`,
      `<span title="Sem certificação válida no cadastro; ISG mantido em 100 como nas planilhas oficiais">ISG 100 pela prática (*): <b>${r.isg_pratica || 0}</b></span>`,
      `<span>Veículos Chery: <b>${int(d.veiculos_chery)}</b> (T19 ${int(v.T19)} · T1E ${int(v.T1E)} · T1A ${int(v.T1A)})</span>`,
      `<span title="Fora do IDF Chery; aparece só na memória das peças">Changan: ${int(v['UNI-T'])} UNI-T · ${int(v.C928)} C928</span>`,
      `<span>Produção até: <b>${esc(fmtDate(d.ultima_producao)) || '—'}</b></span>`,
      `<span>BOM importada em: <b>${esc(fmtDate(d.bom_versao && d.bom_versao.vigente_desde)) || '—'}</b></span>`,
    ];
    els.strip.innerHTML = parts.join('');
    els.avisosBox.classList.toggle('hidden', !d.avisos.length);
    els.avisosTitle.textContent = `${d.avisos.length} aviso(s) do cálculo`;
    els.avisos.innerHTML = d.avisos.map((a) => `<li>${esc(a)}</li>`).join('');
    els.avisosBox.open = d.avisos.length <= 3;
  }

  const adjMark = (item, campo) => (item.ajustes && item.ajustes[campo])
    ? ` <i class="bi bi-pencil-square text-info" title="Ajustado manualmente: ${esc(item.ajustes[campo].justificativa)}" aria-label="ajustado"></i>` : '';

  function renderTable() {
    const items = state.data.itens;
    if (!items.length) {
      els.body.innerHTML = messageRow(state.data.resumo.fornecedores ? 'Nenhum fornecedor no filtro.' : 'Carteira vazia. Importe a LISTA_IDF em Bases IDF.');
      return;
    }
    els.body.innerHTML = items.map((item) => `<tr data-chave="${esc(item.chave)}">
      <td class="min-w-[12rem]"><button type="button" class="pf-open" data-open="${esc(item.chave)}">${esc(item.nome)}</button>
        ${item.itens_bom ? '' : '<div><span class="badge badge-xs badge-warning">Sem BOM</span></div>'}</td>
      <td class="num sep">${int(item.aq)}</td><td class="num">${int(item.rnc)}</td>
      <td class="num">${int(item.nr_mes)}</td><td class="num font-semibold">${int(item.nr_ac)}${adjMark(item, 'nr_ac')}</td>
      <td class="num">${int(item.ep_mes)}</td><td class="num font-semibold">${int(item.ep_ac)}${adjMark(item, 'ep_ac')}</td>
      <td class="num">${int(item.enc_mes)}</td><td class="num font-semibold">${int(item.enc_ac)}${adjMark(item, 'enc_ac')}</td>
      <td class="num">${int(item.parada_linha)}${adjMark(item, 'parada_linha')}</td><td class="num">${int(item.total_ano)}</td>
      <td class="num sep font-semibold">${num(item.pecas_produzidas)}${adjMark(item, 'pecas_produzidas')}</td>
      <td class="num">${num(item.pecas_nc)}${adjMark(item, 'pecas_nc')}</td><td class="num">${int(item.retorno_campo)}${adjMark(item, 'retorno_campo')}</td>
      <td class="num sep">${pct(item.iq)}</td><td class="num">${pct(item.irnc)}</td>
      <td class="num" title="${esc(item.isg_motivo)}">${item.isg == null ? '<span class="badge badge-xs badge-warning">validar</span>' : int(item.isg)}${item.isg_origem === 'pratica' ? '<sup class="pf-muted" aria-label="mantido pela prática">*</sup>' : ''}${adjMark(item, 'isg')}</td>
      <td class="sep" title="${esc(item.pendencias.join('\n'))}">${badgeValidacao(item.validacao)}${item.pendencias.length ? `<div class="text-[0.68rem] pf-muted mt-0.5">${item.pendencias.length} pendência(s)</div>` : ''}${(item.pendencias_aceitas || []).length ? '<div class="text-[0.68rem] text-info mt-0.5">pendência aceita</div>' : ''}</td>
    </tr>`).join('');
  }

  async function load() {
    const token = ++state.request;
    els.calc.disabled = true;
    try {
      const data = await fetchJson(`${root.dataset.dadosUrl}?${params().toString()}`);
      if (token !== state.request) return;
      state.data = data;
      renderStatus();
      renderStrip();
      renderTable();
      updateExport();
      if (els.modal.open && state.chave) openDetail(state.chave, true);
    } catch (error) {
      if (token !== state.request) return;
      state.data = null;
      els.body.innerHTML = messageRow(`<i class="bi bi-exclamation-triangle mr-1" aria-hidden="true"></i>${esc(error.message)}`, 'text-error');
      els.strip.innerHTML = '';
      els.statusText.textContent = '';
      updateExport();
      toast('error', error.message);
    } finally {
      if (token === state.request) els.calc.disabled = false;
    }
  }

  // ------------------------------------------------------------------------------------------ detalhe
  function table(headers, rows, empty) {
    if (!rows.length) return `<p class="pf-muted text-sm py-6 text-center">${esc(empty)}</p>`;
    return `<div class="pf-table-wrap" style="max-height:none"><table class="table table-sm pf-table"><thead><tr>${headers.map((h) => `<th class="${h[1] || ''}" style="top:0">${esc(h[0])}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
  }

  function renderDetail() {
    const d = state.detail;
    if (!d) return;
    const item = d.item;
    const canAdjust = !!(state.data && state.data.fechamento.pode_ajustar);
    els.countRncs.textContent = d.rncs.length;
    els.countPecas.textContent = d.pecas.length;
    root.querySelectorAll('.pf-mtab').forEach((tab) => {
      const selected = tab.dataset.mtab === state.tab;
      tab.setAttribute('aria-selected', selected ? 'true' : 'false');
      tab.tabIndex = selected ? 0 : -1;
    });
    if (state.tab === 'rncs') {
      els.modalBody.innerHTML = `<p class="mb-2 text-xs pf-muted">RNC/AQ do Registro atribuídas ao fornecedor, de janeiro até o mês. As contagens AC usam só a categoria RNC; Peças NC somam a Frequência do mês.</p>` + table(
        [['RNC/AQ'], ['ID_APP'], ['Data'], ['Categoria'], ['Status p/ IDF'], ['Nome na base'], ['Part Number'], ['Qtd.', 'num'], ['Peças NC no mês', 'num']],
        d.rncs.map((r) => `<tr class="${r.no_mes ? 'font-semibold' : ''}"><td class="whitespace-nowrap">${esc(r.rnc_aq)}${r.no_mes ? ' <span class="badge badge-xs badge-info">mês</span>' : ''}</td><td>${esc(r.id_app)}</td>
          <td class="whitespace-nowrap">${esc(fmtDate(r.data))}</td><td>${esc(r.categoria)}</td><td class="whitespace-nowrap">${esc(r.status_idf)}</td>
          <td>${esc(r.fornecedor)}</td><td>${esc(r.part_number)}</td><td class="num">${num(r.qtd_reclamada)}</td><td class="num">${num(r.pecas_nc_mes)}</td></tr>`),
        'Nenhuma RNC/AQ no ano até o mês.');
      return;
    }
    if (state.tab === 'pecas') {
      const totalChery = d.pecas.filter((p) => p.entra_idf).reduce((sum, p) => sum + p.pecas, 0);
      els.modalBody.innerHTML = `<p class="mb-2 text-xs pf-muted">Por PN e família: maior qtd./veículo entre as versões × veículos do mês. Só famílias Chery entram no IDF (total ${num(totalChery)}).</p>` + table(
        [['Part Number'], ['Descrição'], ['Unid.'], ['Família'], ['Versão (maior qtd.)'], ['Qtd./veículo', 'num'], ['Veículos', 'num'], ['Peças', 'num'], ['IDF']],
        d.pecas.map((p) => `<tr class="${p.entra_idf ? '' : 'pf-muted'}"><td class="whitespace-nowrap">${esc(p.part_number)}</td><td>${esc(p.descricao)}</td><td>${esc(p.unidade)}</td>
          <td>${esc(p.familia)}</td><td class="whitespace-nowrap">${esc(p.versao)}</td><td class="num">${num(p.qtd_veiculo)}</td><td class="num">${int(p.veiculos)}</td>
          <td class="num font-semibold">${num(p.pecas)}</td><td>${p.entra_idf ? 'Sim' : 'Não (Changan)'}</td></tr>`),
        'Fornecedor sem itens na BOM.');
      return;
    }
    const kv = (label, value) => `<div><dt>${esc(label)}</dt><dd>${value}</dd></div>`;
    const ajustes = item.ajustes || {};
    const pend = item.pendencias.length
      ? `<div role="alert" class="alert alert-warning mb-4 items-start text-sm"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i><div class="min-w-0 flex-1"><b>Requer validação</b><ul class="list-disc pl-5 mt-1">${item.pendencias.map((p) => `<li>${esc(p)}</li>`).join('')}</ul>
          ${canAdjust ? '<button type="button" class="btn btn-xs btn-outline mt-2" data-aceite="1">Aceitar pendências com justificativa</button>' : ''}</div></div>`
      : '<div role="status" class="alert alert-success mb-4 text-sm"><i class="bi bi-check2-circle" aria-hidden="true"></i><span>Sem pendências para o mês.</span></div>';
    const aceite = ajustes.aceite
      ? `<div role="note" class="alert alert-info mb-4 items-start text-sm"><i class="bi bi-info-circle" aria-hidden="true"></i><div class="min-w-0 flex-1"><b>Pendências aceitas</b> por ${esc(ajustes.aceite.criado_por)} em ${esc(fmtDate(ajustes.aceite.criado_em))}: ${esc(ajustes.aceite.justificativa)}
          <ul class="list-disc pl-5 mt-1 text-xs">${(item.pendencias_aceitas || []).map((p) => `<li>${esc(p)}</li>`).join('')}</ul>
          ${canAdjust ? `<button type="button" class="btn btn-xs btn-ghost mt-1" data-remover="${ajustes.aceite.id}">Desfazer aceite</button>` : ''}</div></div>` : '';
    const cellRows = d.celulas.map((c) => {
      const adj = ajustes[c.campo];
      const actions = canAdjust
        ? `<button type="button" class="btn btn-xs btn-ghost" data-ajustar="${esc(c.campo)}" aria-label="Ajustar ${esc(c.rotulo)}" title="Ajustar com justificativa"><i class="bi bi-pencil" aria-hidden="true"></i></button>
           ${adj ? `<button type="button" class="btn btn-xs btn-ghost text-error" data-remover="${adj.id}" aria-label="Remover ajuste de ${esc(c.rotulo)}" title="Voltar ao valor calculado"><i class="bi bi-arrow-counterclockwise" aria-hidden="true"></i></button>` : ''}`
        : '';
      return `<tr><td>${esc(c.rotulo)}${adj ? `<div class="text-xs text-info">Ajustado por ${esc(adj.criado_por)} em ${esc(fmtDate(adj.criado_em))}: ${esc(adj.justificativa)}</div>` : ''}</td>
        <td class="font-mono whitespace-nowrap">${esc(c.aba)}!${esc(c.celula)}</td>
        <td class="num font-semibold">${c.valor == null ? '<span class="badge badge-xs badge-warning">validar</span>' : num(c.valor)}</td>
        <td class="num pf-muted">${c.ajustado ? num(c.calculado) : ''}</td><td class="whitespace-nowrap text-right">${actions}</td></tr>`;
    });
    const frozen = state.data.fechamento.status !== 'ABERTO';
    els.modalBody.innerHTML = `${pend}${aceite}
      <dl class="pf-kv mb-4">
        ${kv('Peças produzidas (Chery)', num(item.pecas_produzidas))}${kv('Peças Changan (informativo)', num(item.pecas_changan))}
        ${kv('Peças com NC', num(item.pecas_nc))}${kv('IQ %', pct(item.iq))}${kv('IRNC %', pct(item.irnc))}
        ${kv('ISG', item.isg == null ? 'validar' : int(item.isg))}${kv('RNC no mês / AQ no mês', `${item.rnc} / ${item.aq}`)}
        ${kv('AC NR / EP / Enc.', `${item.nr_ac} / ${item.ep_ac} / ${item.enc_ac}`)}
      </dl>
      <p class="mb-3 text-sm"><b>ISG${item.isg_origem === 'pratica' ? ' (mantido pela prática)' : item.isg_origem === 'ajuste' ? ' (ajuste manual)' : ' (certificação)'}:</b> ${esc(item.isg_motivo)}</p>
      ${item.nomes.length ? `<p class="mb-3 text-sm"><b>Nomes nas bases:</b> ${item.nomes.map((n) => `${esc(n.nome)} <span class="badge badge-xs ${n.tipo === 'auto' ? 'badge-warning' : 'badge-info'}">${n.tipo === 'auto' ? 'automática' : 'manual'}</span>`).join(', ')}</p>` : ''}
      <h3 class="mb-2 text-xs font-bold uppercase tracking-wider pf-muted">Células da planilha oficial para ${esc(state.data.mes_nome)} ${frozen ? `(versão ${state.data.fechamento.versao} congelada)` : '(prévia — nada é gravado)'}</h3>
      ${table([['Campo'], ['Célula'], ['Valor', 'num'], ['Calculado', 'num'], ['']], cellRows, '')}`;
  }

  async function openDetail(chave, keepTab) {
    // Ao atualizar um detalhe já aberto o fornecedor pode ter saído do filtro (ex.: ficou PRONTO): busca assim mesmo.
    const item = (state.data && state.data.itens.find((i) => i.chave === chave)) || (keepTab && state.detail && state.detail.item);
    if (!item) return;
    const token = ++state.detailRequest;
    state.chave = chave;
    if (!keepTab) {
      state.detail = null;
      state.tab = 'resumo';
      els.modalBody.innerHTML = '<p class="pf-muted">Carregando...</p>';
      els.countRncs.textContent = '…';
      els.countPecas.textContent = '…';
    }
    els.modalTitle.textContent = item.nome;
    els.modalSub.textContent = `Pré-fechamento · ${state.data.mes_nome}/${state.data.ano}`;
    els.modalFile.textContent = item.arquivo || '';
    if (!els.modal.open) els.modal.showModal();
    try {
      const search = params(false);
      search.set('chave', chave);
      const detail = await fetchJson(`${root.dataset.fornecedorUrl}?${search.toString()}`);
      if (token !== state.detailRequest) return;
      state.detail = detail;
      renderDetail();
    } catch (error) {
      if (token !== state.detailRequest) return;
      els.modalBody.innerHTML = `<p class="text-error">${esc(error.message)}</p>`;
    }
  }

  // ------------------------------------------------------------------------------------------ ações
  async function run(action) {
    if (state.busy) return;
    state.busy = true;
    try {
      await action();
    } catch (error) {
      toast('error', error.message, 6000);
      if (error.detalhes && Array.isArray(error.detalhes)) {
        stickyAlert(`<div role="alert" class="alert alert-warning items-start text-sm"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i><div><b>${esc(error.message)}</b>
          <ul class="list-disc pl-5 text-xs mt-1">${error.detalhes.slice(0, 40).map((d) => `<li><b>${esc(d.fornecedor)}</b>: ${esc((d.pendencias || []).join(' '))}</li>`).join('')}</ul></div></div>`);
      }
    } finally {
      state.busy = false;
    }
  }

  async function adjust(campo) {
    const cell = state.detail && state.detail.celulas.find((c) => c.campo === campo);
    if (!cell) return;
    const answer = await formDialog({
      title: `Ajustar ${cell.rotulo}`,
      message: `<b>${esc(state.detail.item.nome)}</b> · célula ${esc(cell.aba)}!${esc(cell.celula)} · calculado: ${num(cell.calculado)}`,
      valueLabel: 'Novo valor', valueInitial: cell.valor, textLabel: 'Justificativa', confirmLabel: 'Salvar ajuste',
    });
    if (!answer) return;
    await run(async () => {
      await postJson(root.dataset.ajusteUrl, { ...period(), chave: state.chave, campo, valor: answer.valor, justificativa: answer.texto });
      toast('success', 'Ajuste salvo.');
      await load();
    });
  }

  async function acceptPendencies() {
    const item = state.detail.item;
    const answer = await formDialog({
      title: 'Aceitar pendências',
      message: `<b>${esc(item.nome)}</b><ul class="list-disc pl-5 mt-1">${item.pendencias.map((p) => `<li>${esc(p)}</li>`).join('')}</ul><p class="mt-2">O fornecedor passa a contar como pronto; o aceite fica registrado com a justificativa.</p>`,
      textLabel: 'Justificativa do aceite', confirmLabel: 'Aceitar',
    });
    if (!answer) return;
    await run(async () => {
      await postJson(root.dataset.ajusteUrl, { ...period(), chave: state.chave, campo: 'aceite', justificativa: answer.texto });
      toast('success', 'Pendências aceitas.');
      await load();
    });
  }

  async function removeAdjustment(id) {
    const answer = await formDialog({ title: 'Remover ajuste', message: 'O campo volta ao valor calculado. A remoção fica registrada no histórico.',
      textLabel: 'Motivo (opcional)', textRequired: false, confirmLabel: 'Remover', tone: 'btn-error' });
    if (!answer) return;
    await run(async () => {
      await postJson(root.dataset.removerUrl, { ...period(), id, motivo: answer.texto });
      toast('success', 'Ajuste removido.');
      await load();
    });
  }

  async function validate() {
    const d = state.data;
    if (d.resumo.validar) {
      toast('warning', `${d.resumo.validar} fornecedor(es) ainda requerem validação. Resolva ou aceite as pendências antes.`, 6000);
      els.validacao.value = 'VALIDAR';
      load();
      return;
    }
    const answer = await formDialog({
      title: `Validar fechamento de ${d.mes_nome}/${d.ano}`,
      message: `Congela uma nova versão com ${d.resumo.fornecedores} fornecedor(es)${d.resumo.ajustados ? ` e ${d.resumo.ajustados} com ajuste` : ''}. Depois de validar, ajustes exigem reabrir o mês.
        ${d.avisos.length ? `<ul class="list-disc pl-5 mt-2 text-xs text-warning">${d.avisos.map((a) => `<li>${esc(a)}</li>`).join('')}</ul>` : ''}`,
      textLabel: 'Observação (opcional)', textRequired: false, confirmLabel: 'Validar', tone: 'btn-success',
    });
    if (!answer) return;
    await run(async () => {
      clearSticky();
      const result = await postJson(root.dataset.validarUrl, { ...period(), observacao: answer.texto });
      toast('success', `Versão ${result.versao} validada.`);
      await load();
    });
  }

  async function reopen() {
    const f = state.data.fechamento;
    const answer = await formDialog({
      title: 'Reabrir o mês', tone: 'btn-warning', confirmLabel: 'Reabrir', textLabel: 'Motivo da reabertura',
      message: `A versão ${f.versao} fica preservada no histórico; o mês volta ao cálculo ao vivo com os ajustes ativos.${f.status === 'PUBLICADO' ? '<p class="mt-2 text-warning"><b>Esta versão já foi gravada nas planilhas oficiais.</b> Uma nova versão precisará ser aplicada novamente pelo executor.</p>' : ''}`,
    });
    if (!answer) return;
    await run(async () => {
      clearSticky();
      await postJson(root.dataset.reabrirUrl, { ...period(), motivo: answer.texto });
      toast('success', 'Mês reaberto.');
      await load();
    });
  }

  async function sendManifest(file) {
    await run(async () => {
      const form = new FormData();
      form.append('file', file, file.name);
      form.append('ano', els.ano.value);
      form.append('mes', els.mes.value);
      const result = await fetchJson(root.dataset.manifestoUrl, { method: 'POST', body: form });
      if (result.publicado) {
        clearSticky();
        toast('success', `Publicado: ${result.celulas} célula(s) conferidas.`);
      } else {
        stickyAlert(`<div role="alert" class="alert alert-error items-start text-sm"><i class="bi bi-x-octagon" aria-hidden="true"></i><div>
          <b>Manifesto recusado: ${result.total_problemas} problema(s) em ${result.celulas} célula(s). O mês continua validado, não publicado.</b>
          <ul class="list-disc pl-5 text-xs mt-1">${result.problemas.slice(0, 40).map((p) => `<li>${esc(p)}</li>`).join('')}</ul></div></div>`);
        toast('warning', 'Manifesto recusado. Veja os problemas no painel de status.', 6000);
      }
      await load();
    });
    els.manifestoFile.value = '';
  }

  // -------------------------------------------------------------------------------------------- eventos
  els.period.addEventListener('submit', (event) => { event.preventDefault(); clearSticky(); load(); });
  els.mes.addEventListener('change', () => { clearSticky(); load(); });
  els.filters.addEventListener('submit', (event) => event.preventDefault());
  [els.validacao, els.rnc, els.aq].forEach((select) => select.addEventListener('change', load));
  els.q.addEventListener('input', () => { clearTimeout(state.timer); state.timer = setTimeout(load, 300); });
  els.clear.addEventListener('click', () => {
    els.q.value = ''; els.validacao.value = ''; els.rnc.value = ''; els.aq.value = '';
    load();
  });
  els.exportLink.addEventListener('click', (event) => {
    if (els.exportLink.classList.contains('btn-disabled')) event.preventDefault();
  });
  els.comando.addEventListener('click', () => setTimeout(load, 1500));  // registra "comando gerado" no status
  els.validar.addEventListener('click', validate);
  els.reabrir.addEventListener('click', reopen);
  els.manifesto.addEventListener('click', () => { if (!state.busy) els.manifestoFile.click(); });
  els.manifestoFile.addEventListener('change', () => { const file = els.manifestoFile.files && els.manifestoFile.files[0]; if (file) sendManifest(file); });
  els.body.addEventListener('click', (event) => {
    const row = event.target.closest('tr[data-chave]');
    if (row) openDetail(row.dataset.chave);
  });
  els.modalBody.addEventListener('click', (event) => {
    const adj = event.target.closest('[data-ajustar]');
    const rem = event.target.closest('[data-remover]');
    const acc = event.target.closest('[data-aceite]');
    if (adj) adjust(adj.dataset.ajustar);
    if (rem) removeAdjustment(Number(rem.dataset.remover));
    if (acc) acceptPendencies();
  });
  els.modal.addEventListener('close', () => { state.chave = null; });
  root.querySelectorAll('.pf-mtab').forEach((tab, index, all) => {
    tab.addEventListener('click', () => { state.tab = tab.dataset.mtab; renderDetail(); });
    tab.addEventListener('keydown', (event) => {
      const delta = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
      if (!delta) return;
      event.preventDefault();
      const next = all[(index + delta + all.length) % all.length];
      state.tab = next.dataset.mtab;
      renderDetail();
      next.focus();
    });
  });

  updateExport();
  load();
})();
