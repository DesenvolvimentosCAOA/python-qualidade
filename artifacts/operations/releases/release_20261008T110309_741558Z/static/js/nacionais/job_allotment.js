"use strict";
(function(){
  const root = document.getElementById('job-nac-root');
  if (!root) return;

  const urls = {
    columns: root.dataset.columnsUrl,
    rows: root.dataset.rowsUrl,
    rowsBase: root.dataset.rowsBase // e.g., '/nacionais/api/job_nacionais'
  };

  // UI elements
  const qInput = document.getElementById('job-q');
  const pageSizeSel = document.getElementById('job-page-size');
  const thead = document.getElementById('job-thead');
  const tbody = document.getElementById('job-tbody');
  const cardList = document.getElementById('job-card-list');
  const prevBtn = document.getElementById('job-prev');
  const nextBtn = document.getElementById('job-next');
  const pageInfo = document.getElementById('job-page-info');
  const btnNew = document.getElementById('job-btn-new');
  const btnTools = document.getElementById('job-tools');
  const toolsModal = document.getElementById('job-tools-modal');
  const toolsExportBtn = document.getElementById('tools-export-btn');
  const toolsImportBtn = document.getElementById('tools-import-btn');
  const toolsFileInput = document.getElementById('tools-import-file');
  const toolsClearBtn = document.getElementById('tools-clear-btn');

  // Modal
  const modal = document.getElementById('job-modal');
  const modalTitle = document.getElementById('job-modal-title');
  const formBox = document.getElementById('job-form');
  const btnSave = document.getElementById('job-save');

  // State
  let state = {
    columns: [
      'part_number','part_name','unidade','fornecedor_item','fonte','estrutura_media','lote_minimo','valor_unitario'
    ],
    page: 0,
    pageSize: 20,
    total: 0,
    items: [],
    editingId: null,
  };

  // ------- Currency helpers (BRL) -------
  function toBRL(v){
    try{
      if (v === null || v === undefined || v === '') return '';
      const num = typeof v === 'number' ? v : parseFloat(String(v).replace(/\./g,'').replace(',','.'));
      if (Number.isNaN(num)) return String(v);
      return num.toLocaleString('pt-BR', { style:'currency', currency:'BRL' });
    }catch(_){ return String(v ?? ''); }
  }
  // Mask input while typing: keeps only digits, formats as BRL
  function attachCurrencyMask(input){
    if (!input) return;
    input.setAttribute('inputmode','decimal');
    input.addEventListener('input', ()=>{
      const digits = (input.value || '').replace(/[^0-9]/g,'');
      if (!digits){ input.value = ''; return; }
      const intPart = digits.slice(0, -2) || '0';
      const fracPart = digits.slice(-2).padStart(2,'0');
      const n = parseFloat(intPart + '.' + fracPart);
      input.value = n.toLocaleString('pt-BR', { style:'currency', currency:'BRL' });
      input.dataset.raw = String(n); // store raw numeric string with dot
    });
    // initialize dataset.raw when value exists
    if (input.value){
      const val = String(input.value);
      const num = parseFloat(val.replace(/\./g,'').replace(',','.').replace(/[^0-9.\-]/g,''));
      if (!Number.isNaN(num)) input.dataset.raw = String(num);
    }
  }

  // Simple decimal mask using comma as decimal separator (pt-BR)
  function formatDecimalBR(v){
    try{
      if (v === null || v === undefined || v === '') return '';
      const n = typeof v === 'number' ? v : parseFloat(String(v).replace(/\./g,'').replace(',', '.'));
      if (Number.isNaN(n)) return String(v);
      return n.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 4 });
    }catch(_){ return String(v ?? ''); }
  }
  function attachDecimalMask(input){
    if (!input) return;
    input.setAttribute('inputmode','decimal');
    input.addEventListener('input', ()=>{
      let val = input.value || '';
      // replace dot by comma and keep only digits and comma
      val = val.replace(/\./g, ',').replace(/[^0-9,]/g, '');
      // ensure single comma
      const parts = val.split(',');
      if (parts.length > 2){
        val = parts[0] + ',' + parts.slice(1).join('').replace(/,/g,'');
      }
      input.value = val;
      // store raw number (dot) if has comma
      if (val){
        const raw = val.replace('.', '').replace(',', '.');
        const num = parseFloat(raw);
        input.dataset.raw = Number.isNaN(num) ? '' : String(num);
      } else {
        input.dataset.raw = '';
      }
    });
    // initialize display with comma
    if (input.value){
      input.value = String(input.value).replace(/\./g, ',');
      const raw = input.value.replace('.', '').replace(',', '.');
      const num = parseFloat(raw);
      if (!Number.isNaN(num)) input.dataset.raw = String(num);
    }
  }

  function toast(kind, msg){
    try{
      const t = document.createElement('div');
      t.className = 'toast toast-end toast-top z-[60]';
      t.style.top = 'calc(var(--nav-height) + 8px)'; t.style.right = '12px';
      const cls = kind === 'error' ? 'alert-error' : (kind === 'warn' ? 'alert-warning' : 'alert-success');
      t.innerHTML = `<div class="alert ${cls} shadow">${msg}</div>`;
      document.body.appendChild(t);
      setTimeout(()=>t.remove(), 2500);
    }catch(_){}
  }

  async function loadColumns(){
    try{
      const res = await fetch(urls.columns, { headers:{ 'Accept':'application/json' }});
      const data = await res.json();
      if (Array.isArray(data.columns) && data.columns.length){ state.columns = data.columns; }
    }catch(_){ /* keep defaults */ }
  }

  function buildHead(){
    const cols = state.columns;
    const cells = cols.map(c=>`<th>${c.replace(/_/g,' ')}</th>`).join('');
    thead.innerHTML = `<tr>${cells}<th class="w-28">Ações</th></tr>`;
  }

  function escapeHtml(value){
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function renderRows(){
    const cols = state.columns;
    if (!state.items.length){
      tbody.innerHTML = `<tr><td class="opacity-70" colspan="${cols.length+1}">Nenhum registro encontrado.</td></tr>`;
      if (cardList) {
        cardList.innerHTML = `<div class="job-nac-mobile-card rounded-2xl p-4 text-sm text-base-content/70">Nenhum registro encontrado.</div>`;
      }
      return;
    }
    const rows = state.items.map(it=>{
      const tds = cols.map(c=>{
        const v = it[c];
        if (c === 'valor_unitario') return `<td>${toBRL(v)}</td>`;
        if (c === 'estrutura_media') {
          const n = (v === null || v === undefined || v === '') ? '' : Number(v);
          return `<td>${(n === '' || Number.isNaN(n)) ? '' : n.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 4 })}</td>`;
        }
        return `<td>${v ?? ''}</td>`;
      }).join('');
      return `<tr data-id="${it.id}">
        ${tds}
        <td class="flex gap-2">
          <button class="btn btn-ghost btn-xs js-edit"><i class="bi bi-pencil"></i></button>
          <button class="btn btn-ghost btn-xs text-error js-del"><i class="bi bi-trash"></i></button>
        </td>
      </tr>`;
    });
    tbody.innerHTML = rows.join('');

    if (cardList) {
      cardList.innerHTML = state.items.map((item) => `
        <article class="job-nac-mobile-card rounded-2xl p-4 space-y-3" data-id="${item.id}">
          <div class="flex items-start justify-between gap-3">
            <div>
              <p class="text-xs uppercase tracking-[0.18em] text-base-content/50">Part Number</p>
              <h3 class="font-semibold mt-1 break-all">${escapeHtml(item.part_number)}</h3>
            </div>
            <div class="flex gap-2">
              <button class="btn btn-ghost btn-xs js-edit"><i class="bi bi-pencil"></i></button>
              <button class="btn btn-ghost btn-xs text-error js-del"><i class="bi bi-trash"></i></button>
            </div>
          </div>

          <div>
            <p class="text-xs uppercase tracking-[0.18em] text-base-content/50">Descrição</p>
            <p class="text-sm mt-1">${escapeHtml(item.part_name)}</p>
          </div>

          <div class="grid grid-cols-2 gap-3 text-sm">
            <div class="rounded-xl bg-base-200/70 p-3">
              <p class="text-xs uppercase tracking-[0.18em] text-base-content/50 mb-1">Fornecedor</p>
              <p>${escapeHtml(item.fornecedor_item)}</p>
            </div>
            <div class="rounded-xl bg-base-200/70 p-3">
              <p class="text-xs uppercase tracking-[0.18em] text-base-content/50 mb-1">Fonte</p>
              <p>${escapeHtml(item.fonte)}</p>
            </div>
            <div class="rounded-xl bg-base-200/70 p-3">
              <p class="text-xs uppercase tracking-[0.18em] text-base-content/50 mb-1">Estrutura média</p>
              <p>${item.estrutura_media == null || item.estrutura_media === '' ? '' : escapeHtml(formatDecimalBR(item.estrutura_media))}</p>
            </div>
            <div class="rounded-xl bg-base-200/70 p-3">
              <p class="text-xs uppercase tracking-[0.18em] text-base-content/50 mb-1">Valor unitário</p>
              <p>${escapeHtml(toBRL(item.valor_unitario))}</p>
            </div>
          </div>
        </article>
      `).join('');
    }
  }

  async function fetchList(){
    const q = (qInput && qInput.value) || '';
    const limit = state.pageSize;
    const offset = state.page * limit;
    const url = new URL(urls.rows, window.location.origin);
    if (q) url.searchParams.set('q', q);
    url.searchParams.set('limit', String(limit));
    url.searchParams.set('offset', String(offset));
    const res = await fetch(url.toString(), { headers:{ 'Accept':'application/json' }});
    const data = await res.json();
    state.items = data.items || [];
    state.total = data.total || 0;
    renderRows();
    const start = state.total ? offset + 1 : 0;
    const end = Math.min(state.total, offset + state.items.length);
    if (pageInfo) pageInfo.textContent = `${start}–${end} de ${state.total}`;
    if (prevBtn) prevBtn.disabled = state.page <= 0;
    if (nextBtn) nextBtn.disabled = (offset + state.items.length) >= state.total;
  }

  function openModal(item){
    state.editingId = item && item.id ? item.id : null;
    modalTitle.textContent = state.editingId ? 'Editar Item' : 'Novo Item';
    // build form
    const fields = state.columns;
    const isNum = (k)=> ['lote_minimo'].includes(k); // estrutura_media e valor_unitario terão máscaras
    formBox.innerHTML = fields.map(k=>{
      const label = k.replace(/_/g,' ').replace(/\b\w/g, s=>s.toUpperCase());
      const val = item ? (item[k] ?? '') : '';
      const inputType = (k === 'valor_unitario' || k === 'estrutura_media') ? 'text' : (isNum(k) ? 'number' : 'text');
      const step = (k === 'lote_minimo') ? '1' : '0.01';
      const stepAttr = isNum(k) ? ` step="${step}"` : '';
      const displayVal = (k === 'valor_unitario') ? toBRL(val) : (k === 'estrutura_media' ? formatDecimalBR(val) : val);
      return `<label class="form-control"><div class="label"><span class="label-text">${label}</span></div>
        <input data-field="${k}" type="${inputType}" class="input input-bordered" value="${displayVal}"${stepAttr}></label>`;
    }).join('');
    // attach currency mask
    attachCurrencyMask(formBox.querySelector('input[data-field="valor_unitario"]'));
    // attach decimal mask with comma
    attachDecimalMask(formBox.querySelector('input[data-field="estrutura_media"]'));
    if (modal && modal.showModal) modal.showModal();
  }

  async function saveModal(){
    const payload = {};
    formBox.querySelectorAll('input[data-field]').forEach(inp=>{
      const k = inp.getAttribute('data-field');
      let v = inp.value;
      if (k === 'valor_unitario'){
        // try dataset.raw first (masked numeric), fallback to parsing
        const raw = inp.dataset.raw;
        if (raw != null && raw !== '') v = parseFloat(raw);
        else v = v === '' ? null : parseFloat(String(v).replace(/\./g,'').replace(',','.').replace(/[^0-9.\-]/g,''));
      } else if (k === 'estrutura_media'){
        // prefer dataset.raw generated by the comma mask
        const raw = inp.dataset.raw;
        if (raw != null && raw !== '') v = parseFloat(raw);
        else v = v === '' ? null : parseFloat(String(v).replace('.', '').replace(',', '.'));
      } else if (k === 'lote_minimo'){
        v = v === '' ? null : parseInt(v, 10);
      }
      payload[k] = v;
    });
    try{
      let res;
      if (state.editingId){
        const url = `${urls.rowsBase}/rows/${state.editingId}`;
        res = await fetch(url, { method:'PATCH', headers:{ 'Content-Type':'application/json','Accept':'application/json' }, body: JSON.stringify(payload) });
      } else {
        const url = `${urls.rowsBase}/rows`;
        res = await fetch(url, { method:'POST', headers:{ 'Content-Type':'application/json','Accept':'application/json' }, body: JSON.stringify(payload) });
      }
      const data = await res.json().catch(()=>({ ok:false }));
      if (!res.ok || data.error){ throw new Error(data.error || `HTTP ${res.status}`); }
      if (modal && modal.close) modal.close();
      toast('ok', 'Salvo com sucesso');
      await fetchList();
    }catch(e){ toast('error', `Erro ao salvar: ${e.message || e}`); }
  }

  async function onTableClick(ev){
    const tr = ev.target.closest('tr[data-id]');
    if (!tr) return;
    const id = parseInt(tr.getAttribute('data-id'), 10);
    if (ev.target.closest('.js-edit')){
      const item = state.items.find(x=>x.id === id);
      openModal(item);
    } else if (ev.target.closest('.js-del')){
      if (!confirm('Excluir este item?')) return;
      try{
        const url = `${urls.rowsBase}/rows/${id}`;
        const res = await fetch(url, { method:'DELETE', headers:{ 'Accept':'application/json' }});
        const data = await res.json().catch(()=>({ ok:false }));
        if (!res.ok || data.error){ throw new Error(data.error || `HTTP ${res.status}`); }
        toast('ok', 'Excluído');
        await fetchList();
      }catch(e){ toast('error', `Erro ao excluir: ${e.message || e}`); }
    }
  }

  // Event wiring
  if (prevBtn) prevBtn.addEventListener('click', ()=>{ if (state.page>0){ state.page--; fetchList(); } });
  if (nextBtn) nextBtn.addEventListener('click', ()=>{ state.page++; fetchList(); });
  if (qInput) {
    let searchTimer = null;
    qInput.addEventListener('input', ()=>{
      clearTimeout(searchTimer);
      searchTimer = setTimeout(()=>{
        state.page = 0;
        fetchList();
      }, 180);
    });
  }
  if (pageSizeSel) pageSizeSel.addEventListener('change', ()=>{ state.pageSize = parseInt(pageSizeSel.value,10)||20; state.page=0; fetchList(); });
  if (btnNew) btnNew.addEventListener('click', ()=> openModal(null));
  if (btnSave) btnSave.addEventListener('click', saveModal);
  if (tbody) tbody.addEventListener('click', onTableClick);

  // Tools modal open
  if (btnTools && toolsModal && toolsModal.showModal){
    btnTools.addEventListener('click', (e)=>{ e.preventDefault(); toolsModal.showModal(); });
  }

  // Export
  async function doExport(){
    try{
      const url = `${urls.rowsBase}/export`;
      const res = await fetch(url);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'job_nacionais.xlsx';
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(()=> URL.revokeObjectURL(a.href), 1000);
    }catch(e){ toast('error', `Falha na exportação: ${e.message||e}`); }
  }
  if (toolsExportBtn) toolsExportBtn.addEventListener('click', (e)=>{ e.preventDefault(); doExport(); });

  // Import
  async function doImport(){
    if (!toolsFileInput || !toolsFileInput.files || toolsFileInput.files.length === 0){
      toast('warn','Selecione um arquivo XLSX primeiro.');
      return;
    }
    const file = toolsFileInput.files[0];
    const replace = confirm('Substituir conteúdo existente antes de importar? OK = substituir, Cancelar = anexar');
    try{
      const url = `${urls.rowsBase}/import` + (replace ? '?replace=1' : '');
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch(url, { method:'POST', body: fd });
      const data = await res.json().catch(()=>({ ok:false }));
      if (!res.ok || data.error){ throw new Error(data.error || `HTTP ${res.status}`); }
      toast('ok', `Importado: ${data.imported ?? 'ok'}`);
      toolsFileInput.value = '';
      await fetchList();
    }catch(e){ toast('error', `Erro ao importar: ${e.message||e}`); }
  }
  if (toolsImportBtn) toolsImportBtn.addEventListener('click', (e)=>{ e.preventDefault(); doImport(); });

  // Clear all
  async function doClearAll(){
    if (!confirm('Tem certeza que deseja apagar TODOS os registros?')) return;
    try{
      const url = `${urls.rowsBase}/clear?confirm=1`;
      const res = await fetch(url, { method:'DELETE' });
      const data = await res.json().catch(()=>({ ok:false }));
      if (!res.ok || data.error){ throw new Error(data.error || `HTTP ${res.status}`); }
      toast('ok','Tabela limpa.');
      await fetchList();
    }catch(e){ toast('error', `Falha ao limpar: ${e.message||e}`); }
  }
  if (toolsClearBtn) toolsClearBtn.addEventListener('click', (e)=>{ e.preventDefault(); doClearAll(); });

  // Init
  (async function init(){
    // default UI state
    try{ state.pageSize = parseInt(pageSizeSel.value,10)||20; }catch(_){ state.pageSize=20; }
    await loadColumns();
    buildHead();
    await fetchList();
  })();
})();
