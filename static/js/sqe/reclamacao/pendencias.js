document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('sqe-pendencias-root');
  if (!root) return;

  const $ = (id) => document.getElementById(id);
  const listUrl = root.dataset.listUrl || '';
  const getUrl = root.dataset.getUrl || '';
  const saveUrl = root.dataset.saveUrl || '';
  const corrigirUrl = root.dataset.corrigirUrl || '';
  const correcaoBox = $('pendencias-correcao');
  const detailUrlTemplate = root.dataset.detailUrlTemplate || '/sqe/reclamacoes/enviadas/__SOURCE__/__RID__/detail';
  const downloadEvidenceZipUrlTemplate = root.dataset.downloadEvidenceZipUrlTemplate || '';
  const tbody = $('pendencias-tbody');
  const summary = $('pendencias-summary');
  const searchInput = $('pendencias-search');
  const tipoFilter = $('pendencias-filter-tipo');
  const marcaFilter = $('pendencias-filter-marca');
  const dataFilter = $('pendencias-filter-data');
  const statusBar = $('pendencias-statusbar');
  const clearButton = $('pendencias-clear');
  const perPageSelect = $('pendencias-per-page');
  const pagePrevButton = $('pendencias-page-prev');
  const pageNextButton = $('pendencias-page-next');
  const pageInfo = $('pendencias-page-info');
  const modal = $('pendencias-modal');
  const modalTitle = $('pendencias-modal-title');
  const modalSubtitle = $('pendencias-modal-subtitle');
  const modalHint = $('pendencias-modal-hint');
  const bqrInput = $('pend-modal-bqr');
  const groupsContainer = $('pend-modal-groups');
  const comentarioInput = $('pend-modal-comentario');
  const saveButton = $('pendencias-save');
  const tabEdit = $('pendencias-tab-edit');
  const tabEvidence = $('pendencias-tab-evidence');
  const panelEdit = $('pendencias-panel-edit');
  const panelEvidence = $('pendencias-panel-evidence');
  const evidenceGrid = $('pendencias-evidence-grid');
  const evidenceCount = $('pendencias-evidence-count');
  const evidenceBadge = $('pendencias-evidence-badge');
  const evidenceFolder = $('pendencias-evidence-folder');
  const downloadAllEvidenceBtn = $('pendencias-download-all-evidence');
  const HINT_DEFAULT = modalHint ? modalHint.textContent : '';
  const COLSPAN = 6;
  let searchTimer = null;
  let currentPage = 1;
  let totalPages = 1;
  let statusValue = '';
  let listRequest = null;
  let activeRecordContext = { id: '', bqr: '', tipo_id: '', source_table: 'id_ckd', evidence: null };

  const PENDENCIA_GROUPS = [
    {
      type: 'FALTA_EVIDENCIA',
      label: 'Falta Evidência',
      icon: 'bi-camera',
      help: 'Evidências que precisam ser reenviadas.',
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
      icon: 'bi-pencil-square',
      help: 'Campos que o emissor precisa corrigir.',
      items: [
        { value: 'part_number', label: 'Part Number' },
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

  // Rótulo curto na tabela; o nome completo fica no tooltip da etiqueta.
  const SHORT_TYPE_LABELS = { FALTA_EVIDENCIA: 'Evidência', INFO_INCORRETA: 'Informação' };

  const STATUS_META = {
    ABERTA: { label: 'Aberta', badge: 'badge-warning', icon: 'bi-hourglass-split' },
    FECHADA: { label: 'Fechada', badge: 'badge-success', icon: 'bi-check2-circle' },
    '': { label: 'Sem pendência', badge: 'badge-ghost', icon: 'bi-dash-circle' }
  };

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
    console.warn(String(message || ''));
  }

  function escapeHtml(value) {
    return String(value ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  // Exibição DD/MM/YYYY (com hora quando houver); valores fora do padrão aparecem como vieram.
  function formatDate(value) {
    const raw = String(value || '').trim();
    const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/);
    if (iso) return `${iso[3]}/${iso[2]}/${iso[1]}${iso[4] ? ` ${iso[4]}:${iso[5]}` : ''}`;
    const br = raw.match(/^(\d{2}\/\d{2}\/\d{4})(?:\s+(\d{2}):(\d{2}))?/);
    if (br) return `${br[1]}${br[2] ? ` ${br[2]}:${br[3]}` : ''}`;
    return raw;
  }

  async function readJson(response) {
    const type = response.headers.get('Content-Type') || '';
    if (!type.includes('application/json')) {
      throw new Error(response.status === 401 || response.redirected
        ? 'Sessão expirada. Recarregue a página e entre novamente.'
        : `Resposta inesperada do servidor (HTTP ${response.status}).`);
    }
    return response.json();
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

  // ---------- Lista ----------
  function emptyRow(icon, message, isError = false) {
    return `<tr><td colspan="${COLSPAN}" class="rq-empty${isError ? ' is-error' : ''}"><i class="bi ${icon}" aria-hidden="true"></i>${message}</td></tr>`;
  }

  function pendenciaTags(item) {
    const entries = Array.isArray(item?.pendencias) ? item.pendencias : [];
    const tags = entries
      .map((entry) => {
        const labels = Array.isArray(entry?.itens_pendencia_labels) ? entry.itens_pendencia_labels : [];
        const type = entry?.tipo_pendencia_label || entry?.tipo_pendencia || 'Pendência';
        const short = SHORT_TYPE_LABELS[entry?.tipo_pendencia] || type;
        return `<span class="rq-tag" title="${escapeHtml(`${type}: ${labels.join(', ')}`)}"><b>${escapeHtml(short)}</b>${labels.length ? escapeHtml(labels.join(', ')) : ''}</span>`;
      })
      .join('');
    if (tags) return `<div class="rq-tags">${tags}</div>`;
    const fallback = String(item?.tipo_pendencia_label || '').trim();
    return fallback
      ? `<div class="rq-tags"><span class="rq-tag"><b>${escapeHtml(fallback)}</b>${escapeHtml(item?.item_pendencia_label || '')}</span></div>`
      : '<span class="rq-sub">—</span>';
  }

  function renderRows(items) {
    if (!tbody) return;
    if (!items.length) {
      tbody.innerHTML = emptyRow('bi-inbox', hasFilters() ? 'Nenhum ID encontrado com estes filtros.' : 'Nenhum ID atual disponível para pendência.');
      return;
    }
    tbody.innerHTML = items.map((item) => {
      const status = String(item.pendencia_status || '').toUpperCase();
      const meta = STATUS_META[status] || STATUS_META[''];
      const hasPendencia = status === 'ABERTA' || status === 'FECHADA';
      const comment = String(item.comentario || '').trim();
      const statusDate = status === 'FECHADA' ? item.data_fechamento : status === 'ABERTA' ? item.data_abertura : '';
      return `
        <tr>
          <td class="rq-col-action">
            <button type="button" class="btn btn-xs flex-nowrap gap-1 whitespace-nowrap ${hasPendencia ? 'btn-outline' : 'btn-primary'} js-open-pendencia" data-id="${escapeHtml(item.id)}" data-bqr="${escapeHtml(item.bqr)}" data-colab="${escapeHtml(item.colaborador)}" data-tipo="${escapeHtml(item.tipo_id)}" data-source="${escapeHtml(item.source_table || 'id_ckd')}" aria-label="${hasPendencia ? 'Editar' : 'Abrir'} pendência do ${escapeHtml(item.bqr)}">
              <i class="bi ${hasPendencia ? 'bi-pencil' : 'bi-plus-lg'}" aria-hidden="true"></i>${hasPendencia ? 'Editar' : 'Abrir'}
            </button>
          </td>
          <td>
            <span class="rq-mono">${escapeHtml(item.bqr || '—')}</span>
            <span class="rq-sub">${escapeHtml(item.tipo_id || '')}${item.marca ? ` · ${escapeHtml(item.marca)}` : ''}</span>
          </td>
          <td>
            ${pendenciaTags(item)}
            ${comment ? `<span class="rq-sub rq-clamp" title="${escapeHtml(comment)}"><i class="bi bi-chat-left-text" aria-hidden="true"></i> ${escapeHtml(comment)}</span>` : ''}
          </td>
          <td>
            <span class="badge badge-sm ${meta.badge} gap-1 whitespace-nowrap"><i class="bi ${meta.icon}" aria-hidden="true"></i>${meta.label}</span>
            ${statusDate ? `<span class="rq-sub">${escapeHtml(formatDate(statusDate))}</span>` : ''}
          </td>
          <td>
            <span class="whitespace-nowrap">${escapeHtml(formatDate(item.data) || '—')}</span>
            <span class="rq-sub">${escapeHtml(item.colaborador || '—')}</span>
          </td>
          <td>
            <span class="rq-mono">${escapeHtml(item.part_number || '—')}</span>
            <span class="rq-sub rq-clamp" title="${escapeHtml(item.part_name)}">${escapeHtml(item.part_name || '')}${item.modelo ? ` · ${escapeHtml(item.modelo)}` : ''}</span>
          </td>
        </tr>
      `;
    }).join('');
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

  function renderStatusCounts(counts) {
    statusBar?.querySelectorAll('[data-count]').forEach((node) => {
      const value = counts ? counts[node.dataset.count] : undefined;
      node.textContent = Number.isFinite(Number(value)) ? Number(value).toLocaleString('pt-BR') : '–';
    });
  }

  function setStatus(value) {
    statusValue = value;
    statusBar?.querySelectorAll('[data-status]').forEach((button) => {
      button.setAttribute('aria-pressed', String(button.dataset.status === value));
    });
  }

  function hasFilters() {
    return !!(String(searchInput?.value || '').trim() || tipoFilter?.value || marcaFilter?.value || dataFilter?.value || statusValue);
  }

  function renderPagination(payload) {
    currentPage = Number(payload?.page || 1);
    totalPages = Math.max(1, Number(payload?.pages || 1));
    if (pageInfo) pageInfo.textContent = `Página ${currentPage} de ${totalPages}`;
    if (pagePrevButton) pagePrevButton.disabled = currentPage <= 1;
    if (pageNextButton) pageNextButton.disabled = currentPage >= totalPages;
  }

  async function loadRows(options = {}) {
    if (options.resetPage) currentPage = 1;
    if (Number.isFinite(Number(options.page))) currentPage = Math.max(1, Number(options.page));
    clearButton?.classList.toggle('hidden', !hasFilters());

    listRequest?.abort();
    const controller = new AbortController();
    listRequest = controller;
    tbody?.setAttribute('aria-busy', 'true');
    try {
      const url = new URL(listUrl, window.location.origin);
      const query = String(searchInput?.value || '').trim();
      const tipo = String(tipoFilter?.value || '').trim();
      const marca = String(marcaFilter?.value || '').trim();
      const data = String(dataFilter?.value || '').trim();
      const perPage = Number(perPageSelect?.value || 20);
      if (query) url.searchParams.set('q', query);
      if (tipo) url.searchParams.set('tipo', tipo);
      if (marca) url.searchParams.set('marca', marca);
      if (statusValue) url.searchParams.set('status', statusValue);
      if (data) url.searchParams.set('data', data);
      url.searchParams.set('page', String(currentPage));
      url.searchParams.set('per_page', String(perPage));
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, signal: controller.signal });
      const payload = await readJson(response);
      if (listRequest !== controller) return;
      if (!payload || !payload.ok) {
        throw new Error((payload && payload.error) || 'Falha ao carregar pendências.');
      }
      if (perPageSelect) perPageSelect.value = String(payload.per_page || perPage);
      updateSelectOptions(tipoFilter, payload?.filters?.tipos, 'Todos os tipos');
      updateSelectOptions(marcaFilter, payload?.filters?.marcas, 'Todas as marcas');
      renderStatusCounts(payload?.filters?.status_counts);
      renderRows(payload.items || []);
      if (summary) {
        const total = Number(payload.total ?? payload.count ?? 0);
        summary.textContent = total
          ? `Mostrando ${payload.start || 0}–${payload.end || 0} de ${total.toLocaleString('pt-BR')} ID(s)`
          : 'Nenhum ID na seleção';
      }
      renderPagination(payload);
    } catch (error) {
      if (controller.signal.aborted) return;
      if (tbody) {
        tbody.innerHTML = `<tr><td colspan="${COLSPAN}" class="rq-empty is-error"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i>${escapeHtml(error && error.message ? error.message : 'Falha ao carregar.')}<div class="mt-2"><button type="button" class="btn btn-xs btn-outline" data-action="retry"><i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Tentar novamente</button></div></td></tr>`;
      }
      if (summary) summary.textContent = '';
      renderStatusCounts(null);
    } finally {
      if (listRequest === controller) tbody?.setAttribute('aria-busy', 'false');
    }
  }

  // ---------- Modal ----------
  function setActiveTab(tabName) {
    const showEvidence = tabName === 'evidence';
    [[tabEdit, !showEvidence], [tabEvidence, showEvidence]].forEach(([tab, active]) => {
      tab?.setAttribute('aria-pressed', String(active));
      tab?.setAttribute('aria-selected', String(active));
    });
    panelEdit?.classList.toggle('hidden', showEvidence);
    panelEvidence?.classList.toggle('hidden', !showEvidence);
  }

  function setEvidenceBadge(value) {
    if (evidenceBadge) evidenceBadge.textContent = value;
  }

  function resetEvidenceUi(message = 'Carregando evidências…') {
    activeRecordContext.evidence = null;
    setEvidenceBadge('–');
    if (evidenceCount) evidenceCount.textContent = message;
    if (evidenceFolder) evidenceFolder.textContent = '';
    if (downloadAllEvidenceBtn) {
      downloadAllEvidenceBtn.classList.add('hidden');
      downloadAllEvidenceBtn.disabled = true;
    }
    if (evidenceGrid) {
      evidenceGrid.innerHTML = '<div class="rq-empty" style="grid-column:1/-1"><span class="loading loading-spinner loading-sm"></span></div>';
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
    const total = Number(evidence?.total || 0);
    setEvidenceBadge(String(total));
    if (evidenceCount) evidenceCount.textContent = `${total} arquivo(s) enviado(s)`;
    if (evidenceFolder) evidenceFolder.textContent = evidence?.folder ? `Pasta: ${evidence.folder}` : '';
    updateDownloadAllEvidenceButton(evidence);
    if (!evidenceGrid) return;

    const groups = Array.isArray(evidence?.groups) ? evidence.groups : [];
    const populatedGroups = groups.filter((group) => Number(group.count || 0) > 0);
    if (!populatedGroups.length) {
      evidenceGrid.innerHTML = '<div class="rq-empty" style="grid-column:1/-1"><i class="bi bi-image" aria-hidden="true"></i>Nenhuma evidência foi encontrada para este ID.</div>';
      return;
    }

    evidenceGrid.innerHTML = populatedGroups.map((group) => {
      const itemsHtml = (group.items || []).map((item) => {
        let mediaHtml = '<div class="grid h-full place-items-center text-base-content/60"><i class="bi bi-file-earmark text-2xl" aria-hidden="true"></i></div>';
        if (item.kind === 'image') {
          mediaHtml = `<img data-evidence-src="${escapeHtml(item.url)}" alt="${escapeHtml(item.name)}" loading="lazy" decoding="async">`;
        } else if (item.kind === 'video') {
          mediaHtml = `<video data-evidence-src="${escapeHtml(item.url)}" controls preload="none" playsinline></video><button type="button" data-evidence-play class="btn btn-sm absolute inset-0 m-auto w-fit h-fit" aria-label="Reproduzir vídeo"><i class="bi bi-play-fill" aria-hidden="true"></i> Reproduzir</button>`;
        }
        return `
          <article class="rq-media">
            <div class="rq-media-frame">${mediaHtml}</div>
            <div class="rq-media-meta">
              <span title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</span>
              <span class="text-base-content/60">${escapeHtml(item.size)}</span>
              <a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-xs btn-square" aria-label="Abrir ${escapeHtml(item.name)} em nova aba" title="Abrir"><i class="bi bi-box-arrow-up-right" aria-hidden="true"></i></a>
            </div>
          </article>
        `;
      }).join('');
      return `<h4 class="rq-evidence-group">${escapeHtml(group.label)} <span class="badge badge-sm badge-outline">${escapeHtml(group.count)}</span></h4>${itemsHtml}`;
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
        evidenceGrid.innerHTML = '<div class="rq-empty" style="grid-column:1/-1">Não foi possível identificar o ID deste registro.</div>';
      }
      return;
    }
    resetEvidenceUi();
    try {
      const response = await fetch(buildActionUrl(detailUrlTemplate, activeRecordContext.source_table, activeRecordContext.id), {
        signal: controller.signal,
        headers: { Accept: 'application/json' }
      });
      const payload = await readJson(response);
      if (controller.signal.aborted || evidenceRequest !== controller) return;
      if (!payload || !payload.ok) {
        throw new Error((payload && payload.error) || 'Falha ao carregar evidências.');
      }
      renderEvidence(payload.evidence || {});
    } catch (error) {
      if (controller.signal.aborted || evidenceRequest !== controller) return;
      setEvidenceBadge('!');
      if (evidenceCount) evidenceCount.textContent = 'Falha ao carregar evidências.';
      if (evidenceFolder) evidenceFolder.textContent = '';
      updateDownloadAllEvidenceButton(null);
      if (evidenceGrid) {
        evidenceGrid.innerHTML = `<div class="rq-empty is-error" style="grid-column:1/-1"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i>${escapeHtml(error && error.message ? error.message : 'Falha ao carregar evidências.')}</div>`;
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
        <label class="rq-item">
          <input type="checkbox" class="js-pend-item" data-type="${escapeHtml(group.type)}" value="${escapeHtml(item.value)}" />
          <span><i class="bi bi-check-lg" aria-hidden="true"></i>${escapeHtml(item.label)}</span>
        </label>
      `).join('');
      return `
        <section class="rq-group" data-group-type="${escapeHtml(group.type)}">
          <label class="rq-group-head">
            <input type="checkbox" class="checkbox checkbox-sm checkbox-warning js-pend-type" value="${escapeHtml(group.type)}" />
            <span class="min-w-0">
              <strong><i class="bi ${escapeHtml(group.icon || 'bi-flag')}" aria-hidden="true"></i> ${escapeHtml(group.label)}</strong>
              <small>${escapeHtml(group.help)}</small>
            </span>
            <span class="badge badge-sm badge-ghost rq-group-count js-pend-count">0</span>
          </label>
          <div class="rq-items js-pend-items" role="group" aria-label="${escapeHtml(group.label)}">${itemsHtml}</div>
        </section>
      `;
    }).join('');
  }

  // Marcar um item já marca o tipo; desmarcar o tipo limpa os itens dele.
  function syncGroupState() {
    groupsContainer?.querySelectorAll('[data-group-type]').forEach((section) => {
      const typeCheckbox = section.querySelector('.js-pend-type');
      const checked = section.querySelectorAll('.js-pend-item:checked').length;
      if (!typeCheckbox?.checked) {
        section.querySelectorAll('.js-pend-item').forEach((checkbox) => { checkbox.checked = false; });
      }
      const count = typeCheckbox?.checked ? checked : 0;
      section.classList.toggle('is-active', !!typeCheckbox?.checked);
      const counter = section.querySelector('.js-pend-count');
      if (counter) {
        counter.textContent = `${count} selecionado(s)`;
        counter.classList.toggle('badge-warning', count > 0);
        counter.classList.toggle('badge-ghost', count === 0);
      }
    });
    updateHint();
  }

  function updateHint() {
    if (!modalHint) return;
    const entries = collectPendenciasPayload();
    const missing = entries.some((entry) => !entry.itens_pendencia.length);
    modalHint.textContent = missing ? 'Selecione ao menos um item em cada tipo marcado.' : HINT_DEFAULT;
    modalHint.classList.toggle('is-warning', missing);
  }

  function clearSelections() {
    groupsContainer?.querySelectorAll('.js-pend-type, .js-pend-item').forEach((checkbox) => {
      checkbox.checked = false;
    });
    syncGroupState();
  }

  function applyPendencias(entries) {
    clearSelections();
    (Array.isArray(entries) ? entries : []).forEach((entry) => {
      const type = String(entry?.tipo_pendencia || '').trim();
      const section = groupsContainer?.querySelector(`[data-group-type="${CSS.escape(type)}"]`);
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

  function getModalStatus() {
    return modal?.querySelector('input[name="pend-modal-status"]:checked')?.value || 'ABERTA';
  }

  function setModalStatus(value) {
    const target = String(value || 'ABERTA').toUpperCase() === 'FECHADA' ? 'FECHADA' : 'ABERTA';
    modal?.querySelectorAll('input[name="pend-modal-status"]').forEach((radio) => {
      radio.checked = radio.value === target;
    });
  }

  function openModal() {
    if (modal && typeof modal.showModal === 'function' && !modal.open) {
      modal.showModal();
    }
  }

  function closeModal() {
    evidenceRequest?.abort();
    if (evidenceGrid) evidenceGrid.replaceChildren();
    try {
      if (modal?.open) modal.close();
    } catch (_) {}
  }

  async function openPendencia(id, bqr, colaborador, tipoId, sourceTable, trigger) {
    if (trigger) trigger.disabled = true;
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
      correcaoBox?.classList.add('hidden');
      renderGroupSelectors(groupsForTipo(activeRecordContext.tipo_id));
      if (bqrInput) bqrInput.value = bqr || '';
      if (modalTitle) modalTitle.textContent = bqr || '—';
      clearSelections();
      if (comentarioInput) comentarioInput.value = '';
      setModalStatus('ABERTA');
      if (modalSubtitle) {
        modalSubtitle.textContent = [activeRecordContext.tipo_id, colaborador ? `Emitido por ${colaborador}` : ''].filter(Boolean).join(' · ');
      }
      const url = new URL(getUrl, window.location.origin);
      url.searchParams.set('bqr', bqr || '');
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await readJson(response);
      if (!payload || !payload.ok) {
        throw new Error((payload && payload.error) || 'Falha ao carregar pendência.');
      }
      if (payload.item) {
        applyPendencias(payload.item.pendencias || []);
        if (comentarioInput) comentarioInput.value = payload.item.comentario || '';
        setModalStatus(payload.item.status || 'ABERTA');
      }
      // Correção de Part Number/Quantidade pedida na pendência aberta (reflete em Registros, Listas Mestras e Estoque).
      window.QappPendenciaCorrecao?.render(correcaoBox, {
        bqr: activeRecordContext.bqr,
        record: payload.record || {},
        item: payload.item,
        corrigirUrl,
        onDone: () => loadRows(),
      });
      openModal();
      loadEvidenceForActiveRecord();
    } catch (error) {
      notify('error', error && error.message ? error.message : 'Falha ao abrir pendência.');
    } finally {
      if (trigger) trigger.disabled = false;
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
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          bqr,
          source: activeRecordContext.source_table || 'id_ckd',
          pendencias,
          comentario: comentarioInput?.value || '',
          colaborador: '',
          status: getModalStatus()
        })
      });
      const payload = await readJson(response);
      if (!payload || !payload.ok) {
        throw new Error((payload && payload.error) || 'Falha ao salvar pendência.');
      }
      notify('success', `Pendência do ${bqr} salva.`);
      closeModal();
      loadRows();
    } catch (error) {
      notify('error', error && error.message ? error.message : 'Falha ao salvar pendência.');
    } finally {
      if (saveButton) saveButton.disabled = false;
    }
  }

  // ---------- Eventos ----------
  searchInput?.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => loadRows({ resetPage: true }), 250);
  });
  [tipoFilter, marcaFilter, dataFilter, perPageSelect].forEach((control) => {
    control?.addEventListener('change', () => loadRows({ resetPage: true }));
  });
  statusBar?.addEventListener('click', (event) => {
    const button = event.target.closest('[data-status]');
    if (!button || button.dataset.status === statusValue) return;
    setStatus(button.dataset.status || '');
    loadRows({ resetPage: true });
  });
  clearButton?.addEventListener('click', () => {
    if (searchInput) searchInput.value = '';
    [tipoFilter, marcaFilter, dataFilter].forEach((control) => { if (control) control.value = ''; });
    setStatus('');
    loadRows({ resetPage: true });
    searchInput?.focus();
  });
  pagePrevButton?.addEventListener('click', () => {
    if (currentPage > 1) loadRows({ page: currentPage - 1 });
  });
  pageNextButton?.addEventListener('click', () => {
    if (currentPage < totalPages) loadRows({ page: currentPage + 1 });
  });

  groupsContainer?.addEventListener('change', (event) => {
    const item = event.target.closest('.js-pend-item');
    if (item?.checked) {
      const typeCheckbox = item.closest('[data-group-type]')?.querySelector('.js-pend-type');
      if (typeCheckbox) typeCheckbox.checked = true;
    }
    syncGroupState();
  });

  tbody?.addEventListener('click', (event) => {
    if (event.target.closest('[data-action="retry"]')) {
      loadRows();
      return;
    }
    const button = event.target.closest('.js-open-pendencia');
    if (!button) return;
    openPendencia(button.dataset.id || '', button.dataset.bqr || '', button.dataset.colab || '', button.dataset.tipo || '', button.dataset.source || 'id_ckd', button);
  });

  tabEdit?.addEventListener('click', () => setActiveTab('edit'));
  tabEvidence?.addEventListener('click', () => setActiveTab('evidence'));
  downloadAllEvidenceBtn?.addEventListener('click', downloadAllEvidenceZip);

  [$('pendencias-close-top'), $('pendencias-close-bottom')]
    .filter(Boolean)
    .forEach((button) => button.addEventListener('click', closeModal));
  modal?.addEventListener('close', closeModal);
  saveButton?.addEventListener('click', savePendencia);

  renderGroupSelectors();
  clearSelections();
  loadRows();
});
