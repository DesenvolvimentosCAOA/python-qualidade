(function () {
  const root = document.getElementById('sqe-galpao-estoque-root');
  if (!root) return;

  const dataUrl = root.dataset.dataUrl;
  const detailBaseUrl = root.dataset.detailUrlBase;
  const addIdUrl = root.dataset.addIdUrl;
  const importUrl = root.dataset.importUrl;
  const exportUrl = root.dataset.exportUrl;
  const isAdmin = root.dataset.isAdmin === 'true';

  const searchInput = document.getElementById('estoque-search');
  const marcaFilter = document.getElementById('estoque-filter-marca');
  const origemFilter = document.getElementById('estoque-filter-origem');
  const statusFilter = document.getElementById('estoque-filter-status');
  const pageSizeSelect = document.getElementById('estoque-page-size');
  const resultLabel = document.getElementById('estoque-result-label');
  const rangeLabel = document.getElementById('estoque-range-label');
  const pageLabel = document.getElementById('estoque-page-label');
  const biCopyBtn = document.getElementById('estoque-copy-bi-btn');
  const tableBody = document.getElementById('estoque-table-body');
  const feedback = document.getElementById('estoque-feedback');
  const totalEl = document.getElementById('estoque-total');
  const piecesEl = document.getElementById('estoque-pecas');
  const transfersEl = document.getElementById('estoque-transferencias');
  const firstBtn = document.getElementById('estoque-first');
  const prevBtn = document.getElementById('estoque-prev');
  const nextBtn = document.getElementById('estoque-next');
  const lastBtn = document.getElementById('estoque-last');
  const clearFiltersBtn = document.getElementById('estoque-clear-filters');
  const exportFilteredBtn = document.getElementById('estoque-export-filtered-btn');
  const exportAllBtn = document.getElementById('estoque-export-all-btn');
  const addIdModal = document.getElementById('estoque-add-id-modal');
  const addIdConfirmBtn = document.getElementById('estoque-add-id-confirm');
  const addIdCancelBtn = document.getElementById('estoque-add-id-cancel');
  const detailModal = document.getElementById('estoque-detail-modal');
  const detailContent = document.getElementById('estoque-detail-content');
  const detailBadge = document.getElementById('estoque-detail-id-badge');

  let page = 1;
  let perPage = parseInt(pageSizeSelect?.value || '20', 10);
  let total = 0;
  let pages = 1;
  let searchTimer = null;
  const biUrl = root.dataset.biUrl || '';
  const biToken = root.dataset.biToken || '';

  function formatNumber(value) {
    try {
      return new Intl.NumberFormat('pt-BR').format(Number(value) || 0);
    } catch (_error) {
      return String(value || 0);
    }
  }

  function safeText(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  async function copyText(text) {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const probe = document.createElement('textarea');
    probe.value = text;
    probe.setAttribute('readonly', 'true');
    probe.style.position = 'absolute';
    probe.style.left = '-9999px';
    document.body.appendChild(probe);
    probe.select();
    document.execCommand('copy');
    probe.remove();
  }

  function emptyText(value) {
    const text = String(value == null ? '' : value).trim();
    return text || '—';
  }

  function coletadoBadge(value) {
    const text = String(value || '').trim().toUpperCase();
    if (!text) return '<span class="estoque-pill text-base-content/55">—</span>';
    if (text === 'SIM') return '<span class="estoque-pill text-success border-success/30 bg-success/10">SIM</span>';
    if (text === 'NAO') return '<span class="estoque-pill text-base-content/70">NAO</span>';
    return `<span class="estoque-pill">${safeText(text)}</span>`;
  }

  function statusBadge(item, customLabel) {
    const isCancelado = Boolean(item?.is_cancelado) || String(item?.status_registro || '').trim().toUpperCase() === 'CANCELADO';
    const label = customLabel || (isCancelado ? 'Cancelado' : 'Ativo');
    const cls = isCancelado
      ? 'estoque-pill-danger text-error border-error/30 bg-error/10'
      : 'estoque-pill-success text-success border-success/30 bg-success/10';
    const icon = isCancelado ? 'bi-x-circle-fill' : 'bi-check-circle-fill';
    return `<span class="estoque-pill ${cls}"><i class="bi ${icon}" aria-hidden="true"></i>${safeText(label)}</span>`;
  }

  function approvalStatusBadge(item) {
    if (!item?.is_reposicao) return '';
    const tone = String(item?.approval_status_tone || '').trim().toLowerCase();
    const label = String(item?.approval_status_label || '').trim() || 'Aguardando';
    let cls = 'estoque-pill-warning text-warning border-warning/30 bg-warning/10';
    let icon = 'bi-clock-fill';
    if (tone === 'approved') {
      cls = 'estoque-pill-success text-success border-success/30 bg-success/10';
      icon = 'bi-check-circle-fill';
    } else if (tone === 'cancelled') {
      cls = 'estoque-pill-danger text-error border-error/30 bg-error/10';
      icon = 'bi-x-circle-fill';
    }
    return `<span class="estoque-pill ${cls}" title="Status DMS"><i class="bi ${icon}" aria-hidden="true"></i>${safeText(label)}</span>`;
  }

  function marcaBadge(item) {
    const label = String(item?.marca_label || '').trim();
    if (!label) return '';
    const key = String(item?.marca_key || '').trim().toLowerCase();
    let cls = 'text-base-content/70 border-base-300 bg-base-200/70';
    if (key === 'chery') {
      cls = 'text-error border-error/25 bg-error/10';
    } else if (key === 'changan') {
      cls = 'text-info border-info/25 bg-info/10';
    } else if (key === 'nacional') {
      cls = 'text-primary border-primary/25 bg-primary/10';
    }
    return `<span class="estoque-pill estoque-pill-brand ${cls}" title="Marca"><i class="bi bi-tag-fill" aria-hidden="true"></i>${safeText(label)}</span>`;
  }

  function origemBadge(item) {
    const label = String(item?.origem_label || '').trim();
    if (!label) return '';
    return `<span class="estoque-pill text-base-content/70 border-base-300 bg-base-200/70" title="Origem"><i class="bi bi-signpost-split-fill" aria-hidden="true"></i>${safeText(label)}</span>`;
  }

  function modelVersionBadge(item, compact = false) {
    const model = String(item?.modelo_versao || '').trim();
    if (!model) {
      return compact
        ? '<span class="estoque-model-context text-base-content/40"><i class="bi bi-car-front" aria-hidden="true"></i>Modelo nao informado</span>'
        : '<span class="estoque-pill text-base-content/55"><i class="bi bi-car-front" aria-hidden="true"></i>Modelo nao informado</span>';
    }
    if (compact) {
      return `<span class="estoque-model-context" title="Modelo / versao"><i class="bi bi-car-front" aria-hidden="true"></i>${safeText(model)}</span>`;
    }
    return `<span class="estoque-pill text-primary border-primary/25 bg-primary/10" title="Modelo / versao"><i class="bi bi-car-front" aria-hidden="true"></i>${safeText(model)}</span>`;
  }

  function bqrStatusBadges(item) {
    const badges = [marcaBadge(item), origemBadge(item)];
    if (item?.is_reposicao) {
      badges.push(approvalStatusBadge(item));
      if (item?.is_cancelado) {
        badges.push(statusBadge(item, 'BQR cancelado'));
      }
    } else {
      badges.push(statusBadge(item));
    }
    return badges.filter(Boolean).join('');
  }

  function rowClassName(item) {
    const tone = String(item?.approval_status_tone || '').trim().toLowerCase();
    if (Boolean(item?.is_cancelado) || tone === 'cancelled') return 'estoque-row-cancelled';
    if (tone === 'approved') return 'estoque-row-approved';
    return '';
  }

  function typeBadge(value) {
    const text = String(value || '').trim();
    if (!text) return '<span class="estoque-pill text-base-content/55">—</span>';
    return `<span class="estoque-pill">${safeText(text)}</span>`;
  }

  function parseCollectionDate(value) {
    const text = String(value || '').trim();
    if (!text || text === '—') return null;

    let match = text.match(/^(\d{2})\/(\d{2})\/(\d{4})/);
    if (match) {
      return new Date(Number(match[3]), Number(match[2]) - 1, Number(match[1]));
    }

    match = text.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (match) {
      return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
    }

    const parsed = new Date(text);
    if (Number.isNaN(parsed.getTime())) return null;
    return new Date(parsed.getFullYear(), parsed.getMonth(), parsed.getDate());
  }

  function agingBadge(value) {
    const collectedAt = parseCollectionDate(value);
    if (!collectedAt) return '<span class="estoque-pill text-base-content/55">—</span>';

    const today = new Date();
    const todayAtMidnight = new Date(today.getFullYear(), today.getMonth(), today.getDate());
    const diffDays = Math.max(0, Math.floor((todayAtMidnight.getTime() - collectedAt.getTime()) / 86400000));
    let cls = '';
    if (diffDays > 90) {
      cls = 'text-error border-error/30 bg-error/10';
    } else if (diffDays > 60) {
      cls = 'text-warning border-warning/30 bg-warning/10';
    } else if (diffDays > 30) {
      cls = 'text-success border-success/30 bg-success/10';
    }
    return `<span class="estoque-pill${cls ? ` ${cls}` : ''}">${safeText(String(diffDays))} d</span>`;
  }

  function setFeedback(message, type) {
    if (!feedback) return;
    if (!message) {
      feedback.className = 'estoque-feedback hidden alert mt-4';
      feedback.textContent = '';
      return;
    }
    const alertType = type === 'error' ? 'alert-error' : type === 'success' ? 'alert-success' : 'alert-info';
    feedback.className = `estoque-feedback alert ${alertType} mt-4`;
    feedback.textContent = message;
  }

  function notify(kind, message) {
    if (window.showToast) {
      window.showToast(kind, message);
      return;
    }
    setFeedback(message, kind === 'error' ? 'error' : 'success');
  }

  function buildBiUrl() {
    if (!biUrl) return '';
    const url = new URL(biUrl, window.location.origin);
    if (biToken) url.searchParams.set('token', biToken);
    return url.toString();
  }

  function renderSummary(summary) {
    if (totalEl) totalEl.textContent = formatNumber(summary?.total_rows || 0);
    if (piecesEl) piecesEl.textContent = formatNumber(summary?.piece_quantity || 0);
    if (transfersEl) transfersEl.textContent = formatNumber(summary?.transfer_rows || 0);
  }

  function renderRows(items) {
    if (!tableBody) return;
    if (!items.length) {
      tableBody.innerHTML = `
        <tr>
          <td colspan="10" class="py-10">
            <div class="estoque-empty rounded-2xl px-6 py-10 text-center">
              <p class="text-lg font-semibold text-base-content/70">Nenhum registro encontrado</p>
              <p class="text-sm text-base-content/50 mt-2">Ajuste a busca ou adicione novos IDs para iniciar o estoque.</p>
            </div>
          </td>
        </tr>
      `;
      return;
    }

    tableBody.innerHTML = items.map((item) => `
      <tr class="hover ${rowClassName(item)}">
        <td class="sticky-action estoque-row-action">
          <button class="btn btn-ghost btn-xs btn-square estoque-view-btn" type="button" data-id="${item.id}" title="Visualizar item">
            <i class="bi bi-eye text-sm leading-none" aria-hidden="true"></i>
          </button>
        </td>
        <td class="sticky-bqr">
          <div class="estoque-bqr-cell">
            <span class="estoque-code">${safeText(emptyText(item.bqr))}</span>
            <div class="estoque-status-stack">${bqrStatusBadges(item)}</div>
          </div>
        </td>
        <td>
          <div class="estoque-text-stack">
            ${modelVersionBadge(item, true)}
            <span class="estoque-code">${safeText(emptyText(item.part_number))}</span>
            <span class="estoque-muted">Part Number</span>
          </div>
        </td>
        <td class="estoque-mobile-hide max-w-[280px]" title="${safeText(item.part_name || '')}">
          <div class="estoque-text-stack">
            <span class="estoque-title estoque-multiline">${safeText(emptyText(item.part_name))}</span>
            <span class="estoque-muted">Descrição da peça</span>
          </div>
        </td>
        <td><span class="estoque-qty-chip">${safeText(formatNumber(item.qtde))}</span></td>
        <td class="max-w-[220px]" title="${safeText(item.endereco || '')}">
          <div class="estoque-text-stack">
            <span class="estoque-title estoque-multiline">${safeText(emptyText(item.endereco))}</span>
            <span class="estoque-muted">Endereçamento</span>
          </div>
        </td>
        <td>${coletadoBadge(item.coletado)}</td>
        <td>
          <div class="estoque-text-stack">
            <span class="estoque-title">${safeText(emptyText(item.data_coleta))}</span>
            <span class="estoque-muted">Aging</span>
            ${agingBadge(item.data_coleta)}
          </div>
        </td>
        <td class="estoque-mobile-hide max-w-[280px]" title="${safeText(item.descricao_problema || '')}">
          <div class="estoque-text-stack">
            <span class="estoque-title estoque-multiline">${safeText(item.is_reposicao ? emptyText(item.descricao_problema) : '—')}</span>
            <span class="estoque-muted">Reposição</span>
          </div>
        </td>
        <td class="estoque-mobile-hide max-w-[320px]" title="${safeText(item.obs_transferencia || '')}">
          <div class="estoque-text-stack">
            <span class="estoque-title estoque-multiline">${safeText(emptyText(item.obs_transferencia))}</span>
            <span class="estoque-muted">Obs. transferência</span>
          </div>
        </td>
      </tr>
    `).join('');
  }

  function updatePagination() {
    if (pageLabel) pageLabel.textContent = `${page} / ${pages}`;
    if (firstBtn) firstBtn.disabled = page <= 1;
    if (prevBtn) prevBtn.disabled = page <= 1;
    if (nextBtn) nextBtn.disabled = page >= pages;
    if (lastBtn) lastBtn.disabled = page >= pages;
  }

  async function loadData() {
    const q = (searchInput?.value || '').trim();
    const url = new URL(dataUrl, window.location.origin);
    url.searchParams.set('page', String(page));
    url.searchParams.set('per_page', String(perPage));
    if (q) url.searchParams.set('q', q);
    if (marcaFilter?.value) url.searchParams.set('marca', marcaFilter.value);
    if (origemFilter?.value) url.searchParams.set('origem', origemFilter.value);
    if (statusFilter?.value) url.searchParams.set('status_bqr', statusFilter.value);

    setFeedback('', 'info');
    tableBody.innerHTML = '<tr><td colspan="10" class="text-center py-10 text-base-content/55">Carregando estoque...</td></tr>';

    try {
      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar estoque.');
      }
      total = Number(payload.total || 0);
      pages = Number(payload.pages || 1);
      renderSummary(payload.summary || {});
      renderRows(payload.items || []);
      if (resultLabel) {
        resultLabel.textContent = `${formatNumber(total)} registro${total === 1 ? '' : 's'} encontrado${total === 1 ? '' : 's'}`;
      }
      if (rangeLabel) {
        const from = total ? ((page - 1) * perPage) + 1 : 0;
        const to = total ? Math.min(page * perPage, total) : 0;
        rangeLabel.textContent = `Exibindo ${formatNumber(from)}-${formatNumber(to)} de ${formatNumber(total)}`;
      }
      updatePagination();
    } catch (error) {
      tableBody.innerHTML = '<tr><td colspan="10" class="text-center py-10 text-error">Falha ao carregar o estoque.</td></tr>';
      setFeedback(error.message || 'Falha ao carregar o estoque.', 'error');
    }
  }

  async function openDetail(id) {
    if (detailBadge) {
      detailBadge.classList.add('hidden');
      detailBadge.textContent = '';
    }
    detailContent.innerHTML = `
      <div class="grid min-h-64 place-items-center text-center">
        <div><span class="loading loading-spinner loading-lg text-primary"></span><p class="mt-3 text-sm text-base-content/55">Carregando dados do BQR...</p></div>
      </div>`;
    if (detailModal?.showModal && !detailModal.open) detailModal.showModal();
    try {
      const response = await fetch(`${detailBaseUrl}/${id}/detail`, { headers: { Accept: 'application/json' } });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao carregar detalhe do item.');
      }
      const item = payload.item || {};
      const problem = item.is_reposicao ? item.descricao_problema : '';
      detailContent.innerHTML = `
        <section class="estoque-detail-identity">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="estoque-status-stack max-w-none">${bqrStatusBadges(item)}</div>
            <span class="estoque-muted">Registro #${safeText(item.id)}</span>
          </div>
          <h4 class="mt-4 text-xl font-black leading-tight text-base-content">${safeText(emptyText(item.part_name))}</h4>
          <div class="mt-3 flex flex-wrap items-center gap-2">
            ${modelVersionBadge(item)}
            <span class="estoque-pill"><i class="bi bi-upc-scan" aria-hidden="true"></i><span class="estoque-code">${safeText(emptyText(item.part_number))}</span></span>
            ${item.tipo ? `<span class="estoque-pill"><i class="bi bi-box-seam" aria-hidden="true"></i>${safeText(item.tipo)}</span>` : ''}
          </div>
        </section>

        <section class="estoque-detail-metrics" aria-label="Resumo do item">
          <article><span>Quantidade</span><strong>${safeText(formatNumber(item.qtde))}</strong><small>peça(s)</small></article>
          <article><span>Endereço</span><strong>${safeText(emptyText(item.endereco))}</strong><small>posição atual</small></article>
          <article><span>Aging</span><strong>${agingBadge(item.data_coleta)}</strong><small>desde a coleta</small></article>
          <article><span>Coletado</span><strong>${coletadoBadge(item.coletado)}</strong><small>${safeText(emptyText(item.data_coleta))}</small></article>
        </section>

        <section class="estoque-detail-section">
          <div class="estoque-detail-section-title"><i class="bi bi-exclamation-octagon" aria-hidden="true"></i><div><h5>Descrição do problema</h5><p>Contexto registrado para o BQR de reposição.</p></div></div>
          <p class="estoque-detail-copy">${safeText(emptyText(problem))}</p>
        </section>

        <section class="estoque-detail-grid">
          <div><span class="estoque-detail-label">Origem</span><strong>${safeText(emptyText(item.origem_label))}</strong></div>
          <div><span class="estoque-detail-label">Status do registro</span><strong>${safeText(item.status_label || item.status_registro || 'Ativo')}</strong></div>
          <div><span class="estoque-detail-label">Status de aprovação</span><strong>${safeText(item.is_reposicao ? (item.approval_status_label || 'Aguardando') : 'Não aplicável')}</strong></div>
          <div><span class="estoque-detail-label">Observação de transferência</span><strong>${safeText(emptyText(item.obs_transferencia))}</strong></div>
        </section>`;
      if (detailBadge) {
        const bqr = String(item.bqr == null ? '' : item.bqr).trim();
        if (bqr) {
          detailBadge.classList.remove('hidden');
          const badgeLabel = item.is_reposicao
            ? (item.approval_status_label || item.status_label || 'Aguardando')
            : (item.status_label || 'Ativo');
          detailBadge.textContent = `BQR ${bqr} · ${badgeLabel}`;
          if (item.is_cancelado && !detailBadge.textContent.includes('BQR cancelado')) {
            detailBadge.textContent = `${detailBadge.textContent} - BQR cancelado`;
          }
        } else {
          detailBadge.classList.add('hidden');
          detailBadge.textContent = '';
        }
      }
    } catch (error) {
      detailContent.innerHTML = `<div class="alert alert-error"><i class="bi bi-exclamation-circle" aria-hidden="true"></i><span>${safeText(error.message || 'Falha ao carregar detalhe.')}</span></div>`;
    }
  }

  async function addId() {
    try {
      const response = await fetch(addIdUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({}),
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha ao adicionar ID.');
      }
      setFeedback(payload.message || 'ID adicionado com sucesso.', 'success');
      if (addIdModal?.close) addIdModal.close();
      page = 1;
      await loadData();
    } catch (error) {
      setFeedback(error.message || 'Falha ao adicionar ID.', 'error');
    }
  }

  async function importWorkbook(file) {
    const formData = new FormData();
    formData.append('file', file);
    try {
      const response = await fetch(importUrl, {
        method: 'POST',
        body: formData,
        headers: { Accept: 'application/json' },
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) {
        throw new Error(payload.error || 'Falha na importação.');
      }
      setFeedback(`${payload.message} Inseridos: ${formatNumber(payload.inserted)}. Atualizados: ${formatNumber(payload.updated)}.`, 'success');
      page = 1;
      await loadData();
    } catch (error) {
      setFeedback(error.message || 'Falha na importação.', 'error');
    } finally {
      if (importInput) importInput.value = '';
    }
  }

  tableBody?.addEventListener('click', (event) => {
    const button = event.target.closest('.estoque-view-btn');
    if (!button) return;
    const id = Number(button.dataset.id || 0);
    if (!id) return;
    openDetail(id);
  });

  searchInput?.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      page = 1;
      loadData();
    }, 220);
  });

  marcaFilter?.addEventListener('change', () => {
    page = 1;
    loadData();
  });

  origemFilter?.addEventListener('change', () => {
    page = 1;
    loadData();
  });

  statusFilter?.addEventListener('change', () => {
    page = 1;
    loadData();
  });

  clearFiltersBtn?.addEventListener('click', () => {
    if (searchInput) searchInput.value = '';
    if (marcaFilter) marcaFilter.value = '';
    if (origemFilter) origemFilter.value = '';
    if (statusFilter) statusFilter.value = '';
    page = 1;
    loadData();
  });

  pageSizeSelect?.addEventListener('change', () => {
    perPage = parseInt(pageSizeSelect.value || '20', 10);
    page = 1;
    loadData();
  });

  firstBtn?.addEventListener('click', () => {
    if (page <= 1) return;
    page = 1;
    loadData();
  });

  prevBtn?.addEventListener('click', () => {
    if (page <= 1) return;
    page -= 1;
    loadData();
  });

  nextBtn?.addEventListener('click', () => {
    if (page >= pages) return;
    page += 1;
    loadData();
  });

  lastBtn?.addEventListener('click', () => {
    if (page >= pages) return;
    page = pages;
    loadData();
  });

  exportFilteredBtn?.addEventListener('click', () => {
    const url = new URL(exportUrl, window.location.origin);
    const q = (searchInput?.value || '').trim();
    if (q) url.searchParams.set('q', q);
    if (marcaFilter?.value) url.searchParams.set('marca', marcaFilter.value);
    if (origemFilter?.value) url.searchParams.set('origem', origemFilter.value);
    if (statusFilter?.value) url.searchParams.set('status_bqr', statusFilter.value);
    window.location.href = url.toString();
  });

  exportAllBtn?.addEventListener('click', () => {
    window.location.href = exportUrl;
  });

  biCopyBtn?.addEventListener('click', async () => {
    const url = buildBiUrl();
    if (!url) {
      notify('error', 'Link do BI indisponível para esta tabela.');
      return;
    }
    try {
      await copyText(url);
      notify('success', 'Link do BI copiado para a área de transferência.');
    } catch (_error) {
      notify('error', 'Não foi possível copiar o link do BI.');
    }
  });

  if (isAdmin) {
    addIdConfirmBtn?.addEventListener('click', () => {
      addId();
    });

    addIdCancelBtn?.addEventListener('click', () => {
      if (addIdModal?.close) addIdModal.close();
    });
  }

  loadData();
})();
