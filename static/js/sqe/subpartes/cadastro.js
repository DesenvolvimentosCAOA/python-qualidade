// Sub-Partes › Cadastro: seleção progressiva (marca → veículo → versão → peça) e cadastro da sub-parte.
document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('subpartes-cadastro-root');
  if (!root) return;

  const urls = {
    modelos: root.dataset.modelosUrl || '',
    versoes: root.dataset.versoesUrl || '',
    pecas: root.dataset.pecasUrl || '',
    save: root.dataset.saveUrl || '',
    subcomponentes: root.dataset.subcomponentesUrl || '',
    catalogo: root.dataset.catalogoUrl || '',
    excluir: root.dataset.deleteUrl || '',
  };
  const isAdmin = root.dataset.admin === '1';
  const brandOptions = JSON.parse(document.getElementById('subpartes-brand-options')?.textContent || '[]');
  const $ = (id) => document.getElementById(id);

  const STAGES = {
    marca: { count: 'Etapa 1 de 5', title: 'Selecione a marca', back: null },
    veiculo: { count: 'Etapa 2 de 5', title: 'Selecione o veículo', back: 'marca' },
    versao: { count: 'Etapa 3 de 5', title: 'Selecione a versão', back: 'veiculo' },
    peca: { count: 'Etapa 4 de 5', title: 'Selecione a peça', back: 'versao' },
    form: { count: 'Etapa 5 de 5', title: 'Dados da sub-parte', back: 'peca' },
    done: { count: 'Concluído', title: 'Cadastro realizado', back: null },
  };
  const STEP_ORDER = ['marca', 'veiculo', 'versao', 'peca'];
  // Arquivos em static/img/cars; chave = modelo do catálogo JOB em minúsculas.
  const CAR_IMAGES = {
    tiggo5: 'tiggo5.png', tiggo7: 'tiggo7.png', tiggo7phev: 'tiggo7phev.png', tiggo8: 'tiggo8.png',
    tiggo8phev: 'tiggo8phev.png', s202: 'S202.png', c928: 'C928.png', c655: 'C655.png', hr: 'HR.png',
    tucson: 'tucson.png', m1d: 'm1d.png',
  };

  const state = {
    stage: 'marca',
    marca: null, modelo: null, versao: null, peca: null,
    pecaPage: { limit: 25, offset: 0, total: 0, query: '' },
    existing: [], nextSubNumber: '',
    cache: new Map(),
    saving: false,
  };

  const els = {
    back: $('sp-back'), stageCount: $('sp-stage-count'), stageTitle: $('sp-stage-title'),
    filterWrap: $('sp-filter-wrap'), filter: $('sp-filter'), restart: $('sp-restart'),
    marcaGrid: $('sp-marca-grid'), marcaEmpty: $('sp-marca-empty'),
    veiculoGrid: $('sp-veiculo-grid'), versaoGrid: $('sp-versao-grid'),
    pecaSearch: $('sp-peca-search'), pecaBody: $('sp-peca-tbody'), pecaInfo: $('sp-peca-page-info'),
    pecaPrev: $('sp-peca-prev'), pecaNext: $('sp-peca-next'),
    form: $('sp-screen-form'), formThumb: $('sp-form-thumb'), formPath: $('sp-form-path'),
    formPn: $('sp-form-pn'), formName: $('sp-form-name'), subName: $('sp-sub-name'),
    subNumberPreview: $('sp-sub-number-preview'), duplicate: $('sp-duplicate-warning'),
    foto: $('sp-foto'), dropzone: $('sp-dropzone'), fotoPreview: $('sp-foto-preview-wrap'),
    fotoName: $('sp-foto-name'), fotoClear: $('sp-foto-clear'), saveBtn: $('sp-save-btn'),
    formCancel: $('sp-form-cancel'),
    existingBox: $('sp-existing'), existingCount: $('sp-existing-count'), existingState: $('sp-existing-state'),
    existingList: $('sp-existing-list'), existingMore: $('sp-existing-more'),
    doneName: $('sp-done-name'), doneNumber: $('sp-done-number'), doneCopy: $('sp-done-copy'),
    doneAgain: $('sp-done-again'), doneOther: $('sp-done-other'), doneCatalog: $('sp-done-catalog'),
  };

  // ---------- utilidades ----------
  const toast = (kind, message) => { if (typeof window.showToast === 'function') window.showToast(kind, message); };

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

  // Imagem com fallback em bloco de texto (sem ícone sobreposto).
  function photo(src, alt, className, fallbackText = 'Sem foto') {
    const fallback = h('span', { class: `${className} sp-thumb-fallback`, text: fallbackText });
    if (!src) return fallback;
    const img = h('img', { src, alt: alt || '', class: className, loading: 'lazy' });
    img.addEventListener('error', () => img.replaceWith(fallback), { once: true });
    return img;
  }

  function stateBox(kind, message, retry) {
    const tone = kind === 'error' ? 'border-error/40 bg-error/5 text-error' : 'border-base-300 text-base-content/60';
    const box = h('div', { class: `col-span-full rounded-lg border border-dashed p-8 text-center text-sm ${tone}` }, [
      kind === 'loading' ? h('span', { class: 'loading loading-spinner loading-sm mr-2 align-middle' }) : null,
      message,
    ]);
    if (retry) box.append(h('div', { class: 'mt-3' }, h('button', { type: 'button', class: 'btn btn-sm btn-outline', text: 'Tentar novamente', onclick: retry })));
    return box;
  }

  async function fetchJson(url, options = {}) {
    const response = await fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json' }, ...options });
    if (!(response.headers.get('content-type') || '').includes('application/json')) {
      throw new Error(response.redirected || response.status === 401
        ? 'Sessão expirada. Recarregue a página e entre novamente.'
        : response.status === 403 ? 'Você não tem permissão para esta ação.' : `Resposta inesperada do servidor (${response.status}).`);
    }
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || `Falha na requisição (${response.status}).`);
    return data;
  }

  async function cached(key, loader) {
    if (!state.cache.has(key)) state.cache.set(key, loader().catch((error) => { state.cache.delete(key); throw error; }));
    return state.cache.get(key);
  }

  function withParams(base, params) {
    const url = new URL(base, window.location.origin);
    Object.entries(params).forEach(([key, value]) => { if (value !== '' && value !== null && value !== undefined) url.searchParams.set(key, value); });
    return url.toString();
  }

  // Mesma normalização do backend (_safe_token) para prever o Sub Number.
  const safeToken = (value) => String(value || '').replace(/\s+/g, '').replace(/[^A-Za-z0-9._-]+/g, '-').replace(/^[-._]+|[-._]+$/g, '').toUpperCase();
  const normName = (value) => String(value || '').trim().replace(/\s+/g, ' ').toLocaleLowerCase('pt-BR');
  const pieceImage = (raw) => {
    const value = String(raw || '').trim();
    if (!value) return '';
    return /^https?:\/\//i.test(value) || value.startsWith('/') ? value : `/${value}`;
  };

  // ---------- navegação ----------
  function goTo(stage) {
    state.stage = stage;
    document.querySelectorAll('[data-screen]').forEach((node) => node.classList.toggle('hidden', node.id !== `sp-screen-${stage}`));
    const meta = STAGES[stage];
    els.stageCount.textContent = meta.count;
    els.stageTitle.textContent = meta.title;
    els.back.classList.toggle('hidden', !meta.back);
    els.filter.value = '';
    els.filterWrap.classList.add('hidden');
    els.filterWrap.classList.remove('flex');
    els.existingBox.classList.toggle('hidden', !(state.peca && (stage === 'form' || stage === 'done')));
    renderSteps();
    if (stage === 'peca') window.setTimeout(() => els.pecaSearch?.focus(), 50);
    if (stage === 'form') window.setTimeout(() => els.subName?.focus(), 50);
  }

  function stepValue(key) {
    if (key === 'marca') return state.marca?.label;
    if (key === 'veiculo') return state.modelo?.label;
    if (key === 'versao') return state.versao?.label;
    if (key === 'peca') return state.peca ? `${state.peca.part_number} · ${state.peca.part_name || 'Sem nome'}` : '';
    return '';
  }

  function renderSteps() {
    const stageIndex = STEP_ORDER.indexOf(state.stage === 'form' || state.stage === 'done' ? 'peca' : state.stage);
    const finished = state.stage === 'form' || state.stage === 'done';
    STEP_ORDER.forEach((key, index) => {
      const item = document.querySelector(`.sp-step[data-step="${key}"]`);
      if (!item) return;
      const value = stepValue(key);
      const done = Boolean(value) && (index < stageIndex || finished);
      item.dataset.state = done ? 'done' : (index === stageIndex ? 'current' : 'pending');
      item.querySelector('[data-step-value]').textContent = value || (index === stageIndex ? 'Selecionando...' : 'Não selecionado');
      item.querySelector('[data-step-value]').title = value || '';
      item.querySelector('[data-step-edit]')?.classList.toggle('hidden', !done);
    });
    els.restart.classList.toggle('hidden', !state.marca);
  }

  function enableFilter(gridEl, threshold = 7) {
    const count = gridEl.querySelectorAll('[data-filter-text]').length;
    const show = count >= threshold;
    els.filterWrap.classList.toggle('hidden', !show);
    els.filterWrap.classList.toggle('flex', show);
    els.filter.placeholder = state.stage === 'versao' ? 'Filtrar versões' : 'Filtrar veículos';
  }

  function applyFilter() {
    const grid = state.stage === 'versao' ? els.versaoGrid : els.veiculoGrid;
    const term = normName(els.filter.value);
    grid.querySelectorAll('[data-filter-text]').forEach((node) => {
      node.classList.toggle('hidden', Boolean(term) && !node.dataset.filterText.includes(term));
    });
  }

  // ---------- 1. marca ----------
  // Selo de status do catálogo JOB no fluxo do texto (o helper global o posiciona sobre o canto do botão).
  function statusBadge(status) {
    const badge = window.QAPPJobStatus?.createBadge?.(status || 'producao');
    if (!badge) return null;
    badge.classList.remove('absolute', 'right-2', 'top-2', 'z-10');
    badge.classList.add('mt-1');
    return badge;
  }

  function tile({ label, media, status, onSelect }) {
    return h('button', { type: 'button', class: 'sp-tile', 'data-filter-text': normName(label), onclick: onSelect }, [
      media ? h('span', { class: 'sp-tile-media' }, media) : null,
      h('span', { class: 'flex min-w-0 flex-col items-start' }, [
        h('strong', { class: 'sp-clamp-2 text-base leading-tight', title: label, text: label }),
        statusBadge(status),
      ]),
    ]);
  }

  function tileMedia(src, label) {
    const initial = h('span', { class: 'sp-tile-initial', text: String(label || '?').trim().slice(0, 2).toUpperCase() });
    if (!src) return initial;
    const img = h('img', { src, alt: '' });
    img.addEventListener('error', () => img.replaceWith(initial), { once: true });
    return img;
  }

  function renderBrands() {
    els.marcaGrid.replaceChildren(...brandOptions.map((brand) => {
      const key = String(brand.key || '').toLowerCase();
      const label = String(brand.label || key);
      return tile({
        label, status: brand.status, media: tileMedia(`/static/img/brands/${key}.png`, label),
        onSelect: () => selectBrand({ key, label }),
      });
    }));
    els.marcaEmpty.classList.toggle('hidden', brandOptions.length > 0);
  }

  function selectBrand(brand) {
    if (state.marca?.key !== brand.key) Object.assign(state, { modelo: null, versao: null, peca: null });
    state.marca = brand;
    goTo('veiculo');
    loadVehicles();
  }

  // ---------- 2. veículo ----------
  async function loadVehicles() {
    els.veiculoGrid.replaceChildren(stateBox('loading', 'Carregando veículos...'));
    try {
      const data = await cached(`modelos:${state.marca.key}`, () => fetchJson(withParams(urls.modelos, { marca: state.marca.key })));
      const items = Array.isArray(data.items) ? data.items : [];
      if (!items.length) {
        els.veiculoGrid.replaceChildren(stateBox('empty', 'Nenhum veículo encontrado para esta marca.'));
        return;
      }
      els.veiculoGrid.replaceChildren(...items.map((item) => {
        const key = String(item.key || '');
        const label = String(item.label || key);
        const image = CAR_IMAGES[key.toLowerCase()];
        return tile({
          label, status: item.status, media: tileMedia(image ? `/static/img/cars/${image}` : '', label),
          onSelect: () => selectVehicle({ key, label }),
        });
      }));
      enableFilter(els.veiculoGrid);
    } catch (error) {
      els.veiculoGrid.replaceChildren(stateBox('error', error.message || 'Erro ao carregar veículos.', loadVehicles));
    }
  }

  function selectVehicle(vehicle) {
    if (state.modelo?.key !== vehicle.key) Object.assign(state, { versao: null, peca: null });
    state.modelo = vehicle;
    goTo('versao');
    loadVersions();
  }

  // ---------- 3. versão ----------
  async function loadVersions() {
    els.versaoGrid.replaceChildren(stateBox('loading', 'Carregando versões...'));
    try {
      const params = { marca: state.marca.key, modelo: state.modelo.key };
      const data = await cached(`versoes:${params.marca}:${params.modelo}`, () => fetchJson(withParams(urls.versoes, params)));
      const items = Array.isArray(data.items) ? data.items : [];
      if (!items.length) {
        els.versaoGrid.replaceChildren(stateBox('empty', 'Nenhuma versão encontrada para este veículo.'));
        return;
      }
      els.versaoGrid.replaceChildren(...items.map((item) => {
        const key = String(item.key || '');
        const label = String(item.label || key);
        const button = tile({ label, status: item.status, onSelect: () => selectVersion({ key, label }) });
        button.classList.add('min-h-[3.75rem]', 'py-3');
        return button;
      }));
      enableFilter(els.versaoGrid);
    } catch (error) {
      els.versaoGrid.replaceChildren(stateBox('error', error.message || 'Erro ao carregar versões.', loadVersions));
    }
  }

  function selectVersion(version) {
    if (state.versao?.key !== version.key) state.peca = null;
    state.versao = version;
    state.pecaPage.offset = 0;
    state.pecaPage.query = '';
    els.pecaSearch.value = '';
    goTo('peca');
    loadPieces();
  }

  // ---------- 4. peça ----------
  function pieceRowsMessage(kind, message, retry) {
    const cell = h('td', { colspan: '4' }, stateBox(kind, message, retry));
    return h('tr', {}, cell);
  }

  async function loadPieces() {
    const page = state.pecaPage;
    els.pecaBody.replaceChildren(pieceRowsMessage('loading', 'Carregando peças...'));
    els.pecaPrev.disabled = true;
    els.pecaNext.disabled = true;
    try {
      const data = await fetchJson(withParams(urls.pecas, {
        marca: state.marca.key, modelo: state.modelo.key, versao: state.versao.key,
        limit: page.limit, offset: page.offset, q: page.query,
      }));
      const items = Array.isArray(data.items) ? data.items : [];
      page.total = Number(data.total || 0);
      page.offset = Number(data.offset || 0);
      if (!items.length) {
        els.pecaBody.replaceChildren(pieceRowsMessage('empty', page.query ? 'Nenhuma peça corresponde à busca.' : 'Nenhuma peça cadastrada nesta versão.'));
      } else {
        els.pecaBody.replaceChildren(...items.map(pieceRow));
      }
      const from = page.total ? page.offset + 1 : 0;
      const to = Math.min(page.offset + page.limit, page.total);
      els.pecaInfo.textContent = page.total ? `${from}–${to} de ${page.total.toLocaleString('pt-BR')} peças` : '0 peças';
      els.pecaPrev.disabled = page.offset <= 0;
      els.pecaNext.disabled = page.offset + page.limit >= page.total;
    } catch (error) {
      els.pecaBody.replaceChildren(pieceRowsMessage('error', error.message || 'Erro ao carregar peças.', loadPieces));
      els.pecaInfo.textContent = '—';
    }
  }

  function pieceRow(item) {
    const pn = String(item.part_number || '');
    const name = String(item.part_name || '');
    const select = () => selectPiece(item);
    const row = h('tr', {
      class: 'sp-row', tabindex: '0', 'aria-label': `Selecionar ${pn}`,
      onclick: select,
      onkeydown: (event) => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); select(); } },
    }, [
      h('td', {}, photo(pieceImage(item.imagem_url), name || pn, 'sp-thumb')),
      h('td', { class: 'sp-mono whitespace-nowrap font-bold', text: pn }),
      h('td', {}, h('span', { class: 'sp-clamp-2', title: name, text: name || 'Sem nome' })),
      h('td', { class: 'text-right' }, h('button', { type: 'button', class: 'btn btn-primary btn-xs', text: 'Selecionar', tabindex: '-1' })),
    ]);
    return row;
  }

  function selectPiece(item) {
    state.peca = item;
    fillForm();
    goTo('form');
    loadExisting();
  }

  // ---------- 5. formulário ----------
  function fillForm() {
    const piece = state.peca || {};
    els.formPath.textContent = [state.marca?.label, state.modelo?.label, state.versao?.label].filter(Boolean).join(' › ');
    els.formPn.textContent = piece.part_number || '—';
    els.formName.textContent = piece.part_name || 'Sem nome';
    els.formThumb.replaceChildren(photo(pieceImage(piece.imagem_url), piece.part_name, 'sp-thumb h-16 w-16'));
    els.subName.value = '';
    els.duplicate.classList.add('hidden');
    clearPhoto();
    els.subNumberPreview.textContent = 'Calculando...';
  }

  async function loadExisting() {
    const base = safeToken(state.peca?.part_number);
    els.existingBox.classList.remove('hidden');
    els.existingState.textContent = 'Carregando...';
    els.existingList.replaceChildren();
    els.existingMore.classList.add('hidden');
    els.existingCount.textContent = '…';
    try {
      // q = base traz também Sub Numbers da mesma sequência gravados em outra peça (regra do backend).
      const data = await fetchJson(withParams(urls.subcomponentes, { q: base, limit: 1000 }));
      const items = Array.isArray(data.items) ? data.items : [];
      const pattern = new RegExp(`^${base.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}-(\\d+)$`, 'i');
      const maxSeq = items.reduce((max, item) => {
        const match = String(item.sub_number || '').match(pattern);
        return match ? Math.max(max, Number(match[1])) : max;
      }, 0);
      state.nextSubNumber = `${base}-${maxSeq + 1}`;
      state.existing = items.filter((item) => safeToken(item.part_number) === base);
      renderExisting(base);
    } catch (error) {
      state.existing = [];
      state.nextSubNumber = '';
      els.existingState.textContent = error.message || 'Não foi possível carregar as sub-partes desta peça.';
      els.existingCount.textContent = '—';
    }
    els.subNumberPreview.textContent = state.nextSubNumber || 'Definido ao salvar';
    checkDuplicate();
  }

  function renderExisting(base) {
    const items = state.existing;
    els.existingCount.textContent = String(items.length);
    els.existingState.textContent = items.length ? '' : 'Nenhuma sub-parte cadastrada para esta peça ainda.';
    els.existingList.replaceChildren(...items.slice(0, 8).map((item) => h('li', { class: 'flex items-center gap-2 rounded-md p-1 hover:bg-base-200/60' }, [
      photo(item.foto_url, item.sub_name, 'sp-thumb h-9 w-9'),
      h('span', { class: 'min-w-0 flex-1' }, [
        h('span', { class: 'block truncate text-sm font-semibold', title: item.sub_name, text: item.sub_name || '—' }),
        h('span', { class: 'sp-mono block truncate text-xs text-base-content/60', text: item.sub_number || '—' }),
      ]),
      Number(item.qtd_estoque) > 0 ? h('span', { class: 'sp-chip', title: 'Saldo em estoque', text: `${item.qtd_estoque} un.` }) : null,
      isAdmin ? h('button', {
        type: 'button', class: 'btn btn-ghost btn-xs btn-square text-error', title: 'Excluir do cadastro',
        'aria-label': `Excluir ${item.sub_number} do cadastro`, onclick: () => removeExisting(item),
      }, h('i', { class: 'bi bi-trash3', 'aria-hidden': 'true' })) : null,
    ])));
    const showMore = items.length > 8;
    els.existingMore.classList.toggle('hidden', !showMore);
    if (showMore) {
      els.existingMore.textContent = `Ver todas as ${items.length} no catálogo`;
      els.existingMore.href = withParams(urls.catalogo, { q: base });
    }
  }

  // Exclusão pelo administrador (backend confere perfil, saldo e pedidos em aberto).
  async function removeExisting(item) {
    if (Number(item.qtd_estoque) > 0) {
      toast('warning', `${item.sub_number} tem ${item.qtd_estoque} un. em estoque. Registre a saída antes de excluir.`);
      return;
    }
    const confirmed = typeof window.confirmDialog === 'function'
      && await window.confirmDialog(`Excluir ${item.sub_number} (${item.sub_name || 'sem nome'}) do cadastro? O histórico de movimentações é mantido e a foto é arquivada.`);
    if (!confirmed) return;
    try {
      const data = await fetchJson(urls.excluir.replace(/\/0\/excluir$/, `/${item.row_id}/excluir`), {
        method: 'POST',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ sub_number: item.sub_number }),
      });
      toast('success', data.message || 'Sub-parte excluída.');
      loadExisting();
    } catch (error) {
      toast('error', error.message || 'Não foi possível excluir.');
    }
  }

  function isDuplicateName() {
    const name = normName(els.subName.value);
    return Boolean(name) && state.existing.some((item) => normName(item.sub_name) === name);
  }

  function checkDuplicate() {
    els.duplicate.classList.toggle('hidden', !isDuplicateName());
  }

  function setPhoto(file) {
    if (!file) return clearPhoto();
    if (!String(file.type || '').startsWith('image/')) {
      toast('warning', 'Selecione um arquivo de imagem (JPG, PNG ou WEBP).');
      return clearPhoto();
    }
    const preview = h('img', { id: 'sp-foto-preview-wrap', class: 'sp-dropzone-preview', alt: 'Pré-visualização da foto', src: URL.createObjectURL(file) });
    $('sp-foto-preview-wrap').replaceWith(preview);
    els.fotoName.textContent = file.name;
    els.fotoClear.classList.remove('hidden');
  }

  function clearPhoto() {
    els.foto.value = '';
    const current = $('sp-foto-preview-wrap');
    if (current?.tagName === 'IMG') URL.revokeObjectURL(current.src);
    current?.replaceWith(h('span', { id: 'sp-foto-preview-wrap', class: 'sp-thumb sp-thumb-fallback sp-dropzone-preview', text: 'Sem foto' }));
    els.fotoName.textContent = 'Selecione ou arraste uma imagem';
    els.fotoClear.classList.add('hidden');
  }

  function setSaving(saving) {
    state.saving = saving;
    els.saveBtn.disabled = saving;
    els.saveBtn.innerHTML = saving
      ? '<span class="loading loading-spinner loading-sm"></span>Salvando...'
      : '<i class="bi bi-check2-circle" aria-hidden="true"></i>Salvar sub-parte';
  }

  async function save(event) {
    event.preventDefault();
    if (state.saving || !state.peca) return;
    const subName = els.subName.value.trim();
    if (!subName) {
      els.subName.classList.add('input-error');
      els.subName.focus();
      toast('warning', 'Informe o nome da sub-parte.');
      return;
    }
    if (isDuplicateName()) {
      const confirmed = typeof window.confirmDialog === 'function'
        ? await window.confirmDialog(`Já existe a sub-parte "${subName}" para ${state.peca.part_number}. Cadastrar outra com o mesmo nome?`)
        : false;
      if (!confirmed) return;
    }
    const formData = new FormData();
    formData.set('marca', state.marca.key);
    formData.set('modelo', state.modelo.key);
    formData.set('versao', state.versao.key);
    formData.set('part_number', String(state.peca.part_number || ''));
    formData.set('part_name', String(state.peca.part_name || ''));
    formData.set('sub_name', subName);
    const file = els.foto.files?.[0];
    if (file) formData.set('foto', file, file.name);

    setSaving(true);
    try {
      const data = await fetchJson(urls.save, { method: 'POST', body: formData });
      toast('success', data.message || 'Sub-parte cadastrada com sucesso.');
      els.doneName.textContent = `${subName} · ${state.peca.part_number}`;
      els.doneNumber.textContent = data.sub_number || '—';
      els.doneCatalog.href = withParams(urls.catalogo, { q: data.sub_number || state.peca.part_number });
      goTo('done');
      loadExisting();
    } catch (error) {
      toast('error', error.message || 'Erro ao salvar a sub-parte.');
    } finally {
      setSaving(false);
    }
  }

  function restart() {
    Object.assign(state, { marca: null, modelo: null, versao: null, peca: null, existing: [] });
    goTo('marca');
  }

  // ---------- eventos ----------
  els.back.addEventListener('click', () => {
    const target = STAGES[state.stage]?.back;
    if (target) goTo(target);
  });
  els.restart.addEventListener('click', restart);
  els.filter.addEventListener('input', applyFilter);
  document.querySelectorAll('[data-step-edit]').forEach((button) => {
    button.addEventListener('click', () => {
      const key = button.dataset.stepEdit;
      if (key === 'peca') goTo('peca');
      else goTo(key);
      if (key === 'veiculo') loadVehicles();
      if (key === 'versao') loadVersions();
      if (key === 'peca' && !els.pecaBody.children.length) loadPieces();
    });
  });

  let searchTimer = null;
  els.pecaSearch.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      state.pecaPage.query = els.pecaSearch.value.trim();
      state.pecaPage.offset = 0;
      loadPieces();
    }, 300);
  });
  els.pecaPrev.addEventListener('click', () => {
    state.pecaPage.offset = Math.max(0, state.pecaPage.offset - state.pecaPage.limit);
    loadPieces();
  });
  els.pecaNext.addEventListener('click', () => {
    if (state.pecaPage.offset + state.pecaPage.limit >= state.pecaPage.total) return;
    state.pecaPage.offset += state.pecaPage.limit;
    loadPieces();
  });

  els.form.addEventListener('submit', save);
  els.subName.addEventListener('input', () => { els.subName.classList.remove('input-error'); checkDuplicate(); });
  els.formCancel.addEventListener('click', () => goTo('peca'));
  els.foto.addEventListener('change', () => setPhoto(els.foto.files?.[0]));
  els.fotoClear.addEventListener('click', (event) => { event.preventDefault(); event.stopPropagation(); clearPhoto(); });
  ['dragenter', 'dragover'].forEach((name) => els.dropzone.addEventListener(name, (event) => {
    event.preventDefault();
    els.dropzone.classList.add('is-dragover');
  }));
  ['dragleave', 'drop'].forEach((name) => els.dropzone.addEventListener(name, () => els.dropzone.classList.remove('is-dragover')));
  els.dropzone.addEventListener('drop', (event) => {
    event.preventDefault();
    const file = event.dataTransfer?.files?.[0];
    if (!file) return;
    const transfer = new DataTransfer();
    transfer.items.add(file);
    els.foto.files = transfer.files;
    setPhoto(file);
  });

  els.doneAgain.addEventListener('click', () => { fillForm(); goTo('form'); loadExisting(); });
  els.doneOther.addEventListener('click', () => goTo('peca'));
  els.doneCopy.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(els.doneNumber.textContent.trim());
      toast('success', 'Sub Number copiado.');
    } catch (_error) {
      toast('warning', 'Não foi possível copiar. Selecione o texto manualmente.');
    }
  });

  renderBrands();
  goTo('marca');
});
