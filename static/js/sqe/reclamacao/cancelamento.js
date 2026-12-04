document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('sqe-cancelamento-root');
  if (!root) return;

  // SQE usa o layout "fila" (templates/sqe/reclamacoes/cancelamento.html); a tela de Logística
  // reaproveita este script com o markup anterior, que continua sendo renderizado igual.
  const isFila = root.dataset.layout === 'fila';
  const listUrl = root.dataset.listUrl || '';
  const cancelUrl = root.dataset.cancelUrl || '';
  const canManageAll = String(root.dataset.canManageAll || '') === '1';
  const allowCancelAfterReport = String(root.dataset.allowCancelAfterReport || '') === '1';
  const tbody = document.getElementById('cancelamento-tbody');
  const summary = document.getElementById('cancelamento-summary');
  const searchInput = document.getElementById('cancelamento-search');
  const tipoFilter = document.getElementById('cancelamento-filter-tipo');
  const marcaFilter = document.getElementById('cancelamento-filter-marca');
  const dataFilter = document.getElementById('cancelamento-filter-data');
  const clearButton = document.getElementById('cancelamento-clear');
  const perPageSelect = document.getElementById('cancelamento-per-page');
  const pagePrevButton = document.getElementById('cancelamento-page-prev');
  const pageNextButton = document.getElementById('cancelamento-page-next');
  const pageInfo = document.getElementById('cancelamento-page-info');

  const optionsModal = document.getElementById('cancelamento-options-modal');
  const optionsTitle = document.getElementById('cancelamento-options-title');
  const optionsText = document.getElementById('cancelamento-options-text');
  const optionsCards = document.getElementById('cancelamento-options-cards');
  const optionsClose = document.getElementById('cancelamento-options-close');

  const confirmModal = document.getElementById('cancelamento-confirm-modal');
  const confirmIcon = document.getElementById('cancelamento-confirm-icon');
  const confirmTitle = document.getElementById('cancelamento-confirm-title');
  const confirmText = document.getElementById('cancelamento-confirm-text');
  const confirmFacts = document.getElementById('cancelamento-confirm-facts');
  const confirmYes = document.getElementById('cancelamento-confirm-yes');
  const confirmNo = document.getElementById('cancelamento-confirm-no');
  const COLSPAN = isFila ? 6 : 10;

  const ACTIONS = [
    {
      key: 'CANCELAR',
      label: 'CANCELAR',
      title: 'Cancelar',
      style: 'btn-error',
      tone: 'tone-error',
      icon: 'bi-x-octagon',
      hint: 'Disponível antes da geração do relatório.',
      effect: 'Marca o ID como cancelado e zera os dados operacionais.',
    },
    {
      key: 'RETORNAR_PRODUCAO',
      label: 'RETORNAR A PRODUÇÃO',
      title: 'Retornar à Produção',
      style: 'btn-warning',
      tone: 'tone-warning',
      icon: 'bi-arrow-return-left',
      hint: 'Pode ser aplicado a qualquer momento. Altera apenas Descrição e Diferença OK e NG.',
      effect: 'Altera apenas Descrição e Diferença OK e NG.',
    },
    {
      key: 'RETRABALHO',
      label: 'RETRABALHO',
      title: 'Retrabalho',
      style: 'btn-secondary',
      tone: 'tone-secondary',
      icon: 'bi-tools',
      hint: 'Pode ser aplicado a qualquer momento. Altera apenas Descrição e Diferença OK e NG.',
      effect: 'Altera apenas Descrição e Diferença OK e NG.',
    },
  ];

  let selectedItem = null;
  let selectedAction = null;
  let searchTimer = null;
  let currentPage = 1;
  let totalPages = 1;
  let listRequest = null;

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

  function openModal(modal) {
    if (!modal) return;
    if (typeof modal.showModal === 'function' && !modal.open) {
      modal.showModal();
      if (!isFila) modal.classList.add('modal-open');
    }
  }

  function closeModal(modal) {
    if (!modal) return;
    try {
      if (typeof modal.close === 'function' && modal.open) {
        modal.close();
      }
    } catch (_) {}
    modal.classList.remove('modal-open');
  }

  function isActionAvailable(item, actionKey) {
    const reportGenerated = !!item.report_generated;
    if (actionKey === 'CANCELAR') {
      if (item && item.can_cancel === false) return false;
      return allowCancelAfterReport || !reportGenerated;
    }
    return true;
  }

  function actionBlockedReason(item, actionKey) {
    const lockedReason = String(item?.cancel_locked_reason || '').trim();
    if (actionKey === 'CANCELAR' && lockedReason) {
      return lockedReason;
    }
    const reportGenerated = !!item.report_generated;
    if (actionKey === 'CANCELAR' && reportGenerated && !allowCancelAfterReport) {
      return 'Cancelar só pode ser feito antes da geração do relatório.';
    }
    return '';
  }

  function cancelHint(action) {
    if (action.key !== 'CANCELAR') return action.hint;
    return allowCancelAfterReport
      ? 'Pode ser aplicado mesmo após a geração do relatório.'
      : 'Disponível antes da geração do relatório.';
  }

  function rowButtonAttrs(item, canCancel, lockReason) {
    return `
      data-id="${escapeHtml(item.id)}"
      data-bqr="${escapeHtml(item.bqr)}"
      data-tipo="${escapeHtml(item.tipo_id)}"
      data-part="${escapeHtml(item.part_number)}"
      data-source="${escapeHtml(item.source_table || 'id_ckd')}"
      data-report-generated="${item.report_generated ? '1' : '0'}"
      data-can-cancel="${canCancel ? '1' : '0'}"
      data-cancel-locked-reason="${escapeHtml(lockReason)}"`;
  }

  function renderFilaRow(item) {
    const isCanceled = String(item.status_registro || '').toUpperCase() === 'CANCELADO';
    const canCancel = item.can_cancel !== false;
    const lockReason = String(item.cancel_locked_reason || '').trim();
    const reportBadge = item.report_generated
      ? `<span class="badge badge-sm badge-outline gap-1 whitespace-nowrap" title="${escapeHtml(item.report_generated_at ? `Gerado em ${formatDate(item.report_generated_at)}` : 'Relatório gerado')}"><i class="bi bi-file-earmark-check" aria-hidden="true"></i>Relatório</span>`
      : '';
    const statusBadge = isCanceled
      ? '<span class="badge badge-sm badge-error gap-1 whitespace-nowrap"><i class="bi bi-x-circle" aria-hidden="true"></i>Cancelado</span>'
      : `<span class="badge badge-sm badge-success gap-1 whitespace-nowrap"><i class="bi bi-check-circle" aria-hidden="true"></i>${escapeHtml(item.status_registro || 'ATIVO')}</span>`;
    const canceledInfo = isCanceled && (item.cancelado_em || item.cancelado_por)
      ? `<span class="rq-sub">${escapeHtml(formatDate(item.cancelado_em))}${item.cancelado_por ? ` · ${escapeHtml(item.cancelado_por)}` : ''}</span>`
      : '';
    const lockInfo = !isCanceled && lockReason
      ? `<span class="rq-sub text-warning" title="${escapeHtml(lockReason)}"><i class="bi bi-lock" aria-hidden="true"></i> Cancelar bloqueado</span>`
      : '';
    // Retornar à Produção e Retrabalho continuam disponíveis mesmo com Cancelar bloqueado.
    const action = isCanceled
      ? '<span class="rq-sub" title="Este ID já está cancelado.">—</span>'
      : `<button type="button" class="btn btn-xs btn-outline btn-error flex-nowrap gap-1 whitespace-nowrap js-cancel-id" ${rowButtonAttrs(item, canCancel, lockReason)} aria-label="Ações de cancelamento do ${escapeHtml(item.bqr)}"><i class="bi bi-sliders" aria-hidden="true"></i>Ações</button>`;
    return `
      <tr class="${isCanceled ? 'is-muted' : ''}">
        <td class="rq-col-action">${action}</td>
        <td>
          <span class="rq-mono">${escapeHtml(item.bqr || '—')}</span>
          <span class="rq-sub">${escapeHtml(item.tipo_id || '')}${item.marca ? ` · ${escapeHtml(item.marca)}` : ''}</span>
        </td>
        <td>
          <div class="flex flex-wrap gap-1">${statusBadge}${reportBadge}</div>
          ${canceledInfo}${lockInfo}
        </td>
        <td>
          <span class="whitespace-nowrap">${escapeHtml(formatDate(item.data) || '—')}</span>
          <span class="rq-sub">${escapeHtml(item.colaborador || '—')}</span>
        </td>
        <td>
          <span class="rq-mono">${escapeHtml(item.part_number || '—')}</span>
          <span class="rq-sub rq-clamp" title="${escapeHtml(item.part_name)}">${escapeHtml(item.part_name || '')}${item.modelo ? ` · ${escapeHtml(item.modelo)}` : ''}</span>
        </td>
        <td class="rq-col-num">${escapeHtml(item.qtde)}</td>
      </tr>
    `;
  }

  function renderLegacyRow(item) {
    const isCanceled = String(item.status_registro || '').toUpperCase() === 'CANCELADO';
    const canCancel = item.can_cancel !== false;
    const lockReason = String(item.cancel_locked_reason || '').trim();
    const isBlocked = !canCancel && !isCanceled;
    const isButtonDisabled = isCanceled || isBlocked;
    const statusClass = isCanceled ? 'badge-error' : 'badge-success';
    const buttonLabel = isCanceled ? 'Cancelado' : 'Cancelar';
    const buttonTitleText = lockReason || (isCanceled ? 'Este ID já está cancelado.' : '');
    const buttonTitle = buttonTitleText ? ` title="${escapeHtml(buttonTitleText)}"` : '';
    const reportBadge = item.report_generated
      ? `<div class="mt-1"><span class="badge badge-outline badge-neutral" title="${escapeHtml(
          item.report_generated_at ? `Gerado em ${item.report_generated_at}` : 'Relatório gerado',
        )}">Gerado</span></div>`
      : '';

    return `
      <tr>
        <td>
          <button
            type="button"
            class="btn btn-sm ${isButtonDisabled ? 'btn-disabled' : 'btn-error'} js-cancel-id"
            ${isButtonDisabled ? 'disabled' : ''}${buttonTitle}
            ${rowButtonAttrs(item, canCancel, lockReason)}
          >
            ${buttonLabel}
          </button>
        </td>
        <td class="font-semibold"><span class="font-mono compact-mono-text">${escapeHtml(item.bqr)}</span></td>
        <td><span class="compact-label-text">${escapeHtml(item.tipo_id)}</span></td>
        <td><span class="badge badge-wrap ${statusClass}">${escapeHtml(item.status_registro || 'ATIVO')}</span>${reportBadge}</td>
        <td>${escapeHtml(item.data)}</td>
        <td>${escapeHtml(item.colaborador)}</td>
        <td>${escapeHtml(item.modelo)}</td>
        <td>${escapeHtml(item.part_number)}</td>
        <td class="text-right">${escapeHtml(item.qtde)}</td>
        <td>${escapeHtml(item.part_name)}</td>
      </tr>
    `;
  }

  function hasFilters() {
    return !!(String(searchInput?.value || '').trim() || tipoFilter?.value || marcaFilter?.value || dataFilter?.value);
  }

  function renderRows(items) {
    if (!tbody) return;
    if (!items.length) {
      tbody.innerHTML = isFila
        ? `<tr><td colspan="${COLSPAN}" class="rq-empty"><i class="bi bi-inbox" aria-hidden="true"></i>${hasFilters() ? 'Nenhum ID encontrado com estes filtros.' : 'Nenhum ID atual encontrado para cancelamento.'}</td></tr>`
        : `<tr><td colspan="${COLSPAN}" class="py-10 text-center text-base-content/60">Nenhum ID atual encontrado para cancelamento.</td></tr>`;
      return;
    }
    tbody.innerHTML = items.map(isFila ? renderFilaRow : renderLegacyRow).join('');
  }

  function renderActionOptions(item) {
    if (!optionsCards) return;
    if (isFila) {
      optionsCards.innerHTML = ACTIONS.map((action) => {
        const enabled = isActionAvailable(item, action.key);
        const blockedReason = actionBlockedReason(item, action.key);
        return `
          <button type="button" class="rq-action ${action.tone} js-select-cancel-action" data-action="${action.key}" ${enabled ? '' : 'disabled aria-disabled="true"'}>
            <span class="rq-action-icon" aria-hidden="true"><i class="bi ${action.icon}"></i></span>
            <span class="min-w-0">
              <strong>${escapeHtml(action.title)}</strong>
              <small>${escapeHtml(action.effect)}${action.key === 'CANCELAR' ? ` ${escapeHtml(cancelHint(action))}` : ' A qualquer momento.'}</small>
              ${enabled ? '' : `<small class="rq-blocked"><i class="bi bi-lock" aria-hidden="true"></i> ${escapeHtml(blockedReason)}</small>`}
            </span>
            <i class="bi bi-chevron-right text-base-content/40" aria-hidden="true"></i>
          </button>
        `;
      }).join('');
      return;
    }
    optionsCards.innerHTML = ACTIONS.map((action) => {
      const enabled = isActionAvailable(item, action.key);
      const blockedReason = actionBlockedReason(item, action.key);
      return `
        <article class="card bg-base-100 border border-base-300 shadow-sm">
          <div class="card-body p-4 gap-3">
            <p class="font-semibold text-sm">${escapeHtml(action.label)}</p>
            <p class="text-xs text-base-content/70">${escapeHtml(cancelHint(action))}</p>
            ${
              enabled
                ? ''
                : `<p class="text-xs text-warning">${escapeHtml(blockedReason)}</p>`
            }
            <button
              type="button"
              class="btn btn-sm ${action.style} ${enabled ? '' : 'btn-disabled'} js-select-cancel-action"
              data-action="${action.key}"
              ${enabled ? '' : 'disabled'}
            >Selecionar</button>
          </div>
        </article>
      `;
    }).join('');
  }

  function renderConfirm(action) {
    if (!isFila) {
      if (confirmText) {
        confirmText.textContent = `Você selecionou ${action.label} para o ID ${selectedItem.bqr}. Deseja confirmar e seguir com o cancelamento?`;
      }
      if (confirmYes) confirmYes.textContent = `Confirmar: ${action.label}`;
      return;
    }
    if (confirmTitle) confirmTitle.textContent = `${action.title}?`;
    if (confirmText) confirmText.textContent = action.effect;
    if (confirmIcon) {
      confirmIcon.className = `rq-head-icon ${action.key === 'CANCELAR' ? 'tone-error' : ''}`;
      confirmIcon.innerHTML = `<i class="bi ${action.icon}"></i>`;
    }
    if (confirmFacts) {
      const facts = [
        ['BQR', selectedItem.bqr],
        ['Tipo', selectedItem.tipo],
        ['PN', selectedItem.part],
      ].filter(([, value]) => String(value || '').trim());
      confirmFacts.innerHTML = facts.map(([label, value]) => `<dt>${escapeHtml(label)}</dt><dd class="${label === 'BQR' || label === 'PN' ? 'rq-mono' : ''}">${escapeHtml(value)}</dd>`).join('');
    }
    if (confirmYes) {
      confirmYes.className = `btn btn-sm ${action.style}`;
      confirmYes.innerHTML = `<i class="bi ${action.icon}" aria-hidden="true"></i> Confirmar ${escapeHtml(action.title)}`;
    }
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

  function renderSummary(payload) {
    if (!summary) return;
    const total = Number(payload.total ?? payload.count ?? 0);
    const start = Number(payload.start || 0);
    const end = Number(payload.end || 0);
    if (isFila) {
      summary.textContent = total
        ? `Mostrando ${start}–${end} de ${total.toLocaleString('pt-BR')} ID(s)${canManageAll ? '' : ' emitidos por você'}`
        : 'Nenhum ID na seleção';
      return;
    }
    summary.textContent = `${total} ID(s) atual(is) disponível(is) para cancelamento.${
      canManageAll ? '' : ' Exibindo apenas IDs emitidos por você.'
    }${total ? ` Mostrando ${start}-${end}.` : ''}`;
  }

  async function loadRows(options = {}) {
    if (options.resetPage) {
      currentPage = 1;
    }
    if (Number.isFinite(Number(options.page))) {
      currentPage = Math.max(1, Number(options.page));
    }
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
      if (data) url.searchParams.set('data', data);
      url.searchParams.set('page', String(currentPage));
      url.searchParams.set('per_page', String(perPage));

      const response = await fetch(url.toString(), { headers: { Accept: 'application/json' }, signal: controller.signal });
      const payload = await readJson(response);
      if (listRequest !== controller) return;
      if (!payload || !payload.ok) {
        throw new Error((payload && payload.error) || 'Falha ao carregar IDs para cancelamento.');
      }

      if (perPageSelect) {
        perPageSelect.value = String(payload.per_page || perPage);
      }
      updateSelectOptions(tipoFilter, payload?.filters?.tipos, 'Todos os tipos');
      updateSelectOptions(marcaFilter, payload?.filters?.marcas, 'Todas as marcas');

      renderRows(payload.items || []);
      renderSummary(payload);
      renderPagination(payload);
    } catch (error) {
      if (controller.signal.aborted) return;
      const message = escapeHtml(error && error.message ? error.message : 'Falha ao carregar.');
      if (tbody) {
        tbody.innerHTML = isFila
          ? `<tr><td colspan="${COLSPAN}" class="rq-empty is-error"><i class="bi bi-exclamation-triangle" aria-hidden="true"></i>${message}<div class="mt-2"><button type="button" class="btn btn-xs btn-outline" data-action="retry"><i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Tentar novamente</button></div></td></tr>`
          : `<tr><td colspan="${COLSPAN}" class="py-10 text-center text-error">${message}</td></tr>`;
      }
      if (summary && isFila) summary.textContent = '';
    } finally {
      if (listRequest === controller) tbody?.setAttribute('aria-busy', 'false');
    }
  }

  async function confirmCancel() {
    if (!selectedItem || !selectedAction) return;
    if (confirmYes) confirmYes.disabled = true;
    try {
      const response = await fetch(cancelUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          id: Number(selectedItem.id),
          bqr: selectedItem.bqr,
          source: selectedItem.source,
          action: selectedAction.key,
        }),
      });
      const payload = await readJson(response);
      if (!payload || !payload.ok) {
        throw new Error((payload && payload.error) || 'Falha ao concluir a ação de cancelamento.');
      }

      notify('success', `ID ${selectedItem.bqr}: ação ${payload.action_label || selectedAction.label} aplicada com sucesso.`);
      closeModal(confirmModal);
      selectedItem = null;
      selectedAction = null;
      await loadRows();
    } catch (error) {
      notify('error', error && error.message ? error.message : 'Falha ao concluir a ação.');
    } finally {
      if (confirmYes) confirmYes.disabled = false;
    }
  }

  searchInput?.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => loadRows({ resetPage: true }), 250);
  });
  [tipoFilter, marcaFilter, dataFilter, perPageSelect].forEach((control) => {
    control?.addEventListener('change', () => loadRows({ resetPage: true }));
  });
  clearButton?.addEventListener('click', () => {
    if (searchInput) searchInput.value = '';
    [tipoFilter, marcaFilter, dataFilter].forEach((control) => { if (control) control.value = ''; });
    loadRows({ resetPage: true });
    searchInput?.focus();
  });
  pagePrevButton?.addEventListener('click', () => {
    if (currentPage > 1) loadRows({ page: currentPage - 1 });
  });
  pageNextButton?.addEventListener('click', () => {
    if (currentPage < totalPages) loadRows({ page: currentPage + 1 });
  });

  tbody?.addEventListener('click', (event) => {
    if (event.target.closest('[data-action="retry"]')) {
      loadRows();
      return;
    }
    const button = event.target.closest('.js-cancel-id');
    if (!button || button.disabled) return;

    selectedItem = {
      id: button.dataset.id || '',
      bqr: button.dataset.bqr || '',
      tipo: button.dataset.tipo || '',
      part: button.dataset.part || '',
      source: button.dataset.source || 'id_ckd',
      report_generated: String(button.dataset.reportGenerated || '') === '1',
      can_cancel: String(button.dataset.canCancel || '1') === '1',
      cancel_locked_reason: String(button.dataset.cancelLockedReason || ''),
    };
    selectedAction = null;

    if (optionsTitle) optionsTitle.textContent = selectedItem.bqr || '—';
    if (optionsText) {
      optionsText.textContent = isFila
        ? [selectedItem.tipo, selectedItem.part].filter(Boolean).join(' · ')
        : `Escolha como deseja seguir para o ID ${selectedItem.bqr}.`;
    }
    renderActionOptions(selectedItem);
    openModal(optionsModal);
  });

  optionsCards?.addEventListener('click', (event) => {
    const button = event.target.closest('.js-select-cancel-action');
    if (!button || button.disabled || !selectedItem) return;

    const actionKey = button.dataset.action || '';
    const action = ACTIONS.find((entry) => entry.key === actionKey);
    if (!action) return;

    selectedAction = action;
    closeModal(optionsModal);
    renderConfirm(action);
    openModal(confirmModal);
    if (isFila) confirmNo?.focus();
  });

  optionsClose?.addEventListener('click', () => {
    closeModal(optionsModal);
    selectedAction = null;
  });

  confirmNo?.addEventListener('click', () => {
    closeModal(confirmModal);
    selectedAction = null;
    // No layout novo, "Voltar" reabre a escolha da ação para o mesmo ID.
    if (isFila && selectedItem) openModal(optionsModal);
  });

  optionsModal?.addEventListener('cancel', () => {
    selectedAction = null;
  });

  confirmModal?.addEventListener('cancel', () => {
    selectedAction = null;
  });

  confirmYes?.addEventListener('click', confirmCancel);

  loadRows();
});
