// Sub-Partes › Estoque: saldo por sub-parte, com detalhamento por endereço e exportação da seleção filtrada.
document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('estoque-root');
  if (!root) return;

  const $ = (id) => document.getElementById(id);
  const urls = { data: root.dataset.url || '', export: root.dataset.exportUrl || '', catalogo: root.dataset.catalogoUrl || '' };
  const params = new URLSearchParams(window.location.search);
  const COLS = 8;

  const els = {
    search: $('estoque-search'), marca: $('estoque-marca'), modelo: $('estoque-modelo'), sort: $('estoque-sort'),
    clear: $('estoque-clear'), perPage: $('estoque-per-page'), count: $('estoque-count'), tbody: $('estoque-tbody'),
    pageInfo: $('estoque-page-info'), first: $('e-pg-first'), prev: $('e-pg-prev'), next: $('e-pg-next'), last: $('e-pg-last'),
    refresh: $('estoque-refresh'), exportBtn: $('estoque-export'),
    kpiItens: $('estoque-kpi-itens'), kpiPecas: $('estoque-kpi-pecas'), kpiEnderecos: $('estoque-kpi-enderecos'),
  };

  const state = {
    q: params.get('q') || '', marca: params.get('marca') || '', modelo: params.get('modelo') || '',
    sort: params.get('sort') || 'marca', page: 1, totalPages: 1, total: 0, expanded: new Set(), ticket: 0,
  };

  const fmt = (value) => new Intl.NumberFormat('pt-BR').format(Number(value || 0));
  const dash = (value) => String(value ?? '').trim() || '—';
  const keyOf = (item) => `${item.marca}|${item.sub_number}|${item.part_number}`.toUpperCase();

  // "YYYY-MM-DD HH:MM:SS" (horário de Brasília gravado pelo servidor) → "DD/MM/YYYY HH:MM".
  function brDateTime(value) {
    const match = String(value || '').match(/^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/);
    if (!match) return dash(value);
    return `${match[3]}/${match[2]}/${match[1]}${match[4] ? ` ${match[4]}:${match[5]}` : ''}`;
  }

  function h(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    Object.entries(attrs).forEach(([key, value]) => {
      if (value === undefined || value === null || value === false) return;
      if (key === 'class') node.className = value;
      else if (key === 'text') node.textContent = value;
      else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? '' : value);
    });
    (Array.isArray(children) ? children : [children]).filter(Boolean).forEach((child) => {
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    });
    return node;
  }

  function photo(item) {
    const fallback = h('span', { class: 'sp-thumb sp-thumb-fallback', text: 'Sem foto' });
    const src = String(item.foto_url || '').trim();
    if (!src) return fallback;
    const img = h('img', { src, alt: dash(item.sub_name), class: 'sp-thumb', loading: 'lazy' });
    img.addEventListener('error', () => img.replaceWith(fallback), { once: true });
    return img;
  }

  function filterParams() {
    const query = new URLSearchParams();
    if (state.q) query.set('q', state.q);
    if (state.marca) query.set('marca', state.marca);
    if (state.modelo) query.set('modelo', state.modelo);
    return query;
  }

  function syncUrl() {
    const url = new URL(window.location.href);
    url.search = '';
    filterParams().forEach((value, key) => url.searchParams.set(key, value));
    if (state.sort !== 'marca') url.searchParams.set('sort', state.sort);
    window.history.replaceState(null, '', url.toString());
  }

  function fillSelect(select, values, current, emptyLabel) {
    const all = [...values];
    if (current && !all.some((value) => value.toLowerCase() === current.toLowerCase())) all.push(current);
    select.replaceChildren(new Option(emptyLabel, ''), ...all.map((value) => new Option(value, value)));
    select.value = all.find((value) => value.toLowerCase() === current.toLowerCase()) || '';
  }

  function messageRow(kind, message, retry) {
    const cell = h('td', { colspan: String(COLS), class: `py-10 text-center text-sm ${kind === 'error' ? 'text-error' : 'text-base-content/60'}` });
    if (kind === 'loading') cell.append(h('span', { class: 'loading loading-spinner loading-sm mr-2 align-middle' }));
    cell.append(message);
    const hasFilters = state.q || state.marca || state.modelo;
    if (retry) cell.append(h('div', { class: 'mt-3' }, h('button', { type: 'button', class: 'btn btn-sm btn-outline', text: 'Tentar novamente', onclick: retry })));
    else if (kind === 'empty' && hasFilters) cell.append(h('div', { class: 'mt-3' }, h('button', { type: 'button', class: 'btn btn-sm btn-outline', text: 'Limpar filtros', onclick: clearFilters })));
    return h('tr', {}, cell);
  }

  function addressChips(item) {
    const list = item.enderecos || [];
    const chips = list.slice(0, 3).map((addr) => h('span', { class: 'sp-chip sp-mono', title: `${addr.endereco}: ${fmt(addr.qtd)} un.`, text: addr.endereco || '—' }));
    if (list.length > 3) chips.push(h('span', { class: 'sp-chip', title: 'Expanda a linha para ver todos', text: `+${list.length - 3}` }));
    return h('div', { class: 'flex max-w-[18rem] flex-wrap gap-1' }, chips.length ? chips : '—');
  }

  function detailRow(item, detailId) {
    const catalog = new URL(urls.catalogo, window.location.origin);
    catalog.searchParams.set('q', item.sub_number || '');
    const rows = (item.enderecos || []).map((addr) => h('tr', {}, [
      h('td', { class: 'sp-mono font-bold', text: dash(addr.endereco) }),
      h('td', { class: 'whitespace-nowrap', text: brDateTime(addr.data_entrada) }),
      h('td', { class: 'sp-qty text-right', text: fmt(addr.qtd) }),
    ]));
    return h('tr', { id: detailId, class: 'bg-base-200/40' }, h('td', { colspan: String(COLS), class: 'px-4 py-3' }, [
      h('div', { class: 'flex flex-col gap-3 md:flex-row md:items-start' }, [
        h('div', { class: 'overflow-x-auto rounded-lg border border-base-300 bg-base-100 md:w-[30rem]' }, h('table', { class: 'table table-xs' }, [
          h('thead', {}, h('tr', {}, [h('th', { text: 'Endereço' }), h('th', { text: 'Última entrada no endereço' }), h('th', { class: 'text-right', text: 'Qtd' })])),
          h('tbody', {}, rows),
        ])),
        h('div', { class: 'space-y-1 text-sm' }, [
          h('p', {}, [h('span', { class: 'text-base-content/60', text: 'Peça: ' }), h('span', { class: 'sp-mono font-bold', text: dash(item.part_number) }), ` · ${dash(item.part_name)}`]),
          h('p', {}, [h('span', { class: 'text-base-content/60', text: 'Total: ' }), h('strong', { class: 'sp-qty', text: `${fmt(item.qtd_total)} un.` }), ` em ${item.enderecos?.length || 0} endereço(s)`]),
          h('a', { class: 'link link-primary inline-block pt-1', href: catalog.toString(), text: 'Ver no catálogo de subcomponentes' }),
        ]),
      ]),
    ]));
  }

  function itemRows(item, index) {
    const key = keyOf(item);
    const detailId = `estoque-detail-${index}`;
    const expanded = state.expanded.has(key);
    const toggle = () => {
      if (state.expanded.has(key)) state.expanded.delete(key); else state.expanded.add(key);
      render(state.items);
    };
    const row = h('tr', {
      class: 'sp-row', tabindex: '0', 'aria-expanded': String(expanded), 'aria-controls': detailId,
      onclick: toggle,
      onkeydown: (event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); toggle(); } },
    }, [
      h('td', {}, h('i', { class: `bi ${expanded ? 'bi-chevron-down' : 'bi-chevron-right'} text-base-content/50`, 'aria-hidden': 'true' })),
      h('td', {}, photo(item)),
      h('td', { class: 'min-w-[13rem]' }, [
        h('span', { class: 'sp-mono block font-bold text-primary', text: dash(item.sub_number) }),
        h('span', { class: 'sp-clamp-2 text-sm font-semibold', title: item.sub_name || '', text: dash(item.sub_name) }),
      ]),
      h('td', { class: 'min-w-[13rem]' }, [
        h('span', { class: 'sp-mono block text-xs font-bold', text: dash(item.part_number) }),
        h('span', { class: 'sp-clamp-2 text-xs text-base-content/65', title: item.part_name || '', text: dash(item.part_name) }),
      ]),
      h('td', { class: 'whitespace-nowrap' }, [
        h('span', { class: 'block text-sm', text: dash(item.modelo) }),
        h('span', { class: 'badge badge-outline badge-sm mt-1', text: dash(item.marca) }),
      ]),
      h('td', {}, addressChips(item)),
      h('td', { class: 'whitespace-nowrap text-sm', text: brDateTime(item.ultima_entrada) }),
      h('td', { class: 'sp-qty text-right text-base', text: fmt(item.qtd_total) }),
    ]);
    return expanded ? [row, detailRow(item, detailId)] : [row];
  }

  function render(items) {
    state.items = items;
    els.tbody.replaceChildren(...items.flatMap(itemRows));
  }

  async function load() {
    const ticket = ++state.ticket;
    const url = new URL(urls.data, window.location.origin);
    filterParams().forEach((value, key) => url.searchParams.set(key, value));
    url.searchParams.set('sort', state.sort);
    url.searchParams.set('page', String(state.page));
    url.searchParams.set('per_page', els.perPage.value || '25');
    els.count.textContent = 'Carregando...';
    if (!state.items?.length) els.tbody.replaceChildren(messageRow('loading', 'Carregando estoque...'));
    els.clear.disabled = !(state.q || state.marca || state.modelo);
    try {
      const response = await fetch(url.toString(), { credentials: 'same-origin', headers: { Accept: 'application/json' } });
      if (!(response.headers.get('content-type') || '').includes('application/json')) {
        throw new Error(response.redirected || response.status === 401 ? 'Sessão expirada. Recarregue a página.' : `Resposta inesperada do servidor (${response.status}).`);
      }
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || `Falha ao carregar (${response.status}).`);
      if (ticket !== state.ticket) return;

      state.total = Number(data.total || 0);
      state.totalPages = Number(data.total_pages || 1);
      if (state.page > state.totalPages) { state.page = state.totalPages; load(); return; }
      fillSelect(els.marca, data.facets?.marcas || [], state.marca, 'Todas as marcas');
      fillSelect(els.modelo, data.facets?.modelos || [], state.modelo, 'Todos os modelos');
      els.kpiItens.textContent = fmt(data.summary?.itens);
      els.kpiPecas.textContent = fmt(data.summary?.pecas);
      els.kpiEnderecos.textContent = fmt(data.summary?.enderecos);

      const items = Array.isArray(data.items) ? data.items : [];
      if (!items.length) {
        state.items = [];
        els.tbody.replaceChildren(messageRow('empty', state.q || state.marca || state.modelo ? 'Nenhuma sub-parte com saldo corresponde aos filtros.' : 'Nenhuma sub-parte em estoque.'));
      } else {
        render(items);
      }
      els.count.textContent = state.total
        ? `${fmt(state.total)} sub-parte${state.total === 1 ? '' : 's'} com saldo · exibindo ${fmt(data.start)}–${fmt(data.end)}`
        : 'Sem saldo para os filtros atuais';
      els.pageInfo.textContent = state.total ? `Página ${state.page} de ${state.totalPages}` : '—';
    } catch (error) {
      if (ticket !== state.ticket) return;
      state.items = [];
      els.count.textContent = 'Erro ao carregar';
      els.tbody.replaceChildren(messageRow('error', error.message || 'Erro ao carregar o estoque.', load));
      els.pageInfo.textContent = '—';
    }
    els.first.disabled = els.prev.disabled = state.page <= 1;
    els.next.disabled = els.last.disabled = state.page >= state.totalPages;
  }

  function apply() {
    state.q = els.search.value.trim();
    state.marca = els.marca.value;
    state.modelo = els.modelo.value;
    state.sort = els.sort.value || 'marca';
    state.page = 1;
    state.expanded.clear();
    syncUrl();
    load();
  }

  function clearFilters() {
    els.search.value = '';
    els.marca.value = '';
    els.modelo.value = '';
    apply();
  }

  let timer = null;
  els.search.addEventListener('input', () => { window.clearTimeout(timer); timer = window.setTimeout(apply, 350); });
  els.marca.addEventListener('change', () => { els.modelo.value = ''; apply(); });
  els.modelo.addEventListener('change', apply);
  els.sort.addEventListener('change', apply);
  els.clear.addEventListener('click', clearFilters);
  els.perPage.addEventListener('change', () => { state.page = 1; load(); });
  els.refresh.addEventListener('click', load);
  els.first.addEventListener('click', () => { state.page = 1; load(); });
  els.prev.addEventListener('click', () => { state.page = Math.max(1, state.page - 1); load(); });
  els.next.addEventListener('click', () => { state.page = Math.min(state.totalPages, state.page + 1); load(); });
  els.last.addEventListener('click', () => { state.page = state.totalPages; load(); });
  els.exportBtn.addEventListener('click', () => {
    const url = new URL(urls.export, window.location.origin);
    filterParams().forEach((value, key) => url.searchParams.set(key, value));
    window.location.href = url.toString();
  });

  els.search.value = state.q;
  els.sort.value = ['marca', 'qtd_desc', 'entrada_desc', 'entrada_asc'].includes(state.sort) ? state.sort : 'marca';
  state.sort = els.sort.value;
  load();
});
