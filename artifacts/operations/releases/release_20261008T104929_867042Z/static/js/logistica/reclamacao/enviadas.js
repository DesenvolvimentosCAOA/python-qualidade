document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('log-enviadas-root');
  if (!root) return;

  const listUrl = root.dataset.listUrl || '';
  const detailUrlTemplate = root.dataset.detailUrlTemplate || '';
  const createFolderUrlTemplate = root.dataset.createFolderUrlTemplate || '';
  const uploadEvidenceUrlTemplate = root.dataset.uploadEvidenceUrlTemplate || '';
  const downloadEvidenceZipUrlTemplate = root.dataset.downloadEvidenceZipUrlTemplate || '';

  const tbody = document.getElementById('log-enviadas-tbody');
  const summary = document.getElementById('log-enviadas-summary');
  const searchInput = document.getElementById('log-enviadas-search');
  const tipoFilter = document.getElementById('log-enviadas-filter-tipo');
  const marcaFilter = document.getElementById('log-enviadas-filter-marca');
  const dataFilter = document.getElementById('log-enviadas-filter-data');
  const perPageSelect = document.getElementById('log-enviadas-per-page');
  const pagePrevButton = document.getElementById('log-enviadas-page-prev');
  const pageNextButton = document.getElementById('log-enviadas-page-next');
  const pageInfo = document.getElementById('log-enviadas-page-info');
  const modal = document.getElementById('log-enviadas-detail-modal');
  const modalTitle = document.getElementById('log-enviadas-modal-title');
  const modalSubtitle = document.getElementById('log-enviadas-modal-subtitle');
  const detailGrid = document.getElementById('log-enviadas-detail-grid');
  const evidenceGrid = document.getElementById('log-enviadas-evidence-grid');
  const evidenceCount = document.getElementById('log-enviadas-evidence-count');
  const downloadAllEvidenceBtn = document.getElementById('log-enviadas-download-all-evidence');
  const evidenceFolder = document.getElementById('log-enviadas-evidence-folder');
  const panelDetails = document.getElementById('log-enviadas-panel-details');
  const panelEvidence = document.getElementById('log-enviadas-panel-evidence');
  const tabDetails = document.getElementById('log-enviadas-tab-details');
  const tabEvidence = document.getElementById('log-enviadas-tab-evidence');

  const pendCard = document.getElementById('log-enviadas-pendencia-card');
  const pendStatus = document.getElementById('log-enviadas-pendencia-status');
  const pendResumo = document.getElementById('log-enviadas-pendencia-resumo');
  const pendComentario = document.getElementById('log-enviadas-pendencia-comentario');

  const createFolderBtn = document.getElementById('log-enviadas-create-folder');
  const createFolderMessage = document.getElementById('log-enviadas-create-folder-message');
  const uploadWrap = document.getElementById('log-enviadas-evidence-upload-wrap');
  const uploadTypes = document.getElementById('log-enviadas-evidence-upload-types');
  const uploadButton = document.getElementById('log-enviadas-upload-evidence');
  const uploadStatus = document.getElementById('log-enviadas-evidence-upload-status');
  const progressBar = document.getElementById('log-enviadas-evidence-progress-bar');
  const progressLabel = document.getElementById('log-enviadas-evidence-progress-label');
  const progressPercent = document.getElementById('log-enviadas-evidence-progress-percent');

  const closeButtons = [
    document.getElementById('log-enviadas-close-top'),
    document.getElementById('log-enviadas-close-bottom')
  ].filter(Boolean);

  const EVIDENCE_UPLOAD_CONFIG = {
    pack_list: { key: 'pack_list', label: 'Pack List', fieldName: 'pack_list_files', inputId: 'log-record-ev-pack-list', zoneId: 'log-record-ev-zone-pack-list', countId: 'log-record-ev-count-pack-list', previewId: 'log-record-ev-preview-pack-list', clearId: 'log-record-ev-clear-pack-list' },
    embalagem: { key: 'embalagem', label: 'Embalagem', fieldName: 'embalagem_files', inputId: 'log-record-ev-embalagem', zoneId: 'log-record-ev-zone-embalagem', countId: 'log-record-ev-count-embalagem', previewId: 'log-record-ev-preview-embalagem', clearId: 'log-record-ev-clear-embalagem' },
    evidencias: { key: 'evidencias', label: 'Evidências', fieldName: 'evidencias_files', inputId: 'log-record-ev-evidencias', zoneId: 'log-record-ev-zone-evidencias', countId: 'log-record-ev-count-evidencias', previewId: 'log-record-ev-preview-evidencias', clearId: 'log-record-ev-clear-evidencias' }
  };
  const evidenceFilesState = Object.create(null);
  const evidencePreviewUrls = Object.create(null);
  const IMAGE_COMPRESSION = {
    maxDimension: 2200,
    jpegQuality: 0.78,
    minBytesForCompression: 350 * 1024
  };

  let searchTimer = null;
  let activeDetail = null;
  let currentPage = 1;
  let totalPages = 1;

  function notify(kind, message) {
    if (typeof window.showToast === 'function') {
      window.showToast(kind, message);
      return;
    }
    window.alert(String(message || ''));
  }

  function escapeHtml(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function buildDetailUrl(source, id) {
    return detailUrlTemplate.replace('__SOURCE__', encodeURIComponent(String(source || ''))).replace('__RID__', encodeURIComponent(String(id || '')));
  }

  function buildActionUrl(template, source, id) {
    return String(template || '').replace('__SOURCE__', encodeURIComponent(String(source || ''))).replace('__RID__', encodeURIComponent(String(id || '')));
  }

  function parseFileNameFromContentDisposition(headerValue) {
    const raw = String(headerValue || '');
    if (!raw) return '';
    const utf8Match = raw.match(/filename\*=UTF-8''([^;]+)/i);
    if (utf8Match && utf8Match[1]) {
      try { return decodeURIComponent(utf8Match[1]); } catch (_) {}
    }
    const asciiMatch = raw.match(/filename="?([^";]+)"?/i);
    return asciiMatch && asciiMatch[1] ? asciiMatch[1] : '';
  }

  function updateDownloadAllEvidenceButton(evidence) {
    if (!downloadAllEvidenceBtn) return;
    const total = Number(evidence?.total || 0);
    const canDownload = !!activeDetail && !!downloadEvidenceZipUrlTemplate && total > 0;
    downloadAllEvidenceBtn.classList.toggle('hidden', !canDownload);
    downloadAllEvidenceBtn.disabled = !canDownload;
  }

  async function downloadAllEvidenceZip() {
    if (!activeDetail || !downloadEvidenceZipUrlTemplate) return;
    const url = buildActionUrl(downloadEvidenceZipUrlTemplate, activeDetail.source, activeDetail.id);
    if (!url) return;

    downloadAllEvidenceBtn.disabled = true;
    try {
      const response = await fetch(url, {
        method: 'GET',
        headers: { Accept: 'application/zip,application/octet-stream' },
        credentials: 'same-origin'
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.error || 'Falha ao baixar evidências em ZIP.');
      }

      const blob = await response.blob();
      const suggestedName = parseFileNameFromContentDisposition(response.headers.get('Content-Disposition')) || 'evidencias.zip';
      const blobUrl = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = blobUrl;
      link.download = suggestedName;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(blobUrl);
    } catch (error) {
      notify('error', error && error.message ? error.message : 'Falha ao baixar evidências em ZIP.');
    } finally {
      updateDownloadAllEvidenceButton(activeDetail?.evidence || null);
    }
  }

  function setActiveTab(name) {
    const isEvidence = name === 'evidence';
    tabDetails?.classList.toggle('tab-active', !isEvidence);
    tabEvidence?.classList.toggle('tab-active', isEvidence);
    panelDetails?.classList.toggle('hidden', isEvidence);
    panelEvidence?.classList.toggle('hidden', !isEvidence);
  }

  function renderLoadingRow(message = 'Carregando registros...') {
    if (!tbody) return;
    tbody.innerHTML = `<tr><td colspan="9" class="py-10 text-center text-base-content/60"><span class="loading loading-spinner loading-sm"></span><span class="ml-2">${escapeHtml(message)}</span></td></tr>`;
  }

  function renderEmptyRow(message) {
    if (!tbody) return;
    tbody.innerHTML = `<tr><td colspan="9" class="py-10 text-center text-base-content/60">${escapeHtml(message)}</td></tr>`;
  }

  function pendenciaBadge(status, tipoLabel) {
    const normalized = String(status || '').trim().toUpperCase();
    if (!normalized) return '';
    const badgeClass = normalized === 'ABERTA' ? 'badge-warning' : normalized === 'FECHADA' ? 'badge-ghost' : 'badge-ghost';
    const title = tipoLabel ? ` title="${escapeHtml(tipoLabel)}"` : '';
    const text = normalized === 'ABERTA' ? 'Pendência aberta' : `Pendência ${normalized.toLowerCase()}`;
    return `<span class="badge badge-xs badge-wrap ${badgeClass}"${title}>${escapeHtml(text)}</span>`;
  }

  function updateSelectOptions(selectEl, values, defaultLabel) {
    if (!selectEl) return;
    const currentValue = String(selectEl.value || '').trim();
    const unique = Array.from(new Set((Array.isArray(values) ? values : []).map((value) => String(value || '').trim()).filter(Boolean)));
    if (currentValue && !unique.includes(currentValue)) {
      unique.unshift(currentValue);
    }
    selectEl.innerHTML = [`<option value="">${escapeHtml(defaultLabel)}</option>`, ...unique.map((value) => `<option value="${escapeHtml(value)}">${escapeHtml(value)}</option>`)].join('');
    selectEl.value = currentValue;
  }

  function renderPagination(payload) {
    currentPage = Number(payload?.page || 1);
    totalPages = Math.max(1, Number(payload?.pages || 1));
    if (pageInfo) pageInfo.textContent = `Página ${currentPage} de ${totalPages}`;
    if (pagePrevButton) pagePrevButton.disabled = currentPage <= 1;
    if (pageNextButton) pageNextButton.disabled = currentPage >= totalPages;
  }

  function renderRows(items) {
    if (!tbody) return;
    if (!items.length) {
      renderEmptyRow('Nenhum ID encontrado para os filtros informados.');
      return;
    }
    tbody.innerHTML = items.map((item) => {
      const pendBadge = pendenciaBadge(item.pendencia_status, item.tipo_pendencia || '');
      return `
        <tr>
          <td>
            <button type="button" class="btn btn-sm btn-primary js-open-record" data-source="${escapeHtml(item.source)}" data-id="${escapeHtml(item.id)}">Abrir</button>
          </td>
          <td class="font-semibold"><div class="flex flex-col gap-1 min-w-0"><span class="font-mono compact-mono-text">${escapeHtml(item.bqr)}</span>${pendBadge || ''}</div></td>
          <td><span class="compact-label-text">${escapeHtml(item.tipo_id)}</span></td>
          <td>${escapeHtml(item.data)}</td>
          <td>${escapeHtml(item.colaborador)}</td>
          <td>${escapeHtml(item.marca)}</td>
          <td>${escapeHtml(item.modelo)}</td>
          <td>${escapeHtml(item.part_number)}</td>
          <td>${escapeHtml(item.part_name)}</td>
        </tr>
      `;
    }).join('');
  }

  function renderSummary(payload) {
    if (!summary) return;
    const count = Number(payload?.total ?? payload?.count ?? 0);
    const start = Number(payload?.start || 0);
    const end = Number(payload?.end || 0);
    const scope = payload?.can_view_all ? 'todos os IDs atuais emitidos' : 'seus IDs atuais emitidos';
    summary.textContent = count
      ? `${count} registro(s) encontrados em ${scope}. Mostrando ${start}-${end}.`
      : `0 registro(s) encontrados em ${scope}.`;
  }

  async function loadRows(options = {}) {
    if (options.resetPage) {
      currentPage = 1;
    }
    if (Number.isFinite(Number(options.page))) {
      currentPage = Math.max(1, Number(options.page));
    }

    try {
      renderLoadingRow();
      const url = new URL(listUrl, window.location.origin);
      const query = String(searchInput?.value || '').trim();
      const tipo = String(tipoFilter?.value || '').trim();
      const marca = String(marcaFilter?.value || '').trim();
      const data = String(dataFilter?.value || '').trim();
      const perPage = Number(perPageSelect?.value || 20);
      if (query) url.searchParams.set('q', query);
      if (tipo) url.searchParams.set('tipo', tipo);
      if (marca) url.searchParams.set('marca', marca);
      if (data) url.searchParams.set('data', data);
      url.searchParams.set('page', String(currentPage));
      url.searchParams.set('per_page', String(perPage));
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!payload || !payload.ok) throw new Error((payload && payload.error) || 'Falha ao carregar IDs enviados.');
      if (perPageSelect) perPageSelect.value = String(payload.per_page || perPage);
      updateSelectOptions(tipoFilter, payload?.filters?.tipos, 'Todos os tipos');
      updateSelectOptions(marcaFilter, payload?.filters?.marcas, 'Todas as marcas');
      renderRows(payload.items || []);
      renderSummary(payload);
      renderPagination(payload);
    } catch (error) {
      renderEmptyRow(error && error.message ? error.message : 'Falha ao carregar a listagem.');
    }
  }

  function openModal() {
    if (!modal) return;
    if (typeof modal.showModal === 'function') {
      modal.showModal();
      modal.classList.add('modal-open');
    }
  }

  function closeModal() {
    detailRequest?.abort();
    if (evidenceGrid) evidenceGrid.replaceChildren();
    if (!modal) return;
    try {
      if (typeof modal.close === 'function' && modal.open) modal.close();
    } catch (_) {}
    modal.classList.remove('modal-open');
  }

  function renderRecordDetails(record) {
    if (!detailGrid) return;
    const fields = [
      ['BQR', record.bqr],
      ['Tipo', record.tipo_id],
      ['Data', record.data],
      ['Colaborador', record.colaborador],
      ['Marca', record.marca],
      ['Versão', record.modelo],
      ['Part Number', record.part_number],
      ['Part Name', record.part_name],
      ['Quantidade', record.qtde],
      ['Lote', record.lote],
      ['Case', record.lote_case],
      ['Origem', record.origem],
      ['Modo de Falha', record.modo_falha],
      ['Local do Problema', record.local_problema],
      ['Prédio', record.predio],
      ['Descrição', record.descricao_problema]
    ];
    detailGrid.innerHTML = fields.map(([label, value]) => `
      <div class="rounded-xl border border-base-300 bg-base-100 px-4 py-3">
        <p class="text-xs uppercase tracking-wide text-base-content/50 mb-1">${escapeHtml(label)}</p>
        <p class="text-sm leading-relaxed break-words">${escapeHtml(value || '—')}</p>
      </div>
    `).join('');
  }

  function renderPendencia(pendencia) {
    const hasOpen = !!pendencia && String(pendencia.status || '').trim().toUpperCase() === 'ABERTA';
    pendCard?.classList.toggle('hidden', !hasOpen);
    if (!hasOpen) return;
    if (pendStatus) pendStatus.textContent = String(pendencia.status || 'ABERTA').trim().toUpperCase();
    if (pendResumo) pendResumo.textContent = pendencia.item_pendencia_label || pendencia.tipo_pendencia_label || '';
    if (pendComentario) pendComentario.textContent = pendencia.comentario || '';
  }

  function renderEvidence(evidence) {
    if (evidenceCount) evidenceCount.textContent = `${Number(evidence?.total || 0)} arquivo(s) enviado(s)`;
    updateDownloadAllEvidenceButton(evidence);
    if (evidenceFolder) evidenceFolder.textContent = `Pasta: ${evidence?.folder || '-'}`;
    if (createFolderBtn) createFolderBtn.classList.toggle('hidden', Number(evidence?.total || 0) > 0);
    if (createFolderMessage) createFolderMessage.textContent = Number(evidence?.total || 0) > 0 ? '' : 'Sem evidências detectadas para este ID.';
    if (!evidenceGrid) return;

    const groups = Array.isArray(evidence?.groups) ? evidence.groups : [];
    const populatedGroups = groups.filter((group) => Number(group.count || 0) > 0);
    if (!populatedGroups.length) {
      evidenceGrid.innerHTML = '<div class="rounded-2xl border border-dashed border-base-300 bg-base-100 px-4 py-10 text-center text-sm text-base-content/60 xl:col-span-2">Nenhuma evidência foi encontrada para este ID.</div>';
      return;
    }

    evidenceGrid.innerHTML = populatedGroups.map((group) => {
      const itemsHtml = (group.items || []).map((item) => {
        let mediaHtml = '<div class="aspect-video bg-base-200 flex items-center justify-center text-sm text-base-content/60">Arquivo</div>';
        if (item.kind === 'image') {
          mediaHtml = `<img data-evidence-src="${escapeHtml(item.url)}" alt="${escapeHtml(item.name)}" class="w-full h-full object-cover" loading="lazy" decoding="async">`;
        } else if (item.kind === 'video') {
          mediaHtml = `<div class="relative w-full h-full"><video data-evidence-src="${escapeHtml(item.url)}" class="w-full h-full object-cover" controls preload="none" playsinline></video><button type="button" data-evidence-play class="btn btn-sm absolute inset-0 m-auto w-fit h-fit" aria-label="Reproduzir video"><i class="bi bi-play-fill" aria-hidden="true"></i> Reproduzir</button></div>`;
        }
        return `
          <article class="rounded-xl overflow-hidden border border-base-300 bg-base-100">
            <div class="aspect-video bg-base-200 overflow-hidden">${mediaHtml}</div>
            <div class="px-3 py-3 space-y-2">
              <p class="text-sm font-medium break-all">${escapeHtml(item.name)}</p>
              <div class="flex items-center justify-between gap-3">
                <span class="text-xs text-base-content/60">${escapeHtml(item.size)}</span>
                <a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer" class="link link-primary text-xs">Abrir</a>
              </div>
            </div>
          </article>
        `;
      }).join('');

      return `
        <section class="rounded-2xl border border-base-300 bg-base-100 p-4 space-y-3">
          <div class="flex items-center justify-between gap-2">
            <h4 class="font-semibold">${escapeHtml(group.label)}</h4>
            <span class="badge badge-outline">${escapeHtml(group.count)} item(ns)</span>
          </div>
          <div class="grid grid-cols-1 md:grid-cols-2 gap-3">${itemsHtml}</div>
        </section>
      `;
    }).join('');
  }

  function updateUploadProgress(percent, label) {
    const safePercent = Math.max(0, Math.min(100, Number(percent || 0)));
    if (uploadStatus) uploadStatus.classList.remove('hidden');
    if (progressBar) progressBar.value = safePercent;
    if (progressLabel && label) progressLabel.textContent = label;
    if (progressPercent) progressPercent.textContent = `${Math.round(safePercent)}%`;
  }

  function hideUploadProgress() {
    if (uploadStatus) uploadStatus.classList.add('hidden');
    if (progressBar) progressBar.value = 0;
    if (progressLabel) progressLabel.textContent = 'Preparando envio...';
    if (progressPercent) progressPercent.textContent = '0%';
  }

  function isDesktopDropEnabled() {
    try {
      return !!(window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches);
    } catch (_) {
      return false;
    }
  }

  function isAcceptedEvidenceFile(file) {
    return !!(file && /^(image|video)\//i.test(String(file.type || '')));
  }

  function canCompressEvidenceImage(file) {
    const type = String(file?.type || '').toLowerCase();
    return ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'].includes(type);
  }

  function loadImageElement(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error('Falha ao ler imagem para compressão.'));
      reader.onload = () => {
        const image = new Image();
        image.onload = () => resolve(image);
        image.onerror = () => reject(new Error('Falha ao carregar imagem para compressão.'));
        image.src = reader.result;
      };
      reader.readAsDataURL(file);
    });
  }

  function canvasToBlob(canvas, mimeType, quality) {
    return new Promise((resolve, reject) => {
      canvas.toBlob((blob) => {
        if (blob) resolve(blob);
        else reject(new Error('Falha ao converter imagem comprimida.'));
      }, mimeType, quality);
    });
  }

  function renameFileExtension(fileName, nextExtension) {
    const baseName = String(fileName || 'arquivo').replace(/\.[^.]+$/, '');
    return `${baseName}${nextExtension}`;
  }

  async function compressEvidenceImage(file) {
    if (!file || !canCompressEvidenceImage(file) || file.size < IMAGE_COMPRESSION.minBytesForCompression) {
      return file;
    }
    try {
      const image = await loadImageElement(file);
      const scale = Math.min(1, IMAGE_COMPRESSION.maxDimension / Math.max(image.naturalWidth || 1, image.naturalHeight || 1));
      const width = Math.max(1, Math.round((image.naturalWidth || 1) * scale));
      const height = Math.max(1, Math.round((image.naturalHeight || 1) * scale));
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const context = canvas.getContext('2d', { alpha: true });
      if (!context) return file;
      context.drawImage(image, 0, 0, width, height);
      const blob = await canvasToBlob(canvas, 'image/jpeg', IMAGE_COMPRESSION.jpegQuality);
      if (!blob || blob.size >= file.size * 0.95) return file;
      return new File([blob], renameFileExtension(file.name, '.jpg'), { type: 'image/jpeg', lastModified: Date.now() });
    } catch (_) {
      return file;
    }
  }

  function getEvidenceConfig(inputId) {
    return Object.values(EVIDENCE_UPLOAD_CONFIG).find((item) => item.inputId === inputId) || null;
  }

  function getEvidenceFiles(inputId) {
    return Array.isArray(evidenceFilesState[inputId]) ? evidenceFilesState[inputId] : [];
  }

  function revokeEvidencePreviewUrls(inputId) {
    (evidencePreviewUrls[inputId] || []).forEach((url) => {
      try { URL.revokeObjectURL(url); } catch (_) {}
    });
    evidencePreviewUrls[inputId] = [];
  }

  function syncEvidenceInputFiles(inputId) {
    const input = document.getElementById(inputId);
    if (!input || typeof DataTransfer === 'undefined') return;
    const dataTransfer = new DataTransfer();
    getEvidenceFiles(inputId).forEach((file) => dataTransfer.items.add(file));
    input.files = dataTransfer.files;
  }

  function mergeEvidenceFiles(currentFiles, incomingFiles) {
    const merged = Array.from(currentFiles || []);
    Array.from(incomingFiles || []).forEach((file) => {
      if (!isAcceptedEvidenceFile(file)) return;
      const alreadyIncluded = merged.some((current) => current.name === file.name && current.size === file.size && current.lastModified === file.lastModified);
      if (!alreadyIncluded) merged.push(file);
    });
    return merged;
  }

  function renderEvidenceFiles(inputId) {
    const config = getEvidenceConfig(inputId);
    if (!config) return;
    const files = getEvidenceFiles(inputId);
    const countEl = document.getElementById(config.countId);
    const previewEl = document.getElementById(config.previewId);
    const clearBtn = document.getElementById(config.clearId);
    const zone = document.getElementById(config.zoneId);

    if (countEl) countEl.textContent = `${files.length} ${files.length === 1 ? 'item' : 'itens'}`;
    if (clearBtn) clearBtn.classList.toggle('hidden', files.length === 0);
    if (zone) {
      zone.classList.toggle('border-primary', files.length > 0);
      zone.classList.toggle('bg-primary/5', files.length > 0);
    }
    if (!previewEl) return;

    revokeEvidencePreviewUrls(inputId);
    previewEl.innerHTML = '';
    if (!files.length) {
      previewEl.innerHTML = '<div class="col-span-full rounded-lg border border-dashed border-base-300 px-3 py-4 text-center text-xs text-base-content/60">Nenhum arquivo selecionado.</div>';
      return;
    }

    files.forEach((file) => {
      const card = document.createElement('div');
      card.className = 'rounded-lg overflow-hidden border border-base-300 bg-base-100';
      const mediaWrap = document.createElement('div');
      mediaWrap.className = 'aspect-square bg-neutral/10 flex items-center justify-center overflow-hidden';
      const previewUrl = URL.createObjectURL(file);
      evidencePreviewUrls[inputId] = evidencePreviewUrls[inputId] || [];
      evidencePreviewUrls[inputId].push(previewUrl);

      if (/^image\//i.test(String(file.type || ''))) {
        const img = document.createElement('img');
        img.src = previewUrl;
        img.alt = file.name;
        img.className = 'w-full h-full object-cover';
        img.loading = 'lazy';
        mediaWrap.appendChild(img);
      } else {
        const video = document.createElement('video');
        video.src = previewUrl;
        video.className = 'w-full h-full object-cover';
        video.muted = true;
        video.playsInline = true;
        video.preload = 'metadata';
        mediaWrap.appendChild(video);
      }

      const meta = document.createElement('div');
      meta.className = 'px-2 py-2';
      const name = document.createElement('p');
      name.className = 'text-[11px] leading-tight break-all';
      name.textContent = file.name;
      meta.appendChild(name);

      card.appendChild(mediaWrap);
      card.appendChild(meta);
      previewEl.appendChild(card);
    });
  }

  function setEvidenceFiles(inputId, incomingFiles, options = {}) {
    const { append = true } = options;
    const nextFiles = append ? mergeEvidenceFiles(getEvidenceFiles(inputId), incomingFiles) : mergeEvidenceFiles([], incomingFiles);
    evidenceFilesState[inputId] = nextFiles;
    syncEvidenceInputFiles(inputId);
    renderEvidenceFiles(inputId);
  }

  function clearEvidenceField(inputId) {
    evidenceFilesState[inputId] = [];
    syncEvidenceInputFiles(inputId);
    const input = document.getElementById(inputId);
    if (input) input.value = '';
    renderEvidenceFiles(inputId);
  }

  function clearEvidenceSelections() {
    Object.values(EVIDENCE_UPLOAD_CONFIG).forEach((config) => clearEvidenceField(config.inputId));
  }

  function initializeEvidenceBoxes() {
    const desktopDropEnabled = isDesktopDropEnabled();
    Object.values(EVIDENCE_UPLOAD_CONFIG).forEach((config) => {
      evidenceFilesState[config.inputId] = getEvidenceFiles(config.inputId);
      renderEvidenceFiles(config.inputId);

      const input = document.getElementById(config.inputId);
      const zone = document.getElementById(config.zoneId);
      const clearBtn = document.getElementById(config.clearId);
      const clickArea = zone?.querySelector('.rounded-xl');

      input?.addEventListener('change', () => setEvidenceFiles(config.inputId, input.files, { append: true }));
      clickArea?.addEventListener('click', (event) => {
        if (event.target.closest('input, button, a, video')) return;
        input?.click();
      });
      clearBtn?.addEventListener('click', () => clearEvidenceField(config.inputId));
      if (!zone || !desktopDropEnabled) return;

      ['dragenter', 'dragover'].forEach((eventName) => {
        zone.addEventListener(eventName, (event) => {
          event.preventDefault();
          zone.classList.add('border-primary', 'bg-primary/10');
        });
      });

      ['dragleave', 'dragend', 'drop'].forEach((eventName) => {
        zone.addEventListener(eventName, (event) => {
          event.preventDefault();
          zone.classList.remove('bg-primary/10');
          if (!getEvidenceFiles(config.inputId).length) zone.classList.remove('border-primary', 'bg-primary/5');
        });
      });

      zone.addEventListener('drop', (event) => {
        const droppedFiles = Array.from(event.dataTransfer?.files || []);
        if (!droppedFiles.length) return;
        setEvidenceFiles(config.inputId, droppedFiles, { append: true });
      });
    });
  }

  function renderUploadBoxes() {
    if (!uploadTypes) return;
    uploadTypes.innerHTML = Object.values(EVIDENCE_UPLOAD_CONFIG).map((config) => `
      <div id="${config.zoneId}" class="card bg-base-200 border border-base-300 transition-colors evidence-dropzone">
        <div class="card-body p-3 gap-3">
          <div class="flex items-center justify-between gap-2">
            <h4 class="font-semibold">${escapeHtml(config.label)}</h4>
            <span id="${config.countId}" class="badge badge-outline">0 itens</span>
          </div>
          <div class="rounded-xl border border-dashed border-base-300 bg-base-100/70 p-3 text-center space-y-2 cursor-pointer">
            <p class="text-sm font-medium">Clique para selecionar</p>
            <p class="text-xs text-base-content/60">Arraste imagens ou vídeos aqui no desktop</p>
            <input id="${config.inputId}" type="file" class="file-input file-input-bordered file-input-sm w-full" accept="image/*,video/*" multiple>
          </div>
          <div id="${config.previewId}" class="grid grid-cols-2 gap-2"></div>
          <button type="button" id="${config.clearId}" class="btn btn-ghost btn-xs justify-start hidden">Limpar seleção</button>
        </div>
      </div>
    `).join('');
    initializeEvidenceBoxes();
  }

  async function createFolderForActiveRecord(button) {
    if (!activeDetail) return '';
    const trigger = button || null;
    if (trigger) trigger.disabled = true;
    try {
      const response = await fetch(buildActionUrl(createFolderUrlTemplate, activeDetail.source, activeDetail.id), {
        method: 'POST',
        headers: { Accept: 'application/json' }
      });
      const payload = await response.json().catch(() => ({ ok: false }));
      if (!payload || !payload.ok) throw new Error((payload && payload.error) || 'Falha ao criar a pasta.');
      if (createFolderMessage) createFolderMessage.textContent = `${payload.exists ? 'Pasta localizada' : 'Pasta criada'}: ${payload.folder}`;
      return payload.folder || '';
    } catch (error) {
      notify('error', error && error.message ? error.message : 'Falha ao criar a pasta.');
      return '';
    } finally {
      if (trigger) trigger.disabled = false;
    }
  }

  async function buildCompressedEvidencePayload() {
    const compressedByField = Object.create(null);
    const queue = Object.values(EVIDENCE_UPLOAD_CONFIG).flatMap((config) => getEvidenceFiles(config.inputId).map((file) => ({ config, file })));
    const total = queue.length;
    let processed = 0;
    let compressedCount = 0;

    for (const item of queue) {
      updateUploadProgress(total ? (processed / total) * 35 : 0, `Preparando arquivos (${processed}/${total})`);
      const preparedFile = await compressEvidenceImage(item.file);
      if (preparedFile !== item.file) compressedCount += 1;
      compressedByField[item.config.fieldName] = compressedByField[item.config.fieldName] || [];
      compressedByField[item.config.fieldName].push(preparedFile);
      processed += 1;
    }

    updateUploadProgress(total ? 35 : 0, `Preparação concluída${compressedCount ? `, ${compressedCount} imagem(ns) reduzida(s)` : ''}.`);
    return { compressedByField, total, compressedCount };
  }

  function uploadEvidenceFormData(formData) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open('POST', buildActionUrl(uploadEvidenceUrlTemplate, activeDetail.source, activeDetail.id), true);
      xhr.responseType = 'json';

      xhr.upload.addEventListener('progress', (event) => {
        if (!event.lengthComputable) {
          updateUploadProgress(60, 'Enviando arquivos...');
          return;
        }
        updateUploadProgress(35 + ((event.loaded / event.total) * 65), 'Enviando arquivos...');
      });

      xhr.addEventListener('load', () => {
        const payload = xhr.response || JSON.parse(xhr.responseText || '{}');
        if (xhr.status >= 200 && xhr.status < 300 && payload && payload.ok) {
          updateUploadProgress(100, 'Upload concluído.');
          resolve(payload);
          return;
        }
        reject(new Error((payload && payload.error) || 'Falha ao enviar evidências.'));
      });
      xhr.addEventListener('error', () => reject(new Error('Falha de rede durante o upload.')));
      xhr.addEventListener('abort', () => reject(new Error('Upload cancelado.')));
      xhr.send(formData);
    });
  }

  async function uploadEvidenceForActiveRecord() {
    if (!activeDetail) return;
    const total = Object.values(EVIDENCE_UPLOAD_CONFIG).reduce((sum, config) => sum + getEvidenceFiles(config.inputId).length, 0);
    if (total === 0) {
      notify('warning', 'Selecione ao menos um arquivo para enviar.');
      return;
    }

    if (uploadButton) uploadButton.disabled = true;
    try {
      updateUploadProgress(0, 'Preparando arquivos...');
      const prepared = await buildCompressedEvidencePayload();
      const formData = new FormData();
      Object.entries(prepared.compressedByField).forEach(([fieldName, files]) => {
        files.forEach((file) => formData.append(fieldName, file));
      });
      const payload = await uploadEvidenceFormData(formData);
      notify('success', `${payload.count || total} arquivo(s) enviado(s) com sucesso.${prepared.compressedCount ? ` ${prepared.compressedCount} imagem(ns) foi(ram) reduzida(s).` : ''}`);
      clearEvidenceSelections();
      await refreshActiveDetail();
    } catch (error) {
      updateUploadProgress(0, 'Falha no envio.');
      notify('error', error && error.message ? error.message : 'Falha ao enviar evidências.');
    } finally {
      if (uploadButton) uploadButton.disabled = false;
    }
  }

  async function refreshActiveDetail() {
    if (!activeDetail) return;
    const response = await fetch(buildDetailUrl(activeDetail.source, activeDetail.id), { headers: { Accept: 'application/json' } }).catch(() => null);
    const payload = response ? await response.json().catch(() => ({ ok: false })) : { ok: false };
    if (!response || !response.ok || !payload.ok) return;
    activeDetail = {
      source: activeDetail.source,
      id: activeDetail.id,
      record: payload.record,
      evidence: payload.evidence,
      pendencia: payload.pendencia,
      canUploadEvidence: !!payload.can_upload_evidence
    };
    renderPendencia(activeDetail.pendencia);
    renderEvidence(activeDetail.evidence);
  }

  let detailRequest = null;
  async function openRecord(source, id) {
    detailRequest?.abort();
    const controller = new AbortController();
    detailRequest = controller;
    try {
      const response = await fetch(buildDetailUrl(source, id), { signal: controller.signal, headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (controller.signal.aborted || detailRequest !== controller) return;
      if (!payload || !payload.ok) throw new Error((payload && payload.error) || 'Falha ao carregar detalhes.');
      activeDetail = { source, id, record: payload.record, evidence: payload.evidence, pendencia: payload.pendencia, canUploadEvidence: !!payload.can_upload_evidence };
      if (modalTitle) modalTitle.textContent = payload.record?.bqr || 'Detalhes do ID';
      if (modalSubtitle) modalSubtitle.textContent = payload.record?.part_number ? `${payload.record.part_number} · ${payload.record.part_name || ''}` : '';
      renderRecordDetails(payload.record || {});
      renderPendencia(payload.pendencia);
      renderEvidence(payload.evidence);
      if (uploadWrap) uploadWrap.classList.toggle('hidden', !activeDetail.canUploadEvidence);
      if (activeDetail.canUploadEvidence) {
        renderUploadBoxes();
        hideUploadProgress();
      }
      setActiveTab('details');
      openModal();
    } catch (error) {
      if (controller.signal.aborted || detailRequest !== controller) return;
      notify('error', error && error.message ? error.message : 'Falha ao abrir detalhes do ID.');
    }
  }

  searchInput?.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => loadRows({ resetPage: true }), 250);
  });
  tipoFilter?.addEventListener('change', () => loadRows({ resetPage: true }));
  marcaFilter?.addEventListener('change', () => loadRows({ resetPage: true }));
  dataFilter?.addEventListener('change', () => loadRows({ resetPage: true }));
  perPageSelect?.addEventListener('change', () => loadRows({ resetPage: true }));
  pagePrevButton?.addEventListener('click', () => {
    if (currentPage > 1) loadRows({ page: currentPage - 1 });
  });
  pageNextButton?.addEventListener('click', () => {
    if (currentPage < totalPages) loadRows({ page: currentPage + 1 });
  });

  tbody?.addEventListener('click', (event) => {
    const button = event.target.closest('.js-open-record');
    if (!button) return;
    openRecord(button.dataset.source || 'atual', Number(button.dataset.id || '0'));
  });

  tabDetails?.addEventListener('click', () => setActiveTab('details'));
  tabEvidence?.addEventListener('click', () => setActiveTab('evidence'));
  createFolderBtn?.addEventListener('click', () => createFolderForActiveRecord(createFolderBtn));
  downloadAllEvidenceBtn?.addEventListener('click', downloadAllEvidenceZip);
  uploadButton?.addEventListener('click', uploadEvidenceForActiveRecord);
  closeButtons.forEach((button) => button.addEventListener('click', closeModal));
  modal?.addEventListener('close', closeModal);
  modal?.addEventListener('cancel', closeModal);

  loadRows();
});
