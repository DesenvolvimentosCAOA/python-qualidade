// Nacionais › Fechamento IDF › Bases IDF: importação das bases e conferência (produção, carteira e correspondências).
(() => {
  const root = document.getElementById('idf-root');
  if (!root) return;

  const byId = (id) => document.getElementById(id);
  const canEdit = root.dataset.canEdit === '1';
  const els = {
    ano: byId('idf-ano'), refresh: byId('idf-refresh'), files: byId('idf-files'), importLabel: byId('idf-import-label'),
    importBox: byId('idf-import-result'), importBody: byId('idf-import-body'), importClose: byId('idf-import-close'),
    bases: byId('idf-bases-body'), producao: byId('idf-producao-body'), carteira: byId('idf-carteira-body'),
    corr: byId('idf-corr-body'), historico: byId('idf-historico-body'),
    countCarteira: byId('idf-count-carteira'), countPendentes: byId('idf-count-pendentes'),
  };
  const state = { data: null, request: 0, busy: false };
  const BASE_SHORT = { registro: 'Registro', frequencia: 'Frequência', bom: 'BOM', fornecedor: 'Cadastro' };
  const TIPO_LABEL = { alias: ['Manual', 'badge-info'], auto: ['Automática', 'badge-warning'], '': ['Sem correspondência', 'badge-error'] };
  const STATUS_BADGE = { ok: ['Importado', 'badge-success'], ignorado: ['Sem alteração', 'badge-ghost'],
    confirmar: ['Aguardando confirmação', 'badge-warning'], erro: ['Erro', 'badge-error'] };

  const esc = (value) => String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const fmt = (value, digits = 0) => Number(value || 0).toLocaleString('pt-BR', { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const dash = '<span class="idf-muted">—</span>';
  const fmtDate = (iso) => {
    const match = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/.exec(String(iso || ''));
    if (!match) return '';
    return `${match[3]}/${match[2]}/${match[1]}${match[4] ? ` ${match[4]}:${match[5]}` : ''}`;
  };
  const messageRow = (cols, html, tone) => `<tr><td colspan="${cols}" class="py-10 text-center ${tone || 'idf-muted'}">${html}</td></tr>`;
  const warnList = (items) => (items && items.length)
    ? `<details><summary class="cursor-pointer text-xs link">${items.length} aviso(s)</summary><ul class="idf-warn-list">${items.map((w) => `<li>${esc(w)}</li>`).join('')}</ul></details>`
    : dash;

  async function fetchJson(url, options) {
    const response = await fetch(url, Object.assign({ credentials: 'same-origin', headers: { Accept: 'application/json' } }, options || {}));
    const type = response.headers.get('content-type') || '';
    if (!type.includes('application/json')) {
      throw new Error(response.status === 403 ? 'Sem permissão para esta ação.' : `Resposta inesperada do servidor (${response.status}). Recarregue a página.`);
    }
    const payload = await response.json();
    if (!response.ok || payload.ok === false) throw new Error(payload.error || `Erro ${response.status}`);
    return payload;
  }

  // ------------------------------------------------------------------------------------------- abas
  const tabs = Array.from(root.querySelectorAll('.idf-tab'));
  function selectTab(tab, focus) {
    tabs.forEach((item) => {
      const selected = item === tab;
      item.setAttribute('aria-selected', selected ? 'true' : 'false');
      item.tabIndex = selected ? 0 : -1;
      byId(item.getAttribute('aria-controls')).classList.toggle('hidden', !selected);
    });
    if (focus) tab.focus();
    // No celular a barra de abas rola na horizontal: mantém a aba ativa visível.
    tab.parentElement.scrollLeft = Math.max(0, tab.offsetLeft - tab.parentElement.offsetLeft - 16);
    try { sessionStorage.setItem('idf-bases-tab', tab.dataset.tab); } catch (e) { /* armazenamento indisponível */ }
  }
  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => selectTab(tab));
    tab.addEventListener('keydown', (event) => {
      const delta = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
      if (!delta) return;
      event.preventDefault();
      selectTab(tabs[(index + delta + tabs.length) % tabs.length], true);
    });
  });
  try {
    const saved = sessionStorage.getItem('idf-bases-tab');
    const tab = tabs.find((item) => item.dataset.tab === saved);
    if (tab) selectTab(tab);
  } catch (e) { /* armazenamento indisponível */ }

  // ---------------------------------------------------------------------------------------- render
  function baseStats(base) {
    const parts = [];
    const add = (label, value) => parts.push(`<span>${esc(label)}: <b>${value}</b></span>`);
    const ano = state.data.ano;
    if (base.base === 'registro') {
      add(`RNC ${ano}`, fmt(base.rnc)); add(`AQ ${ano}`, fmt(base.aq));
      Object.entries(base.status || {}).forEach(([status, count]) => add(`RNC ${status}`, fmt(count)));
      if (base.duplicadas) add('RNC/AQ2 repetidos', fmt(base.duplicadas));
      if (base.sem_data) add('Sem data', fmt(base.sem_data));
    } else if (base.base === 'frequencia') {
      add(`Ocorrências ${ano}`, fmt(base.ano_total)); add('Qtd. reclamada (total)', fmt(base.qtd_total));
    } else if (base.base === 'producao') {
      add(`VINs ${ano}`, fmt(base.ano_total));
      if (base.ultima_data) add('Última liberação', esc(fmtDate(base.ultima_data)));
      if (base.sem_familia) add('Sem família', fmt(base.sem_familia));
    } else if (base.base === 'bom') {
      add('Fornecedores', fmt(base.fornecedores));
      const cols = (base.colunas || []).map((item) => item[0]);
      if (cols.length) add('Versões', esc(cols.join(', ')));
    } else if (base.base === 'fornecedor') {
      parts.push('<span>Somente certificações (contatos não são importados)</span>');
    }
    return parts.length ? `<div class="idf-stats">${parts.join('')}</div>` : dash;
  }

  function renderBases() {
    const modo = { substitui: 'Substitui a base', acumula: 'Acumula por VIN', versiona: 'Nova versão' };
    els.bases.innerHTML = state.data.bases.map((base) => {
      const last = base.ultima;
      return `<tr>
        <td class="font-semibold whitespace-nowrap">${esc(base.label)}</td>
        <td class="idf-file">${last ? `<span>${esc(last.arquivo)}</span>${last.avisos && last.avisos.length ? warnList(last.avisos) : ''}` : '<span class="badge badge-sm badge-warning whitespace-nowrap">Não importada</span>'}</td>
        <td class="whitespace-nowrap">${last ? `${esc(fmtDate(last.importado_em))}<div class="text-xs idf-muted">${esc(last.importado_por || '')}</div>` : dash}</td>
        <td class="num">${fmt(base.linhas)}</td>
        <td class="idf-conf">${baseStats(base)}</td>
        <td class="whitespace-nowrap text-xs idf-muted">${esc(modo[base.modo] || '')}</td>
      </tr>`;
    }).join('');
  }

  function renderProducao() {
    const rows = state.data.producao_mensal;
    const total = { nome: 'Total', T19: 0, T1E: 0, T1A: 0, chery: 0, 'UNI-T': 0, C928: 0, changan: 0, outras: 0, total: 0 };
    const keys = ['T19', 'T1E', 'T1A', 'chery', 'UNI-T', 'C928', 'changan', 'outras', 'total'];
    rows.forEach((row) => keys.forEach((key) => { total[key] += row[key] || 0; }));
    if (!total.total) {
      els.producao.innerHTML = messageRow(10, `Nenhum veículo produzido em ${esc(state.data.ano)}. Importe os relatórios de veículos produzidos.`);
      return;
    }
    const line = (row, cls) => `<tr class="${cls || ''}"><td class="font-semibold">${esc(row.nome)}</td>${keys.map((key) => {
      const value = row[key] || 0;
      const strong = key === 'chery' || key === 'changan' || key === 'total';
      return `<td class="num ${strong ? 'font-semibold' : ''}">${value ? fmt(value) : '<span class="idf-muted">0</span>'}</td>`;
    }).join('')}</tr>`;
    els.producao.innerHTML = rows.map((row) => line(row)).join('') + line(total, 'is-total');
  }

  function renderCarteira() {
    const items = state.data.carteira;
    els.countCarteira.textContent = fmt(items.length);
    if (!items.length) {
      els.carteira.innerHTML = messageRow(5, 'Carteira vazia. Importe a LISTA_IDF.csv.');
      return;
    }
    els.carteira.innerHTML = items.map((item) => `<tr>
      <td class="font-semibold whitespace-nowrap">${esc(item.nome)}</td>
      <td class="text-xs">${item.arquivo ? esc(item.arquivo) : dash}</td>
      <td class="num">${item.itens_bom ? fmt(item.itens_bom) : '<span class="badge badge-sm badge-warning">Sem BOM</span>'}</td>
      <td class="num">${fmt(item.rnc_ano)}</td>
      <td>${item.certificacoes.length ? item.certificacoes.map((c) => `<span class="badge badge-sm badge-outline mr-1">${esc(c)}</span>`).join('')
        : (item.no_cadastro ? '<span class="text-xs idf-muted">Sem IATF/ISO no cadastro</span>' : '<span class="badge badge-sm badge-ghost">Não localizado no cadastro</span>')}</td>
    </tr>`).join('');
  }

  function supplierOptions(selected) {
    return ['<option value="">— Selecione —</option>',
      `<option value="__NENHUM__" ${selected === '__NENHUM__' ? 'selected' : ''}>Não pertence à carteira</option>`]
      .concat(state.data.carteira.map((item) => `<option value="${esc(item.chave)}" ${item.chave === selected ? 'selected' : ''}>${esc(item.nome)}</option>`))
      .join('');
  }

  function renderCorrespondencias() {
    const items = state.data.correspondencias;
    // Pendentes: sem correspondência ou automática ainda não conferida (manual, inclusive "fora da carteira", não conta).
    const pending = items.filter((item) => !item.tipo || item.tipo === 'auto').length;
    els.countPendentes.textContent = fmt(pending);
    els.countPendentes.className = `badge badge-sm ${pending ? 'badge-warning' : 'badge-ghost'}`;
    if (!items.length) {
      els.corr.innerHTML = messageRow(4, 'Todos os nomes das bases correspondem exatamente à carteira.');
      return;
    }
    const nameByKey = Object.fromEntries(state.data.carteira.map((item) => [item.chave, item.nome]));
    els.corr.innerHTML = items.map((item, index) => {
      const outside = item.tipo === 'alias' && !item.chave;
      const [label, tone] = outside ? ['Manual: fora da carteira', 'badge-ghost'] : (TIPO_LABEL[item.tipo] || TIPO_LABEL['']);
      const bases = Object.entries(item.bases).map(([base, count]) => `<span class="badge badge-sm badge-ghost mr-1">${esc(BASE_SHORT[base] || base)} ${fmt(count)}</span>`).join('');
      const action = canEdit
        ? `<div class="flex flex-wrap items-center gap-2">
            <select class="select select-bordered select-xs max-w-[16rem]" data-corr-select="${index}" aria-label="Fornecedor da carteira para ${esc(item.nome)}">${supplierOptions(outside ? '__NENHUM__' : item.chave)}</select>
            <button type="button" class="btn btn-xs btn-primary" data-corr-save="${index}">Salvar</button>
            ${item.alias_manual ? `<button type="button" class="btn btn-xs btn-ghost" data-corr-remove="${index}" title="Volta para a correspondência automática">Remover manual</button>` : ''}
          </div>`
        : (item.chave ? esc(nameByKey[item.chave] || item.chave) : dash);
      return `<tr>
        <td class="font-semibold">${esc(item.nome)}</td>
        <td class="whitespace-nowrap">${bases}</td>
        <td class="whitespace-nowrap"><span class="badge badge-sm ${tone}">${label}</span>${item.chave ? `<div class="text-xs idf-muted mt-1">→ ${esc(nameByKey[item.chave] || item.chave)}</div>` : ''}</td>
        <td>${action}</td>
      </tr>`;
    }).join('');
  }

  function renderHistorico() {
    const items = state.data.lotes;
    if (!items.length) {
      els.historico.innerHTML = messageRow(9, 'Nenhuma importação registrada.');
      return;
    }
    els.historico.innerHTML = items.map((item) => {
      const [label, tone] = STATUS_BADGE[item.status] || [item.status, 'badge-ghost'];
      return `<tr>
        <td class="whitespace-nowrap">${esc(fmtDate(item.importado_em))}</td>
        <td class="whitespace-nowrap">${esc(item.base_label)}</td>
        <td class="max-w-[20rem] break-all">${esc(item.arquivo)}</td>
        <td><span class="badge badge-sm ${tone}">${esc(label)}</span>${item.mensagem ? `<div class="text-xs idf-muted mt-1">${esc(item.mensagem)}</div>` : ''}</td>
        <td class="num">${fmt(item.linhas_aceitas)}</td>
        <td class="num">${fmt(item.linhas_rejeitadas)}</td>
        <td class="num">${fmt(item.duplicadas)}</td>
        <td class="whitespace-nowrap">${esc(item.importado_por || '')}</td>
        <td>${warnList(item.avisos)}</td>
      </tr>`;
    }).join('');
  }

  function renderYears() {
    const current = els.ano.value;
    const years = new Set((state.data.anos || []).map(String));
    years.add(String(state.data.ano));
    els.ano.innerHTML = Array.from(years).sort().reverse().map((year) => `<option value="${esc(year)}">${esc(year)}</option>`).join('');
    els.ano.value = current && years.has(current) ? current : String(state.data.ano);
  }

  async function load() {
    const token = ++state.request;
    els.refresh.disabled = true;
    try {
      const url = new URL(root.dataset.resumoUrl, window.location.origin);
      url.searchParams.set('ano', els.ano.value);
      const data = await fetchJson(url.pathname + url.search);
      if (token !== state.request) return;
      state.data = data;
      renderYears(); renderBases(); renderProducao(); renderCarteira(); renderCorrespondencias(); renderHistorico();
    } catch (error) {
      if (token !== state.request) return;
      const html = `<i class="bi bi-exclamation-triangle mr-1" aria-hidden="true"></i>${esc(error.message)}`;
      els.bases.innerHTML = messageRow(6, html, 'text-error');
      [els.producao, els.carteira, els.corr, els.historico].forEach((body) => { body.innerHTML = messageRow(10, html, 'text-error'); });
      window.showToast && window.showToast('error', error.message);
    } finally {
      if (token === state.request) els.refresh.disabled = false;
    }
  }

  // -------------------------------------------------------------------------------------- importação
  function renderImportResults(results) {
    els.importBox.classList.remove('hidden');
    els.importBody.innerHTML = results.map((item) => {
      const [label, tone] = STATUS_BADGE[item.status] || [item.status, 'badge-ghost'];
      return `<tr>
        <td class="max-w-[18rem] break-all font-semibold">${esc(item.arquivo)}</td>
        <td class="whitespace-nowrap">${item.base_label ? esc(item.base_label) : dash}</td>
        <td><span class="badge badge-sm ${tone} whitespace-nowrap">${esc(label)}</span></td>
        <td>${esc(item.mensagem || '')}${item.avisos && item.avisos.length ? warnList(item.avisos) : ''}</td>
        <td class="num">${fmt(item.linhas_aceitas)}</td>
        <td class="num">${fmt(item.linhas_rejeitadas)}</td>
        <td class="num">${fmt(item.duplicadas)}</td>
      </tr>`;
    }).join('');
  }

  async function sendFiles(files, confirmed) {
    const form = new FormData();
    files.forEach((file) => form.append('files', file, file.name));
    (confirmed || []).forEach((name) => form.append('confirmar', name));
    return fetchJson(root.dataset.importUrl, { method: 'POST', body: form });
  }

  function setBusy(busy) {
    state.busy = busy;
    if (!els.importLabel) return;
    els.importLabel.disabled = busy;
    els.importLabel.querySelector('span').textContent = busy ? 'Importando...' : 'Importar arquivos';
    els.files.disabled = busy;
  }

  async function importFiles(files) {
    if (!files.length || state.busy) return;
    setBusy(true);
    try {
      let { resultados: results } = await sendFiles(files);
      const pending = results.filter((item) => item.status === 'confirmar');
      if (pending.length) {
        renderImportResults(results);
        const lines = pending.map((item) => `• ${item.arquivo}: ${item.mensagem}`).join('\n');
        const ok = await window.confirmDialog(`Estes arquivos têm bem menos linhas que a base atual e vão substituí-la:\n${lines}\n\nConfirmar a substituição?`);
        if (ok) {
          const names = pending.map((item) => item.arquivo);
          const retry = await sendFiles(files.filter((file) => names.includes(file.name)), names);
          const byName = Object.fromEntries(retry.resultados.map((item) => [item.arquivo, item]));
          results = results.map((item) => byName[item.arquivo] || item);
        }
      }
      renderImportResults(results);
      const errors = results.filter((item) => item.status === 'erro').length;
      const done = results.filter((item) => item.status === 'ok').length;
      if (errors) window.showToast('warning', `${done} arquivo(s) importado(s), ${errors} com erro.`, 5000);
      else if (done) window.showToast('success', `${done} arquivo(s) importado(s).`);
      else window.showToast('warning', 'Nenhuma base foi alterada.');
      await load();
    } catch (error) {
      window.showToast('error', error.message, 6000);
    } finally {
      setBusy(false);
      if (els.files) els.files.value = '';
    }
  }

  async function saveCorrespondence(index, remove) {
    const item = state.data.correspondencias[index];
    if (!item) return;
    const select = root.querySelector(`[data-corr-select="${index}"]`);
    const fornecedor = remove ? '' : (select ? select.value : '');
    if (!remove && !fornecedor) {
      window.showToast('warning', 'Selecione um fornecedor da carteira ou "Não pertence à carteira".');
      return;
    }
    try {
      await fetchJson(root.dataset.aliasUrl, {
        method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ nome: item.nome, fornecedor }),
      });
      window.showToast('success', fornecedor ? 'Correspondência salva.' : 'Correspondência manual removida.');
      await load();
    } catch (error) {
      window.showToast('error', error.message);
    }
  }

  els.refresh.addEventListener('click', load);
  els.ano.addEventListener('change', load);
  els.importClose.addEventListener('click', () => els.importBox.classList.add('hidden'));
  if (els.importLabel && els.files) els.importLabel.addEventListener('click', () => { if (!state.busy) els.files.click(); });
  if (els.files) els.files.addEventListener('change', () => importFiles(Array.from(els.files.files || [])));
  els.corr.addEventListener('click', (event) => {
    const save = event.target.closest('[data-corr-save]');
    const remove = event.target.closest('[data-corr-remove]');
    if (save) saveCorrespondence(Number(save.dataset.corrSave), false);
    if (remove) saveCorrespondence(Number(remove.dataset.corrRemove), true);
  });

  load();
})();
