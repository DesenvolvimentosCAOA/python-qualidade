(function(){
  const root = document.getElementById('sqe-pecas-root');
  if (!root) return;
  const rowsUrl = root.dataset.apiRows;
  const busca = document.getElementById('busca-master');
  const btnToggleFilters = document.getElementById('btn-toggle-filters');
  const filterPanel = document.getElementById('pecas-filter-panel');
  const selSize = document.getElementById('page-size');
  const btnFirst = document.getElementById('btn-first');
  const btnPrev = document.getElementById('btn-prev');
  const btnNext = document.getElementById('btn-next');
  const btnLast = document.getElementById('btn-last');
  const lbl = document.getElementById('page-label');
  const gridMaster = document.getElementById('tab-master');
  const selMarca = document.getElementById('filter-marca');
  const selModelo = document.getElementById('filter-modelo');
  const selEstacao = document.getElementById('filter-estacao');
  const selSort = document.getElementById('sort-master');
  const chkImageOnly = document.getElementById('filter-image-only');
  const btnClearFilters = document.getElementById('btn-clear-filters');
  const chipQ = document.getElementById('chip-q');
  const chipBrand = document.getElementById('chip-brand');
  const chipModel = document.getElementById('chip-model');
  const chipStation = document.getElementById('chip-station');
  const chipImage = document.getElementById('chip-image');
  const chipSort = document.getElementById('chip-sort');
  const chipSize = document.getElementById('chip-size');
  const resultCount = document.getElementById('result-count');
  const pageRange = document.getElementById('page-range');
  const detailBadge = document.getElementById('detail-badge');

  let page = 0;
  let perPage = parseInt(selSize && selSize.value || '24', 10);
  let total = 0;
  let lastItems = [];
  let allItemsCache = null;
  let aggregatedItemsCache = null;
  let buildingModels = false;
  let buildingStations = false;
  let filterMarca = '';
  let filterModelo = '';
  let filterEstacao = '';
  let filterImageOnly = false;
  let sortMode = 'relevance';

  function safeText(value){
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatNumber(value){
    try { return new Intl.NumberFormat('pt-BR').format(Number(value) || 0); } catch (error) { return String(value || 0); }
  }

  function pick(obj, keys){
    const out = {}; keys.forEach(k=> out[k] = obj && obj[k] != null ? obj[k] : ''); return out;
  }

  function normalizeVersao(v){
    if (!v) return '';
    try{ return String(v).toUpperCase().replace(/_/g,' ').replace(/\s+/g,' ').trim(); }catch(e){ return String(v); }
  }

  function itemVersionValues(item){
    const source = Array.isArray(item?.versoes) && item.versoes.length ? item.versoes : [item?.versao];
    return source.map(normalizeVersao).filter(Boolean);
  }

  function guessBrand(versao, titulo){
    const v = String(versao||'').toUpperCase();
    const t = String(titulo||'').toUpperCase();
    if (t.includes('NACIONAL')) return { key:'nacional', name:'Nacional' };
    if (v.startsWith('TL') || v.startsWith('HR') || t.includes('HYUNDAI')) return { key:'hyundai', name:'Hyundai' };
    if (v.startsWith('T19') || v.startsWith('T1E') || v.startsWith('T18') || t.includes('TIGGO') || t.includes('CHERY')) return { key:'chery', name:'Chery' };
    if (t.includes('CHANGAN') || v.startsWith('CS') || v.startsWith('UNI') || v.startsWith('S202') || v.startsWith('C928') || v.startsWith('C655') || t.includes('AVATR')) return { key:'changan', name:'Changan' };
    return { key:'outra', name:'—' };
  }

  function resolveBrand(item){
    const rawKey = String(item?.brandKey || item?.brand_key || '').toLowerCase().trim();
    const rawName = String(item?.brandName || item?.brand_name || '').trim();
    const isNacional = Boolean(item?.is_nacional || item?.isNacional || rawKey === 'nacional' || rawName.toLowerCase() === 'nacional');
    if (isNacional) return { key:'nacional', name:'Nacional' };
    if (rawKey || rawName) {
      return {
        key: rawKey || (guessBrand(item?.versao, item?.titulo_op).key || 'outra'),
        name: rawName || (guessBrand(item?.versao, item?.titulo_op).name || '—'),
      };
    }
    return guessBrand(item?.versao, item?.titulo_op);
  }

  function guessModel(versao, titulo){
    const v = String(versao||'').toUpperCase();
    const t = String(titulo||'').toUpperCase();
    if (v.startsWith('TL') || t.includes('TUCSON')) return 'TUCSON';
    if (v.startsWith('HR')) return 'HR';
    if (v.startsWith('T19') || t.includes('TIGGO 5')) return 'TIGGO 5';
    if (v.startsWith('T1E') || t.includes('TIGGO 7')) return 'TIGGO 7';
    if (v.startsWith('T18') || t.includes('TIGGO 8')) return 'TIGGO 8';
    if (v.startsWith('CS')) return 'CS';
    if (v.startsWith('UNI')) return 'UNI-T';
    if (v.startsWith('S202')) return 'S202';
    if (v.startsWith('C928')) return 'C928';
    if (v.startsWith('C655')) return 'C655';
    return (t.match(/TIGGO \d+/) || [])[0] || '';
  }

  function brandIconSVG(brand){
    const key = brand && brand.key || 'outra';
    const name = brand && brand.name || '';
    let src = null;
    if (key === 'nacional') {
      return `<div class="w-6 h-6 rounded-full bg-success text-success-content flex items-center justify-center text-[10px] font-bold">BR</div>`;
    }
    if (key === 'hyundai') src = 'https://upload.wikimedia.org/wikipedia/commons/4/44/Hyundai_Motor_Company_logo.svg';
    else if (key === 'chery') src = 'https://logos-world.net/wp-content/uploads/2021/09/Chery-Logo.png';
    else if (key === 'changan') src = 'https://cdn.worldvectorlogo.com/logos/changan-automobile-logo.svg';
    if (!src){
      const letter = key && key[0] ? key[0].toUpperCase() : '?';
      return `<div class="w-6 h-6 rounded-full bg-primary text-primary-content flex items-center justify-center text-xs font-bold">${letter}</div>`;
    }
    return `<img src="${src}" alt="${name}" class="w-6 h-6 object-contain" loading="lazy">`;
  }

  function scoreSearch(item, q){
    if (!q) return 0;
    const terms = String(q).toLowerCase().split(/\s+/).filter(Boolean);
    const pn = String(item.part_number || '').toLowerCase();
    const name = String(item.part_name || '').toLowerCase();
    const versoes = String(itemVersionValues(item).join(' ')).toLowerCase();
    const estacoes = String((item.estacoes || []).join(' ') || item.estacao || '').toLowerCase();
    let score = 0;
    terms.forEach(term => {
      if (!term) return;
      if (pn === term) score += 130;
      else if (pn.startsWith(term)) score += 80;
      else if (pn.includes(term)) score += 45;
      if (name === term) score += 90;
      else if (name.startsWith(term)) score += 55;
      else if (name.includes(term)) score += 35;
      if (versoes.includes(term)) score += 18;
      if (estacoes.includes(term)) score += 10;
    });
    return score;
  }

  function sortItems(items, q){
    const withIndex = items.map((item, index) => ({ item, index, score: scoreSearch(item, q) }));
    withIndex.sort((left, right) => {
      if (sortMode === 'name-asc') {
        return String(left.item.part_name || '').localeCompare(String(right.item.part_name || ''), 'pt-BR');
      }
      if (sortMode === 'pn-asc') {
        return String(left.item.part_number || '').localeCompare(String(right.item.part_number || ''), 'pt-BR');
      }
      if (sortMode === 'brand-asc') {
        const brandCmp = String(left.item.brandName || '').localeCompare(String(right.item.brandName || ''), 'pt-BR');
        if (brandCmp !== 0) return brandCmp;
        return String(left.item.part_name || '').localeCompare(String(right.item.part_name || ''), 'pt-BR');
      }
      if (sortMode === 'versions-desc') {
        const countCmp = itemVersionValues(right.item).length - itemVersionValues(left.item).length;
        if (countCmp !== 0) return countCmp;
        return String(left.item.part_name || '').localeCompare(String(right.item.part_name || ''), 'pt-BR');
      }

      if (right.score !== left.score) return right.score - left.score;
      if (q) {
        const nameCmp = String(left.item.part_name || '').localeCompare(String(right.item.part_name || ''), 'pt-BR');
        if (nameCmp !== 0) return nameCmp;
      }
      return left.index - right.index;
    });
    return withIndex.map(entry => entry.item);
  }

  function getBrandLabel(key){
    if (!key) return '';
    const option = selMarca ? Array.from(selMarca.options).find(opt => opt.value === key) : null;
    return option ? option.textContent : key;
  }

  function getSortLabel(value){
    const option = selSort ? Array.from(selSort.options).find(opt => opt.value === value) : null;
    return option ? option.textContent : value;
  }

  function cardTemplate(item, idx){
    const { part_number, part_name, imagem_url } = pick(item, ['part_number','part_name','imagem_url']);
    const thumbHtml = imagem_url
      ? `<img src="${imagem_url}" alt="${safeText(part_number)}" loading="lazy"/>`
      : `<svg class="w-10 h-10 text-base-content/15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></svg>`;
    const versoes = itemVersionValues(item);
    const estacoes = Array.isArray(item.estacoes) && item.estacoes.length ? item.estacoes : [item.estacao].filter(Boolean);
    const brand = { key: item.brandKey || 'outra', name: item.brandName || 'Outra' };
    const nVersions = versoes.length;
    const nStations = estacoes.length;
    return `
      <article class="pecas-card" data-idx="${idx}">
        <div class="pecas-card-inner">
          <div class="pecas-card-thumb">${thumbHtml}</div>
          <div class="pecas-card-body">
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <div class="pn-label">${safeText(part_number || '—')}</div>
                <div class="part-name peca-clamp-2 mt-0.5">${safeText(part_name || '—')}</div>
              </div>
              <div class="shrink-0 mt-0.5">${brandIconSVG(brand)}</div>
            </div>
            <div class="flex flex-wrap items-center gap-1.5 mt-auto text-xs">
              <span class="badge badge-sm badge-primary badge-outline py-2.5 gap-1">${safeText(brand.name)}</span>
              <span class="badge badge-sm badge-ghost py-2.5 gap-1" title="${safeText(versoes.join(', ') || '—')}">
                <svg class="w-3 h-3 opacity-50" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 20h22M5 20V8l7-5 7 5v12"/></svg>
                ${nVersions} vers${nVersions!==1?'ões':'ão'}
              </span>
              ${nStations ? `<span class="badge badge-sm badge-ghost py-2.5 gap-1"><svg class="w-3 h-3 opacity-50" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 112.83-2.83l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 2.83l-.06.06a1.65 1.65 0 00-.33 1.82V9c.26.604.852.997 1.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z"/></svg>${nStations} est.</span>` : ''}
              ${imagem_url ? '<span class="badge badge-sm badge-success/70 py-2.5 gap-1">IMG</span>' : ''}
            </div>
          </div>
        </div>
      </article>`;
  }

  function renderSkeleton(){
    if (!gridMaster) return;
    const count = Math.max(6, Math.min(perPage, 12));
    gridMaster.innerHTML = Array.from({ length: count }).map(() => `
      <div class="pecas-card animate-pulse">
        <div class="pecas-card-inner">
          <div class="pecas-card-thumb"><div class="w-16 h-16 rounded-lg bg-base-300/40"></div></div>
          <div class="pecas-card-body">
            <div class="space-y-2">
              <div class="h-4 bg-base-300/30 rounded w-1/3"></div>
              <div class="h-4 bg-base-300/30 rounded w-4/5"></div>
              <div class="h-3 bg-base-300/20 rounded w-2/3 mt-3"></div>
            </div>
            <div class="flex gap-2 mt-auto">
              <div class="h-5 bg-base-300/20 rounded-full w-16"></div>
              <div class="h-5 bg-base-300/20 rounded-full w-20"></div>
              <div class="h-5 bg-base-300/20 rounded-full w-14"></div>
            </div>
          </div>
        </div>
      </div>
    `).join('');
  }

  function setChip(el, text){
    if (!el) return;
    el.textContent = text || '';
    el.classList.toggle('hidden', !text);
  }

  function activeFiltersCount(){
    return [
      (busca && busca.value || '').trim(),
      (selMarca && selMarca.value || '').trim(),
      (selModelo && selModelo.value || '').trim(),
      (selEstacao && selEstacao.value || '').trim(),
      chkImageOnly && chkImageOnly.checked ? 'image' : ''
    ].filter(Boolean).length;
  }

  function updateFilterChips(totalFiltered){
    const q = (busca && busca.value || '').trim();
    const b = (selMarca && selMarca.value || '').trim();
    const m = (selModelo && selModelo.value || '').trim();
    const s = (selEstacao && selEstacao.value || '').trim();
    const size = (selSize && selSize.value || String(perPage));
    setChip(chipQ, q ? `Busca: ${q}` : '');
    setChip(chipBrand, b ? `Marca: ${getBrandLabel(b)}` : '');
    setChip(chipModel, m ? `Versão: ${m}` : '');
    setChip(chipStation, s ? `Estação: ${s}` : '');
    setChip(chipImage, chkImageOnly && chkImageOnly.checked ? 'Somente com imagem' : '');
    setChip(chipSort, selSort && selSort.value !== 'relevance' ? `Ordenação: ${getSortLabel(selSort.value)}` : '');
    setChip(chipSize, `Itens/página: ${size}`);
    if (resultCount) {
      resultCount.textContent = `${formatNumber(totalFiltered)} resultado${totalFiltered !== 1 ? 's' : ''}`;
    }
  }

  async function fetchPage(){
    renderSkeleton();
    return renderMaster();
  }

  function rowMatchesQ(obj, q){
    if (!q) return true;
    const ql = String(q).toLowerCase();
    for (const v of Object.values(obj||{})){
      if (v == null) continue;
      try{ if (String(v).toLowerCase().includes(ql)) return true; }catch(e){/* ignore */}
    }
    return false;
  }

  function isFilterActive(){
    return Boolean(
      (filterMarca && filterMarca !== '') ||
      (filterModelo && filterModelo !== '') ||
      (filterEstacao && filterEstacao !== '') ||
      filterImageOnly ||
      ((busca && busca.value || '').trim())
    );
  }

  async function ensureAllItems(){
    if (Array.isArray(allItemsCache)) return allItemsCache;
    const url = new URL(rowsUrl, window.location.origin);
    const res = await fetch(url.toString(), { headers: { 'Accept':'application/json' } });
    const data = await res.json();
    if (!res.ok || data.ok === false) throw new Error(data.error || 'Falha ao carregar catálogo');
    allItemsCache = Array.isArray(data.items) ? data.items : [];
    aggregatedItemsCache = allItemsCache;
    return allItemsCache;
  }

  function itemBrandKey(item){
    const b = resolveBrand(item);
    return (b && b.key) || 'outra';
  }

  function itemModelName(item){
    if (Array.isArray(item.models) && item.models.length) return item.models[0];
    return guessModel(item.versao, item.titulo_op) || '';
  }

  function itemMatchesModel(item, model){
    if (!model) return true;
    const normalized = normalizeVersao(model);
    return itemVersionValues(item).includes(normalized);
  }

  function itemMatchesStation(item, station){
    if (!station) return true;
    if (Array.isArray(item.estacoes)) return item.estacoes.includes(station);
    return String(item.estacao || '') === station;
  }

  function aggregateItems(items){
    const map = new Map();
    items.forEach((it, idx)=>{
      const key = it.part_number ? `PN:${it.part_number}` : (it.part_name ? `NM:${it.part_name.toUpperCase()}` : `IDX:${idx}`);
      let agg = map.get(key);
      if (!agg){
        const brandGuess = resolveBrand(it) || { key:'outra', name:'—' };
        agg = { ...it, models: new Set(), versoes: new Set(), estacoes: new Set(), brandKey: brandGuess.key || 'outra', brandName: brandGuess.name || '—' };
        map.set(key, agg);
      }
      const model = itemModelName(it);
      const versaoNorm = normalizeVersao(it.versao||'');
      if (model) agg.models.add(model);
      if (versaoNorm) agg.versoes.add(versaoNorm);
      if (it.estacao) agg.estacoes.add(it.estacao);
      const b = resolveBrand(it) || { key:'outra', name:'—' };
      if (agg.brandKey === 'outra' && b.key) { agg.brandKey = b.key; agg.brandName = b.name || b.key; }
      if (b.key === 'nacional') { agg.brandKey = 'nacional'; agg.brandName = 'Nacional'; }
      if (!agg.imagem_url && it.imagem_url) agg.imagem_url = it.imagem_url;
    });
    return Array.from(map.values()).map(agg => ({
      ...agg,
      models: Array.from(agg.models || []).filter(Boolean).sort((a,b)=>a.localeCompare(b)),
      versoes: Array.from(agg.versoes || []).filter(Boolean).sort((a,b)=>a.localeCompare(b)),
      estacoes: Array.from(agg.estacoes || []).filter(Boolean).sort((a,b)=>a.localeCompare(b)),
      hasImage: Boolean(agg.imagem_url),
    }));
  }

  async function ensureAggregatedItems(){
    if (Array.isArray(aggregatedItemsCache)) return aggregatedItemsCache;
    const all = await ensureAllItems();
    aggregatedItemsCache = Array.isArray(all) ? all : [];
    return aggregatedItemsCache;
  }

  async function ensureModelOptions(){
    if (!selModelo) return;
    if (buildingModels) return;
    buildingModels = true;
    try{
      const allAgg = await ensureAggregatedItems();
      const selectedMarca = (selMarca && selMarca.value) || '';
      const models = new Set();
      allAgg
        .filter(it => !selectedMarca || itemBrandKey(it) === selectedMarca)
        .forEach(it => { itemVersionValues(it).forEach(m => models.add(m)); });
      const sorted = Array.from(models).sort((a,b)=> a.localeCompare(b));
      const current = filterModelo || selModelo.value;
      // preserve first option (Todos)
      while (selModelo.options.length > 1) selModelo.remove(1);
      sorted.forEach(m => { const o = document.createElement('option'); o.value = m; o.textContent = m; selModelo.appendChild(o); });
      if (current && sorted.includes(current)) {
        selModelo.value = current;
      } else {
        selModelo.value = '';
        filterModelo = '';
      }
    }finally{
      buildingModels = false;
    }
  }

  async function ensureStationOptions(){
    if (!selEstacao) return;
    if (buildingStations) return;
    buildingStations = true;
    try {
      const allAgg = await ensureAggregatedItems();
      const selectedMarca = (selMarca && selMarca.value) || '';
      const selectedModelo = (selModelo && selModelo.value) || '';
      const stations = new Set();
      allAgg
        .filter(it => !selectedMarca || itemBrandKey(it) === selectedMarca)
        .filter(it => !selectedModelo || itemMatchesModel(it, selectedModelo))
        .forEach(it => { (it.estacoes || []).forEach(st => stations.add(st)); });
      const sorted = Array.from(stations).sort((a, b) => a.localeCompare(b, 'pt-BR'));
      const current = filterEstacao || selEstacao.value;
      while (selEstacao.options.length > 1) selEstacao.remove(1);
      sorted.forEach(st => {
        const option = document.createElement('option');
        option.value = st;
        option.textContent = st;
        selEstacao.appendChild(option);
      });
      if (current && sorted.includes(current)) {
        selEstacao.value = current;
      } else {
        selEstacao.value = '';
        filterEstacao = '';
      }
    } finally {
      buildingStations = false;
    }
  }

  async function ensureMarcaOptions(){
    if (!selMarca) return;
    try{
      const allAgg = await ensureAggregatedItems();
      const map = new Map();
      allAgg.forEach(it => {
        const key = it.brandKey || 'outra';
        const name = it.brandName || key;
        if (!map.has(key)) map.set(key, name);
      });
      const entries = Array.from(map.entries()).sort((a,b) => a[1].localeCompare(b[1]));
      // preserve first option (Todas)
      const current = filterMarca || selMarca.value;
      while (selMarca.options.length > 1) selMarca.remove(1);
      entries.forEach(([key,name]) => {
        const o = document.createElement('option'); o.value = key; o.textContent = name; selMarca.appendChild(o);
      });
      if (current && entries.some(([key]) => key === current)) {
        selMarca.value = current;
      }
    }catch(e){ /* ignore */ }
  }

  function updateSummaryStats(_allItems, _filteredItems, _pageItems){
    const el = (id) => document.getElementById(id);
    const totalCountEl = el('totalCount');
    const uniqueCountEl = el('uniqueCount');
    const withImageCountEl = el('withImageCount');
    const brandsCountEl = el('brandsCount');
    const activeFiltersCountEl = el('activeFiltersCount');
    
    if (totalCountEl && _allItems) totalCountEl.textContent = formatNumber(_allItems.length);
    if (uniqueCountEl && _filteredItems) uniqueCountEl.textContent = formatNumber(_filteredItems.length);
    
    if (withImageCountEl && _allItems) {
      withImageCountEl.textContent = formatNumber(_allItems.filter(it => it.hasImage).length);
    }
    if (brandsCountEl && _allItems) {
      const brands = new Set(_allItems.map(it => it.brandKey).filter(Boolean));
      brandsCountEl.textContent = formatNumber(brands.size);
    }
    if (activeFiltersCountEl) {
      let c = 0;
      if (filterMarca) c++;
      if (filterModelo) c++;
      if (filterEstacao) c++;
      if (filterImageOnly) c++;
      if (busca && busca.value && busca.value.trim()) c++;
      activeFiltersCountEl.textContent = c;
    }
  }

  function setFiltersPanel(open){
    if (!filterPanel || !btnToggleFilters) return;
    filterPanel.classList.toggle('hidden', !open);
    btnToggleFilters.setAttribute('aria-expanded', String(open));
    const iconSvg = '<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 4a1 1 0 011-1h16a1 1 0 011 1v2.586a1 1 0 01-.293.707l-6.414 6.414a1 1 0 00-.293.707V17l-4 4v-6.586a1 1 0 00-.293-.707L3.293 7.293A1 1 0 013 6.586V4z"/></svg>';
    btnToggleFilters.innerHTML = open
      ? `<svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 18L18 6M6 6l12 12"/></svg><span class="hidden sm:inline">Fechar</span>`
      : `${iconSvg}<span class="hidden sm:inline">Filtros</span>`;
  }

  function writeStateToUrl(){
    try {
      const url = new URL(window.location.href);
      const params = url.searchParams;
      const q = (busca && busca.value || '').trim();
      if (q) params.set('q', q); else params.delete('q');
      if (filterMarca) params.set('marca', filterMarca); else params.delete('marca');
      if (filterModelo) params.set('modelo', filterModelo); else params.delete('modelo');
      if (filterEstacao) params.set('estacao', filterEstacao); else params.delete('estacao');
      if (filterImageOnly) params.set('imagem', '1'); else params.delete('imagem');
      if (sortMode && sortMode !== 'relevance') params.set('sort', sortMode); else params.delete('sort');
      if (perPage && perPage !== 24) params.set('size', String(perPage)); else params.delete('size');
      window.history.replaceState({}, '', `${url.pathname}?${params.toString()}`.replace(/\?$/, ''));
    } catch (error) {
      // ignore url sync issues
    }
  }

  function hydrateStateFromUrl(){
    try {
      const params = new URL(window.location.href).searchParams;
      const q = params.get('q') || '';
      const marca = params.get('marca') || '';
      const modelo = params.get('modelo') || '';
      const estacao = params.get('estacao') || '';
      const imagem = params.get('imagem') === '1';
      const sort = params.get('sort') || 'relevance';
      const size = params.get('size') || '';
      if (busca) busca.value = q;
      if (selMarca) selMarca.value = marca;
      if (selModelo) selModelo.value = modelo;
      if (selEstacao) selEstacao.value = estacao;
      if (chkImageOnly) chkImageOnly.checked = imagem;
      if (selSort && Array.from(selSort.options).some(option => option.value === sort)) selSort.value = sort;
      if (selSize && Array.from(selSize.options).some(option => option.value === size)) selSize.value = size;
      filterMarca = marca;
      filterModelo = modelo;
      filterEstacao = estacao;
      filterImageOnly = imagem;
      sortMode = sort;
      if (size) perPage = parseInt(size, 10) || perPage;
    } catch (error) {
      // ignore hydration issues
    }
  }

  async function renderMaster(){
    const allItems = await ensureAggregatedItems();
    const q = busca && busca.value || '';
    let items = allItems.filter(obj => rowMatchesQ(obj, q));
    if (filterMarca){ items = items.filter(it => itemBrandKey(it) === filterMarca); }
    if (filterModelo){ items = items.filter(it => itemMatchesModel(it, filterModelo)); }
    if (filterEstacao){ items = items.filter(it => itemMatchesStation(it, filterEstacao)); }
    if (filterImageOnly){ items = items.filter(it => it.hasImage); }
    items = sortItems(items, q);
    total = items.length;
    const totalPages = Math.max(1, Math.ceil(total / perPage));
    const lastPage = totalPages - 1;
    if (page > lastPage) page = lastPage;
    const startIdx = page * perPage;
    const pageItems = items.slice(startIdx, startIdx + perPage);
    lastItems = pageItems;
    updateFilterChips(total);
    updateSummaryStats(allItems, items, pageItems);
    gridMaster.innerHTML = pageItems.length ? pageItems.map((it,i)=>cardTemplate(it,i)).join('') : `
      <div class="col-span-full text-center py-16 px-8">
        <div class="flex flex-col items-center gap-3 max-w-sm mx-auto">
          <svg class="w-16 h-16 text-base-content/15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.2">
            <path d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4"/>
          </svg>
          <p class="font-bold text-base-content/60">Nenhuma peça localizada</p>
          <p class="text-sm text-base-content/40">Tente refinar a busca ou remover filtros aplicados.</p>
        </div>
      </div>
    `;
    if (lbl) lbl.textContent = total ? `${page+1} / ${totalPages}` : '0 / 0';
    if (pageRange) {
      const from = total ? startIdx + 1 : 0;
      const to = total ? Math.min(total, startIdx + pageItems.length) : 0;
      pageRange.textContent = `Exibindo ${formatNumber(from)}-${formatNumber(to)} de ${formatNumber(total)}`;
    }
    if (btnPrev) btnPrev.disabled = page <= 0 || !total;
    if (btnFirst) btnFirst.disabled = page <= 0 || !total;
    if (btnNext) btnNext.disabled = page >= lastPage || !total;
    if (btnLast) btnLast.disabled = page >= lastPage || !total;
    writeStateToUrl();
  }

  if (selSize){ selSize.addEventListener('change', ()=>{
    perPage = parseInt(selSize.value||'24',10);
    page = 0;
    fetchPage();
  }); }
  if (btnPrev){ btnPrev.addEventListener('click', ()=>{
    if (page>0){ page--; fetchPage(); }
  }); }
  if (btnNext){ btnNext.addEventListener('click', ()=>{
    if ((page+1)*perPage < total){ page++; fetchPage(); }
  }); }
  if (btnFirst){ btnFirst.addEventListener('click', ()=>{ if (page !== 0){ page = 0; fetchPage(); } }); }
  if (btnLast){ btnLast.addEventListener('click', ()=>{
    const totalPages = Math.max(1, Math.ceil(total / perPage));
    const lastPage = Math.max(0, totalPages - 1);
    if (page !== lastPage){ page = lastPage; fetchPage(); }
  }); }
  if (busca){ let t; busca.addEventListener('input', ()=>{ clearTimeout(t); page = 0; t = setTimeout(fetchPage, 200); }); }

  if (selMarca){ selMarca.addEventListener('change', async ()=>{
    filterMarca = selMarca.value || '';
    await ensureModelOptions();
    await ensureStationOptions();
    page = 0;
    await renderMaster();
  }); }

  if (selModelo){ selModelo.addEventListener('change', async ()=>{
    filterModelo = selModelo.value || '';
    await ensureStationOptions();
    page = 0;
    await renderMaster();
  }); }

  if (selEstacao){ selEstacao.addEventListener('change', async ()=>{
    filterEstacao = selEstacao.value || '';
    page = 0;
    await renderMaster();
  }); }

  if (selSort){ selSort.addEventListener('change', async ()=>{
    sortMode = selSort.value || 'relevance';
    page = 0;
    await renderMaster();
  }); }

  if (chkImageOnly){ chkImageOnly.addEventListener('change', async ()=>{
    filterImageOnly = chkImageOnly.checked;
    page = 0;
    await renderMaster();
  }); }

  if (btnClearFilters){ btnClearFilters.addEventListener('click', async ()=>{
    if (busca) busca.value = '';
    if (selMarca) selMarca.value = '';
    if (selModelo) selModelo.value = '';
    if (selEstacao) selEstacao.value = '';
    if (selSort) selSort.value = 'relevance';
    if (chkImageOnly) chkImageOnly.checked = false;
    filterMarca = '';
    filterModelo = '';
    filterEstacao = '';
    filterImageOnly = false;
    sortMode = 'relevance';
    page = 0;
    await ensureModelOptions();
    await ensureStationOptions();
    await renderMaster();
  }); }

  if (btnToggleFilters){
    btnToggleFilters.addEventListener('click', ()=>{
      const isOpen = filterPanel && !filterPanel.classList.contains('hidden');
      setFiltersPanel(!isOpen);
    });
  }

  const modal = document.getElementById('modal-peca-detail');
  const detail = document.getElementById('detail-content');

  function openDetail(item){
    const { part_number, part_name, part_name_eng, imagem_url, versao, estacao, qtd_carro } = pick(item, ['part_number','part_name','part_name_eng','imagem_url','versao','estacao','qtd_carro']);
    const versoes = itemVersionValues(item);
    const estacoes = Array.isArray(item.estacoes) && item.estacoes.length ? item.estacoes : [estacao].filter(Boolean);
    const brand = resolveBrand(item);
    const qtd = (qtd_carro==null || qtd_carro==='') ? '' : String(qtd_carro);
    const imgHtml = imagem_url
      ? `<img src="${imagem_url}" alt="${safeText(part_number)}" class="object-contain w-full h-full"/>`
      : `<div class="w-full h-full flex items-center justify-center"><svg class="w-16 h-16 text-base-content/15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.2"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></svg></div>`;

    if (detailBadge) {
      detailBadge.textContent = brand.name || '';
      detailBadge.classList.toggle('hidden', !brand.name);
    }

    const versoesTags = versoes.length ? versoes.map(v=>`<span class="badge badge-ghost badge-sm">${safeText(v)}</span>`).join(' ') : '<span class="opacity-50">—</span>';
    const estacoesTags = estacoes.length ? estacoes.map(st=>`<span class="badge badge-ghost badge-sm">${safeText(st)}</span>`).join(' ') : '<span class="opacity-50">—</span>';

    detail.innerHTML = `
      <div class="grid grid-cols-1 lg:grid-cols-5 gap-5">
        <!-- specs col -->
        <div class="lg:col-span-3 space-y-4">
          <div class="detail-spec-grid">
            <div class="detail-spec-cell lg:col-span-2">
              <div class="spec-label">Part Number</div>
              <div class="spec-value font-mono text-primary text-lg">${safeText(part_number||'—')}</div>
            </div>
            <div class="detail-spec-cell">
              <div class="spec-label">Qtd / Carro</div>
              <div class="spec-value text-lg">${qtd||'—'}</div>
            </div>
            <div class="detail-spec-cell">
              <div class="spec-label">Marca / OEM</div>
              <div class="spec-value flex items-center gap-2">${brandIconSVG(brand)} ${safeText(brand.name)}</div>
            </div>
          </div>

          <div class="detail-spec-cell">
            <div class="spec-label">Nome da Peça (PT-BR)</div>
            <div class="spec-value">${safeText(part_name||'—')}</div>
          </div>
          <div class="detail-spec-cell">
            <div class="spec-label">Part Name (English)</div>
            <div class="spec-value text-base-content/70">${safeText(part_name_eng||'—')}</div>
          </div>

          <div class="border border-base-300/40 rounded-xl overflow-hidden">
            <div class="bg-base-200/50 px-4 py-2.5 font-semibold text-sm flex items-center gap-2">
              <svg class="w-4 h-4 opacity-50" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 20h22M5 20V8l7-5 7 5v12"/></svg>
              Aplicação
            </div>
            <div class="p-4 space-y-3">
              <div>
                <div class="text-xs font-semibold uppercase tracking-wider opacity-45 mb-1.5">Versões usadas</div>
                <div class="flex flex-wrap gap-1.5">${versoesTags}</div>
              </div>
              <div>
                <div class="text-xs font-semibold uppercase tracking-wider opacity-45 mb-1.5">Estações</div>
                <div class="flex flex-wrap gap-1.5">${estacoesTags}</div>
              </div>
            </div>
          </div>
        </div>
        <!-- image col -->
        <div class="lg:col-span-2">
          <div class="border border-base-300/40 rounded-xl overflow-hidden h-full">
            <div class="bg-base-200/50 px-4 py-2.5 font-semibold text-sm flex items-center gap-2">
              <svg class="w-4 h-4 opacity-50" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></svg>
              Imagem
            </div>
            <div class="peca-detail-image-frame p-4">${imgHtml}</div>
          </div>
        </div>
      </div>`;
    detail.scrollTop = 0;
    if (modal && modal.showModal) modal.showModal();
  }

  function onGridClick(ev){
    const card = ev.target.closest('[data-idx]');
    if (!card) return;
    const idx = parseInt(card.getAttribute('data-idx')||'-1',10);
    if (isNaN(idx) || idx<0 || idx>=lastItems.length) return;
    openDetail(lastItems[idx]);
  }
  gridMaster.addEventListener('click', onGridClick);

  (async function(){
    hydrateStateFromUrl();
    setFiltersPanel(isFilterActive());
    renderSkeleton();
    await renderMaster();
    try{ await ensureMarcaOptions(); }catch(e){ /* ignore */ }
    try{ await ensureModelOptions(); }catch(e){ /* ignore */ }
    try{ await ensureStationOptions(); }catch(e){ /* ignore */ }
  })();
})();
