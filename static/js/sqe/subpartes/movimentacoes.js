// Sub-Partes › páginas SC (Entradas, Saída, Histórico): lista + painel de registro lado a lado e histórico filtrável.
document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('subpartes-mov-root');
  if (!root || !window.SPUI) return;
  const { h, fmt, dash, toast, fetchJson, brDateTime, photo, debounce, messageRow, pager } = window.SPUI;

  const urls = {
    subpartes: root.dataset.subpartesUrl, estoque: root.dataset.estoqueUrl, resumo: root.dataset.estoqueResumoUrl,
    entrada: root.dataset.entradaUrl, saida: root.dataset.saidaUrl,
    historico: root.dataset.historicoUrl, historicoExport: root.dataset.historicoExportUrl,
  };
  const isBasic = root.dataset.basic === '1';
  const brands = JSON.parse(document.getElementById('subpartes-mov-brand-options')?.textContent || '[]');
  const BRAND_KEY = 'qapp.subpartes.mov.marca';
  const mode = root.dataset.mode || 'entrada';
  const q = (selector) => root.querySelector(selector);
  const store = {
    get(key) { try { return localStorage.getItem(key) || ''; } catch (_error) { return ''; } },
    set(key, value) { try { localStorage.setItem(key, value); } catch (_error) { /* preferência opcional */ } },
  };

  // ---------- entrada / saída ----------
  function makeFlow(mode) {
    const state = { marca: '', marcaLabel: '', q: '', page: 1, pages: 1, total: 0, limit: 15, items: [], selected: null, ticket: 0, saving: false };
    const els = {
      brands: q(`[data-brand-group="${mode}"]`), search: q(`[data-search="${mode}"]`), tbody: q(`[data-tbody="${mode}"]`),
      status: q(`[data-status="${mode}"]`), pageLabel: q(`[data-page-label="${mode}"]`),
      prev: q(`[data-page="${mode}:prev"]`), next: q(`[data-page="${mode}:next"]`),
      empty: q(`[data-empty="${mode}"]`), form: q(`[data-form="${mode}"]`), clear: q(`[data-clear="${mode}"]`),
      selPhoto: q(`[data-sel-photo="${mode}"]`), selSub: q(`[data-sel-sub="${mode}"]`), selName: q(`[data-sel-name="${mode}"]`),
      selPart: q(`[data-sel-part="${mode}"]`), submit: q(`[data-submit="${mode}"]`), qtd: q(`[data-field="${mode}:qtd"]`),
    };
    if (!els.tbody) return null;
    const colspan = mode === 'entrada' ? 5 : 6;
    const syncPager = pager({ prev: els.prev, next: els.next, label: els.pageLabel }, state, () => load());

    function renderBrands() {
      const saved = store.get(BRAND_KEY);
      const initial = brands.find((brand) => brand.key === saved) || brands[0];
      els.brands.replaceChildren(...brands.map((brand) => {
        const button = h('button', {
          type: 'button', role: 'radio', class: 'btn btn-sm gap-2 normal-case', 'data-brand': brand.key,
          onclick: () => selectBrand(brand),
        }, [h('img', { src: `/static/img/brands/${brand.key}.png`, alt: '', class: 'h-5 w-8 object-contain', onerror: (event) => event.target.remove() }), brand.label]);
        return button;
      }));
      if (!brands.length) els.brands.replaceChildren(h('span', { class: 'text-sm text-base-content/60', text: 'Nenhuma marca ativa no catálogo JOB.' }));
      if (initial) selectBrand(initial, false);
    }

    function selectBrand(brand, reload = true) {
      state.marca = brand.key;
      state.marcaLabel = brand.label;
      store.set(BRAND_KEY, brand.key);
      els.brands.querySelectorAll('[data-brand]').forEach((button) => {
        const active = button.dataset.brand === brand.key;
        button.classList.toggle('btn-primary', active);
        button.setAttribute('aria-checked', String(active));
      });
      state.page = 1;
      clearSelection();
      if (reload) load();
    }

    async function load() {
      if (!state.marca) {
        els.tbody.replaceChildren(messageRow(colspan, 'empty', 'Nenhuma marca disponível.'));
        return;
      }
      const ticket = ++state.ticket;
      const url = new URL(mode === 'entrada' ? urls.subpartes : urls.estoque, window.location.origin);
      url.searchParams.set('marca', state.marca);
      url.searchParams.set('limit', String(state.limit));
      url.searchParams.set('offset', String((state.page - 1) * state.limit));
      if (state.q) url.searchParams.set('q', state.q);
      if (!state.items.length) els.tbody.replaceChildren(messageRow(colspan, 'loading', 'Carregando...'));
      els.status.textContent = 'Carregando...';
      try {
        const data = await fetchJson(url.toString());
        if (ticket !== state.ticket) return;
        state.total = Number(data.total || 0);
        state.pages = Math.max(Math.ceil(state.total / state.limit), 1);
        if (state.page > state.pages) { state.page = state.pages; load(); return; }
        state.items = Array.isArray(data.items) ? data.items : [];
        render();
        els.status.textContent = `${fmt(state.total)} ${mode === 'entrada' ? 'sub-parte(s)' : 'item(ns) em estoque'} · ${state.marcaLabel}`;
      } catch (error) {
        if (ticket !== state.ticket) return;
        state.items = [];
        els.tbody.replaceChildren(messageRow(colspan, 'error', error.message, { label: 'Tentar novamente', run: load }));
        els.status.textContent = 'Erro ao carregar';
      }
      syncPager();
    }

    function keyOf(item) {
      return mode === 'entrada' ? String(item.sub_number) : String(item.estoque_id);
    }

    function render() {
      if (!state.items.length) {
        const msg = state.q ? 'Nada corresponde à busca.' : (mode === 'entrada' ? 'Nenhuma sub-parte cadastrada para esta marca.' : 'Nenhum item em estoque para esta marca.');
        els.tbody.replaceChildren(messageRow(colspan, 'empty', msg));
        return;
      }
      const selectedKey = state.selected ? keyOf(state.selected) : '';
      els.tbody.replaceChildren(...state.items.map((item) => {
        const choose = () => select(item);
        const cells = [
          h('td', { class: 'hidden sm:table-cell' }, photo(item.foto_url, item.sub_name)),
          h('td', { class: 'min-w-[10rem]' }, [
            h('span', { class: 'sp-mono block font-bold text-primary', text: dash(item.sub_number) }),
            h('span', { class: 'sp-clamp-2 text-sm', title: item.sub_name || '', text: dash(item.sub_name) }),
          ]),
          h('td', { class: 'hidden md:table-cell max-w-[11rem]' }, [
            h('span', { class: 'sp-mono block text-xs font-bold', text: dash(item.part_number) }),
            h('span', { class: 'block truncate text-xs text-base-content/60', title: item.part_name || '', text: dash(item.part_name) }),
          ]),
        ];
        if (mode === 'entrada') {
          cells.push(h('td', { class: 'hidden md:table-cell whitespace-nowrap text-sm', text: dash(item.modelo) }));
          cells.push(h('td', { class: `sp-qty text-right ${Number(item.qtd_estoque) ? '' : 'text-base-content/40'}`, text: fmt(item.qtd_estoque) }));
        } else {
          cells.push(h('td', {}, h('span', { class: 'sp-chip sp-mono', text: dash(item.endereco) })));
          cells.push(h('td', { class: 'sp-qty text-right text-base', text: fmt(item.qtd) }));
          cells.push(h('td', { class: 'hidden md:table-cell whitespace-nowrap text-xs', text: brDateTime(item.data_entrada, false), title: brDateTime(item.data_entrada) }));
        }
        const selected = keyOf(item) === selectedKey;
        return h('tr', {
          class: `sp-row ${selected ? 'bg-primary/10' : ''}`, tabindex: '0', 'aria-selected': String(selected),
          onclick: choose,
          onkeydown: (event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); choose(); } },
        }, cells);
      }));
    }

    function select(item) {
      state.selected = item;
      els.empty.classList.add('hidden');
      els.form.classList.remove('hidden');
      els.selPhoto.replaceChildren(photo(item.foto_url, item.sub_name));
      els.selSub.textContent = dash(item.sub_number);
      els.selName.textContent = dash(item.sub_name);
      els.selPart.textContent = `${dash(item.part_number)} · ${dash(item.part_name)}`;
      els.qtd.value = '';
      els.qtd.classList.remove('input-error');
      if (mode === 'entrada') {
        q('[data-field="entrada:endereco"]').value = '';
        loadAddresses(item);
      } else {
        q('[data-sel-endereco="saida"]').textContent = dash(item.endereco);
        q('[data-sel-qtd="saida"]').textContent = fmt(item.qtd);
        q('[data-sel-livre="saida"]').textContent = fmt(item.qtd_livre_sub);
        q('[data-reserva-qtd="saida"]').textContent = fmt(item.qtd_reservada_sub);
        q('[data-reserva-aviso="saida"]').classList.toggle('hidden', !Number(item.qtd_reservada_sub));
        els.qtd.max = String(saidaMax(item));
      }
      render();
      // No celular o painel fica abaixo da lista: leva o foco até ele.
      if (window.matchMedia('(max-width: 1023px)').matches) els.form.scrollIntoView({ behavior: 'smooth', block: 'start' });
      window.setTimeout(() => els.qtd.focus({ preventScroll: true }), 50);
    }

    // Saída comum: limitada ao endereço e ao saldo livre (o reservado para pedidos sai pela Gestão).
    function saidaMax(item) {
      return Math.max(Math.min(Number(item.qtd || 0), Number(item.qtd_livre_sub ?? item.qtd ?? 0)), 0);
    }

    function clearSelection() {
      state.selected = null;
      els.form.classList.add('hidden');
      els.empty.classList.remove('hidden');
      if (state.items.length) render();
    }

    async function loadAddresses(item) {
      const box = q('[data-enderecos="entrada"]');
      box.replaceChildren(h('span', { class: 'loading loading-spinner loading-xs' }));
      try {
        const url = new URL(urls.resumo, window.location.origin);
        url.searchParams.set('q', item.sub_number);
        url.searchParams.set('marca', item.marca || state.marcaLabel);
        url.searchParams.set('per_page', '20');
        const data = await fetchJson(url.toString());
        if (state.selected !== item) return;
        const match = (data.items || []).find((row) => String(row.sub_number).toUpperCase() === String(item.sub_number).toUpperCase());
        const list = match?.enderecos || [];
        box.replaceChildren(...(list.length ? list.map((addr) => h('button', {
          type: 'button', class: 'sp-chip sp-mono hover:border-primary', title: `Usar ${addr.endereco} (${fmt(addr.qtd)} un.)`,
          onclick: () => { const input = q('[data-field="entrada:endereco"]'); input.value = addr.endereco; input.classList.remove('input-error'); input.focus(); },
        }, `${addr.endereco} · ${fmt(addr.qtd)}`)) : [h('span', { class: 'text-xs text-base-content/50', text: 'Sem saldo em estoque. Informe um endereço novo.' })]));
      } catch (_error) {
        box.replaceChildren(h('span', { class: 'text-xs text-base-content/50', text: 'Não foi possível carregar os endereços.' }));
      }
    }

    function invalid(field, message) {
      field?.classList.add('input-error');
      field?.focus();
      toast('warning', message);
    }

    async function submit(event) {
      event.preventDefault();
      if (state.saving || !state.selected) return;
      const item = state.selected;
      const qtd = Number.parseInt(els.qtd.value, 10) || 0;
      let payload;
      let confirmText = '';
      if (mode === 'entrada') {
        const endereco = q('[data-field="entrada:endereco"]');
        const origemChoice = (els.form.querySelector('input[name="entrada-origem"]:checked') || {}).value;
        const manual = q('[data-field="entrada:origem_manual"]');
        const origem = origemChoice === '__china__' ? manual.value.trim() : origemChoice;
        if (qtd <= 0) return invalid(els.qtd, 'Informe uma quantidade maior que zero.');
        if (!endereco.value.trim()) return invalid(endereco, 'Informe o endereço.');
        if (!origem) return invalid(manual, 'Informe a origem da reposição China.');
        payload = { marca: state.marca, sub_number: item.sub_number, qtd, endereco: endereco.value.trim().toUpperCase(), origem };
      } else {
        const max = saidaMax(item);
        const motivo = (els.form.querySelector('input[name="saida-motivo"]:checked') || {}).value;
        if (!max) return invalid(els.qtd, 'Todo o saldo desta sub-parte está reservado para pedidos. Use SC - Gestão de Movimentação.');
        if (qtd <= 0) return invalid(els.qtd, 'Informe uma quantidade maior que zero.');
        if (qtd > max) {
          return invalid(els.qtd, Number(item.qtd_reservada_sub)
            ? `Máximo para saída comum: ${fmt(max)} un. (${fmt(item.qtd_reservada_sub)} un. reservadas para pedidos).`
            : `Quantidade máxima disponível neste endereço: ${fmt(max)}.`);
        }
        payload = { estoque_id: item.estoque_id, qtd, motivo };
        confirmText = `Registrar saída de ${fmt(qtd)} un. de ${item.sub_number} (${item.endereco}) por ${motivo}?`;
      }
      if (confirmText && typeof window.confirmDialog === 'function' && !(await window.confirmDialog(confirmText))) return;

      state.saving = true;
      const original = els.submit.innerHTML;
      els.submit.disabled = true;
      els.submit.innerHTML = '<span class="loading loading-spinner loading-sm"></span>Registrando...';
      try {
        const data = await fetchJson(mode === 'entrada' ? urls.entrada : urls.saida, { method: 'POST', body: payload });
        toast('success', data.message || 'Movimentação registrada.');
        if (mode === 'entrada') {
          els.qtd.value = '';
          q('[data-field="entrada:endereco"]').value = '';
          loadAddresses(item);
          await load();
        } else {
          const remaining = Number(data.qtd_restante ?? 0);
          await load();
          const refreshed = state.items.find((row) => String(row.estoque_id) === String(item.estoque_id));
          if (remaining > 0 && refreshed) select(refreshed); else clearSelection();
        }
      } catch (error) {
        toast('error', error.message || 'Erro ao registrar.');
      } finally {
        state.saving = false;
        els.submit.disabled = false;
        els.submit.innerHTML = original;
      }
    }

    els.search.addEventListener('input', debounce(() => { state.q = els.search.value.trim(); state.page = 1; load(); }));
    els.clear.addEventListener('click', clearSelection);
    els.form.addEventListener('submit', submit);
    els.form.addEventListener('input', (event) => event.target.classList?.remove('input-error'));
    if (mode === 'entrada') {
      const wrap = q('[data-china-wrap]');
      els.form.addEventListener('change', (event) => {
        if (event.target.name !== 'entrada-origem') return;
        const china = event.target.value === '__china__';
        wrap.classList.toggle('hidden', !china);
        if (china) q('[data-field="entrada:origem_manual"]').focus();
      });
    } else {
      q('[data-fill-max]').addEventListener('click', () => { if (state.selected) { els.qtd.value = String(saidaMax(state.selected) || ''); els.qtd.focus(); } });
    }
    renderBrands();
    return { load };
  }

  const flow = ['entrada', 'saida'].includes(mode) && !(isBasic && mode === 'saida') ? makeFlow(mode) : null;

  // ---------- histórico ----------
  const historico = (() => {
    const els = {
      body: document.getElementById('mov-his-body'), search: document.getElementById('mov-his-search'),
      tipo: document.getElementById('mov-his-tipo'), ini: document.getElementById('mov-his-ini'), fim: document.getElementById('mov-his-fim'),
      clear: document.getElementById('mov-his-clear'), exportBtn: document.getElementById('mov-his-export'),
      status: document.getElementById('mov-his-status'), pageSize: document.getElementById('mov-his-page-size'),
      first: document.getElementById('mov-his-first'), prev: document.getElementById('mov-his-prev'),
      next: document.getElementById('mov-his-next'), last: document.getElementById('mov-his-last'), label: document.getElementById('mov-his-page-label'),
    };
    if (!els.body) return { load() {} };
    const state = { page: 1, pages: 1, total: 0, ticket: 0 };
    const syncPager = pager(els, state, () => load());

    function filters() {
      const params = new URLSearchParams();
      if (els.search.value.trim()) params.set('q', els.search.value.trim());
      if (els.tipo.value) params.set('tipo', els.tipo.value);
      if (els.ini.value) params.set('data_inicial', els.ini.value);
      if (els.fim.value) params.set('data_final', els.fim.value);
      return params;
    }

    async function load() {
      const ticket = ++state.ticket;
      const limit = Number(els.pageSize.value) || 25;
      const params = filters();
      els.clear.disabled = ![...params.keys()].length;
      params.set('limit', String(limit));
      params.set('offset', String((state.page - 1) * limit));
      els.status.textContent = 'Carregando...';
      if (!els.body.children.length) els.body.replaceChildren(messageRow(9, 'loading', 'Carregando histórico...'));
      try {
        const data = await fetchJson(`${urls.historico}?${params}`);
        if (ticket !== state.ticket) return;
        state.total = Number(data.total || 0);
        state.pages = Math.max(Math.ceil(state.total / limit), 1);
        if (state.page > state.pages) { state.page = state.pages; load(); return; }
        Object.entries(data.summary || {}).forEach(([key, value]) => {
          const node = root.querySelector(`[data-his-kpi="${key}"]`);
          if (node) node.textContent = fmt(value);
        });
        const items = data.items || [];
        els.body.replaceChildren(...(items.length ? items.map(row) : [messageRow(9, 'empty', 'Nenhuma movimentação para os filtros atuais.')]));
        els.status.textContent = state.total ? `${fmt(state.total)} movimentação(ões)` : 'Sem movimentações';
      } catch (error) {
        if (ticket !== state.ticket) return;
        els.body.replaceChildren(messageRow(9, 'error', error.message, { label: 'Tentar novamente', run: load }));
        els.status.textContent = 'Erro ao carregar';
      }
      syncPager();
    }

    function row(item) {
      const entrada = String(item.tipo).toLowerCase() === 'entrada';
      const detail = entrada ? item.origem : item.motivo;
      return h('tr', {}, [
        h('td', { class: 'whitespace-nowrap text-sm', text: brDateTime(item.data) }),
        h('td', {}, h('span', { class: `badge badge-sm gap-1 ${entrada ? 'badge-success' : 'badge-error'}` }, [
          h('i', { class: `bi ${entrada ? 'bi-box-arrow-in-down' : 'bi-box-arrow-up'}`, 'aria-hidden': 'true' }), entrada ? 'Entrada' : 'Saída'])),
        h('td', { class: 'min-w-[11rem]' }, [
          h('span', { class: 'sp-mono block text-sm font-bold', text: dash(item.sub_number) }),
          h('span', { class: 'sp-clamp-2 text-xs text-base-content/65', title: item.sub_name || '', text: dash(item.sub_name) }),
        ]),
        h('td', { class: 'sp-mono whitespace-nowrap text-xs', title: item.part_name || '', text: dash(item.part_number) }),
        h('td', { class: `sp-qty text-right ${entrada ? 'text-success' : 'text-error'}`, text: `${entrada ? '+' : '−'}${fmt(item.qtd)}` }),
        h('td', {}, item.endereco ? h('span', { class: 'sp-chip sp-mono', text: item.endereco }) : '—'),
        h('td', { class: 'max-w-[14rem]' }, h('span', { class: 'sp-clamp-2 text-sm', title: detail || '', text: dash(detail === '-' ? '' : detail) })),
        h('td', { class: 'whitespace-nowrap text-sm' }, item.pedido_id ? h('span', { class: 'badge badge-ghost badge-sm', text: `#${item.pedido_id}` }) : '—'),
        h('td', { class: 'max-w-[14rem]' }, h('span', { class: 'sp-clamp-2 text-sm', title: item.colaborador_label || '', text: dash(item.colaborador_label || item.colaborador) })),
      ]);
    }

    const reload = () => { state.page = 1; load(); };
    els.search.addEventListener('input', debounce(reload));
    [els.tipo, els.ini, els.fim, els.pageSize].forEach((node) => node.addEventListener('change', reload));
    els.clear.addEventListener('click', () => { els.search.value = ''; els.tipo.value = ''; els.ini.value = ''; els.fim.value = ''; reload(); });
    els.exportBtn.addEventListener('click', () => { window.location.href = `${urls.historicoExport}?${filters()}`; });
    return { load };
  })();

  if (flow) flow.load();
  if (mode === 'historico') historico.load();
});
