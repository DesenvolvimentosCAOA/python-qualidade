// Sub-Partes › Solicitar: estoque disponível com pedido direto na linha, e acompanhamento dos próprios pedidos.
document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('subpartes-solicitar-root');
  if (!root || !window.SPUI) return;
  const { h, fmt, dash, toast, fetchJson, brDateTime, photo, fillSelect, debounce, messageRow, pager, PEDIDO_STATUS, statusBadge, historyTimeline } = window.SPUI;
  const urls = { estoque: root.dataset.estoqueUrl, pedido: root.dataset.pedidoUrl, pedidos: root.dataset.pedidosUrl };
  const $ = (id) => document.getElementById(id);

  // ---------- abas ----------
  const tabs = [...root.querySelectorAll('[data-tab]')];
  const loaded = new Set();
  function openTab(name) {
    const valid = name === 'pedidos' ? 'pedidos' : 'solicitar';
    tabs.forEach((tab) => {
      const active = tab.dataset.tab === valid;
      tab.classList.toggle('tab-active', active);
      tab.setAttribute('aria-selected', String(active));
    });
    root.querySelectorAll('[data-panel]').forEach((panel) => panel.classList.toggle('hidden', panel.dataset.panel !== valid));
    const url = new URL(window.location.href);
    url.searchParams.set('view', valid);
    window.history.replaceState(null, '', url.toString());
    if (!loaded.has(valid)) { loaded.add(valid); (valid === 'pedidos' ? pedidos : estoque).load(); }
  }
  tabs.forEach((tab) => tab.addEventListener('click', () => openTab(tab.dataset.tab)));

  // ---------- estoque disponível ----------
  const estoque = (() => {
    const els = { tbody: $('sol-tbody'), search: $('sol-search'), marca: $('sol-marca'), status: $('sol-status'), prev: $('sol-prev'), next: $('sol-next'), label: $('sol-page-label') };
    const state = { page: 1, pages: 1, total: 0, ticket: 0 };
    const syncPager = pager(els, state, () => load());

    async function load() {
      const ticket = ++state.ticket;
      const params = new URLSearchParams({ page: String(state.page), per_page: '25' });
      if (els.search.value.trim()) params.set('q', els.search.value.trim());
      if (els.marca.value) params.set('marca', els.marca.value);
      els.status.textContent = 'Carregando...';
      if (!els.tbody.children.length) els.tbody.replaceChildren(messageRow(7, 'loading', 'Carregando estoque disponível...'));
      try {
        const data = await fetchJson(`${urls.estoque}?${params}`);
        if (ticket !== state.ticket) return;
        state.total = Number(data.total || 0);
        state.pages = Number(data.total_pages || 1);
        fillSelect(els.marca, data.facets?.marcas || [], els.marca.value, 'Todas as marcas');
        const items = data.items || [];
        els.tbody.replaceChildren(...(items.length ? items.map(row) : [messageRow(7, 'empty', els.search.value || els.marca.value
          ? 'Nenhuma sub-parte disponível corresponde à busca.' : 'Não há sub-partes com saldo em estoque no momento.')]));
        els.status.textContent = state.total ? `${fmt(state.total)} sub-parte(s) com saldo` : 'Sem saldo disponível';
      } catch (error) {
        if (ticket !== state.ticket) return;
        els.tbody.replaceChildren(messageRow(7, 'error', error.message, { label: 'Tentar novamente', run: load }));
        els.status.textContent = 'Erro ao carregar';
      }
      syncPager();
    }

    function row(item) {
      const max = Number(item.qtd_disponivel || 0);
      const input = h('input', {
        type: 'number', min: '1', max: String(max), step: '1', inputmode: 'numeric', value: max ? '1' : '0', disabled: !max,
        class: 'input input-bordered input-sm join-item w-14 px-2 sm:w-20 sm:px-3', 'aria-label': `Quantidade de ${item.sub_number}`,
      });
      const button = h('button', { type: 'submit', class: 'btn btn-primary btn-sm join-item gap-1 px-3', 'aria-label': `Pedir ${item.sub_number}`,
        title: max ? 'Pedir' : 'Todo o saldo está reservado para outros pedidos', disabled: !max },
        [h('i', { class: 'bi bi-send', 'aria-hidden': 'true' }), h('span', { class: 'hidden sm:inline', text: 'Pedir' })]);
      const form = h('form', { class: 'join', novalidate: true, onsubmit: (event) => { event.preventDefault(); request(item, input, button); } }, [input, button]);
      const reservado = Number(item.qtd_reservada || 0);
      return h('tr', {}, [
        h('td', { class: 'hidden sm:table-cell' }, photo(item.foto_url, item.sub_name)),
        h('td', { class: 'sm:min-w-[9rem]' }, [
          h('span', { class: 'sp-mono block font-bold text-primary', text: dash(item.sub_number) }),
          h('span', { class: 'sp-clamp-2 text-sm font-semibold', title: item.sub_name || '', text: dash(item.sub_name) }),
        ]),
        h('td', { class: 'hidden md:table-cell min-w-[11rem]' }, [
          h('span', { class: 'sp-mono block text-xs font-bold', text: dash(item.part_number) }),
          h('span', { class: 'sp-clamp-2 text-xs text-base-content/60', title: item.part_name || '', text: dash(item.part_name) }),
        ]),
        h('td', { class: 'hidden md:table-cell whitespace-nowrap' }, [h('span', { class: 'block text-sm', text: dash(item.modelo) }), h('span', { class: 'badge badge-outline badge-sm mt-1', text: dash(item.marca) })]),
        h('td', { class: `sp-qty text-right text-base ${max ? '' : 'text-base-content/40'}` }, [fmt(max),
          reservado ? h('span', { class: 'block text-[11px] font-normal text-base-content/55', text: `de ${fmt(item.qtd_estoque)} em estoque` }) : null]),
        h('td', { class: 'hidden md:table-cell text-right text-sm' }, reservado
          ? h('span', { class: 'text-warning', title: `${item.pedidos_abertos} pedido(s) reservando saldo` }, `${fmt(reservado)} em ${fmt(item.pedidos_abertos)}`)
          : h('span', { class: 'text-base-content/40', text: '—' })),
        h('td', {}, form),
      ]);
    }

    async function request(item, input, button) {
      const qtd = Number.parseInt(input.value, 10) || 0;
      const max = Number(item.qtd_disponivel || 0);
      if (qtd <= 0 || qtd > max) {
        input.classList.add('input-error');
        input.focus();
        toast('warning', qtd <= 0 ? 'Informe uma quantidade maior que zero.' : `Disponível para pedido: ${fmt(max)} un.`);
        return;
      }
      input.classList.remove('input-error');
      button.disabled = true;
      try {
        const data = await fetchJson(urls.pedido, {
          method: 'POST',
          body: { part_number: item.part_number, part_name: item.part_name, sub_number: item.sub_number, sub_name: item.sub_name, quantidade: qtd },
        });
        toast('success', `Pedido #${data.pedido_id} aberto: ${fmt(qtd)} un. de ${item.sub_number}.`);
        loaded.delete('pedidos');
        pedidos.refreshCount();
        load();
      } catch (error) {
        toast('error', error.message || 'Não foi possível abrir o pedido.');
        button.disabled = false;
      }
    }

    els.search.addEventListener('input', debounce(() => { state.page = 1; load(); }));
    els.marca.addEventListener('change', () => { state.page = 1; load(); });
    if (root.dataset.initialQ) els.search.value = root.dataset.initialQ;
    return { load };
  })();

  // ---------- meus pedidos ----------
  const pedidos = (() => {
    const els = { tbody: $('ped-tbody'), search: $('ped-search'), chips: $('sol-status-chips'), status: $('ped-status'), prev: $('ped-prev'), next: $('ped-next'), label: $('ped-page-label'), badge: $('sol-open-count') };
    const state = { page: 1, pages: 1, total: 0, ticket: 0, status: '', expanded: new Set(), items: [] };
    const syncPager = pager(els, state, () => load());

    function renderChips(counts) {
      const total = Object.values(counts || {}).reduce((sum, value) => sum + Number(value || 0), 0);
      const options = [['', 'Todos', total], ...Object.keys(PEDIDO_STATUS).map((key) => [key, PEDIDO_STATUS[key].label, counts?.[key] || 0])];
      els.chips.replaceChildren(...options.map(([key, label, count]) => h('button', {
        type: 'button', class: `btn btn-sm gap-2 ${state.status === key ? 'btn-primary' : 'btn-ghost border border-base-300'}`,
        'aria-pressed': String(state.status === key), onclick: () => { state.status = key; state.page = 1; load(); },
      }, [label, h('span', { class: 'badge badge-sm', text: fmt(count) })])));
      const open = Number(counts?.PENDENTE || 0) + Number(counts?.AGUARDANDO_ESTOQUE || 0) + Number(counts?.APROVADO || 0);
      els.badge.textContent = fmt(open);
      els.badge.classList.toggle('hidden', !open);
    }

    async function fetchPage() {
      const params = new URLSearchParams({ escopo: 'meus', page: String(state.page), per_page: '20' });
      if (state.status) params.set('status', state.status);
      if (els.search.value.trim()) params.set('q', els.search.value.trim());
      return fetchJson(`${urls.pedidos}?${params}`);
    }

    async function load() {
      const ticket = ++state.ticket;
      els.status.textContent = 'Carregando...';
      if (!state.items.length) els.tbody.replaceChildren(messageRow(7, 'loading', 'Carregando pedidos...'));
      try {
        const data = await fetchPage();
        if (ticket !== state.ticket) return;
        state.total = Number(data.total || 0);
        state.pages = Number(data.total_pages || 1);
        state.items = data.items || [];
        renderChips(data.counts);
        render();
        els.status.textContent = state.total ? `${fmt(state.total)} pedido(s)` : 'Nenhum pedido';
      } catch (error) {
        if (ticket !== state.ticket) return;
        els.tbody.replaceChildren(messageRow(7, 'error', error.message, { label: 'Tentar novamente', run: load }));
        els.status.textContent = 'Erro ao carregar';
      }
      syncPager();
    }

    function render() {
      if (!state.items.length) {
        els.tbody.replaceChildren(messageRow(7, 'empty', state.status || els.search.value
          ? 'Nenhum pedido com esses filtros.' : 'Você ainda não fez pedidos. Use a aba Solicitar.'));
        return;
      }
      els.tbody.replaceChildren(...state.items.flatMap((item) => {
        const open = state.expanded.has(item.pedido_id);
        const toggle = () => { if (open) state.expanded.delete(item.pedido_id); else state.expanded.add(item.pedido_id); render(); };
        const rows = [h('tr', {
          class: 'sp-row', tabindex: '0', 'aria-expanded': String(open), onclick: toggle,
          onkeydown: (event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); toggle(); } },
        }, [
          h('td', {}, h('i', { class: `bi ${open ? 'bi-chevron-down' : 'bi-chevron-right'} text-base-content/50`, 'aria-hidden': 'true' })),
          h('td', { class: 'whitespace-nowrap' }, [h('span', { class: 'block font-bold', text: `#${item.pedido_id}` }), h('span', { class: 'text-xs text-base-content/60', text: brDateTime(item.created_at) })]),
          h('td', { class: 'min-w-[11rem]' }, [
            h('span', { class: 'sp-mono block text-sm font-bold', text: dash(item.sub_number) }),
            h('span', { class: 'sp-clamp-2 text-xs text-base-content/65', text: dash(item.sub_name) }),
          ]),
          h('td', { class: 'sp-mono whitespace-nowrap text-xs', title: item.part_name || '', text: dash(item.part_number) }),
          h('td', { class: 'sp-qty text-right' }, [fmt(item.quantidade),
            item.qtd_entregue && item.status !== 'ENTREGUE' ? h('span', { class: 'block text-[11px] font-normal text-base-content/55', text: `${fmt(item.qtd_entregue)} entregue(s)` }) : null]),
          h('td', {}, statusBadge(item.status)),
          h('td', { class: 'whitespace-nowrap text-xs text-base-content/70', text: brDateTime(item.updated_at || item.created_at) }),
        ])];
        if (open) rows.push(h('tr', { class: 'bg-base-200/40' }, h('td', { colspan: '7', class: 'px-6 py-3' }, historyTimeline(item.historico))));
        return rows;
      }));
    }

    async function refreshCount() {
      try {
        const data = await fetchPage();
        renderChips(data.counts);
      } catch (_error) { /* contador é informativo */ }
    }

    els.search.addEventListener('input', debounce(() => { state.page = 1; load(); }));
    return { load, refreshCount };
  })();

  pedidos.refreshCount();
  openTab(root.dataset.initialView);
});
