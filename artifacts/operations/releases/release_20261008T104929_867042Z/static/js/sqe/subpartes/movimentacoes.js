document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('subpartes-mov-root');
  if (!root) return;

  const urls = {
    subpartes: root.dataset.subpartesUrl || '',
    estoque: root.dataset.estoqueUrl || '',
    entrada: root.dataset.entradaUrl || '',
    saida: root.dataset.saidaUrl || '',
    historico: root.dataset.historicoUrl || '',
  };
  const brandOptions = JSON.parse(document.getElementById('subpartes-mov-brand-options')?.textContent || '[]');

  const screens = {
    launcher: document.getElementById('mov-screen-launcher'),
    entrada: document.getElementById('mov-screen-entrada'),
    saida: document.getElementById('mov-screen-saida'),
    historico: document.getElementById('mov-screen-historico'),
  };

  const els = {
    btnEntrada: document.getElementById('mov-btn-entrada'),
    btnSaida: document.getElementById('mov-btn-saida'),
    btnHistorico: document.getElementById('mov-btn-historico'),
    backEntrada: document.getElementById('mov-back-entrada'),
    backSaida: document.getElementById('mov-back-saida'),
    backHistorico: document.getElementById('mov-back-historico'),

    entBrandGrid: document.getElementById('mov-ent-brand-grid'),
    entSubScreen: document.getElementById('mov-ent-screen-subparte'),
    entFormScreen: document.getElementById('mov-ent-screen-form'),
    entMarcaScreen: document.getElementById('mov-ent-screen-marca'),
    entBackSubparte: document.getElementById('mov-ent-back-subparte'),
    entSearch: document.getElementById('mov-ent-search'),
    entPageSize: document.getElementById('mov-ent-page-size'),
    entTotal: document.getElementById('mov-ent-total'),
    entPageLabel: document.getElementById('mov-ent-page-label'),
    entFirst: document.getElementById('mov-ent-first'),
    entPrev: document.getElementById('mov-ent-prev'),
    entNext: document.getElementById('mov-ent-next'),
    entLast: document.getElementById('mov-ent-last'),
    entSubList: document.getElementById('mov-ent-subparte-list'),
    entSubEmpty: document.getElementById('mov-ent-subparte-empty'),
    entSummaryBrand: document.getElementById('mov-ent-summary-brand'),
    entSummarySub: document.getElementById('mov-ent-summary-sub'),
    entQtd: document.getElementById('mov-ent-qtd'),
    entEndereco: document.getElementById('mov-ent-endereco'),
    entOrigemSelect: document.getElementById('mov-ent-origem-select'),
    entOrigemManual: document.getElementById('mov-ent-origem-manual'),
    entReposBtn: document.getElementById('mov-ent-reposicao-btn'),
    entMsg: document.getElementById('mov-ent-msg'),
    entSave: document.getElementById('mov-ent-save'),

    saiBrandGrid: document.getElementById('mov-sai-brand-grid'),
    saiEstoqueScreen: document.getElementById('mov-sai-screen-estoque'),
    saiFormScreen: document.getElementById('mov-sai-screen-form'),
    saiMarcaScreen: document.getElementById('mov-sai-screen-marca'),
    saiBackEstoque: document.getElementById('mov-sai-back-estoque'),
    saiSearch: document.getElementById('mov-sai-search'),
    saiPageSize: document.getElementById('mov-sai-page-size'),
    saiTotal: document.getElementById('mov-sai-total'),
    saiPageLabel: document.getElementById('mov-sai-page-label'),
    saiFirst: document.getElementById('mov-sai-first'),
    saiPrev: document.getElementById('mov-sai-prev'),
    saiNext: document.getElementById('mov-sai-next'),
    saiLast: document.getElementById('mov-sai-last'),
    saiEstoqueList: document.getElementById('mov-sai-estoque-list'),
    saiEstoqueEmpty: document.getElementById('mov-sai-estoque-empty'),
    saiSummaryBrand: document.getElementById('mov-sai-summary-brand'),
    saiSummarySub: document.getElementById('mov-sai-summary-sub'),
    saiSummaryQtd: document.getElementById('mov-sai-summary-qtd'),
    saiQtd: document.getElementById('mov-sai-qtd'),
    saiMotivo: document.getElementById('mov-sai-motivo'),
    saiMsg: document.getElementById('mov-sai-msg'),
    saiSave: document.getElementById('mov-sai-save'),

    hisSearch: document.getElementById('mov-his-search'),
    hisPageSize: document.getElementById('mov-his-page-size'),
    hisPageLabel: document.getElementById('mov-his-page-label'),
    hisFirst: document.getElementById('mov-his-first'),
    hisPrev: document.getElementById('mov-his-prev'),
    hisNext: document.getElementById('mov-his-next'),
    hisLast: document.getElementById('mov-his-last'),
    hisBody: document.getElementById('mov-his-body'),
    hisStatus: document.getElementById('mov-his-status'),
  };

  const state = {
    entrada: {
      marcaKey: '',
      marcaLabel: '',
      selectedSub: null,
      reposicaoChina: false,
      list: [],
      page: 1,
      pages: 1,
      total: 0,
      limit: Number.parseInt(String(els.entPageSize?.value || '12'), 10) || 12,
    },
    saida: {
      marcaKey: '',
      marcaLabel: '',
      selectedStock: null,
      list: [],
      page: 1,
      pages: 1,
      total: 0,
      limit: Number.parseInt(String(els.saiPageSize?.value || '12'), 10) || 12,
    },
    historico: {
      page: 1,
      pages: 1,
      total: 0,
      limit: Number.parseInt(String(els.hisPageSize?.value || '20'), 10) || 20,
    },
  };

  function showToast(kind, message) {
    if (window.showToast) {
      window.showToast(kind, message);
      return;
    }
    alert(message);
  }

  function showMain(mode) {
    Object.entries(screens).forEach(([key, el]) => {
      if (!el) return;
      el.classList.toggle('hidden', key !== mode);
    });
  }

  function showMsg(el, message, ok) {
    if (!el) return;
    el.className = `alert mt-3 ${ok ? 'alert-success' : 'alert-error'}`;
    el.textContent = message;
    el.classList.remove('hidden');
  }

  function clearMsg(el) {
    if (!el) return;
    el.classList.add('hidden');
    el.textContent = '';
  }

  function esc(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function fmtNum(value) {
    try {
      return new Intl.NumberFormat('pt-BR').format(Number(value) || 0);
    } catch (_error) {
      return String(value || 0);
    }
  }

  function cardPhotoUrl(item) {
    return String(item?.foto_url || '').trim() || '/static/img/brands/chery.png';
  }

  function setEntradaStep(step) {
    els.entMarcaScreen?.classList.toggle('hidden', step !== 'marca');
    els.entSubScreen?.classList.toggle('hidden', step !== 'subparte');
    els.entFormScreen?.classList.toggle('hidden', step !== 'form');
  }

  function setSaidaStep(step) {
    els.saiMarcaScreen?.classList.toggle('hidden', step !== 'marca');
    els.saiEstoqueScreen?.classList.toggle('hidden', step !== 'estoque');
    els.saiFormScreen?.classList.toggle('hidden', step !== 'form');
  }

  function formatHistoryDate(value) {
    const raw = String(value || '').trim();
    if (!raw) return '';

    const ddmmyyyy = raw.match(/^(\d{2})\/(\d{2})\/(\d{4})/);
    if (ddmmyyyy) {
      return `${ddmmyyyy[1]}/${ddmmyyyy[2]}/${ddmmyyyy[3]}`;
    }

    const yyyymmdd = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (yyyymmdd) {
      return `${yyyymmdd[3]}/${yyyymmdd[2]}/${yyyymmdd[1]}`;
    }

    const parsed = new Date(raw);
    if (!Number.isNaN(parsed.getTime())) {
      return parsed.toLocaleDateString('pt-BR');
    }

    return raw;
  }

  function brandCard(brand, onSelect) {
    const key = String(brand.key || '').toLowerCase();
    const label = String(brand.label || key);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn relative h-auto min-h-0 py-4 px-4 flex flex-col gap-2 items-center justify-center';

    const img = document.createElement('img');
    img.src = `/static/img/brands/${key}.png`;
    img.alt = label;
    img.className = 'w-20 h-20 object-contain';
    img.onerror = () => img.remove();
    btn.appendChild(img);

    const text = document.createElement('span');
    text.className = 'font-semibold';
    text.textContent = label;
    btn.appendChild(text);
    if (window.QAPPJobStatus?.createBadge) btn.appendChild(window.QAPPJobStatus.createBadge(brand.status || 'producao'));

    btn.addEventListener('click', () => onSelect(key, label));
    return btn;
  }

  function renderEntradaBrands() {
    if (!els.entBrandGrid) return;
    els.entBrandGrid.innerHTML = '';
    brandOptions.forEach((brand) => {
      els.entBrandGrid.appendChild(brandCard(brand, async (key, label) => {
        state.entrada.marcaKey = key;
        state.entrada.marcaLabel = label;
        state.entrada.selectedSub = null;
        state.entrada.page = 1;
        if (els.entSearch) els.entSearch.value = '';
        await loadEntradaSubpartes('');
        setEntradaStep('subparte');
      }));
    });
  }

  function renderSaidaBrands() {
    if (!els.saiBrandGrid) return;
    els.saiBrandGrid.innerHTML = '';
    brandOptions.forEach((brand) => {
      els.saiBrandGrid.appendChild(brandCard(brand, async (key, label) => {
        state.saida.marcaKey = key;
        state.saida.marcaLabel = label;
        state.saida.selectedStock = null;
        state.saida.page = 1;
        if (els.saiSearch) els.saiSearch.value = '';
        await loadSaidaEstoque('');
        setSaidaStep('estoque');
      }));
    });
  }

  function updateEntradaPagination() {
    if (els.entTotal) els.entTotal.textContent = `${fmtNum(state.entrada.total)} item(ns)`;
    if (els.entPageLabel) els.entPageLabel.textContent = `${state.entrada.page} / ${state.entrada.pages}`;
    if (els.entFirst) els.entFirst.disabled = state.entrada.page <= 1;
    if (els.entPrev) els.entPrev.disabled = state.entrada.page <= 1;
    if (els.entNext) els.entNext.disabled = state.entrada.page >= state.entrada.pages;
    if (els.entLast) els.entLast.disabled = state.entrada.page >= state.entrada.pages;
  }

  function updateSaidaPagination() {
    if (els.saiTotal) els.saiTotal.textContent = `${fmtNum(state.saida.total)} item(ns)`;
    if (els.saiPageLabel) els.saiPageLabel.textContent = `${state.saida.page} / ${state.saida.pages}`;
    if (els.saiFirst) els.saiFirst.disabled = state.saida.page <= 1;
    if (els.saiPrev) els.saiPrev.disabled = state.saida.page <= 1;
    if (els.saiNext) els.saiNext.disabled = state.saida.page >= state.saida.pages;
    if (els.saiLast) els.saiLast.disabled = state.saida.page >= state.saida.pages;
  }

  function updateHistoricoPagination() {
    if (els.hisPageLabel) els.hisPageLabel.textContent = `${state.historico.page} / ${state.historico.pages}`;
    if (els.hisFirst) els.hisFirst.disabled = state.historico.page <= 1;
    if (els.hisPrev) els.hisPrev.disabled = state.historico.page <= 1;
    if (els.hisNext) els.hisNext.disabled = state.historico.page >= state.historico.pages;
    if (els.hisLast) els.hisLast.disabled = state.historico.page >= state.historico.pages;
  }

  async function fetchJson(url) {
    const res = await fetch(url, { headers: { Accept: 'application/json' }, credentials: 'same-origin' });
    const data = await res.json().catch(() => ({ ok: false }));
    if (!res.ok || !data.ok) throw new Error(data.error || `Erro HTTP ${res.status}`);
    return data;
  }

  async function loadEntradaSubpartes(query) {
    if (!urls.subpartes || !state.entrada.marcaKey || !els.entSubList) return;
    els.entSubList.innerHTML = '<span class="loading loading-spinner"></span>';
    els.entSubEmpty?.classList.add('hidden');
    try {
      const url = new URL(urls.subpartes, window.location.origin);
      url.searchParams.set('marca', state.entrada.marcaKey);
      url.searchParams.set('limit', String(state.entrada.limit));
      url.searchParams.set('offset', String((state.entrada.page - 1) * state.entrada.limit));
      if (query) url.searchParams.set('q', query);
      const data = await fetchJson(url.toString());
      state.entrada.list = Array.isArray(data.items) ? data.items : [];
      state.entrada.total = Number(data.total || 0);
      state.entrada.pages = Math.max(Math.ceil(state.entrada.total / Math.max(state.entrada.limit, 1)), 1);
      if (state.entrada.page > state.entrada.pages) {
        state.entrada.page = state.entrada.pages;
        return loadEntradaSubpartes(query);
      }
      renderEntradaSubpartes();
      updateEntradaPagination();
    } catch (error) {
      els.entSubList.innerHTML = `<div class="alert alert-error">${error.message || 'Erro ao carregar subpartes.'}</div>`;
      state.entrada.total = 0;
      state.entrada.pages = 1;
      updateEntradaPagination();
    }
  }

  function renderEntradaSubpartes() {
    if (!els.entSubList) return;
    els.entSubList.innerHTML = '';
    const items = Array.isArray(state.entrada.list) ? state.entrada.list : [];
    els.entSubEmpty?.classList.toggle('hidden', items.length > 0);
    items.forEach((item) => {
      const subNumber = String(item.sub_number || '');
      const subName = String(item.sub_name || '');
      const partNumber = String(item.part_number || '');
      const partName = String(item.part_name || '');
      const modelo = String(item.modelo || '');
      const row = document.createElement('button');
      row.type = 'button';
      row.className = 'btn h-auto min-h-0 py-3 px-3 justify-start text-left';
      row.innerHTML = `
        <div class="w-full flex items-start gap-3">
          <img src="${esc(cardPhotoUrl(item))}" alt="${esc(subNumber)}" class="w-16 h-16 rounded-lg border border-base-300 object-cover" loading="lazy" onerror="this.onerror=null;this.src='/static/img/brands/chery.png';" />
          <div class="min-w-0">
            <div class="font-semibold truncate">${esc(subNumber)} - ${esc(subName)}</div>
            <div class="text-[11px] text-base-content/70 truncate mt-1">${esc(partName)} | ${esc(partNumber)}</div>
            <div class="text-[11px] text-base-content/60 truncate">Versão: ${esc(modelo || '-')}</div>
          </div>
        </div>
      `;
      row.addEventListener('click', () => {
        state.entrada.selectedSub = item;
        fillEntradaSummary();
        setEntradaStep('form');
      });
      els.entSubList.appendChild(row);
    });
  }

  function fillEntradaSummary() {
    const sub = state.entrada.selectedSub || {};
    if (els.entSummaryBrand) els.entSummaryBrand.textContent = `Marca: ${state.entrada.marcaLabel || '-'}`;
    if (els.entSummarySub) {
      els.entSummarySub.textContent = `SubParte: ${String(sub.sub_number || '-')}`;
    }
    if (els.entQtd) els.entQtd.value = '';
    if (els.entEndereco) els.entEndereco.value = '';
    if (els.entOrigemSelect) els.entOrigemSelect.value = 'Retirado de Peça';
    if (els.entOrigemManual) {
      els.entOrigemManual.value = '';
      els.entOrigemManual.classList.add('hidden');
    }
    state.entrada.reposicaoChina = false;
    clearMsg(els.entMsg);
  }

  function toggleReposicaoChina() {
    state.entrada.reposicaoChina = !state.entrada.reposicaoChina;
    if (!els.entReposBtn || !els.entOrigemSelect || !els.entOrigemManual) return;
    els.entReposBtn.classList.toggle('btn-primary', state.entrada.reposicaoChina);
    els.entReposBtn.classList.toggle('btn-outline', !state.entrada.reposicaoChina);
    els.entOrigemSelect.classList.toggle('hidden', state.entrada.reposicaoChina);
    els.entOrigemManual.classList.toggle('hidden', !state.entrada.reposicaoChina);
  }

  async function saveEntrada() {
    if (!urls.entrada || !state.entrada.selectedSub) return;
    clearMsg(els.entMsg);

    const qtd = Number.parseInt(String(els.entQtd?.value || '0'), 10) || 0;
    const endereco = String(els.entEndereco?.value || '').trim();
    const origem = state.entrada.reposicaoChina
      ? String(els.entOrigemManual?.value || '').trim()
      : String(els.entOrigemSelect?.value || '').trim();

    if (qtd <= 0) {
      showMsg(els.entMsg, 'Quantidade deve ser maior que zero.', false);
      return;
    }
    if (!endereco) {
      showMsg(els.entMsg, 'Endereço é obrigatório.', false);
      return;
    }
    if (!origem) {
      showMsg(els.entMsg, 'Origem é obrigatória.', false);
      return;
    }

    const payload = {
      marca: state.entrada.marcaKey,
      sub_number: state.entrada.selectedSub.sub_number,
      qtd,
      endereco,
      origem,
    };

    if (els.entSave) els.entSave.disabled = true;
    try {
      const res = await fetch(urls.entrada, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({ ok: false }));
      if (!res.ok || !data.ok) throw new Error(data.error || `Erro HTTP ${res.status}`);
      showMsg(els.entMsg, data.message || 'Entrada registrada com sucesso.', true);
      showToast('success', data.message || 'Entrada registrada com sucesso.');
      if (els.entQtd) els.entQtd.value = '';
      if (els.entEndereco) els.entEndereco.value = '';
      if (els.entOrigemManual) els.entOrigemManual.value = '';
    } catch (error) {
      showMsg(els.entMsg, error.message || 'Erro ao registrar entrada.', false);
      showToast('error', error.message || 'Erro ao registrar entrada.');
    } finally {
      if (els.entSave) els.entSave.disabled = false;
    }
  }

  async function loadSaidaEstoque(query) {
    if (!urls.estoque || !state.saida.marcaKey || !els.saiEstoqueList) return;
    els.saiEstoqueList.innerHTML = '<span class="loading loading-spinner"></span>';
    els.saiEstoqueEmpty?.classList.add('hidden');
    try {
      const url = new URL(urls.estoque, window.location.origin);
      url.searchParams.set('marca', state.saida.marcaKey);
      url.searchParams.set('limit', String(state.saida.limit));
      url.searchParams.set('offset', String((state.saida.page - 1) * state.saida.limit));
      if (query) url.searchParams.set('q', query);
      const data = await fetchJson(url.toString());
      state.saida.list = Array.isArray(data.items) ? data.items : [];
      state.saida.total = Number(data.total || 0);
      state.saida.pages = Math.max(Math.ceil(state.saida.total / Math.max(state.saida.limit, 1)), 1);
      if (state.saida.page > state.saida.pages) {
        state.saida.page = state.saida.pages;
        return loadSaidaEstoque(query);
      }
      renderSaidaEstoque();
      updateSaidaPagination();
    } catch (error) {
      els.saiEstoqueList.innerHTML = `<div class="alert alert-error">${error.message || 'Erro ao carregar estoque.'}</div>`;
      state.saida.total = 0;
      state.saida.pages = 1;
      updateSaidaPagination();
    }
  }

  function renderSaidaEstoque() {
    if (!els.saiEstoqueList) return;
    els.saiEstoqueList.innerHTML = '';
    const items = Array.isArray(state.saida.list) ? state.saida.list : [];
    els.saiEstoqueEmpty?.classList.toggle('hidden', items.length > 0);
    items.forEach((item) => {
      const subNumber = String(item.sub_number || '');
      const subName = String(item.sub_name || '');
      const partNumber = String(item.part_number || '');
      const partName = String(item.part_name || '');
      const modelo = String(item.modelo || '');
      const row = document.createElement('button');
      row.type = 'button';
      row.className = 'btn h-auto min-h-0 py-3 px-3 justify-start text-left';
      row.innerHTML = `
        <div class="w-full flex items-start gap-3">
          <img src="${esc(cardPhotoUrl(item))}" alt="${esc(subNumber)}" class="w-16 h-16 rounded-lg border border-base-300 object-cover" loading="lazy" onerror="this.onerror=null;this.src='/static/img/brands/chery.png';" />
          <div class="min-w-0 w-full">
            <div class="font-semibold truncate">${esc(subNumber || '-')} - ${esc(subName || '-')}</div>
            <div class="text-[11px] text-base-content/70 truncate mt-1">${esc(partName)} | ${esc(partNumber)}</div>
            <div class="text-[11px] text-base-content/60 truncate">Versão: ${esc(modelo || '-')}</div>
            <div class="text-xs text-base-content/70 truncate mt-1">Qtd: ${esc(item.qtd || 0)} | Endereço: ${esc(item.endereco || '-')}</div>
          </div>
        </div>
      `;
      row.addEventListener('click', () => {
        state.saida.selectedStock = item;
        fillSaidaSummary();
        setSaidaStep('form');
      });
      els.saiEstoqueList.appendChild(row);
    });
  }

  function fillSaidaSummary() {
    const stock = state.saida.selectedStock || {};
    if (els.saiSummaryBrand) els.saiSummaryBrand.textContent = `Marca: ${state.saida.marcaLabel || '-'}`;
    if (els.saiSummarySub) els.saiSummarySub.textContent = `SubParte: ${stock.sub_number || '-'}`;
    if (els.saiSummaryQtd) els.saiSummaryQtd.textContent = `Qtd disponível: ${stock.qtd || 0}`;
    if (els.saiQtd) {
      els.saiQtd.value = '';
      els.saiQtd.max = String(stock.qtd || 0);
    }
    if (els.saiMotivo) els.saiMotivo.value = 'Reparo';
    clearMsg(els.saiMsg);
  }

  async function saveSaida() {
    if (!urls.saida || !state.saida.selectedStock) return;
    clearMsg(els.saiMsg);

    const maxQtd = Number.parseInt(String(state.saida.selectedStock.qtd || 0), 10) || 0;
    const qtd = Number.parseInt(String(els.saiQtd?.value || '0'), 10) || 0;
    const motivo = String(els.saiMotivo?.value || '').trim();

    if (qtd <= 0) {
      showMsg(els.saiMsg, 'Quantidade deve ser maior que zero.', false);
      return;
    }
    if (qtd > maxQtd) {
      showMsg(els.saiMsg, `Quantidade máxima disponível: ${maxQtd}.`, false);
      return;
    }
    if (!motivo) {
      showMsg(els.saiMsg, 'Motivo é obrigatório.', false);
      return;
    }

    const payload = {
      estoque_id: state.saida.selectedStock.estoque_id,
      qtd,
      motivo,
    };

    if (els.saiSave) els.saiSave.disabled = true;
    try {
      const res = await fetch(urls.saida, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        credentials: 'same-origin',
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({ ok: false }));
      if (!res.ok || !data.ok) throw new Error(data.error || `Erro HTTP ${res.status}`);
      showMsg(els.saiMsg, data.message || 'Saída registrada com sucesso.', true);
      showToast('success', data.message || 'Saída registrada com sucesso.');
      await loadSaidaEstoque(String(els.saiSearch?.value || '').trim());
      setSaidaStep('estoque');
    } catch (error) {
      showMsg(els.saiMsg, error.message || 'Erro ao registrar saída.', false);
      showToast('error', error.message || 'Erro ao registrar saída.');
    } finally {
      if (els.saiSave) els.saiSave.disabled = false;
    }
  }

  async function loadHistorico() {
    if (!urls.historico || !els.hisBody) return;
    const query = String(els.hisSearch?.value || '').trim();
    els.hisBody.innerHTML = '<tr><td colspan="9" class="text-center py-6 text-base-content/70">Carregando...</td></tr>';
    try {
      const url = new URL(urls.historico, window.location.origin);
      url.searchParams.set('limit', String(state.historico.limit));
      url.searchParams.set('offset', String((state.historico.page - 1) * state.historico.limit));
      if (query) url.searchParams.set('q', query);

      const data = await fetchJson(url.toString());
      const items = Array.isArray(data.items) ? data.items : [];
      state.historico.total = Number(data.total || 0);
      state.historico.pages = Math.max(Math.ceil(state.historico.total / Math.max(state.historico.limit, 1)), 1);
      if (state.historico.page > state.historico.pages) {
        state.historico.page = state.historico.pages;
        return loadHistorico();
      }
      if (!items.length) {
        els.hisBody.innerHTML = '<tr><td colspan="9" class="text-center py-6 text-base-content/70">Nenhum registro encontrado.</td></tr>';
      } else {
        els.hisBody.innerHTML = items.map((item) => `
          <tr>
            <td>${formatHistoryDate(item.data)}</td>
            <td>${item.tipo || ''}</td>
            <td>${item.part_number || ''}</td>
            <td>${item.sub_number || ''}</td>
            <td>${item.qtd || 0}</td>
            <td>${item.endereco || ''}</td>
            <td>${item.origem || ''}</td>
            <td>${item.motivo || ''}</td>
            <td>${item.colaborador || ''}</td>
          </tr>
        `).join('');
      }
      if (els.hisStatus) {
        const start = state.historico.total > 0 ? ((state.historico.page - 1) * state.historico.limit) + 1 : 0;
        const end = start > 0 ? start + items.length - 1 : 0;
        els.hisStatus.textContent = `${items.length} registro(s) exibido(s). Página ${state.historico.page}/${state.historico.pages} (${start}-${end} de ${state.historico.total}).`;
      }
      updateHistoricoPagination();
    } catch (error) {
      els.hisBody.innerHTML = `<tr><td colspan="9" class="text-center py-6 text-error">${error.message || 'Erro ao carregar histórico.'}</td></tr>`;
      if (els.hisStatus) els.hisStatus.textContent = '';
      state.historico.total = 0;
      state.historico.pages = 1;
      updateHistoricoPagination();
    }
  }

  els.btnEntrada?.addEventListener('click', () => {
    showMain('entrada');
    setEntradaStep('marca');
    clearMsg(els.entMsg);
  });
  els.btnSaida?.addEventListener('click', () => {
    showMain('saida');
    setSaidaStep('marca');
    clearMsg(els.saiMsg);
  });
  els.btnHistorico?.addEventListener('click', () => {
    showMain('historico');
    loadHistorico();
  });

  els.backEntrada?.addEventListener('click', () => showMain('launcher'));
  els.backSaida?.addEventListener('click', () => showMain('launcher'));
  els.backHistorico?.addEventListener('click', () => showMain('launcher'));

  els.entBackSubparte?.addEventListener('click', () => setEntradaStep('marca'));
  els.saiBackEstoque?.addEventListener('click', () => setSaidaStep('marca'));

  if (els.entSearch) {
    let timer = null;
    els.entSearch.addEventListener('input', () => {
      clearTimeout(timer);
      const query = String(els.entSearch?.value || '').trim();
      timer = setTimeout(() => {
        state.entrada.page = 1;
        loadEntradaSubpartes(query);
      }, 250);
    });
  }

  els.entPageSize?.addEventListener('change', () => {
    state.entrada.limit = Number.parseInt(String(els.entPageSize?.value || '12'), 10) || 12;
    state.entrada.page = 1;
    loadEntradaSubpartes(String(els.entSearch?.value || '').trim());
  });
  els.entFirst?.addEventListener('click', () => {
    if (state.entrada.page <= 1) return;
    state.entrada.page = 1;
    loadEntradaSubpartes(String(els.entSearch?.value || '').trim());
  });
  els.entPrev?.addEventListener('click', () => {
    if (state.entrada.page <= 1) return;
    state.entrada.page -= 1;
    loadEntradaSubpartes(String(els.entSearch?.value || '').trim());
  });
  els.entNext?.addEventListener('click', () => {
    if (state.entrada.page >= state.entrada.pages) return;
    state.entrada.page += 1;
    loadEntradaSubpartes(String(els.entSearch?.value || '').trim());
  });
  els.entLast?.addEventListener('click', () => {
    if (state.entrada.page >= state.entrada.pages) return;
    state.entrada.page = state.entrada.pages;
    loadEntradaSubpartes(String(els.entSearch?.value || '').trim());
  });

  if (els.saiSearch) {
    let timer = null;
    els.saiSearch.addEventListener('input', () => {
      clearTimeout(timer);
      const query = String(els.saiSearch?.value || '').trim();
      timer = setTimeout(() => {
        state.saida.page = 1;
        loadSaidaEstoque(query);
      }, 250);
    });
  }

  els.saiPageSize?.addEventListener('change', () => {
    state.saida.limit = Number.parseInt(String(els.saiPageSize?.value || '12'), 10) || 12;
    state.saida.page = 1;
    loadSaidaEstoque(String(els.saiSearch?.value || '').trim());
  });
  els.saiFirst?.addEventListener('click', () => {
    if (state.saida.page <= 1) return;
    state.saida.page = 1;
    loadSaidaEstoque(String(els.saiSearch?.value || '').trim());
  });
  els.saiPrev?.addEventListener('click', () => {
    if (state.saida.page <= 1) return;
    state.saida.page -= 1;
    loadSaidaEstoque(String(els.saiSearch?.value || '').trim());
  });
  els.saiNext?.addEventListener('click', () => {
    if (state.saida.page >= state.saida.pages) return;
    state.saida.page += 1;
    loadSaidaEstoque(String(els.saiSearch?.value || '').trim());
  });
  els.saiLast?.addEventListener('click', () => {
    if (state.saida.page >= state.saida.pages) return;
    state.saida.page = state.saida.pages;
    loadSaidaEstoque(String(els.saiSearch?.value || '').trim());
  });

  if (els.hisSearch) {
    let timer = null;
    els.hisSearch.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        state.historico.page = 1;
        loadHistorico();
      }, 250);
    });
  }

  els.hisPageSize?.addEventListener('change', () => {
    state.historico.limit = Number.parseInt(String(els.hisPageSize?.value || '20'), 10) || 20;
    state.historico.page = 1;
    loadHistorico();
  });
  els.hisFirst?.addEventListener('click', () => {
    if (state.historico.page <= 1) return;
    state.historico.page = 1;
    loadHistorico();
  });
  els.hisPrev?.addEventListener('click', () => {
    if (state.historico.page <= 1) return;
    state.historico.page -= 1;
    loadHistorico();
  });
  els.hisNext?.addEventListener('click', () => {
    if (state.historico.page >= state.historico.pages) return;
    state.historico.page += 1;
    loadHistorico();
  });
  els.hisLast?.addEventListener('click', () => {
    if (state.historico.page >= state.historico.pages) return;
    state.historico.page = state.historico.pages;
    loadHistorico();
  });

  els.entReposBtn?.addEventListener('click', toggleReposicaoChina);
  els.entSave?.addEventListener('click', saveEntrada);
  els.saiSave?.addEventListener('click', saveSaida);

  renderEntradaBrands();
  renderSaidaBrands();
  showMain('launcher');
});
