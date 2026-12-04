// Sub-Partes › Pedidos: gestão (aprovar, negar, aguardar estoque) com contagem por status e histórico por pedido.
document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('subpartes-pedidos-root');
  if (!root || !window.SPUI) return;
  const { h, fmt, dash, toast, fetchJson, brDateTime, debounce, messageRow, pager, PEDIDO_STATUS, statusBadge, historyTimeline } = window.SPUI;
  const $ = (id) => document.getElementById(id);
  const urls = { list: root.dataset.pedidosUrl, status: root.dataset.statusUrl, gestao: root.dataset.gestaoUrl };
  const statusUrl = (id) => urls.status.replace(/\/0\/status$/, `/${id}/status`);

  const ACTIONS = {
    APROVADO: { label: 'Aprovar', icon: 'bi-check2-circle', btn: 'btn-success', title: 'Aprovar pedido', note: 'O saldo continua reservado até a entrega, registrada em SC - Gestão de Movimentação (Atender).' },
    AGUARDANDO_ESTOQUE: { label: 'Aguardar', icon: 'bi-box-seam', btn: 'btn-warning', title: 'Colocar em aguardando estoque', note: 'O pedido continua em aberto e pode ser aprovado ou negado depois.' },
    NEGADO: { label: 'Negar', icon: 'bi-x-circle', btn: 'btn-error', title: 'Negar pedido', note: 'Pedido negado é final, não pode ser reaberto e libera a reserva de saldo. Recomenda-se registrar o motivo na observação.' },
  };

  const els = {
    tbody: $('ped-tbody'), chips: $('ped-chips'), search: $('ped-search'), scope: $('ped-scope'), status: $('ped-status'),
    readonly: $('ped-readonly'), first: $('ped-first'), prev: $('ped-prev'), next: $('ped-next'), last: $('ped-last'), label: $('ped-page-label'),
    modal: $('ped-decision-modal'), form: $('ped-decision-form'), mTitle: $('ped-decision-title'), mSub: $('ped-decision-sub'),
    mQtd: $('ped-decision-qtd'), mEstoque: $('ped-decision-estoque'), mWho: $('ped-decision-who'), mWarn: $('ped-decision-warning'),
    mNote: $('ped-decision-note'), mObs: $('ped-decision-obs'), mOptional: $('ped-decision-optional'),
    mSubmit: $('ped-decision-submit'), mCancel: $('ped-decision-cancel'),
  };
  const state = {
    page: 1, pages: 1, total: 0, ticket: 0, items: [], expanded: new Set(),
    status: root.dataset.initialStatus || '', escopo: 'todos', canManage: false, decision: null, saving: false,
  };
  const syncPager = pager(els, state, () => load());
  if (root.dataset.initialQ) els.search.value = root.dataset.initialQ;

  function renderChips(counts) {
    const total = Object.values(counts || {}).reduce((sum, value) => sum + Number(value || 0), 0);
    const options = [['', 'Todos', total], ...Object.keys(PEDIDO_STATUS).map((key) => [key, PEDIDO_STATUS[key].label, counts?.[key] || 0])];
    els.chips.replaceChildren(...options.map(([key, label, count]) => h('button', {
      type: 'button', class: `btn btn-sm gap-2 ${state.status === key ? 'btn-primary' : 'btn-ghost border border-base-300'}`,
      'aria-pressed': String(state.status === key), onclick: () => { state.status = key; state.page = 1; load(); },
    }, [label, h('span', { class: `badge badge-sm ${key === 'PENDENTE' && count ? 'badge-info' : ''}`, text: fmt(count) })])));
  }

  function renderScope(canViewAll) {
    els.scope.classList.toggle('hidden', !canViewAll);
    els.scope.classList.toggle('flex', canViewAll);
    els.scope.querySelectorAll('[data-scope]').forEach((button) => {
      const active = button.dataset.scope === state.escopo;
      button.classList.toggle('btn-active', active);
      button.setAttribute('aria-pressed', String(active));
    });
  }

  async function load() {
    const ticket = ++state.ticket;
    const params = new URLSearchParams({ page: String(state.page), per_page: '25', escopo: state.escopo });
    if (state.status) params.set('status', state.status);
    if (els.search.value.trim()) params.set('q', els.search.value.trim());
    const url = new URL(window.location.href);
    ['status', 'q'].forEach((key) => { const value = key === 'q' ? els.search.value.trim() : state.status; if (value) url.searchParams.set(key, value); else url.searchParams.delete(key); });
    window.history.replaceState(null, '', url.toString());
    els.status.textContent = 'Carregando...';
    if (!state.items.length) els.tbody.replaceChildren(messageRow(8, 'loading', 'Carregando pedidos...'));
    try {
      const data = await fetchJson(`${urls.list}?${params}`);
      if (ticket !== state.ticket) return;
      state.total = Number(data.total || 0);
      state.pages = Number(data.total_pages || 1);
      state.items = data.items || [];
      state.canManage = Boolean(data.can_manage);
      state.escopo = data.escopo;
      els.readonly.classList.toggle('hidden', state.canManage);
      renderChips(data.counts);
      renderScope(data.can_view_all);
      render();
      els.status.textContent = state.total ? `${fmt(state.total)} pedido(s)${data.escopo === 'meus' ? ' seus' : ''}` : 'Nenhum pedido';
    } catch (error) {
      if (ticket !== state.ticket) return;
      els.tbody.replaceChildren(messageRow(8, 'error', error.message, { label: 'Tentar novamente', run: load }));
      els.status.textContent = 'Erro ao carregar';
    }
    syncPager();
  }

  function actionButtons(item) {
    if (!state.canManage) return h('span', { class: 'text-xs text-base-content/45', text: '—' });
    if (item.status === 'APROVADO') {
      return h('div', { class: 'flex justify-end gap-1' }, [
        h('a', { href: urls.gestao, class: 'btn btn-sm btn-primary btn-outline gap-1 px-2', title: 'Registrar a entrega em SC - Gestão de Movimentação',
          'aria-label': `Atender pedido #${item.pedido_id}`, onclick: (event) => event.stopPropagation() },
        [h('i', { class: 'bi bi-truck', 'aria-hidden': 'true' }), h('span', { class: 'hidden min-[1800px]:inline', text: 'Atender' })]),
        item.can_cancel ? h('button', {
          type: 'button', class: 'btn btn-sm btn-error btn-outline gap-1 px-2', title: 'Negar pedido aprovado (libera a reserva)',
          'aria-label': `Negar pedido aprovado #${item.pedido_id}`, onclick: (event) => { event.stopPropagation(); openDecision(item, 'NEGADO'); },
        }, [h('i', { class: 'bi bi-x-circle', 'aria-hidden': 'true' }), h('span', { class: 'hidden min-[1800px]:inline', text: 'Negar' })]) : null,
      ]);
    }
    if (!item.is_open) return h('span', { class: 'text-xs text-base-content/50', text: 'Finalizado' });
    return h('div', { class: 'flex justify-end gap-1' }, Object.entries(ACTIONS)
      .filter(([status]) => status !== item.status)
      .map(([status, meta]) => h('button', {
        type: 'button', class: `btn btn-sm ${meta.btn} btn-outline gap-1 px-2`, title: meta.title, 'aria-label': `${meta.title} #${item.pedido_id}`,
        onclick: (event) => { event.stopPropagation(); openDecision(item, status); },
      }, [h('i', { class: `bi ${meta.icon}`, 'aria-hidden': 'true' }), h('span', { class: 'hidden min-[1800px]:inline', text: meta.label })])));
  }

  function render() {
    if (!state.items.length) {
      els.tbody.replaceChildren(messageRow(8, 'empty', state.status || els.search.value ? 'Nenhum pedido com esses filtros.' : 'Nenhum pedido registrado.'));
      return;
    }
    els.tbody.replaceChildren(...state.items.flatMap((item) => {
      const open = state.expanded.has(item.pedido_id);
      const toggle = () => { if (open) state.expanded.delete(item.pedido_id); else state.expanded.add(item.pedido_id); render(); };
      const short = Number(item.qtd_estoque_atual) < Number(item.quantidade);
      const rows = [h('tr', {
        class: 'sp-row', tabindex: '0', 'aria-expanded': String(open), onclick: toggle,
        onkeydown: (event) => { if (event.target === event.currentTarget && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); toggle(); } },
      }, [
        h('td', {}, h('i', { class: `bi ${open ? 'bi-chevron-down' : 'bi-chevron-right'} text-base-content/50`, 'aria-hidden': 'true' })),
        h('td', { class: 'whitespace-nowrap' }, [h('span', { class: 'block font-bold', text: `#${item.pedido_id}` }), h('span', { class: 'text-xs text-base-content/60', text: brDateTime(item.created_at) })]),
        h('td', { class: 'hidden md:table-cell max-w-[11rem]' }, h('span', { class: 'sp-clamp-2 text-sm', title: item.colaborador || '', text: dash(item.colaborador) })),
        h('td', { class: 'min-w-[11rem]' }, [
          h('span', { class: 'sp-mono block text-sm font-bold text-primary', text: dash(item.sub_number) }),
          h('span', { class: 'sp-clamp-2 text-xs text-base-content/65', title: `${item.part_number} · ${item.part_name}`, text: `${dash(item.sub_name)} · ${dash(item.part_number)}` }),
        ]),
        h('td', { class: 'sp-qty text-right text-base' }, [fmt(item.quantidade),
          item.qtd_entregue ? h('span', { class: 'block text-[11px] font-normal text-base-content/55', text: `${fmt(item.qtd_entregue)} entregue(s)` }) : null]),
        h('td', { class: `hidden md:table-cell sp-qty text-right ${item.is_open && short ? 'text-error' : ''}`, title: item.is_open && short ? 'Estoque menor que o pedido' : '', text: fmt(item.qtd_estoque_atual) }),
        h('td', {}, [statusBadge(item.status), h('span', { class: 'mt-1 block text-[11px] text-base-content/55', text: item.updated_at ? `em ${brDateTime(item.updated_at)}` : '' })]),
        h('td', { class: 'text-right' }, actionButtons(item)),
      ])];
      if (open) rows.push(h('tr', { class: 'bg-base-200/40' }, h('td', { colspan: '8', class: 'px-6 py-3' }, historyTimeline(item.historico))));
      return rows;
    }));
  }

  function openDecision(item, status) {
    const meta = ACTIONS[status];
    state.decision = { item, status };
    els.mTitle.textContent = `${meta.title} #${item.pedido_id}`;
    els.mSub.textContent = `${dash(item.sub_number)} · ${dash(item.sub_name)}`;
    els.mQtd.textContent = `${fmt(item.quantidade)} un.`;
    els.mEstoque.textContent = `${fmt(item.qtd_estoque_atual)} un.`;
    els.mWho.textContent = dash(item.colaborador);
    els.mWho.title = item.colaborador || '';
    els.mWarn.classList.toggle('hidden', !(status === 'APROVADO' && Number(item.qtd_estoque_atual) < Number(item.quantidade)));
    els.mNote.textContent = meta.note;
    els.mObs.value = '';
    els.mObs.classList.remove('textarea-error');
    els.mOptional.textContent = status === 'NEGADO' ? '(opcional, recomendada ao negar)' : '(opcional)';
    els.mSubmit.className = `btn ${meta.btn} gap-2`;
    els.mSubmit.replaceChildren(h('i', { class: `bi ${meta.icon}`, 'aria-hidden': 'true' }), meta.label);
    els.modal.showModal();
    window.setTimeout(() => els.mObs.focus(), 50);
  }

  async function submitDecision(event) {
    event.preventDefault();
    if (!state.decision || state.saving) return;
    const { item, status } = state.decision;
    const observacao = els.mObs.value.trim();
    state.saving = true;
    els.mSubmit.disabled = true;
    try {
      await fetchJson(statusUrl(item.pedido_id), { method: 'POST', body: { status, observacao } });
      toast('success', `Pedido #${item.pedido_id}: ${PEDIDO_STATUS[status].label.toLowerCase()}.`);
      els.modal.close();
      state.expanded.add(item.pedido_id);
      load();
    } catch (error) {
      toast('error', error.message || 'Não foi possível atualizar o pedido.');
      if (/finalizado/i.test(error.message || '')) { els.modal.close(); load(); }
    } finally {
      state.saving = false;
      els.mSubmit.disabled = false;
    }
  }

  els.search.addEventListener('input', debounce(() => { state.page = 1; load(); }));
  els.scope.querySelectorAll('[data-scope]').forEach((button) => button.addEventListener('click', () => { state.escopo = button.dataset.scope; state.page = 1; load(); }));
  els.form.addEventListener('submit', submitDecision);
  els.mCancel.addEventListener('click', () => els.modal.close());
  els.mObs.addEventListener('input', () => els.mObs.classList.remove('textarea-error'));
  load();
});
