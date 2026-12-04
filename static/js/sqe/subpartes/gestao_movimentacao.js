// Sub-Partes › SC - Gestão de Movimentação: saldo x movimentos, conciliação, alertas e entrega de pedidos aprovados.
document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('subpartes-mov-root');
  if (!root || root.dataset.mode !== 'gestao' || !window.SPUI) return;
  const { h, fmt, dash, toast, fetchJson, brDateTime, fillSelect, debounce, messageRow, pager } = window.SPUI;
  const $ = (id) => document.getElementById(id);
  const urls = { data: root.dataset.gestaoUrl, fila: root.dataset.gestaoPedidosUrl, atender: root.dataset.gestaoAtenderUrl };
  const atenderUrl = (id) => urls.atender.replace(/\/0\/atender$/, `/${id}/atender`);

  // ---------- fila de pedidos aprovados ----------
  const fila = (() => {
    const body = $('g-fila-body');
    const modal = {
      el: $('g-atender-modal'), form: $('g-atender-form'), title: $('g-atender-title'), sub: $('g-atender-sub'),
      qtd: $('g-atender-qtd'), entregue: $('g-atender-entregue'), falta: $('g-atender-falta'),
      enderecos: $('g-atender-enderecos'), input: $('g-atender-input'), submit: $('g-atender-submit'), cancel: $('g-atender-cancel'),
    };
    let current = null;
    let saving = false;

    async function load() {
      if (!body.children.length) body.replaceChildren(messageRow(7, 'loading', 'Carregando pedidos aprovados...'));
      try {
        const data = await fetchJson(urls.fila);
        const items = data.items || [];
        body.replaceChildren(...(items.length ? items.map(row) : [messageRow(7, 'empty', 'Nenhum pedido aprovado aguardando retirada.')]));
      } catch (error) {
        body.replaceChildren(messageRow(7, 'error', error.message, { label: 'Tentar novamente', run: load }));
      }
    }

    function row(item) {
      const semSaldo = Number(item.saldo_atual) <= 0;
      return h('tr', {}, [
        h('td', { class: 'whitespace-nowrap' }, [h('span', { class: 'block font-bold', text: `#${item.pedido_id}` }), h('span', { class: 'text-xs text-base-content/60', text: brDateTime(item.updated_at || item.created_at) })]),
        h('td', { class: 'hidden max-w-[11rem] md:table-cell' }, h('span', { class: 'sp-clamp-2 text-sm', title: item.colaborador || '', text: dash(item.colaborador) })),
        h('td', { class: 'min-w-[10rem]' }, [
          h('span', { class: 'sp-mono block text-sm font-bold text-primary', text: dash(item.sub_number) }),
          h('span', { class: 'sp-clamp-2 text-xs text-base-content/65', text: dash(item.sub_name) }),
        ]),
        h('td', { class: 'sp-qty text-right text-base' }, [fmt(item.qtd_a_entregar), item.qtd_entregue ? h('span', { class: 'block text-[11px] font-normal text-base-content/55', text: `de ${fmt(item.quantidade)}` }) : null]),
        h('td', { class: `hidden sp-qty text-right sm:table-cell ${Number(item.saldo_atual) < Number(item.qtd_a_entregar) ? 'text-error' : ''}`, text: fmt(item.saldo_atual) }),
        h('td', { class: 'hidden lg:table-cell' }, h('div', { class: 'flex max-w-[16rem] flex-wrap gap-1' },
          (item.enderecos || []).slice(0, 3).map((addr) => h('span', { class: 'sp-chip sp-mono', text: `${addr.endereco} · ${fmt(addr.qtd)}` })))),
        h('td', { class: 'text-right' }, h('button', {
          type: 'button', class: 'btn btn-primary btn-sm gap-1', disabled: semSaldo, title: semSaldo ? 'Sem saldo em estoque para esta sub-parte' : 'Registrar a entrega',
          onclick: () => open(item),
        }, [h('i', { class: 'bi bi-truck', 'aria-hidden': 'true' }), 'Atender'])),
      ]);
    }

    function open(item) {
      current = item;
      modal.title.textContent = `Atender pedido #${item.pedido_id}`;
      modal.sub.textContent = `${dash(item.sub_number)} · ${dash(item.sub_name)} · ${dash(item.colaborador)}`;
      modal.qtd.textContent = `${fmt(item.quantidade)} un.`;
      modal.entregue.textContent = `${fmt(item.qtd_entregue)} un.`;
      modal.falta.textContent = `${fmt(item.qtd_a_entregar)} un.`;
      modal.enderecos.replaceChildren(...(item.enderecos || []).map((addr, index) => h('label', {
        class: 'flex cursor-pointer items-center gap-3 rounded-lg border border-base-300 p-3 has-[:checked]:border-primary has-[:checked]:bg-primary/5',
      }, [
        h('input', { type: 'radio', name: 'g-endereco', value: String(addr.estoque_id), class: 'radio radio-sm radio-primary', checked: index === 0, 'data-qtd': String(addr.qtd), onchange: suggest }),
        h('span', { class: 'sp-mono min-w-0 flex-1 font-bold', text: addr.endereco }),
        h('span', { class: 'text-xs text-base-content/60', text: `entrada ${brDateTime(addr.data_entrada, false)}` }),
        h('span', { class: 'sp-qty', text: `${fmt(addr.qtd)} un.` }),
      ])));
      suggest();
      modal.el.showModal();
    }

    function selectedAddress() {
      return modal.enderecos.querySelector('input[name="g-endereco"]:checked');
    }

    function suggest() {
      const radio = selectedAddress();
      const max = Math.min(Number(current?.qtd_a_entregar || 0), Number(radio?.dataset.qtd || 0));
      modal.input.max = String(max);
      modal.input.value = String(max || '');
      modal.input.classList.remove('input-error');
    }

    async function submit(event) {
      event.preventDefault();
      if (!current || saving) return;
      const radio = selectedAddress();
      const qtd = Number.parseInt(modal.input.value, 10) || 0;
      const max = Math.min(Number(current.qtd_a_entregar), Number(radio?.dataset.qtd || 0));
      if (!radio) { toast('warning', 'Escolha o endereço de onde a peça vai sair.'); return; }
      if (qtd <= 0 || qtd > max) {
        modal.input.classList.add('input-error');
        modal.input.focus();
        toast('warning', `Informe de 1 a ${fmt(max)} un.`);
        return;
      }
      saving = true;
      modal.submit.disabled = true;
      try {
        const data = await fetchJson(atenderUrl(current.pedido_id), { method: 'POST', body: { estoque_id: Number(radio.value), qtd } });
        toast('success', data.message || 'Entrega registrada.');
        modal.el.close();
        load();
        gestao.load();
      } catch (error) {
        toast('error', error.message || 'Não foi possível registrar a entrega.');
        if (/não tem|só pedidos|não encontrado/i.test(error.message || '')) { modal.el.close(); load(); }
      } finally {
        saving = false;
        modal.submit.disabled = false;
      }
    }

    modal.form.addEventListener('submit', submit);
    modal.cancel.addEventListener('click', () => modal.el.close());
    modal.input.addEventListener('input', () => modal.input.classList.remove('input-error'));
    return { load };
  })();

  // ---------- saldo x movimentos ----------
  const gestao = (() => {
    const els = {
      body: $('g-body'), search: $('g-search'), marca: $('g-marca'), ini: $('g-ini'), fim: $('g-fim'), sort: $('g-sort'),
      dias: $('g-dias'), chips: $('g-alert-chips'), status: $('g-status'), prev: $('g-prev'), next: $('g-next'), label: $('g-page-label'),
    };
    const state = { page: 1, pages: 1, total: 0, ticket: 0, alerta: '' };
    const syncPager = pager(els, state, () => load());

    function syncChips() {
      els.chips.querySelectorAll('[data-alerta]').forEach((button) => {
        const active = button.dataset.alerta === state.alerta;
        button.classList.toggle('btn-primary', active);
        button.classList.toggle('btn-ghost', !active);
        button.classList.toggle('border-base-300', !active);
        button.classList.toggle('border', !active);
        button.setAttribute('aria-pressed', String(active));
      });
    }

    async function load() {
      const ticket = ++state.ticket;
      const params = new URLSearchParams({ page: String(state.page), per_page: '25', sort: els.sort.value, dias_parado: els.dias.value });
      if (els.search.value.trim()) params.set('q', els.search.value.trim());
      if (els.marca.value) params.set('marca', els.marca.value);
      if (els.ini.value) params.set('data_inicial', els.ini.value);
      if (els.fim.value) params.set('data_final', els.fim.value);
      if (state.alerta) params.set('alerta', state.alerta);
      els.status.textContent = 'Carregando...';
      if (!els.body.children.length) els.body.replaceChildren(messageRow(9, 'loading', 'Calculando saldo e movimentos...'));
      try {
        const data = await fetchJson(`${urls.data}?${params}`);
        if (ticket !== state.ticket) return;
        state.total = Number(data.total || 0);
        state.pages = Number(data.total_pages || 1);
        if (!els.ini.value) els.ini.value = data.periodo?.data_inicial || '';
        if (!els.fim.value) els.fim.value = data.periodo?.data_final || '';
        fillSelect(els.marca, data.facets?.marcas || [], els.marca.value, 'Todas as marcas');
        Object.entries(data.summary || {}).forEach(([key, value]) => {
          const kpi = root.querySelector(`[data-g-kpi="${key}"]`);
          if (kpi) kpi.textContent = fmt(value);
          const count = root.querySelector(`[data-g-count="${key}"]`);
          if (count) count.textContent = fmt(value);
        });
        const items = data.items || [];
        els.body.replaceChildren(...(items.length ? items.map(row) : [messageRow(9, 'empty', state.alerta ? 'Nenhuma sub-parte com esse alerta.' : 'Nenhuma sub-parte para os filtros atuais.')]));
        els.status.textContent = `${fmt(state.total)} sub-parte(s) · período ${brDateTime(data.periodo?.data_inicial, false)} a ${brDateTime(data.periodo?.data_final, false)}`;
      } catch (error) {
        if (ticket !== state.ticket) return;
        els.body.replaceChildren(messageRow(9, 'error', error.message, { label: 'Tentar novamente', run: load }));
        els.status.textContent = 'Erro ao carregar';
      }
      syncPager();
      syncChips();
    }

    function alertBadges(item) {
      const badges = [];
      if (item.alerta_critico) badges.push(h('span', { class: 'badge badge-error badge-sm gap-1', title: `Reservado (${item.reservado}) maior que o saldo (${item.saldo})` }, [h('i', { class: 'bi bi-exclamation-octagon', 'aria-hidden': 'true' }), 'Crítico']));
      if (item.alerta_divergencia) badges.push(h('span', { class: 'badge badge-warning badge-sm gap-1', title: `Saldo ${item.saldo} × movimentos ${item.entradas_total - item.saidas_total}` }, [h('i', { class: 'bi bi-intersect', 'aria-hidden': 'true' }), 'Divergência']));
      if (item.alerta_parado) badges.push(h('span', { class: 'badge badge-info badge-sm gap-1', title: item.dias_sem_movimento === null ? 'Sem movimentação registrada' : `${item.dias_sem_movimento} dias sem movimentação` }, [h('i', { class: 'bi bi-hourglass-split', 'aria-hidden': 'true' }), 'Parado']));
      return badges.length ? h('div', { class: 'flex flex-wrap gap-1' }, badges) : h('span', { class: 'text-xs text-base-content/40', text: '—' });
    }

    function row(item) {
      const saidaTitle = `Reparo ${item.saidas_reparo} · Descarte ${item.saidas_descarte} · Entrega ${item.saidas_entrega}`;
      const dif = Number(item.diferenca || 0);
      return h('tr', {}, [
        h('td', { class: 'min-w-[11rem]' }, [
          h('span', { class: 'sp-mono block text-sm font-bold text-primary', text: dash(item.sub_number) }),
          h('span', { class: 'sp-clamp-2 text-xs text-base-content/65', title: `${item.part_number} · ${item.part_name}`, text: `${dash(item.sub_name)} · ${dash(item.marca)}` }),
        ]),
        h('td', { class: 'sp-qty text-right text-base', text: fmt(item.saldo) }),
        h('td', { class: `hidden sp-qty text-right sm:table-cell ${item.reservado ? 'text-warning' : 'text-base-content/40'}`, title: item.pedidos ? `${item.pedidos} pedido(s)` : '', text: fmt(item.reservado) }),
        h('td', { class: 'sp-qty text-right text-success', text: fmt(item.disponivel) }),
        h('td', { class: 'hidden sp-qty text-right md:table-cell', text: item.entradas_periodo ? `+${fmt(item.entradas_periodo)}` : '—' }),
        h('td', { class: 'hidden sp-qty text-right md:table-cell', title: saidaTitle, text: item.saidas_periodo ? `−${fmt(item.saidas_periodo)}` : '—' }),
        h('td', { class: 'hidden whitespace-nowrap text-xs lg:table-cell' }, [
          h('span', { class: 'block', text: brDateTime(item.ultima_movimentacao, false) }),
          item.dias_sem_movimento !== null ? h('span', { class: 'text-base-content/55', text: `${fmt(item.dias_sem_movimento)} dia(s)` }) : null,
        ]),
        h('td', { class: `hidden sp-qty text-right lg:table-cell ${dif ? 'text-warning' : 'text-base-content/40'}`, text: dif > 0 ? `+${fmt(dif)}` : (dif < 0 ? `−${fmt(Math.abs(dif))}` : '0') }),
        h('td', {}, alertBadges(item)),
      ]);
    }

    const reload = () => { state.page = 1; load(); };
    els.search.addEventListener('input', debounce(reload));
    [els.marca, els.ini, els.fim, els.sort, els.dias].forEach((node) => node.addEventListener('change', reload));
    els.chips.querySelectorAll('[data-alerta]').forEach((button) => button.addEventListener('click', () => { state.alerta = button.dataset.alerta; reload(); }));
    return { load };
  })();

  fila.load();
  gestao.load();
});
