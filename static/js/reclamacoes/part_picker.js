/* Seletor de peça Marca › Carro › Versão › Peça (mesmo catálogo e tabelas JOB/NC das Reclamações por ID).
 *
 * QappPartPicker.mount(container, {
 *   lockBrand: 'chery' | 'changan' | 'hyundai' | '',   // marca do BQR (as demais ficam indisponíveis)
 *   nacional: true | false,                            // BQR NBR aceita só PN nacional; os demais, só não nacional
 *   onSelect(selection), onCancel()
 * })
 * selection = { marca, carro, versao, modelo, part_number, part_name, isNacional, tables }
 */
(function () {
  const CATALOG_URL = '/banco-dados/api/job-process-availability';
  const ROWS_URL = (table) => `/banco-dados/api/tabela/${encodeURIComponent(table)}/rows?limit=0`;
  const NACIONAIS_URL = '/banco-dados/api/check-nacionais';
  const BRANDS = [
    { key: 'chery', label: 'Chery', logo: '/static/img/brands/chery.png' },
    { key: 'changan', label: 'Changan', logo: '/static/img/brands/changan.png' },
    { key: 'hyundai', label: 'Hyundai', logo: '/static/img/brands/hyundai.png' },
  ];
  const NC_TABLES = { chery: ['job_nc_chery', 'job_chery_nc'], changan: ['job_nc_changan', 'job_changan_nc'], hyundai: ['job_hyundai_nc'] };
  const PAGE = 30;
  let catalogPromise = null;

  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fold = (value) => String(value || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').trim();
  const selectionKeys = (value) => {
    const normalized = fold(value).replace(/\s+/g, '_').replace(/-+/g, '_').replace(/[()]/g, '').replace(/__+/g, '_');
    return normalized ? new Set([normalized, normalized.replace(/_/g, '')]) : new Set();
  };
  const keysMatch = (rowKeys, wanted) => {
    if (!rowKeys.size || !wanted.size) return true;
    for (const key of rowKeys) if (wanted.has(key)) return true;
    return false;
  };

  async function readJson(response) {
    if (!(response.headers.get('Content-Type') || '').includes('application/json')) {
      throw new Error(response.status === 403 ? 'Sem permissão para consultar o catálogo de peças.' : `Resposta inesperada (HTTP ${response.status}).`);
    }
    const data = await response.json();
    if (!response.ok || data.ok === false) throw new Error(data.error || `Falha (HTTP ${response.status}).`);
    return data;
  }

  function loadCatalog() {
    if (!catalogPromise) {
      catalogPromise = fetch(CATALOG_URL, { headers: { Accept: 'application/json' } })
        .then(readJson)
        .then((data) => data.brands || [])
        .catch((error) => { catalogPromise = null; throw error; });
    }
    return catalogPromise;
  }

  // Mesmo rótulo de versão gravado pelas Reclamações por ID (Changan junta carro + versão).
  function modelLabel(brand, car, version) {
    const carName = String(car || '').trim();
    const versionName = String(version || '').trim();
    if (!versionName) return carName;
    if (brand !== 'changan' || !carName) return versionName;
    if (versionName.toUpperCase().startsWith(`${carName.toUpperCase()} `)) return versionName;
    return `${carName} ${versionName}`.trim();
  }

  function mount(container, options = {}) {
    if (!container) return null;
    const lockBrand = String(options.lockBrand || '').toLowerCase();
    const nacionalOnly = !!options.nacional;
    const state = { step: 'brand', brand: '', car: '', version: '', table: '', parts: [], tables: [], search: '', page: 1, error: '' };
    let catalog = [];

    function crumbs() {
      const items = [
        ['brand', state.brand ? BRANDS.find((b) => b.key === state.brand)?.label : 'Marca'],
        ['car', state.car || 'Carro'],
        ['version', state.version || 'Versão'],
        ['part', 'Peça'],
      ];
      const order = ['brand', 'car', 'version', 'part'];
      const current = order.indexOf(state.step);
      return `<ol class="pp-steps" aria-label="Etapas">${items.map(([key, label], index) => `<li class="${index < current ? 'is-done' : index === current ? 'is-current' : ''}">${index < current ? `<button type="button" data-pp-go="${key}">${esc(label)}</button>` : `<span>${esc(label)}</span>`}</li>`).join('')}</ol>`;
    }

    function header(title, hint) {
      return `${crumbs()}<div class="pp-head"><div><strong>${esc(title)}</strong>${hint ? `<small>${esc(hint)}</small>` : ''}</div><div class="pp-head-actions">${state.step !== 'brand' ? '<button type="button" class="btn btn-ghost btn-xs" data-pp-back><i class="bi bi-arrow-left" aria-hidden="true"></i> Voltar</button>' : ''}<button type="button" class="btn btn-ghost btn-xs" data-pp-cancel>Cancelar</button></div></div>`;
    }

    function brandsInCatalog() {
      const enabled = new Set(catalog.filter((b) => b.enabled && (b.cars || []).some((c) => c.enabled)).map((b) => String(b.key).toLowerCase()));
      return BRANDS.filter((b) => enabled.has(b.key));
    }

    function carsOf(brand) {
      const entry = catalog.find((b) => String(b.key).toLowerCase() === brand);
      return (entry?.cars || []).filter((c) => c.enabled && (c.versions || []).some((v) => v.enabled));
    }

    function render() {
      if (state.error) {
        container.innerHTML = `${header('Seleção de peça')}<div class="pp-empty is-error"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i>${esc(state.error)}<div><button type="button" class="btn btn-xs btn-outline" data-pp-retry>Tentar novamente</button></div></div>`;
        return;
      }
      if (state.step === 'loading') {
        container.innerHTML = `${crumbs()}<div class="pp-empty"><span class="loading loading-spinner loading-sm"></span></div>`;
        return;
      }
      if (state.step === 'brand') {
        const brands = brandsInCatalog();
        const hint = lockBrand ? 'O BQR pertence a esta marca; as demais ficam indisponíveis.' : (nacionalOnly ? 'BQR nacional: escolha a marca do carro; só peças nacionais podem ser selecionadas.' : '');
        container.innerHTML = `${header('Selecione a marca', hint)}<div class="pp-grid">${brands.map((b) => {
          const disabled = lockBrand && b.key !== lockBrand;
          return `<button type="button" class="pp-tile" data-pp-brand="${b.key}" ${disabled ? 'disabled aria-disabled="true" title="O BQR é de outra marca"' : ''}><img src="${b.logo}" alt="" onerror="this.remove()"><span>${esc(b.label)}</span></button>`;
        }).join('') || '<div class="pp-empty">Nenhuma marca disponível no catálogo.</div>'}</div>`;
        return;
      }
      if (state.step === 'car') {
        const cars = carsOf(state.brand);
        container.innerHTML = `${header('Selecione o carro')}<div class="pp-grid">${cars.map((c) => `<button type="button" class="pp-tile" data-pp-car="${esc(c.label)}"><i class="bi bi-car-front" aria-hidden="true"></i><span>${esc(c.label)}</span>${c.status === 'phase_out' ? '<small>Phase out</small>' : ''}</button>`).join('') || '<div class="pp-empty">Nenhum carro ativo para esta marca.</div>'}</div>`;
        return;
      }
      if (state.step === 'version') {
        const car = carsOf(state.brand).find((c) => c.label === state.car);
        const versions = (car?.versions || []).filter((v) => v.enabled);
        container.innerHTML = `${header('Selecione a versão', state.car)}<div class="pp-grid">${versions.map((v) => `<button type="button" class="pp-tile" data-pp-version="${esc(v.versao)}" data-pp-table="${esc(v.table_name)}"><i class="bi bi-layers" aria-hidden="true"></i><span>${esc(v.versao)}</span>${v.status === 'phase_out' ? '<small>Phase out</small>' : ''}</button>`).join('') || '<div class="pp-empty">Nenhuma versão ativa para este carro.</div>'}</div>`;
        return;
      }
      // Peças
      const term = fold(state.search);
      const filtered = state.parts.filter((p) => !term || fold(p.part_number).includes(term) || fold(p.part_name || p.part_name_eng).includes(term));
      const pages = Math.max(1, Math.ceil(filtered.length / PAGE));
      state.page = Math.min(state.page, pages);
      const pageItems = filtered.slice((state.page - 1) * PAGE, state.page * PAGE);
      container.innerHTML = `${header('Selecione a peça', `${state.car} · ${state.version}`)}
        <label class="input input-bordered input-sm pp-search"><i class="bi bi-search" aria-hidden="true"></i><input type="search" class="grow" placeholder="Part number ou nome" value="${esc(state.search)}" data-pp-search aria-label="Buscar peça" autocomplete="off"></label>
        <div class="pp-parts" role="list">${pageItems.map((p, index) => {
          const blocked = nacionalOnly ? !p.isNacional : p.isNacional;
          const reason = nacionalOnly ? 'Peça não nacional: o BQR é NBR' : 'PN nacional geraria outro BQR (NBR)';
          return `<div class="pp-part${blocked ? ' is-blocked' : ''}" role="listitem">
            <div class="min-w-0"><b class="pp-mono">${esc(p.part_number || '—')}</b><span title="${esc(p.part_name || p.part_name_eng)}">${esc(p.part_name || p.part_name_eng || '—')}</span>${p.isNacional ? '<em>Nacional</em>' : ''}${blocked ? `<small>${reason}</small>` : ''}</div>
            <button type="button" class="btn btn-xs ${blocked ? 'btn-disabled' : 'btn-primary'}" data-pp-part="${(state.page - 1) * PAGE + index}" ${blocked ? 'disabled' : ''}>Selecionar</button>
          </div>`;
        }).join('') || '<div class="pp-empty">Nenhuma peça encontrada.</div>'}</div>
        <div class="pp-pager"><span>${filtered.length} peça(s)</span>${pages > 1 ? `<div><button type="button" class="btn btn-ghost btn-xs btn-square" data-pp-page="-1" aria-label="Página anterior" ${state.page <= 1 ? 'disabled' : ''}><i class="bi bi-chevron-left" aria-hidden="true"></i></button><span>${state.page}/${pages}</span><button type="button" class="btn btn-ghost btn-xs btn-square" data-pp-page="1" aria-label="Próxima página" ${state.page >= pages ? 'disabled' : ''}><i class="bi bi-chevron-right" aria-hidden="true"></i></button></div>` : ''}</div>`;
      state.filtered = filtered;
    }

    async function loadParts() {
      state.step = 'loading';
      render();
      const ncTables = NC_TABLES[state.brand] || [];
      const tables = [state.table, ...ncTables].filter(Boolean);
      const carKeys = selectionKeys(state.car);
      const versionKeys = new Set([state.version, modelLabel(state.brand, state.car, state.version)].flatMap((v) => [...selectionKeys(v)]));
      const results = await Promise.allSettled(tables.map((table) => fetch(ROWS_URL(table), { headers: { Accept: 'application/json' } })
        .then(async (response) => {
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          return { table, items: (await response.json()).items || [] };
        })));
      if (!results.length || results[0].status !== 'fulfilled') throw new Error('Falha ao carregar as peças do JOB desta versão.');
      const seen = new Set();
      const items = [];
      const usedTables = [];
      results.forEach((entry) => {
        if (entry.status !== 'fulfilled') return;
        usedTables.push(entry.value.table);
        const isNc = ncTables.includes(entry.value.table);
        entry.value.items.forEach((item) => {
          if (isNc && !(keysMatch(selectionKeys(item.carro || item.modelo || item.titulo_op || ''), carKeys) && keysMatch(selectionKeys(item.versao || ''), versionKeys))) return;
          const pn = String(item.part_number || '').trim().toUpperCase();
          if (!pn || seen.has(pn)) return;
          seen.add(pn);
          items.push(item);
        });
      });
      let nacionais = new Set();
      if (items.length) {
        const response = await fetch(NACIONAIS_URL, {
          method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify({ part_numbers: items.map((item) => item.part_number) }),
        });
        const data = await readJson(response);
        nacionais = new Set((data.nacionais || []).map((pn) => String(pn || '').trim().toUpperCase()));
      }
      state.parts = items.map((item) => ({ ...item, isNacional: nacionais.has(String(item.part_number || '').trim().toUpperCase()) }));
      state.tables = usedTables;
      state.page = 1;
      state.search = '';
      state.step = 'part';
      render();
    }

    async function start() {
      state.error = '';
      state.step = 'loading';
      render();
      try {
        catalog = await loadCatalog();
        state.step = 'brand';
        if (lockBrand && brandsInCatalog().some((b) => b.key === lockBrand)) {
          state.brand = lockBrand;
          state.step = 'car';
        }
      } catch (error) {
        state.error = error.message || 'Catálogo indisponível.';
      }
      render();
    }

    container.addEventListener('click', async (event) => {
      const target = event.target.closest('button');
      if (!target || target.disabled) return;
      try {
        if (target.matches('[data-pp-cancel]')) { options.onCancel?.(); return; }
        if (target.matches('[data-pp-retry]')) { start(); return; }
        if (target.matches('[data-pp-back]')) {
          state.step = { car: 'brand', version: 'car', part: 'version' }[state.step] || 'brand';
          render();
          return;
        }
        if (target.dataset.ppGo) { state.step = target.dataset.ppGo; render(); return; }
        if (target.dataset.ppBrand) { state.brand = target.dataset.ppBrand; state.car = ''; state.version = ''; state.step = 'car'; render(); return; }
        if (target.dataset.ppCar) { state.car = target.dataset.ppCar; state.version = ''; state.step = 'version'; render(); return; }
        if (target.dataset.ppVersion) {
          state.version = target.dataset.ppVersion;
          state.table = target.dataset.ppTable || '';
          await loadParts();
          return;
        }
        if (target.dataset.ppPage) { state.page += Number(target.dataset.ppPage); render(); return; }
        if (target.dataset.ppPart) {
          const part = state.filtered[Number(target.dataset.ppPart)];
          if (!part) return;
          options.onSelect?.({
            marca: state.brand, carro: state.car, versao: state.version,
            modelo: modelLabel(state.brand, state.car, state.version),
            part_number: String(part.part_number || '').trim(),
            part_name: String(part.part_name || part.part_name_eng || '').trim(),
            isNacional: !!part.isNacional, tables: state.tables,
          });
        }
      } catch (error) {
        state.error = error.message || 'Falha ao carregar.';
        render();
      }
    });
    container.addEventListener('input', (event) => {
      if (!event.target.matches('[data-pp-search]')) return;
      state.search = event.target.value;
      state.page = 1;
      const caret = event.target.selectionStart;
      render();
      const input = container.querySelector('[data-pp-search]');
      input?.focus();
      if (input && caret != null) input.setSelectionRange(caret, caret);
    });

    start();
    return { destroy() { container.innerHTML = ''; } };
  }

  window.QappPartPicker = { mount, modelLabel };
})();
