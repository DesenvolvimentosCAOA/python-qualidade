// Mapa CAOA Montadora: desenho SVG próprio (sem serviço de mapas) com seleção e edição de prédios.
(() => {
  const root = document.getElementById('plant-root');
  if (!root) return;

  const SVG_NS = 'http://www.w3.org/2000/svg';
  const byId = (id) => document.getElementById(id);
  const els = {
    stage: byId('plant-stage'), svg: byId('plant-svg'), elements: byId('plant-elements'), labels: byId('plant-labels'),
    draft: byId('plant-draft'), handles: byId('plant-handles'), tooltip: byId('plant-tooltip'), loading: byId('plant-loading'),
    tools: byId('plant-tools'), editToggle: byId('plant-edit-toggle'), editHint: byId('plant-edit-hint'), reset: byId('plant-reset'),
    exportBtn: byId('plant-export'), list: byId('plant-list'), count: byId('plant-count'), search: byId('plant-search'),
    categoryFilter: byId('plant-category-filter'), form: byId('plant-form'), formKicker: byId('plant-form-kicker'),
    formMeta: byId('plant-form-meta'), formClose: byId('plant-form-close'), formCancel: byId('plant-form-cancel'),
    formDelete: byId('plant-form-delete'), formSave: byId('plant-form-save'),
  };
  const canEdit = root.dataset.canEdit === 'true';
  const categories = JSON.parse(root.dataset.categories || '[]');
  const categoryColors = JSON.parse(root.dataset.categoryColors || '{}');
  const [baseX, baseY, baseW, baseH] = root.dataset.viewbox.split(' ').map(Number);
  const state = {
    elements: [], selectedId: null, editing: false, tool: 'select',
    view: { x: baseX, y: baseY, w: baseW, h: baseH },
    draft: null, // { kind: 'polygon'|'point', pts: [[x,y]], closed: bool }
    drag: null, // { mode, start, ... }
  };

  // ----- Utilidades -----

  const escapeHtml = (value) => String(value ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
  const toast = (kind, message) => {
    if (typeof window.showToast === 'function') window.showToast(kind, message, kind === 'error' ? 6000 : 3000);
  };
  const confirmAction = async (message) => (typeof window.confirmDialog === 'function' ? window.confirmDialog(message) : false);
  const safeColor = (value) => (/^#[0-9a-f]{6}$/i.test(String(value || '')) ? value : '#5b7fb8');
  const darken = (hex, amount = 0.35) => {
    const value = parseInt(safeColor(hex).slice(1), 16);
    const channel = (shift) => Math.round(((value >> shift) & 255) * (1 - amount));
    return `rgb(${channel(16)}, ${channel(8)}, ${channel(0)})`;
  };
  const make = (tag, attrs = {}) => {
    const node = document.createElementNS(SVG_NS, tag);
    Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
    return node;
  };
  const pointsAttr = (pts) => pts.map(([x, y]) => `${x},${y}`).join(' ');
  const round1 = (value) => Math.round(value * 10) / 10;
  const polygonArea = (pts) => Math.abs(pts.reduce((sum, [x1, y1], i) => {
    const [x2, y2] = pts[(i + 1) % pts.length];
    return sum + (x1 * y2 - x2 * y1);
  }, 0) / 2);
  const centroid = (pts) => {
    const area = pts.reduce((sum, [x1, y1], i) => { const [x2, y2] = pts[(i + 1) % pts.length]; return sum + (x1 * y2 - x2 * y1); }, 0) / 2;
    if (Math.abs(area) < 1e-6) return [pts.reduce((s, p) => s + p[0], 0) / pts.length, pts.reduce((s, p) => s + p[1], 0) / pts.length];
    let cx = 0; let cy = 0;
    pts.forEach(([x1, y1], i) => { const [x2, y2] = pts[(i + 1) % pts.length]; const f = x1 * y2 - x2 * y1; cx += (x1 + x2) * f; cy += (y1 + y2) * f; });
    return [cx / (6 * area), cy / (6 * area)];
  };
  const findElement = (id) => state.elements.find((item) => item.id === id) || null;

  async function requestJson(url, options = {}) {
    const response = await fetch(url, { ...options, headers: { Accept: 'application/json', ...(options.headers || {}) } });
    const isJson = (response.headers.get('content-type') || '').includes('application/json');
    const data = isJson ? await response.json().catch(() => ({})) : {};
    if (!isJson) throw new Error(response.status === 403 ? 'Você não possui permissão para esta operação.' : 'Resposta inesperada do servidor.');
    if (!response.ok || !data.ok) throw new Error(data.error || 'Não foi possível concluir a operação.');
    return data;
  }
  const elementUrl = (id) => `${root.dataset.createUrl}/${encodeURIComponent(id)}`;

  // ----- Vista (zoom e arraste) -----

  function applyView() {
    const { x, y, w, h } = state.view;
    els.svg.setAttribute('viewBox', `${x} ${y} ${w} ${h}`);
    renderLabels();
    renderHandles();
  }
  const unitsPerPixel = () => {
    const rect = els.svg.getBoundingClientRect();
    return Math.max(state.view.w / Math.max(rect.width, 1), state.view.h / Math.max(rect.height, 1));
  };
  function toSvgPoint(event) {
    const point = els.svg.createSVGPoint();
    point.x = event.clientX; point.y = event.clientY;
    const local = point.matrixTransform(els.svg.getScreenCTM().inverse());
    return [local.x, local.y];
  }
  function zoomAt(factor, [cx, cy]) {
    const view = state.view;
    const minW = 60; const maxW = baseW * 2.5;
    const newW = Math.min(maxW, Math.max(minW, view.w * factor));
    const scale = newW / view.w;
    state.view = { x: cx - (cx - view.x) * scale, y: cy - (cy - view.y) * scale, w: newW, h: view.h * scale };
    applyView();
  }
  const fitView = () => { state.view = { x: baseX, y: baseY, w: baseW, h: baseH }; applyView(); };

  els.svg.addEventListener('wheel', (event) => {
    event.preventDefault();
    zoomAt(event.deltaY > 0 ? 1.18 : 1 / 1.18, toSvgPoint(event));
  }, { passive: false });
  document.querySelectorAll('[data-zoom]').forEach((button) => button.addEventListener('click', () => {
    const mode = button.dataset.zoom;
    if (mode === 'fit') { fitView(); return; }
    const { x, y, w, h } = state.view;
    zoomAt(mode === 'in' ? 1 / 1.4 : 1.4, [x + w / 2, y + h / 2]);
  }));

  // ----- Desenho dos elementos -----

  function renderElements() {
    els.elements.replaceChildren();
    const query = els.search.value.trim().toLocaleLowerCase('pt-BR');
    const category = els.categoryFilter.value;
    const order = (item) => (item.categoria === 'Pátio' ? 0 : item.categoria === 'Área' ? 1 : item.geometria.type === 'Point' ? 3 : 2);
    [...state.elements].sort((a, b) => order(a) - order(b)).forEach((item) => {
      const color = safeColor(item.cor);
      const matches = (!category || item.categoria === category)
        && (!query || `${item.codigo} ${item.nome}`.toLocaleLowerCase('pt-BR').includes(query));
      let node;
      if (item.geometria.type === 'Point') {
        const [x, y] = item.geometria.coordinates;
        node = make('circle', { cx: x, cy: y, r: 7, fill: color, stroke: '#ffffff', 'stroke-width': 2 });
      } else {
        node = make('polygon', { points: pointsAttr(item.geometria.coordinates), fill: color, stroke: darken(color), 'fill-opacity': item.categoria === 'Pátio' ? 0.75 : 0.92 });
      }
      node.classList.add('plant-element');
      node.classList.toggle('is-selected', item.id === state.selectedId);
      node.classList.toggle('is-dimmed', !matches);
      node.dataset.id = String(item.id);
      els.elements.appendChild(node);
    });
    renderLabels();
    renderHandles();
  }

  function renderLabels() {
    els.labels.replaceChildren();
    const upp = unitsPerPixel();
    els.labels.setAttribute('font-size', String(11 * upp));
    state.elements.forEach((item) => {
      if (!item.codigo || item.geometria.type !== 'Polygon') return;
      const pts = item.geometria.coordinates;
      const xs = pts.map((p) => p[0]); const ys = pts.map((p) => p[1]);
      const widthPx = (Math.max(...xs) - Math.min(...xs)) / upp;
      const heightPx = (Math.max(...ys) - Math.min(...ys)) / upp;
      if (Math.min(widthPx, heightPx) < 22 && item.id !== state.selectedId) return;
      const [cx, cy] = centroid(pts);
      const text = make('text', { x: cx, y: cy, class: 'plant-code', 'stroke-width': String(2.5 * upp) });
      text.textContent = item.codigo;
      els.labels.appendChild(text);
    });
  }

  function renderHandles() {
    els.handles.replaceChildren();
    const item = findElement(state.selectedId);
    if (!state.editing || state.tool !== 'select' || !item || item.geometria.type !== 'Polygon') return;
    const upp = unitsPerPixel();
    const pts = item.geometria.coordinates;
    pts.forEach(([x, y], index) => {
      const [nx, ny] = pts[(index + 1) % pts.length];
      const mid = make('circle', { cx: (x + nx) / 2, cy: (y + ny) / 2, r: 4 * upp, class: 'plant-handle is-mid' });
      mid.dataset.mid = String(index);
      els.handles.appendChild(mid);
    });
    pts.forEach(([x, y], index) => {
      const handle = make('circle', { cx: x, cy: y, r: 5.5 * upp, class: 'plant-handle' });
      handle.dataset.handle = String(index);
      els.handles.appendChild(handle);
    });
  }

  function renderDraft(cursor = null) {
    els.draft.replaceChildren();
    if (!state.draft) return;
    const upp = unitsPerPixel();
    const pts = state.draft.pts;
    if (state.draft.kind === 'point') {
      const [x, y] = pts[0];
      els.draft.appendChild(make('circle', { cx: x, cy: y, r: 7, fill: categoryColors.Ponto || '#e11d48', stroke: '#fff', 'stroke-width': 2 }));
      return;
    }
    const line = cursor && !state.draft.closed ? [...pts, cursor] : pts;
    els.draft.appendChild(make(state.draft.closed ? 'polygon' : 'polyline', {
      points: pointsAttr(line), fill: state.draft.closed ? 'rgba(37,99,235,.25)' : 'none',
      stroke: '#2563eb', 'stroke-width': 2, 'stroke-dasharray': '6 4', 'vector-effect': 'non-scaling-stroke',
    }));
    pts.forEach(([x, y], index) => {
      els.draft.appendChild(make('circle', {
        cx: x, cy: y, r: (index === 0 ? 6 : 4) * upp, fill: index === 0 ? '#2563eb' : '#fff', stroke: '#2563eb', 'stroke-width': 2, 'vector-effect': 'non-scaling-stroke',
      }));
    });
  }

  // ----- Lista e formulário -----

  function renderList() {
    const query = els.search.value.trim().toLocaleLowerCase('pt-BR');
    const category = els.categoryFilter.value;
    const items = state.elements
      .filter((item) => (!category || item.categoria === category)
        && (!query || `${item.codigo} ${item.nome}`.toLocaleLowerCase('pt-BR').includes(query)))
      .sort((a, b) => (a.codigo || 'ZZZ').localeCompare(b.codigo || 'ZZZ', 'pt-BR', { numeric: true }) || a.nome.localeCompare(b.nome, 'pt-BR'));
    els.count.textContent = String(state.elements.length);
    els.list.innerHTML = items.length ? items.map((item) => `
      <button type="button" class="plant-row" data-element-id="${item.id}" aria-current="${item.id === state.selectedId}">
        <span class="plant-swatch" style="background:${safeColor(item.cor)}"></span>
        <span class="w-10 shrink-0 font-mono text-xs font-bold text-base-content/60">${escapeHtml(item.codigo || '—')}</span>
        <span class="min-w-0 flex-1"><span class="block truncate text-sm font-semibold">${escapeHtml(item.nome)}</span>
        <span class="block truncate text-xs text-base-content/50">${escapeHtml(item.categoria)}</span></span>
      </button>`).join('')
      : '<p class="p-6 text-center text-sm text-base-content/55">Nenhum elemento corresponde à busca.</p>';
  }

  function formatDate(value) {
    const match = String(value || '').match(/^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})/);
    return match ? `${match[3]}/${match[2]}/${match[1]} ${match[4]}:${match[5]}` : '';
  }

  function fillForm(item, { isNew = false } = {}) {
    const form = els.form.elements;
    form.codigo.value = item.codigo || '';
    form.nome.value = item.nome || '';
    form.categoria.value = categories.includes(item.categoria) ? item.categoria : categories[0];
    form.cor.value = safeColor(item.cor || categoryColors[item.categoria]);
    form.descricao.value = item.descricao || '';
    els.formKicker.textContent = isNew ? 'Novo elemento' : `${item.categoria}${item.codigo ? ` · ${item.codigo}` : ''}`;
    const area = item.geometria?.type === 'Polygon' ? ` · ${Math.round(polygonArea(item.geometria.coordinates)).toLocaleString('pt-BR')} m²` : '';
    els.formMeta.textContent = isNew ? 'Preencha e salve para adicionar ao mapa.'
      : `${item.atualizado_em ? `Atualizado em ${formatDate(item.atualizado_em)} por ${item.atualizado_por || '-'}` : ''}${area}`;
    const editable = canEdit && (state.editing || isNew);
    ['codigo', 'nome', 'categoria', 'cor', 'descricao'].forEach((name) => { form[name].disabled = !editable; });
    els.formSave.classList.toggle('hidden', !editable);
    els.formDelete.classList.toggle('hidden', !editable || isNew);
    els.formCancel.classList.toggle('hidden', !isNew);
    els.form.classList.remove('hidden');
  }

  function select(id, { focus = false } = {}) {
    if (state.draft) cancelDraft();
    state.selectedId = id;
    const item = findElement(id);
    if (item) {
      fillForm(item);
      if (focus) focusOn(item);
      root.dispatchEvent(new CustomEvent('caoa:planta:selecao', { bubbles: true, detail: { id: item.id, codigo: item.codigo, nome: item.nome, categoria: item.categoria } }));
    } else {
      els.form.classList.add('hidden');
    }
    renderElements();
    renderList();
    els.list.querySelector(`[data-element-id="${id}"]`)?.scrollIntoView({ block: 'nearest' });
  }

  function focusOn(item) {
    const pts = item.geometria.type === 'Point' ? [item.geometria.coordinates] : item.geometria.coordinates;
    const xs = pts.map((p) => p[0]); const ys = pts.map((p) => p[1]);
    const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const pad = 60;
    const w = Math.max(maxX - minX + pad * 2, 220);
    const h = Math.max(maxY - minY + pad * 2, 220);
    const ratio = baseH / baseW;
    const width = Math.max(w, h / ratio);
    state.view = { x: (minX + maxX) / 2 - width / 2, y: (minY + maxY) / 2 - (width * ratio) / 2, w: width, h: width * ratio };
    applyView();
  }

  function closeForm() {
    if (state.draft) cancelDraft();
    state.selectedId = null;
    els.form.classList.add('hidden');
    renderElements();
    renderList();
  }

  // ----- Ferramentas de edição -----

  function setEditing(active) {
    state.editing = active;
    els.tools.classList.toggle('hidden', !active);
    els.editHint.classList.toggle('hidden', !active);
    setTool('select');
    const item = findElement(state.selectedId);
    if (item) fillForm(item);
  }

  function setTool(tool) {
    if (state.draft) cancelDraft();
    state.tool = tool;
    document.querySelectorAll('[data-tool]').forEach((button) => button.setAttribute('aria-pressed', button.dataset.tool === tool ? 'true' : 'false'));
    els.stage.classList.toggle('is-drawing', state.editing && tool !== 'select');
    renderHandles();
  }

  function cancelDraft() {
    state.draft = null;
    renderDraft();
    if (els.formCancel && !els.formCancel.classList.contains('hidden')) els.form.classList.add('hidden');
  }

  function finishPolygon() {
    if (!state.draft || state.draft.kind !== 'polygon') return;
    if (state.draft.pts.length < 3) { toast('warning', 'Marque pelo menos 3 cantos.'); return; }
    state.draft.closed = true;
    renderDraft();
    state.selectedId = null;
    renderElements();
    fillForm({ categoria: 'Prédio', cor: categoryColors['Prédio'], nome: '', codigo: '', descricao: '', geometria: { type: 'Polygon', coordinates: state.draft.pts } }, { isNew: true });
    window.setTimeout(() => els.form.elements.nome.focus(), 0);
  }

  async function saveGeometry(item, previous) {
    try {
      const data = await requestJson(elementUrl(item.id), {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ geometria: item.geometria }),
      });
      Object.assign(item, data.elemento);
      fillForm(item);
    } catch (error) {
      item.geometria = previous;
      toast('error', `${error.message} A forma anterior foi restaurada.`);
    }
    renderElements();
  }

  // ----- Interação com o ponteiro -----

  els.svg.addEventListener('pointerdown', (event) => {
    if (event.button !== 0) return;
    const point = toSvgPoint(event);
    const handle = event.target.closest('[data-handle]');
    const mid = event.target.closest('[data-mid]');
    const shape = event.target.closest('[data-id]');
    const item = findElement(state.selectedId);

    if (state.editing && state.tool === 'polygon') {
      if (!state.draft || state.draft.closed) state.draft = { kind: 'polygon', pts: [], closed: false };
      const first = state.draft.pts[0];
      const closeEnough = first && Math.hypot(first[0] - point[0], first[1] - point[1]) / unitsPerPixel() < 10;
      if (closeEnough && state.draft.pts.length >= 3) finishPolygon();
      else { state.draft.pts.push(point.map(round1)); renderDraft(); }
      return;
    }
    if (state.editing && state.tool === 'point') {
      state.draft = { kind: 'point', pts: [point.map(round1)], closed: true };
      renderDraft();
      state.selectedId = null;
      renderElements();
      fillForm({ categoria: 'Ponto', cor: categoryColors.Ponto, nome: '', codigo: '', descricao: '', geometria: { type: 'Point', coordinates: point } }, { isNew: true });
      window.setTimeout(() => els.form.elements.nome.focus(), 0);
      return;
    }
    if (state.editing && item && handle && event.altKey) {
      const pts = item.geometria.coordinates;
      if (pts.length <= 3) { toast('warning', 'O polígono precisa de pelo menos 3 vértices.'); return; }
      const previous = JSON.parse(JSON.stringify(item.geometria));
      pts.splice(Number(handle.dataset.handle), 1);
      renderElements();
      saveGeometry(item, previous);
      return;
    }
    if (state.editing && item && (handle || mid)) {
      const previous = JSON.parse(JSON.stringify(item.geometria));
      let index = Number(handle ? handle.dataset.handle : mid.dataset.mid);
      if (mid) { index += 1; item.geometria.coordinates.splice(index, 0, point.map(round1)); }
      state.drag = { mode: 'vertex', item, index, previous, moved: Boolean(mid) };
      els.svg.setPointerCapture(event.pointerId);
      return;
    }
    if (state.editing && item && shape && Number(shape.dataset.id) === item.id) {
      state.drag = { mode: 'move', item, start: point, previous: JSON.parse(JSON.stringify(item.geometria)), moved: false };
      els.svg.setPointerCapture(event.pointerId);
      return;
    }
    state.drag = { mode: 'pan', startClient: [event.clientX, event.clientY], view: { ...state.view }, target: shape ? Number(shape.dataset.id) : null, moved: false };
    els.svg.setPointerCapture(event.pointerId);
  });

  els.svg.addEventListener('pointermove', (event) => {
    const drag = state.drag;
    if (!drag) {
      if (state.draft && state.draft.kind === 'polygon' && !state.draft.closed) renderDraft(toSvgPoint(event));
      const shape = event.target.closest('[data-id]');
      const item = shape ? findElement(Number(shape.dataset.id)) : null;
      if (item) {
        const rect = els.stage.getBoundingClientRect();
        els.tooltip.textContent = `${item.codigo ? `${item.codigo} · ` : ''}${item.nome}`;
        els.tooltip.style.left = `${event.clientX - rect.left}px`;
        els.tooltip.style.top = `${event.clientY - rect.top}px`;
        els.tooltip.classList.remove('hidden');
      } else {
        els.tooltip.classList.add('hidden');
      }
      return;
    }
    els.tooltip.classList.add('hidden');
    if (drag.mode === 'pan') {
      const upp = unitsPerPixel();
      const dx = event.clientX - drag.startClient[0];
      const dy = event.clientY - drag.startClient[1];
      if (Math.hypot(dx, dy) > 4) { drag.moved = true; els.stage.classList.add('is-panning'); }
      state.view = { ...drag.view, x: drag.view.x - dx * upp, y: drag.view.y - dy * upp };
      applyView();
      return;
    }
    const point = toSvgPoint(event);
    if (drag.mode === 'vertex') {
      drag.item.geometria.coordinates[drag.index] = point.map(round1);
      drag.moved = true;
    } else if (drag.mode === 'move') {
      const dx = point[0] - drag.start[0];
      const dy = point[1] - drag.start[1];
      if (Math.hypot(dx, dy) / unitsPerPixel() > 3) drag.moved = true;
      if (!drag.moved) return;
      const prev = drag.previous;
      drag.item.geometria = prev.type === 'Point'
        ? { type: 'Point', coordinates: [round1(prev.coordinates[0] + dx), round1(prev.coordinates[1] + dy)] }
        : { type: 'Polygon', coordinates: prev.coordinates.map(([x, y]) => [round1(x + dx), round1(y + dy)]) };
    }
    renderElements();
  });

  const endDrag = () => {
    const drag = state.drag;
    state.drag = null;
    els.stage.classList.remove('is-panning');
    if (!drag) return;
    if (drag.mode === 'pan') {
      if (!drag.moved) {
        if (drag.target) select(drag.target);
        else if (!state.draft) closeForm();
      }
      return;
    }
    if (drag.moved) saveGeometry(drag.item, drag.previous);
  };
  els.svg.addEventListener('pointerup', endDrag);
  els.svg.addEventListener('pointercancel', endDrag);
  els.svg.addEventListener('pointerleave', () => els.tooltip.classList.add('hidden'));
  els.svg.addEventListener('dblclick', (event) => {
    if (state.editing && state.tool === 'polygon' && state.draft && !state.draft.closed) {
      event.preventDefault();
      // Os dois cliques do duplo clique também marcaram pontos: remove os repetidos no fim.
      const pts = state.draft.pts;
      const tolerance = 4 * unitsPerPixel();
      while (pts.length > 1 && Math.hypot(pts.at(-1)[0] - pts.at(-2)[0], pts.at(-1)[1] - pts.at(-2)[1]) < tolerance) pts.pop();
      finishPolygon();
    }
  });
  document.addEventListener('keydown', (event) => {
    if (!state.editing || ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;
    if (event.key === 'Escape' && state.draft) { cancelDraft(); }
    if (event.key === 'Enter' && state.draft && state.draft.kind === 'polygon' && !state.draft.closed) { event.preventDefault(); finishPolygon(); }
  });

  // ----- Formulário -----

  els.form.elements.categoria.addEventListener('change', () => {
    if (state.draft || !findElement(state.selectedId)) els.form.elements.cor.value = safeColor(categoryColors[els.form.elements.categoria.value]);
  });

  els.form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const form = els.form.elements;
    const payload = {
      codigo: form.codigo.value.trim().toUpperCase(), nome: form.nome.value.trim(), categoria: form.categoria.value,
      cor: form.cor.value, descricao: form.descricao.value.trim(),
    };
    if (!payload.nome) { toast('warning', 'Informe o nome do elemento.'); form.nome.focus(); return; }
    els.formSave.disabled = true;
    try {
      let data;
      if (state.draft) {
        const geometria = state.draft.kind === 'point'
          ? { type: 'Point', coordinates: state.draft.pts[0] }
          : { type: 'Polygon', coordinates: state.draft.pts };
        data = await requestJson(root.dataset.createUrl, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...payload, geometria }),
        });
        state.elements.push(data.elemento);
        state.draft = null;
        renderDraft();
        setTool('select');
      } else if (state.selectedId !== null) {
        data = await requestJson(elementUrl(state.selectedId), {
          method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
        });
        Object.assign(findElement(state.selectedId), data.elemento);
      } else {
        return;
      }
      select(data.elemento.id);
      toast('success', data.message || 'Elemento salvo.');
    } catch (error) {
      toast('error', error.message);
    } finally {
      els.formSave.disabled = false;
    }
  });

  els.formDelete.addEventListener('click', async () => {
    const item = findElement(state.selectedId);
    if (!item) return;
    if (!(await confirmAction(`Excluir "${item.nome}" do mapa? Esta ação não pode ser desfeita.`))) return;
    try {
      const data = await requestJson(elementUrl(item.id), { method: 'DELETE' });
      state.elements = state.elements.filter((element) => element.id !== item.id);
      closeForm();
      toast('success', data.message || 'Elemento removido.');
    } catch (error) {
      toast('error', error.message);
    }
  });
  els.formClose.addEventListener('click', closeForm);
  els.formCancel.addEventListener('click', closeForm);

  els.list.addEventListener('click', (event) => {
    const row = event.target.closest('[data-element-id]');
    if (row) select(Number(row.dataset.elementId), { focus: true });
  });
  els.search.addEventListener('input', () => { renderList(); renderElements(); });
  els.categoryFilter.addEventListener('change', () => { renderList(); renderElements(); });
  els.editToggle?.addEventListener('change', () => setEditing(els.editToggle.checked));
  document.querySelectorAll('[data-tool]').forEach((button) => button.addEventListener('click', () => setTool(button.dataset.tool)));

  els.reset?.addEventListener('click', async () => {
    if (!(await confirmAction('Restaurar o desenho original? Todas as alterações, nomes e elementos adicionados no mapa serão descartados.'))) return;
    try {
      const data = await requestJson(root.dataset.resetUrl, { method: 'POST' });
      toast('success', data.message);
      state.selectedId = null;
      els.form.classList.add('hidden');
      await load();
    } catch (error) {
      toast('error', error.message);
    }
  });

  els.exportBtn.addEventListener('click', () => {
    const clone = els.svg.cloneNode(true);
    clone.querySelector('#plant-handles')?.replaceChildren();
    clone.querySelector('#plant-draft')?.replaceChildren();
    clone.setAttribute('viewBox', `${baseX} ${baseY} ${baseW} ${baseH}`);
    clone.setAttribute('width', String(baseW));
    clone.setAttribute('height', String(baseH));
    clone.querySelectorAll('.plant-element').forEach((node) => node.classList.remove('is-dimmed', 'is-selected'));
    const style = document.createElementNS(SVG_NS, 'style');
    style.textContent = '.plant-element{stroke-width:1.2}.plant-code{font:700 9px system-ui,sans-serif;fill:#0f172a;paint-order:stroke;stroke:#fff;text-anchor:middle;dominant-baseline:central}';
    clone.insertBefore(style, clone.firstChild);
    const blob = new Blob([new XMLSerializer().serializeToString(clone)], { type: 'image/svg+xml' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = 'planta_caoa_montadora.svg';
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  });

  window.addEventListener('resize', () => { renderLabels(); renderHandles(); });

  async function load() {
    try {
      const data = await requestJson(root.dataset.listUrl);
      state.elements = data.elementos || [];
      renderElements();
      renderList();
    } catch (error) {
      toast('error', error.message);
      els.list.innerHTML = `<p class="p-6 text-center text-sm text-error">${escapeHtml(error.message)}</p>`;
    } finally {
      els.loading.classList.add('hidden');
    }
  }

  applyView();
  load();
})();
