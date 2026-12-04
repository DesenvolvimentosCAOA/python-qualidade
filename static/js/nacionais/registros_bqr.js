// Nacionais › Controle › Registros de BQR: lista de NBR com filtros no servidor e exportação do mesmo filtro.
(() => {
  const root = document.getElementById('nbr-root');
  if (!root) return;

  const byId = (id) => document.getElementById(id);
  const els = {
    form: byId('nbr-filters'), q: byId('nbr-q'), status: byId('nbr-status'), ano: byId('nbr-ano'), clear: byId('nbr-clear'),
    refresh: byId('nbr-refresh'), exportLink: byId('nbr-export'), tabCount: byId('nbr-tab-count'), summary: byId('nbr-summary'),
    pageSize: byId('nbr-page-size'), prev: byId('nbr-prev'), next: byId('nbr-next'), page: byId('nbr-page'), body: byId('nbr-body'),
  };
  const COLS = 14;
  const state = { items: [], page: 1, request: 0, timer: null, total: 0 };

  const esc = (value) => String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  const fmt = (value) => Number(value || 0).toLocaleString('pt-BR');
  const cell = (value) => {
    const text = String(value == null ? '' : value).trim();
    return text ? esc(text) : '<span class="text-base-content/30">—</span>';
  };
  const messageRow = (html, tone) => `<tr><td colspan="${COLS}" class="py-10 text-center ${tone || 'text-base-content/55'}">${html}</td></tr>`;

  function filterParams() {
    const params = new URLSearchParams();
    if (els.q.value.trim()) params.set('q', els.q.value.trim());
    if (els.status.value) params.set('status', els.status.value);
    if (els.ano.value) params.set('ano', els.ano.value);
    return params;
  }

  function updateExportLink() {
    const url = new URL(root.dataset.exportUrl, window.location.origin);
    url.search = filterParams().toString();
    els.exportLink.href = url.pathname + url.search;
    const disabled = state.total === 0;
    els.exportLink.classList.toggle('btn-disabled', disabled);
    els.exportLink.setAttribute('aria-disabled', disabled ? 'true' : 'false');
    els.exportLink.querySelector('span').textContent = state.total ? `Exportar XLSX (${fmt(state.total)})` : 'Exportar XLSX';
  }

  function render() {
    const perPage = Number(els.pageSize.value || 50);
    const pages = Math.max(1, Math.ceil(state.items.length / perPage));
    state.page = Math.min(Math.max(1, state.page), pages);
    els.page.textContent = `${state.page} / ${pages}`;
    els.prev.disabled = state.page <= 1;
    els.next.disabled = state.page >= pages;
    const rows = state.items.slice((state.page - 1) * perPage, state.page * perPage);
    if (!rows.length) {
      const filtered = filterParams().toString();
      els.body.innerHTML = messageRow(filtered ? 'Nenhum BQR nacional corresponde aos filtros.' : 'Nenhum BQR nacional (NBR) lançado ainda.');
      return;
    }
    els.body.innerHTML = rows.map((item) => {
      const cancelled = item.status === 'CANCELADO';
      const status = cancelled
        ? '<span class="badge badge-sm badge-ghost">Cancelado</span>'
        : '<span class="badge badge-sm badge-success badge-outline">Ativo</span>';
      const falha = item.grupo_falha || item.modo_falha
        ? `${cell(item.grupo_falha)}<br><span class="text-base-content/55">${cell(item.modo_falha)}</span>`
        : cell('');
      return `
        <tr class="${cancelled ? 'is-cancelled' : ''}" data-bqr="${esc(item.bqr)}">
          <td class="nbr-bqr font-mono"><button type="button" class="nbr-open" data-open-bqr="${esc(item.bqr)}" aria-label="${esc(item.bqr)}: ver informações e evidências">${esc(item.bqr)}</button>${item.fonte === 'Arquivo' ? ' <span class="badge badge-xs badge-ghost" title="Registro em id_ckd_arquivo">arquivo</span>' : ''}</td>
          <td class="tabular-nums">${cell(item.data)}</td>
          <td>${status}</td>
          <td class="nbr-wrap">${cell(item.modelo)}</td>
          <td class="font-mono text-xs">${cell(item.part_number)}</td>
          <td class="nbr-wrap">${cell(item.part_name)}</td>
          <td class="text-right font-semibold tabular-nums">${cell(item.qtde)}</td>
          <td class="font-mono text-xs">${cell(item.lote)}</td>
          <td>${cell(item.origem)}</td>
          <td class="nbr-wrap">${falha}</td>
          <td class="nbr-wrap">${cell(item.local_problema)}</td>
          <td>${cell(item.predio)}</td>
          <td class="nbr-clip" title="${esc(item.descricao_problema || '')}"><span>${cell(item.descricao_problema)}</span></td>
          <td class="nbr-wrap">${cell(item.colaborador)}</td>
        </tr>`;
    }).join('');
  }

  function fillYears(years) {
    const current = els.ano.value;
    els.ano.replaceChildren(new Option('Todos', ''), ...years.map((year) => new Option(year, year)));
    if (years.includes(current)) els.ano.value = current;
  }

  async function load() {
    const url = new URL(root.dataset.dataUrl, window.location.origin);
    url.search = filterParams().toString();
    const request = ++state.request;
    els.summary.textContent = 'Carregando...';
    els.body.innerHTML = messageRow('<span class="loading loading-spinner loading-sm"></span> Carregando BQRs nacionais...');
    try {
      const response = await fetch(url, { headers: { Accept: 'application/json' } });
      if (!(response.headers.get('content-type') || '').includes('application/json')) {
        throw new Error(response.redirected ? 'Sessão expirada. Recarregue a página.' : `Resposta inesperada do servidor (${response.status}).`);
      }
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Falha ao carregar os BQRs nacionais.');
      if (request !== state.request) return;
      state.items = payload.items || [];
      state.total = Number(payload.total || 0);
      state.page = 1;
      fillYears(payload.anos || []);
      els.tabCount.textContent = fmt(payload.total_geral);
      els.summary.innerHTML = `<strong>${fmt(state.total)}</strong> de ${fmt(payload.total_geral)} NBR · `
        + `<span class="text-success">${fmt(payload.ativos)} ativos</span> · ${fmt(payload.cancelados)} cancelados`;
      render();
    } catch (error) {
      if (request !== state.request) return;
      state.items = [];
      state.total = 0;
      els.summary.textContent = '—';
      els.body.innerHTML = messageRow(`<i class="bi bi-exclamation-triangle" aria-hidden="true"></i> ${esc(error.message)}`, 'text-error');
    }
    updateExportLink();
  }

  const reload = () => { window.clearTimeout(state.timer); load(); };
  els.q.addEventListener('input', () => { window.clearTimeout(state.timer); state.timer = window.setTimeout(load, 300); });
  [els.status, els.ano].forEach((field) => field.addEventListener('change', reload));
  els.form.addEventListener('submit', (event) => { event.preventDefault(); reload(); });
  els.clear.addEventListener('click', () => { els.q.value = ''; els.status.value = ''; els.ano.value = ''; reload(); });
  els.refresh.addEventListener('click', reload);
  els.pageSize.addEventListener('change', () => { state.page = 1; render(); });
  els.prev.addEventListener('click', () => { state.page -= 1; render(); });
  els.next.addEventListener('click', () => { state.page += 1; render(); });
  els.exportLink.addEventListener('click', (event) => {
    if (els.exportLink.getAttribute('aria-disabled') === 'true') { event.preventDefault(); return; }
    if (typeof window.showToast === 'function') window.showToast('success', `Gerando XLSX com ${fmt(state.total)} registro(s)...`, 2500);
  });

  /* ---------------------------------------------------------- Card do BQR */
  const modal = {
    dialog: byId('nbr-modal'), title: byId('nbr-modal-title'), sub: byId('nbr-modal-sub'), status: byId('nbr-modal-status'),
    tabs: Array.from(document.querySelectorAll('#nbr-modal [role="tab"]')), scroll: byId('nbr-modal-scroll'),
    info: byId('nbr-pane-info'), evid: byId('nbr-pane-evid'), count: byId('nbr-evid-count'), folder: byId('nbr-modal-folder'),
    zip: byId('nbr-zip'), viewer: byId('nbr-viewer'), viewerName: byId('nbr-viewer-name'), viewerPos: byId('nbr-viewer-pos'),
    viewerStage: byId('nbr-viewer-stage'), viewerOpen: byId('nbr-viewer-open'), viewerPrev: byId('nbr-viewer-prev'),
    viewerNext: byId('nbr-viewer-next'), viewerClose: byId('nbr-viewer-close'),
  };
  const card = { bqr: '', token: 0, media: [], index: -1, observer: null };
  // No máximo 3 imagens baixando ao mesmo tempo: não ocupa todas as threads do servidor.
  const images = { queue: [], active: new Set(), max: 3 };

  const urlFor = (template, bqr) => template.replace('__BQR__', encodeURIComponent(bqr));

  function displayDateTime(value) {
    const match = String(value || '').match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/);
    return match ? `${match[3]}/${match[2]}/${match[1]} ${match[4]}:${match[5]}` : String(value || '');
  }

  function statusBadge(status) {
    return status === 'CANCELADO'
      ? '<span class="badge badge-ghost">Cancelado</span>'
      : '<span class="badge badge-success badge-outline">Ativo</span>';
  }

  function field(label, value, wide) {
    return `<div class="nbr-field${wide ? ' is-wide' : ''}"><dt>${esc(label)}</dt><dd>${cell(value)}</dd></div>`;
  }

  function renderInfo(record) {
    const cancelled = record.status === 'CANCELADO';
    const sections = [
      ['Identificação', [
        ['BQR', record.bqr], ['Data', record.data], ['Tipo', record.tipo_id], ['Colaborador', record.colaborador],
        ['Emitido em', displayDateTime(record.emitted_at)],
        ...(cancelled ? [['Cancelado em', displayDateTime(record.cancelado_em)], ['Cancelado por', record.cancelado_por]] : []),
      ]],
      ['Peça', [
        ['Modelo', record.modelo], ['Part Number', record.part_number], ['Part Name', record.part_name],
        ['Qtde', record.qtde], ['Lote', record.lote], ['Lote Case', record.lote_case],
      ]],
      ['Falha', [
        ['Origem', record.origem], ['Grupo de falha', record.grupo_falha], ['Modo de falha', record.modo_falha],
        ['Local do problema', record.local_problema], ['Prédio', record.predio],
        ['Teste ABA', record.teste_aba], ['Resultado ABA', record.resultado_aba],
      ]],
    ];
    const texts = [
      ['Descrição do problema', record.descricao_problema], ['Diferença OK/NG', record.diferenca_okng],
      ['Contenção', record.contencao], ['Reparo', record.reparo], ['Impacto', record.impacto],
    ];
    modal.info.innerHTML = sections.map(([title, fields]) => `
        <div class="nbr-info-section"><h3>${esc(title)}</h3>
          <dl class="nbr-info-grid">${fields.map(([label, value]) => field(label, value)).join('')}</dl>
        </div>`).join('')
      + `<div class="nbr-info-section"><h3>Descrição e tratativa</h3>
          <dl class="nbr-info-grid">${texts.map(([label, value]) => field(label, value, true)).join('')}</dl></div>`;
  }

  function resetImages() {
    images.queue.length = 0;
    images.active.forEach((img) => img.removeAttribute('src'));  // cancela downloads em andamento
    images.active.clear();
    if (card.observer) card.observer.disconnect();
  }

  function pumpImages() {
    while (images.active.size < images.max && images.queue.length) {
      const img = images.queue.shift();
      if (!img.isConnected || img.getAttribute('src')) continue;
      images.active.add(img);
      const done = () => { images.active.delete(img); pumpImages(); };
      img.addEventListener('load', () => { img.classList.add('is-loaded'); done(); }, { once: true });
      img.addEventListener('error', () => {
        // Fallback: a miniatura vira um bloco de arquivo, sem ícone sobre a imagem quebrada.
        const media = img.parentElement;
        if (media) media.innerHTML = '<i class="bi bi-file-earmark-image text-3xl text-base-content/35" aria-hidden="true"></i>';
        done();
      }, { once: true });
      img.src = img.dataset.src;
    }
  }

  function watchImages() {
    if (card.observer) card.observer.disconnect();
    card.observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        card.observer.unobserve(entry.target);
        images.queue.push(entry.target);
      });
      pumpImages();
    }, { root: modal.scroll, rootMargin: '200px' });
    modal.evid.querySelectorAll('img[data-src]').forEach((img) => card.observer.observe(img));
  }

  function mediaTile(item, index) {
    const icon = item.kind === 'video' ? 'bi-play-circle' : 'bi-file-earmark';
    const media = item.kind === 'image'
      ? `<img data-src="${esc(item.url)}" alt="${esc(item.name)}" decoding="async">`
      : `<i class="bi ${icon} text-3xl text-base-content/45" aria-hidden="true"></i>`;
    return `
      <button type="button" class="nbr-thumb" data-media-index="${index}" title="${esc(item.name)}">
        <span class="nbr-thumb-media">${media}</span>
        <span class="nbr-thumb-name"><span class="block truncate font-medium">${esc(item.name)}</span>
          <span class="text-base-content/50">${esc(item.size)}${item.kind === 'video' ? ' · vídeo' : ''}</span></span>
      </button>`;
  }

  function renderEvidence(payload) {
    card.media = [];
    const groups = (payload.groups || []).filter((group) => group.count);
    modal.count.textContent = fmt(payload.total);
    modal.count.className = `badge badge-sm ${payload.total ? 'badge-primary' : 'badge-ghost'}`;
    modal.folder.textContent = payload.pasta ? `Pasta: ${payload.pasta}` : '';
    modal.folder.title = modal.folder.textContent;
    setZip(payload.zip_url, payload.total, payload.total_size);
    if (!groups.length) {
      modal.evid.innerHTML = `
        <div class="rounded-lg border border-dashed border-base-300 p-8 text-center text-sm text-base-content/60">
          <i class="bi bi-folder2-open text-2xl" aria-hidden="true"></i>
          <p class="mt-2">Nenhuma evidência encontrada para este BQR.</p>
          <p class="mt-1 text-xs">As evidências são enviadas em SQE › Reclamações.</p>
        </div>`;
      return;
    }
    modal.evid.innerHTML = `<p class="text-sm text-base-content/60">${fmt(payload.total)} arquivo(s) · ${esc(payload.total_size)}</p>`
      + '<div class="nbr-evid-groups">' + groups.map((group) => {
        const tiles = group.items.map((item) => { card.media.push(item); return mediaTile(item, card.media.length - 1); }).join('');
        return `<div class="nbr-evid-group"><h3 class="mb-2 text-xs font-bold uppercase tracking-[0.08em] text-base-content/50">${esc(group.label)}
            <span class="badge badge-sm badge-ghost ml-1">${fmt(group.count)}</span></h3>
            <div class="nbr-evid-grid">${tiles}</div></div>`;
      }).join('') + '</div>';
    if (!modal.evid.classList.contains('hidden')) watchImages();
  }

  function setZip(url, total, size) {
    const enabled = Boolean(url && total);
    modal.zip.href = enabled ? url : '#';
    modal.zip.classList.toggle('btn-disabled', !enabled);
    modal.zip.setAttribute('aria-disabled', enabled ? 'false' : 'true');
    const label = enabled ? `Baixar evidências (.zip · ${size})` : 'Baixar evidências (.zip)';
    modal.zip.querySelector('span').textContent = label;
    modal.zip.setAttribute('aria-label', enabled ? `${label} de ${card.bqr}` : 'Sem evidências para baixar');
  }

  function selectPane(pane) {
    modal.tabs.forEach((tab) => {
      const on = tab.dataset.pane === pane;
      tab.setAttribute('aria-selected', on ? 'true' : 'false');
      tab.tabIndex = on ? 0 : -1;
    });
    modal.info.classList.toggle('hidden', pane !== 'info');
    modal.evid.classList.toggle('hidden', pane !== 'evid');
    modal.scroll.scrollTop = 0;
    if (pane === 'evid') watchImages();
  }

  async function getJson(url) {
    const response = await fetch(url, { headers: { Accept: 'application/json' } });
    if (!(response.headers.get('content-type') || '').includes('application/json')) {
      throw new Error(response.redirected ? 'Sessão expirada. Recarregue a página.' : `Resposta inesperada do servidor (${response.status}).`);
    }
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || `Falha na requisição (${response.status}).`);
    return payload;
  }

  async function openCard(bqr) {
    const token = ++card.token;
    card.bqr = bqr;
    resetImages();
    closeViewer();
    const row = state.items.find((item) => item.bqr === bqr) || {};
    modal.title.textContent = bqr;
    modal.sub.textContent = [row.part_number, row.part_name].filter(Boolean).join(' · ');
    modal.status.innerHTML = row.status ? statusBadge(row.status) : '';
    modal.info.innerHTML = '<p class="py-10 text-center text-sm text-base-content/55"><span class="loading loading-spinner loading-sm"></span> Carregando informações...</p>';
    modal.evid.innerHTML = '<p class="py-10 text-center text-sm text-base-content/55"><span class="loading loading-spinner loading-sm"></span> Procurando evidências...</p>';
    modal.count.textContent = '…';
    modal.count.className = 'badge badge-sm badge-ghost';
    modal.folder.textContent = '';
    setZip('', 0, '');
    selectPane('info');
    if (!modal.dialog.open) modal.dialog.showModal();

    const failure = (target, error) => {
      target.innerHTML = `<p class="py-10 text-center text-sm text-error"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i> ${esc(error.message)}</p>`;
    };
    getJson(urlFor(root.dataset.detailUrl, bqr)).then((payload) => {
      if (token !== card.token) return;
      const record = payload.record || {};
      modal.sub.textContent = [record.part_number, record.part_name].filter(Boolean).join(' · ');
      modal.status.innerHTML = statusBadge(record.status);
      renderInfo(record);
    }).catch((error) => { if (token === card.token) failure(modal.info, error); });
    getJson(urlFor(root.dataset.evidenceUrl, bqr)).then((payload) => {
      if (token === card.token) renderEvidence(payload);
    }).catch((error) => {
      if (token !== card.token) return;
      modal.count.textContent = '!';
      failure(modal.evid, error);
    });
  }

  function showMedia(index) {
    const item = card.media[index];
    if (!item) return;
    card.index = index;
    modal.viewerName.textContent = item.name;
    modal.viewerPos.textContent = `${index + 1} / ${card.media.length}`;
    modal.viewerOpen.href = item.url;
    modal.viewerPrev.disabled = index <= 0;
    modal.viewerNext.disabled = index >= card.media.length - 1;
    modal.viewerStage.replaceChildren();
    if (item.kind === 'image') {
      const img = document.createElement('img');
      img.alt = item.name;
      img.src = item.url;
      modal.viewerStage.append(img);
    } else if (item.kind === 'video') {
      // Sem preload: o vídeo só é baixado (em partes, via Range) quando o usuário der play.
      const video = document.createElement('video');
      video.controls = true;
      video.preload = 'none';
      video.src = item.url;
      modal.viewerStage.append(video);
    } else {
      modal.viewerStage.innerHTML = `<div class="text-center text-sm text-white/80">
          <i class="bi bi-file-earmark text-4xl" aria-hidden="true"></i>
          <p class="mt-2">Pré-visualização indisponível para este tipo de arquivo.</p>
          <a class="btn btn-sm btn-primary mt-3" href="${esc(item.url)}">Baixar arquivo</a></div>`;
    }
    modal.viewer.classList.remove('hidden');
    modal.viewer.classList.add('flex');
    modal.viewerClose.focus();
  }

  function closeViewer() {
    if (modal.viewer.classList.contains('hidden')) return false;
    modal.viewerStage.querySelectorAll('video').forEach((video) => { video.pause(); video.removeAttribute('src'); video.load(); });
    modal.viewerStage.replaceChildren();
    modal.viewer.classList.add('hidden');
    modal.viewer.classList.remove('flex');
    const tile = modal.evid.querySelector(`[data-media-index="${card.index}"]`);
    if (tile) tile.focus();
    return true;
  }

  els.body.addEventListener('click', (event) => {
    const target = event.target.closest('[data-open-bqr]') || event.target.closest('tr[data-bqr]');
    if (target) openCard(target.dataset.openBqr || target.dataset.bqr);
  });
  modal.tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => selectPane(tab.dataset.pane));
    tab.addEventListener('keydown', (event) => {
      if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
      const next = modal.tabs[(index + 1) % modal.tabs.length];
      next.focus();
      selectPane(next.dataset.pane);
    });
  });
  modal.evid.addEventListener('click', (event) => {
    const tile = event.target.closest('[data-media-index]');
    if (tile) showMedia(Number(tile.dataset.mediaIndex));
  });
  modal.viewerPrev.addEventListener('click', () => showMedia(card.index - 1));
  modal.viewerNext.addEventListener('click', () => showMedia(card.index + 1));
  modal.viewerClose.addEventListener('click', closeViewer);
  modal.viewer.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowLeft' && !modal.viewerPrev.disabled) showMedia(card.index - 1);
    if (event.key === 'ArrowRight' && !modal.viewerNext.disabled) showMedia(card.index + 1);
  });
  // Esc com o visualizador aberto volta para a lista em vez de fechar o card. O keydown é tratado antes
  // do "cancel" do <dialog>, cujo preventDefault o Chrome pode ignorar.
  modal.dialog.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && closeViewer()) { event.preventDefault(); event.stopPropagation(); }
  }, true);
  modal.dialog.addEventListener('cancel', (event) => { if (closeViewer()) event.preventDefault(); });
  modal.dialog.addEventListener('close', () => { card.token += 1; resetImages(); closeViewer(); });
  modal.dialog.querySelectorAll('[data-nbr-close]').forEach((button) => button.addEventListener('click', () => modal.dialog.close()));
  modal.zip.addEventListener('click', (event) => {
    if (modal.zip.getAttribute('aria-disabled') === 'true') { event.preventDefault(); return; }
    if (typeof window.showToast === 'function') window.showToast('success', 'Preparando o ZIP das evidências...', 2500);
  });

  load();
})();
