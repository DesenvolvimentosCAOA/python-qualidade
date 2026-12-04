(() => {
  const root = document.getElementById('lancamento-root');
  if (!root || !root.dataset.rotasUrl) return;

  const byId = (id) => document.getElementById(id);
  const els = {
    hero: byId('hero-section'), btnRotas: byId('btn-rotas'), btnAndamento: byId('btn-rotas-andamento'), andamentoCount: byId('rotas-andamento-count'),
    rotasSection: byId('rotas-section'), search: byId('rotas-search'), predio: byId('rotas-predio'), rotasState: byId('rotas-state'), rotasGrid: byId('rotas-grid'),
    detailSection: byId('rota-detail-section'), detailId: byId('rota-detail-id'), detailPredio: byId('rota-detail-predio'), detailModelo: byId('rota-detail-modelo'),
    detailPn: byId('rota-detail-pn'), detailName: byId('rota-detail-name'), detailDescricao: byId('rota-detail-descricao'), detailRunning: byId('rota-detail-running'),
    start: byId('rota-start'), detailBack: byId('rota-detail-back'),
    andamentoSection: byId('rotas-andamento-section'), andamentoState: byId('andamento-state'), andamentoGrid: byId('andamento-grid'),
    modal: byId('rota-encerrar-modal'), form: byId('encerrar-form'), title: byId('encerrar-title'), context: byId('encerrar-context'),
    inicio: byId('encerrar-inicio'), tempo: byId('encerrar-tempo'), qtdOk: byId('encerrar-qtd-ok'), qtdNg: byId('encerrar-qtd-ng'),
    observacao: byId('encerrar-observacao'), submit: byId('encerrar-submit'), close: byId('encerrar-close'), cancel: byId('encerrar-cancel'),
  };
  const SECTIONS = { list: els.rotasSection, detail: els.detailSection, andamento: els.andamentoSection };
  const state = { routes: [], inProgress: [], clockOffset: 0, selected: null, finishing: null, loading: null, timer: null };

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const normalize = (value) => String(value || '').trim().toLocaleUpperCase('pt-BR');
  const toast = (kind, message) => {
    if (typeof window.showToast === 'function') window.showToast(kind, message, kind === 'error' ? 6000 : 3500);
  };

  async function requestJson(url, options = {}) {
    const response = await fetch(url, { ...options, headers: { Accept: 'application/json', ...(options.headers || {}) } });
    const isJson = (response.headers.get('content-type') || '').includes('application/json');
    const data = isJson ? await response.json().catch(() => ({})) : {};
    if (!isJson) {
      throw new Error(response.status === 403
        ? 'Você não possui permissão para esta operação.'
        : 'Resposta inesperada do servidor. Recarregue a página e tente novamente.');
    }
    if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível concluir a operação.');
    return data;
  }

  // Datas do servidor chegam em horário de Brasília ("YYYY-MM-DD HH:MM:SS"); ambas são lidas
  // como horário local do navegador, então a diferença entre elas é correta em qualquer fuso.
  const parseServerDate = (value) => {
    const match = String(value || '').match(/^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})$/);
    return match ? new Date(+match[1], +match[2] - 1, +match[3], +match[4], +match[5], +match[6]).getTime() : NaN;
  };
  function elapsed(startValue) {
    const start = parseServerDate(startValue);
    if (Number.isNaN(start)) return { label: '-' };
    const ms = Math.max(0, Date.now() - state.clockOffset - start);
    return { label: fmtDuration(Math.floor(ms / 1000)) };
  }
  // HHH:MM:SS (horas acumuladas, sem virar dias).
  function fmtDuration(totalSeconds) {
    const seconds = Math.max(0, Math.round(totalSeconds));
    const pad = (value, size) => String(value).padStart(size, '0');
    return `${pad(Math.floor(seconds / 3600), 3)}:${pad(Math.floor((seconds % 3600) / 60), 2)}:${pad(seconds % 60, 2)}`;
  }

  function busyButton(button, label) {
    const original = button.innerHTML;
    button.disabled = true;
    button.innerHTML = `<span class="loading loading-spinner loading-sm"></span>${escapeHtml(label)}`;
    return () => { button.disabled = false; button.innerHTML = original; };
  }

  // ----- Navegação -----

  function show(section) {
    els.hero.classList.toggle('hidden', Boolean(section));
    Object.entries(SECTIONS).forEach(([key, node]) => node.classList.toggle('hidden', key !== section));
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function renderAndamentoButton() {
    const count = state.inProgress.length;
    els.btnAndamento.classList.toggle('hidden', count === 0);
    els.andamentoCount.textContent = String(count);
  }

  // ----- Lista de rotas -----

  function renderPredioOptions() {
    const current = els.predio.value;
    const predios = [...new Set(state.routes.map((item) => item.predio).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'pt-BR'));
    els.predio.innerHTML = '<option value="">Prédio (todos)</option>'
      + predios.map((item) => `<option value="${escapeHtml(item)}">${escapeHtml(item)}</option>`).join('');
    if (predios.includes(current)) els.predio.value = current;
  }

  function renderRoutes() {
    const query = normalize(els.search.value);
    const predio = els.predio.value;
    const running = new Set(state.inProgress.map((item) => item.id_rota));
    const items = state.routes.filter((item) => (!predio || item.predio === predio) && (!query || normalize([
      item.id_rota, item.modelo, item.part_number, item.part_name, item.descricao, item.predio,
    ].join(' ')).includes(query)));
    els.rotasGrid.innerHTML = items.map((item) => `
      <button type="button" class="card border border-base-300 bg-base-100 text-left shadow-sm transition hover:border-primary hover:bg-primary/5" data-rota="${escapeHtml(item.id_rota)}">
        <span class="card-body gap-2 p-4">
          <span class="flex flex-wrap items-center justify-between gap-2">
            <strong class="font-mono text-primary">${escapeHtml(item.id_rota)}</strong>
            <span class="flex gap-1">
              ${running.has(item.id_rota) ? '<span class="badge badge-warning badge-sm">Em andamento</span>' : ''}
              <span class="badge badge-outline badge-sm">${escapeHtml(item.predio || '-')}</span>
            </span>
          </span>
          <span class="text-sm font-semibold">${escapeHtml(item.modelo || '-')}</span>
          <span class="text-xs"><span class="font-mono font-bold">${escapeHtml(item.part_number || '-')}</span> · ${escapeHtml(item.part_name || '-')}</span>
          <span class="line-clamp-2 text-xs text-base-content/60">${escapeHtml(item.descricao || '')}</span>
        </span>
      </button>`).join('');
    const empty = items.length === 0;
    els.rotasState.classList.toggle('hidden', !empty);
    if (empty) {
      els.rotasState.textContent = state.routes.length
        ? 'Nenhuma rota corresponde à busca.'
        : 'Nenhuma rota cadastrada. Cadastre em Registros › Cadastro - Rotas.';
    }
  }

  function openDetail(routeId) {
    const item = state.routes.find((route) => route.id_rota === routeId);
    if (!item) return;
    state.selected = item;
    els.detailId.textContent = item.id_rota;
    els.detailPredio.textContent = item.predio || '-';
    els.detailModelo.textContent = item.modelo || '-';
    els.detailPn.textContent = item.part_number || '-';
    els.detailName.textContent = item.part_name || '-';
    els.detailDescricao.textContent = item.descricao || '-';
    const running = state.inProgress.some((activity) => activity.id_rota === item.id_rota);
    els.detailRunning.classList.toggle('hidden', !running);
    els.start.disabled = running;
    show('detail');
  }

  // ----- Rotas em andamento -----

  function renderInProgress() {
    els.andamentoGrid.innerHTML = state.inProgress.map((item) => {
      const time = elapsed(item.data_inicio);
      return `
      <button type="button" class="card border border-warning/50 bg-base-100 text-left shadow-sm transition hover:border-warning hover:bg-warning/5" data-encerrar="${item.id}">
        <span class="card-body gap-2 p-4">
          <span class="flex flex-wrap items-center justify-between gap-2">
            <strong class="font-mono text-primary">${escapeHtml(item.id_rota)}</strong>
            <span class="badge badge-warning badge-sm gap-1"><span class="material-icons text-xs">timer</span><span data-elapsed="${escapeHtml(item.data_inicio)}">${time.label}</span></span>
          </span>
          <span class="text-sm font-semibold">${escapeHtml(item.modelo || '-')}</span>
          <span class="text-xs"><span class="font-mono font-bold">${escapeHtml(item.part_number || '-')}</span> · ${escapeHtml(item.part_name || '-')}</span>
          <span class="text-xs text-base-content/60">Início: ${escapeHtml(item.data_inicio_display)} · ${escapeHtml(item.turno || '')} · ${escapeHtml(item.predio || '')}</span>
          <span class="btn btn-warning btn-sm mt-1 gap-1"><span class="material-icons text-base">flag</span>Encerrar rota</span>
        </span>
      </button>`;
    }).join('');
    const empty = state.inProgress.length === 0;
    els.andamentoState.classList.toggle('hidden', !empty);
    if (empty) els.andamentoState.textContent = 'Você não tem rotas em andamento.';
  }

  function tick() {
    document.querySelectorAll('[data-elapsed]').forEach((node) => { node.textContent = elapsed(node.dataset.elapsed).label; });
    if (state.finishing && els.modal.open) {
      const time = elapsed(state.finishing.data_inicio);
      els.tempo.textContent = time.label;
    }
  }

  function setStatusOption(value) {
    els.form.querySelectorAll('[data-status-option]').forEach((label) => {
      const input = label.querySelector('input');
      const checked = input.value === value;
      input.checked = checked;
      label.classList.toggle('btn-outline', !checked);
      ['ring-4', 'ring-offset-2', 'ring-base-content/25'].forEach((name) => label.classList.toggle(name, checked));
    });
  }

  // OK: Qtd NG fixa em 0 (somente leitura). NG: Qtd NG obrigatória e maior que zero.
  function applyNgRule(status) {
    const isOk = status === 'OK';
    els.qtdNg.readOnly = isOk;
    els.qtdNg.classList.toggle('bg-base-200', isOk);
    els.qtdNg.min = status === 'NG' ? '1' : '0';
    els.qtdNg.max = isOk ? '0' : '1000000';
    if (isOk) els.qtdNg.value = '0';
    else if (status === 'NG' && els.qtdNg.value === '0') els.qtdNg.value = '';
  }

  function openFinish(activityId) {
    const item = state.inProgress.find((activity) => String(activity.id) === String(activityId));
    if (!item) return;
    state.finishing = item;
    els.form.reset();
    setStatusOption('');
    applyNgRule('');
    els.title.textContent = item.id_rota;
    els.context.textContent = `${item.modelo || '-'} · ${item.part_number || '-'} · ${item.part_name || '-'}`;
    els.inicio.textContent = item.data_inicio_display || '-';
    els.modal.showModal();
    tick();
  }

  // ----- Servidor -----

  async function load() {
    if (state.loading) return state.loading;
    state.loading = (async () => {
      try {
        const data = await requestJson(root.dataset.rotasUrl);
        state.routes = data.routes || [];
        state.inProgress = data.in_progress || [];
        const serverNow = parseServerDate(data.server_now);
        state.clockOffset = Number.isNaN(serverNow) ? 0 : Date.now() - serverNow;
        renderPredioOptions();
        renderRoutes();
        renderInProgress();
        renderAndamentoButton();
        return true;
      } catch (error) {
        toast('error', error.message);
        return false;
      } finally {
        state.loading = null;
      }
    })();
    return state.loading;
  }

  async function startRoute() {
    if (!state.selected) return;
    const restore = busyButton(els.start, 'Iniciando');
    try {
      const data = await requestJson(root.dataset.rotasStartUrl, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id_rota: state.selected.id_rota }),
      });
      toast('success', data.message);
      state.selected = null;
      await load();
      show(null);
    } catch (error) {
      toast('error', error.message);
    } finally {
      restore();
    }
  }

  async function finishRoute(event) {
    event.preventDefault();
    const item = state.finishing;
    if (!item) return;
    const status = (els.form.querySelector('input[name="encerrar-status"]:checked') || {}).value || '';
    if (!status) { toast('warning', 'Selecione o Status: OK ou NG.'); return; }
    if (els.qtdOk.value === '' || els.qtdNg.value === '') { toast('warning', 'Informe a Qtd OK e a Qtd NG.'); return; }
    if (status === 'NG' && !(Number(els.qtdNg.value) > 0)) {
      toast('warning', 'Com Status NG, a Qtd NG deve ser maior que zero.');
      els.qtdNg.focus();
      return;
    }
    if (status === 'OK' && Number(els.qtdNg.value) > 0) {
      toast('warning', 'Com Status OK, a Qtd NG deve ser zero.');
      els.qtdNg.focus();
      return;
    }
    const restore = busyButton(els.submit, 'Encerrando');
    try {
      const data = await requestJson(`${root.dataset.rotasUrl}/${encodeURIComponent(item.id)}/encerrar`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status, qtd_ok: els.qtdOk.value, qtd_ng: els.qtdNg.value, observacao: els.observacao.value }),
      });
      els.modal.close();
      state.finishing = null;
      toast('success', `${data.message} Tempo gasto: ${fmtDuration((Number(data.tempo_gasto) || 0) * 3600)}.`);
      await load();
      if (!state.inProgress.length) show(null);
    } catch (error) {
      toast('error', error.message);
      if (/encerrada/i.test(error.message)) {
        // Rota encerrada automaticamente (4 h) ou por outra sessão: atualiza a lista.
        els.modal.close();
        state.finishing = null;
        await load();
        if (!state.inProgress.length) show(null);
      }
    } finally {
      restore();
    }
  }

  // ----- Eventos -----

  els.btnRotas.addEventListener('click', async () => {
    els.search.value = '';
    show('list');
    if (!state.routes.length) {
      els.rotasState.classList.remove('hidden');
      els.rotasState.innerHTML = '<span class="loading loading-spinner loading-md text-primary"></span>';
    }
    await load();
  });
  els.btnAndamento.addEventListener('click', async () => {
    show('andamento');
    await load();
  });
  root.addEventListener('click', (event) => {
    if (event.target.closest('[data-rotas-home]')) { show(null); return; }
    const route = event.target.closest('[data-rota]');
    if (route) { openDetail(route.dataset.rota); return; }
    const finish = event.target.closest('[data-encerrar]');
    if (finish) openFinish(finish.dataset.encerrar);
  });
  els.form.addEventListener('change', (event) => {
    if (event.target.name === 'encerrar-status') {
      setStatusOption(event.target.value);
      applyNgRule(event.target.value);
    }
  });
  els.detailBack.addEventListener('click', () => show('list'));
  els.start.addEventListener('click', startRoute);
  els.search.addEventListener('input', renderRoutes);
  els.predio.addEventListener('change', renderRoutes);
  els.form.addEventListener('submit', finishRoute);
  els.close.addEventListener('click', () => els.modal.close());
  els.cancel.addEventListener('click', () => els.modal.close());
  // Os botões de Retrabalho/Inspeção trocam de seção pelo script principal: fecha as seções de rotas.
  ['btn-retrabalho', 'btn-inspecao'].forEach((id) => {
    const button = byId(id);
    if (button) button.addEventListener('click', () => Object.values(SECTIONS).forEach((node) => node.classList.add('hidden')));
  });

  state.timer = window.setInterval(tick, 1000);
  load();
})();
