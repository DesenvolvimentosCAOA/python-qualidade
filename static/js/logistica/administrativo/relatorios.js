(function(){
  const root = document.getElementById('log-relatorios-root');
  if (!root) return;

  const apiUrl = root.dataset.apiUrl || '/logistica/administrativo/registros/data';
  const translateUrl = root.dataset.translateUrl || '/logistica/administrativo/relatorios/translate';
  const detailUrlTemplate = root.dataset.detailUrlTemplate || '/logistica/administrativo/registros/__RID__/detail';
  const generateUrlTemplate = root.dataset.generateUrlTemplate || '/logistica/administrativo/relatorios/__RID__/xlsx';
  const markDownloadedUrlTemplate = root.dataset.markDownloadedUrlTemplate || '/logistica/administrativo/relatorios/__RID__/mark-downloaded';

  const tbody = document.getElementById('rel-tbody');
  const inputSearch = document.getElementById('rel-busca');
  const inputTipo = document.getElementById('rel-tipo');
  const inputMarca = document.getElementById('rel-marca');
  const inputPageSize = document.getElementById('rel-page-size');
  const btnPrev = document.getElementById('rel-prev');
  const btnNext = document.getElementById('rel-next');
  const pageLabel = document.getElementById('rel-page-label');
  const tabTodos = document.getElementById('rel-tab-todos');
  const tabEnviados = document.getElementById('rel-tab-enviados');
  const tabPendencias = document.getElementById('rel-tab-pendencias');

  const modal = document.getElementById('modal-relatorio');
  const modalTitle = document.getElementById('modal-rel-title');
  const summary = document.getElementById('relatorio-summary');
  const modoField = document.getElementById('form-modo-falha');
  const descField = document.getElementById('form-descricao-problema');
  const btnEditModo = document.getElementById('btn-edit-modo');
  const btnTranslateModo = document.getElementById('btn-traduz-modo');
  const btnEditDesc = document.getElementById('btn-edit-desc');
  const btnTranslateDesc = document.getElementById('btn-traduz-desc');
  const dlProgressWrap = document.getElementById('dl-progress-wrap');
  const dlProgressBar = document.getElementById('dl-progress');
  const dlProgressLabel = document.getElementById('dl-progress-label');
  const btnGenerate = document.getElementById('btn-gerar-relatorio');

  let page = 1;
  let perPage = parseInt((inputPageSize && inputPageSize.value) || '20', 10);
  let total = 0;
  let sortBy = '';
  let sortDir = 'asc';
  let token = 0;
  let selectedItem = null;
  let activeScope = 'todos';

  function isRegistroCancelado(item){
    return String((item && item.status_registro) || '').trim().toUpperCase() === 'CANCELADO';
  }

  function escapeHtml(value){
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

	function getPartName(item){
		return String((item && (item.part_name_eng || item.part_name)) || '');
	}

  function updateDownloadProgress(percent, text){
    const safePercent = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
    if (dlProgressWrap) dlProgressWrap.classList.remove('hidden');
    if (dlProgressBar) dlProgressBar.value = safePercent;
    if (dlProgressLabel) dlProgressLabel.textContent = text ? `${text} ${Math.round(safePercent)}%` : `${Math.round(safePercent)}%`;
  }

  function hideDownloadProgress(){
    if (dlProgressWrap) dlProgressWrap.classList.add('hidden');
    if (dlProgressBar) dlProgressBar.value = 0;
    if (dlProgressLabel) dlProgressLabel.textContent = '0%';
  }

  function fmtDateBR(value){
    if (!value) return '';
    const text = String(value).trim();
    if (/^\d{2}\/\d{2}\/\d{4}/.test(text)) return text;
    const parsed = new Date(text);
    if (Number.isNaN(parsed.getTime())) return text;
    const day = String(parsed.getDate()).padStart(2, '0');
    const month = String(parsed.getMonth() + 1).padStart(2, '0');
    const year = parsed.getFullYear();
    return `${day}/${month}/${year}`;
  }

  function typeBadge(tipo){
    const normalized = String(tipo || '').toUpperCase();
    let badgeClass = 'badge-ghost';
    if (normalized === 'LOG C') badgeClass = 'badge-warning';
    else if (normalized === 'LOG I') badgeClass = 'badge-info';
    return `<span class="badge registros-badge ${badgeClass}">${escapeHtml(normalized || '-')}</span>`;
  }

  function statusBadge(label, active, variant, titleText){
    const cls = active ? variant : 'badge-ghost';
    return `<span class="badge badge-xs badge-wrap ${cls}" title="${escapeHtml(titleText || '')}">${escapeHtml(active ? label : `Nao ${label.toLowerCase()}`)}</span>`;
  }

  function buildUrl(base){
    const url = new URL(base, window.location.origin);
    url.searchParams.set('page', String(page));
    url.searchParams.set('per_page', String(perPage));
    url.searchParams.set('scope', activeScope);
    if (inputSearch && inputSearch.value.trim()) url.searchParams.set('q', inputSearch.value.trim());
    if (inputTipo && inputTipo.value && inputTipo.value !== 'Todos') url.searchParams.set('tipo', inputTipo.value);
    if (inputMarca && inputMarca.value.trim()) url.searchParams.set('marca', inputMarca.value.trim());
    if (sortBy) {
      url.searchParams.set('sort_by', sortBy);
      url.searchParams.set('sort_dir', sortDir);
    }
    return url;
  }

  function populateMarcaOptions(list){
    if (!inputMarca) return;
    const current = String(inputMarca.value || '').trim();
    const values = Array.from(new Set((list || []).map((value) => String(value || '').trim()).filter(Boolean))).sort((a, b) => a.localeCompare(b));
    const options = ['<option value="">Todas</option>', ...values.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`)];
    inputMarca.innerHTML = options.join('');
    if (current && values.includes(current)) inputMarca.value = current;
  }

  function buildDetailUrl(rid){
    return detailUrlTemplate.replace('__RID__', String(rid || ''));
  }

  function buildGenerateUrl(rid){
    return generateUrlTemplate.replace('__RID__', String(rid || ''));
  }

  function buildMarkDownloadedUrl(rid){
    return markDownloadedUrlTemplate.replace('__RID__', String(rid || ''));
  }

  function setActiveScope(scope){
    activeScope = scope || 'todos';
    tabTodos?.classList.toggle('tab-active', activeScope === 'todos');
    tabEnviados?.classList.toggle('tab-active', activeScope === 'enviados');
    tabPendencias?.classList.toggle('tab-active', activeScope === 'pendencias');
  }

  function renderRows(items){
    if (!tbody) return;
    if (!items.length) {
      tbody.innerHTML = '<tr><td colspan="10" class="text-center opacity-60 py-6">Nenhum registro encontrado</td></tr>';
      return;
    }
    tbody.innerHTML = items.map((item) => {
      const status = item.report_status || { generated: false, downloaded: false, generated_at: '', downloaded_at: '' };
      const partName = getPartName(item);
      return `<tr class="odd:bg-base-200 even:bg-base-100">
        <td class="py-2 px-3 w-20"><button class="btn btn-ghost btn-xs text-primary btn-select" data-id="${escapeHtml(item.id)}"><span class="material-icons text-base">assignment_add</span></button></td>
        <td class="py-2 px-3 text-right font-mono">${escapeHtml(item.id)}</td>
        <td class="py-2 px-3"><div class="inline-badge-stack no-daisy-auto">${statusBadge('Gerado', !!status.generated, 'badge-success', status.generated_at)}${statusBadge('Baixado', !!status.downloaded, 'badge-info', status.downloaded_at)}</div></td>
        <td class="py-2 px-3 font-mono"><span class="compact-mono-text">${escapeHtml(item.bqr || '')}</span></td>
        <td class="py-2 px-3">${typeBadge(item.tipo_id)}</td>
        <td class="py-2 px-3">${escapeHtml(fmtDateBR(item.data))}</td>
        <td class="py-2 px-3 truncate max-w-[220px]" title="${escapeHtml(item.modelo || '')}">${escapeHtml(item.modelo || '')}</td>
        <td class="py-2 px-3 font-mono truncate max-w-[180px]" title="${escapeHtml(item.part_number || '')}">${escapeHtml(item.part_number || '')}</td>
        <td class="py-2 px-3 truncate max-w-[280px]" title="${escapeHtml(partName)}">${escapeHtml(partName)}</td>
        <td class="py-2 px-3 truncate max-w-[180px]" title="${escapeHtml(item.grupo_falha || '')}">${escapeHtml(item.grupo_falha || '')}</td>
      </tr>`;
    }).join('');
  }

  function scopeLabel(){
    if (activeScope === 'enviados') return 'relatório(s) enviados/gerados';
    if (activeScope === 'pendencias') return 'relatório(s) pendente(s)';
    return 'registro(s)';
  }

  async function refresh(){
    const myToken = ++token;
    const response = await fetch(buildUrl(apiUrl).toString(), { headers: { Accept: 'application/json' }, credentials: 'same-origin' }).catch(() => null);
    if (!response || !response.ok) {
      if (tbody) tbody.innerHTML = '<tr><td colspan="10" class="text-center text-error py-6">Erro ao carregar.</td></tr>';
      return;
    }
    const data = await response.json().catch(() => null);
    if (!data || token !== myToken) return;
    total = data.total || 0;
    populateMarcaOptions(data && data.filters ? data.filters.marcas : []);
    renderRows(data.items || []);
    const start = total ? ((page - 1) * perPage + 1) : 0;
    const end = Math.min(total, page * perPage);
    if (pageLabel) pageLabel.textContent = `Mostrando ${start}-${end} de ${total} ${scopeLabel()}`;
    if (btnPrev) btnPrev.disabled = page <= 1;
    if (btnNext) btnNext.disabled = page * perPage >= total;
  }

  async function translateText(value){
    const response = await fetch(translateUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ text: value || '', source: 'pt', target: 'en' }),
      credentials: 'same-origin',
    });
    const data = await response.json().catch(() => ({ ok: false }));
    if (!response.ok || !data.ok) throw new Error(data.error || 'Erro ao traduzir.');
    return data.text_translated || '';
  }

  function parseFilename(disposition){
    if (!disposition) return '';
    const match = /filename\*?=([^;]+)/i.exec(disposition);
    if (!match) return '';
    let value = match[1].trim().replace(/^UTF-8''/i, '').replace(/^"|"$/g, '');
    try { value = decodeURIComponent(value); } catch (_) {}
    return value;
  }

  async function downloadBlobWithProgress(url, fetchOptions, fallbackName){
    updateDownloadProgress(5, 'Preparando');
    const response = await fetch(url, { credentials: 'same-origin', ...fetchOptions });
    if (!response.ok) {
      let message = 'Erro ao gerar o relatório.';
      try {
        const data = await response.json();
        message = data.error || message;
      } catch (_) {}
      throw new Error(message);
    }

    const totalBytes = Number(response.headers.get('Content-Length') || 0);
    let blob = null;
    if (response.body && typeof response.body.getReader === 'function') {
      const reader = response.body.getReader();
      const chunks = [];
      let loaded = 0;
      let chunkCount = 0;
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        chunks.push(value);
        loaded += value.byteLength;
        chunkCount += 1;
        const percent = totalBytes > 0 ? (10 + ((loaded / totalBytes) * 85)) : Math.min(95, 10 + (chunkCount * 7));
        updateDownloadProgress(percent, 'Baixando');
      }
      blob = new Blob(chunks, { type: response.headers.get('Content-Type') || 'application/octet-stream' });
    } else {
      updateDownloadProgress(80, 'Preparando arquivo');
      blob = await response.blob();
    }

    updateDownloadProgress(100, 'Concluído');
    const link = document.createElement('a');
    const blobUrl = window.URL.createObjectURL(blob);
    link.href = blobUrl;
    link.download = parseFilename(response.headers.get('Content-Disposition')) || fallbackName;
    document.body.appendChild(link);
    link.click();
    window.setTimeout(() => {
      window.URL.revokeObjectURL(blobUrl);
      link.remove();
      hideDownloadProgress();
    }, 800);
    return response;
  }

  function updateSortIcons(activeHeader){
    document.querySelectorAll('thead th[data-sort]').forEach((header) => {
      const icon = header.querySelector('.material-icons');
      if (!icon) return;
      if (header === activeHeader) {
        icon.textContent = sortDir === 'asc' ? 'arrow_upward' : 'arrow_downward';
        icon.classList.remove('opacity-60');
      } else {
        icon.textContent = 'unfold_more';
        icon.classList.add('opacity-60');
      }
    });
  }

  document.querySelectorAll('thead th[data-sort]').forEach((header) => {
    header.addEventListener('click', () => {
      const key = header.dataset.sort || '';
      if (!key) return;
      if (sortBy === key) sortDir = sortDir === 'asc' ? 'desc' : 'asc';
      else {
        sortBy = key;
        sortDir = 'asc';
      }
      updateSortIcons(header);
      refresh();
    });
  });

  if (tbody) {
    tbody.addEventListener('click', async (event) => {
      const btn = event.target.closest('.btn-select');
      if (!btn) return;
      const rid = parseInt(btn.dataset.id || '0', 10);
      if (!rid) return;
      const response = await fetch(buildDetailUrl(rid), { headers: { Accept: 'application/json' }, credentials: 'same-origin' }).catch(() => null);
      const data = response ? await response.json().catch(() => ({ ok: false })) : { ok: false };
      if (!response || !response.ok || !data.ok) {
        window.alert((data && data.error) || 'Erro ao obter detalhes.');
        return;
      }
      selectedItem = data.item || null;
      if (isRegistroCancelado(selectedItem)) {
        window.alert('Nao e permitido gerar relatorio para ID cancelado.');
        return;
      }
      if (modalTitle) modalTitle.textContent = selectedItem && selectedItem.bqr ? String(selectedItem.bqr) : 'Relatório';
      if (summary) {
        const partName = getPartName(selectedItem);
        summary.innerHTML = [
          selectedItem && selectedItem.marca ? `<div><strong>Marca:</strong> ${escapeHtml(selectedItem.marca)}</div>` : '',
          selectedItem && selectedItem.modelo ? `<div><strong>Modelo:</strong> ${escapeHtml(selectedItem.modelo)}</div>` : '',
          selectedItem && selectedItem.part_number ? `<div><strong>PN:</strong> ${escapeHtml(selectedItem.part_number)}</div>` : '',
          partName ? `<div><strong>Part Name:</strong> ${escapeHtml(partName)}</div>` : '',
          selectedItem && selectedItem.grupo_falha ? `<div><strong>Grupo de Falha:</strong> ${escapeHtml(selectedItem.grupo_falha)}</div>` : '',
        ].join('');
      }
      if (modoField) {
        modoField.value = selectedItem && selectedItem.modo_falha ? String(selectedItem.modo_falha) : '';
        modoField.readOnly = true;
      }
      if (descField) {
        descField.value = selectedItem && selectedItem.descricao_problema ? String(selectedItem.descricao_problema) : '';
        descField.readOnly = true;
      }
      if (modal && modal.showModal) modal.showModal();
    });
  }

  if (btnEditModo && modoField) btnEditModo.addEventListener('click', () => { modoField.readOnly = false; modoField.focus(); });
  if (btnEditDesc && descField) btnEditDesc.addEventListener('click', () => { descField.readOnly = false; descField.focus(); });
  if (btnTranslateModo && modoField) btnTranslateModo.addEventListener('click', async () => {
    try { modoField.value = await translateText(modoField.value || ''); } catch (error) { window.alert(error.message || 'Erro ao traduzir.'); }
  });
  if (btnTranslateDesc && descField) btnTranslateDesc.addEventListener('click', async () => {
    try { descField.value = await translateText(descField.value || ''); } catch (error) { window.alert(error.message || 'Erro ao traduzir.'); }
  });

  if (btnGenerate) {
    btnGenerate.addEventListener('click', async () => {
      if (!selectedItem || !selectedItem.id) {
        window.alert('Selecione um ID.');
        return;
      }
      if (isRegistroCancelado(selectedItem)) {
        window.alert('Nao e permitido gerar relatorio para ID cancelado.');
        return;
      }
      if (btnGenerate) btnGenerate.disabled = true;
      try {
        await downloadBlobWithProgress(
          buildGenerateUrl(selectedItem.id),
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' },
            body: JSON.stringify({
              modo_falha: modoField ? modoField.value : '',
              descricao_problema: descField ? descField.value : '',
            }),
          },
          `logistica_report_${selectedItem.id}.xlsx`,
        );

        if (selectedItem && selectedItem.report_status) {
          selectedItem.report_status.generated = true;
          selectedItem.report_status.downloaded = true;
        }
        fetch(buildMarkDownloadedUrl(selectedItem.id), { method: 'POST', headers: { Accept: 'application/json' }, credentials: 'same-origin' }).catch(() => null);
        if (modal && modal.close) modal.close();
        refresh();
      } catch (error) {
        hideDownloadProgress();
        window.alert(error.message || 'Erro ao gerar o relatório.');
      } finally {
        if (btnGenerate) btnGenerate.disabled = false;
      }
    });
  }

  let timer = null;
  if (inputSearch) inputSearch.addEventListener('input', () => { page = 1; window.clearTimeout(timer); timer = window.setTimeout(refresh, 250); });
  if (inputTipo) inputTipo.addEventListener('change', () => { page = 1; refresh(); });
  if (inputMarca) inputMarca.addEventListener('change', () => { page = 1; refresh(); });
  if (inputPageSize) inputPageSize.addEventListener('change', () => { perPage = parseInt(inputPageSize.value || '20', 10); page = 1; refresh(); });
  if (btnPrev) btnPrev.addEventListener('click', () => { if (page > 1) { page -= 1; refresh(); } });
  if (btnNext) btnNext.addEventListener('click', () => { if (page * perPage < total) { page += 1; refresh(); } });
  tabTodos?.addEventListener('click', () => { page = 1; setActiveScope('todos'); refresh(); });
  tabEnviados?.addEventListener('click', () => { page = 1; setActiveScope('enviados'); refresh(); });
  tabPendencias?.addEventListener('click', () => { page = 1; setActiveScope('pendencias'); refresh(); });

  setActiveScope('todos');
  refresh();
})();