document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('sqe-pendencias-root');
  if (!root) return;

  const listUrl = root.dataset.listUrl || '';
  const getUrl = root.dataset.getUrl || '';
  const saveUrl = root.dataset.saveUrl || '';
  const detailUrlTemplate = root.dataset.detailUrlTemplate || '/sqe/reclamacoes/enviadas/__SOURCE__/__RID__/detail';
  const downloadEvidenceZipUrlTemplate = root.dataset.downloadEvidenceZipUrlTemplate || '';
  const tbody = document.getElementById('pendencias-tbody');
  const summary = document.getElementById('pendencias-summary');
  const searchInput = document.getElementById('pendencias-search');
  const tipoFilter = document.getElementById('pendencias-filter-tipo');
  const marcaFilter = document.getElementById('pendencias-filter-marca');
  const statusFilter = document.getElementById('pendencias-filter-status');
  const dataFilter = document.getElementById('pendencias-filter-data');
  const perPageSelect = document.getElementById('pendencias-per-page');
  const pagePrevButton = document.getElementById('pendencias-page-prev');
  const pageNextButton = document.getElementById('pendencias-page-next');
  const pageInfo = document.getElementById('pendencias-page-info');
  const modal = document.getElementById('pendencias-modal');
  const modalSubtitle = document.getElementById('pendencias-modal-subtitle');
  const bqrInput = document.getElementById('pend-modal-bqr');
  const groupsContainer = document.getElementById('pend-modal-groups');
  const comentarioInput = document.getElementById('pend-modal-comentario');
  const statusInput = document.getElementById('pend-modal-status');
  const saveButton = document.getElementById('pendencias-save');
  const tabEdit = document.getElementById('pendencias-tab-edit');
  const tabEvidence = document.getElementById('pendencias-tab-evidence');
  const panelEdit = document.getElementById('pendencias-panel-edit');
  const panelEvidence = document.getElementById('pendencias-panel-evidence');
  const evidenceGrid = document.getElementById('pendencias-evidence-grid');
  const evidenceCount = document.getElementById('pendencias-evidence-count');
  const evidenceFolder = document.getElementById('pendencias-evidence-folder');
  const downloadAllEvidenceBtn = document.getElementById('pendencias-download-all-evidence');
  let searchTimer = null;
  let currentPage = 1;
  let totalPages = 1;
  let activeRecordContext = { id: '', bqr: '', tipo_id: '', source_table: 'id_ckd', evidence: null };

  const PENDENCIA_GROUPS = [
    {
      type: 'FALTA_EVIDENCIA',
      label: 'Falta Evidência',
      help: 'Selecione uma ou mais evidências que precisam ser reenviadas.',
      items: [
        { value: 'pecaok', label: 'Peça OK' },
        { value: 'pecang', label: 'Peça NG' },
        { value: 'lote', label: 'Lote' },
        { value: 'etiquetas', label: 'Etiqueta' },
        { value: 'evidencias', label: 'Evidências' }
      ]
    },
    {
      type: 'INFO_INCORRETA',
      label: 'Informações Incoerentes/Erradas',
      help: 'Selecione um ou mais campos que o emissor precisa corrigir.',
      items: [
        { value: 'qtde', label: 'Quantidade' },
        { value: 'lote', label: 'Lote' },
        { value: 'lote_case', label: 'Case' },
        { value: 'origem', label: 'Origem' },
        { value: 'descricao_problema', label: 'Descrição' },
        { value: 'diferenca_okng', label: 'DIF OK NG' },
        { value: 'teste_aba_resultado', label: 'Teste e Resultado ABA' }
      ]
    }
  ];

  function isSubparteTipo(tipo) {
    return String(tipo || '').trim().toUpperCase().includes('SUB');
  }

  function groupsForTipo(tipo) {
    if (!isSubparteTipo(tipo)) return PENDENCIA_GROUPS;
    return PENDENCIA_GROUPS.map((group) => {
      if (group.type !== 'FALTA_EVIDENCIA') return group;
      return {
        ...group,
        items: (group.items || [])
          .filter((item) => String(item.value || '').trim().toLowerCase() !== 'etiquetas')
          .map((item) => {
            if (String(item.value || '').trim().toLowerCase() === 'evidencias') {
              return { ...item, label: 'Foto Subparte' };
            }
            return item;
          })
      };
    });
  }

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

  function buildActionUrl(template, source, id) {
    const sourceKey = String(source || '').trim().toLowerCase();
    const normalizedSource = sourceKey === 'id_subpartes' || sourceKey === 'subparte' ? 'subparte' : 'atual';
    return String(template || '')
      .replace('__SOURCE__', encodeURIComponent(normalizedSource))
      .replace('__RID__', encodeURIComponent(String(id || '')));
  }

  function parseFileNameFromContentDisposition(header) {
    const value = String(header || '');
    const utfMatch = value.match(/filename\*=UTF-8''([^;]+)/i);
    if (utfMatch) {
      try {
        return decodeURIComponent(utfMatch[1]);
      } catch (_) {
        return utfMatch[1];
      }
    }
    const match = value.match(/filename="?([^";]+)"?/i);
    return match ? match[1] : '';
  }

  function setActiveTab(tabName) {
    const showEvidence = tabName === 'evidence';
    tabEdit?.classList.toggle('tab-active', !showEvidence);
    tabEvidence?.classList.toggle('tab-active', showEvidence);
    panelEdit?.classList.toggle('hidden', showEvidence);
    panelEvidence?.classList.toggle('hidden', !showEvidence);
  }

  function resetEvidenceUi(message = 'Carregando evidências...') {
    activeRecordContext.evidence = null;
    if (evidenceCount) evidenceCount.textContent = message;
    if (evidenceFolder) evidenceFolder.textContent = '';
    if (downloadAllEvidenceBtn) {
      downloadAllEvidenceBtn.classList.add('hidden');
      downloadAllEvidenceBtn.disabled = true;
    }
    if (evidenceGrid) {
      evidenceGrid.innerHTML = '<div class="xl:col-span-2 py-10 text-center text-base-content/60"><span class="loading loading-spinner loading-sm"></span></div>';
    }
  }

  function updateDownloadAllEvidenceButton(evidence) {
    if (!downloadAllEvidenceBtn) return;
    const total = Number(evidence?.total || 0);
    const canDownload = !!downloadEvidenceZipUrlTemplate && !!activeRecordContext.id && total > 0;
    downloadAllEvidenceBtn.classList.toggle('hidden', !canDownload);
    downloadAllEvidenceBtn.disabled = !canDownload;
  }

  function renderEvidence(evidence) {
    activeRecordContext.evidence = evidence || {};
    if (evidenceCount) {
      evidenceCount.textContent = `${Number(evidence?.total || 0)} arquivo(s) enviado(s)`;
    }
    if (evidenceFolder) {
      evidenceFolder.textContent = `Pasta: ${evidence?.folder || '-'}`;
    }
    updateDownloadAllEvidenceButton(evidence);
    if (!evidenceGrid) return;

    const groups = Array.isArray(evidence?.groups) ? evidence.groups : [];
    const populatedGroups = groups.filter((group) => Number(group.count || 0) > 0);
    if (!populatedGroups.length) {
      evidenceGrid.innerHTML = `
        <div class="rounded-2xl border border-dashed border-base-300 bg-base-100 px-4 py-10 text-center text-sm text-base-content/60 xl:col-span-2">
          Nenhuma evidência foi encontrada para este ID.
        </div>
      `;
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

  let evidenceRequest = null;
  async function loadEvidenceForActiveRecord() {
    evidenceRequest?.abort();
    const controller = new AbortController();
    evidenceRequest = controller;
    if (!activeRecordContext.id) {
      resetEvidenceUi('Registro sem ID para carregar evidências.');
      if (evidenceGrid) {
        evidenceGrid.innerHTML = '<div class="rounded-2xl border border-dashed border-base-300 bg-base-100 px-4 py-10 text-center text-sm text-base-content/60 xl:col-span-2">Não foi possível identificar o ID deste registro.</div>';
      }
      return;
    }
    resetEvidenceUi();
    try {
      const response = await fetch(buildActionUrl(detailUrlTemplate, activeRecordContext.source_table, activeRecordContext.id), {
        signal: controller.signal,
        headers: { Accept: 'application/json' }
      });
      const payload = await response.json();
      if (controller.signal.aborted || evidenceRequest !== controller) return;
      if (!payload || !payload.ok) {
        throw new Error((payload && payload.error) || 'Falha ao carregar evidências.');
      }
      renderEvidence(payload.evidence || {});
    } catch (error) {
      if (controller.signal.aborted || evidenceRequest !== controller) return;
      if (evidenceCount) evidenceCount.textContent = 'Falha ao carregar evidências.';
      if (evidenceFolder) evidenceFolder.textContent = '';
      updateDownloadAllEvidenceButton(null);
      if (evidenceGrid) {
        evidenceGrid.innerHTML = `
          <div class="rounded-2xl border border-error/30 bg-error/10 px-4 py-8 text-center text-sm text-error xl:col-span-2">
            ${escapeHtml(error && error.message ? error.message : 'Falha ao carregar evidências.')}
          </div>
        `;
      }
    }
  }

  async function downloadAllEvidenceZip() {
    if (!activeRecordContext.id || !downloadEvidenceZipUrlTemplate) return;
    const url = buildActionUrl(downloadEvidenceZipUrlTemplate, activeRecordContext.source_table, activeRecordContext.id);
    if (downloadAllEvidenceBtn) downloadAllEvidenceBtn.disabled = true;
    try {
      const response = await fetch(url, { headers: { Accept: 'application/zip' } });
      if (!response.ok) {
        let message = 'Falha ao baixar evidências.';
        try {
          const payload = await response.json();
          message = payload?.error || message;
        } catch (_) {}
        throw new Error(message);
      }
      const blob = await response.blob();
      const blobUrl = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = blobUrl;
      link.download = parseFileNameFromContentDisposition(response.headers.get('Content-Disposition')) || 'evidencias.zip';
      document.body.appendChild(link);
      link.click();
      setTimeout(() => {
        window.URL.revokeObjectURL(blobUrl);
        link.remove();
      }, 500);
    } catch (error) {
      notify('error', error && error.message ? error.message : 'Falha ao baixar evidências.');
    } finally {
      updateDownloadAllEvidenceButton(activeRecordContext.evidence);
    }
  }

  function renderGroupSelectors(groups = PENDENCIA_GROUPS) {
    if (!groupsContainer) return;
    groupsContainer.innerHTML = groups.map((group) => {
      const itemsHtml = group.items.map((item) => `
        <label class="label cursor-pointer justify-start gap-3 rounded-lg border border-base-300 px-3 py-2">
          <input
            type="checkbox"
            class="checkbox checkbox-sm js-pend-item"
            data-type="${escapeHtml(group.type)}"
            value="${escapeHtml(item.value)}"
          />
          <span class="label-text">${escapeHtml(item.label)}</span>
        </label>
      `).join('');

      return `
        <section class="rounded-xl border border-base-300 bg-base-100 p-4 space-y-3" data-group-type="${escapeHtml(group.type)}">
          <label class="label cursor-pointer justify-start gap-3 p-0">
            <input type="checkbox" class="checkbox checkbox-primary js-pend-type" value="${escapeHtml(group.type)}" />
            <div>
              <span class="label-text font-medium">${escapeHtml(group.label)}</span>
              <p class="text-xs text-base-content/60">${escapeHtml(group.help)}</p>
            </div>
          </label>
          <div class="grid grid-cols-1 gap-2 md:grid-cols-2 js-pend-items opacity-60 pointer-events-none">
            ${itemsHtml}
          </div>
        </section>
      `;
    }).join('');
  }

  function syncGroupState() {
    groupsContainer?.querySelectorAll('[data-group-type]').forEach((section) => {
      const typeCheckbox = section.querySelector('.js-pend-type');
      const itemsWrap = section.querySelector('.js-pend-items');
      const enabled = !!typeCheckbox?.checked;
      itemsWrap?.classList.toggle('opacity-60', !enabled);
      itemsWrap?.classList.toggle('pointer-events-none', !enabled);
      itemsWrap?.querySelectorAll('.js-pend-item').forEach((checkbox) => {
        checkbox.disabled = !enabled;
        if (!enabled) checkbox.checked = false;
      });
    });
  }

  function clearSelections() {
    groupsContainer?.querySelectorAll('.js-pend-type').forEach((checkbox) => {
      checkbox.checked = false;
    });
    groupsContainer?.querySelectorAll('.js-pend-item').forEach((checkbox) => {
      checkbox.checked = false;
    });
    syncGroupState();
  }

  function applyPendencias(entries) {
    clearSelections();
    (Array.isArray(entries) ? entries : []).forEach((entry) => {
      const type = String(entry?.tipo_pendencia || '').trim();
      const section = groupsContainer?.querySelector(`[data-group-type="${type}"]`);
      const typeCheckbox = section?.querySelector('.js-pend-type');
      if (!section || !typeCheckbox) return;
      typeCheckbox.checked = true;
      const itemSet = new Set(Array.isArray(entry.itens_pendencia) ? entry.itens_pendencia.map((item) => String(item || '').trim()) : []);
      section.querySelectorAll('.js-pend-item').forEach((checkbox) => {
        checkbox.checked = itemSet.has(String(checkbox.value || '').trim());
      });
    });
    syncGroupState();
  }

  function collectPendenciasPayload() {
    const entries = [];
    groupsContainer?.querySelectorAll('[data-group-type]').forEach((section) => {
      const typeCheckbox = section.querySelector('.js-pend-type');
      if (!typeCheckbox?.checked) return;
      const items = Array.from(section.querySelectorAll('.js-pend-item:checked')).map((checkbox) => String(checkbox.value || '').trim()).filter(Boolean);
      entries.push({
        tipo_pendencia: String(typeCheckbox.value || '').trim(),
        itens_pendencia: items
      });
    });
    return entries;
  }

  function openModal() {
    if (!modal) return;
    if (typeof modal.showModal === 'function') {
      modal.showModal();
      modal.classList.add('modal-open');
    }
  }

  function closeModal() {
    evidenceRequest?.abort();
    if (evidenceGrid) evidenceGrid.replaceChildren();
    if (!modal) return;
    try {
      if (typeof modal.close === 'function' && modal.open) {
        modal.close();
      }
    } catch (_) {}
    modal.classList.remove('modal-open');
  }

  function pendenciaTypeLabel(item) {
    if (Array.isArray(item?.tipos_pendencia_labels) && item.tipos_pendencia_labels.length) {
      return item.tipos_pendencia_labels.join(' + ');
    }
    return String(item?.tipo_pendencia_label || item?.tipo_pendencia || '');
  }

  function pendenciaItemLabel(item) {
    if (Array.isArray(item?.pendencias) && item.pendencias.length) {
      return item.pendencias
        .map((entry) => {
          const labels = Array.isArray(entry?.itens_pendencia_labels) ? entry.itens_pendencia_labels : [];
          if (!labels.length) return '';
          return `${entry.tipo_pendencia_label || entry.tipo_pendencia || 'Pendência'}: ${labels.join(', ')}`;
        })
        .filter(Boolean)
        .join(' | ');
    }
    return String(item?.item_pendencia_label || '');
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
      tbody.innerHTML = '<tr><td colspan="9" class="py-10 text-center text-base-content/60">Nenhum ID atual disponível para pendência.</td></tr>';
      return;
    }
    tbody.innerHTML = items.map((item) => {
      const pendenciaStatus = item.pendencia_status || 'SEM PENDÊNCIA';
      const statusClass = pendenciaStatus === 'FECHADA'
        ? 'badge-success'
        : pendenciaStatus === 'ABERTA'
          ? 'badge-warning'
          : 'badge-ghost';
      return `
        <tr>
          <td><button type="button" class="btn btn-sm btn-primary js-open-pendencia" data-id="${escapeHtml(item.id)}" data-bqr="${escapeHtml(item.bqr)}" data-colab="${escapeHtml(item.colaborador)}" data-tipo="${escapeHtml(item.tipo_id)}" data-source="${escapeHtml(item.source_table || 'id_ckd')}">Abrir</button></td>
          <td class="font-semibold"><span class="font-mono compact-mono-text">${escapeHtml(item.bqr)}</span></td>
          <td>
            <div>${escapeHtml(pendenciaTypeLabel(item) || 'Sem pendência')}</div>
            <div class="text-xs text-base-content/60">${escapeHtml(pendenciaItemLabel(item) || '—')}</div>
          </td>
          <td><span class="badge badge-wrap ${statusClass}">${escapeHtml(pendenciaStatus)}</span></td>
          <td>${escapeHtml(item.data)}</td>
          <td>${escapeHtml(item.colaborador)}</td>
          <td>${escapeHtml(item.modelo)}</td>
          <td>${escapeHtml(item.part_number)}</td>
          <td>${escapeHtml(item.part_name)}</td>
        </tr>
      `;
    }).join('');
  }

  async function loadRows(options = {}) {
    if (options.resetPage) {
      currentPage = 1;
    }
    if (Number.isFinite(Number(options.page))) {
      currentPage = Math.max(1, Number(options.page));
    }

    try {
      const url = new URL(listUrl, window.location.origin);
      const query = String(searchInput?.value || '').trim();
      const tipo = String(tipoFilter?.value || '').trim();
      const marca = String(marcaFilter?.value || '').trim();
      const status = String(statusFilter?.value || '').trim().toUpperCase();
      const data = String(dataFilter?.value || '').trim();
      const perPage = Number(perPageSelect?.value || 20);
      if (query) url.searchParams.set('q', query);
      if (tipo) url.searchParams.set('tipo', tipo);
      if (marca) url.searchParams.set('marca', marca);
      if (status) url.searchParams.set('status', status);
      if (data) url.searchParams.set('data', data);
      url.searchParams.set('page', String(currentPage));
      url.searchParams.set('per_page', String(perPage));
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!payload || !payload.ok) {
        throw new Error((payload && payload.error) || 'Falha ao carregar pendências.');
      }
      if (perPageSelect) {
        perPageSelect.value = String(payload.per_page || perPage);
      }
      updateSelectOptions(tipoFilter, payload?.filters?.tipos, 'Todos os tipos');
      updateSelectOptions(marcaFilter, payload?.filters?.marcas, 'Todas as marcas');
      updateSelectOptions(statusFilter, payload?.filters?.statuses, 'Todos os status');
      renderRows(payload.items || []);
      if (summary) {
        const total = Number(payload.total ?? payload.count ?? 0);
        const start = Number(payload.start || 0);
        const end = Number(payload.end || 0);
        summary.textContent = total
          ? `${total} ID(s) atual(is) disponível(is) para pendência. Mostrando ${start}-${end}.`
          : '0 ID(s) atual(is) disponível(is) para pendência.';
      }
      renderPagination(payload);
    } catch (error) {
      if (tbody) {
        tbody.innerHTML = `<tr><td colspan="9" class="py-10 text-center text-error">${escapeHtml(error && error.message ? error.message : 'Falha ao carregar.')}</td></tr>`;
      }
    }
  }

  async function openPendencia(id, bqr, colaborador, tipoId, sourceTable) {
    try {
      activeRecordContext = {
        id: String(id || '').trim(),
        bqr: String(bqr || '').trim(),
        tipo_id: String(tipoId || '').trim(),
        source_table: String(sourceTable || '').trim() || 'id_ckd',
        evidence: null
      };
      setActiveTab('edit');
      resetEvidenceUi();
      renderGroupSelectors(groupsForTipo(activeRecordContext.tipo_id));
      bqrInput.value = bqr || '';
      clearSelections();
      comentarioInput.value = '';
      statusInput.value = 'ABERTA';
      if (modalSubtitle) {
        modalSubtitle.textContent = colaborador ? `Emitido por ${colaborador}` : '';
      }
      const url = new URL(getUrl, window.location.origin);
      url.searchParams.set('bqr', bqr || '');
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!payload || !payload.ok) {
        throw new Error((payload && payload.error) || 'Falha ao carregar pendência.');
      }
      if (payload.item) {
        applyPendencias(payload.item.pendencias || []);
        comentarioInput.value = payload.item.comentario || '';
        statusInput.value = payload.item.status || 'ABERTA';
      }
      openModal();
      loadEvidenceForActiveRecord();
    } catch (error) {
      notify('error', error && error.message ? error.message : 'Falha ao abrir pendência.');
    }
  }

  async function savePendencia() {
    const bqr = String(bqrInput?.value || '').trim();
    if (!bqr) {
      notify('warning', 'BQR inválido para salvar a pendência.');
      return;
    }

    const pendencias = collectPendenciasPayload();
    if (!pendencias.length) {
      notify('warning', 'Selecione ao menos um tipo de pendência.');
      return;
    }
    if (pendencias.some((entry) => !Array.isArray(entry.itens_pendencia) || !entry.itens_pendencia.length)) {
      notify('warning', 'Selecione ao menos um item para cada tipo de pendência marcado.');
      return;
    }

    if (saveButton) saveButton.disabled = true;
    try {
      const response = await fetch(saveUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          bqr,
          source: activeRecordContext.source_table || 'id_ckd',
          pendencias,
          comentario: comentarioInput?.value || '',
          colaborador: '',
          status: statusInput?.value || 'ABERTA'
        })
      });
      const payload = await response.json();
      if (!payload || !payload.ok) {
        throw new Error((payload && payload.error) || 'Falha ao salvar pendência.');
      }
      notify('success', 'Pendência salva com sucesso.');
      closeModal();
      loadRows();
    } catch (error) {
      notify('error', error && error.message ? error.message : 'Falha ao salvar pendência.');
    } finally {
      if (saveButton) saveButton.disabled = false;
    }
  }

  searchInput?.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => loadRows({ resetPage: true }), 250);
  });
  tipoFilter?.addEventListener('change', () => loadRows({ resetPage: true }));
  marcaFilter?.addEventListener('change', () => loadRows({ resetPage: true }));
  statusFilter?.addEventListener('change', () => loadRows({ resetPage: true }));
  dataFilter?.addEventListener('change', () => loadRows({ resetPage: true }));
  perPageSelect?.addEventListener('change', () => loadRows({ resetPage: true }));
  pagePrevButton?.addEventListener('click', () => {
    if (currentPage > 1) loadRows({ page: currentPage - 1 });
  });
  pageNextButton?.addEventListener('click', () => {
    if (currentPage < totalPages) loadRows({ page: currentPage + 1 });
  });

  groupsContainer?.addEventListener('change', (event) => {
    if (!event.target.closest('.js-pend-type')) return;
    syncGroupState();
  });

  tbody?.addEventListener('click', (event) => {
    const button = event.target.closest('.js-open-pendencia');
    if (!button) return;
    openPendencia(button.dataset.id || '', button.dataset.bqr || '', button.dataset.colab || '', button.dataset.tipo || '', button.dataset.source || 'id_ckd');
  });

  tabEdit?.addEventListener('click', () => setActiveTab('edit'));
  tabEvidence?.addEventListener('click', () => setActiveTab('evidence'));
  downloadAllEvidenceBtn?.addEventListener('click', downloadAllEvidenceZip);

  [document.getElementById('pendencias-close-top'), document.getElementById('pendencias-close-bottom')]
    .filter(Boolean)
    .forEach((button) => button.addEventListener('click', closeModal));
  modal?.addEventListener('close', closeModal);
  modal?.addEventListener('cancel', closeModal);
  saveButton?.addEventListener('click', savePendencia);

  renderGroupSelectors();
  clearSelections();
  loadRows();
});
