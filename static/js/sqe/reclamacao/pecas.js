/* SQE › Consultas › Peças: busca no catálogo Master com lista/grade e ficha lateral. */
(function () {
  const root = document.getElementById('sqe-pecas-root');
  if (!root) return;

  const $ = (id) => document.getElementById(id);
  const els = {
    search: $('busca-master'),
    brands: $('cp-brand-chips'),
    version: $('filter-modelo'),
    station: $('filter-estacao'),
    sort: $('sort-master'),
    imageOnly: $('filter-image-only'),
    clear: $('btn-clear-filters'),
    count: $('result-count'),
    range: $('page-range'),
    status: $('cp-status'),
    body: $('tab-master'),
    size: $('page-size'),
    first: $('btn-first'),
    prev: $('btn-prev'),
    next: $('btn-next'),
    last: $('btn-last'),
    pageLabel: $('page-label'),
    aside: $('cp-detail'),
    modal: $('modal-peca-detail'),
    modalContent: $('detail-content'),
    statTotal: $('stat-total'),
    statImage: $('stat-image'),
    statNacional: $('stat-nacional'),
  };
  const BRAND_LOGOS = {
    chery: root.dataset.brandChery,
    changan: root.dataset.brandChangan,
    hyundai: root.dataset.brandHyundai,
  };
  const VIEW_KEY = 'qapp:sqe-pecas:view';
  const wideScreen = window.matchMedia('(min-width: 1280px)');

  const state = {
    items: [],
    q: '',
    brand: '',
    version: '',
    station: '',
    imageOnly: false,
    sort: 'relevance',
    view: 'lista',
    page: 0,
    perPage: 50,
    filtered: [],
    pageItems: [],
    selectedKey: '',
  };

  // ---------- utilitários ----------
  const escapeHtml = (value) => String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const fold = (value) => String(value == null ? '' : value).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  const formatNumber = (value) => new Intl.NumberFormat('pt-BR').format(Number(value) || 0);
  const normalizeVersion = (value) => String(value || '').toUpperCase().replace(/_/g, ' ').replace(/\s+/g, ' ').trim();
  const itemKey = (item) => item.part_number ? `PN:${String(item.part_number).toUpperCase()}` : `NM:${fold(item.part_name)}`;
  const versionsOf = (item) => (item.versoes || []).map(normalizeVersion).filter(Boolean);
  const notify = (kind, message) => {
    if (typeof window.showToast === 'function') window.showToast(kind, message);
  };

  function prepare(item) {
    const versions = versionsOf(item);
    return {
      ...item,
      _versions: versions,
      _brandKey: item.isNacional ? 'nacional' : (item.brandKey || 'outra'),
      _brandName: item.isNacional ? 'Nacional' : (item.brandName || 'Sem marca'),
      _pn: fold(item.part_number),
      _name: fold(item.part_name),
      _nameEn: fold(item.part_name_eng),
      _haystack: fold([item.part_number, item.part_name, item.part_name_eng, item.titulo_op,
        versions.join(' '), (item.estacoes || []).join(' '), (item.models || []).join(' ')].join(' ')),
    };
  }

  function score(item, terms) {
    let total = 0;
    terms.forEach((term) => {
      if (item._pn === term) total += 130;
      else if (item._pn.startsWith(term)) total += 80;
      else if (item._pn.includes(term)) total += 45;
      if (item._name === term) total += 90;
      else if (item._name.startsWith(term)) total += 55;
      else if (item._name.includes(term)) total += 35;
      else if (item._nameEn.includes(term)) total += 25;
      if (item._versions.some((v) => fold(v).includes(term))) total += 18;
    });
    return total;
  }

  function brandMark(key, name, size) {
    const logo = BRAND_LOGOS[key];
    if (logo) return `<img class="cp-brand-logo cp-brand-logo--${size || 'sm'}" src="${escapeHtml(logo)}" alt="" loading="lazy" decoding="async" onerror="this.replaceWith(Object.assign(document.createElement('span'),{className:'cp-brand-letter',textContent:'${escapeHtml((name || '?')[0])}'}))">`;
    if (key === 'nacional') return '<span class="cp-brand-letter cp-brand-letter--br" aria-hidden="true">BR</span>';
    return `<span class="cp-brand-letter" aria-hidden="true">${escapeHtml((name || '?')[0])}</span>`;
  }

  function thumbHtml(item, className) {
    const src = item.imagem_url;
    if (!src) return `<span class="${className} is-empty" title="Sem imagem"><i class="bi bi-image" aria-hidden="true"></i></span>`;
    // Carregada só quando aparece na tela; se falhar, o ícone substitui a imagem (não sobrepõe).
    return `<span class="${className}"><img src="${escapeHtml(src)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer"
      onerror="this.parentNode.classList.add('is-empty');this.replaceWith(Object.assign(document.createElement('i'),{className:'bi bi-image'}));"></span>`;
  }

  // ---------- filtros ----------
  function matchesBase(item, terms, skip) {
    if (terms.length && !terms.every((term) => item._haystack.includes(term))) return false;
    if (skip !== 'brand' && state.brand && item._brandKey !== state.brand) return false;
    if (skip !== 'version' && state.version && !item._versions.includes(state.version)) return false;
    if (skip !== 'station' && state.station && !(item.estacoes || []).includes(state.station)) return false;
    if (state.imageOnly && !item.hasImage) return false;
    return true;
  }

  function terms() {
    return fold(state.q).split(/\s+/).filter(Boolean);
  }

  function renderBrandChips() {
    const t = terms();
    const counts = new Map();
    let all = 0;
    state.items.forEach((item) => {
      if (!matchesBase(item, t, 'brand')) return;
      all += 1;
      const entry = counts.get(item._brandKey) || { name: item._brandName, n: 0 };
      entry.n += 1;
      counts.set(item._brandKey, entry);
    });
    const order = ['chery', 'changan', 'hyundai', 'nacional'];
    const keys = [...counts.keys()].sort((a, b) => {
      const ia = order.indexOf(a); const ib = order.indexOf(b);
      return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
    });
    if (state.brand && !counts.has(state.brand)) counts.set(state.brand, { name: state.brand, n: 0 }) && keys.push(state.brand);
    const chip = (key, label, n, mark) => `<button type="button" class="cp-chip" data-brand="${escapeHtml(key)}" aria-pressed="${state.brand === key}">
      ${mark || ''}<span>${escapeHtml(label)}</span><span class="cp-chip-count">${formatNumber(n)}</span></button>`;
    els.brands.innerHTML = chip('', 'Todas', all, '<i class="bi bi-collection" aria-hidden="true"></i>')
      + keys.map((key) => chip(key, counts.get(key).name, counts.get(key).n, brandMark(key, counts.get(key).name))).join('');
  }

  function fillSelect(select, values, current, emptyLabel) {
    const options = [`<option value="">${emptyLabel}</option>`]
      .concat(values.map(([value, n]) => `<option value="${escapeHtml(value)}">${escapeHtml(value)} (${formatNumber(n)})</option>`));
    select.innerHTML = options.join('');
    if (current && values.some(([value]) => value === current)) select.value = current;
    else select.value = '';
    return select.value;
  }

  function renderFacetOptions() {
    const t = terms();
    const versionCounts = new Map();
    const stationCounts = new Map();
    state.items.forEach((item) => {
      if (matchesBase(item, t, 'version')) item._versions.forEach((v) => versionCounts.set(v, (versionCounts.get(v) || 0) + 1));
      if (matchesBase(item, t, 'station')) (item.estacoes || []).forEach((s) => stationCounts.set(s, (stationCounts.get(s) || 0) + 1));
    });
    const sorted = (map) => [...map.entries()].sort((a, b) => a[0].localeCompare(b[0], 'pt-BR', { numeric: true }));
    state.version = fillSelect(els.version, sorted(versionCounts), state.version, 'Todas');
    state.station = fillSelect(els.station, sorted(stationCounts), state.station, 'Todas');
  }

  function applyFilters() {
    const t = terms();
    const list = state.items.filter((item) => matchesBase(item, t));
    const collator = (a, b) => String(a || '').localeCompare(String(b || ''), 'pt-BR', { numeric: true });
    if (state.sort === 'pn-asc') list.sort((a, b) => collator(a.part_number, b.part_number));
    else if (state.sort === 'name-asc') list.sort((a, b) => collator(a.part_name, b.part_name));
    else if (state.sort === 'brand-asc') list.sort((a, b) => collator(a._brandName, b._brandName) || collator(a.part_name, b.part_name));
    else if (state.sort === 'versions-desc') list.sort((a, b) => b._versions.length - a._versions.length || collator(a.part_name, b.part_name));
    else if (t.length) {
      const scored = list.map((item) => [score(item, t), item]);
      scored.sort((a, b) => b[0] - a[0] || collator(a[1].part_name, b[1].part_name));
      state.filtered = scored.map(([, item]) => item);
      return;
    }
    state.filtered = list;
  }

  // ---------- resultados ----------
  function renderList(items) {
    const rows = items.map((item, idx) => {
      const versions = item._versions;
      const selected = itemKey(item) === state.selectedKey;
      return `<tr data-idx="${idx}" tabindex="0" class="${selected ? 'is-selected' : ''}" aria-selected="${selected}">
        <td class="cp-col-thumb">${thumbHtml(item, 'cp-thumb')}</td>
        <td class="cp-col-pn"><span class="cp-mono cp-pn">${escapeHtml(item.part_number || '—')}</span>${item.isNacional ? '<span class="badge badge-success badge-outline badge-xs">Nacional</span>' : ''}</td>
        <td class="cp-col-name"><div class="cp-name" title="${escapeHtml(item.part_name || '')}">${escapeHtml(item.part_name || '—')}</div>
          ${item.part_name_eng ? `<div class="cp-name-en" title="${escapeHtml(item.part_name_eng)}">${escapeHtml(item.part_name_eng)}</div>` : ''}</td>
        <td class="cp-col-brand"><span class="cp-brand">${brandMark(item._brandKey, item._brandName)}<span>${escapeHtml(item._brandName)}</span></span></td>
        <td class="cp-col-versions" title="${escapeHtml(versions.join(', '))}">${versions.slice(0, 1).map((v) => `<span class="cp-tag">${escapeHtml(v)}</span>`).join('')}${versions.length > 1 ? `<span class="cp-more">+${versions.length - 1}</span>` : ''}${versions.length ? '' : '<span class="cp-muted">—</span>'}</td>
        <td class="cp-col-num">${item.qtd_carro || '—'}</td>
      </tr>`;
    }).join('');
    return `<div class="cp-table-wrap"><table class="table table-sm cp-table">
      <caption class="sr-only">Peças encontradas</caption>
      <thead><tr><th scope="col"><span class="sr-only">Imagem</span></th><th scope="col">Part Number</th><th scope="col">Peça</th><th scope="col">Marca</th><th scope="col">Versões</th><th scope="col" class="cp-col-num">Qtd/carro</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`;
  }

  function renderGrid(items) {
    return `<ul class="cp-grid">${items.map((item, idx) => {
      const selected = itemKey(item) === state.selectedKey;
      return `<li><button type="button" class="cp-card${selected ? ' is-selected' : ''}" data-idx="${idx}" aria-pressed="${selected}">
        ${thumbHtml(item, 'cp-card-media')}
        <span class="cp-card-body">
          <span class="cp-mono cp-pn">${escapeHtml(item.part_number || '—')}</span>
          <span class="cp-card-name">${escapeHtml(item.part_name || '—')}</span>
          <span class="cp-card-meta"><span class="cp-brand">${brandMark(item._brandKey, item._brandName)}<span>${escapeHtml(item._brandName)}</span></span>
            <span>${item._versions.length} ${item._versions.length === 1 ? 'versão' : 'versões'}</span></span>
        </span>
      </button></li>`;
    }).join('')}</ul>`;
  }

  function renderSkeleton() {
    els.body.setAttribute('aria-busy', 'true');
    els.body.innerHTML = `<div class="cp-skeleton">${'<span></span>'.repeat(8)}</div>`;
  }

  function renderResults() {
    applyFilters();
    const total = state.filtered.length;
    const pages = Math.max(1, Math.ceil(total / state.perPage));
    state.page = Math.min(state.page, pages - 1);
    const start = state.page * state.perPage;
    state.pageItems = state.filtered.slice(start, start + state.perPage);

    els.count.textContent = `${formatNumber(total)} ${total === 1 ? 'peça' : 'peças'}`;
    els.range.textContent = total ? `${formatNumber(start + 1)}–${formatNumber(start + state.pageItems.length)}` : '';
    els.pageLabel.textContent = total ? `Página ${state.page + 1} de ${pages}` : '—';
    els.first.disabled = els.prev.disabled = state.page <= 0;
    els.next.disabled = els.last.disabled = state.page >= pages - 1;
    els.body.setAttribute('aria-busy', 'false');

    if (!total) {
      els.body.innerHTML = `<div class="cp-empty"><i class="bi bi-search" aria-hidden="true"></i>
        <strong>Nenhuma peça encontrada</strong>
        <span>Revise o Part Number ou remova algum filtro.</span>
        ${hasFilters() ? '<button type="button" class="btn btn-sm btn-outline" data-action="clear">Limpar filtros</button>' : ''}</div>`;
    } else {
      els.body.innerHTML = state.view === 'grade' ? renderGrid(state.pageItems) : renderList(state.pageItems);
    }
    els.clear.disabled = !hasFilters();
    syncUrl();
  }

  function hasFilters() {
    return Boolean(state.q.trim() || state.brand || state.version || state.station || state.imageOnly);
  }

  function refresh(resetPage) {
    if (resetPage) state.page = 0;
    renderBrandChips();
    renderFacetOptions();
    renderResults();
  }

  // ---------- ficha da peça ----------
  function detailHtml(item) {
    const chips = (values, empty) => values.length
      ? values.map((v) => `<span class="cp-tag">${escapeHtml(v)}</span>`).join('')
      : `<span class="cp-muted">${empty}</span>`;
    const image = item.imagem_url
      ? `<a class="cp-detail-media" href="${escapeHtml(item.imagem_url)}" target="_blank" rel="noopener noreferrer" title="Abrir imagem original em nova aba">
          <img src="${escapeHtml(item.imagem_url)}" alt="Imagem da peça ${escapeHtml(item.part_number || '')}" loading="lazy" decoding="async" referrerpolicy="no-referrer"
            onerror="this.parentNode.classList.add('is-empty');this.replaceWith(Object.assign(document.createElement('i'),{className:'bi bi-image'}));">
        </a>`
      : '<div class="cp-detail-media is-empty" title="Sem imagem"><i class="bi bi-image" aria-hidden="true"></i></div>';
    return `<article class="cp-detail-card">
      <header class="cp-detail-head">
        <div>
          <p class="cp-detail-brand">${brandMark(item._brandKey, item._brandName, 'md')}<span>${escapeHtml(item._brandName)}</span>
            ${item.isNacional ? '<span class="badge badge-success badge-outline badge-sm">Nacional</span>' : ''}</p>
          <h3 class="cp-mono cp-detail-pn">${escapeHtml(item.part_number || '—')}</h3>
        </div>
        <button type="button" class="btn btn-sm btn-outline" data-action="copy" ${item.part_number ? '' : 'disabled'}>
          <i class="bi bi-clipboard" aria-hidden="true"></i> Copiar PN
        </button>
      </header>
      ${image}
      <dl class="cp-detail-data">
        <div class="is-wide"><dt>Nome (PT-BR)</dt><dd>${escapeHtml(item.part_name || '—')}</dd></div>
        <div class="is-wide"><dt>Part name (EN)</dt><dd>${escapeHtml(item.part_name_eng || '—')}</dd></div>
        <div><dt>Qtd. por carro</dt><dd>${escapeHtml(item.qtd_carro || '—')}</dd></div>
        <div><dt>Carros</dt><dd>${escapeHtml((item.models || []).map((m) => String(m).toUpperCase()).join(', ') || '—')}</dd></div>
      </dl>
      <section class="cp-detail-section"><h4>Versões <span>${item._versions.length}</span></h4><div class="cp-tags">${chips(item._versions, 'Nenhuma versão informada')}</div></section>
      <section class="cp-detail-section"><h4>Estações <span>${(item.estacoes || []).length}</span></h4><div class="cp-tags cp-tags--scroll">${chips(item.estacoes || [], 'Nenhuma estação informada')}</div></section>
    </article>`;
  }

  function openDetail(idx) {
    const item = state.pageItems[idx];
    if (!item) return;
    state.selectedKey = itemKey(item);
    els.body.querySelectorAll('[data-idx]').forEach((node) => {
      const on = Number(node.dataset.idx) === idx;
      node.classList.toggle('is-selected', on);
      node.setAttribute(node.tagName === 'TR' ? 'aria-selected' : 'aria-pressed', String(on));
    });
    if (wideScreen.matches) {
      els.aside.innerHTML = detailHtml(item);
      els.aside.dataset.idx = String(idx);
    } else {
      els.modalContent.innerHTML = detailHtml(item);
      els.modalContent.dataset.idx = String(idx);
      if (typeof els.modal.showModal === 'function' && !els.modal.open) els.modal.showModal();
    }
  }

  async function copyPartNumber(container) {
    const item = state.pageItems[Number(container.dataset.idx)];
    if (!item || !item.part_number) return;
    try {
      await navigator.clipboard.writeText(item.part_number);
      notify('success', `Part Number ${item.part_number} copiado.`);
    } catch (e) {
      notify('error', 'Não foi possível copiar. Selecione o Part Number e use Ctrl+C.');
    }
  }

  // ---------- estado na URL ----------
  function syncUrl() {
    try {
      const url = new URL(window.location.href);
      const set = (key, value, fallback) => { if (value && value !== fallback) url.searchParams.set(key, value); else url.searchParams.delete(key); };
      set('q', state.q.trim());
      set('marca', state.brand);
      set('versao', state.version);
      set('estacao', state.station);
      set('imagem', state.imageOnly ? '1' : '');
      set('sort', state.sort, 'relevance');
      set('view', state.view, 'lista');
      set('size', String(state.perPage), '50');
      set('page', String(state.page + 1), '1');
      window.history.replaceState(window.history.state, '', url);
    } catch (e) { /* URL é conveniência */ }
  }

  function readUrl() {
    const params = new URLSearchParams(window.location.search);
    state.q = params.get('q') || '';
    state.brand = params.get('marca') || '';
    state.version = normalizeVersion(params.get('versao') || params.get('modelo') || '');
    state.station = params.get('estacao') || '';
    state.imageOnly = params.get('imagem') === '1';
    state.sort = params.get('sort') || 'relevance';
    let saved = '';
    try { saved = window.localStorage.getItem(VIEW_KEY) || ''; } catch (e) { saved = ''; }
    state.view = params.get('view') || saved || 'lista';
    if (!['lista', 'grade'].includes(state.view)) state.view = 'lista';
    const size = Number(params.get('size'));
    if ([25, 50, 100].includes(size)) state.perPage = size;
    state.page = Math.max(0, (Number(params.get('page')) || 1) - 1);
    els.search.value = state.q;
    els.imageOnly.checked = state.imageOnly;
    if ([...els.sort.options].some((o) => o.value === state.sort)) els.sort.value = state.sort; else state.sort = 'relevance';
    els.size.value = String(state.perPage);
    applyView();
  }

  function applyView() {
    root.querySelectorAll('[data-view]').forEach((btn) => btn.setAttribute('aria-pressed', String(btn.dataset.view === state.view)));
  }

  // ---------- eventos ----------
  let searchTimer = null;
  els.search.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => { state.q = els.search.value; refresh(true); }, 180);
  });
  els.search.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && els.search.value) { els.search.value = ''; state.q = ''; refresh(true); }
    if (event.key === 'ArrowDown') {
      const first = els.body.querySelector('[data-idx]');
      if (first) { event.preventDefault(); first.focus(); }
    }
  });
  document.addEventListener('keydown', (event) => {
    if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey) return;
    const target = event.target;
    if (target instanceof HTMLElement && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) return;
    event.preventDefault();
    els.search.focus();
  });
  els.brands.addEventListener('click', (event) => {
    const chip = event.target.closest('[data-brand]');
    if (!chip) return;
    state.brand = chip.dataset.brand === state.brand ? '' : chip.dataset.brand;
    refresh(true);
  });
  els.version.addEventListener('change', () => { state.version = els.version.value; refresh(true); });
  els.station.addEventListener('change', () => { state.station = els.station.value; refresh(true); });
  els.sort.addEventListener('change', () => { state.sort = els.sort.value; refresh(true); });
  els.imageOnly.addEventListener('change', () => { state.imageOnly = els.imageOnly.checked; refresh(true); });
  els.size.addEventListener('change', () => { state.perPage = Number(els.size.value) || 50; refresh(true); });

  const clearFilters = () => {
    state.q = ''; state.brand = ''; state.version = ''; state.station = ''; state.imageOnly = false;
    els.search.value = ''; els.imageOnly.checked = false;
    refresh(true);
    els.search.focus();
  };
  els.clear.addEventListener('click', clearFilters);

  root.querySelectorAll('[data-view]').forEach((btn) => btn.addEventListener('click', () => {
    state.view = btn.dataset.view;
    try { window.localStorage.setItem(VIEW_KEY, state.view); } catch (e) { /* opcional */ }
    applyView();
    renderResults();
  }));

  const goTo = (page) => { state.page = page; renderResults(); els.count.scrollIntoView({ block: 'nearest' }); };
  els.first.addEventListener('click', () => goTo(0));
  els.prev.addEventListener('click', () => goTo(Math.max(0, state.page - 1)));
  els.next.addEventListener('click', () => goTo(state.page + 1));
  els.last.addEventListener('click', () => goTo(Math.ceil(state.filtered.length / state.perPage) - 1));

  els.body.addEventListener('click', (event) => {
    if (event.target.closest('[data-action="clear"]')) { clearFilters(); return; }
    const row = event.target.closest('[data-idx]');
    if (row) openDetail(Number(row.dataset.idx));
  });
  els.body.addEventListener('keydown', (event) => {
    const row = event.target.closest('tr[data-idx]');
    if (!row) return;
    if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); openDetail(Number(row.dataset.idx)); }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const sibling = event.key === 'ArrowDown' ? row.nextElementSibling : row.previousElementSibling;
      if (sibling) sibling.focus();
      else if (event.key === 'ArrowUp') els.search.focus();
    }
  });
  [els.aside, els.modalContent].forEach((container) => container.addEventListener('click', (event) => {
    if (event.target.closest('[data-action="copy"]')) copyPartNumber(container);
  }));

  // ---------- carga ----------
  async function load() {
    renderSkeleton();
    els.status.innerHTML = '';
    try {
      const response = await fetch(root.dataset.apiRows, { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data || data.ok === false) throw new Error((data && data.error) || `HTTP ${response.status}`);
      state.items = (Array.isArray(data.items) ? data.items : []).map(prepare);
      els.statTotal.textContent = formatNumber(state.items.length);
      els.statImage.textContent = formatNumber(state.items.filter((i) => i.hasImage).length);
      els.statNacional.textContent = formatNumber(state.items.filter((i) => i.isNacional).length);
      refresh(false);
    } catch (error) {
      els.body.setAttribute('aria-busy', 'false');
      els.body.innerHTML = '';
      els.count.textContent = 'Catálogo indisponível';
      els.status.innerHTML = `<div class="alert alert-error"><i class="bi bi-exclamation-octagon" aria-hidden="true"></i>
        <span>Não foi possível carregar o catálogo de peças. ${escapeHtml(error.message || '')}</span>
        <button type="button" class="btn btn-sm" data-action="retry">Tentar novamente</button></div>`;
      els.status.querySelector('[data-action="retry"]').addEventListener('click', load);
    }
  }

  readUrl();
  load();
})();
