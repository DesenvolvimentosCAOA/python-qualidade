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
  const tbody = document.getElementById('rel-tbody');
  const inpBusca = document.getElementById('rel-busca');
  const selPageSize = document.getElementById('rel-page-size');
  const selTipo = document.getElementById('rel-tipo');
  const selMarca = document.getElementById('rel-marca');
  const btnPrev = document.getElementById('rel-prev');
  const btnNext = document.getElementById('rel-next');
  const lblPage = document.getElementById('rel-page-label');
  const dlProgressWrap = document.getElementById('dl-progress-wrap');
  const dlProgressBar = document.getElementById('dl-progress');
  const dlProgressLabel = document.getElementById('dl-progress-label');

  let page = 1;
  let perPage = parseInt(selPageSize && selPageSize.value || '20', 10);
  let total = 0;
  let token = 0;
  let sortKey = '';
  let sortDir = 'asc';
  let currentTipo = (selTipo && selTipo.value) || 'Todos';
  let currentMarca = (selMarca && selMarca.value) || '';
  const reportStatusById = new Map();
  const pendenciaStatusByBqr = new Map();

  function showLoadError(msg){
    if (tbody) tbody.innerHTML = `<tr><td colspan="9" class="text-center text-error py-6">${esc(msg||'Erro ao carregar')}</td></tr>`;
    if (lblPage) lblPage.textContent = '';
    if (btnPrev) btnPrev.disabled = true;
    if (btnNext) btnNext.disabled = true;
  }

  function esc(v){ return String(v==null?'':v); }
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
  function fmtDateBR(s){
    if (!s) return '';
    if (/^\d{2}\/\d{2}\/\d{4}$/.test(s)) return s;
    const d = new Date(s); if (isNaN(d)) return s;
    const dd = String(d.getDate()).padStart(2,'0');
    const mm = String(d.getMonth()+1).padStart(2,'0');
    const yy = d.getFullYear();
    return `${dd}/${mm}/${yy}`;
  }
  function tipoBadge(tipo){
    const t = String(tipo||'').toUpperCase();
    let cls = 'badge-ghost';
    if (t === 'REPOSIÇÃO') cls = 'badge-warning';
    else if (t === 'MELHORIA') cls = 'badge-info';
    else if (t === 'SUB-PARTES' || t === 'SUB PARTES') cls = 'badge-secondary';
    return `<span class="badge registros-badge ${cls}">${esc(t)}</span>`;
  }

  function statusBadge(label, active, activeClass, titleText){
    const cls = active ? activeClass : 'badge-ghost';
    const text = active ? label : `Nao ${label.toLowerCase()}`;
    return `<span class="badge badge-xs badge-wrap ${cls}" title="${esc(titleText||'')}">${esc(text)}</span>`;
  }

  function isRegistroCancelado(item){
    return String((item && item.status_registro) || '').trim().toUpperCase() === 'CANCELADO';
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
      // Non-blocking: list still renders even if status endpoint fails.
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
        pendenciaStatusByBqr.set(bqr, {
          has_open: !!raw.has_open,
          status: raw.status || '',
          resumo: raw.resumo || '',
        });
      });
    }catch(_){
      // Non-blocking.
    }
  }

  function renderRows(items){
    if (!tbody) return;
    if (!items || !items.length){
      tbody.innerHTML = '<tr><td colspan="9" class="text-center opacity-60 py-6">Nenhum registro encontrado</td></tr>';
      return;
    }
    tbody.innerHTML = items.map(it => {
      const id = esc(it.id);
      const status = reportStatusById.get(String(it.id)) || { generated: false, downloaded: false, generated_at: '', downloaded_at: '' };
      const canceled = isRegistroCancelado(it);
      const bqr = esc(it.bqr);
      const tipo = esc(it.tipo_id);
      const data = fmtDateBR(it.data);
      const modelo = esc(it.modelo);
      const pn = esc(it.part_number);
      const pnName = esc(getPartName(it));
      const pendencia = pendenciaStatusByBqr.get(String(it.bqr || '').trim()) || { has_open: false, status: '', resumo: '' };
      const generatedTitle = status.generated ? `Gerado em ${status.generated_at || 'momento não registrado'}` : 'Relatório ainda não foi gerado';
      const downloadedTitle = status.downloaded ? `Baixado em ${status.downloaded_at || 'momento não registrado'}` : 'Relatório ainda não foi baixado';
      const pendenciaTitle = pendencia.resumo || 'Sem pendência aberta para este ID';
      const cancelBadge = canceled ? '<span class="badge badge-xs badge-wrap badge-error" title="ID cancelado">Cancelado</span>' : '';
      return `<tr class="odd:bg-base-200 even:bg-base-100">
        <td class="py-2 px-3 w-20">
          <button class="btn btn-ghost btn-xs text-primary btn-select" data-id="${id}" data-cancelado="${canceled ? '1' : '0'}" title="${canceled ? 'ID cancelado - geração bloqueada' : 'Selecionar'}" ${canceled ? 'disabled' : ''}>
            <span class="material-icons text-base">assignment_add</span>
          </button>
        </td>
        <td class="py-2 px-3 font-mono text-right tabular-nums">
          ${id}
        </td>
        <td class="py-2 px-3">
          <div class="inline-badge-stack no-daisy-auto">
            ${statusBadge('Gerado', !!status.generated, 'badge-success', generatedTitle)}
            ${statusBadge('Baixado', !!status.downloaded, 'badge-info', downloadedTitle)}
            ${statusBadge('Pendente', !!pendencia.has_open, 'badge-warning', pendenciaTitle)}
            ${cancelBadge}
          </div>
        </td>
        <td class="py-2 px-3 font-mono"><span class="compact-mono-text">${bqr}</span></td>
        <td class="py-2 px-3">${tipoBadge(tipo)}</td>
        <td class="py-2 px-3">${data}</td>
        <td class="py-2 px-3 truncate max-w-[220px]" title="${modelo}">${modelo}</td>
        <td class="py-2 px-3 font-mono truncate max-w-[180px]" title="${pn}">${pn}</td>
        <td class="py-2 px-3 truncate max-w-[280px]" title="${pnName}">${pnName}</td>
      </tr>`;
    }).join('');
  }

  function populateMarcaOptions(list, current){
    if (!selMarca) return;
    const currentValue = String(current || '').trim();
    const values = Array.from(new Set((list || []).map((value) => String(value || '').trim()).filter(Boolean))).sort((a, b) => a.localeCompare(b));
    const options = ['<option value="">Todas</option>', ...values.map((value) => `<option value="${esc(value)}">${esc(value)}</option>`)];
    selMarca.innerHTML = options.join('');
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
    const q = inpBusca && inpBusca.value || '';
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
      if (!res.ok){
        showLoadError(`Erro ao carregar (HTTP ${res.status})`);
        return;
      }
      if (ct.indexOf('application/json') === -1){
        // Likely a login redirect serving HTML
        showLoadError('Sessão expirada. Faça login e tente novamente.');
        return;
      }
      let data = null;
      try{ data = await res.json(); }
      catch(e){ showLoadError('Resposta inválida do servidor.'); return; }
      if (token !== myToken) return;
      total = data.total || 0;
      const items = (sortKey && sortKey !== 'data') ? sortItems(data.items || []) : (data.items || []);
      await fetchReportStatuses(items);
      await fetchPendenciaStatuses(items);
      populateMarcaOptions(data && data.filters ? data.filters.marcas : [], currentMarca);
      renderRows(items);
      const start = total ? ((page-1)*perPage + 1) : 0;
      const end = Math.min(total, page*perPage);
      if (lblPage) lblPage.textContent = `Mostrando ${start}–${end} de ${total}`;
      if (btnPrev) btnPrev.disabled = page <= 1;
      if (btnNext) btnNext.disabled = page*perPage >= total;
    }catch(e){
      if (e && e.name === 'AbortError') showLoadError('Tempo esgotado. Tente novamente.');
      else showLoadError('Erro ao carregar. Verifique sua conexão ou login.');
    }
  }

  // Search debounce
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
  if (selTipo){
    selTipo.addEventListener('change', function(){
      currentTipo = selTipo.value || 'Todos'; page = 1; refresh();
    });
  }
  if (selMarca){
    selMarca.addEventListener('change', function(){
      currentMarca = selMarca.value || ''; page = 1; refresh();
    });
  }
  if (btnPrev) btnPrev.addEventListener('click', function(){ if (page>1){ page--; refresh(); } });
  if (btnNext) btnNext.addEventListener('click', function(){ if (page*perPage < total){ page++; refresh(); } });

  // Sorting
  function setupSorting(){
    const ths = document.querySelectorAll('thead th[data-sort]');
    ths.forEach(th=>{
      th.addEventListener('click', ()=>{
        const key = th.getAttribute('data-sort') || '';
        if (!key) return;
        if (sortKey === key){ sortDir = (sortDir === 'asc') ? 'desc' : 'asc'; }
        else { sortKey = key; sortDir = 'asc'; }
        refresh();
        ths.forEach(x=>{
          const span = x.querySelector('.material-icons');
          if (!span) return;
          if (x === th){
            span.textContent = (sortDir === 'asc') ? 'arrow_upward' : 'arrow_downward';
            span.classList.remove('opacity-60');
          } else {
            span.textContent = 'unfold_more';
            span.classList.add('opacity-60');
          }
        });
      });
    });
  }
  setupSorting();

  // Modal (card de criação)
  const modal = document.getElementById('modal-relatorio');
  const modalTitle = document.getElementById('modal-rel-title');
  const sumDiv = document.getElementById('relatorio-summary');
  const btnGerar = document.getElementById('btn-gerar-relatorio');
  const dlWrap = document.getElementById('dl-progress-wrap');
  const dlBar = document.getElementById('dl-progress');
  const dlLabel = document.getElementById('dl-progress-label');
  const formDefeito = document.getElementById('form-defeito');
  const formDifOkng = document.getElementById('form-dif-okng');
  const wrapResAba = document.getElementById('wrap-res-aba');
  const formResAba = document.getElementById('form-res-aba');
  const btnEditDef = document.getElementById('btn-edit-defeito');
  const btnTradDef = document.getElementById('btn-traduz-defeito');
  const btnEditDif = document.getElementById('btn-edit-dif');
  const btnTradDif = document.getElementById('btn-traduz-dif');
  const btnEditAba = document.getElementById('btn-edit-aba');
  const btnTradAba = document.getElementById('btn-traduz-aba');
  let selectedItem = null;

  function syncGenerateButtonState(){
    if (!btnGerar) return;
    const blocked = isRegistroCancelado(selectedItem);
    btnGerar.disabled = blocked;
    btnGerar.title = blocked ? 'Nao permitido gerar relatorio para ID cancelado.' : '';
  }

  function buildSummary(it){
    const parts = [];
    if (it.bqr) parts.push(`<strong>BQR:</strong> ${esc(it.bqr)}`);
    if (it.data) parts.push(`<strong>Data:</strong> ${fmtDateBR(it.data)}`);
    if (it.marca || it.modelo) parts.push(`<strong>Veículo:</strong> ${esc(it.marca||'')} ${esc(it.modelo||'')}`);
    if (it.part_number) parts.push(`<strong>PN:</strong> ${esc(it.part_number)}`);
    if (getPartName(it)) parts.push(`<strong>Part Name:</strong> ${esc(getPartName(it))}`);
    return `<div class="grid grid-cols-1 md:grid-cols-2 gap-2">${parts.map(p=>`<div>${p}</div>`).join('')}</div>`;
  }

  if (tbody){
    tbody.addEventListener('click', async function(ev){
      const btn = ev.target.closest('.btn-select');
      if (!btn) return;
      const tr = btn.closest('tr');
      if (!tr) return;
      // Collect basic fields from row cells
      // We will also fetch full details for better summary if needed
      const id = parseInt(btn.getAttribute('data-id')||'0',10);
      if (!id) return;
      if (String(btn.getAttribute('data-cancelado') || '') === '1'){
        alert('Nao e permitido gerar relatorio para ID cancelado.');
        return;
      }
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
          alert((data && data.error) ? data.error : (ct.indexOf('application/json')===-1 ? 'Sessão expirada. Faça login.' : `Erro ao obter detalhes (HTTP ${res.status})`));
          return;
        }
        selectedItem = data.item || null;
        if (isRegistroCancelado(selectedItem)){
          alert('Nao e permitido gerar relatorio para ID cancelado.');
          return;
        }
      }catch(e){ selectedItem = null; }
      // Título do modal: BQR + Part Name
      if (modalTitle){
        const bqr = (selectedItem && selectedItem.bqr) ? String(selectedItem.bqr) : '';
        const pnName = getPartName(selectedItem);
        const title = [bqr, pnName].filter(Boolean).join(' - ');
        modalTitle.textContent = title || 'Relatório';
      }

      // Resumo superior
      if (sumDiv) sumDiv.innerHTML = selectedItem ? buildSummary(selectedItem) : '';

      // Preencher campos com valores do ID e iniciar como somente leitura
      if (formDefeito){ formDefeito.value = selectedItem && selectedItem.descricao_problema ? String(selectedItem.descricao_problema) : ''; formDefeito.readOnly = true; }
      if (formDifOkng){ formDifOkng.value = selectedItem && selectedItem.diferenca_okng ? String(selectedItem.diferenca_okng) : ''; formDifOkng.readOnly = true; }
      // Mostrar Resultado ABA somente se teste_aba for 'sim'
      const testeAbaRaw = (selectedItem && selectedItem.teste_aba) ? String(selectedItem.teste_aba).trim().toLowerCase() : '';
      const showResAba = (testeAbaRaw === 'sim' || testeAbaRaw === 'yes' || testeAbaRaw === 'true');
      if (wrapResAba){ wrapResAba.classList.toggle('hidden', !showResAba); }
      if (formResAba){ formResAba.value = selectedItem && selectedItem.resultado_aba ? String(selectedItem.resultado_aba) : ''; formResAba.readOnly = true; }
      // Editar Texto handlers: liberam edição do campo sem alterar o ID original
      if (btnEditDef && formDefeito){ btnEditDef.addEventListener('click', ()=>{ formDefeito.readOnly = false; formDefeito.focus(); }); }
      if (btnEditDif && formDifOkng){ btnEditDif.addEventListener('click', ()=>{ formDifOkng.readOnly = false; formDifOkng.focus(); }); }
      if (btnEditAba && formResAba){ btnEditAba.addEventListener('click', ()=>{ formResAba.readOnly = false; formResAba.focus(); }); }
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
      // Traduzir handlers: traduzem o conteúdo atual da caixa
      async function translateField(button, field) {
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
          alert(e.message || 'Erro ao traduzir.');
        } finally {
          button.disabled = false;
          button.removeAttribute('aria-busy');
          button.innerHTML = label;
        }
      }
      if (btnTradDef && formDefeito){
        btnTradDef.onclick = () => translateField(btnTradDef, formDefeito);
      }
      if (btnTradDif && formDifOkng){
        btnTradDif.onclick = () => translateField(btnTradDif, formDifOkng);
      }
      if (btnTradAba && formResAba){
        btnTradAba.onclick = () => {
          if (!wrapResAba.classList.contains('hidden')) return translateField(btnTradAba, formResAba);
        };
      }
      syncGenerateButtonState();
      if (modal && modal.showModal) modal.showModal();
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
        alert('Selecione um ID primeiro.'); return;
      }
      if (isRegistroCancelado(selectedItem)){
        alert('Nao e permitido gerar relatorio para ID cancelado.');
        return;
      }
      const selectedRid = Number(selectedItem.id || 0);
      const payload = {
        descricao_problema: formDefeito && formDefeito.value || '',
        diferenca_okng: formDifOkng && formDifOkng.value || '',
        resultado_aba: formResAba && !wrapResAba.classList.contains('hidden') ? (formResAba.value || '') : ''
      };
      try{
        if (btnGerar) btnGerar.disabled = true;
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
            {
              method: 'GET',
              headers: { 'Accept': 'application/zip' },
            },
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
            const markRes = await fetch(markUrl, {
              method: 'POST',
              headers: { 'Accept':'application/json' },
              credentials: 'same-origin'
            });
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
            // Non-blocking: arquivo já foi disparado para download.
          }
        }

        refresh();
        if (modal && modal.close) modal.close();
      }catch(e){
        hideDownloadProgress();
        alert(e.message || 'Erro ao gerar o relatório.');
      } finally {
        if (btnGerar) btnGerar.disabled = false;
      }
    });
  }

  refresh();
})();
