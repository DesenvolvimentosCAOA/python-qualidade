(function(){
  const root = document.getElementById('sqe-relatorios-root');
  if (!root) return;
  let apiUrl = root.dataset.apiUrl;
  if (!apiUrl || apiUrl === 'None' || apiUrl === 'null'){
    apiUrl = '/sqe/administrativo/registros/data';
  }
  const translateUrl = root.dataset.translateUrl || '';
  const statusUrl = root.dataset.statusUrl || '/sqe/administrativo/relatorios/status';
  const pendenciaStatusUrl = root.dataset.pendenciaStatusUrl || '/sqe/reclamacoes/pendencias/status';
  const markDownloadedUrlTemplate = root.dataset.markDownloadedUrlTemplate || '/sqe/administrativo/relatorios/__RID__/mark-downloaded';
  const $ = (id) => document.getElementById(id);
  const tbody = $('rel-tbody');
  const inpBusca = $('rel-busca');
  const selPageSize = $('rel-page-size');
  const tipoBar = $('rel-tipo-bar');
  const selMarca = $('rel-marca');
  const btnClear = $('rel-clear');
  const btnPrev = $('rel-prev');
  const btnNext = $('rel-next');
  const lblPage = $('rel-page-label');
  const lblPageInfo = $('rel-page-info');
  const dlProgressWrap = $('dl-progress-wrap');
  const dlProgressBar = $('dl-progress');
  const dlProgressLabel = $('dl-progress-label');
  const COLSPAN = 7;

  let page = 1;
  let perPage = parseInt((selPageSize && selPageSize.value) || '20', 10);
  let total = 0;
  let token = 0;
  let sortKey = '';
  let sortDir = 'asc';
  let currentTipo = 'Todos';
  let currentMarca = '';
  const reportStatusById = new Map();
  const pendenciaStatusByBqr = new Map();

  function notify(kind, message){
    if (typeof window.showToast === 'function') { window.showToast(kind, message); return; }
    console.warn(String(message || ''));
  }

  function esc(value){
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function getPartName(item){ return String((item && (item.part_name_eng || item.part_name)) || ''); }

  function updateDownloadProgress(percent, text){
    const safePercent = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
    if (dlProgressWrap) dlProgressWrap.classList.remove('hidden');
    if (dlProgressBar) dlProgressBar.value = safePercent;
    if (dlProgressLabel) dlProgressLabel.textContent = text ? `${text} ${Math.round(safePercent)}%` : `${Math.round(safePercent)}%`;
  }
  function hideDownloadProgress(){
    if (dlProgressWrap) dlProgressWrap.classList.add('hidden');
    if (dlProgressBar) dlProgressBar.value = 0;
    if (dlProgressLabel) dlProgressLabel.textContent = '0%';
  }

  // DD/MM/YYYY (com hora quando houver) sem converter fuso: o valor salvo já é horário de Brasília.
  function fmtDateBR(value, withTime){
    const raw = String(value || '').trim();
    if (!raw) return '';
    const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/);
    if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}${withTime && iso[4] ? ` ${iso[4]}:${iso[5]}` : ''}`;
    const br = raw.match(/^(\d{2}\/\d{2}\/\d{4})(?:\s+(\d{2}):(\d{2}))?/);
    if (br) return `${br[1]}${withTime && br[2] ? ` ${br[2]}:${br[3]}` : ''}`;
    return raw;
  }

  const TIPO_TONES = { 'REPOSIÇÃO': 'badge-warning', 'MELHORIA': 'badge-info', 'SUB-PARTES': 'badge-secondary', 'SUB PARTES': 'badge-secondary' };
  function tipoBadge(tipo){
    const t = String(tipo || '').toUpperCase();
    return t ? `<span class="badge badge-sm ${TIPO_TONES[t] || 'badge-ghost'} rq-type">${esc(t)}</span>` : '';
  }

  function chip(label, active, tone, icon, title){
    return `<span class="rq-chip tone-${tone}${active ? ' is-on' : ''}" title="${esc(title || '')}"><i class="bi ${icon}" aria-hidden="true"></i>${esc(label)}</span>`;
  }

  function isRegistroCancelado(item){
    return String((item && item.status_registro) || '').trim().toUpperCase() === 'CANCELADO';
  }

  function emptyRow(icon, message, isError){
    return `<tr><td colspan="${COLSPAN}" class="rq-empty${isError ? ' is-error' : ''}"><i class="bi ${icon}" aria-hidden="true"></i>${message}${isError ? '<div class="mt-2"><button type="button" class="btn btn-xs btn-outline" data-action="retry"><i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Tentar novamente</button></div>' : ''}</td></tr>`;
  }

  function showLoadError(msg){
    if (tbody) tbody.innerHTML = emptyRow('bi-exclamation-triangle', esc(msg || 'Erro ao carregar'), true);
    if (lblPage) lblPage.textContent = '';
    if (btnPrev) btnPrev.disabled = true;
    if (btnNext) btnNext.disabled = true;
  }

  async function fetchReportStatuses(items){
    const ids = (items || []).map((it)=>Number(it && it.id || 0)).filter((v)=>v > 0);
    if (!ids.length) return;
    ids.forEach((rid)=>{
      const key = String(rid);
      if (!reportStatusById.has(key)){
        reportStatusById.set(key, { generated: false, downloaded: false, generated_at: '', downloaded_at: '' });
      }
    });
    try{
      const u = new URL(statusUrl, window.location.origin);
      u.searchParams.set('ids', ids.join(','));
      const res = await fetch(u.toString(), { headers: { 'Accept':'application/json' }, credentials: 'same-origin' });
      const data = await res.json().catch(()=>({ ok:false }));
      if (!res.ok || !data || !data.ok) return;
      const statuses = data.statuses || {};
      ids.forEach((rid)=>{
        const raw = statuses[String(rid)] || {};
        reportStatusById.set(String(rid), {
          generated: !!raw.generated,
          downloaded: !!raw.downloaded,
          generated_at: raw.generated_at || '',
          downloaded_at: raw.downloaded_at || '',
        });
      });
    }catch(_){
      // Não bloqueia: a lista aparece mesmo se o status falhar.
    }
  }

  async function fetchPendenciaStatuses(items){
    const bqrs = Array.from(new Set((items || []).map((it)=>String(it && it.bqr || '').trim()).filter(Boolean)));
    if (!bqrs.length) return;
    bqrs.forEach((bqr)=>{
      if (!pendenciaStatusByBqr.has(bqr)){
        pendenciaStatusByBqr.set(bqr, { has_open: false, status: '', resumo: '' });
      }
    });
    try{
      const u = new URL(pendenciaStatusUrl, window.location.origin);
      u.searchParams.set('bqrs', bqrs.join(','));
      const res = await fetch(u.toString(), { headers: { 'Accept':'application/json' }, credentials: 'same-origin' });
      const data = await res.json().catch(()=>({ ok:false }));
      if (!res.ok || !data || !data.ok) return;
      const statuses = data.statuses || {};
      bqrs.forEach((bqr)=>{
        const raw = statuses[bqr] || {};
        pendenciaStatusByBqr.set(bqr, { has_open: !!raw.has_open, status: raw.status || '', resumo: raw.resumo || '' });
      });
    }catch(_){
      // Não bloqueia.
    }
  }

  function hasFilters(){
    return !!((inpBusca && inpBusca.value.trim()) || currentMarca || currentTipo !== 'Todos');
  }

  function renderRows(items){
    if (!tbody) return;
    if (!items || !items.length){
      tbody.innerHTML = emptyRow('bi-inbox', hasFilters() ? 'Nenhum ID encontrado com estes filtros.' : 'Nenhum ID emitido.', false);
      return;
    }
    tbody.innerHTML = items.map(it => {
      const status = reportStatusById.get(String(it.id)) || { generated: false, downloaded: false, generated_at: '', downloaded_at: '' };
      const canceled = isRegistroCancelado(it);
      const pendencia = pendenciaStatusByBqr.get(String(it.bqr || '').trim()) || { has_open: false, status: '', resumo: '' };
      const generatedTitle = status.generated ? `Gerado em ${fmtDateBR(status.generated_at, true) || 'momento não registrado'}` : 'Relatório ainda não foi gerado';
      const downloadedTitle = status.downloaded ? `Baixado em ${fmtDateBR(status.downloaded_at, true) || 'momento não registrado'}` : 'Relatório ainda não foi baixado';
      const chips = canceled
        ? chip('Cancelado', true, 'error', 'bi-x-circle', 'ID cancelado: geração bloqueada')
        : [
            chip(status.generated ? 'Gerado' : 'Não gerado', status.generated, 'success', status.generated ? 'bi-check2-circle' : 'bi-circle', generatedTitle),
            status.downloaded ? chip('Baixado', true, 'info', 'bi-download', downloadedTitle) : '',
            pendencia.has_open ? chip('Pendência', true, 'warning', 'bi-flag', pendencia.resumo || 'Pendência aberta') : '',
          ].join('');
      const action = canceled
        ? '<button type="button" class="btn btn-xs btn-disabled" disabled title="ID cancelado: geração bloqueada"><i class="bi bi-slash-circle" aria-hidden="true"></i>Gerar</button>'
        : `<button type="button" class="btn btn-xs ${status.generated ? 'btn-outline' : 'btn-primary'} flex-nowrap gap-1 whitespace-nowrap btn-select" data-id="${esc(it.id)}" data-cancelado="0" aria-label="${status.generated ? 'Gerar novamente' : 'Gerar'} relatório do ${esc(it.bqr)}"><i class="bi ${status.generated ? 'bi-arrow-repeat' : 'bi-file-earmark-plus'}" aria-hidden="true"></i>${status.generated ? 'Regerar' : 'Gerar'}</button>`;
      return `<tr class="${canceled ? 'is-muted' : ''}">
        <td class="rq-col-action">${action}</td>
        <td><span class="rq-mono">${esc(it.bqr || '—')}</span><span class="rq-sub">${tipoBadge(it.tipo_id)}${it.marca ? ` ${esc(it.marca)}` : ''}</span></td>
        <td><div class="rq-chips">${chips}</div></td>
        <td class="whitespace-nowrap">${esc(fmtDateBR(it.data) || '—')}</td>
        <td><span class="rq-mono">${esc(it.part_number || '—')}</span><span class="rq-sub rq-clamp" title="${esc(getPartName(it))}">${esc(getPartName(it))}</span></td>
        <td><span class="rq-clamp" title="${esc(it.modelo)}">${esc(it.modelo || '—')}</span></td>
        <td class="rq-col-num rq-sub">${esc(it.id)}</td>
      </tr>`;
    }).join('');
  }

  function populateMarcaOptions(list, current){
    if (!selMarca) return;
    const currentValue = String(current || '').trim();
    const values = Array.from(new Set((list || []).map((value) => String(value || '').trim()).filter(Boolean))).sort((a, b) => a.localeCompare(b));
    selMarca.innerHTML = ['<option value="">Todas as marcas</option>', ...values.map((value) => `<option value="${esc(value)}">${esc(value)}</option>`)].join('');
    if (currentValue && values.includes(currentValue)) {
      selMarca.value = currentValue;
    } else {
      selMarca.value = '';
      currentMarca = '';
    }
  }

  function parseDate(val){
    if (val == null) return 0;
    if (typeof val === 'number') return val;
    const s = String(val).trim();
    const m = s.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
    if (m){
      return new Date(parseInt(m[3],10), parseInt(m[2],10)-1, parseInt(m[1],10)).getTime();
    }
    const d = new Date(s); return isNaN(d)?0:d.getTime();
  }

  function sortItems(items){
    if (!sortKey) return items;
    const dir = sortDir === 'desc' ? -1 : 1;
    const key = sortKey;
    return [...items].sort((a,b)=>{
      let va = a[key]; let vb = b[key];
      if (key==='id'){ va = Number(va)||0; vb = Number(vb)||0; return (va - vb)*dir; }
      if (key==='data'){ return (parseDate(va) - parseDate(vb))*dir; }
      va = (va==null? '': String(va).toLowerCase());
      vb = (vb==null? '': String(vb).toLowerCase());
      if (va<vb) return -1*dir; if (va>vb) return 1*dir; return 0;
    });
  }

  async function refresh(){
    const myToken = ++token;
    if (btnClear) btnClear.classList.toggle('hidden', !hasFilters());
    if (tbody) tbody.setAttribute('aria-busy', 'true');
    const q = (inpBusca && inpBusca.value) || '';
    const u = new URL(apiUrl, window.location.origin);
    u.searchParams.set('page', String(page));
    u.searchParams.set('per_page', String(perPage));
    if (q) u.searchParams.set('q', q);
    if (currentTipo && currentTipo !== 'Todos') u.searchParams.set('tipo', currentTipo);
    if (currentMarca) u.searchParams.set('marca', currentMarca);
    if (sortKey === 'data'){
      u.searchParams.set('sort_by', 'data');
      u.searchParams.set('sort_dir', sortDir === 'desc' ? 'desc' : 'asc');
    }
    try{
      const ctrl = new AbortController();
      const t = setTimeout(()=>ctrl.abort(), 15000);
      const res = await fetch(u.toString(), { headers: { 'Accept':'application/json' }, credentials: 'same-origin', signal: ctrl.signal });
      clearTimeout(t);
      const ct = (res.headers.get('Content-Type')||'').toLowerCase();
      if (token !== myToken) return;
      if (!res.ok){
        showLoadError(`Erro ao carregar (HTTP ${res.status})`);
        return;
      }
      if (ct.indexOf('application/json') === -1){
        // Provável redirecionamento para o login (HTML).
        showLoadError('Sessão expirada. Faça login e tente novamente.');
        return;
      }
      let data = null;
      try{ data = await res.json(); }
      catch(e){ showLoadError('Resposta inválida do servidor.'); return; }
      if (token !== myToken) return;
      total = data.total || 0;
      const items = (sortKey && sortKey !== 'data') ? sortItems(data.items || []) : (data.items || []);
      await Promise.all([fetchReportStatuses(items), fetchPendenciaStatuses(items)]);
      if (token !== myToken) return;
      populateMarcaOptions(data && data.filters ? data.filters.marcas : [], currentMarca);
      renderRows(items);
      const start = total ? ((page-1)*perPage + 1) : 0;
      const end = Math.min(total, page*perPage);
      const pages = Math.max(1, Math.ceil(total / perPage));
      if (lblPage) lblPage.textContent = total ? `Mostrando ${start}–${end} de ${total.toLocaleString('pt-BR')} ID(s)` : 'Nenhum ID na seleção';
      if (lblPageInfo) lblPageInfo.textContent = `Página ${page} de ${pages}`;
      if (btnPrev) btnPrev.disabled = page <= 1;
      if (btnNext) btnNext.disabled = page*perPage >= total;
    }catch(e){
      if (token !== myToken) return;
      if (e && e.name === 'AbortError') showLoadError('Tempo esgotado. Tente novamente.');
      else showLoadError('Erro ao carregar. Verifique sua conexão ou login.');
    }finally{
      if (token === myToken && tbody) tbody.setAttribute('aria-busy', 'false');
    }
  }

  function setTipo(value){
    currentTipo = value || 'Todos';
    if (tipoBar) tipoBar.querySelectorAll('[data-tipo]').forEach((button) => button.setAttribute('aria-pressed', String(button.dataset.tipo === currentTipo)));
  }

  // Busca com espera curta
  let tId = null;
  if (inpBusca){
    inpBusca.addEventListener('input', function(){
      page = 1; clearTimeout(tId); tId = setTimeout(refresh, 250);
    });
  }
  if (selPageSize){
    selPageSize.addEventListener('change', function(){
      perPage = parseInt(selPageSize.value||'20',10); page = 1; refresh();
    });
  }
  if (tipoBar){
    tipoBar.addEventListener('click', function(ev){
      const button = ev.target.closest('[data-tipo]');
      if (!button || button.dataset.tipo === currentTipo) return;
      setTipo(button.dataset.tipo); page = 1; refresh();
    });
  }
  if (selMarca){
    selMarca.addEventListener('change', function(){
      currentMarca = selMarca.value || ''; page = 1; refresh();
    });
  }
  if (btnClear){
    btnClear.addEventListener('click', function(){
      if (inpBusca) inpBusca.value = '';
      currentMarca = ''; if (selMarca) selMarca.value = '';
      setTipo('Todos'); page = 1; refresh();
      if (inpBusca) inpBusca.focus();
    });
  }
  if (btnPrev) btnPrev.addEventListener('click', function(){ if (page>1){ page--; refresh(); } });
  if (btnNext) btnNext.addEventListener('click', function(){ if (page*perPage < total){ page++; refresh(); } });

  // Ordenação
  function setupSorting(){
    const ths = document.querySelectorAll('#sqe-relatorios-root thead th[data-sort]');
    ths.forEach(th=>{
      const button = th.querySelector('.rq-sort') || th;
      button.addEventListener('click', ()=>{
        const key = th.getAttribute('data-sort') || '';
        if (!key) return;
        if (sortKey === key){ sortDir = (sortDir === 'asc') ? 'desc' : 'asc'; }
        else { sortKey = key; sortDir = 'asc'; }
        refresh();
        ths.forEach(x=>{
          const span = x.querySelector('.material-icons');
          const active = x === th;
          x.setAttribute('aria-sort', active ? (sortDir === 'asc' ? 'ascending' : 'descending') : 'none');
          if (!span) return;
          span.textContent = active ? (sortDir === 'asc' ? 'arrow_upward' : 'arrow_downward') : 'unfold_more';
        });
      });
    });
  }
  setupSorting();

  // Modal de geração
  const modal = $('modal-relatorio');
  const modalTitle = $('modal-rel-title');
  const modalSubtitle = $('modal-rel-subtitle');
  const sumDiv = $('relatorio-summary');
  const btnGerar = $('btn-gerar-relatorio');
  const formDefeito = $('form-defeito');
  const formDifOkng = $('form-dif-okng');
  const wrapResAba = $('wrap-res-aba');
  const formResAba = $('form-res-aba');
  const FIELDS = [
    { field: formDefeito, edit: $('btn-edit-defeito'), translate: $('btn-traduz-defeito') },
    { field: formDifOkng, edit: $('btn-edit-dif'), translate: $('btn-traduz-dif') },
    { field: formResAba, edit: $('btn-edit-aba'), translate: $('btn-traduz-aba'), wrap: wrapResAba },
  ];
  let selectedItem = null;

  function syncGenerateButtonState(){
    if (!btnGerar) return;
    const blocked = isRegistroCancelado(selectedItem);
    btnGerar.disabled = blocked;
    btnGerar.title = blocked ? 'Não é permitido gerar relatório para ID cancelado.' : '';
  }

  function buildSummary(it){
    const facts = [
      ['Tipo', it.tipo_id],
      ['Data', fmtDateBR(it.data)],
      ['Veículo', [it.marca, it.modelo].filter(Boolean).join(' ')],
      ['Part Number', it.part_number],
      ['Qtde', it.qtde],
      ['Colaborador', it.colaborador],
    ].filter(([, value]) => String(value == null ? '' : value).trim());
    return facts.map(([label, value]) => `<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`).join('');
  }

  function setEditable(entry, editable){
    if (!entry.field) return;
    entry.field.readOnly = !editable;
    if (entry.edit) {
      entry.edit.setAttribute('aria-pressed', String(editable));
      entry.edit.classList.toggle('btn-active', editable);
    }
  }

  async function translateText(text){
    if (!translateUrl) throw new Error('Tradução indisponível');
    const res = await fetch(translateUrl, {
      method: 'POST', headers: { 'Content-Type':'application/json', 'Accept':'application/json' },
      body: JSON.stringify({ text, source: 'pt', target: 'en' })
    });
    const data = await res.json().catch(()=>({ ok:false }));
    if (!res.ok || !data.ok) throw new Error(data && data.error ? data.error : `Erro ao traduzir (HTTP ${res.status})`);
    return data.text_translated || '';
  }

  // Traduz o conteúdo atual da caixa (ignora se o texto mudou durante a tradução).
  async function translateField(button, field){
    if (button.disabled || !field.value.trim()) return;
    const text = field.value;
    const label = button.innerHTML;
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    button.innerHTML = '<span class="loading loading-spinner loading-xs"></span> Traduzindo';
    try {
      const out = await translateText(text);
      if (field.value === text) field.value = out;
    } catch (e) {
      notify('error', e.message || 'Erro ao traduzir.');
    } finally {
      button.disabled = false;
      button.removeAttribute('aria-busy');
      button.innerHTML = label;
    }
  }

  FIELDS.forEach((entry) => {
    if (entry.edit && entry.field) {
      entry.edit.addEventListener('click', () => {
        setEditable(entry, entry.field.readOnly);
        if (!entry.field.readOnly) entry.field.focus();
      });
    }
    if (entry.translate && entry.field) {
      entry.translate.addEventListener('click', () => {
        if (entry.wrap && entry.wrap.classList.contains('hidden')) return;
        translateField(entry.translate, entry.field);
      });
    }
  });

  async function openReport(id, trigger){
    if (trigger) trigger.disabled = true;
    try{
      const url = new URL(`/sqe/administrativo/registros/${id}/detail`, window.location.origin);
      const ctrl = new AbortController();
      const t = setTimeout(()=>ctrl.abort(), 15000);
      const res = await fetch(url.toString(), { headers: { 'Accept':'application/json' }, credentials: 'same-origin', signal: ctrl.signal });
      clearTimeout(t);
      const ct = (res.headers.get('Content-Type')||'').toLowerCase();
      let data = null;
      try{ data = await res.json(); }catch(_){ data = null; }
      if (!res.ok || !data || !data.ok || ct.indexOf('application/json') === -1){
        notify('error', (data && data.error) ? data.error : (ct.indexOf('application/json')===-1 ? 'Sessão expirada. Faça login.' : `Erro ao obter detalhes (HTTP ${res.status})`));
        return;
      }
      selectedItem = data.item || null;
    }catch(e){
      notify('error', 'Não foi possível carregar os dados do ID.');
      return;
    }finally{
      if (trigger) trigger.disabled = false;
    }
    if (!selectedItem) return;
    if (isRegistroCancelado(selectedItem)){
      notify('warning', 'Não é permitido gerar relatório para ID cancelado.');
      return;
    }
    if (modalTitle) modalTitle.textContent = selectedItem.bqr ? String(selectedItem.bqr) : `ID ${id}`;
    if (modalSubtitle) modalSubtitle.textContent = getPartName(selectedItem);
    if (sumDiv) sumDiv.innerHTML = buildSummary(selectedItem);

    // Campos começam com o texto do ID, somente leitura.
    if (formDefeito) formDefeito.value = selectedItem.descricao_problema ? String(selectedItem.descricao_problema) : '';
    if (formDifOkng) formDifOkng.value = selectedItem.diferenca_okng ? String(selectedItem.diferenca_okng) : '';
    // Resultado ABA só aparece quando teste_aba é "sim".
    const testeAbaRaw = selectedItem.teste_aba ? String(selectedItem.teste_aba).trim().toLowerCase() : '';
    const showResAba = (testeAbaRaw === 'sim' || testeAbaRaw === 'yes' || testeAbaRaw === 'true');
    if (wrapResAba) wrapResAba.classList.toggle('hidden', !showResAba);
    if (formResAba) formResAba.value = selectedItem.resultado_aba ? String(selectedItem.resultado_aba) : '';
    FIELDS.forEach((entry) => setEditable(entry, false));
    hideDownloadProgress();
    syncGenerateButtonState();
    if (modal && modal.showModal) modal.showModal();
  }

  if (tbody){
    tbody.addEventListener('click', function(ev){
      if (ev.target.closest('[data-action="retry"]')) { refresh(); return; }
      const btn = ev.target.closest('.btn-select');
      if (!btn) return;
      const id = parseInt(btn.getAttribute('data-id')||'0',10);
      if (!id) return;
      if (String(btn.getAttribute('data-cancelado') || '') === '1'){
        notify('warning', 'Não é permitido gerar relatório para ID cancelado.');
        return;
      }
      openReport(id, btn);
    });
  }

  function parseFilenameFromHeader(disposition){
    if (!disposition) return null;
    const m = /filename\*?=([^;]+)/i.exec(disposition);
    if (!m) return null;
    let v = m[1].trim();
    v = v.replace(/^UTF-8''/i,'');
    v = v.replace(/^"|"$/g,'');
    try{ return decodeURIComponent(v); }catch(_){ return v; }
  }

  async function downloadBlobWithProgress(url, fetchOptions, fallbackName){
    updateDownloadProgress(5, 'Preparando');
    const response = await fetch(url, { credentials: 'same-origin', ...fetchOptions });
    if (!response.ok){
      let msg = `Erro ao gerar (HTTP ${response.status})`;
      try{ const j = await response.json(); if (j && j.error) msg = j.error; }catch(_){}
      throw new Error(msg);
    }
    const totalBytes = Number(response.headers.get('Content-Length') || 0);
    let blob = null;
    if (response.body && typeof response.body.getReader === 'function') {
      const reader = response.body.getReader();
      const chunks = [];
      let loaded = 0;
      let chunkCount = 0;
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        chunks.push(value);
        loaded += value.byteLength;
        chunkCount += 1;
        const percent = totalBytes > 0 ? (10 + ((loaded / totalBytes) * 85)) : Math.min(95, 10 + (chunkCount * 7));
        updateDownloadProgress(percent, 'Baixando');
      }
      blob = new Blob(chunks, { type: response.headers.get('Content-Type') || 'application/octet-stream' });
    } else {
      updateDownloadProgress(80, 'Preparando arquivo');
      blob = await response.blob();
    }
    updateDownloadProgress(100, 'Concluído');
    const a = document.createElement('a');
    const urlBlob = URL.createObjectURL(blob);
    a.href = urlBlob;
    a.download = parseFilenameFromHeader(response.headers.get('Content-Disposition')) || fallbackName;
    document.body.appendChild(a);
    a.click();
    setTimeout(()=>{ URL.revokeObjectURL(urlBlob); a.remove(); hideDownloadProgress(); }, 800);
    return response;
  }

  if (btnGerar){
    btnGerar.addEventListener('click', async function(){
      if (!selectedItem || !selectedItem.id){
        notify('warning', 'Selecione um ID primeiro.'); return;
      }
      if (isRegistroCancelado(selectedItem)){
        notify('warning', 'Não é permitido gerar relatório para ID cancelado.');
        return;
      }
      const selectedRid = Number(selectedItem.id || 0);
      const payload = {
        descricao_problema: (formDefeito && formDefeito.value) || '',
        diferenca_okng: (formDifOkng && formDifOkng.value) || '',
        resultado_aba: formResAba && !wrapResAba.classList.contains('hidden') ? (formResAba.value || '') : ''
      };
      try{
        btnGerar.disabled = true;
        const reportResponse = await downloadBlobWithProgress(
          `/sqe/administrativo/relatorios/${selectedItem.id}/xlsx`,
          {
            method: 'POST',
            headers: { 'Content-Type':'application/json', 'Accept': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' },
            body: JSON.stringify(payload),
          },
          `report_${selectedItem.bqr||selectedItem.id}.xlsx`,
        );

        const hasVideos = String(reportResponse.headers.get('X-Has-Videos') || '').trim() === '1';
        if (hasVideos) {
          const videosUrl = reportResponse.headers.get('X-Videos-Download-Url') || `/sqe/administrativo/relatorios/${selectedItem.id}/videos-zip`;
          await downloadBlobWithProgress(
            videosUrl,
            { method: 'GET', headers: { 'Accept': 'application/zip' } },
            `report_${selectedItem.bqr||selectedItem.id}_videos.zip`,
          );
        }

        if (selectedRid > 0){
          const oldStatus = reportStatusById.get(String(selectedRid)) || {};
          reportStatusById.set(String(selectedRid), {
            generated: true,
            downloaded: oldStatus.downloaded || false,
            generated_at: oldStatus.generated_at || '',
            downloaded_at: oldStatus.downloaded_at || '',
          });
          try{
            const markUrl = markDownloadedUrlTemplate.replace('__RID__', String(selectedRid));
            const markRes = await fetch(markUrl, { method: 'POST', headers: { 'Accept':'application/json' }, credentials: 'same-origin' });
            const markJson = await markRes.json().catch(()=>({ ok:false }));
            if (markRes.ok && markJson && markJson.ok){
              const updated = reportStatusById.get(String(selectedRid)) || {};
              reportStatusById.set(String(selectedRid), {
                generated: true,
                downloaded: true,
                generated_at: updated.generated_at || '',
                downloaded_at: updated.downloaded_at || '',
              });
            }
          }catch(_){
            // Não bloqueia: o arquivo já foi baixado.
          }
        }

        notify('success', `Relatório do ${selectedItem.bqr || `ID ${selectedRid}`} gerado${hasVideos ? ' (com vídeos)' : ''}.`);
        refresh();
        if (modal && modal.close) modal.close();
      }catch(e){
        hideDownloadProgress();
        notify('error', e.message || 'Erro ao gerar o relatório.');
      } finally {
        syncGenerateButtonState();
      }
    });
  }

  refresh();
})();
