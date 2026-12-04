(() => {
  const SELECT_MODE = {
    retrabalho: 'REP',
    inspecao: 'INSP',
  };

  const BRAND_IMG_MAP = {
    chery: '/static/img/brands/chery.png',
    changan: '/static/img/brands/changan.png',
    hyundai: '/static/img/brands/hyundai.png',
  };

  const state = {
    // Lista ativa de atividades (bd_cadastro_retr_insp) — mesma usada na tela de cadastro
    atividades: [],
    takttimeMap: {},
    masterImgMap: {},
    loaded: false,
    currentMode: null,
    selectedPredio: null,
    selectedBrand: null,
    selected: null,
    isSubmitting: false,
  };

  const PREDIO_OPTIONS = [
    'BODY SHOP',
    'PAINT SHOP',
    'TRIM SHOP',
    'F. ASSEMBLY',
    'SMALL PARTS',
    'FAI',
    'PDI',
    'WH01',
    'WH180',
    'PRÉDIO 11',
    'DOOWON',
    'RG LOG',
  ];

  document.addEventListener('DOMContentLoaded', () => {
    const retrabalho = document.getElementById('btn-retrabalho');
    const inspecao = document.getElementById('btn-inspecao');
    const predioBack = document.getElementById('predio-back');
    const predioGrid = document.getElementById('predio-section');
    const brandBack = document.getElementById('brand-back');
    const back = document.getElementById('cards-back');
    const search = document.getElementById('cards-search');
    const modeloSel = document.getElementById('cards-modelo');
    const form = document.getElementById('lancamento-form');
    const cancel = document.getElementById('form-cancel');
    const formBack = document.getElementById('form-back');
    const assetViewerModal = document.getElementById('asset-viewer-modal');
    const assetViewerBody = document.getElementById('asset-viewer-body');
    enforceUppercase(['input-lote', 'input-case']);
    initLoteInfoCards();
    populatePredioSelect();
    if (retrabalho) retrabalho.addEventListener('click', () => handleMode('retrabalho'));
    if (inspecao) inspecao.addEventListener('click', () => handleMode('inspecao'));
    if (predioBack) predioBack.addEventListener('click', () => {
      state.selectedPredio = null;
      setCardsPredio(null);
      setCardsBrand(null);
       resetPredioButtons();
      hideForm();
      showCards(false);
      showList(false);
      showBrand(false);
      showPredio(false);
      setActive(null);
      showHero(true);
    });
    if (predioGrid) predioGrid.addEventListener('click', (ev) => {
      const btn = ev.target.closest('[data-predio]');
      if (!btn) return;
      state.selectedPredio = btn.dataset.predio;
      setCardsPredio(state.selectedPredio);
      // highlight selection
      predioGrid.querySelectorAll('[data-predio]').forEach((el) => {
        const active = el.dataset.predio === state.selectedPredio;
        el.classList.toggle('btn-primary', active);
        el.classList.toggle('btn-outline', !active);
      });
      showPredio(false);
      showBrand(true);
      showCards(false);
      showList(false);
      hideForm();
      setCardsBrand(null);
      setBrandLoading(true);
      ensureData(true)
        .then(renderBrands)
        .catch((err) => console.error(err))
        .finally(() => setBrandLoading(false));
    });
    if (brandBack) brandBack.addEventListener('click', () => {
      state.selectedBrand = null;
      setCardsBrand(null);
      hideForm();
      showCards(false);
      showList(false);
      showBrand(false);
      showPredio(true);
    });
    if (back) back.addEventListener('click', () => {
      hideForm();
      showCards(false);
      showList(false);
      showBrand(true);
    });
    if (search) search.addEventListener('input', () => {
      renderCards();
    });
    if (modeloSel) modeloSel.addEventListener('change', () => {
      state.selectedModelo = modeloSel.value || '';
      renderCards();
    });
    if (cancel) cancel.addEventListener('click', () => {
      hideForm();
      showList(true);
    });
    if (formBack) formBack.addEventListener('click', () => {
      hideForm();
      showList(true);
    });
    if (form) form.addEventListener('submit', handleSubmit);
    if (assetViewerModal && assetViewerBody) {
      assetViewerModal.addEventListener('close', () => {
        assetViewerBody.innerHTML = '';
      });
    }
  });

  function populatePredioSelect() {
    const sel = document.getElementById('input-predio');
    if (!sel) return;
    sel.readOnly = true;
    sel.setAttribute('aria-readonly', 'true');
    sel.classList.add('bg-base-200');
  }

  async function handleMode(mode) {
    if (!SELECT_MODE[mode]) return;
    state.currentMode = mode;
    state.selectedPredio = null;
    state.selectedBrand = null;
    state.loaded = false;
    const search = document.getElementById('cards-search');
    if (search) search.value = '';
    setActive(mode);
    setCardsPredio(null);
    setCardsBrand(null);
    resetPredioButtons();
    showHero(false);
    hideForm();
    showCards(false);
    showList(false);
    showBrand(false);
    showPredio(true);
  }

  async function ensureData(force = false) {
    if (state.loaded && !force) return;
    // Atividades (bd_cadastro_retr_insp)
    const [actsRes, takttimeRes, masterRes] = await Promise.all([
      fetch('/sqe/registros/cadastro/atividades'),
      fetch('/sqe/registros/cadastro/takttime'),
      fetch('/sqe/registros/cadastro/job_master'),
    ]);
    if (!actsRes.ok) throw new Error('Falha ao carregar atividades');
    const actsJson = await actsRes.json();
    state.atividades = actsJson.atividades || [];

    if (takttimeRes.ok) {
      const ttJson = await takttimeRes.json();
      state.takttimeMap = buildTakttimeMap(ttJson.items || []);
    }
    if (masterRes.ok) {
      const masterJson = await masterRes.json();
      state.masterImgMap = buildMasterImgMap(masterJson.items || []);
    }
    state.loaded = true;
  }

  function renderBrands() {
    const grid = document.getElementById('brand-grid');
    const empty = document.getElementById('brand-empty');
    if (!grid || !empty) return;
    grid.innerHTML = '';
    const mode = state.currentMode;
    if (!mode || !SELECT_MODE[mode]) return;

    const brandMap = {};
    state.atividades
      .filter((a) => matchesMode(a, mode))
      .filter((a) => matchesPredio(a))
      .forEach((a) => {
        const raw = (a.marca || '').trim();
        if (!raw) return;
        const key = raw.toLowerCase();
        if (!brandMap[key]) brandMap[key] = { label: raw, count: 0 };
        brandMap[key].count += 1;
      });

    const brands = Object.values(brandMap).sort((a, b) => a.label.localeCompare(b.label, 'pt', { sensitivity: 'base' }));
    empty.classList.toggle('hidden', !!brands.length);

    brands.forEach((b) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'card border border-base-300 bg-base-100 text-left transition hover:border-primary hover:bg-primary/5';

      const body = document.createElement('div');
      body.className = 'card-body flex flex-row items-center justify-between gap-3';

      const left = document.createElement('div');
      left.className = 'flex items-center gap-3';

      const avatar = document.createElement('div');
      avatar.className = 'w-12 h-12 rounded bg-base-200 flex items-center justify-center overflow-hidden';
      const brandImg = getBrandImage(b.label);
      if (brandImg) {
        const img = document.createElement('img');
        img.src = brandImg;
        img.alt = b.label;
        img.className = 'w-12 h-12 object-contain';
        img.onerror = () => { avatar.classList.add('hidden'); };
        avatar.appendChild(img);
      } else {
        const initial = document.createElement('span');
        initial.className = 'text-lg font-semibold text-base-content/70';
        initial.textContent = b.label?.[0] || '-';
        avatar.appendChild(initial);
      }

      const title = document.createElement('div');
      title.className = 'space-y-1';
      const name = document.createElement('div');
      name.className = 'text-lg font-semibold';
      name.textContent = b.label;
      const count = document.createElement('div');
      count.className = 'text-sm text-base-content/70';
      count.textContent = `${b.count} ID${b.count === 1 ? '' : 's'} disponíveis`;
      title.append(name, count);

      left.append(avatar, title);

      const arrow = document.createElement('span');
      arrow.className = 'material-icons text-base-content/70';
      arrow.textContent = 'chevron_right';

      body.append(left, arrow);
      btn.appendChild(body);
      btn.addEventListener('click', () => selectBrand(b.label));
      grid.appendChild(btn);
    });
  }

  function selectBrand(label) {
    if (!label) return;
    if (!state.selectedPredio) {
      toast('Selecione um prédio antes de avançar.', 'yellow');
      return;
    }
    state.selectedBrand = label;
    const search = document.getElementById('cards-search');
    if (search) search.value = '';
    setCardsBrand(label);
    showBrand(false);
    showCards(true);
    renderCards();
    showList(true);
    populateModeloOptions();
  }

  function renderCards() {
    const grid = document.getElementById('cards-grid');
    const empty = document.getElementById('cards-empty');
    const hint = document.getElementById('cards-hint');
    if (!grid || !empty || !hint) return;

    const mode = state.currentMode;
    if (!mode || !SELECT_MODE[mode]) return;

    grid.innerHTML = '';
    const query = (document.getElementById('cards-search')?.value || '').trim().toLowerCase();
    const modelo = (document.getElementById('cards-modelo')?.value || '').trim().toLowerCase();
    const filtered = state.atividades
      .filter((a) => matchesMode(a, mode))
      .filter((a) => matchesPredio(a))
      .filter((a) => matchesBrand(a))
      .filter((a) => matchesModelo(a, modelo))
      .filter((a) => matchesQuery(a, query));
    empty.classList.toggle('hidden', !!filtered.length);
    const baseHint = mode === 'inspecao'
      ? 'IDs ativos de Inspeção (INSP).'
      : 'IDs ativos de Retrabalho (REP).';
    const hintPredio = state.selectedPredio ? ` Prédio: ${state.selectedPredio}.` : '';
    const hintModelo = modelo ? ` Modelo: ${modelo}.` : '';
    hint.textContent = state.selectedBrand
      ? `${baseHint} Marca: ${state.selectedBrand}.${hintPredio}${hintModelo}`
      : `${baseHint}${hintPredio}${hintModelo}`;

    filtered.forEach((a) => {
      const card = document.createElement('div');
      card.className = 'card overflow-hidden border border-base-300 bg-base-100 transition hover:border-primary';

      const fig = document.createElement('figure');
      fig.className = 'bg-base-200/70 flex min-h-32 items-center justify-center';
      if (hasOperationalAsset(a)) {
        fig.appendChild(renderOperationalAssetButtons(a));
      } else {
        const img = document.createElement('img');
        img.className = 'h-32 w-full object-contain p-3';
        img.loading = 'lazy';
        img.alt = a.part_name || '';
        img.src = state.masterImgMap[a.part_number] || PLACEHOLDER_IMG;
        img.onerror = () => { img.onerror = null; img.src = PLACEHOLDER_IMG; };
        fig.appendChild(img);
      }

      const body = document.createElement('div');
      body.className = 'card-body gap-3 p-4';

      const top = document.createElement('div');
      top.className = 'flex items-center justify-between gap-2';
      const badgeId = document.createElement('span');
      badgeId.className = 'font-mono text-sm font-bold text-primary';
      badgeId.textContent = a.display_id || 'ID';
      const badgeCode = document.createElement('span');
      badgeCode.className = 'badge badge-ghost badge-sm font-mono';
      badgeCode.title = 'Código da atividade';
      badgeCode.textContent = a.code || '-';
      top.appendChild(badgeId);
      top.appendChild(badgeCode);

      const textBox = document.createElement('div');
      textBox.className = 'text-left space-y-2';
      const tName = document.createElement('div');
      tName.className = 'font-semibold leading-snug';
      tName.textContent = a.part_name || '-';
      const tPn = document.createElement('div');
      tPn.className = 'font-mono text-xs font-bold text-base-content/70';
      tPn.textContent = a.part_number || '-';
      const modelBox = document.createElement('div');
      modelBox.className = 'badge badge-warning badge-outline h-auto max-w-full py-1 text-xs';
      modelBox.textContent = `Modelo: ${a.modelo || '-'}`;

      const probBox = document.createElement('div');
      probBox.className = 'border-l-4 border-error bg-error/5 px-2 py-1 text-sm';
      probBox.textContent = a.problema || 'Problema não informado';
      probBox.title = 'Problema';
      const atividade = (state.takttimeMap[a.code] || {}).atividade || '-';
      const tAtv = document.createElement('div');
      tAtv.className = 'text-xs text-base-content/65';
      tAtv.textContent = `Atividade: ${atividade}`;
      textBox.append(tName, tPn, modelBox, probBox, tAtv);

      const actions = document.createElement('div');
      actions.className = 'card-actions';
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-sm btn-primary w-full';
      btn.textContent = 'Selecionar ID';
      btn.addEventListener('click', () => renderSelection(a));
      actions.appendChild(btn);

      body.append(top, textBox, actions);
      card.append(fig, renderActivityBqrBpChips(a), body);
      grid.appendChild(card);
    });
  }

  function renderActivityBqrBpChips(item) {
    const wrap = document.createElement('div');
    wrap.className = 'flex flex-wrap gap-2 px-4 pt-3';

    const bqr = (item?.bqri || '').toString().trim() || '-';
    const bp = (item?.bp || '').toString().trim() || '-';
    wrap.append(
      renderSmallInfoChip('BQR', bqr, 'badge-primary'),
      renderSmallInfoChip('BP', bp, 'badge-secondary'),
    );
    return wrap;
  }

  function renderSmallInfoChip(label, value, colorClass) {
    const chip = document.createElement('div');
    chip.className = `badge badge-outline ${colorClass || ''} h-auto min-h-0 max-w-full gap-1 px-2 py-1 text-xs`;
    chip.title = `${label}: ${value}`;

    const labelEl = document.createElement('span');
    labelEl.className = 'font-semibold uppercase';
    labelEl.textContent = `${label}:`;

    const valueEl = document.createElement('span');
    valueEl.className = 'max-w-[12rem] truncate font-mono';
    valueEl.textContent = value;

    chip.append(labelEl, valueEl);
    return chip;
  }

  function hasOperationalAsset(item) {
    return !!(item?.it_asset_id || item?.it_asset_url || item?.video_rep_asset_id || item?.video_rep_asset_url);
  }

  function renderOperationalAssetButtons(item) {
    const wrap = document.createElement('div');
    wrap.className = 'flex min-h-36 w-full flex-col items-center justify-center gap-3 p-4 text-center';

    const title = document.createElement('div');
    title.className = 'text-xs font-semibold uppercase tracking-[0.18em] text-base-content/50';
    title.textContent = 'Documentos da atividade';
    wrap.appendChild(title);

    const buttons = document.createElement('div');
    buttons.className = 'flex flex-wrap justify-center gap-2';

    if (item.it_asset_id || item.it_asset_url) {
      const btnIt = document.createElement('button');
      btnIt.type = 'button';
      btnIt.className = 'btn btn-sm btn-outline btn-primary gap-2';
      btnIt.innerHTML = '<span class="material-icons text-base">table_view</span><span>Abrir IT</span>';
      btnIt.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        openOperationalAssetViewer('it', item, btnIt);
      });
      buttons.appendChild(btnIt);
    }

    if (item.video_rep_asset_id || item.video_rep_asset_url) {
      const btnVideo = document.createElement('button');
      btnVideo.type = 'button';
      btnVideo.className = 'btn btn-sm btn-outline btn-secondary gap-2';
      btnVideo.innerHTML = '<span class="material-icons text-base">play_circle</span><span>Abrir Video</span>';
      btnVideo.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        openOperationalAssetViewer('video', item, btnVideo);
      });
      buttons.appendChild(btnVideo);
    }

    wrap.appendChild(buttons);
    return wrap;
  }

  async function openOperationalAssetViewer(kind, item, triggerButton = null) {
    const modal = document.getElementById('asset-viewer-modal');
    const title = document.getElementById('asset-viewer-title');
    const subtitle = document.getElementById('asset-viewer-subtitle');
    const body = document.getElementById('asset-viewer-body');
    if (!modal || !title || !subtitle || !body) return;

    const isVideo = kind === 'video';
    const assetId = isVideo ? item.video_rep_asset_id : item.it_asset_id;
    const assetUrl = isVideo ? item.video_rep_asset_url : item.it_asset_url;
    const assetLabel = isVideo
      ? (item.video_rep_asset_label || item.video_rep_asset_name || 'Video')
      : (item.it_asset_label || item.it_asset_name || 'IT');

    title.textContent = isVideo ? 'Video da atividade' : 'IT da atividade';
    subtitle.textContent = assetLabel;
    setAssetButtonLoading(triggerButton, true);
    body.innerHTML = '<div class="flex h-full min-h-64 items-center justify-center gap-2 text-sm text-base-content/60"><span class="loading loading-spinner loading-sm"></span><span>Carregando visualização...</span></div>';
    if (typeof modal.showModal === 'function') {
      modal.showModal();
    } else {
      modal.setAttribute('open', 'open');
    }

    if (isVideo) {
      renderVideoAsset(body, assetUrl, assetLabel);
      setAssetButtonLoading(triggerButton, false);
      return;
    }

    if (!assetId) {
      renderAssetError(body, 'IT sem arquivo vinculado para pré-visualização.');
      setAssetButtonLoading(triggerButton, false);
      return;
    }

    let viewerKeepsLoading = false;
    try {
      const response = await fetch(`/sqe/administrativo/instrucoes-trabalho/assets/${assetId}/preview`);
      const data = await response.json();
      if (!response.ok || !data.ok) throw new Error(data.error || 'Falha ao carregar IT.');
      viewerKeepsLoading = renderItPreview(body, data, () => setAssetButtonLoading(triggerButton, false));
    } catch (error) {
      console.error(error);
      renderAssetError(body, error.message || 'Falha ao carregar IT.');
    } finally {
      if (!viewerKeepsLoading) setAssetButtonLoading(triggerButton, false);
    }
  }

  function renderVideoAsset(body, url, label) {
    if (!url) {
      renderAssetError(body, 'Video sem arquivo vinculado para visualização.');
      return;
    }
    body.innerHTML = '';
    const wrap = document.createElement('div');
    wrap.className = 'flex h-full min-h-64 items-center justify-center bg-black';
    const video = document.createElement('video');
    video.className = 'max-h-full w-full rounded-lg';
    video.controls = true;
    video.preload = 'metadata';
    video.src = url;
    video.title = label || 'Video';
    wrap.appendChild(video);
    body.appendChild(wrap);
  }

  function renderItPreview(body, data, onLoaded = null) {
    if (data?.preview_type === 'pdf' && data?.preview_url) {
      renderPdfAsset(body, data.preview_url, data.title || data.original_name || 'IT', onLoaded);
      return true;
    }

    const sheets = Array.isArray(data?.sheets) ? data.sheets : [];
    if (!sheets.length) {
      renderAssetError(body, 'IT sem dados para exibir.');
      return false;
    }

    body.innerHTML = '';
    const wrapper = document.createElement('div');
    wrapper.className = 'space-y-4 p-4';

    sheets.forEach((sheet) => {
      const section = document.createElement('section');
      section.className = 'space-y-2';

      const heading = document.createElement('h4');
      heading.className = 'font-semibold';
      heading.textContent = sheet.name || 'Aba';
      section.appendChild(heading);

      const scroll = document.createElement('div');
      scroll.className = 'overflow-auto rounded-lg border border-base-300';
      const table = document.createElement('table');
      table.className = 'table table-xs table-pin-rows';
      const tbody = document.createElement('tbody');

      (sheet.rows || []).forEach((row, rowIndex) => {
        const tr = document.createElement('tr');
        (row || []).forEach((cell) => {
          const tag = rowIndex === 0 ? 'th' : 'td';
          const td = document.createElement(tag);
          td.className = 'whitespace-pre-wrap border-base-300 align-top';
          td.textContent = cell || '';
          tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });

      table.appendChild(tbody);
      scroll.appendChild(table);
      section.appendChild(scroll);
      wrapper.appendChild(section);
    });

    body.appendChild(wrapper);
    return false;
  }

  function renderPdfAsset(body, url, label, onLoaded = null) {
    body.innerHTML = '';
    const wrap = document.createElement('div');
    wrap.className = 'relative h-full min-h-[70vh] bg-base-200';

    const loading = document.createElement('div');
    loading.className = 'absolute inset-0 z-10 flex items-center justify-center gap-2 bg-base-100/85 text-sm text-base-content/70';
    loading.innerHTML = '<span class="loading loading-spinner loading-sm"></span><span>Convertendo IT para visualização...</span>';

    const iframe = document.createElement('iframe');
    iframe.className = 'h-full min-h-[70vh] w-full bg-white';
    iframe.title = label || 'IT';
    iframe.src = url;
    iframe.addEventListener('load', () => {
      loading.classList.add('hidden');
      if (typeof onLoaded === 'function') onLoaded();
    });

    wrap.append(loading, iframe);
    body.appendChild(wrap);
  }

  function renderAssetError(body, message) {
    body.innerHTML = '';
    const box = document.createElement('div');
    box.className = 'flex h-full min-h-64 items-center justify-center p-6 text-center text-sm text-base-content/70';
    box.textContent = message || 'Não foi possível abrir o arquivo.';
    body.appendChild(box);
  }

  function setAssetButtonLoading(button, isLoading) {
    if (!button) return;
    button.disabled = !!isLoading;
    button.classList.toggle('loading', !!isLoading);
  }

  function matchesMode(a, mode) {
    if (!SELECT_MODE[mode]) return false;
    const displayId = (a.display_id || '').toUpperCase();
    const code = (a.code || '').toUpperCase();
    const suffix = SELECT_MODE[mode];
    if (displayId.endsWith(`/${suffix}`)) return true;
    if (suffix === 'INSP' && code.startsWith('I')) return true;
    if (suffix === 'REP' && code.startsWith('C')) return true;
    return false;
  }

  function matchesBrand(a) {
    if (!state.selectedBrand) return true;
    return (a.marca || '').toLowerCase() === state.selectedBrand.toLowerCase();
  }

  function matchesModelo(a, modeloFilter) {
    if (!modeloFilter) return true;
    return (a.modelo || '').toLowerCase() === modeloFilter.toLowerCase();
  }

  function populateModeloOptions() {
    const sel = document.getElementById('cards-modelo');
    if (!sel) return;
    const mode = state.currentMode;
    const brand = state.selectedBrand;
    const predio = state.selectedPredio;
    const modelos = new Set();
    state.atividades
      .filter((a) => matchesMode(a, mode))
      .filter((a) => matchesPredio(a))
      .filter((a) => matchesBrand(a))
      .forEach((a) => {
        const m = (a.modelo || '').trim();
        if (m) modelos.add(m);
      });
    const opts = ['<option value="">Modelo (todos)</option>', ...Array.from(modelos).sort((a, b) => a.localeCompare(b, 'pt', { sensitivity: 'base' })).map((m) => `<option value="${m}">${m}</option>`)];
    sel.innerHTML = opts.join('');
    sel.value = state.selectedModelo || '';
  }

  function matchesPredio(a) {
    if (!state.selectedPredio) return true;
    return (a.predio || '').toLowerCase() === state.selectedPredio.toLowerCase();
  }

  function normalizeBrand(label) {
    return (label || '').toLowerCase().replace(/\s+/g, '');
  }

  function getBrandImage(label) {
    const key = normalizeBrand(label);
    return BRAND_IMG_MAP[key] || null;
  }

  function matchesQuery(a, query) {
    if (!query) return true;
    const q = query.toLowerCase();
    const atividade = (state.takttimeMap[a.code] || {}).atividade || '';
    return [
      a.display_id,
      a.part_number,
      a.part_name,
        a.modelo,
      a.problema,
      a.code,
      a.bqri,
      a.bp,
      atividade,
    ].some((v) => (v || '').toString().toLowerCase().includes(q));
  }

  function formatOptionLabel(a) {
    const did = a.display_id || `ID ${a.id}`;
    const pn = a.part_number || '';
    const name = a.part_name || '';
    return `${did} | ${pn} | ${name}`;
  }

  function setActive(mode) {
    const retrabalho = document.getElementById('btn-retrabalho');
    const inspecao = document.getElementById('btn-inspecao');
    if (mode === 'retrabalho') {
      if (retrabalho) retrabalho.classList.add('btn-active');
      if (inspecao) inspecao.classList.remove('btn-active');
    } else if (mode === 'inspecao') {
      if (inspecao) inspecao.classList.add('btn-active');
      if (retrabalho) retrabalho.classList.remove('btn-active');
    } else {
      if (inspecao) inspecao.classList.remove('btn-active');
      if (retrabalho) retrabalho.classList.remove('btn-active');
    }
  }

  function renderSelection(item) {
    if (!item) return;
    state.selected = item;
    const atividade = (state.takttimeMap[item.code] || {}).atividade || '-';
    setSummary('display_id', item.display_id || '-');
    setSummary('part_number', item.part_number || '-');
    setSummary('part_name', item.part_name || '-');
    setSummary('problema', item.problema || '-');
    setSummary('atividade', atividade);
    const modeBadge = document.getElementById('form-mode');
    if (modeBadge) modeBadge.textContent = state.currentMode === 'inspecao' ? 'Inspeção' : 'Retrabalho';
    resetForm();
    const predioSel = document.getElementById('input-predio');
    if (predioSel) {
      predioSel.value = state.selectedPredio || '';
      predioSel.readOnly = true;
    }
    setFormFieldsByMode();
    syncLoteFieldRules();
    showList(false);
    showForm(true);
  }

  function showHero(flag) {
    const hero = document.getElementById('hero-section');
    if (hero) hero.classList.toggle('hidden', !flag);
  }

  function resetPredioButtons() {
    const predioGrid = document.getElementById('predio-section');
    if (!predioGrid) return;
    predioGrid.querySelectorAll('[data-predio]').forEach((el) => {
      el.classList.remove('btn-primary');
      el.classList.add('btn-outline');
    });
  }

  function showBrand(flag) {
    const brand = document.getElementById('brand-section');
    if (brand) brand.classList.toggle('hidden', !flag);
  }

  function showPredio(flag) {
    const predio = document.getElementById('predio-section');
    if (predio) predio.classList.toggle('hidden', !flag);
  }

  function showCards(flag) {
    const section = document.getElementById('cards-section');
    if (section) section.classList.toggle('hidden', !flag);
  }

  function setLoading(flag) {
    const loading = document.getElementById('cards-loading');
    if (loading) loading.classList.toggle('hidden', !flag);
  }

  function setBrandLoading(flag) {
    const loading = document.getElementById('brands-loading');
    if (loading) loading.classList.toggle('hidden', !flag);
  }

  function setCardsBrand(label) {
    const badge = document.getElementById('cards-brand');
    if (!badge) return;
    if (!label) {
      badge.classList.add('hidden');
      badge.textContent = '';
      return;
    }
    badge.textContent = label;
    badge.classList.remove('hidden');
  }

  function setCardsPredio(label) {
    const badge = document.getElementById('cards-predio');
    if (!badge) return;
    if (!label) {
      badge.classList.add('hidden');
      badge.textContent = '';
      return;
    }
    badge.textContent = label;
    badge.classList.remove('hidden');
  }

  function showList(flag) {
    const grid = document.getElementById('cards-grid');
    const search = document.getElementById('cards-search');
    const searchWrap = search ? search.closest('.form-control') : null;
    const empty = document.getElementById('cards-empty');
    const header = document.getElementById('cards-header');
    if (grid) grid.classList.toggle('hidden', !flag);
    if (searchWrap) searchWrap.classList.toggle('hidden', !flag);
    if (empty) {
      if (flag) {
        const mode = state.currentMode;
        const filtered = state.atividades
          .filter((a) => matchesMode(a, mode))
          .filter((a) => matchesPredio(a))
          .filter((a) => matchesBrand(a))
          .filter((a) => matchesQuery(a, (search?.value || '').trim().toLowerCase()));
        empty.classList.toggle('hidden', !!filtered.length);
      } else {
        empty.classList.add('hidden');
      }
    }
    if (header) header.classList.toggle('hidden', !flag);
  }

  function toast(message, colorClass = 'blue') {
    const kind = colorClass === 'red' ? 'error' : colorClass === 'green' ? 'success' : colorClass === 'yellow' ? 'warning' : 'info';
    if (window.showToast) {
      showToast(kind, message);
      return;
    }
    // Fallback: basic alert
    alert(message);
  }

  window.lancamentoResetToStart = () => resetToStart();

  function resetToStart() {
    state.currentMode = null;
    state.selectedPredio = null;
    state.selectedBrand = null;
    state.selected = null;
    setActive(null);
    setCardsPredio(null);
    setCardsBrand(null);
    const search = document.getElementById('cards-search');
    if (search) search.value = '';
    hideForm();
    showCards(false);
    showList(false);
    showBrand(false);
    showPredio(false);
    showHero(true);
  }

  function setSummary(key, val) {
    const el = document.querySelector(`[data-summary="${key}"]`);
    if (el) el.textContent = val;
  }

  function resetForm() {
    const q = document.getElementById('input-quantidade');
    const qOk = document.getElementById('input-quantidade-ok');
    const qNg = document.getElementById('input-quantidade-ng');
    const lote = document.getElementById('input-lote');
    const loteCase = document.getElementById('input-case');
    const predio = document.getElementById('input-predio');
    if (q) q.value = '';
    if (qOk) qOk.value = '';
    if (qNg) qNg.value = '';
    if (lote) lote.value = '';
    if (loteCase) loteCase.value = '';
    if (predio) predio.value = state.selectedPredio || '';
  }

  function setFormFieldsByMode() {
    const isInspecao = state.currentMode === 'inspecao';
    const fieldQtd = document.getElementById('field-quantidade');
    const fieldOk = document.getElementById('field-quantidade-ok');
    const fieldNg = document.getElementById('field-quantidade-ng');
    const inputQtd = document.getElementById('input-quantidade');
    const inputOk = document.getElementById('input-quantidade-ok');
    const inputNg = document.getElementById('input-quantidade-ng');
    if (fieldQtd) fieldQtd.classList.toggle('hidden', isInspecao);
    if (fieldOk) fieldOk.classList.toggle('hidden', !isInspecao);
    if (fieldNg) fieldNg.classList.toggle('hidden', !isInspecao);
    if (inputQtd) inputQtd.required = !isInspecao;
    if (inputOk) inputOk.required = isInspecao;
    if (inputNg) inputNg.required = isInspecao;
  }

  function getSelectedMarca() {
    return (state.selectedBrand || state.selected?.marca || '').trim();
  }

  function isNationalBrand(marca) {
    const brand = (marca || '').trim().toUpperCase();
    return brand === 'NACIONAL' || brand.includes('NACIONAL');
  }

  // Lote livre (sem regra Chery/Changan) para marca Nacional ou Part Number do Job Allotment Nacional.
  function isNationalPart(item) {
    return Boolean(item && (item.is_nacional || item.isNacional));
  }

  function isLoteFree() {
    return isNationalBrand(getSelectedMarca()) || isNationalPart(state.selected);
  }

  function syncLoteFieldRules() {
    const isNational = isLoteFree();
    const loteInput = document.getElementById('input-lote');
    const requiredBadge = document.getElementById('input-lote-required');
    const nationalHint = document.getElementById('input-lote-national-hint');
    const infoWrap = document.getElementById('input-lote-info-wrap');

    if (loteInput) {
      loteInput.required = !isNational;
      loteInput.placeholder = isNational ? 'Lote (livre para item nacional)' : 'Lote';
    }
    if (requiredBadge) requiredBadge.classList.toggle('hidden', isNational);
    if (nationalHint) nationalHint.classList.toggle('hidden', !isNational);
    if (infoWrap) infoWrap.classList.toggle('hidden', isNational);
    document.getElementById('input-lote-help')?.classList.add('hidden');
  }

  function showForm(flag) {
    const section = document.getElementById('form-section');
    if (section) section.classList.toggle('hidden', !flag);
  }

  function hideForm() {
    showForm(false);
    state.selected = null;
  }

  function enforceUppercase(ids){
    (ids||[]).forEach((id)=>{
      const el = document.getElementById(id);
      if (!el) return;
      el.addEventListener('input', ()=>{ el.value = el.value.toUpperCase(); });
    });
  }

  function initLoteInfoCards(){
    const closeAll = () => document.querySelectorAll('.js-lote-card').forEach(c => c.classList.add('hidden'));
    document.querySelectorAll('.js-lote-info').forEach(btn => {
      btn.addEventListener('click', (ev) => {
        ev.stopPropagation();
        const card = btn.closest('.form-control')?.querySelector('.js-lote-card');
        if (!card) return;
        const isOpen = !card.classList.contains('hidden');
        closeAll();
        if (!isOpen) card.classList.remove('hidden');
      });
    });
    document.addEventListener('click', (ev)=>{
      if (!ev.target.closest('.js-lote-card') && !ev.target.closest('.js-lote-info')) closeAll();
    });
  }

function validateLoteByMarca(marca, modelo, lote, nationalPart = false){
  const brand = (marca||'').trim().toUpperCase();
  const model = (modelo||'').trim().toUpperCase().replace(/\s+/g,'');
  const lot = (lote||'').trim().toUpperCase();

  if (isNationalBrand(brand)) return '';

  if (brand.includes('HYUNDAI'))
    return 'Lançamentos para Hyundai estão bloqueados.';

  // PN nacional: qualquer lote, sem os formatos de Chery/Changan.
  if (nationalPart) return '';

  if (!lot) return 'Lote é obrigatório.';

  if (brand.includes('CHERY')){
    const re1 = /^[CB]T1[AE89]\d{8}$/;
    const re2 = /^C\d{8}$/;

    if (!re1.test(lot) && !re2.test(lot))
      return 'Lote inválido para Chery. Use formato CT1Y######## ou C########.';

    return '';
  }

  if (brand.includes('CHANGAN')){
    const re = /^LOT\d{3}$/;

    if (!re.test(lot))
      return 'Lote inválido para Changan. Use formato LOTXXX, onde X é numérico.';

    return '';
  }

return '';
}

  async function handleSubmit(evt) {
    evt.preventDefault();
    if (state.isSubmitting) {
      toast('Lançamento em andamento. Aguarde a conclusão.', 'yellow');
      return;
    }
    if (!state.selected || !state.currentMode) {
      toast('Selecione um ID primeiro.', 'red');
      return;
    }
    const quantidade = (document.getElementById('input-quantidade')?.value || '').trim();
    const quantidadeOk = (document.getElementById('input-quantidade-ok')?.value || '').trim();
    const quantidadeNg = (document.getElementById('input-quantidade-ng')?.value || '').trim();
    const lote = (document.getElementById('input-lote')?.value || '').trim().toUpperCase();
    const loteCase = (document.getElementById('input-case')?.value || '').trim().toUpperCase();
    const predio = (state.selectedPredio || '').trim();
    const marca = getSelectedMarca();
    const modelo = (state.selected?.modelo || '').trim();
    const loteIsFreeform = isLoteFree();

    const loteError = validateLoteByMarca(marca, modelo, lote, isNationalPart(state.selected));
    if (loteError){ toast(loteError, 'red'); return; }

    if (state.currentMode === 'retrabalho') {
      if (!quantidade || (!loteIsFreeform && !lote) || !predio) {
        toast(loteIsFreeform ? 'Quantidade e Prédio são obrigatórios.' : 'Quantidade, Lote e Prédio são obrigatórios.', 'red');
        return;
      }
    } else {
      if (quantidadeOk === '' || quantidadeNg === '' || (!loteIsFreeform && !lote) || !predio) {
        toast(loteIsFreeform ? 'Quantidade OK, NG e Prédio são obrigatórios.' : 'Quantidade OK, NG, Lote e Prédio são obrigatórios.', 'red');
        return;
      }
      const okVal = Number(quantidadeOk);
      const ngVal = Number(quantidadeNg);
      if (Number.isNaN(okVal) || Number.isNaN(ngVal) || okVal < 0 || ngVal < 0) {
        toast('Quantidades devem ser números válidos.', 'red');
        return;
      }
    }
    const today = new Date().toISOString().slice(0, 10);
    const atividadeInfo = state.takttimeMap[state.selected.code] || {};
    const common = {
      data: today,
      selected_id: state.selected?.display_id || '',
      part_number: state.selected.part_number,
      part_name: state.selected.part_name,
      modelo: state.selected.modelo || '',
      marca: state.selected.marca || '',
      tempo: atividadeInfo.tempo || '',
      prob: state.selected.problema || '',
      code: state.selected.code,
      colaborador: '',
      lote,
      lote_case: loteCase,
      predio,
    };

    let url = '';
    let payload = {};
    if (state.currentMode === 'retrabalho') {
      url = '/sqe/registros/lancamento/retrabalho';
      payload = { ...common, qtd: quantidade };
    } else {
      url = '/sqe/registros/lancamento/inspecao';
      payload = {
        ...common,
        qtd_ok: quantidadeOk,
        qtd_ng: quantidadeNg,
        qtd_ttl: String(Number(quantidadeOk || 0) + Number(quantidadeNg || 0)),
      };
    }

    const confirmationLines = [
      'Confirmar lançamento?',
      `Tipo: ${state.currentMode === 'inspecao' ? 'Inspeção' : 'Retrabalho'}`,
      `ID: ${state.selected?.display_id || '-'}`,
      `Part Number: ${state.selected?.part_number || '-'}`,
      `Lote: ${lote || '-'}`,
    ];

    if (state.currentMode === 'retrabalho') {
      confirmationLines.push(`Quantidade: ${quantidade}`);
    } else {
      confirmationLines.push(`Quantidade OK: ${quantidadeOk}`);
      confirmationLines.push(`Quantidade NG: ${quantidadeNg}`);
      confirmationLines.push(`Quantidade Total: ${String(Number(quantidadeOk || 0) + Number(quantidadeNg || 0))}`);
    }

    if (!window.confirm(confirmationLines.join('\n'))) {
      return;
    }

    const submitBtn = document.getElementById('form-submit');
    // innerHTML (não textContent): preserva o ícone; textContent devolvia "saveSalvar lançamento".
    const originalSubmitHtml = submitBtn ? submitBtn.innerHTML : '';

    try {
      state.isSubmitting = true;
      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<span class="loading loading-spinner loading-sm"></span>Salvando...';
      }

      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const js = await res.json();
      if (!res.ok || !js.ok) throw new Error(js.error || 'Falha ao salvar.');
      toast('Registro salvo.', 'green');
      resetToStart();
    } catch (err) {
      console.error(err);
      toast(err.message, 'red');
    } finally {
      state.isSubmitting = false;
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.innerHTML = originalSubmitHtml || 'Salvar';
      }
    }
  }
})();

const PLACEHOLDER_IMG = 'data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="400" height="260"><rect width="100%" height="100%" fill="%23f5f5f5"/><text x="50%" y="50%" dominant-baseline="middle" text-anchor="middle" fill="%23999" font-family="Arial" font-size="16">Sem imagem</text></svg>';

function buildTakttimeMap(items) {
  const map = {};
  items.forEach((t) => {
    if (t.code) {
      map[String(t.code).trim()] = t;
    }
  });
  return map;
}

function buildMasterImgMap(items) {
  const map = {};
  items.forEach((r) => {
    const pn = (r.part_number || '').trim();
    if (pn) {
      map[pn] = r.imagem_url || '';
    }
  });
  return map;
}
