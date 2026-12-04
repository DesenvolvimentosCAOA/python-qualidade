// FQE > Campanhas: Cadastrar Campanhas, Lançar Dados e Verificar Campanhas/Histórico.
(() => {
  const root = document.getElementById('fqe-campanhas');
  if (!root) return;
  const page = root.dataset.page;

  const VIN_RE = /^[A-HJ-NPR-Z0-9]{17}$/;

  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (char) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[char]);
  }

  function toast(kind, message) {
    if (typeof window.showToast === 'function') window.showToast(kind, message);
  }

  // Resposta HTML (login expirado, erro do servidor) vira mensagem clara em vez de "Unexpected token '<'".
  async function requestJson(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...(options.headers || {}) },
    });
    const type = response.headers.get('Content-Type') || '';
    const payload = type.includes('application/json') ? await response.json().catch(() => null) : null;
    if (!payload) {
      const error = new Error(response.status === 403 ? 'Sem permissão para esta ação.' : 'Resposta inesperada do servidor. Recarregue a página.');
      error.status = response.status;
      throw error;
    }
    if (!response.ok || !payload.ok) {
      const error = new Error(payload.error || 'Não foi possível concluir a operação.');
      error.status = response.status;
      error.payload = payload;
      throw error;
    }
    return payload;
  }

  function showScreen(name) {
    root.querySelectorAll('[data-screen]').forEach((section) => {
      section.classList.toggle('hidden', section.dataset.screen !== name);
    });
  }

  function emptyState(message, isError = false) {
    return `<div class="col-span-full grid min-h-40 place-items-center rounded-lg border border-dashed border-base-300 px-4 text-center text-sm ${isError ? 'text-error' : 'text-base-content/60'}">${esc(message)}</div>`;
  }

  function fmt(value) {
    return Number(value || 0).toLocaleString('pt-BR');
  }

  function pct(value) {
    return `${Number(value || 0).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
  }

  function imageFallback(img) {
    img.addEventListener('error', () => {
      const holder = img.parentElement;
      img.remove();
      if (holder && !holder.querySelector('i')) holder.insertAdjacentHTML('beforeend', '<i class="bi bi-car-front" aria-hidden="true"></i>');
    }, { once: true });
  }

  function campaignParam() {
    return new URL(window.location.href).searchParams.get('campanha') || '';
  }

  function setCampaignParam(id) {
    const url = new URL(window.location.href);
    if (id) url.searchParams.set('campanha', id);
    else url.searchParams.delete('campanha');
    history.replaceState(null, '', url);
  }

  // ---------- Lista de campanhas (Lançar e Histórico) ----------
  function campaignCards(onSelect) {
    const grid = root.querySelector('[data-campaign-grid]');
    const search = root.querySelector('[data-campaign-search]');
    let campaigns = [];

    function render() {
      const term = (search?.value || '').trim().toLocaleLowerCase('pt-BR');
      const items = campaigns.filter((item) => !term || [item.id_campanha, item.carro, item.versao, item.problema]
        .join(' ').toLocaleLowerCase('pt-BR').includes(term));
      if (!campaigns.length) {
        grid.innerHTML = emptyState('Nenhuma campanha cadastrada ainda.');
        return;
      }
      if (!items.length) {
        grid.innerHTML = emptyState('Nenhuma campanha encontrada para a busca.');
        return;
      }
      grid.innerHTML = items.map((item) => `
        <button type="button" class="fc-tile fc-campaign" data-campaign="${esc(item.id_campanha)}">
          <span class="fc-campaign-head">
            <span class="fc-mono text-primary">${esc(item.id_campanha)}</span>
            <span class="badge badge-sm ${item.status === 'Concluída' ? 'badge-success' : 'badge-warning'}">${esc(item.status)}</span>
          </span>
          <strong class="text-sm">${esc(item.carro)} · ${esc(item.versao)}</strong>
          <span class="fc-problem">${esc(item.problema)}</span>
          <progress class="progress progress-primary w-full" value="${Number(item.progresso || 0)}" max="100" aria-label="Progresso ${pct(item.progresso)}"></progress>
          <span class="fc-counts">
            <span><b>${fmt(item.verificados)}</b>/${fmt(item.total)} verificados</span>
            <span class="text-error"><b>${fmt(item.com_problema)}</b> com problema</span>
            <span>Criada em ${esc(item.criado_em_display)}</span>
          </span>
        </button>`).join('');
    }

    async function load() {
      grid.innerHTML = '<div class="col-span-full grid min-h-40 place-items-center"><span class="loading loading-spinner loading-md text-primary"></span></div>';
      try {
        const payload = await requestJson(root.dataset.listUrl);
        // Em andamento primeiro; dentro de cada grupo, as mais recentes.
        campaigns = (payload.campaigns || []).sort((a, b) => (a.status === 'Concluída') - (b.status === 'Concluída'));
        render();
        return campaigns;
      } catch (error) {
        grid.innerHTML = emptyState(error.message, true);
        return [];
      }
    }

    search?.addEventListener('input', render);
    grid.addEventListener('click', (event) => {
      const card = event.target.closest('[data-campaign]');
      if (!card) return;
      const item = campaigns.find((entry) => entry.id_campanha === card.dataset.campaign);
      if (item) onSelect(item);
    });
    return { load, find: (id) => campaigns.find((item) => item.id_campanha === id) };
  }

  function fillCampaignHeader(item) {
    root.querySelectorAll('[data-campaign-id]').forEach((el) => { el.textContent = item.id_campanha; });
    root.querySelectorAll('[data-campaign-vehicle]').forEach((el) => { el.textContent = `${item.carro} · ${item.versao}`; });
    root.querySelectorAll('[data-campaign-problem]').forEach((el) => { el.textContent = item.problema; });
    root.querySelectorAll('[data-campaign-progress]').forEach((el) => { el.value = Number(item.progresso || 0); });
    const counts = root.querySelector('[data-campaign-counts]');
    if (counts) {
      counts.innerHTML = `<span><b>${fmt(item.verificados)}</b> de <b>${fmt(item.total)}</b> verificados (${pct(item.progresso)})</span>`
        + `<span class="text-error"><b>${fmt(item.com_problema)}</b> com problema</span>`
        + `<span class="text-success"><b>${fmt(item.sem_problema)}</b> sem problema</span>`
        + `<span><b>${fmt(item.pendentes)}</b> pendentes</span>`;
    }
  }

  // ---------- Cadastrar ----------
  function initCadastrar() {
    const state = { carro: null, versao: null };
    const carGrid = document.getElementById('fc-car-grid');
    const versionGrid = document.getElementById('fc-version-grid');
    const vinsInput = document.getElementById('fc-vins');
    const form = document.getElementById('fc-create-form');
    const submit = document.getElementById('fc-create-submit');

    function markSteps(current) {
      const order = ['carro', 'versao', 'dados'];
      root.querySelectorAll('.fc-steps [data-step]').forEach((li) => {
        const index = order.indexOf(li.dataset.step);
        li.classList.toggle('is-current', li.dataset.step === current);
        li.classList.toggle('is-done', index < order.indexOf(current));
      });
      document.getElementById('fc-step-carro').textContent = state.carro?.nome || 'Selecionar';
      document.getElementById('fc-step-versao').textContent = state.versao?.nome || 'Aguardando';
    }

    function go(screen) {
      showScreen(screen);
      if (screen !== 'sucesso') markSteps(screen);
    }

    function tiles(items, kind) {
      return items.map((item, index) => `
        <button type="button" class="fc-tile" data-${kind}="${index}">
          <span class="fc-tile-media"><img src="${esc(item.imagem || '')}" alt="" loading="lazy"></span>
          <span class="fc-tile-body"><strong>${esc(item.nome)}</strong><small>${kind === 'car' ? 'Selecionar modelo' : 'Selecionar versão'}</small></span>
        </button>`).join('');
    }

    async function loadCars() {
      try {
        const payload = await requestJson(root.dataset.catalogUrl);
        const cars = payload.veiculos || [];
        carGrid.innerHTML = cars.length ? tiles(cars, 'car') : emptyState('Nenhum modelo cadastrado no JOB do FQE.');
        carGrid.querySelectorAll('img').forEach(imageFallback);
        carGrid.onclick = (event) => {
          const button = event.target.closest('[data-car]');
          if (!button) return;
          state.carro = cars[Number(button.dataset.car)];
          state.versao = null;
          loadVersions();
        };
      } catch (error) {
        carGrid.innerHTML = emptyState(error.message, true);
      }
    }

    async function loadVersions() {
      go('versao');
      versionGrid.innerHTML = '<div class="col-span-full grid min-h-40 place-items-center"><span class="loading loading-spinner loading-md text-primary"></span></div>';
      try {
        const url = new URL(root.dataset.catalogUrl, window.location.origin);
        url.searchParams.set('carro', state.carro.nome);
        const payload = await requestJson(url);
        const versions = payload.modelos || [];
        versionGrid.innerHTML = versions.length ? tiles(versions, 'version') : emptyState('Nenhuma versão para este modelo.');
        versionGrid.querySelectorAll('img').forEach(imageFallback);
        versionGrid.onclick = (event) => {
          const button = event.target.closest('[data-version]');
          if (!button) return;
          state.versao = versions[Number(button.dataset.version)];
          openForm();
        };
      } catch (error) {
        versionGrid.innerHTML = emptyState(error.message, true);
      }
    }

    function openForm() {
      const image = document.getElementById('fc-summary-image');
      image.classList.remove('hidden');
      image.src = state.versao.imagem || state.carro.imagem || '';
      image.onerror = () => image.classList.add('hidden');
      document.getElementById('fc-summary-carro').textContent = state.carro.nome;
      document.getElementById('fc-summary-versao').textContent = state.versao.nome;
      go('dados');
      document.getElementById('fc-problema').focus();
    }

    function parseVins() {
      const valid = [];
      const invalid = [];
      let duplicated = 0;
      const seen = new Set();
      vinsInput.value.split(/[\s,;]+/).forEach((token) => {
        const vin = token.trim().toUpperCase();
        if (!vin) return;
        if (!VIN_RE.test(vin)) invalid.push(vin);
        else if (seen.has(vin)) duplicated += 1;
        else { seen.add(vin); valid.push(vin); }
      });
      return { valid, invalid, duplicated };
    }

    function updateCounts() {
      const result = parseVins();
      document.getElementById('fc-count-valid').textContent = fmt(result.valid.length);
      document.getElementById('fc-count-dup').textContent = fmt(result.duplicated);
      document.getElementById('fc-count-invalid').textContent = fmt(result.invalid.length);
      document.getElementById('fc-summary-vins').textContent = fmt(result.valid.length);
      const box = document.getElementById('fc-invalid-box');
      box.classList.toggle('hidden', !result.invalid.length);
      document.getElementById('fc-invalid-list').textContent = result.invalid.slice(0, 200).join(', ')
        + (result.invalid.length > 200 ? ` … (+${result.invalid.length - 200})` : '');
      return result;
    }

    let countTimer;
    vinsInput.addEventListener('input', () => {
      clearTimeout(countTimer);
      countTimer = setTimeout(updateCounts, 150);
    });

    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const problema = document.getElementById('fc-problema').value.trim();
      const vins = updateCounts();
      if (!problema) { toast('warning', 'Descreva o problema a ser investigado.'); document.getElementById('fc-problema').focus(); return; }
      if (vins.invalid.length) { toast('warning', 'Corrija os VINs inválidos antes de salvar.'); vinsInput.focus(); return; }
      if (!vins.valid.length) { toast('warning', 'Informe a lista de VINs da campanha.'); vinsInput.focus(); return; }
      submit.disabled = true;
      submit.classList.add('loading');
      try {
        const payload = await requestJson(root.dataset.createUrl, {
          method: 'POST',
          body: JSON.stringify({ carro: state.carro.nome, versao: state.versao.nome, problema, vins: vins.valid.join('\n') }),
        });
        toast('success', payload.message);
        document.getElementById('fc-created-id').textContent = payload.id_campanha;
        document.getElementById('fc-created-detail').textContent = `${state.carro.nome} · ${state.versao.nome} · ${fmt(payload.total_vins)} VIN(s)`;
        const launch = new URL(root.dataset.lancarUrl, window.location.origin);
        launch.searchParams.set('campanha', payload.id_campanha);
        document.getElementById('fc-created-launch').href = launch.pathname + launch.search;
        form.reset();
        updateCounts();
        showScreen('sucesso');
      } catch (error) {
        toast('error', error.message);
      } finally {
        submit.disabled = false;
        submit.classList.remove('loading');
      }
    });

    root.addEventListener('click', (event) => {
      const back = event.target.closest('[data-back]');
      if (!back) return;
      if (back.dataset.back === 'carro') { state.carro = null; state.versao = null; }
      if (back.dataset.back === 'versao') state.versao = null;
      go(back.dataset.back);
    });

    markSteps('carro');
    loadCars();
  }

  // ---------- Lançar ----------
  function initLancar() {
    let current = null;
    let busy = false;
    const vinInput = document.getElementById('fc-vin');
    const stateBox = document.getElementById('fc-vin-state');
    const observacao = document.getElementById('fc-observacao');
    const recent = document.getElementById('fc-recent');
    const recentItems = [];

    function urlFor(template, extra = {}) {
      const url = new URL(root.dataset[template].replace('__ID__', encodeURIComponent(current.id_campanha)), window.location.origin);
      Object.entries(extra).forEach(([key, value]) => url.searchParams.set(key, value));
      return url;
    }

    function setState(tone, html) {
      stateBox.dataset.tone = tone;
      stateBox.innerHTML = html;
      stateBox.classList.toggle('hidden', !html);
    }

    const cards = campaignCards((item) => select(item));

    function select(item) {
      current = item;
      fillCampaignHeader(item);
      setCampaignParam(item.id_campanha);
      setState('', '');
      vinInput.value = '';
      observacao.value = '';
      showScreen('lancamento');
      vinInput.focus();
    }

    async function lookup() {
      const vin = vinInput.value.trim().toUpperCase();
      vinInput.value = vin;
      if (vin.length < 6) { setState('', ''); return null; }
      try {
        const payload = await requestJson(urlFor('consultUrlTemplate', { vin }));
        if (payload.vin !== vin) vinInput.value = payload.vin;
        const done = payload.resultado !== 'Pendente';
        setState(done ? 'info' : 'success', done
          ? `<i class="bi bi-info-circle" aria-hidden="true"></i><span><b class="fc-mono">${esc(payload.vin)}</b> já lançado como <b>${esc(payload.resultado)}</b> em ${esc(payload.lancado_em_display)}${payload.lancado_por ? ` por ${esc(payload.lancado_por)}` : ''}.</span>`
          : `<i class="bi bi-check-circle" aria-hidden="true"></i><span><b class="fc-mono">${esc(payload.vin)}</b> faz parte da campanha. Informe o resultado.</span>`);
        return payload;
      } catch (error) {
        setState('error', `<i class="bi bi-x-octagon" aria-hidden="true"></i><span>${esc(error.message)}</span>`);
        return null;
      }
    }

    async function launch(resultado, confirmed = false) {
      if (busy) return;
      const vin = vinInput.value.trim().toUpperCase();
      if (vin.length < 6) { toast('warning', 'Informe o VIN.'); vinInput.focus(); return; }
      busy = true;
      root.querySelectorAll('[data-result]').forEach((button) => { button.disabled = true; });
      try {
        const payload = await requestJson(urlFor('launchUrlTemplate'), {
          method: 'POST',
          body: JSON.stringify({ vin, resultado, observacao: observacao.value.trim(), confirmar_alteracao: confirmed }),
        });
        toast('success', payload.message);
        current = payload.campaign;
        fillCampaignHeader(current);
        recentItems.unshift({ vin: payload.vin, resultado: payload.resultado });
        recentItems.splice(10);
        recent.innerHTML = recentItems.map((item) => `<li class="flex items-center justify-between gap-2"><span class="fc-mono text-xs">${esc(item.vin)}</span><span class="badge badge-sm ${item.resultado === 'Com problema' ? 'badge-error' : 'badge-success'}">${esc(item.resultado)}</span></li>`).join('');
        setState(payload.resultado === 'Com problema' ? 'error' : 'success',
          `<i class="bi ${payload.resultado === 'Com problema' ? 'bi-exclamation-octagon' : 'bi-check2-circle'}" aria-hidden="true"></i><span><b class="fc-mono">${esc(payload.vin)}</b>: ${esc(payload.resultado)}.</span>`);
        vinInput.value = '';
        observacao.value = '';
        vinInput.focus();
      } catch (error) {
        if (error.status === 409 && error.payload?.needs_confirmation && !confirmed) {
          const ok = typeof window.confirmDialog === 'function'
            ? await window.confirmDialog(`${error.message}\n\nNovo resultado: ${resultado}.`)
            : false;
          busy = false;
          root.querySelectorAll('[data-result]').forEach((button) => { button.disabled = false; });
          if (ok) await launch(resultado, true);
          return;
        }
        setState('error', `<i class="bi bi-x-octagon" aria-hidden="true"></i><span>${esc(error.message)}</span>`);
        toast('error', error.message);
      } finally {
        busy = false;
        root.querySelectorAll('[data-result]').forEach((button) => { button.disabled = false; });
      }
    }

    let lookupTimer;
    vinInput.addEventListener('input', () => {
      vinInput.value = vinInput.value.toUpperCase().replace(/[^A-Z0-9]/g, '');
      clearTimeout(lookupTimer);
      // Leitor de código de barras digita os 17 caracteres de uma vez: consulta imediata.
      lookupTimer = setTimeout(lookup, vinInput.value.length === 17 ? 0 : 400);
    });
    document.getElementById('fc-launch-form').addEventListener('submit', (event) => {
      event.preventDefault();
      clearTimeout(lookupTimer);
      lookup();
    });
    root.querySelectorAll('[data-result]').forEach((button) => {
      button.addEventListener('click', () => launch(button.dataset.result));
    });
    root.addEventListener('click', async (event) => {
      if (!event.target.closest('[data-back]')) return;
      current = null;
      setCampaignParam('');
      showScreen('campanhas');
      await cards.load();
    });

    cards.load().then(() => {
      const requested = cards.find(campaignParam());
      if (requested) select(requested);
    });
  }

  // ---------- Histórico ----------
  function initHistorico() {
    let current = null;
    const filters = { status: '', q: '', page: 1 };
    let loadId = 0;
    const body = document.getElementById('fc-vins-body');
    const meta = document.getElementById('fc-vins-meta');
    const pageInfo = document.getElementById('fc-page-info');
    const prev = document.getElementById('fc-page-prev');
    const next = document.getElementById('fc-page-next');
    let pages = 1;

    const cards = campaignCards((item) => select(item));

    function fillKpis(item) {
      fillCampaignHeader(item);
      ['total', 'verificados', 'pendentes', 'com_problema', 'sem_problema'].forEach((key) => {
        const el = root.querySelector(`[data-kpi="${key}"]`);
        if (el) el.textContent = fmt(item[key]);
      });
      root.querySelector('[data-kpi="incidencia"]').textContent = pct(item.incidencia);
      const status = root.querySelector('[data-campaign-status]');
      status.textContent = item.status;
      status.className = `badge ${item.status === 'Concluída' ? 'badge-success' : 'badge-warning'}`;
      root.querySelector('[data-campaign-meta]').textContent = `Criada em ${item.criado_em_display}${item.criado_por ? ` por ${item.criado_por}` : ''} · último lançamento: ${item.ultimo_lancamento_display}`;
    }

    function badge(resultado) {
      const tone = resultado === 'Com problema' ? 'badge-error' : resultado === 'Sem problema' ? 'badge-success' : 'badge-ghost';
      return `<span class="badge badge-sm ${tone}">${esc(resultado)}</span>`;
    }

    async function loadVins() {
      if (!current) return;
      const id = ++loadId;
      body.innerHTML = '<tr><td colspan="5" class="py-8 text-center"><span class="loading loading-spinner loading-sm"></span></td></tr>';
      const url = new URL(root.dataset.vinsUrlTemplate.replace('__ID__', encodeURIComponent(current.id_campanha)), window.location.origin);
      if (filters.status) url.searchParams.set('status', filters.status);
      if (filters.q) url.searchParams.set('q', filters.q);
      url.searchParams.set('page', filters.page);
      try {
        const payload = await requestJson(url);
        if (id !== loadId) return;
        current = payload.campaign;
        fillKpis(current);
        pages = payload.pages;
        body.innerHTML = payload.items.length ? payload.items.map((item) => `
          <tr>
            <td class="fc-mono">${esc(item.vin)}</td>
            <td>${badge(item.resultado)}</td>
            <td class="max-w-md whitespace-normal">${esc(item.observacao || '-')}</td>
            <td class="whitespace-nowrap">${esc(item.lancado_em_display)}</td>
            <td>${esc(item.lancado_por || '-')}</td>
          </tr>`).join('') : '<tr><td colspan="5" class="py-8 text-center text-base-content/60">Nenhum VIN para este filtro.</td></tr>';
        meta.textContent = `${fmt(payload.total)} VIN(s) no filtro`;
        pageInfo.textContent = `${payload.page} / ${payload.pages}`;
        prev.disabled = payload.page <= 1;
        next.disabled = payload.page >= payload.pages;
      } catch (error) {
        if (id !== loadId) return;
        body.innerHTML = `<tr><td colspan="5" class="py-8 text-center text-error">${esc(error.message)}</td></tr>`;
      }
    }

    function select(item) {
      current = item;
      filters.status = '';
      filters.q = '';
      filters.page = 1;
      document.getElementById('fc-vin-search').value = '';
      root.querySelectorAll('.fc-chip').forEach((chip) => chip.setAttribute('aria-pressed', chip.dataset.status === '' ? 'true' : 'false'));
      setCampaignParam(item.id_campanha);
      fillKpis(item);
      showScreen('detalhe');
      loadVins();
    }

    root.querySelectorAll('.fc-chip').forEach((chip) => chip.addEventListener('click', () => {
      root.querySelectorAll('.fc-chip').forEach((other) => other.setAttribute('aria-pressed', other === chip ? 'true' : 'false'));
      filters.status = chip.dataset.status;
      filters.page = 1;
      loadVins();
    }));
    let searchTimer;
    document.getElementById('fc-vin-search').addEventListener('input', (event) => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        filters.q = event.target.value.trim().toUpperCase();
        filters.page = 1;
        loadVins();
      }, 300);
    });
    prev.addEventListener('click', () => { if (filters.page > 1) { filters.page -= 1; loadVins(); } });
    next.addEventListener('click', () => { if (filters.page < pages) { filters.page += 1; loadVins(); } });
    root.addEventListener('click', async (event) => {
      if (!event.target.closest('[data-back]')) return;
      current = null;
      setCampaignParam('');
      showScreen('campanhas');
      await cards.load();
    });

    cards.load().then(() => {
      const requested = cards.find(campaignParam());
      if (requested) select(requested);
    });
  }

  if (page === 'cadastrar') initCadastrar();
  else if (page === 'lancar') initLancar();
  else if (page === 'historico') initHistorico();
})();
