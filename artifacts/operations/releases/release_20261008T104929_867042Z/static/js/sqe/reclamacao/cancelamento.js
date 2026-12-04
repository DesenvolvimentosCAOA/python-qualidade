document.addEventListener('DOMContentLoaded', () => {
  const root = document.getElementById('sqe-cancelamento-root');
  if (!root) return;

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
  const perPageSelect = document.getElementById('cancelamento-per-page');
  const pagePrevButton = document.getElementById('cancelamento-page-prev');
  const pageNextButton = document.getElementById('cancelamento-page-next');
  const pageInfo = document.getElementById('cancelamento-page-info');

  const optionsModal = document.getElementById('cancelamento-options-modal');
  const optionsText = document.getElementById('cancelamento-options-text');
  const optionsCards = document.getElementById('cancelamento-options-cards');
  const optionsClose = document.getElementById('cancelamento-options-close');

  const confirmModal = document.getElementById('cancelamento-confirm-modal');
  const confirmText = document.getElementById('cancelamento-confirm-text');
  const confirmYes = document.getElementById('cancelamento-confirm-yes');
  const confirmNo = document.getElementById('cancelamento-confirm-no');

  const ACTIONS = [
    {
      key: 'CANCELAR',
      label: 'CANCELAR',
      style: 'btn-error',
      hint: 'Disponível antes da geração do relatório.',
    },
    {
      key: 'RETORNAR_PRODUCAO',
      label: 'RETORNAR A PRODUÇÃO',
      style: 'btn-warning',
      hint: 'Pode ser aplicado a qualquer momento. Altera apenas Descrição e Diferença OK e NG.',
    },
    {
      key: 'RETRABALHO',
      label: 'RETRABALHO',
      style: 'btn-secondary',
      hint: 'Pode ser aplicado a qualquer momento. Altera apenas Descrição e Diferença OK e NG.',
    },
  ];

  let selectedItem = null;
  let selectedAction = null;
  let searchTimer = null;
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

  function openModal(modal) {
    if (!modal) return;
    if (typeof modal.showModal === 'function') {
      modal.showModal();
      modal.classList.add('modal-open');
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

  function renderRows(items) {
    if (!tbody) return;
    if (!items.length) {
      tbody.innerHTML = '<tr><td colspan="10" class="py-10 text-center text-base-content/60">Nenhum ID atual encontrado para cancelamento.</td></tr>';
      return;
    }

    tbody.innerHTML = items
      .map((item) => {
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
                data-id="${escapeHtml(item.id)}"
                data-bqr="${escapeHtml(item.bqr)}"
                data-source="${escapeHtml(item.source_table || 'id_ckd')}"
                data-report-generated="${item.report_generated ? '1' : '0'}"
                data-can-cancel="${canCancel ? '1' : '0'}"
                data-cancel-locked-reason="${escapeHtml(lockReason)}"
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
      })
      .join('');
  }

  function renderActionOptions(item) {
    if (!optionsCards) return;
    optionsCards.innerHTML = ACTIONS.map((action) => {
      const enabled = isActionAvailable(item, action.key);
      const blockedReason = actionBlockedReason(item, action.key);
      const hintText = action.key === 'CANCELAR'
        ? (allowCancelAfterReport
          ? 'Pode ser aplicado mesmo após a geração do relatório.'
          : 'Disponível antes da geração do relatório.')
        : action.hint;
      return `
        <article class="card bg-base-100 border border-base-300 shadow-sm">
          <div class="card-body p-4 gap-3">
            <p class="font-semibold text-sm">${escapeHtml(action.label)}</p>
            <p class="text-xs text-base-content/70">${escapeHtml(hintText)}</p>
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
      if (!payload || !payload.ok) {
        throw new Error((payload && payload.error) || 'Falha ao carregar IDs para cancelamento.');
      }

      if (perPageSelect) {
        perPageSelect.value = String(payload.per_page || perPage);
      }
      updateSelectOptions(tipoFilter, payload?.filters?.tipos, 'Todos os tipos');
      updateSelectOptions(marcaFilter, payload?.filters?.marcas, 'Todas as marcas');

      renderRows(payload.items || []);
      if (summary) {
        const total = Number(payload.total ?? payload.count ?? 0);
        const start = Number(payload.start || 0);
        const end = Number(payload.end || 0);
        summary.textContent = `${total} ID(s) atual(is) disponível(is) para cancelamento.${
          canManageAll ? '' : ' Exibindo apenas IDs emitidos por você.'
        }${total ? ` Mostrando ${start}-${end}.` : ''}`;
      }
      renderPagination(payload);
    } catch (error) {
      if (tbody) {
        tbody.innerHTML = `<tr><td colspan="10" class="py-10 text-center text-error">${escapeHtml(
          error && error.message ? error.message : 'Falha ao carregar.',
        )}</td></tr>`;
      }
    }
  }

  async function confirmCancel() {
    if (!selectedItem || !selectedAction) return;
    if (confirmYes) confirmYes.disabled = true;
    try {
      const response = await fetch(cancelUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          id: Number(selectedItem.id),
          bqr: selectedItem.bqr,
          source: selectedItem.source,
          action: selectedAction.key,
        }),
      });
      const payload = await response.json();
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
    const button = event.target.closest('.js-cancel-id');
    if (!button || button.disabled) return;

    selectedItem = {
      id: button.dataset.id || '',
      bqr: button.dataset.bqr || '',
      source: button.dataset.source || 'id_ckd',
      report_generated: String(button.dataset.reportGenerated || '') === '1',
      can_cancel: String(button.dataset.canCancel || '1') === '1',
      cancel_locked_reason: String(button.dataset.cancelLockedReason || ''),
    };
    selectedAction = null;

    if (optionsText) {
      optionsText.textContent = `Escolha como deseja seguir para o ID ${selectedItem.bqr}.`;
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

    if (confirmText) {
      confirmText.textContent = `Você selecionou ${action.label} para o ID ${selectedItem.bqr}. Deseja confirmar e seguir com o cancelamento?`;
    }
    if (confirmYes) {
      confirmYes.textContent = `Confirmar: ${action.label}`;
    }
    openModal(confirmModal);
  });

  optionsClose?.addEventListener('click', () => {
    closeModal(optionsModal);
    selectedAction = null;
  });

  confirmNo?.addEventListener('click', () => {
    closeModal(confirmModal);
    selectedAction = null;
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
